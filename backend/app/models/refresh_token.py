import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin


class RefreshToken(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One row per refresh token ever issued.

    A login starts a *family* (one device/browser session). Every refresh revokes the current
    token and issues the next one in the same family. If an already-revoked token is presented
    again, someone has a stolen copy, so the whole family is revoked and that session must
    log in again.
    """

    __tablename__ = "refresh_tokens"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,  # index: "sign out everywhere"
    )
    family_id: Mapped[uuid.UUID] = mapped_column(index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)  # SHA-256 hex, never raw
    expires_at: Mapped[datetime]
    revoked_at: Mapped[datetime | None]
