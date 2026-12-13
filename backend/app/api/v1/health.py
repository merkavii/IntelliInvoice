"""Health and readiness endpoints."""

import shutil
from pathlib import Path

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.domain.schemas import HealthResponse
from app.infrastructure.database.session import check_db_health, get_db

router = APIRouter(prefix="/health", tags=["Health"])


def _check_tesseract(tesseract_cmd: str) -> str:
    path = Path(tesseract_cmd)
    if path.exists() or shutil.which(tesseract_cmd):
        return "available"
    return "unavailable"


@router.get("", response_model=HealthResponse, summary="Liveness & dependency health check")
def health_check(
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> HealthResponse:
    """Return service status along with database and OCR engine availability."""
    db_ok = check_db_health(db)
    ocr_status = _check_tesseract(settings.tesseract_cmd)

    if not db_ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return HealthResponse(
        status="healthy" if db_ok else "degraded",
        app_name=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
        database="connected" if db_ok else "disconnected",
        ocr_engine=ocr_status,
        details={
            "database_dialect": "sqlite" if settings.is_sqlite else "postgresql",
            "celery_eager": settings.celery_task_always_eager,
        },
    )
