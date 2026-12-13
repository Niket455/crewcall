import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin


class Comment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A note on a task. Visible to whoever can see the task."""

    __tablename__ = "comments"

    task_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tasks.id", ondelete="CASCADE"), index=True
    )
    # SET NULL: if an account is ever deleted, the conversation stays readable.
    author_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    body: Mapped[str] = mapped_column(Text)
    # Set by the app when the author edits the text; shown as "(edited)".
    edited_at: Mapped[datetime | None]
    # A thread must read in exact order. now() is the same for a whole transaction, while
    # clock_timestamp() is the real moment, so rows can never tie.
    created_at: Mapped[datetime] = mapped_column(server_default=func.clock_timestamp())
