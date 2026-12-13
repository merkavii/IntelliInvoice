"""SQLAlchemy engine and session lifecycle management."""

from collections.abc import Generator
from pathlib import Path

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.infrastructure.database.base import Base


def _ensure_sqlite_parent_dir(database_url: str) -> None:
    """Create parent directory for file-based SQLite databases if missing."""
    if database_url.startswith("sqlite:///") and not database_url.endswith(":memory:"):
        raw_path = database_url.removeprefix("sqlite:///")
        db_path = Path(raw_path)
        if not db_path.is_absolute():
            db_path = Path.cwd() / db_path
        db_path.parent.mkdir(parents=True, exist_ok=True)


def create_db_engine(settings: Settings | None = None) -> Engine:
    """Create configured SQLAlchemy engine for PostgreSQL or SQLite."""
    cfg = settings or get_settings()
    _ensure_sqlite_parent_dir(cfg.database_url)

    connect_args: dict[str, object] = {}
    engine_kwargs: dict[str, object] = {
        "echo": cfg.db_echo,
        "future": True,
    }

    if cfg.is_sqlite:
        connect_args["check_same_thread"] = False
    else:
        engine_kwargs["pool_pre_ping"] = True
        engine_kwargs["pool_size"] = 10
        engine_kwargs["max_overflow"] = 20

    engine = create_engine(cfg.database_url, connect_args=connect_args, **engine_kwargs)

    if cfg.is_sqlite:
        @event.listens_for(engine, "connect")
        def _set_sqlite_pragma(dbapi_connection: object, _connection_record: object) -> None:
            cursor = dbapi_connection.cursor()  # type: ignore[attr-defined]
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return engine


_engine: Engine | None = None
_SessionLocal: sessionmaker[Session] | None = None


def get_engine() -> Engine:
    """Return singleton SQLAlchemy engine."""
    global _engine
    if _engine is None:
        _engine = create_db_engine()
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    """Return singleton SQLAlchemy sessionmaker."""
    global _SessionLocal
    if _SessionLocal is None:
        _SessionLocal = sessionmaker(
            bind=get_engine(),
            autocommit=False,
            autoflush=False,
            expire_on_commit=False,
        )
    return _SessionLocal


def init_db() -> None:
    """Create database tables if they do not exist (used for local dev/tests; production uses Alembic)."""
    # Ensure all models are imported before metadata.create_all
    import app.infrastructure.database.models  # noqa: F401

    Base.metadata.create_all(bind=get_engine())


def check_db_health(session: Session) -> bool:
    """Verify database connectivity via lightweight query."""
    try:
        session.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a scoped SQLAlchemy session."""
    factory = get_session_factory()
    db = factory()
    try:
        yield db
    finally:
        db.close()
