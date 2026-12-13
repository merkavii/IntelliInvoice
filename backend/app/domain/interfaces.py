"""Domain ports (Protocols) enabling dependency inversion across layers."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from app.domain.enums import DocumentType
from app.domain.schemas import ExtractedInvoiceData


@dataclass(slots=True)
class OCRWord:
    """Single recognized word with spatial bounding box and OCR confidence."""

    text: str
    x: float
    y: float
    width: float
    height: float
    confidence: float
    page_number: int = 1


@dataclass(slots=True)
class ProcessedPage:
    """Normalized page representation combining text, layout words, and table hints."""

    page_number: int
    width: float
    height: float
    raw_text: str
    words: list[OCRWord] = field(default_factory=list)
    tables: list[list[list[str]]] = field(default_factory=list)
    is_scanned: bool = False
    mean_confidence: float = 1.0


@dataclass(slots=True)
class ProcessedDocument:
    """Multi-page processed document output passed to the Extraction layer."""

    document_type: DocumentType
    page_count: int
    pages: list[ProcessedPage]
    combined_text: str
    mean_ocr_confidence: float


class StorageBackend(Protocol):
    """Port for secure binary document storage."""

    def save(self, content: bytes, file_hash: str, extension: str) -> Path:
        """Persist raw document bytes safely and return storage path."""
        ...

    def load(self, storage_path: str | Path) -> bytes:
        """Read document bytes from storage."""
        ...

    def delete(self, storage_path: str | Path) -> None:
        """Remove stored file if present."""
        ...


class DocumentProcessor(Protocol):
    """Port for PDF/Image decoding, preprocessing, and OCR."""

    def process(self, file_path: Path, extension: str) -> ProcessedDocument:
        """Extract text, words, bounding boxes, and table structures from a document."""
        ...


class InvoiceExtractor(Protocol):
    """Port for converting processed document pages into canonical invoice schemas."""

    def extract(self, document: ProcessedDocument) -> ExtractedInvoiceData:
        """Parse structured fields and line items with per-field confidence scores."""
        ...
