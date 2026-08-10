"""Service tests for the WhatsApp bot end-to-end flow."""

from datetime import UTC, date, datetime

import pytest
from app.database.base import Base
from app.models.enums import LeaveEventType
from app.models.holiday import Holiday
from app.models.leave_record import LeaveRecord
from app.models.teacher import Teacher
from app.schemas.leave_record import LeaveRecordIngest
from app.services.whatsapp import WhatsAppBotService
from app.whatsapp.providers import WhatsAppProvider
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

# Friday, 2026-08-07 in UTC.
RECEIVED_AT = datetime(2026, 8, 7, 9, 0, tzinfo=UTC)
PHONE = "+919876543210"


def _seed_reference_data(session: Session) -> None:
    """Create the reference teacher and a future holiday.

    The holiday sits on Saturday 2026-08-15 so Sunday and holiday closure
    rules can be exercised independently in the tests.
    """
    session.add(Teacher(name="Anita Rao", phone_number=PHONE, department="Science"))
    session.add(Holiday(holiday_date=date(2026, 8, 15), reason="Independence Day"))
    session.commit()


class RecordingProvider(WhatsAppProvider):
    """Test adapter that records outbound messages instead of sending."""

    def __init__(self) -> None:
        self.sent: list[tuple[str, str]] = []

    def send_message(self, phone_number: str, body: str) -> None:
        self.sent.append((phone_number, body))


@pytest.fixture
def session() -> Session:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    testing_session = sessionmaker(bind=engine, expire_on_commit=False)
    with testing_session() as session:
        yield session
    engine.dispose()


def _ingest_data(message: str, phone_number: str = PHONE) -> LeaveRecordIngest:
    return LeaveRecordIngest(
        phone_number=phone_number,
        original_message=message,
        received_at=RECEIVED_AT,
    )


def test_valid_message_creates_record_and_replies(session: Session) -> None:
    _seed_reference_data(session)
    provider = RecordingProvider()
    bot = WhatsAppBotService(session=session, provider=provider)

    result = bot.handle_inbound(_ingest_data("Half leave today"))

    assert result.status == "processed"
    assert result.record_id is not None
    assert "Half leave recorded for today" in result.reply
    assert result.reply.endswith(".") or "Recorded" in result.reply

    record = session.get(LeaveRecord, result.record_id)
    assert record is not None
    assert record.event_type == LeaveEventType.HALF_LEAVE
    assert record.leave_date == RECEIVED_AT.date()

    assert provider.sent == [(PHONE, result.reply)]


def test_sunday_message_is_rejected_with_friendly_reply(session: Session) -> None:
    _seed_reference_data(session)
    provider = RecordingProvider()
    bot = WhatsAppBotService(session=session, provider=provider)

    sunday = datetime(2026, 8, 9, 9, 0, tzinfo=UTC)
    result = bot.handle_inbound(
        LeaveRecordIngest(
            phone_number=PHONE,
            original_message="Full leave today",
            received_at=sunday,
        )
    )

    assert result.status == "processed"
    assert result.record_id is None
    assert "school is closed" in result.reply.lower()
    assert provider.sent and provider.sent[0][1] == result.reply
    assert session.scalar(select(LeaveRecord)) is None


def test_unknown_teacher_gets_registration_reply(session: Session) -> None:
    provider = RecordingProvider()
    bot = WhatsAppBotService(session=session, provider=provider)

    result = bot.handle_inbound(_ingest_data("Full leave today"))

    assert result.record_id is None
    assert "not registered" in result.reply
    assert "school office" in result.reply
    assert session.scalar(select(LeaveRecord)) is None
