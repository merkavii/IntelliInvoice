"""Domain and application exception hierarchy."""

from typing import Any


class IntelliInvoiceError(Exception):
    """Base exception for all IntelliInvoice errors."""

    status_code: int = 500
    error_code: str = "internal_error"

    def __init__(
        self,
        message: str,
        *,
        error_code: str | None = None,
        status_code: int | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        if error_code is not None:
            self.error_code = error_code
        if status_code is not None:
            self.status_code = status_code
        self.details = details or {}


class FileIngestionError(IntelliInvoiceError):
    status_code = 400
    error_code = "file_ingestion_error"


class UnsupportedFileTypeError(FileIngestionError):
    status_code = 415
    error_code = "unsupported_file_type"


class FileTooLargeError(FileIngestionError):
    status_code = 413
    error_code = "file_too_large"


class CorruptFileError(FileIngestionError):
    status_code = 422
    error_code = "corrupt_file"


class EntityNotFoundError(IntelliInvoiceError):
    status_code = 404
    error_code = "entity_not_found"


class InvalidStateTransitionError(IntelliInvoiceError):
    status_code = 409
    error_code = "invalid_state_transition"


class ExtractionError(IntelliInvoiceError):
    status_code = 422
    error_code = "extraction_failed"
