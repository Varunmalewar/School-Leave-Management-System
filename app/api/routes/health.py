"""Infrastructure health endpoints."""

from fastapi import APIRouter
from pydantic import BaseModel

from app.core.config import get_settings

router = APIRouter()


class HealthResponse(BaseModel):
    status: str
    environment: str


@router.get("/health", response_model=HealthResponse, summary="Application health")
def health_check() -> HealthResponse:
    """Return a non-sensitive liveness response."""
    settings = get_settings()
    return HealthResponse(status="ok", environment=settings.app_env)
