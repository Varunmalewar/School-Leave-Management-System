"""School holiday persistence model."""

from datetime import date

from sqlalchemy import CheckConstraint, Date, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, CreatedAtMixin


class Holiday(CreatedAtMixin, Base):
    """A configured closure date; Sundays are enforced in the service layer."""

    __tablename__ = "holidays"
    __table_args__ = (
        CheckConstraint("length(trim(reason)) > 0", name="ck_holidays_reason_not_blank"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    holiday_date: Mapped[date] = mapped_column(Date, unique=True, index=True, nullable=False)
    reason: Mapped[str] = mapped_column(String(255), nullable=False)
