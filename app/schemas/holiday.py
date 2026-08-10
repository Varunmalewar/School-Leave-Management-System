"""Holiday management request, response, and pagination schemas."""

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class HolidayCreate(BaseModel):
    """A school closure date and its human-readable reason."""

    model_config = ConfigDict(str_strip_whitespace=True)

    holiday_date: date
    reason: str = Field(min_length=1, max_length=255)

    @field_validator("reason")
    @classmethod
    def reason_must_not_be_blank(cls, value: str) -> str:
        if not value:
            raise ValueError("reason must not be blank")
        return value


class HolidayUpdate(BaseModel):
    """Mutable holiday fields."""

    model_config = ConfigDict(str_strip_whitespace=True)

    holiday_date: date | None = None
    reason: str | None = Field(default=None, min_length=1, max_length=255)

    @field_validator("reason")
    @classmethod
    def reason_must_not_be_blank(cls, value: str | None) -> str | None:
        if value is not None and not value:
            raise ValueError("reason must not be blank")
        return value

    @model_validator(mode="after")
    def at_least_one_field_is_provided(self) -> "HolidayUpdate":
        if not self.model_fields_set:
            raise ValueError("provide at least one field to update")
        return self


class HolidayResponse(BaseModel):
    """Holiday representation returned to administrators."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    holiday_date: date
    reason: str
    created_at: datetime


class HolidayListResponse(BaseModel):
    """Offset-paginated holiday collection."""

    items: list[HolidayResponse]
    total: int
    offset: int
    limit: int
