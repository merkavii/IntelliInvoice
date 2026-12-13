"""Invoice REST API endpoints: ingestion, processing status, validation, and HITL."""

from pathlib import Path
import uuid

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Query,
    UploadFile,
    status,
)
from fastapi.responses import FileResponse, Response
import pymupdf
from sqlalchemy.orm import Session

from app.application.ingestion import DocumentIngestionService
from app.application.pipeline import InvoiceProcessingService
from app.core.config import Settings, get_settings
from app.core.exceptions import EntityNotFoundError, FileIngestionError, IntelliInvoiceError
from app.domain.enums import BatchStatus, InvoiceStatus
from app.domain.schemas import (
    AuditLogResponse,
    BatchUploadItemResult,
    BatchUploadResponse,
    InvoiceDetailResponse,
    InvoiceListResponse,
    InvoiceSummaryResponse,
    InvoiceUpdateRequest,
    ProcessingStatusResponse,
    ReviewActionRequest,
    ValidationIssueResponse,
)
from app.infrastructure.database.models import Invoice
from app.infrastructure.database.repositories import InvoiceRepository, count_issue_severities
from app.infrastructure.database.session import get_db
from app.infrastructure.queue.tasks import dispatch_invoice_processing
from app.infrastructure.storage.local import LocalStorageBackend

router = APIRouter(prefix="/invoices", tags=["Invoices"])


def _to_summary(inv: Invoice) -> InvoiceSummaryResponse:
    err_cnt, warn_cnt = count_issue_severities(inv)
    return InvoiceSummaryResponse(
        id=inv.id,
        batch_id=inv.batch_id,
        filename=inv.filename,
        document_type=inv.document_type,  # type: ignore[arg-type]
        status=InvoiceStatus(inv.status),
        invoice_number=inv.invoice_number,
        invoice_date=inv.invoice_date,
        due_date=inv.due_date,
        vendor_name=inv.vendor_name,
        customer_name=inv.customer_name,
        currency=inv.currency,
        total_amount=inv.total_amount,
        overall_confidence=inv.overall_confidence,
        validation_error_count=err_cnt,
        validation_warning_count=warn_cnt,
        created_at=inv.created_at,
        updated_at=inv.updated_at,
    )


