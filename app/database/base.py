"""SQLAlchemy declarative base and common persistence primitives."""

from datetime import UTC, datetime

from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.database.types import UTCDateTime


def utc_now() -> datetime:
    """Return an aware UTC timestamp for application-managed audit fields."""
    return datetime.now(UTC)


class Base(DeclarativeBase):
    """Base class from which all database models inherit."""


class CreatedAtMixin:
    """Add an immutable creation timestamp to auditable entities."""

    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now)
