"""Domain enums persisted by SQLAlchemy and reused by API schemas."""

from enum import StrEnum


class LeaveEventType(StrEnum):
    """The only attendance exceptions that this system records."""

    FULL_LEAVE = "full_leave"
    HALF_LEAVE = "half_leave"
    QUARTER_LEAVE = "quarter_leave"
    LATE_COMING = "late_coming"
    EARLY_LEAVING = "early_leaving"
