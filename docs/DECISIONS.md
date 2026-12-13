# Architectural Decision Records (ADRs)

## ADR-001: Clean Architecture & Modular Monolith
- **Decision**: Organize the backend into `domain`, `application`, `infrastructure`, and `api` layers inside a clean modular monolith (`backend/app`).
- **Rationale**: Keeps business logic (extraction schemas, financial validation, confidence scoring) decoupled from FastAPI, SQLAlchemy, and Celery, making unit testing fast and deterministic without requiring live DB or Redis.

## ADR-002: `decimal.Decimal` for All Financial Fields
- **Decision**: Represent monetary quantities, unit prices, taxes, discounts, subtotals, and totals with `Decimal` (stored as `Numeric(14, 4)` in SQL/PostgreSQL).
- **Rationale**: Avoids binary floating-point rounding drift (`0.1 + 0.2 != 0.3`) in financial reconciliation checks.

## ADR-003: Dual-Mode Database & Queue Configuration
- **Decision**: Use SQLAlchemy 2.0 + Alembic configured via `DATABASE_URL` (supporting both PostgreSQL via `psycopg` and SQLite for local dev/tests), and Celery with eager/in-process fallback when Redis is absent.
- **Rationale**: Ensures zero-friction local execution and deterministic CI testing while preserving production readiness for PostgreSQL + Redis + Celery.

## ADR-004: Local-First OCR & Layout Extraction Pipeline
- **Decision**: Combine `PyMuPDF` + `pdfplumber` for digital PDFs with `OpenCV` preprocessing + `Tesseract 5` (word bounding boxes & confidences) for scanned PDFs and images, paired with deterministic spatial/anchor extraction.
- **Rationale**: Eliminates external API key dependencies and cost, works offline/locally, produces reproducible per-word confidence scores, and keeps the extractor interface swappable for Vision/LayoutLM models in the future.
