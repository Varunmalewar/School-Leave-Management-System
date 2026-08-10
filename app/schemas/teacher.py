"""Teacher management request, response, and pagination schemas."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.utils.phone_numbers import normalize_whatsapp_phone_number


class TeacherCreate(BaseModel):
    """Validated fields needed to register a teacher."""

    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=150)
    phone_number: str = Field(min_length=7, max_length=40)
    department: str | None = Field(default=None, max_length=120)

    @field_validator("phone_number")
    @classmethod
    def normalize_phone_number(cls, value: str) -> str:
        return normalize_whatsapp_phone_number(value)

    @field_validator("department")
    @classmethod
    def blank_department_is_null(cls, value: str | None) -> str | None:
        return value or None


class TeacherUpdate(BaseModel):
    """Mutable teacher fields. Omitted fields retain their existing value."""

    model_config = ConfigDict(str_strip_whitespace=True)

    name: str | None = Field(default=None, min_length=1, max_length=150)
    phone_number: str | None = Field(default=None, min_length=7, max_length=40)
    department: str | None = Field(default=None, max_length=120)
    active: bool | None = None

    @field_validator("phone_number")
    @classmethod
    def normalize_phone_number(cls, value: str | None) -> str | None:
        return normalize_whatsapp_phone_number(value) if value is not None else None

    @field_validator("department")
    @classmethod
    def blank_department_is_null(cls, value: str | None) -> str | None:
        return value or None

    @model_validator(mode="after")
    def at_least_one_field_is_provided(self) -> "TeacherUpdate":
        if not self.model_fields_set:
            raise ValueError("provide at least one field to update")
        return self


class TeacherResponse(BaseModel):
    """Safe teacher representation for administrator clients."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    phone_number: str
    department: str | None
    active: bool
    created_at: datetime


class TeacherListResponse(BaseModel):
    """Offset-paginated teacher collection."""

    items: list[TeacherResponse]
    total: int
    offset: int
    limit: int
