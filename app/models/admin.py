"""Administrator credential persistence model."""

from sqlalchemy import Boolean, CheckConstraint, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, CreatedAtMixin


class Admin(CreatedAtMixin, Base):
    """An administrator allowed to access protected management APIs."""

    __tablename__ = "admins"
    __table_args__ = (
        CheckConstraint("length(trim(username)) > 0", name="ck_admins_username_not_blank"),
        CheckConstraint(
            "length(trim(password_hash)) > 0", name="ck_admins_password_hash_not_blank"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
