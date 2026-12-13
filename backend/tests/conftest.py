"""Pytest fixtures providing isolated test database and FastAPI TestClient."""

from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.infrastructure.database.base import Base
import app.infrastructure.database.models  # noqa: F401
from app.infrastructure.database.session import get_db
from app.main import create_app


@pytest.fixture()
def test_settings(tmp_path: Path) -> Settings:
    """Isolated settings pointing to temporary SQLite DB and storage directory."""
    db_file = tmp_path / "test_intelliinvoice.db"
    storage_dir = tmp_path / "storage"
    storage_dir.mkdir(parents=True, exist_ok=True)
    return Settings(
        app_env="test",
        debug=False,
        database_url=f"sqlite:///{db_file.as_posix()}",
        storage_dir=storage_dir,
        celery_task_always_eager=True,
        log_format="console",
    )


@pytest.fixture()
def db_session(test_settings: Settings) -> Generator[Session, None, None]:
    """Create fresh database tables per test and yield a SQLAlchemy session."""
    engine = create_engine(
        test_settings.database_url,
        connect_args={"check_same_thread": False},
        future=True,
    )
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture()
def client(test_settings: Settings, db_session: Session) -> Generator[TestClient, None, None]:
    """FastAPI TestClient with dependency overrides for settings and DB session."""
    app = create_app(settings_override=test_settings)

    def _override_get_db() -> Generator[Session, None, None]:
        yield db_session

    def _override_get_settings() -> Settings:
        return test_settings

    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_settings] = _override_get_settings

    with TestClient(app) as test_client:
        yield test_client
