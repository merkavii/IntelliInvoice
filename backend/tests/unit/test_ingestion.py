"""Unit tests for DocumentIngestionService (magic bytes, size limits, corrupt files)."""

from io import BytesIO
from pathlib import Path

import pymupdf
from PIL import Image
import pytest
from sqlalchemy.orm import Session

from app.application.ingestion import DocumentIngestionService
from app.core.config import Settings
from app.core.exceptions import (
    CorruptFileError,
    FileTooLargeError,
    UnsupportedFileTypeError,
)
from app.infrastructure.database.repositories import InvoiceRepository
from app.infrastructure.storage.local import LocalStorageBackend


def _make_pdf_bytes(text: str = "Invoice #INV-100\nTotal: $100.00") -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), text)
    return doc.tobytes()


def _make_png_bytes(width: int = 200, height: int = 100) -> bytes:
    buf = BytesIO()
    Image.new("RGB", (width, height), color=(255, 255, 255)).save(buf, format="PNG")
    return buf.getvalue()


def test_ingest_valid_pdf_and_png(test_settings: Settings, db_session: Session) -> None:
    storage = LocalStorageBackend(test_settings.storage_dir)
    repo = InvoiceRepository(db_session)
    service = DocumentIngestionService(test_settings, storage, repo)

    pdf_inv = service.ingest_file("invoice_01.pdf", _make_pdf_bytes())
    png_inv = service.ingest_file("scan_02.png", _make_png_bytes())
    db_session.commit()

    assert pdf_inv.content_type == "application/pdf"
    assert pdf_inv.page_count == 1
    assert Path(pdf_inv.storage_path).exists()

    assert png_inv.content_type == "image/png"
    assert png_inv.page_count == 1
    assert Path(png_inv.storage_path).exists()


def test_reject_corrupt_fake_pdf_and_empty_file(
    test_settings: Settings, db_session: Session
) -> None:
    storage = LocalStorageBackend(test_settings.storage_dir)
    repo = InvoiceRepository(db_session)
    service = DocumentIngestionService(test_settings, storage, repo)

    with pytest.raises(CorruptFileError):
        service.ingest_file("empty.pdf", b"")

    with pytest.raises(CorruptFileError):
        service.ingest_file("fake.pdf", b"NOT A REAL PDF FILE")

    with pytest.raises(CorruptFileError):
        service.ingest_file("broken_header.pdf", b"%PDF-1.4\n%%corrupt-xref-payload")


def test_reject_unsupported_extension_and_oversized_file(
    test_settings: Settings, db_session: Session
) -> None:
    small_settings = test_settings.model_copy(update={"max_upload_size_mb": 1})
    storage = LocalStorageBackend(small_settings.storage_dir)
    repo = InvoiceRepository(db_session)
    service = DocumentIngestionService(small_settings, storage, repo)

    with pytest.raises(UnsupportedFileTypeError):
        service.ingest_file("script.exe", b"MZ\x90\x00")

    oversized = b"%PDF-" + (b"0" * (1024 * 1024 + 50))
    with pytest.raises(FileTooLargeError):
        service.ingest_file("huge.pdf", oversized)
