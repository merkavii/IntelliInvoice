# IntelliInvoice — Architecture Overview

**IntelliInvoice** is an AI-powered intelligent invoice processing system designed with **Clean Architecture** and **Separation of Concerns**.

## Layer Architecture

```
backend/app/
├── domain/           # Core business schemas, enums, value objects, deterministic rules (zero framework coupling)
├── application/      # Use-cases: ingestion, extraction pipeline, deterministic validation, HITL review
├── infrastructure/   # Adapters: SQLAlchemy/PostgreSQL, Alembic, local storage, OCR/PDF engines, Celery/Redis
└── api/              # FastAPI REST endpoints, dependency injection, request/response serialization
```

### Key Architectural Principles

1. **Deterministic Financial Validation (LLM-Independent)**:
   All arithmetic checks (line-item `quantity * unit_price == line_total`, `sum(line_totals) == subtotal`, `subtotal + tax - discount == total`), duplicate invoice detection, and consistency rules are executed by pure, unit-tested Python code using `decimal.Decimal`—never delegated to an LLM.
2. **Multi-Stage Document Processing Pipeline**:
   - **Ingestion**: Magic-byte verification, extension/MIME validation, size enforcement, SHA-256 content hashing, corrupt file rejection.
   - **Document Processing & OCR**: Digital PDF text & table extraction first; automatic fallback to high-DPI page rendering + OpenCV preprocessing (deskew, adaptive thresholding, denoising) + Tesseract OCR with word-level bounding boxes and confidence scores.
   - **Layout-Aware Extraction**: Spatial & anchor-based extraction into strict Pydantic schemas with per-field confidence scoring.
   - **Validation & Scoring**: Deterministic rule engine generating structured `ValidationIssue` records (`error`, `warning`, `info`) and routing low-confidence or flagged invoices to Human-in-the-Loop (HITL) review.
3. **Human-in-the-Loop (HITL) & Audit Trail**:
   Every manual field correction, approval, or rejection records an immutable `AuditLog` entry capturing field name, old value, new value, actor, reason, and timestamp.
4. **Dual-Mode Execution (Production vs. Local)**:
   - Production: PostgreSQL + Redis + Celery Worker + Docker Compose.
   - Local development / CI: SQLite + FastAPI BackgroundTasks / Celery eager mode.
