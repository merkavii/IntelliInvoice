"""FastAPI application entrypoint, lifespan hooks, and global exception handlers."""

from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1.router import api_v1_router
from app.core.config import Settings, get_settings
from app.core.exceptions import IntelliInvoiceError
from app.core.logging import configure_logging, get_logger
from app.infrastructure.database.session import init_db


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Initialize logging, storage directory, and database schema on startup."""
    settings = get_settings()
    configure_logging(settings)
    logger = get_logger("app.main")

    settings.storage_dir.mkdir(parents=True, exist_ok=True)
    init_db()
    logger.info(
        "application_started",
        app_name=settings.app_name,
        environment=settings.app_env,
        database="sqlite" if settings.is_sqlite else "postgresql",
    )
    yield
    logger.info("application_stopped")


def create_app(settings_override: Settings | None = None) -> FastAPI:
    """Application factory enabling isolated test instances."""
    settings = settings_override or get_settings()
    configure_logging(settings)

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="AI-Powered Intelligent Invoice Processing System",
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(IntelliInvoiceError)
    async def intelliinvoice_exception_handler(
        _request: Request, exc: IntelliInvoiceError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": exc.error_code,
                "message": exc.message,
                "details": exc.details,
            },
        )

    app.include_router(api_v1_router, prefix=settings.api_v1_prefix)
    return app


app = create_app()
