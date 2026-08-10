"""Administrator authentication endpoints."""

from fastapi import APIRouter, HTTPException, status

from app.api.dependencies import SessionDep
from app.core.security import create_access_token
from app.schemas.auth import AccessTokenResponse, LoginRequest
from app.services.authentication import authenticate_admin
from app.services.errors import InvalidCredentialsError

router = APIRouter(prefix="/auth")


@router.post("/login", response_model=AccessTokenResponse, summary="Administrator login")
def login(credentials: LoginRequest, session: SessionDep) -> AccessTokenResponse:
    """Authenticate an administrator and return a bearer access token."""
    try:
        admin = authenticate_admin(session, credentials.username, credentials.password)
    except InvalidCredentialsError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password",
            headers={"WWW-Authenticate": "Bearer"},
        ) from None
    return AccessTokenResponse(access_token=create_access_token(admin.id))
