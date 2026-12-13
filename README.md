# IntelliInvoice

**AI-Powered Intelligent Invoice Processing System**

IntelliInvoice is a full-stack intelligent invoice processing system built with **Clean Architecture**. It ingests digital and scanned PDFs as well as PNG/JPG invoice images, extracts structured financial entities and line items via a hybrid PDF + OpenCV + Tesseract OCR pipeline, verifies every invoice through an LLM-independent deterministic validation engine (`Decimal` arithmetic, duplicate detection, completeness & consistency checks, and per-field confidence scoring), and provides a Human-in-the-Loop (HITL) review workbench with immutable audit history.

## Project Structure

```
IntelliInvoice/
├── backend/
│   ├── app/
│   │   ├── core/            # Env-based Settings, structlog logging, exception hierarchy
│   │   ├── domain/          # Pure schemas, enums, and ports (OCR, Extraction, Storage)
│   │   ├── application/     # Ingestion, Extraction, Deterministic Validation, HITL Pipeline
│   │   ├── infrastructure/  # SQLAlchemy 2.0 ORM, Alembic, Local Storage, OpenCV/Tesseract/PyMuPDF, Celery
│   │   └── api/v1/          # FastAPI REST endpoints
│   ├── alembic/             # Database migrations (PostgreSQL & SQLite compatible)
│   └── tests/               # Unit & integration tests
├── frontend/                # React + TypeScript + Vite + Tailwind CSS dashboard (Dark Mode + HITL)
├── docker/                  # Production Dockerfiles, Nginx reverse proxy, & docker-compose.yml
└── docs/                    # Architecture & ADR documentation
```

## Local Development

### 1. Backend
```powershell
cd backend
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```
API docs: `http://localhost:8000/docs`

### 2. Frontend
```powershell
cd frontend
npm run dev
```
Dashboard: `http://localhost:5173`

### 3. Running Tests & Build
```powershell
# Backend unit & integration tests
cd backend
.\.venv\Scripts\python.exe -m pytest

# Frontend type-check & production build
cd frontend
npm run build
```

## Production Deployment (Docker Compose)
```powershell
docker compose -f docker/docker-compose.yml up --build
```
Starts PostgreSQL 16, Redis 7, FastAPI backend, Celery worker, and Nginx-served React frontend (`http://localhost:3000`).

## REST API Endpoints (`/api/v1`)
- `GET /health` — Service, database, and OCR engine readiness
- `GET /stats` — Processing metrics, approved volume, mean confidence
- `POST /invoices/upload` — Single file upload (with magic-byte & corruption validation)
- `POST /invoices/batch` — Batch upload with per-file error isolation
- `GET /invoices` — Paginated invoice list with status & search filters
- `GET /invoices/{id}` — Full invoice details, line items, validation issues, audit trail
- `GET /invoices/{id}/document` — Original PDF/image document stream for HITL preview
- `GET /invoices/{id}/status` — Processing stage & status telemetry
- `GET /invoices/{id}/validation` — Deterministic validation issues
- `GET /invoices/{id}/audit` — Immutable audit log history
- `PATCH /invoices/{id}` — Update extracted fields/line items & re-run deterministic validation
- `POST /invoices/{id}/approve` — Approve invoice (blocked if unresolved `error` issues exist)
- `POST /invoices/{id}/reject` — Reject invoice with reviewer notes
- `POST /invoices/{id}/reprocess` — Re-run OCR, extraction, and validation
