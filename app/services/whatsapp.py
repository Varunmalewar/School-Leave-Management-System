"""WhatsApp web bot orchestration: ingest inbound messages and reply friendly.

The bot is a thin wrapper over the existing leave-ingestion pipeline. It
builds a :class:`LeaveRecordIngest` from the bridge payload, delegates to
:class:`LeaveRecordService`, and turns each domain outcome into a short
friendly reply that the bridge delivers back to the teacher. A single leave
record is created at most once; on Sunday or holiday closures the teacher is
told the school is closed instead of a record being created.
"""

from datetime import UTC, date, datetime, time, timedelta

from app.models.enums import LeaveEventType
from app.models.leave_record import LeaveRecord
from app.schemas.leave_record import LeaveRecordIngest
from app.schemas.whatsapp import WhatsAppWebhookResponse
from app.services.errors import (
    DuplicateLeaveRecordError,
    NotFoundError,
    SchoolClosedError,
    TeacherNotActiveError,
)
from app.services.leave_records import LeaveRecordService
from app.whatsapp.providers import WhatsAppProvider

_EVENT_LABELS: dict[LeaveEventType, str] = {
    LeaveEventType.FULL_LEAVE: "Full leave",
    LeaveEventType.HALF_LEAVE: "Half leave",
    LeaveEventType.QUARTER_LEAVE: "Quarter leave",
    LeaveEventType.LATE_COMING: "Late coming",
    LeaveEventType.EARLY_LEAVING: "Early leaving",
}

_UNKNOWN_TEACHER_REPLY = (
    "Sorry, this WhatsApp number is not registered with us. "
    "Please contact the school office for help."
)
_INACTIVE_TEACHER_REPLY = (
    "Your account is currently deactivated, so I could not record your leave. "
    "Please contact the school office."
)
_SCHOOL_CLOSED_REPLY = (
    "No leave record is needed — the school is closed on this date "
    "(Sunday or a scheduled holiday). Enjoy your day!"
)
_DUPLICATE_REPLY = (
    "This leave is already recorded for that date, so nothing was added twice."
)
_UNPARSEABLE_REPLY = (
    "I could not understand that message. Please try something like "
    "'Full leave tomorrow' or 'Half leave today'."
)


class WhatsAppBotService:
    """Handle one inbound WhatsApp message end to end."""

    def __init__(
        self, session, provider: WhatsAppProvider, ingest_service: LeaveRecordService | None = None
    ) -> None:
        self._provider = provider
        self._ingest = ingest_service or LeaveRecordService(session)

    def handle_inbound(self, data: LeaveRecordIngest) -> WhatsAppWebhookResponse:
        """Persist the leave event when valid and compose the teacher reply."""
        try:
            record = self._ingest.ingest_message(data)
        except NotFoundError:
            reply = _UNKNOWN_TEACHER_REPLY
            record_id = None
        except TeacherNotActiveError:
            reply = _INACTIVE_TEACHER_REPLY
            record_id = None
        except SchoolClosedError:
            reply = _SCHOOL_CLOSED_REPLY
            record_id = None
        except DuplicateLeaveRecordError:
            reply = _DUPLICATE_REPLY
            record_id = None
        except ValueError:
            reply = _UNPARSEABLE_REPLY
            record_id = None
        else:
            record_id = record.id
            reply = self._success_reply(record, self._reference_date(data))

        self._deliver(data.phone_number, reply)
        return WhatsAppWebhookResponse(status="processed", reply=reply, record_id=record_id)

    @staticmethod
    def _reference_date(data: LeaveRecordIngest) -> date:
        return (data.received_at or datetime.now(UTC)).date()

    @classmethod
    def _success_reply(cls, record: LeaveRecord, reference_date: date) -> str:
        label = _EVENT_LABELS[record.event_type]
        parts = [f"{label} recorded for {cls._date_label(record.leave_date, reference_date)}."]
        if record.arrival_time is not None:
            parts.append(f"Arriving by {cls._format_time(record.arrival_time)}.")
        if record.reason:
            parts.append(f"Reason: {record.reason}")
        return " ".join(parts)

    @staticmethod
    def _date_label(leave_date: date, reference_date: date) -> str:
        if leave_date == reference_date:
            return "today"
        if leave_date == reference_date + timedelta(days=1):
            return "tomorrow"
        return leave_date.isoformat()

    @staticmethod
    def _format_time(value: time) -> str:
        hour = value.hour % 12 or 12
        period = "AM" if value.hour < 12 else "PM"
        return f"{hour}:{value.minute:02d} {period}"

    def _deliver(self, phone_number: str, reply: str) -> None:
        try:
            self._provider.send_message(phone_number, reply)
        except Exception:
            # Delivery is best-effort; the webhook response still carries the
            # reply so a bridge can deliver it synchronously.
            import logging

            logging.getLogger(__name__).exception(
                "Failed to deliver WhatsApp reply to %s", phone_number
            )
