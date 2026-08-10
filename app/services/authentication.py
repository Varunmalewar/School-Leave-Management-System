"""Administrator authentication use cases."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import hash_password, verify_password
from app.models.admin import Admin
from app.services.errors import InvalidCredentialsError


def authenticate_admin(session: Session, username: str, password: str) -> Admin:
    """Return the active admin matching supplied credentials or fail safely."""
    admin = session.scalar(select(Admin).where(Admin.username == username))
    if admin is None or not admin.active or not verify_password(password, admin.password_hash):
        raise InvalidCredentialsError
    return admin


def create_admin(session: Session, username: str, password: str) -> Admin:
    """Create one administrator for controlled local provisioning workflows."""
    admin = Admin(username=username.strip(), password_hash=hash_password(password))
    session.add(admin)
    session.commit()
    session.refresh(admin)
    return admin
