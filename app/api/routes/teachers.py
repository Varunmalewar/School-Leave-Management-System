"""Administrator-only teacher management endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status

from app.api.dependencies import CurrentAdmin, SessionDep
from app.schemas.teacher import TeacherCreate, TeacherListResponse, TeacherResponse, TeacherUpdate
from app.services.errors import DuplicateTeacherPhoneError, NotFoundError
from app.services.teachers import TeacherService

router = APIRouter(prefix="/teachers")


def get_teacher_service(session: SessionDep) -> TeacherService:
    """Construct the per-request teacher application service."""
    return TeacherService(session)


TeacherServiceDep = Annotated[TeacherService, Depends(get_teacher_service)]


def _not_found() -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Teacher not found")


def _phone_conflict() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail="A teacher with this WhatsApp phone number already exists",
    )


@router.get("", response_model=TeacherListResponse, summary="List teachers")
def list_teachers(
    _: CurrentAdmin,
    service: TeacherServiceDep,
    search: Annotated[str | None, Query(min_length=1, max_length=150)] = None,
    active: bool | None = None,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> TeacherListResponse:
    """Search teachers by name or WhatsApp number with optional active filtering."""
    teachers, total = service.list_teachers(
        search=search, active=active, offset=offset, limit=limit
    )
    return TeacherListResponse(items=teachers, total=total, offset=offset, limit=limit)


@router.post(
    "",
    response_model=TeacherResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create teacher",
)
def create_teacher(
    _: CurrentAdmin, data: TeacherCreate, service: TeacherServiceDep
) -> TeacherResponse:
    """Register a teacher under their unique WhatsApp phone number."""
    try:
        return service.create_teacher(data)
    except DuplicateTeacherPhoneError:
        raise _phone_conflict() from None


@router.get("/{teacher_id}", response_model=TeacherResponse, summary="Get teacher")
def get_teacher(_: CurrentAdmin, teacher_id: int, service: TeacherServiceDep) -> TeacherResponse:
    """Return one teacher, including inactive historical records."""
    try:
        return service.get_teacher(teacher_id)
    except NotFoundError:
        raise _not_found() from None


@router.put("/{teacher_id}", response_model=TeacherResponse, summary="Update teacher")
def update_teacher(
    _: CurrentAdmin, teacher_id: int, data: TeacherUpdate, service: TeacherServiceDep
) -> TeacherResponse:
    """Update teacher details or explicitly reactivate/deactivate a teacher."""
    try:
        return service.update_teacher(teacher_id, data)
    except NotFoundError:
        raise _not_found() from None
    except DuplicateTeacherPhoneError:
        raise _phone_conflict() from None


@router.delete(
    "/{teacher_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Deactivate teacher"
)
def deactivate_teacher(_: CurrentAdmin, teacher_id: int, service: TeacherServiceDep) -> Response:
    """Deactivate a teacher without deleting audited leave history."""
    try:
        service.deactivate_teacher(teacher_id)
    except NotFoundError:
        raise _not_found() from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)
