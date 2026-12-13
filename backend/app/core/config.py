"""Environment-based application configuration via Pydantic Settings."""

from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Central configuration loaded from environment variables and optional .env file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_name: str = "IntelliInvoice"
    app_version: str = "0.1.0"
    app_env: Literal["development", "test", "staging", "production"] = "development"
    debug: bool = True
    api_v1_prefix: str = "/api/v1"

    # Logging
    log_level: str = "INFO"
    log_format: Literal["console", "json"] = "console"

    # Database
    database_url: str = "sqlite:///./data/intelliinvoice.db"
    db_echo: bool = False

    # Storage & Ingestion
    storage_dir: Path = Path("./data/storage")
    max_upload_size_mb: int = Field(default=20, ge=1, le=200)
    allowed_extensions: list[str] = Field(default=["pdf", "png", "jpg", "jpeg"])

    # OCR & Processing
    tesseract_cmd: str = "D:/Tesseract-OCR/tesseract.exe"
    ocr_dpi: int = Field(default=300, ge=150, le=600)
    ocr_language: str = "eng+fas"
    min_digital_text_chars: int = 80

    # Validation & HITL Thresholds
    confidence_review_threshold: float = Field(default=0.75, ge=0.0, le=1.0)
    math_tolerance: Decimal = Decimal("0.02")

    # Background Processing (Celery / Redis)
    celery_broker_url: str = "redis://localhost:6379/0"
    celery_result_backend: str = "redis://localhost:6379/1"
    celery_task_always_eager: bool = True

    # CORS
    cors_origins: list[str] = Field(
        default=["http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:3000"]
    )

    @field_validator("allowed_extensions", mode="before")
    @classmethod
    def _parse_extensions(cls, value: str | list[str]) -> list[str]:
        if isinstance(value, str):
            return [ext.strip().lower().lstrip(".") for ext in value.split(",") if ext.strip()]
        return [ext.strip().lower().lstrip(".") for ext in value]

    @property
    def max_upload_size_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
