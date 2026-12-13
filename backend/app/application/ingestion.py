"""Document ingestion service: validation, corrupt-file checks, hashing, and persistence."""

import hashlib
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

import pymupdf
from PIL import Image, UnidentifiedImageError

from app.core.config import Settings
from app.core.exceptions import (
    CorruptFileError,
    FileTooLargeError,
    UnsupportedFileTypeError,
)
from app.core.logging import get_logger
from app.domain.enums import InvoiceStatus
from app.domain.interfaces import StorageBackend
from app.infrastructure.database.models import Invoice
from app.infrastructure.database.repositories import InvoiceRepository

logger = get_logger(__name__)

_EXTENSION_ALIASES = {"jpeg": "jpg"}
_MAGIC_SIGNATURES = {
    "pdf": (b"%PDF-",),
    "png": (b"\x89PNG\r\n\x1a\n",),
    "jpg": (b"\xff\xd8\xff",),
}
_CANONICAL_CONTENT_TYPES = {
    "pdf": "application/pdf",
    "png": "image/png",
    "jpg": "image/jpeg",
}


@dataclass(slots=True)
class ValidatedUpload:
    """Verified binary payload ready for storage and persistence."""

    safe_filename: str
    extension: str
    content_type: str
    content: bytes
    file_size_bytes: int
    file_hash: str
    page_count: int


class DocumentIngestionService:
    """Validates raw uploaded documents and persists them securely."""

    def __init__(
        self,
        settings: Settings,
        storage: StorageBackend,
        repository: InvoiceRepository,
    ) -> None:
        self.settings = settings
        self.storage = storage
        self.repository = repository

    @staticmethod
    def _sanitize_filename(raw_name: str | None) -> str:
        name = Path(raw_name or "invoice").name.strip()
        if not name:
            return "invoice"
        # Replace potentially unsafe characters while preserving extension
        cleaned = "".join(ch if ch.isalnum() or ch in "._- " else "_" for ch in name)
        return cleaned[:255] or "invoice"

    def _validate_extension(self, filename: str) -> str:
        ext = Path(filename).suffix.lower().lstrip(".")
        normalized = _EXTENSION_ALIASES.get(ext, ext)
        allowed = {_EXTENSION_ALIASES.get(e, e) for e in self.settings.allowed_extensions}
        if not normalized or normalized not in allowed:
            raise UnsupportedFileTypeError(
                f"Unsupported file extension '.{ext or 'none'}'. Allowed: {sorted(allowed)}.",
                details={"filename": filename, "extension": ext},
            )
        return normalized

    @staticmethod
    def _verify_magic_and_integrity(content: bytes, extension: str, filename: str) -> int:
        signatures = _MAGIC_SIGNATURES.get(extension, ())
        if not any(content.startswith(sig) for sig in signatures):
            raise CorruptFileError(
                f"File '{filename}' header does not match expected {extension.upper()} format.",
                details={"filename": filename, "extension": extension},
            )

        if extension == "pdf":
            try:
                with pymupdf.open(stream=content, filetype="pdf") as doc:
                    page_count = doc.page_count
                    if page_count < 1:
                        raise CorruptFileError(
                            f"PDF '{filename}' contains zero pages.",
                            details={"filename": filename},
                        )
                    # Force-load first page to detect truncated cross-reference tables
                    doc.load_page(0).get_text("text")
                    return page_count
            except CorruptFileError:
                raise
            except Exception as exc:
                raise CorruptFileError(
                    f"Corrupt or unreadable PDF '{filename}': {exc}",
                    details={"filename": filename},
                ) from exc

        # PNG / JPG image integrity check
        try:
            with Image.open(BytesIO(content)) as img:
                img.verify()
            with Image.open(BytesIO(content)) as img:
                img.load()
                if img.width < 10 or img.height < 10:
                    raise CorruptFileError(
                        f"Image '{filename}' dimensions ({img.width}x{img.height}) are too small."
                    )
            return 1
        except CorruptFileError:
            raise
        except (UnidentifiedImageError, OSError, ValueError) as exc:
            raise CorruptFileError(
                f"Corrupt or unreadable image '{filename}': {exc}",
                details={"filename": filename},
            ) from exc

    def validate_upload(self, filename: str | None, content: bytes) -> ValidatedUpload:
        """Perform size, extension, magic-byte, and structural integrity checks."""
        safe_name = self._sanitize_filename(filename)
        if not content:
            raise CorruptFileError(
                f"Uploaded file '{safe_name}' is empty (0 bytes).",
                details={"filename": safe_name},
            )

        size_bytes = len(content)
        if size_bytes > self.settings.max_upload_size_bytes:
            raise FileTooLargeError(
                f"File '{safe_name}' ({size_bytes} bytes) exceeds limit of "
                f"{self.settings.max_upload_size_mb} MB.",
                details={
                    "filename": safe_name,
                    "size_bytes": size_bytes,
                    "max_bytes": self.settings.max_upload_size_bytes,
                },
            )

        extension = self._validate_extension(safe_name)
        page_count = self._verify_magic_and_integrity(content, extension, safe_name)
        file_hash = hashlib.sha256(content).hexdigest()
        content_type = _CANONICAL_CONTENT_TYPES[extension]

        return ValidatedUpload(
            safe_filename=safe_name,
            extension=extension,
            content_type=content_type,
            content=content,
            file_size_bytes=size_bytes,
            file_hash=file_hash,
            page_count=page_count,
        )

    def ingest_file(
        self,
        filename: str | None,
        content: bytes,
        *,
        batch_id=None,
    ) -> Invoice:
        """Validate, store, and register a new invoice document in the database."""
        validated = self.validate_upload(filename, content)
        stored_path = self.storage.save(
            validated.content,
            validated.file_hash,
            validated.extension,
        )
        invoice = self.repository.create_invoice(
            batch_id=batch_id,
            filename=validated.safe_filename,
            content_type=validated.content_type,
            file_size_bytes=validated.file_size_bytes,
            file_hash=validated.file_hash,
            storage_path=str(stored_path),
            status=InvoiceStatus.PENDING,
            processing_stage="ingested",
        )
        invoice.page_count = validated.page_count
        self.repository.add_audit_log(
            invoice_id=invoice.id,
            action="ingested",
            actor="system",
            new_value=validated.safe_filename,
            reason=f"SHA-256={validated.file_hash[:12]}",
        )
        logger.info(
            "document_ingested",
            invoice_id=str(invoice.id),
            filename=validated.safe_filename,
            size_bytes=validated.file_size_bytes,
            page_count=validated.page_count,
        )
        return invoice
