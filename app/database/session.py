"""Database engine, unit-of-work session factory, and FastAPI dependency."""

from collections.abc import Generator

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings


def _engine_options(database_url: str) -> dict[str, object]:
    """Return dialect-specific engine options without leaking them into models."""
    if database_url.startswith("sqlite"):
        return {"connect_args": {"check_same_thread": False}}
    return {"pool_pre_ping": True}


def create_database_engine(database_url: str | None = None) -> Engine:
    """Create an engine suitable for either SQLite development or PostgreSQL."""
    url = database_url or get_settings().database_url
    return create_engine(url, **_engine_options(url))


engine = create_database_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def get_db_session() -> Generator[Session, None, None]:
    """Provide one transactional SQLAlchemy session per request."""
    session = SessionLocal()
    try:
        yield session
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
