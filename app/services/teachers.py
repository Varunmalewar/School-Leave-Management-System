"""Teacher management use cases."""

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.teacher import Teacher
from app.schemas.teacher import TeacherCreate, TeacherUpdate
from app.services.errors import DuplicateTeacherPhoneError, NotFoundError


class TeacherService:
    """Encapsulate teacher persistence rules independently of HTTP handling."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def list_teachers(
        self, *, search: str | None, active: bool | None, offset: int, limit: int
    ) -> tuple[list[Teacher], int]:
        """Return a paginated, optionally filtered teacher list."""
        filters = []
        if active is not None:
            filters.append(Teacher.active.is_(active))
        if search:
            pattern = f"%{search.strip()}%"
            filters.append(or_(Teacher.name.ilike(pattern), Teacher.phone_number.ilike(pattern)))

        statement = select(Teacher).where(*filters).order_by(Teacher.name, Teacher.id)
        count_statement = select(func.count()).select_from(Teacher).where(*filters)
        teachers = list(self._session.scalars(statement.offset(offset).limit(limit)))
        total = self._session.scalar(count_statement) or 0
        return teachers, total

    def get_teacher(self, teacher_id: int) -> Teacher:
        """Get a teacher by primary key or raise a domain-specific error."""
        teacher = self._session.get(Teacher, teacher_id)
        if teacher is None:
            raise NotFoundError
        return teacher

    def create_teacher(self, data: TeacherCreate) -> Teacher:
        """Create a teacher while protecting the unique WhatsApp identity."""
        self._ensure_phone_is_available(data.phone_number)
        teacher = Teacher(**data.model_dump())
        self._session.add(teacher)
        self._commit_or_raise_phone_conflict()
        self._session.refresh(teacher)
        return teacher

    def update_teacher(self, teacher_id: int, data: TeacherUpdate) -> Teacher:
        """Apply validated changes to a teacher record."""
        teacher = self.get_teacher(teacher_id)
        changes = data.model_dump(exclude_unset=True)
        phone_number = changes.get("phone_number")
        if phone_number is not None:
            self._ensure_phone_is_available(phone_number, excluding_teacher_id=teacher.id)
        for field, value in changes.items():
            setattr(teacher, field, value)
        self._commit_or_raise_phone_conflict()
        self._session.refresh(teacher)
        return teacher

    def deactivate_teacher(self, teacher_id: int) -> None:
        """Soft-delete a teacher to preserve historical leave records."""
        teacher = self.get_teacher(teacher_id)
        teacher.active = False
        self._session.commit()

    def _ensure_phone_is_available(
        self, phone_number: str, excluding_teacher_id: int | None = None
    ) -> None:
        statement = select(Teacher.id).where(Teacher.phone_number == phone_number)
        if excluding_teacher_id is not None:
            statement = statement.where(Teacher.id != excluding_teacher_id)
        if self._session.scalar(statement) is not None:
            raise DuplicateTeacherPhoneError

    def _commit_or_raise_phone_conflict(self) -> None:
        try:
            self._session.commit()
        except IntegrityError as error:
            self._session.rollback()
            raise DuplicateTeacherPhoneError from error
