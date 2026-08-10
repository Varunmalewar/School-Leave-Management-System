"""Domain-specific errors translated to HTTP responses in the API layer."""


class NotFoundError(Exception):
    """Raised when a requested persistent entity does not exist."""


class DuplicateTeacherPhoneError(Exception):
    """Raised when a phone number belongs to another teacher."""


class InvalidCredentialsError(Exception):
    """Raised when administrator authentication fails."""


class TeacherNotActiveError(Exception):
    """Raised when a leave message arrives from a deactivated teacher."""


class SchoolClosedError(Exception):
    """Raised when a leave is reported for a Sunday or a configured holiday."""


class DuplicateLeaveRecordError(Exception):
    """Raised when the same teacher already has this event on the same date."""
