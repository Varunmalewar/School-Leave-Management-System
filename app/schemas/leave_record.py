"""Leave-record ingestion, response, and parser schemas."""

from datetime import UTC, date, datetime, time

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import LeaveEventType
from app.utils.phone_numbers import normalize_whatsapp_phone_number


class ParsedLeaveMessage(BaseModel):
    """Domain-neutral output of the parser before persistence decisions."""

    event_type: LeaveEventType
    target_date: date
    arrival_time: time | None = Field(
        default=None, description="Expected arrival time when late coming"
    )
    reason: str | None = Field(
        default=None, description="Extracted or inferred reason from the message"
    )


class LeaveRecordIngest(BaseModel):
    """Raw inbound leave message and the sender's WhatsApp identity."""

    model_config = ConfigDict(str_strip_whitespace=True)

    phone_number: str = Field(min_length=7, max_length=40)
    original_message: str = Field(min_length=1, max_length=4000)
    received_at: datetime | None = Field(
        default=None,
        description="Server timestamp when the message arrived; defaults to UTC now",
    )

    @field_validator("phone_number")
    @classmethod
    def normalize_phone_number(cls, value: str) -> str:
        return normalize_whatsapp_phone_number(value)

    @field_validator("original_message")
    @classmethod
    def message_must_not_be_blank(cls, value: str) -> str:
        if not value:
            raise ValueError("original_message must not be blank")
        return value

    @field_validator("received_at")
    @classmethod
    def assume_utc_for_naive_timestamps(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value


class LeaveRecordResponse(BaseModel):
    """Persisted attendance exception returned to administrators."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    teacher_id: int
    leave_date: date
    event_type: LeaveEventType
    arrival_time: time | None
    reason: str | None
    original_message: str
    created_at: datetime


class LeaveRecordListResponse(BaseModel):
    """Offset-paginated leave-record collection."""

    items: list[LeaveRecordResponse]
    total: int
    offset: int
    limit: int
