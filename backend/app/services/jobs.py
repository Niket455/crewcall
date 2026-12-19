"""Background jobs: work that is too slow for a request (a model call takes 5-30 s).

A request calls `enqueue()` and answers at once with the job's id. The worker (app/worker.py)
takes jobs one by one with `claim_next()`, runs the handler registered for the job's kind, and
ends with `finish()`, `fail()` or `retry_later()`. The person who asked follows along through
`GET /jobs/{id}` and the live `job` message.

The rules that keep it safe:
- Claiming is one short transaction with FOR UPDATE SKIP LOCKED, committed before the work
  starts. Two workers (old and new server during a deploy) never take the same job, and no
  database connection is held during a model call.
- A job's attempt number is its claim ticket. finish/fail/retry_later only change the job if it
  is still running under that number, so a worker that was too slow (its job was handed out
  again) can't overwrite the newer run.
- A job left running by a server that died goes back to the queue after STALE_AFTER.

Job rows write no activity_log entry (agreed exception: system records, see app/models/ai.py).
"""

import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import Update, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.client import QuotaExhausted
from app.ai.generate import AIRunner, Caller
from app.ai.limits import Limits, check_daily
from app.config import get_settings
from app.errors import AILimitError, AIUnavailableError, NotFoundError
from app.models import Job, JobError, JobStatus, User
from app.services import announce

MAX_ATTEMPTS = 3
# Longer than any job can take: two model calls of at most 100 s each, plus waiting for a slot.
STALE_AFTER = timedelta(minutes=5)
HOUR = timedelta(hours=1)


@dataclass(frozen=True)
class JobContext:
    """What a handler gets besides its job: the model, and who the calls are for."""

    ai: AIRunner
    caller: Caller


Handler = Callable[[Job, JobContext], Awaitable[dict[str, Any]]]


class JobGone(Exception):
    """Raised by a handler when what the job was for no longer exists (fails it as `gone`)."""


# kind -> handler. A feature registers its own with @handles("plan_draft").
HANDLERS: dict[str, Handler] = {}


def handles(kind: str) -> Callable[[Handler], Handler]:
    def register(handler: Handler) -> Handler:
        if kind in HANDLERS:
            raise ValueError(f"job kind {kind!r} has two handlers")
        HANDLERS[kind] = handler
        return handler

    return register


# --- waking the worker ----------------------------------------------------------------------------

# The worker adds a callback here while it runs. One server process, so a new job can wake it
# directly; it also looks every few seconds, for retries and for jobs other servers queued.
_wakers: set[Callable[[], None]] = set()


def add_waker(wake: Callable[[], None]) -> None:
    _wakers.add(wake)


def remove_waker(wake: Callable[[], None]) -> None:
    _wakers.discard(wake)


def _wake_workers() -> None:
    for wake in list(_wakers):
        wake()


# --- for requests ---------------------------------------------------------------------------------


async def enqueue(
    session: AsyncSession,
    user: User,
    *,
    kind: str,
    payload: dict[str, Any],
    team_id: uuid.UUID | None = None,
    limits: Limits | None = None,
    now: datetime | None = None,
) -> Job:
    """Queue AI work for `user`, after the limits that can be checked now. Commits."""
    settings = get_settings()
    if settings.ai_provider == "off":
        raise AIUnavailableError()
    if kind not in HANDLERS:
        raise ValueError(f"no handler for job kind {kind!r}")  # a bug, not a user error
    limits = limits or Limits.from_settings(settings)
    now = now or datetime.now(UTC)

    recent = list(
        await session.scalars(
            select(Job.created_at)
            .where(Job.user_id == user.id, Job.created_at > now - HOUR)
            .order_by(Job.created_at)
        )
    )
    if len(recent) >= limits.user_per_hour:
        wait = recent[len(recent) - limits.user_per_hour] + HOUR - now
        raise AILimitError(
            "You've asked for a lot of AI help this hour. Please try again a bit later.",
            retry_after=round(wait.total_seconds()),
        )
    try:
        await check_daily(session, limits, is_demo=user.is_demo, now=now)
    except QuotaExhausted as exc:
        retry_at = exc.retry_at or now + HOUR
        raise AILimitError(
            "AI help has done enough for today. Please try again tomorrow.",
            retry_after=round((retry_at - now).total_seconds()),
        ) from None

    job = Job(kind=kind, user_id=user.id, team_id=team_id, payload=payload)
    session.add(job)
    await session.flush()
    await announce.job_changed(session, job)
    await session.commit()
    _wake_workers()
    return job


