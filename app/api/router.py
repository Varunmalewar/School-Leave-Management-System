"""Versioned API route composition."""

from fastapi import APIRouter

from app.api.routes.auth import router as auth_router
from app.api.routes.health import router as health_router
from app.api.routes.holidays import router as holidays_router
from app.api.routes.leave_records import router as leave_records_router
from app.api.routes.reports import router as reports_router
from app.api.routes.teachers import router as teachers_router
from app.api.routes.whatsapp import router as whatsapp_router

api_router = APIRouter()
api_router.include_router(health_router, tags=["health"])
api_router.include_router(holidays_router, tags=["holidays"])
api_router.include_router(auth_router, tags=["authentication"])
api_router.include_router(teachers_router, tags=["teachers"])
api_router.include_router(leave_records_router, tags=["leave-records"])
api_router.include_router(reports_router, tags=["reports"])
api_router.include_router(whatsapp_router, tags=["whatsapp"])
