"""Leave-record ingestion, listing, and retrieval use cases."""

from datetime import date

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.enums import LeaveEventType
from app.models.holiday import Holiday
from app.models.leave_record import LeaveRecord
from app.models.teacher import Teacher
from app.schemas.leave_record import LeaveRecordIngest
from app.services.errors import (
    DuplicateLeaveRecordError,
    NotFoundError,
    SchoolClosedError,
    TeacherNotActiveError,
)
from app.services.message_parser import parse_message


class LeaveRecordService:
    """Encapsulate leave-ingestion and retrieval rules outside the HTTP layer."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def ingest_message(self, data: LeaveRecordIngest) -> LeaveRecord:
        """Parse and persist one leave message under the attendance-exception rules.

        The reported date must be a working day (not a Sunday or a configured
        holiday) and the teacher must not already have the same event type on
        that date.
        """
        teacher = self._resolve_active_teacher(data.phone_number)
        parsed = parse_message(data.original_message, received_at=data.received_at)
        self._ensure_school_is_open(parsed.target_date)
        self._ensure_no_duplicate(teacher.id, parsed.target_date, parsed.event_type)

        record = LeaveRecord(
            teacher_id=teacher.id,
            leave_date=parsed.target_date,
            event_type=parsed.event_type,
            arrival_time=parsed.arrival_time,
            reason=parsed.reason,
            original_message=data.original_message,
        )
        self._session.add(record)
        self._commit_or_raise_duplicate()
        self._session.refresh(record)
        return record

    def list_records(
        self,
        *,
        teacher_id: int | None,
        event_type: LeaveEventType | None,
        start_date: date | None,
        end_date: date | None,
        offset: int,
        limit: int,
    ) -> tuple[list[LeaveRecord], int]:
        """List persisted leave records with optional filters, newest first."""
        filters = []
        if teacher_id is not None:
            filters.append(LeaveRecord.teacher_id == teacher_id)
        if event_type is not None:
            filters.append(LeaveRecord.event_type == event_type)
        if start_date is not None:
            filters.append(LeaveRecord.leave_date >= start_date)
        if end_date is not None:
            filters.append(LeaveRecord.leave_date <= end_date)

        statement = (
            select(LeaveRecord)
            .where(*filters)
            .order_by(LeaveRecord.leave_date.desc(), LeaveRecord.id.desc())
        )
        count_statement = select(func.count()).select_from(LeaveRecord).where(*filters)
        records = list(self._session.scalars(statement.offset(offset).limit(limit)))
        total = self._session.scalar(count_statement) or 0
        return records, total

    def get_record(self, record_id: int) -> LeaveRecord:
        """Return one leave record by identifier or raise a domain error."""
        record = self._session.get(LeaveRecord, record_id)
        if record is None:
            raise NotFoundError
        return record

    def _resolve_active_teacher(self, phone_number: str) -> Teacher:
        statement = select(Teacher).where(Teacher.phone_number == phone_number)
        teacher = self._session.scalar(statement)
        if teacher is None:
            raise NotFoundError
        if not teacher.active:
            raise TeacherNotActiveError
        return teacher

    def _ensure_school_is_open(self, leave_date: date) -> None:
        if leave_date.weekday() == 6:  # Sunday
            raise SchoolClosedError
        holiday = self._session.scalar(
            select(Holiday.id).where(Holiday.holiday_date == leave_date)
        )
        if holiday is not None:
            raise SchoolClosedError

    def _ensure_no_duplicate(
        self, teacher_id: int, leave_date: date, event_type: LeaveEventType
    ) -> None:
        statement = (
            select(LeaveRecord.id)
            .where(LeaveRecord.teacher_id == teacher_id)
            .where(LeaveRecord.leave_date == leave_date)
            .where(LeaveRecord.event_type == event_type)
        )
        if self._session.scalar(statement) is not None:
            raise DuplicateLeaveRecordError

    def _commit_or_raise_duplicate(self) -> None:
        try:
            self._session.commit()
        except IntegrityError as error:
            self._session.rollback()
            raise DuplicateLeaveRecordError from error
