"""Secure interactive CLI for provisioning an administrator account."""

import argparse
from getpass import getpass

from sqlalchemy import select

from app.database.session import SessionLocal
from app.models.admin import Admin
from app.services.authentication import create_admin


def main() -> None:
    """Create one unique administrator without exposing a password in shell history."""
    parser = argparse.ArgumentParser(description="Create an SLMS administrator")
    parser.add_argument("username", help="Administrator username")
    args = parser.parse_args()
    username = args.username.strip()
    if not username:
        parser.error("username must not be blank")

    password = getpass("Password: ")
    confirmation = getpass("Confirm password: ")
    if not password:
        parser.error("password must not be blank")
    if password != confirmation:
        parser.error("passwords do not match")

    with SessionLocal() as session:
        existing = session.scalar(select(Admin.id).where(Admin.username == username))
        if existing is not None:
            parser.error("an administrator with this username already exists")
        create_admin(session, username, password)
    print(f"Administrator '{username}' created.")


if __name__ == "__main__":
    main()
