"""Server-rendered administrator dashboard routes.

Every HTML page is served from Jinja2 templates under ``app/templates`` and
authenticated through the ``access_token`` httpOnly cookie set by the login
form. Mutations follow the Post/Redirect/Get pattern so a refresh never
re-submits a form.
"""

from datetime import date

from fastapi import APIRouter, Form, Request, Response, status
from fastapi.responses import RedirectResponse

from app.api.dependencies import OptionalWebAdmin, SessionDep, WebAdmin
from app.core.config import get_settings
from app.core.security import create_access_token
from app.models.enums import LeaveEventType
from app.schemas.holiday import HolidayCreate
from app.schemas.teacher import TeacherCreate, TeacherUpdate
from app.services.authentication import authenticate_admin
from app.services.errors import (
    DuplicateTeacherPhoneError,
    InvalidCredentialsError,
    NotFoundError,
)
from app.services.holidays import DuplicateHolidayDateError, HolidayService
from app.services.leave_records import LeaveRecordService
from app.services.teachers import TeacherService
from app.web.templating import templates

router = APIRouter(prefix="/admin")

_PAGE_SIZE = 20
_ACCESS_TOKEN_COOKIE = "access_token"


def _redirect(path: str) -> Response:
    return RedirectResponse(path, status_code=status.HTTP_303_SEE_OTHER)


def _render(
    request: Request, template_name: str, admin, section: str, **context
) -> Response:
    status_code = context.pop("status_code", status.HTTP_200_OK)
    return templates.TemplateResponse(
        request,
        template_name,
        {"admin": admin, "section": section, **context},
        status_code=status_code,
    )


@router.get("/login", name="admin_login")
def login_page(request: Request, admin: OptionalWebAdmin) -> Response:
    """Show the login form, or skip it when a valid session already exists."""
    if admin is not None:
        return _redirect("/admin")
    return _render(request, "login.html", admin, "login", error=None)


