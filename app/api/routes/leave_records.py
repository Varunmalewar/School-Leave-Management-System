"""Administrator-only leave-record ingestion and query endpoints."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.api.dependencies import CurrentAdmin, SessionDep
from app.models.enums import LeaveEventType
from app.schemas.leave_record import (
    LeaveRecordIngest,
    LeaveRecordListResponse,
    LeaveRecordResponse,
)
from app.services.errors import (
    DuplicateLeaveRecordError,
    NotFoundError,
    SchoolClosedError,
    TeacherNotActiveError,
)
from app.services.leave_records import LeaveRecordService

router = APIRouter(prefix="/leave-records")


def get_leave_record_service(session: SessionDep) -> LeaveRecordService:
    """Construct the per-request leave-record application service."""
    return LeaveRecordService(session)


LeaveRecordServiceDep = Annotated[LeaveRecordService, Depends(get_leave_record_service)]


def _teacher_not_found() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail="No active teacher is registered under this WhatsApp phone number",
    )


def _record_not_found() -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Leave record not found")


def _teacher_inactive() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="This teacher is deactivated and cannot submit leave",
    )


def _school_closed() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        detail="School is closed on this date (Sunday or a configured holiday)",
    )


def _duplicate() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail="This leave event has already been recorded for the teacher on that date",
    )


@router.post(
    "/ingest",
    response_model=LeaveRecordResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Ingest a raw leave message",
)
def ingest_leave_message(
    _: CurrentAdmin, data: LeaveRecordIngest, service: LeaveRecordServiceDep
) -> LeaveRecordResponse:
    """Parse a free-text message and persist the resulting attendance exception.

    A webhook-backed WhatsApp adapter will later call this same pipeline with
    the sender's phone number instead of an administrator session.
    """
    try:
        return service.ingest_message(data)
    except NotFoundError:
        raise _teacher_not_found() from None
    except TeacherNotActiveError:
        raise _teacher_inactive() from None
    except SchoolClosedError:
        raise _school_closed() from None
    except DuplicateLeaveRecordError:
        raise _duplicate() from None


@router.get("", response_model=LeaveRecordListResponse, summary="List leave records")
def list_leave_records(
    _: CurrentAdmin,
    service: LeaveRecordServiceDep,
    teacher_id: int | None = None,
    event_type: LeaveEventType | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> LeaveRecordListResponse:
    """List persisted leave records with optional teacher, type, and date filters."""
    if start_date is not None and end_date is not None and start_date > end_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="start_date must be on or before end_date",
        )
    records, total = service.list_records(
        teacher_id=teacher_id,
        event_type=event_type,
        start_date=start_date,
        end_date=end_date,
        offset=offset,
        limit=limit,
    )
    return LeaveRecordListResponse(items=records, total=total, offset=offset, limit=limit)


@router.get("/{record_id}", response_model=LeaveRecordResponse, summary="Get leave record")
def get_leave_record(
    _: CurrentAdmin, record_id: int, service: LeaveRecordServiceDep
) -> LeaveRecordResponse:
    """Return one persisted leave record."""
    try:
        return service.get_record(record_id)
    except NotFoundError:
        raise _record_not_found() from None
