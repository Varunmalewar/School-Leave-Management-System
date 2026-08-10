"""Teacher persistence model."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import Boolean, CheckConstraint, String, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, CreatedAtMixin

if TYPE_CHECKING:
    from app.models.leave_record import LeaveRecord


class Teacher(CreatedAtMixin, Base):
    """A teacher identified uniquely by their normalized WhatsApp number."""

    __tablename__ = "teachers"
    __table_args__ = (
        CheckConstraint("length(trim(name)) > 0", name="ck_teachers_name_not_blank"),
        CheckConstraint("length(trim(phone_number)) > 0", name="ck_teachers_phone_not_blank"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    phone_number: Mapped[str] = mapped_column(String(32), unique=True, index=True, nullable=False)
    department: Mapped[str | None] = mapped_column(String(120), nullable=True)
    active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    leave_records: Mapped[list[LeaveRecord]] = relationship(
        back_populates="teacher", passive_deletes=True
    )
