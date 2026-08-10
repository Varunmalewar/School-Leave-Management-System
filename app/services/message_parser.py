"""Natural-language WhatsApp message parser.

Translates free-text teacher messages into structured `ParsedLeaveMessage`
objects. The parser uses keyword, pattern, and time-reference heuristics.
It does NOT check holidays or day-of-week; that is handled by the service layer.
"""

from __future__ import annotations

import re
from datetime import UTC, date, datetime, time, timedelta

from app.models.enums import LeaveEventType
from app.schemas.leave_record import ParsedLeaveMessage

_HALF_KEYWORDS = frozenset(
    {
        "half leave",
        "half day",
        "half-day",
        "halfday",
        "half today",
        "half shift",
    }
)

_QUARTER_KEYWORDS = frozenset(
    {
        "quarter leave",
        "quarter day",
        "quarter-day",
        "quarterday",
        "quarter today",
        "quarter shift",
    }
)

_FULL_KEYWORDS = frozenset(
    {
        "full leave",
        "leave",
        "day off",
        "off today",
        "not coming",
        "not coming today",
        "won't come",
        "wont come",
        "taking off",
        "on leave",
        "absent",
        "can't come",
        "cannot come",
    }
)

_LATE_KEYWORDS = frozenset(
    {
        "late",
        "running late",
        "getting late",
        "delayed",
        "coming late",
        "arrive late",
        "reaching late",
    }
)

_EARLY_KEYWORDS = frozenset(
    {
        "early leaving",
        "leave early",
        "leaving early",
        "going early",
        "early leave",
        "early departure",
        "need to leave early",
    }
)

_WEEKDAY_NAMES: dict[str, int] = {
    name.lower(): idx
    for idx, name in enumerate(
        ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
    )
}

_TIME_PATTERN = re.compile(
    r"""
    (?P<hour>(?:1[0-2]|0?[1-9]))
    \s*[:.]\s*
    (?P<minute>[0-5]?[0-9])
    \s*
    (?P<ampm>am|pm|a\.m\.|p\.m\.|AM|PM|A\.M\.|P\.M\.)
    """,
    re.VERBOSE,
)

_GENERIC_TIME_PATTERN = re.compile(
    r"\b(?:at\s+|by\s+|come\s+by\s+|coming\s+by\s+|arrive\s+by\s+|reaching\s+by\s+)"
    r"(\d{1,2})\s*[:.]?\s*(\d{2})?\s*(am|pm|a\.m\.|p\.m\.)?",
    re.IGNORECASE,
)


def _parse_time(text: str) -> time | None:
    """Extract an explicit time reference from a message, e.g. '12 PM' or '10:30 AM'.

    Returns a :class:`time` in naive 24-hour format, or ``None`` when no
    unambiguous time is present.
    """
    match = _TIME_PATTERN.search(text)
    if match:
        hour = int(match.group("hour"))
        minute = int(match.group("minute") or 0)
        amp = match.group("ampm")[0].lower()
        if amp == "p" and hour != 12:
            hour += 12
        elif amp == "a" and hour == 12:
            hour = 0
        return time(hour, minute)
    match = _GENERIC_TIME_PATTERN.search(text)
    if match:
        hour = int(match.group(1))
        minute = int(match.group(2) or 0)
        amp = (match.group(3) or ("pm" if hour == 12 else "am")).lower()
        if amp.startswith("p") and hour != 12:
            hour += 12
        elif amp.startswith("a") and hour == 12:
            hour = 0
        return time(hour, minute)
    return None


def _resolve_date(text: str, reference_date: date) -> date:
    """Determine the date the teacher intends based on relative references.

    'Today' / 'tomorrow' / weekday names are resolved against *reference_date*.
    Future weekdays are interpreted as the next occurrence of that day.
    Falls back to *reference_date* (today) when no future modifier is present.
    """
    lowered = text.lower()

    if "day after tomorrow" in lowered or "day after" in lowered:
        return reference_date + timedelta(days=2)
    if "tomorrow" in lowered:
        return reference_date + timedelta(days=1)
    if "today" in lowered:
        return reference_date

    for name, idx in _WEEKDAY_NAMES.items():
        if name in lowered:
            current_day = reference_date.weekday()  # Monday=0
            days_ahead = (idx - current_day + 7) % 7
            if days_ahead == 0:
                days_ahead = 7  # same weekday next week
            return reference_date + timedelta(days=days_ahead)

    return reference_date


def _classify_event(text: str) -> LeaveEventType:
    """Heuristically classify the leave type from message tokens.

    Evaluation order: quarter > half > early > late > full.
    Full leave is the default fallback.
    """
    lower = text.lower()

    if any(kw in lower for kw in _QUARTER_KEYWORDS):
        return LeaveEventType.QUARTER_LEAVE
    if any(kw in lower for kw in _HALF_KEYWORDS):
        return LeaveEventType.HALF_LEAVE
    if any(kw in lower for kw in _EARLY_KEYWORDS):
        return LeaveEventType.EARLY_LEAVING
    if any(kw in lower for kw in _LATE_KEYWORDS):
        return LeaveEventType.LATE_COMING
    return LeaveEventType.FULL_LEAVE


_REASON_HINTS = (
    "because",
    "reason",
    "due to",
    "appointment",
    "sick",
    "not feeling well",
    "family",
    "wedding",
    "function",
    "personal work",
    "hospital",
    "fever",
    "doctor",
    "emergency",
)


def _extract_reason(text: str) -> str | None:
    """Extract a short free-text reason from a leave message, if one is given.

    A message is parsed into *type* (from keywords) and *reason* (free text).
    The reason is never required and defaults to ``None`` when the message
    contains nothing recognizable as an explanation.
    """
    lowered = text.lower().strip()

    if lowered in ("",):
        return None

    # Everything after the event keyword usually holds the reason, e.g.
    # "Half leave today due to wedding" -> "due to wedding".
    for keyword in ("due to", "because of", "because", "reason"):
        position = lowered.find(keyword)
        if position != -1:
            reason = text[position:].strip().strip(".,:;-")
            return reason or None

    # Fall back to the clause that mentions a plausible reason, e.g.
    # "Not coming, not feeling well today" -> "not feeling well today".
    for hint in _REASON_HINTS:
        position = lowered.find(hint)
        if position != -1:
            clause_start = max(
                lowered.rfind(",", 0, position),
                lowered.rfind(";", 0, position),
                lowered.rfind(".", 0, position),
            )
            reason = text[clause_start + 1 :].strip(" \t.,:;!?")
            return reason or None

    return None


def parse_message(text: str, received_at: datetime | None = None) -> ParsedLeaveMessage:
    """Parse a teacher's free-text WhatsApp message into a structured leave event.

    Args:
        text: Raw message content (e.g. ``\"Half leave today\"``).
        received_at: Server timestamp when message was received; used as
            the reference point for relative-date resolution. Defaults to UTC now.

    Returns:
        ``ParsedLeaveMessage`` with at least ``event_type`` and ``target_date``.

    Raises:
        ValueError: If *text* is empty or consists only of whitespace.
    """
    text = text.strip()
    if not text:
        raise ValueError("Cannot parse an empty message")

    reference_date = (received_at or datetime.now(UTC)).date()
    event_type = _classify_event(text)
    target_date = _resolve_date(text, reference_date)
    arrival_time = _parse_time(text)
    reason = _extract_reason(text)
    return ParsedLeaveMessage(
        event_type=event_type,
        target_date=target_date,
        arrival_time=arrival_time,
        reason=reason,
    )