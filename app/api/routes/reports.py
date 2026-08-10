"""Administrator-only monthly and yearly Excel report endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse

from app.api.dependencies import CurrentAdmin, SessionDep
from app.schemas.reports import MonthlyReportRequest, YearlyReportRequest
from app.services.reports import EmptyReportError, ReportService

router = APIRouter(prefix="/reports")


def get_report_service(session: SessionDep) -> ReportService:
    """Construct the per-request report application service."""
    return ReportService(session)


ReportServiceDep = Annotated[ReportService, Depends(get_report_service)]

_EXCEL_MEDIA_TYPE = (
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
)


def _no_records() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail="No leave records exist in the selected period",
    )


def _excel_response(content: bytes, filename: str) -> StreamingResponse:
    return StreamingResponse(
        iter([content]),
        media_type=_EXCEL_MEDIA_TYPE,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/monthly", summary="Generate monthly Excel report")
def monthly_report(
    _: CurrentAdmin, data: MonthlyReportRequest, service: ReportServiceDep
) -> StreamingResponse:
    """Stream an Excel workbook of all leave records in one calendar month."""
    try:
        content = service.build_monthly_report(month=data.month, year=data.year)
    except EmptyReportError:
        raise _no_records() from None
    return _excel_response(
        content, f"leave-report-{data.year}-{data.month:02d}.xlsx"
    )


@router.post("/yearly", summary="Generate yearly Excel report")
def yearly_report(
    _: CurrentAdmin, data: YearlyReportRequest, service: ReportServiceDep
) -> StreamingResponse:
    """Stream an Excel workbook of all leave records in one calendar year."""
    try:
        content = service.build_yearly_report(year=data.year)
    except EmptyReportError:
        raise _no_records() from None
    return _excel_response(content, f"leave-report-{data.year}.xlsx")
