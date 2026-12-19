"""In-app notifications, written by the time engine (`app/services/scan.py`).

Exactly-once delivery is the database's job, not the code's: `dedupe_key` is UNIQUE and the scan
inserts with ON CONFLICT DO NOTHING. Running the scan twice, or two scans at once, can never
send a reminder twice.
"""

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import ForeignKey, Index, String, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin, text_enum


class NotificationKind(StrEnum):
    DUE_24H = "due_24h"
    DUE_2H = "due_2h"
    OVERDUE = "overdue"


class Notification(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "notifications"
    # The list query: "my notifications, newest first".
    __table_args__ = (
        Index("ix_notifications_user_id_created_at", "user_id", "created_at"),
        # The red unread count, polled by every open page: only unread rows are in it.
        Index("ix_notifications_unread_user", "user_id", postgresql_where=text("read_at IS NULL")),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # CASCADE: a reminder about a deleted task is useless. Indexed so that delete stays cheap.
    task_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tasks.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[NotificationKind] = mapped_column(text_enum(NotificationKind, "kind"))
    # The deadline this notification was about. The task's due_at may move later; the text
    # ("was due Sun 14 Feb, 15:00") must still describe what we warned about.
    due_at: Mapped[datetime]
    # "{kind}:{task_id}:{user_id}:{due_at UTC}". due_at is part of it so that a moved deadline
    # gets fresh reminders; user_id so that a new assignee does too.
    dedupe_key: Mapped[str] = mapped_column(String(200), unique=True)
    read_at: Mapped[datetime | None]
    # One scan inserts many rows in one statement; clock_timestamp() still orders them.
    created_at: Mapped[datetime] = mapped_column(server_default=func.clock_timestamp())