async def get_job(session: AsyncSession, user: User, job_id: uuid.UUID) -> Job:
    """Someone else's job is 404, like a team you aren't on."""
    job = await session.get(Job, job_id)
    if job is None or job.user_id != user.id:
        raise NotFoundError("Job not found")
    return job


# --- for the worker -------------------------------------------------------------------------------


def claim_statement() -> Update:
    """Take the next job that may run now. Rows another worker has locked are skipped, not
    waited for."""
    next_job = (
        select(Job.id)
        .where(Job.status == JobStatus.QUEUED, Job.run_after <= func.now())
        .order_by(Job.run_after, Job.created_at)
        .limit(1)
        .with_for_update(skip_locked=True)
        .scalar_subquery()
    )
    return (
        update(Job)
        .where(Job.id == next_job)
        .values(status=JobStatus.RUNNING, started_at=func.now(), attempts=Job.attempts + 1)
        .returning(Job)
        .execution_options(synchronize_session=False)
    )


async def claim_next(session: AsyncSession) -> Job | None:
    job = (await session.scalars(claim_statement())).one_or_none()
    if job is None:
        await session.rollback()
        return None
    await announce.job_changed(session, job)
    await session.commit()
    return job


async def finish(
    session: AsyncSession, job_id: uuid.UUID, attempt: int, result: dict[str, Any]
) -> bool:
    """Save the result. False if the job was no longer ours (it was handed out again)."""
    job = await _update_own(
        session,
        job_id,
        attempt,
        status=JobStatus.DONE,
        result=result,
        error_code=None,
        error=None,
        retry_at=None,
        finished_at=func.now(),
    )
    if job is None:
        return False
    await announce.job_changed(session, job)
    await session.commit()
    return True


async def fail(
    session: AsyncSession,
    job_id: uuid.UUID,
    attempt: int,
    code: JobError,
    error: str,
    *,
    retry_at: datetime | None = None,
) -> bool:
    job = await _update_own(
        session,
        job_id,
        attempt,
        status=JobStatus.FAILED,
        error_code=code,
        error=error[:2000],
        retry_at=retry_at,
        finished_at=func.now(),
    )
    if job is None:
        return False
    await announce.job_changed(session, job)
    await session.commit()
    return True


async def retry_later(
    session: AsyncSession, job_id: uuid.UUID, attempt: int, delay: float, error: str
) -> bool:
    job = await _update_own(
        session,
        job_id,
        attempt,
        status=JobStatus.QUEUED,
        error=error[:2000],
        run_after=func.now() + timedelta(seconds=delay),
    )
    if job is None:
        return False
    await announce.job_changed(session, job)
    await session.commit()
    return True


async def requeue_stale(session: AsyncSession) -> int:
    """Jobs left running by a server that stopped mid-way: back to the queue, or failed for good
    after MAX_ATTEMPTS. Returns how many were changed."""
    stale = list(
        await session.scalars(
            select(Job)
            .where(Job.status == JobStatus.RUNNING, Job.started_at < func.now() - STALE_AFTER)
            .with_for_update(skip_locked=True)
        )
    )
    for job in stale:
        if job.attempts >= MAX_ATTEMPTS:
            job.status = JobStatus.FAILED
            job.error_code = JobError.UNAVAILABLE
            job.error = "the server stopped while working on it, too many times"
            job.finished_at = func.now()
        else:
            job.status = JobStatus.QUEUED
            job.run_after = func.now()
        await announce.job_changed(session, job)
    await session.commit()
    return len(stale)


async def _update_own(
    session: AsyncSession, job_id: uuid.UUID, attempt: int, **values: Any
) -> Job | None:
    statement = (
        update(Job)
        .where(Job.id == job_id, Job.status == JobStatus.RUNNING, Job.attempts == attempt)
        .values(**values)
        .returning(Job)
        .execution_options(synchronize_session=False)
    )
    job = (await session.scalars(statement)).one_or_none()
    if job is None:
        await session.rollback()
    return job
