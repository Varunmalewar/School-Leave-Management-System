from datetime import date, time

import pytest
from app.database.base import Base
from app.models.enums import LeaveEventType
from app.models.holiday import Holiday
from app.models.leave_record import LeaveRecord
from app.models.teacher import Teacher
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session


@pytest.fixture
def session() -> Session:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as database_session:
        yield database_session


def test_teacher_leave_relationship_and_enum_persistence(session: Session) -> None:
    teacher = Teacher(name="Anita Rao", phone_number="+919876543210", department="Science")
    record = LeaveRecord(
        teacher=teacher,
        leave_date=date(2026, 8, 6),
        event_type=LeaveEventType.LATE_COMING,
        arrival_time=time(12, 0),
        reason="Doctor appointment",
        original_message="I'll come at 12 PM.",
    )
    session.add(record)
    session.commit()

    stored = session.get(LeaveRecord, record.id)
    assert stored is not None
    assert stored.teacher.phone_number == "+919876543210"
    assert stored.event_type is LeaveEventType.LATE_COMING
    assert stored.created_at.tzinfo is not None


def test_duplicate_teacher_leave_event_is_rejected(session: Session) -> None:
    teacher = Teacher(name="Anita Rao", phone_number="+919876543210")
    session.add(teacher)
    session.flush()
    session.add_all(
        [
            LeaveRecord(
                teacher_id=teacher.id,
                leave_date=date(2026, 8, 6),
                event_type=LeaveEventType.HALF_LEAVE,
                original_message="Half leave today",
            ),
            LeaveRecord(
                teacher_id=teacher.id,
                leave_date=date(2026, 8, 6),
                event_type=LeaveEventType.HALF_LEAVE,
                original_message="Half leave today",
            ),
        ]
    )

    with pytest.raises(IntegrityError):
        session.commit()


def test_holiday_date_is_unique(session: Session) -> None:
    session.add_all(
        [
            Holiday(holiday_date=date(2026, 8, 15), reason="Independence Day"),
            Holiday(holiday_date=date(2026, 8, 15), reason="Duplicate"),
        ]
    )

    with pytest.raises(IntegrityError):
        session.commit()
