"""Reusable FastAPI dependencies for authenticated request handling."""

from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.security import InvalidAccessTokenError, get_admin_id_from_token
from app.database.session import get_db_session
from app.models.admin import Admin

SessionDep = Annotated[Session, Depends(get_db_session)]
bearer_scheme = HTTPBearer(auto_error=False)

_LOGIN_REDIRECT_PATH = "/admin/login"


def _bearer_credentials_token(
    credentials: HTTPAuthorizationCredentials | None,
) -> str | None:
    """Return the token from a bearer header, or None when absent."""
    if credentials is not None and credentials.scheme.lower() == "bearer":
        return credentials.credentials
    return None


def _resolve_active_admin(token: str | None, session: Session) -> Admin | None:
    """Resolve a JWT to an active administrator, or None when invalid."""
    if not token:
        return None
    try:
        admin_id = get_admin_id_from_token(token)
    except InvalidAccessTokenError:
        return None
    admin = session.get(Admin, admin_id)
    if admin is None or not admin.active:
        return None
    return admin


def get_current_admin(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    session: SessionDep,
) -> Admin:
    """Resolve a bearer token (or dashboard session cookie) to an active administrator.

    The cookie fallback lets the server-rendered dashboard authenticate the same
    JSON endpoints (report downloads) without exposing the token to JavaScript.
    """
    token = _bearer_credentials_token(credentials) or request.cookies.get("access_token")
    admin = _resolve_active_admin(token, session)
    if admin is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return admin


def get_current_admin_web(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    session: SessionDep,
) -> Admin:
    """Resolve an administrator for server-rendered pages, redirecting to login."""
    token = _bearer_credentials_token(credentials) or request.cookies.get("access_token")
    admin = _resolve_active_admin(token, session)
    if admin is None:
        raise HTTPException(
            status_code=status.HTTP_303_SEE_OTHER,
            headers={"Location": _LOGIN_REDIRECT_PATH},
        )
    return admin


def get_optional_admin_web(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    session: SessionDep,
) -> Admin | None:
    """Resolve an administrator for pages that work with or without a session."""
    token = _bearer_credentials_token(credentials) or request.cookies.get("access_token")
    return _resolve_active_admin(token, session)


CurrentAdmin = Annotated[Admin, Depends(get_current_admin)]
WebAdmin = Annotated[Admin, Depends(get_current_admin_web)]
OptionalWebAdmin = Annotated[Admin | None, Depends(get_optional_admin_web)]
