import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import ForeignKey, Index, String, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.base import UUIDPrimaryKeyMixin


class ActivityLog(UUIDPrimaryKeyMixin, Base):
    """Append-only history: who did what, when. Rows are inserted, never updated or deleted
    by the app.

    Written in the same transaction as the change it describes (app/services/activity.py), so the
    log and the data can never disagree: either both are saved or neither is.
    """

    __tablename__ = "activity_log"
    __mapper_args__ = {"eager_defaults": True}  # read created_at back on INSERT (async-safe)
    __table_args__ = (
        # Every read is "newest first, for this team / event / task".
        Index("ix_activity_log_team_id_created_at", "team_id", "created_at"),
        Index("ix_activity_log_event_id_created_at", "event_id", "created_at"),
        Index("ix_activity_log_task_id_created_at", "task_id", "created_at"),
    )

    team_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("teams.id", ondelete="CASCADE"))
    # SET NULL, not CASCADE: deleting an event must not erase the record that it was deleted.
    event_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("events.id", ondelete="SET NULL"))
    # Deliberately no foreign key: the history of a deleted task stays linked to its id.
    task_id: Mapped[uuid.UUID | None]
    actor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    action: Mapped[str] = mapped_column(String(50))  # e.g. "task.status_changed"
    details: Mapped[dict[str, Any]] = mapped_column(
        JSONB, default=dict, server_default=text("'{}'::jsonb")
    )
    # clock_timestamp(), not now(): now() is fixed for the whole transaction, so several entries
    # written together would tie. clock_timestamp() keeps them in the order they happened.
    # No updated_at: entries never change.
    created_at: Mapped[datetime] = mapped_column(server_default=func.clock_timestamp())
