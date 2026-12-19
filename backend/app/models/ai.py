"""Background jobs and the record of every call to a model (docs/ai.md).

Both are system records, not changes to a team's plan, so they write no activity_log entry (an
agreed exception, like the scan's notifications). What a job produces is only a draft: it reaches
the plan through the normal services, which log as usual.
"""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import ForeignKey, Index, String, Text, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin, text_enum


class JobStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"


class JobError(StrEnum):
    """Why a job failed, for the app to put into words."""

    LIMIT_REACHED = "limit_reached"  # ours or Google's daily quota; see retry_at
    BUSY = "busy"  # Google kept saying "too many requests"
    UNAVAILABLE = "unavailable"  # Google didn't answer, or answered with an error
    REFUSED = "refused"  # the model's safety filters
    INVALID_OUTPUT = "invalid_output"  # still wrong after one repair
    GONE = "gone"  # what the job was for (an event, say) was deleted meanwhile
    INTERNAL = "internal"  # a bug on our side


class Job(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "jobs"
    __table_args__ = (
        # The worker's question: "the next job that may run now". Only queued rows are in it.
        Index(
            "ix_jobs_queued_run_after",
            "run_after",
            postgresql_where=text("status = 'queued'"),
        ),
        # The per-person limit: "jobs this person asked for in the last hour".
        Index("ix_jobs_user_id_created_at", "user_id", "created_at"),
    )

    # Plain text, not text_enum: kinds come and go with features, and the worker refuses one it
    # doesn't know. A CHECK would only mean a migration per feature.
    kind: Mapped[str] = mapped_column(String(40))
    status: Mapped[JobStatus] = mapped_column(
        text_enum(JobStatus, "status"), default=JobStatus.QUEUED
    )
    # Only the person who asked may read the job. Their job goes when they do.
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    team_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("teams.id", ondelete="CASCADE"))
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    result: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    error_code: Mapped[JobError | None] = mapped_column(text_enum(JobError, "error_code"))
    error: Mapped[str | None] = mapped_column(Text)  # for logs and developers, not for users
    retry_at: Mapped[datetime | None]  # with limit_reached: when asking again can work
    # Each claim adds one. A job's attempt number is also its claim ticket: a worker may only
    # finish the job if the number is still the one it claimed (see services/jobs.py).
    attempts: Mapped[int] = mapped_column(default=0, server_default=text("0"))
    run_after: Mapped[datetime] = mapped_column(server_default=func.now())
    started_at: Mapped[datetime | None]
    finished_at: Mapped[datetime | None]
    # When the person acted on the result (e.g. added a draft to the plan): a result is used once.
    used_at: Mapped[datetime | None]


class AIOutcome(StrEnum):
    OK = "ok"
    INVALID_OUTPUT = "invalid_output"
    RATE_LIMITED = "rate_limited"
    QUOTA_EXHAUSTED = "quota_exhausted"
    PROVIDER_ERROR = "provider_error"
    REFUSED = "refused"


class AIGeneration(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One call to a model, whatever happened. A repair is a second row with attempt 2.

    Rows are counted for the daily limits, so a call that reached the model always has one.
    """

    __tablename__ = "ai_generations"
    __table_args__ = (
        # The daily limits count today's rows: all of them, or the demo's.
        Index("ix_ai_generations_created_at", "created_at"),
    )

    job_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("jobs.id", ondelete="SET NULL"), index=True
    )
    # SET NULL: the numbers outlive the person and the team; the words don't (see below).
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    team_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("teams.id", ondelete="SET NULL"), index=True
    )
    is_demo: Mapped[bool] = mapped_column(default=False, server_default=text("false"))
    prompt_name: Mapped[str] = mapped_column(String(60))
    prompt_version: Mapped[int]
    model: Mapped[str] = mapped_column(String(60))
    outcome: Mapped[AIOutcome] = mapped_column(text_enum(AIOutcome, "outcome"))
    attempt: Mapped[int]
    input_tokens: Mapped[int | None]
    output_tokens: Mapped[int | None]
    latency_ms: Mapped[int]
    # What the model got and what it said, to understand a bad answer and to collect eval cases.
    # The worker empties both after 30 days; the numbers above stay.
    input_text: Mapped[str | None] = mapped_column(Text)
    output_text: Mapped[str | None] = mapped_column(Text)
    error: Mapped[str | None] = mapped_column(Text)
    # Many rows can come from one job in the same second; clock_timestamp() still orders them.
    created_at: Mapped[datetime] = mapped_column(server_default=func.clock_timestamp())
