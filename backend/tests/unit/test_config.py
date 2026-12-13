"""Unit tests for configuration and exception definitions."""

from decimal import Decimal

from app.core.config import Settings
from app.core.exceptions import CorruptFileError, FileTooLargeError


def test_settings_defaults_and_computed_properties() -> None:
    settings = Settings(
        database_url="sqlite:///./data/test.db",
        max_upload_size_mb=15,
        allowed_extensions="pdf, PNG, jpg",
    )
    assert settings.is_sqlite is True
    assert settings.max_upload_size_bytes == 15 * 1024 * 1024
    assert settings.allowed_extensions == ["pdf", "png", "jpg"]
    assert settings.math_tolerance == Decimal("0.02")


def test_postgres_url_detection() -> None:
    settings = Settings(
        database_url="postgresql+psycopg://user:pass@localhost:5432/intelliinvoice"
    )
    assert settings.is_sqlite is False


def test_custom_exceptions_carry_status_and_code() -> None:
    err1 = FileTooLargeError("File exceeds 20MB", details={"size": 25})
    assert err1.status_code == 413
    assert err1.error_code == "file_too_large"
    assert err1.details == {"size": 25}

    err2 = CorruptFileError("Broken PDF header")
    assert err2.status_code == 422
    assert err2.error_code == "corrupt_file"
