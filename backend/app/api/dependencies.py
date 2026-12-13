"""FastAPI dependency injection helpers."""

from fastapi import Depends
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.infrastructure.database.repositories import InvoiceRepository
from app.infrastructure.database.session import get_db


def get_app_settings() -> Settings:
    return get_settings()


def get_invoice_repository(db: Session = Depends(get_db)) -> InvoiceRepository:
    return InvoiceRepository(db)
