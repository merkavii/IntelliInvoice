"""Celery background tasks and dual-mode task dispatcher."""

import uuid

from fastapi import BackgroundTasks
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.application.pipeline import InvoiceProcessingService
from app.core.config import Settings, get_settings
from app.core.logging import get_logger
from app.infrastructure.database.repositories import InvoiceRepository
from app.infrastructure.database.session import get_session_factory
from app.infrastructure.queue.celery_app import celery_app

logger = get_logger(__name__)


def run_invoice_pipeline_job(
    invoice_id: str,
    settings: Settings | None = None,
    engine_bind: Engine | None = None,
) -> str:
    """Execute the invoice processing pipeline inside a dedicated DB session."""
    cfg = settings or get_settings()
    session_factory = (
        sessionmaker(bind=engine_bind, autocommit=False, autoflush=False, expire_on_commit=False)
        if engine_bind is not None
        else get_session_factory()
    )
    db: Session = session_factory()
    try:
        repo = InvoiceRepository(db)
        service = InvoiceProcessingService(settings=cfg, repository=repo)
        invoice = service.process_invoice(uuid.UUID(invoice_id))
        return invoice.status
    finally:
        db.close()


@celery_app.task(
    name="intelliinvoice.process_invoice",
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=True,
    max_retries=2,
)
def process_invoice_task(self, invoice_id: str) -> str:  # type: ignore[no-untyped-def]
    """Celery worker task for asynchronous invoice OCR, extraction, and validation."""
    logger.info("celery_task_started", invoice_id=invoice_id, task_id=self.request.id)
    return run_invoice_pipeline_job(invoice_id)


def dispatch_invoice_processing(
    *,
    invoice_id: uuid.UUID,
    settings: Settings,
    db: Session,
    background_tasks: BackgroundTasks | None = None,
    run_sync: bool = False,
) -> None:
    """Dispatch invoice processing via sync call, FastAPI BackgroundTasks, or Celery worker."""
    if run_sync:
        repo = InvoiceRepository(db)
        service = InvoiceProcessingService(settings=settings, repository=repo)
        service.process_invoice(invoice_id)
        return

    if not settings.celery_task_always_eager:
        process_invoice_task.delay(str(invoice_id))
        return

    if background_tasks is not None:
        bind = db.get_bind()
        engine_bind = bind if isinstance(bind, Engine) else None
        background_tasks.add_task(run_invoice_pipeline_job, str(invoice_id), settings, engine_bind)
    else:
        repo = InvoiceRepository(db)
        service = InvoiceProcessingService(settings=settings, repository=repo)
        service.process_invoice(invoice_id)
