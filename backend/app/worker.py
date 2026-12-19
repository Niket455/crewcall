"""The job worker: runs background jobs inside the API process (services/jobs.py has the rules).

Inside the API, not a separate service: free Render runs one process, and a worker service would
cost money. The work is waiting on the model, not the CPU, so it doesn't slow requests down.
Started in main.py's lifespan when AI is on; stopping the server puts its running job back.
"""

import asyncio
import contextlib
import logging
import time
from datetime import timedelta

from sqlalchemy import ColumnElement, delete, func, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app import logs
from app.ai.client import (
    InvalidOutput,
    ProviderError,
    QuotaExhausted,
    RateLimited,
    Refused,
)
from app.ai.generate import AIRunner, Caller
from app.models import AIGeneration, Job, JobError, JobStatus, User
from app.services import jobs

logger = logging.getLogger(__name__)

CHECK_EVERY = 10.0  # seconds between looks at the queue when nobody wakes the worker
MAINTAIN_EVERY = 60.0
CLEAN_UP_EVERY = 3600.0
AFTER_A_CRASH = 5.0  # pause after an unexpected error, so a broken database isn't hammered
RATE_LIMITED_WAIT = 30.0  # when Google says "too many" without saying how long to wait
PROVIDER_RETRY_WAITS = (10.0, 60.0)  # after the 1st and 2nd failed attempt
KEEP_TEXT_FOR = timedelta(days=30)  # prompt and answer words in ai_generations
KEEP_JOBS_FOR = timedelta(days=30)  # finished jobs


class Worker:
    def __init__(
        self,
        ai: AIRunner,
        sessions: async_sessionmaker[AsyncSession],
        *,
        concurrency: int = 1,
        check_every: float = CHECK_EVERY,
    ) -> None:
        self.ai = ai
        self.sessions = sessions
        self.concurrency = concurrency
        self.check_every = check_every
        self._wake = asyncio.Event()

    def wake(self) -> None:
        self._wake.set()

    async def run(self) -> None:
        """Work until cancelled."""
        jobs.add_waker(self.wake)
        try:
            async with asyncio.TaskGroup() as group:
                for _ in range(self.concurrency):
                    group.create_task(self._work())
                group.create_task(self._maintain())
        finally:
            jobs.remove_waker(self.wake)

    async def _work(self) -> None:
        while True:
            # Cleared before looking, so a job queued while we look wakes us up again at once.
            self._wake.clear()
            try:
                worked = await self.run_once()
            except Exception:
                logger.exception("The job worker failed; trying again in %ss", AFTER_A_CRASH)
                await asyncio.sleep(AFTER_A_CRASH)
                continue
            if not worked:
                with contextlib.suppress(TimeoutError):
                    async with asyncio.timeout(self.check_every):
                        await self._wake.wait()

    async def _maintain(self) -> None:
        last_clean_up = float("-inf")
        while True:
            try:
                async with self.sessions() as session:
                    if requeued := await jobs.requeue_stale(session):
                        logger.warning("Put back %s job(s) that a stopped server left", requeued)
                if time.monotonic() - last_clean_up >= CLEAN_UP_EVERY:
                    await self.clean_up()
                    last_clean_up = time.monotonic()
            except Exception:
                logger.exception("Job maintenance failed")
            await asyncio.sleep(MAINTAIN_EVERY)

    async def run_once(self) -> bool:
        """Run the next job, if one may run now. True if there was one."""
        async with self.sessions() as session:
            job = await jobs.claim_next(session)
            if job is None:
                return False
            user = await session.get(User, job.user_id)
        caller = Caller(
            user_id=job.user_id,
            team_id=job.team_id,
            is_demo=bool(user and user.is_demo),
            job_id=job.id,
        )
        # Every line written while the job runs (the ai.call line, a crash) names the job.
        token = logs.start(
            logs.LogContext(job_id=job.id, user_id=job.user_id, demo=caller.is_demo or None)
        )
        try:
            await self._run(job, caller)
        except asyncio.CancelledError:
            # The server is stopping: give the job back now instead of after STALE_AFTER.
            with contextlib.suppress(Exception):
                await asyncio.shield(self._give_back(job))
            raise
        finally:
            logs.end(token)
        return True

    async def _run(self, job: Job, caller: Caller) -> None:
        handler = jobs.HANDLERS.get(job.kind)
        if handler is None:
            await self._fail(job, JobError.INTERNAL, f"no handler for {job.kind!r}")
            return
        try:
            result = await handler(job, jobs.JobContext(ai=self.ai, caller=caller))
        except RateLimited as exc:
            if job.attempts < jobs.MAX_ATTEMPTS:
                await self._retry(job, exc.retry_after or RATE_LIMITED_WAIT, str(exc))
            else:
                await self._fail(job, JobError.BUSY, str(exc))
        except ProviderError as exc:
            if exc.retryable and job.attempts < jobs.MAX_ATTEMPTS:
                await self._retry(job, PROVIDER_RETRY_WAITS[job.attempts - 1], str(exc))
            else:
                await self._fail(job, JobError.UNAVAILABLE, str(exc))
        except QuotaExhausted as exc:
            await self._fail(job, JobError.LIMIT_REACHED, str(exc), retry_at=exc.retry_at)
        except Refused as exc:
            await self._fail(job, JobError.REFUSED, str(exc))
        except InvalidOutput as exc:
            await self._fail(job, JobError.INVALID_OUTPUT, str(exc))
        except jobs.JobGone as exc:
            await self._fail(job, JobError.GONE, str(exc) or "gone")
        except Exception as exc:
            logger.exception("Job %s (%s) failed with a bug", job.id, job.kind)
            await self._fail(job, JobError.INTERNAL, type(exc).__name__)
        else:
            async with self.sessions() as session:
                if not await jobs.finish(session, job.id, job.attempts, result):
                    logger.warning("Job %s was handed out again; dropped this result", job.id)

    async def _retry(self, job: Job, delay: float, error: str) -> None:
        async with self.sessions() as session:
            await jobs.retry_later(session, job.id, job.attempts, delay, error)

    async def _fail(self, job: Job, code: JobError, error: str, **kwargs) -> None:
        async with self.sessions() as session:
            await jobs.fail(session, job.id, job.attempts, code, error, **kwargs)

    async def _give_back(self, job: Job) -> None:
        async with self.sessions() as session:
            await jobs.retry_later(session, job.id, job.attempts, 0, "the server stopped")

    async def clean_up(self) -> None:
        """Forget the words of old model calls (the numbers stay), and old finished jobs."""
        async with self.sessions() as session:
            await session.execute(
                update(AIGeneration)
                .where(
                    AIGeneration.created_at < _now_minus(KEEP_TEXT_FOR),
                    (AIGeneration.input_text.is_not(None))
                    | (AIGeneration.output_text.is_not(None)),
                )
                .values(input_text=None, output_text=None)
            )
            await session.execute(
                delete(Job).where(
                    Job.status.in_([JobStatus.DONE, JobStatus.FAILED]),
                    Job.finished_at < _now_minus(KEEP_JOBS_FOR),
                )
            )
            await session.commit()


def _now_minus(age: timedelta) -> ColumnElement:
    return func.now() - age
