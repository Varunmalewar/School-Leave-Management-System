"""Administrator-only holiday management endpoints."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status

from app.api.dependencies import CurrentAdmin, SessionDep
from app.schemas.holiday import HolidayCreate, HolidayListResponse, HolidayResponse, HolidayUpdate
from app.services.errors import NotFoundError
from app.services.holidays import DuplicateHolidayDateError, HolidayService

router = APIRouter(prefix="/holidays")


def get_holiday_service(session: SessionDep) -> HolidayService:
    """Construct the per-request holiday application service."""
    return HolidayService(session)


HolidayServiceDep = Annotated[HolidayService, Depends(get_holiday_service)]


def _not_found() -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Holiday not found")


def _date_conflict() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail="A holiday already exists for this date",
    )


@router.get("", response_model=HolidayListResponse, summary="List holidays")
def list_holidays(
    _: CurrentAdmin,
    service: HolidayServiceDep,
    start_date: date | None = None,
    end_date: date | None = None,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> HolidayListResponse:
    """List configured holidays with optional inclusive date boundaries."""
    if start_date is not None and end_date is not None and start_date > end_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="start_date must be on or before end_date",
        )
    holidays, total = service.list_holidays(
        start_date=start_date, end_date=end_date, offset=offset, limit=limit
    )
    return HolidayListResponse(items=holidays, total=total, offset=offset, limit=limit)


@router.post(
    "",
    response_model=HolidayResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create holiday",
)
def create_holiday(
    _: CurrentAdmin, data: HolidayCreate, service: HolidayServiceDep
) -> HolidayResponse:
    """Add a configured school closure date."""
    try:
        return service.create_holiday(data)
    except DuplicateHolidayDateError:
        raise _date_conflict() from None


@router.get("/{holiday_id}", response_model=HolidayResponse, summary="Get holiday")
def get_holiday(_: CurrentAdmin, holiday_id: int, service: HolidayServiceDep) -> HolidayResponse:
    """Return one configured holiday."""
    try:
        return service.get_holiday(holiday_id)
    except NotFoundError:
        raise _not_found() from None


@router.put("/{holiday_id}", response_model=HolidayResponse, summary="Update holiday")
def update_holiday(
    _: CurrentAdmin, holiday_id: int, data: HolidayUpdate, service: HolidayServiceDep
) -> HolidayResponse:
    """Change a holiday date or reason."""
    try:
        return service.update_holiday(holiday_id, data)
    except NotFoundError:
        raise _not_found() from None
    except DuplicateHolidayDateError:
        raise _date_conflict() from None


@router.delete("/{holiday_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete holiday")
def delete_holiday(_: CurrentAdmin, holiday_id: int, service: HolidayServiceDep) -> Response:
    """Remove a configured closure without affecting Sunday rules."""
    try:
        service.delete_holiday(holiday_id)
    except NotFoundError:
        raise _not_found() from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)
