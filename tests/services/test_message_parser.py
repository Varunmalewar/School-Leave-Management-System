"""Unit tests for the natural-language leave message parser."""

from datetime import UTC, date, datetime, time

import pytest
from app.models.enums import LeaveEventType
from app.schemas.leave_record import ParsedLeaveMessage
from app.services.message_parser import parse_message

# Friday, 2026-08-07 in UTC.
RECEIVED_AT = datetime(2026, 8, 7, 9, 0, tzinfo=UTC)


def _parsed(text: str) -> ParsedLeaveMessage:
    return parse_message(text, received_at=RECEIVED_AT)


def test_empty_message_is_rejected() -> None:
    with pytest.raises(ValueError):
        parse_message("   ", received_at=RECEIVED_AT)


def test_full_leave_defaults_to_today() -> None:
    result = _parsed("I am not coming today")
    assert result.event_type is LeaveEventType.FULL_LEAVE
    assert result.target_date == date(2026, 8, 7)


def test_half_leave_is_classified_before_full_leave() -> None:
    result = _parsed("Taking half leave today")
    assert result.event_type is LeaveEventType.HALF_LEAVE
    assert result.target_date == date(2026, 8, 7)


def test_quarter_leave_takes_priority() -> None:
    result = _parsed("Quarter day leave tomorrow")
    assert result.event_type is LeaveEventType.QUARTER_LEAVE
    assert result.target_date == date(2026, 8, 8)


def test_late_coming_with_explicit_time() -> None:
    result = _parsed("Coming late today at 12 PM")
    assert result.event_type is LeaveEventType.LATE_COMING
    assert result.target_date == date(2026, 8, 7)
    assert result.arrival_time == time(12, 0)


def test_late_coming_without_time_has_no_arrival_time() -> None:
    result = _parsed("I am running late today")
    assert result.event_type is LeaveEventType.LATE_COMING
    assert result.arrival_time is None


def test_early_leaving_is_classified() -> None:
    result = _parsed("Leaving early today")
    assert result.event_type is LeaveEventType.EARLY_LEAVING
    assert result.target_date == date(2026, 8, 7)


def test_tomorrow_resolves_to_next_day() -> None:
    result = _parsed("Full leave tomorrow")
    assert result.target_date == date(2026, 8, 8)


def test_day_after_tomorrow_resolves() -> None:
    result = _parsed("Half leave day after tomorrow")
    assert result.target_date == date(2026, 8, 9)


def test_weekday_resolves_to_next_occurrence() -> None:
    # Friday 2026-08-07; the next Monday is 2026-08-10.
    result = _parsed("Full leave on Monday")
    assert result.target_date == date(2026, 8, 10)


def test_same_weekday_moves_to_next_week() -> None:
    # Reference is a Friday; a bare "friday" means next week's Friday.
    result = _parsed("On leave Friday")
    assert result.target_date == date(2026, 8, 14)


def test_explicit_date_is_not_parsed_and_falls_back_to_today() -> None:
    result = _parsed("On leave 15-08-2026")
    assert result.target_date == date(2026, 8, 7)


def test_reason_is_extracted_after_due_to() -> None:
    result = _parsed("Half leave today due to wedding")
    assert result.reason == "due to wedding"


def test_reason_is_extracted_from_sick_hint() -> None:
    result = _parsed("Not coming, not feeling well today")
    assert result.reason == "not feeling well today"


def test_no_reason_is_none() -> None:
    result = _parsed("Full leave tomorrow")
    assert result.reason is None


def test_time_ampm_boundaries() -> None:
    assert _parsed("Late today at 12 AM").arrival_time == time(0, 0)
    assert _parsed("Late today at 12 PM").arrival_time == time(12, 0)
    assert _parsed("Late today at 1 PM").arrival_time == time(13, 0)


def test_implicit_noon_interpreted_as_pm() -> None:
    result = _parsed("I will come at 12")
    assert result.arrival_time == time(12, 0)


def test_whitespace_is_stripped() -> None:
    result = _parsed("  half leave today  ")
    assert result.event_type is LeaveEventType.HALF_LEAVE
    assert result.target_date == date(2026, 8, 7)
