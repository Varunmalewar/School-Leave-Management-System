"""Holiday management use cases."""

from datetime import date

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.holiday import Holiday
from app.schemas.holiday import HolidayCreate, HolidayUpdate
from app.services.errors import NotFoundError


class DuplicateHolidayDateError(Exception):
    """Raised when a closure date is configured more than once."""


class HolidayService:
    """Encapsulate holiday persistence rules outside the HTTP transport."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def list_holidays(
        self, *, start_date: date | None, end_date: date | None, offset: int, limit: int
    ) -> tuple[list[Holiday], int]:
        """List holidays in date order, with inclusive optional date bounds."""
        filters = []
        if start_date is not None:
            filters.append(Holiday.holiday_date >= start_date)
        if end_date is not None:
            filters.append(Holiday.holiday_date <= end_date)
        statement = select(Holiday).where(*filters).order_by(Holiday.holiday_date, Holiday.id)
        count_statement = select(func.count()).select_from(Holiday).where(*filters)
        holidays = list(self._session.scalars(statement.offset(offset).limit(limit)))
        total = self._session.scalar(count_statement) or 0
        return holidays, total

    def get_holiday(self, holiday_id: int) -> Holiday:
        """Return a holiday by identifier or raise a domain error."""
        holiday = self._session.get(Holiday, holiday_id)
        if holiday is None:
            raise NotFoundError
        return holiday

    def create_holiday(self, data: HolidayCreate) -> Holiday:
        """Create one configured closure date."""
        self._ensure_date_is_available(data.holiday_date)
        holiday = Holiday(**data.model_dump())
        self._session.add(holiday)
        self._commit_or_raise_date_conflict()
        self._session.refresh(holiday)
        return holiday

    def update_holiday(self, holiday_id: int, data: HolidayUpdate) -> Holiday:
        """Apply validated updates to a configured closure."""
        holiday = self.get_holiday(holiday_id)
        changes = data.model_dump(exclude_unset=True)
        holiday_date = changes.get("holiday_date")
        if holiday_date is not None:
            self._ensure_date_is_available(holiday_date, excluding_holiday_id=holiday.id)
        for field, value in changes.items():
            setattr(holiday, field, value)
        self._commit_or_raise_date_conflict()
        self._session.refresh(holiday)
        return holiday

    def delete_holiday(self, holiday_id: int) -> None:
        """Remove a configured closure; Sundays remain automatically closed."""
        holiday = self.get_holiday(holiday_id)
        self._session.delete(holiday)
        self._session.commit()

    def _ensure_date_is_available(
        self, holiday_date: date, excluding_holiday_id: int | None = None
    ) -> None:
        statement = select(Holiday.id).where(Holiday.holiday_date == holiday_date)
        if excluding_holiday_id is not None:
            statement = statement.where(Holiday.id != excluding_holiday_id)
        if self._session.scalar(statement) is not None:
            raise DuplicateHolidayDateError

    def _commit_or_raise_date_conflict(self) -> None:
        try:
            self._session.commit()
        except IntegrityError as error:
            self._session.rollback()
            raise DuplicateHolidayDateError from error
