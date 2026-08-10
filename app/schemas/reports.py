"""Leave-record Excel report schemas."""

from pydantic import BaseModel, ConfigDict, Field


class MonthlyReportRequest(BaseModel):
    """Year and month selection for a monthly leave report."""

    model_config = ConfigDict(str_strip_whitespace=True)

    year: int = Field(ge=2000, le=2100)
    month: int = Field(ge=1, le=12)


class YearlyReportRequest(BaseModel):
    """Year selection for a yearly leave report."""

    model_config = ConfigDict(str_strip_whitespace=True)

    year: int = Field(ge=2000, le=2100)
