"""Event -> Function -> Task.

A wedding (Event) has functions (Mehendi, Sangeet, ...). A task belongs to an event and
optionally to one of its functions: "book the hotel block" is event-wide, "set up Sangeet stage"
belongs to the Sangeet. Every task stores event_id, so "all tasks of this event" is one simple
indexed query either way.
"""

import uuid
from datetime import date, datetime
from enum import StrEnum

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin, text_enum


class TaskPriority(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    URGENT = "urgent"


class TaskStatus(StrEnum):
    TODO = "todo"
    IN_PROGRESS = "in_progress"
    BLOCKED = "blocked"
    DONE = "done"


class Event(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "events"
    __table_args__ = (CheckConstraint("ends_on >= starts_on", name="dates_in_order"),)

    team_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("teams.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(120))
    # IANA name like "Asia/Kolkata". Times are stored in UTC; this says how to show them, and how
    # to read times the planner types without an offset.
    timezone: Mapped[str] = mapped_column(String(64))
    starts_on: Mapped[date]  # local calendar dates in the event's timezone
    ends_on: Mapped[date]


class Function(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "functions"
    __table_args__ = (CheckConstraint("end_at > start_at", name="times_in_order"),)

    event_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("events.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(120))
    venue: Mapped[str | None] = mapped_column(String(200))
    start_at: Mapped[datetime]
    end_at: Mapped[datetime]


class Task(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "tasks"
    __table_args__ = (
        CheckConstraint("est_minutes > 0", name="est_minutes_positive"),
        # The time engine's scan: "open tasks with a deadline, by deadline". Partial, so done
        # tasks (most of them, once an event is over) cost nothing.
        Index(
            "ix_tasks_open_due_at",
            "due_at",
            postgresql_where=text("status <> 'done' AND due_at IS NOT NULL"),
        ),
        # "My tasks": a person's open tasks by deadline, and their done tasks newest first (one
        # page at a time). Partial, so each holds only the rows its list asks for.
        Index(
            "ix_tasks_open_assignee",
            "assignee_id",
            "due_at",
            postgresql_where=text("status <> 'done'"),
        ),
        Index(
            "ix_tasks_done_assignee",
            "assignee_id",
            text("completed_at DESC"),
            text("id DESC"),
            postgresql_where=text("status = 'done'"),
        ),
    )

    event_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("events.id", ondelete="CASCADE"), index=True
    )
    # SET NULL: deleting a function moves its tasks up to event level instead of deleting work.
    function_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("functions.id", ondelete="SET NULL"), index=True
    )
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    priority: Mapped[TaskPriority] = mapped_column(
        text_enum(TaskPriority, "task_priority"),
        default=TaskPriority.MEDIUM,
        server_default=TaskPriority.MEDIUM.value,  # also for raw-SQL seeds
    )
    status: Mapped[TaskStatus] = mapped_column(
        text_enum(TaskStatus, "task_status"),
        default=TaskStatus.TODO,
        server_default=TaskStatus.TODO.value,
    )
    # Must be an approved member of the event's team (checked in the service on every write).
    assignee_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        index=True,  # index: "My Tasks"
    )
    due_at: Mapped[datetime | None]
    est_minutes: Mapped[int | None]  # "est_duration": feeds the at-risk rule in Phase 2
    completed_at: Mapped[datetime | None]  # set when status becomes done, cleared if reopened
