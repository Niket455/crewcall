from sqlalchemy import CheckConstraint, String, text
from sqlalchemy.orm import Mapped, mapped_column, validates

from app.db import Base
from app.demo import is_demo_email
from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin


class User(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "users"
    __table_args__ = (
        # Emails are case-insensitive. The app lowercases them (below), and the DB refuses any
        # row that slipped past, so "Asha@x.com" and "asha@x.com" can never be two accounts.
        CheckConstraint("email = lower(email)", name="email_lowercase"),
    )

    email: Mapped[str] = mapped_column(String(320), unique=True)  # 320 = max length per RFC
    password_hash: Mapped[str] = mapped_column(String(255))  # never the password itself
    full_name: Mapped[str] = mapped_column(String(120))
    # Soft "disable" instead of delete: their tasks, comments and activity history stay intact.
    is_active: Mapped[bool] = mapped_column(default=True, server_default=text("true"))

    @validates("email")
    def _normalize_email(self, _key: str, value: str) -> str:
        return value.strip().lower()

    @property
    def is_demo(self) -> bool:
        """One of the public demo's shared accounts, which may change very little (app/demo.py)."""
        return is_demo_email(self.email)

    def __repr__(self) -> str:
        return f"<User {self.id} {self.email}>"