@router.post(
    "/upload",
    response_model=InvoiceDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload and process a single invoice document (PDF, PNG, JPG)",
)
async def upload_invoice(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    sync: bool = Query(default=True, description="Process synchronously before returning response"),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> InvoiceDetailResponse:
    content = await file.read()
    repo = InvoiceRepository(db)
    storage = LocalStorageBackend(settings.storage_dir)
    ingestion = DocumentIngestionService(settings=settings, storage=storage, repository=repo)

    invoice = ingestion.ingest_file(file.filename, content)
    db.commit()

    dispatch_invoice_processing(
        invoice_id=invoice.id,
        settings=settings,
        db=db,
        background_tasks=background_tasks,
        run_sync=sync,
    )
    refreshed = repo.get_by_id(invoice.id)
    assert refreshed is not None
    return InvoiceDetailResponse.model_validate(refreshed)


@router.post(
    "/batch",
    response_model=BatchUploadResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Upload a batch of invoice files with per-file validation isolation",
)
async def upload_batch(
    background_tasks: BackgroundTasks,
    files: list[UploadFile] = File(...),
    sync: bool = Query(default=False, description="Process each accepted file synchronously"),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> BatchUploadResponse:
    if not files:
        raise FileIngestionError("At least one file must be provided for batch upload.")

    repo = InvoiceRepository(db)
    storage = LocalStorageBackend(settings.storage_dir)
    ingestion = DocumentIngestionService(settings=settings, storage=storage, repository=repo)

    batch = repo.create_batch(total_files=len(files))
    results: list[BatchUploadItemResult] = []
    accepted_ids: list[uuid.UUID] = []

    for upload in files:
        content = await upload.read()
        try:
            invoice = ingestion.ingest_file(upload.filename, content, batch_id=batch.id)
            accepted_ids.append(invoice.id)
            results.append(
                BatchUploadItemResult(
                    filename=invoice.filename,
                    accepted=True,
                    invoice_id=invoice.id,
                    status=InvoiceStatus(invoice.status),
                )
            )
        except IntelliInvoiceError as exc:
            results.append(
                BatchUploadItemResult(
                    filename=upload.filename or "unknown",
                    accepted=False,
                    error=exc.message,
                )
            )

    batch.accepted_files = len(accepted_ids)
    batch.rejected_files = len(files) - len(accepted_ids)
    if batch.accepted_files == 0:
        batch.status = BatchStatus.FAILED.value
    elif batch.rejected_files > 0:
        batch.status = BatchStatus.PARTIAL_FAILURE.value
    else:
        batch.status = BatchStatus.PROCESSING.value if not sync else BatchStatus.COMPLETED.value
    db.commit()

    for inv_id in accepted_ids:
        dispatch_invoice_processing(
            invoice_id=inv_id,
            settings=settings,
            db=db,
            background_tasks=background_tasks,
            run_sync=sync,
        )

    if sync and batch.accepted_files > 0 and batch.rejected_files == 0:
        batch.status = BatchStatus.COMPLETED.value
        db.commit()

    return BatchUploadResponse(
        batch_id=batch.id,
        status=BatchStatus(batch.status),
        total_files=batch.total_files,
        accepted_count=batch.accepted_files,
        rejected_count=batch.rejected_files,
        results=results,
    )


@router.get("", response_model=InvoiceListResponse, summary="List invoices with filtering & pagination")
def list_invoices(
    status_filter: InvoiceStatus | None = Query(default=None, alias="status"),
    search: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> InvoiceListResponse:
    repo = InvoiceRepository(db)
    items, total = repo.list_invoices(
        status=status_filter,
        search=search,
        limit=limit,
        offset=offset,
    )
    return InvoiceListResponse(
        items=[_to_summary(inv) for inv in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{invoice_id}", response_model=InvoiceDetailResponse, summary="Get full invoice details")
def get_invoice(
    invoice_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> InvoiceDetailResponse:
    repo = InvoiceRepository(db)
    invoice = repo.get_by_id(invoice_id)
    if invoice is None:
        raise EntityNotFoundError(f"Invoice {invoice_id} not found.")
    return InvoiceDetailResponse.model_validate(invoice)


@router.get(
    "/{invoice_id}/document",
    summary="Serve original uploaded invoice document for side-by-side review",
)
def get_invoice_document(
    invoice_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> FileResponse:
    repo = InvoiceRepository(db)
    invoice = repo.get_by_id(invoice_id, include_relations=False)
    if invoice is None:
        raise EntityNotFoundError(f"Invoice {invoice_id} not found.")
    path = Path(invoice.storage_path)
    if not path.exists():
        raise EntityNotFoundError("Stored document file is missing.")
    return FileResponse(
        path=path,
        media_type=invoice.content_type,
        filename=invoice.filename,
        content_disposition_type="inline",
    )


@router.get(
    "/{invoice_id}/preview",
    summary="Render a PDF page or image as PNG for universal browser preview",
)
def get_invoice_preview(
    invoice_id: uuid.UUID,
    page: int = Query(default=1, ge=1),
    db: Session = Depends(get_db),
) -> Response:
    repo = InvoiceRepository(db)
    invoice = repo.get_by_id(invoice_id, include_relations=False)
    if invoice is None:
        raise EntityNotFoundError(f"Invoice {invoice_id} not found.")
    path = Path(invoice.storage_path)
    if not path.exists():
        raise EntityNotFoundError("Stored document file is missing.")

    if invoice.content_type != "application/pdf":
        return FileResponse(
            path=path,
            media_type=invoice.content_type,
            filename=invoice.filename,
            content_disposition_type="inline",
        )

    with pymupdf.open(str(path)) as doc:
        page_idx = min(max(page - 1, 0), max(doc.page_count - 1, 0))
        pixmap = doc.load_page(page_idx).get_pixmap(dpi=150, alpha=False)
        png_bytes = pixmap.tobytes("png")
    return Response(content=png_bytes, media_type="image/png")


@router.get(
    "/{invoice_id}/status",
    response_model=ProcessingStatusResponse,
    summary="Get processing status for an invoice",
)
def get_processing_status(
    invoice_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> ProcessingStatusResponse:
    repo = InvoiceRepository(db)
    invoice = repo.get_by_id(invoice_id, include_relations=False)
    if invoice is None:
        raise EntityNotFoundError(f"Invoice {invoice_id} not found.")
    return ProcessingStatusResponse(
        invoice_id=invoice.id,
        status=InvoiceStatus(invoice.status),
        processing_stage=invoice.processing_stage,
        overall_confidence=invoice.overall_confidence,
        error_message=invoice.error_message,
        updated_at=invoice.updated_at,
    )


@router.get(
    "/{invoice_id}/validation",
    response_model=list[ValidationIssueResponse],
    summary="Get deterministic validation results for an invoice",
)
def get_validation_results(
    invoice_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> list[ValidationIssueResponse]:
    repo = InvoiceRepository(db)
    invoice = repo.get_by_id(invoice_id)
    if invoice is None:
        raise EntityNotFoundError(f"Invoice {invoice_id} not found.")
    return [ValidationIssueResponse.model_validate(v) for v in invoice.validation_issues]


@router.get(
    "/{invoice_id}/audit",
    response_model=list[AuditLogResponse],
    summary="Get immutable audit history for an invoice",
)
def get_audit_history(
    invoice_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> list[AuditLogResponse]:
    repo = InvoiceRepository(db)
    invoice = repo.get_by_id(invoice_id)
    if invoice is None:
        raise EntityNotFoundError(f"Invoice {invoice_id} not found.")
    return [AuditLogResponse.model_validate(a) for a in invoice.audit_logs]


@router.patch(
    "/{invoice_id}",
    response_model=InvoiceDetailResponse,
    summary="Update extracted fields (Human-in-the-Loop) and re-validate deterministically",
)
def update_invoice_data(
    invoice_id: uuid.UUID,
    payload: InvoiceUpdateRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> InvoiceDetailResponse:
    repo = InvoiceRepository(db)
    service = InvoiceProcessingService(settings=settings, repository=repo)
    updated = service.update_extracted_data(invoice_id, payload)
    return InvoiceDetailResponse.model_validate(updated)


@router.post(
    "/{invoice_id}/approve",
    response_model=InvoiceDetailResponse,
    summary="Approve an invoice after validation and review",
)
def approve_invoice(
    invoice_id: uuid.UUID,
    payload: ReviewActionRequest = ReviewActionRequest(),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> InvoiceDetailResponse:
    repo = InvoiceRepository(db)
    service = InvoiceProcessingService(settings=settings, repository=repo)
    approved = service.approve_invoice(invoice_id, payload)
    return InvoiceDetailResponse.model_validate(approved)


@router.post(
    "/{invoice_id}/reject",
    response_model=InvoiceDetailResponse,
    summary="Reject an invoice with reviewer notes",
)
def reject_invoice(
    invoice_id: uuid.UUID,
    payload: ReviewActionRequest = ReviewActionRequest(),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> InvoiceDetailResponse:
    repo = InvoiceRepository(db)
    service = InvoiceProcessingService(settings=settings, repository=repo)
    rejected = service.reject_invoice(invoice_id, payload)
    return InvoiceDetailResponse.model_validate(rejected)


@router.post(
    "/{invoice_id}/reprocess",
    response_model=InvoiceDetailResponse,
    summary="Re-run OCR, extraction, and validation pipeline for an invoice",
)
def reprocess_invoice(
    invoice_id: uuid.UUID,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> InvoiceDetailResponse:
    repo = InvoiceRepository(db)
    service = InvoiceProcessingService(settings=settings, repository=repo)
    processed = service.process_invoice(invoice_id)
    return InvoiceDetailResponse.model_validate(processed)
