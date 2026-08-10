"""Password hashing and JWT access-token utilities."""

from datetime import UTC, datetime, timedelta

import jwt
from jwt import InvalidTokenError
from pwdlib import PasswordHash

from app.core.config import get_settings

password_hasher = PasswordHash.recommended()


class InvalidAccessTokenError(Exception):
    """Raised when an access token cannot identify an active administrator."""


def hash_password(password: str) -> str:
    """Hash a plaintext administrator password with Argon2."""
    return password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a plaintext password against an Argon2 hash."""
    return password_hasher.verify(password, password_hash)


def create_access_token(admin_id: int) -> str:
    """Issue a time-limited JWT for one authenticated administrator."""
    settings = get_settings()
    issued_at = datetime.now(UTC)
    expires_at = issued_at + timedelta(minutes=settings.access_token_expire_minutes)
    payload = {
        "sub": str(admin_id),
        "type": "access",
        "iat": issued_at,
        "exp": expires_at,
    }
    return jwt.encode(
        payload,
        settings.jwt_secret_key.get_secret_value(),
        algorithm=settings.jwt_algorithm,
    )


def get_admin_id_from_token(token: str) -> int:
    """Validate an access token and return its administrator identifier."""
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key.get_secret_value(),
            algorithms=[settings.jwt_algorithm],
        )
        subject = payload.get("sub")
        if payload.get("type") != "access" or not isinstance(subject, str):
            raise InvalidAccessTokenError
        return int(subject)
    except (InvalidTokenError, TypeError, ValueError) as error:
        raise InvalidAccessTokenError from error
