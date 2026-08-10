"""Leave-event persistence model."""

from __future__ import annotations

from datetime import date, time
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, Date, ForeignKey, Text, Time, UniqueConstraint
from sqlalchemy import Enum as SqlEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, CreatedAtMixin
from app.models.enums import LeaveEventType

if TYPE_CHECKING:
    from app.models.teacher import Teacher


class LeaveRecord(CreatedAtMixin, Base):
    """An immutable attendance exception received from an identified teacher."""

    __tablename__ = "leave_records"
    __table_args__ = (
        UniqueConstraint(
            "teacher_id", "date", "event_type", name="uq_leave_records_teacher_date_type"
        ),
        CheckConstraint(
            "length(trim(original_message)) > 0", name="ck_leave_records_message_not_blank"
        ),
        CheckConstraint(
            "event_type IN ('full_leave', 'half_leave', 'quarter_leave', "
            "'late_coming', 'early_leaving')",
            name="ck_leave_records_event_type_valid",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    teacher_id: Mapped[int] = mapped_column(
        ForeignKey("teachers.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    leave_date: Mapped[date] = mapped_column("date", Date, nullable=False, index=True)
    event_type: Mapped[LeaveEventType] = mapped_column(
        SqlEnum(
            LeaveEventType,
            name="leave_event_type",
            native_enum=False,
            create_constraint=False,
            values_callable=lambda enum: [item.value for item in enum],
        ),
        nullable=False,
    )
    arrival_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    original_message: Mapped[str] = mapped_column(Text, nullable=False)
    teacher: Mapped[Teacher] = relationship(back_populates="leave_records")