@router.post("/login")
def login_submit(
    request: Request,
    session: SessionDep,
    username: str = Form(...),
    password: str = Form(...),
) -> Response:
    """Authenticate an administrator and set the dashboard session cookie."""
    try:
        admin = authenticate_admin(session, username, password)
    except InvalidCredentialsError:
        return _render(
            request,
            "login.html",
            None,
            "login",
            error="Invalid username or password",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
    settings = get_settings()
    token = create_access_token(admin.id)
    response = _redirect("/admin")
    response.set_cookie(
        key=_ACCESS_TOKEN_COOKIE,
        value=token,
        max_age=settings.access_token_expire_minutes * 60,
        httponly=True,
        samesite="lax",
        secure=settings.app_env == "production",
        path="/",
    )
    return response


@router.post("/logout")
def logout(_admin: WebAdmin) -> Response:
    """Clear the dashboard session cookie and return to the login form."""
    response = _redirect("/admin/login")
    response.delete_cookie(_ACCESS_TOKEN_COOKIE, path="/")
    return response


@router.get("")
def dashboard(request: Request, admin: WebAdmin, session: SessionDep) -> Response:
    """Show summary counts and quick links for the management screens."""
    teacher_service = TeacherService(session)
    holiday_service = HolidayService(session)
    leave_service = LeaveRecordService(session)
    _, teacher_count = teacher_service.list_teachers(
        search=None, active=None, offset=0, limit=1
    )
    _, holiday_count = holiday_service.list_holidays(
        start_date=None, end_date=None, offset=0, limit=1
    )
    _, leave_count = leave_service.list_records(
        teacher_id=None,
        event_type=None,
        start_date=None,
        end_date=None,
        offset=0,
        limit=1,
    )
    return _render(
        request,
        "dashboard.html",
        admin,
        "dashboard",
        teacher_count=teacher_count,
        holiday_count=holiday_count,
        leave_count=leave_count,
    )


@router.get("/teachers")
def teachers_page(
    request: Request,
    admin: WebAdmin,
    session: SessionDep,
    search: str = "",
    offset: int = 0,
) -> Response:
    """List teachers with an optional name/phone search and pagination."""
    service = TeacherService(session)
    teachers, total = service.list_teachers(
        search=search.strip() or None, active=None, offset=offset, limit=_PAGE_SIZE
    )
    return _render(
        request,
        "teachers.html",
        admin,
        "teachers",
        teachers=teachers,
        total=total,
        offset=offset,
        limit=_PAGE_SIZE,
        search=search,
        error=None,
        form={},
    )


@router.post("/teachers")
def create_teacher(
    request: Request,
    admin: WebAdmin,
    session: SessionDep,
    name: str = Form(...),
    phone_number: str = Form(...),
    department: str = Form(""),
) -> Response:
    """Register a teacher from the dashboard form."""
    service = TeacherService(session)
    form = {"name": name, "phone_number": phone_number, "department": department}
    try:
        service.create_teacher(
            TeacherCreate(name=name, phone_number=phone_number, department=department)
        )
    except (ValueError, DuplicateTeacherPhoneError) as error:
        return _teachers_rendered(request, session, admin, _teacher_error_text(error), form)
    return _redirect("/admin/teachers")


@router.get("/teachers/{teacher_id}/edit")
def teacher_edit_page(
    request: Request, admin: WebAdmin, session: SessionDep, teacher_id: int
) -> Response:
    """Show the edit form for one teacher."""
    try:
        teacher = TeacherService(session).get_teacher(teacher_id)
    except NotFoundError:
        return _redirect("/admin/teachers")
    return _render(
        request,
        "teacher_edit.html",
        admin,
        "teachers",
        teacher=teacher,
        error=None,
    )


@router.post("/teachers/{teacher_id}")
def update_teacher(
    request: Request,
    admin: WebAdmin,
    session: SessionDep,
    teacher_id: int,
    name: str = Form(...),
    phone_number: str = Form(...),
    department: str = Form(""),
    active: str = Form(""),
) -> Response:
    """Apply edits to a teacher, including the active/inactive switch."""
    service = TeacherService(session)
    try:
        service.update_teacher(
            teacher_id,
            TeacherUpdate(
                name=name,
                phone_number=phone_number,
                department=department,
                active=active == "on",
            ),
        )
    except (ValueError, DuplicateTeacherPhoneError) as error:
        try:
            teacher = service.get_teacher(teacher_id)
        except NotFoundError:
            return _redirect("/admin/teachers")
        return _render(
            request,
            "teacher_edit.html",
            admin,
            "teachers",
            teacher=teacher,
            error=_teacher_error_text(error),
        )
    except NotFoundError:
        return _redirect("/admin/teachers")
    return _redirect("/admin/teachers")


@router.post("/teachers/{teacher_id}/deactivate")
def deactivate_teacher(
    _request: Request,
    _admin: WebAdmin,
    session: SessionDep,
    teacher_id: int,
) -> Response:
    """Soft-delete a teacher, preserving their historical leave records."""
    try:
        TeacherService(session).deactivate_teacher(teacher_id)
    except NotFoundError:
        pass
    return _redirect("/admin/teachers")


@router.get("/holidays")
def holidays_page(
    request: Request,
    admin: WebAdmin,
    session: SessionDep,
    offset: int = 0,
) -> Response:
    """List configured holidays with pagination."""
    service = HolidayService(session)
    holidays, total = service.list_holidays(
        start_date=None, end_date=None, offset=offset, limit=_PAGE_SIZE
    )
    return _render(
        request,
        "holidays.html",
        admin,
        "holidays",
        holidays=holidays,
        total=total,
        offset=offset,
        limit=_PAGE_SIZE,
        error=None,
        form={},
    )


@router.post("/holidays")
def create_holiday(
    request: Request,
    admin: WebAdmin,
    session: SessionDep,
    holiday_date: str = Form(...),
    reason: str = Form(...),
) -> Response:
    """Add a configured school closure date."""
    service = HolidayService(session)
    form = {"holiday_date": holiday_date, "reason": reason}
    try:
        service.create_holiday(
            HolidayCreate(holiday_date=date.fromisoformat(holiday_date), reason=reason)
        )
    except (ValueError, DuplicateHolidayDateError) as error:
        return _holidays_rendered(request, session, admin, _holiday_error_text(error), form)
    return _redirect("/admin/holidays")


@router.post("/holidays/{holiday_id}/delete")
def delete_holiday(
    _request: Request,
    _admin: WebAdmin,
    session: SessionDep,
    holiday_id: int,
) -> Response:
    """Remove a configured closure date."""
    try:
        HolidayService(session).delete_holiday(holiday_id)
    except NotFoundError:
        pass
    return _redirect("/admin/holidays")


@router.get("/leave-records")
def leave_records_page(
    request: Request,
    admin: WebAdmin,
    session: SessionDep,
    teacher_id: int | None = None,
    event_type: str = "",
    start_date: str = "",
    end_date: str = "",
    offset: int = 0,
) -> Response:
    """List leave records with teacher, leave-type, and date filters."""
    teacher_service = TeacherService(session)
    leave_service = LeaveRecordService(session)
    teachers, _ = teacher_service.list_teachers(
        search=None, active=True, offset=0, limit=500
    )

    parsed_type: LeaveEventType | None = None
    parsed_start: date | None = None
    parsed_end: date | None = None
    error = None
    try:
        if event_type:
            parsed_type = LeaveEventType(event_type)
        if start_date:
            parsed_start = date.fromisoformat(start_date)
        if end_date:
            parsed_end = date.fromisoformat(end_date)
    except ValueError:
        error = "Invalid filter value; please use valid dates and leave types"
    if parsed_start and parsed_end and parsed_start > parsed_end:
        error = "Start date must be on or before the end date"

    records, total = (
        ([], 0)
        if error
        else leave_service.list_records(
            teacher_id=teacher_id,
            event_type=parsed_type,
            start_date=parsed_start,
            end_date=parsed_end,
            offset=offset,
            limit=_PAGE_SIZE,
        )
    )
    return _render(
        request,
        "leave_records.html",
        admin,
        "leave_records",
        teachers=teachers,
        records=records,
        total=total,
        offset=offset,
        limit=_PAGE_SIZE,
        selected_teacher_id=teacher_id,
        selected_type=event_type,
        start_date=start_date,
        end_date=end_date,
        leave_types=LeaveEventType,
        error=error,
    )


@router.get("/reports")
def reports_page(request: Request, admin: WebAdmin) -> Response:
    """Show monthly and yearly Excel report download controls."""
    return _render(
        request,
        "reports.html",
        admin,
        "reports",
        current_year=date.today().year,
    )


def _teacher_error_text(error: Exception) -> str:
    """Convert a teacher form error into a readable dashboard message."""
    if isinstance(error, DuplicateTeacherPhoneError):
        return "A teacher with this WhatsApp phone number already exists"
    if isinstance(error, ValueError):
        return "Enter a valid international phone number, for example +919876543210"
    return str(error)


def _holiday_error_text(error: Exception) -> str:
    """Convert a holiday form error into a readable dashboard message."""
    if isinstance(error, DuplicateHolidayDateError):
        return "This date is already configured as a holiday"
    return str(error)


def _teachers_rendered(
    request: Request, session, admin, error: str, form: dict
) -> Response:
    service = TeacherService(session)
    teachers, total = service.list_teachers(
        search=None, active=None, offset=0, limit=_PAGE_SIZE
    )
    return _render(
        request,
        "teachers.html",
        admin,
        "teachers",
        teachers=teachers,
        total=total,
        offset=0,
        limit=_PAGE_SIZE,
        search="",
        error=error,
        form=form,
    )


def _holidays_rendered(
    request: Request, session, admin, error: str, form: dict
) -> Response:
    service = HolidayService(session)
    holidays, total = service.list_holidays(
        start_date=None, end_date=None, offset=0, limit=_PAGE_SIZE
    )
    return _render(
        request,
        "holidays.html",
        admin,
        "holidays",
        holidays=holidays,
        total=total,
        offset=0,
        limit=_PAGE_SIZE,
        error=error,
        form=form,
    )
