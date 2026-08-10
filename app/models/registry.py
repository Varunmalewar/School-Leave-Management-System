"""Import all ORM models so SQLAlchemy metadata is fully populated."""

from app.models.admin import Admin
from app.models.holiday import Holiday
from app.models.leave_record import LeaveRecord
from app.models.teacher import Teacher

__all__ = ["Admin", "Holiday", "LeaveRecord", "Teacher"]
