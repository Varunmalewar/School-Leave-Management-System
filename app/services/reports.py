"""Monthly and yearly Excel report generation for leave records.

Reports are generated in memory as bytes and streamed to the client; no
files are written to the server.  The service deliberately keeps HTTP and
file concerns out so it can be reused by scheduled jobs later.
"""

from __future__ import annotations

from datetime import date, timedelta
from io import BytesIO

from pandas import DataFrame
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.leave_record import LeaveRecord
from app.models.teacher import Teacher

_MONTHLY_SHEET = "Monthly Leave Report"
_YEARLY_SHEET = "Yearly Leave Report"

_COLUMNS: list[tuple[str, str]] = [
    ("teacher_name", "Teacher Name"),
    ("department", "Department"),
    ("phone_number", "Phone Number"),
    ("leave_date", "Leave Date"),
    ("event_type", "Leave Type"),
    ("arrival_time", "Arrival Time"),
    ("reason", "Reason"),
]


class EmptyReportError(Exception):
    """Raised when a requested report period has no leave records."""


class ReportService:
    """Build monthly and yearly Excel workbooks from persisted leave records."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def build_monthly_report(self, *, month: int, year: int) -> bytes:
        """Return an ``.xlsx`` workbook for one calendar month (inclusive)."""
        start_date = date(year, month, 1)
        next_month = date(year + 1, 1, 1) if month == 12 else date(year, month + 1, 1)
        end_date = next_month - timedelta(days=1)
        return self._build_report(start_date, end_date, sheet_name=_MONTHLY_SHEET)

    def build_yearly_report(self, *, year: int) -> bytes:
        """Return an ``.xlsx`` workbook for one calendar year (inclusive)."""
        return self._build_report(
            date(year, 1, 1), date(year, 12, 31), sheet_name=_YEARLY_SHEET
        )

    def _build_report(self, start_date: date, end_date: date, *, sheet_name: str) -> bytes:
        records = self._load_records(start_date, end_date)
        if not records:
            raise EmptyReportError
        frame = DataFrame(
            [
                {
                    "teacher_name": record.teacher.name,
                    "department": record.teacher.department,
                    "phone_number": record.teacher.phone_number,
                    "leave_date": record.leave_date,
                    "event_type": record.event_type.value,
                    "arrival_time": (
                        record.arrival_time.isoformat() if record.arrival_time else ""
                    ),
                    "reason": record.reason or "",
                }
                for record in records
            ],
            columns=[key for key, _ in _COLUMNS],
        ).rename(columns=dict(_COLUMNS))
        return self._to_excel_bytes(frame, sheet_name)

    def _load_records(self, start_date: date, end_date: date) -> list[LeaveRecord]:
        statement = (
            select(LeaveRecord)
            .join(LeaveRecord.teacher)
            .where(LeaveRecord.leave_date >= start_date)
            .where(LeaveRecord.leave_date <= end_date)
            .order_by(LeaveRecord.leave_date, Teacher.name, LeaveRecord.id)
        )
        return list(self._session.scalars(statement))

    @staticmethod
    def _to_excel_bytes(frame: DataFrame, sheet_name: str) -> bytes:
        buffer = BytesIO()
        frame.to_excel(buffer, index=False, sheet_name=sheet_name)
        return buffer.getvalue()
