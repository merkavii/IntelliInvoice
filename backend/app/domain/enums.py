"""Domain enumerations for invoice lifecycle, validation, and document types."""

from enum import StrEnum


class InvoiceStatus(StrEnum):
    """Lifecycle states of an invoice through ingestion, extraction, validation, and HITL."""

    PENDING = "pending"
    PROCESSING = "processing"
    NEEDS_REVIEW = "needs_review"
    VALIDATED = "validated"
    APPROVED = "approved"
    REJECTED = "rejected"
    FAILED = "failed"


class DocumentType(StrEnum):
    """Supported physical document classifications."""

    PDF_DIGITAL = "pdf_digital"
    PDF_SCANNED = "pdf_scanned"
    IMAGE_PNG = "image_png"
    IMAGE_JPG = "image_jpg"


class ValidationSeverity(StrEnum):
    """Severity levels emitted by the deterministic validation engine."""

    ERROR = "error"
    WARNING = "warning"
    INFO = "info"


class BatchStatus(StrEnum):
    """Processing status for multi-file batch uploads."""

    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    PARTIAL_FAILURE = "partial_failure"
    FAILED = "failed"
