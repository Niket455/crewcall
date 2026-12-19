"""Background jobs: queueing and its limits, who may read a job, and the worker (claiming with
SKIP LOCKED, results, failures and retries, stale jobs, stopping, clean-up).

The first group uses the usual rolled-back session. The worker opens its own sessions, so those
tests use `committed` (real commits, database emptied afterwards).
"""

import asyncio
import json
import logging
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select, update

from app import logs
from app.ai.client import (
    LLMRequest,
    ProviderError,
    QuotaExhausted,
    RateLimited,
    Refused,
)
from app.ai.fake import FakeClient
from app.ai.generate import AIRunner
from app.ai.limits import Limits
from app.config import get_settings
from app.errors import AILimitError, AIUnavailableError
from app.models import AIGeneration, Job, JobError, JobStatus, User
from app.services import jobs
from app.worker import Worker
from tests.ai_samples import GOOD, SAMPLE, Question

ROOMY = Limits(per_minute=100, per_day=100, demo_per_day=100, user_per_hour=100)
PAYLOAD = {"topic": "colours", "count": 2}


async def sample(job: Job, ctx: jobs.JobContext) -> dict:
    answer = await ctx.ai.generate(SAMPLE, Question.model_validate(job.payload), ctx.caller)
    return answer.model_dump()


@pytest.fixture(autouse=True)
def ai_on(monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "ai_provider", "fake")
    monkeypatch.setitem(jobs.HANDLERS, "sample", sample)


# --- queueing, and reading a job ------------------------------------------------------------------


async def test_nothing_is_queued_while_ai_is_off(db_session, make_user, monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "ai_provider", "off")
    asha = await make_user()
    with pytest.raises(AIUnavailableError):
        await jobs.enqueue(db_session, asha.user, kind="sample", payload=PAYLOAD)


async def test_an_unknown_kind_is_a_bug(db_session, make_user) -> None:
    asha = await make_user()
    with pytest.raises(ValueError, match="no handler"):
        await jobs.enqueue(db_session, asha.user, kind="nonsense", payload={})


async def test_one_person_can_ask_only_so_often_per_hour(db_session, make_user) -> None:
    asha, ravi = await make_user("Asha"), await make_user("Ravi")
    limits = Limits(100, 100, 100, user_per_hour=2)
    for _ in range(2):
        await jobs.enqueue(db_session, asha.user, kind="sample", payload=PAYLOAD, limits=limits)
    with pytest.raises(AILimitError) as raised:
        await jobs.enqueue(db_session, asha.user, kind="sample", payload=PAYLOAD, limits=limits)

    assert raised.value.status_code == 429
    assert 3500 < int(raised.value.headers["Retry-After"]) <= 3600
    await jobs.enqueue(db_session, ravi.user, kind="sample", payload=PAYLOAD, limits=limits)


async def test_nothing_is_queued_once_todays_calls_are_used_up(db_session, make_user) -> None:
    asha = await make_user()
    db_session.add(AIGeneration(**record_values()))
    await db_session.flush()
    limits = Limits(100, per_day=1, demo_per_day=1, user_per_hour=9)
    with pytest.raises(AILimitError, match="enough for today") as raised:
        await jobs.enqueue(db_session, asha.user, kind="sample", payload=PAYLOAD, limits=limits)
    assert int(raised.value.headers["Retry-After"]) <= 25 * 3600


async def test_only_the_person_who_asked_can_read_a_job(client, db_session, make_user) -> None:
    asha, ravi = await make_user("Asha"), await make_user("Ravi")
    job = await jobs.enqueue(db_session, asha.user, kind="sample", payload=PAYLOAD)
    url = f"/jobs/{job.id}"

    response = await client.get(url, headers=asha.headers)
    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["id"], body["kind"], body["status"]) == (str(job.id), "sample", "queued")
    assert body["result"] is None and body["error_code"] is None
    assert (await client.get(url, headers=ravi.headers)).status_code == 404
    assert (await client.get(f"/jobs/{uuid.uuid4()}", headers=asha.headers)).status_code == 404
    assert (await client.get(url)).status_code == 401


# --- the worker -----------------------------------------------------------------------------------


def record_values(**overrides) -> dict:
    values = dict(
        prompt_name="sample",
        prompt_version=1,
        model="fake",
        outcome="ok",
        attempt=1,
        latency_ms=5,
    )
    return values | overrides


async def person(committed, email: str = "asha@example.com") -> User:
    async with committed.sessions() as session:
        user = User(email=email, password_hash="unused", full_name="Asha")
        session.add(user)
        await session.commit()
        return user


async def queue(committed, user: User, kind: str = "sample") -> uuid.UUID:
    async with committed.sessions() as session:
        job = await jobs.enqueue(session, user, kind=kind, payload=PAYLOAD, limits=ROOMY)
        return job.id


async def load(committed, job_id: uuid.UUID) -> Job:
    async with committed.sessions() as session:
        return await session.get(Job, job_id)


def worker(committed, *answers, **kwargs) -> Worker:
    return Worker(
        AIRunner(FakeClient(answers), committed.sessions, ROOMY), committed.sessions, **kwargs
    )


async def make_due(committed, job_id: uuid.UUID) -> None:
    """Skip a retry's wait."""
    async with committed.sessions() as session:
        await session.execute(update(Job).where(Job.id == job_id).values(run_after=func.now()))
        await session.commit()


async def test_the_worker_runs_a_job_and_saves_the_result(committed) -> None:
    asha = await person(committed)
    job_id = await queue(committed, asha)
    work = worker(committed, GOOD)

    assert await work.run_once() is True
    assert await work.run_once() is False  # nothing left
    job = await load(committed, job_id)
    assert (job.status, job.result, job.attempts) == (JobStatus.DONE, {"items": ["red", "blue"]}, 1)
    assert job.started_at is not None and job.finished_at is not None
    async with committed.sessions() as session:
        [row] = await session.scalars(select(AIGeneration))
    assert (row.job_id, row.user_id, row.is_demo) == (job_id, asha.id, False)


async def test_lines_written_during_a_job_name_it(committed) -> None:
    lines: list[dict] = []

    class Capture(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            lines.append(json.loads(logs.JsonFormatter().format(record)))

    asha = await person(committed)
    job_id = await queue(committed, asha)
    handler = Capture()
    logging.getLogger("app").addHandler(handler)
    try:
        await worker(committed, GOOD).run_once()
    finally:
        logging.getLogger("app").removeHandler(handler)
    [line] = [line for line in lines if line["msg"].startswith("ai.call")]
    assert (line["job_id"], line["user_id"]) == (str(job_id), str(asha.id))
    assert logs.current() is None  # nothing left behind for the next job


async def test_a_demo_visitors_calls_count_as_the_demos(committed) -> None:
    visitor = await person(committed, "arjun@demo.example.com")
    await queue(committed, visitor)
    await worker(committed, GOOD).run_once()
    async with committed.sessions() as session:
        assert await session.scalar(select(AIGeneration.is_demo)) is True


@pytest.mark.parametrize(
    ("answer", "status", "error_code"),
    [
        (RateLimited("slow down", retry_after=5), JobStatus.QUEUED, None),
        (ProviderError("503"), JobStatus.QUEUED, None),
        (ProviderError("bad key", retryable=False), JobStatus.FAILED, JobError.UNAVAILABLE),
        (QuotaExhausted("no more today"), JobStatus.FAILED, JobError.LIMIT_REACHED),
        (Refused("blocked"), JobStatus.FAILED, JobError.REFUSED),
        ("not json", JobStatus.FAILED, JobError.INVALID_OUTPUT),  # twice: the fake repeats it
    ],
)
async def test_each_kind_of_failure_is_retried_or_failed(
    committed, answer, status, error_code
) -> None:
    job_id = await queue(committed, await person(committed))
    await worker(committed, answer, answer).run_once()

    job = await load(committed, job_id)
    assert (job.status, job.error_code) == (status, error_code)
    assert job.error
    if status is JobStatus.QUEUED:
        assert job.run_after > datetime.now(UTC)  # waits before trying again
        assert job.finished_at is None


async def test_a_failed_daily_quota_says_when_to_try_again(committed) -> None:
    tomorrow = datetime(2030, 1, 2, 8, tzinfo=UTC)
    job_id = await queue(committed, await person(committed))
    await worker(committed, QuotaExhausted("no more", retry_at=tomorrow)).run_once()
    assert (await load(committed, job_id)).retry_at == tomorrow


async def test_rate_limits_are_retried_three_times_in_all(committed) -> None:
    job_id = await queue(committed, await person(committed))
    work = worker(committed, *[RateLimited("slow down")] * 3)
    for _ in range(3):
        await make_due(committed, job_id)
        assert await work.run_once() is True

    job = await load(committed, job_id)
    assert (job.status, job.error_code, job.attempts) == (JobStatus.FAILED, JobError.BUSY, 3)


async def test_a_bug_in_a_handler_fails_the_job_and_not_the_worker(committed, monkeypatch) -> None:
    async def broken(job, ctx):
        return {}["missing"]

    monkeypatch.setitem(jobs.HANDLERS, "broken", broken)
    asha = await person(committed)
    broken_id, good_id = await queue(committed, asha, "broken"), await queue(committed, asha)
    work = worker(committed, GOOD)
    await work.run_once()
    await work.run_once()

    broken_job = await load(committed, broken_id)
    assert (broken_job.status, broken_job.error_code) == (JobStatus.FAILED, JobError.INTERNAL)
    assert (await load(committed, good_id)).status == JobStatus.DONE


async def test_a_job_whose_kind_is_unknown_fails(committed, monkeypatch) -> None:
    job_id = await queue(committed, await person(committed))
    monkeypatch.delitem(jobs.HANDLERS, "sample")  # e.g. queued by a newer version of the app
    await worker(committed).run_once()
    assert (await load(committed, job_id)).error_code == JobError.INTERNAL


async def test_two_workers_never_take_the_same_job(committed) -> None:
    job_id = await queue(committed, await person(committed))
    async with committed.sessions() as first, committed.sessions() as second:
        [claimed] = await first.scalars(jobs.claim_statement())  # locked, not yet committed
        async with asyncio.timeout(5):  # without SKIP LOCKED this would wait for `first`
            assert await jobs.claim_next(second) is None
        await first.commit()
    assert claimed.id == job_id
    assert ((await load(committed, job_id)).status, claimed.attempts) == (JobStatus.RUNNING, 1)


async def test_a_worker_that_lost_its_job_cannot_overwrite_the_newer_run(committed) -> None:
    job_id = await queue(committed, await person(committed))
    async with committed.sessions() as session:
        first_run = await jobs.claim_next(session)
    async with committed.sessions() as session:  # it was handed out again meanwhile
        await session.execute(update(Job).values(status=JobStatus.QUEUED))
        await session.commit()
        await jobs.claim_next(session)

    async with committed.sessions() as session:
        assert await jobs.finish(session, job_id, first_run.attempts, {"old": True}) is False
    job = await load(committed, job_id)
    assert (job.status, job.attempts, job.result) == (JobStatus.RUNNING, 2, None)


async def test_a_job_left_running_by_a_stopped_server_comes_back(committed) -> None:
    asha = await person(committed)
    fresh_id, stale_id, worn_id = [await queue(committed, asha) for _ in range(3)]
    async with committed.sessions() as session:
        for _ in range(3):
            await jobs.claim_next(session)
        long_ago = func.now() - timedelta(minutes=10)
        await session.execute(
            update(Job).where(Job.id.in_([stale_id, worn_id])).values(started_at=long_ago)
        )
        await session.execute(update(Job).where(Job.id == worn_id).values(attempts=3))
        await session.commit()
        assert await jobs.requeue_stale(session) == 2

    assert (await load(committed, fresh_id)).status == JobStatus.RUNNING
    assert (await load(committed, stale_id)).status == JobStatus.QUEUED
    worn = await load(committed, worn_id)
    assert (worn.status, worn.error_code) == (JobStatus.FAILED, JobError.UNAVAILABLE)


async def test_a_new_job_wakes_the_worker(committed) -> None:
    asha = await person(committed)
    work = worker(committed, GOOD, check_every=60)
    running = asyncio.create_task(work.run())
    try:
        await asyncio.sleep(0.2)  # the worker has looked once and is waiting
        job_id = await queue(committed, asha)
        async with asyncio.timeout(5):
            while (await load(committed, job_id)).status != JobStatus.DONE:
                await asyncio.sleep(0.05)
    finally:
        running.cancel()
        with pytest.raises(asyncio.CancelledError):
            await running


async def test_stopping_the_server_gives_the_running_job_back(committed) -> None:
    started = asyncio.Event()

    async def thinking(_request: LLMRequest) -> str:
        started.set()
        await asyncio.sleep(60)
        return GOOD

    job_id = await queue(committed, await person(committed))
    running = asyncio.create_task(worker(committed, thinking).run())
    async with asyncio.timeout(5):
        await started.wait()
    running.cancel()
    with pytest.raises(asyncio.CancelledError):
        await running

    job = await load(committed, job_id)
    assert (job.status, job.attempts) == (JobStatus.QUEUED, 1)
    # The database's own clock: Docker's can run a little ahead of the computer's.
    async with committed.sessions() as session:
        assert job.run_after <= await session.scalar(select(func.now()))


async def test_clean_up_forgets_old_words_and_old_jobs(committed) -> None:
    asha = await person(committed)
    old_id, new_id = await queue(committed, asha), await queue(committed, asha)
    month_ago = func.now() - timedelta(days=31)
    async with committed.sessions() as session:
        session.add_all(
            AIGeneration(**record_values(input_text="Plan my wedding", output_text="{}", job_id=i))
            for i in (old_id, new_id)
        )
        await session.flush()
        await session.execute(
            update(AIGeneration).where(AIGeneration.job_id == old_id).values(created_at=month_ago)
        )
        await session.execute(
            update(Job).where(Job.id == old_id).values(status=JobStatus.DONE, finished_at=month_ago)
        )
        await session.commit()

    await worker(committed).clean_up()

    async with committed.sessions() as session:
        rows = list(await session.scalars(select(AIGeneration).order_by(AIGeneration.created_at)))
        remaining = list(await session.scalars(select(Job.id)))
    old_row, new_row = rows
    assert (old_row.input_text, old_row.output_text, old_row.latency_ms) == (None, None, 5)
    assert old_row.job_id is None  # its job is gone; the numbers stay
    assert (new_row.input_text, new_row.output_text) == ("Plan my wedding", "{}")
    assert remaining == [new_id]


async def test_the_server_runs_the_worker_only_when_ai_is_on(committed, monkeypatch) -> None:
    """main.py's lifespan, for real: with AI on, a queued job gets done without anyone calling the
    worker; with AI off, no worker runs."""
    from app.db import get_engine, get_sessionmaker
    from app.main import app

    def fresh_settings() -> None:
        for cached in (get_settings, get_engine, get_sessionmaker):
            cached.cache_clear()

    monkeypatch.setenv("DATABASE_URL", get_settings().test_database_url)
    asha = await person(committed)
    try:
        for provider, expected in (("off", JobStatus.QUEUED), ("fake", JobStatus.DONE)):
            monkeypatch.setenv("AI_PROVIDER", provider)
            fresh_settings()
            async with app.router.lifespan_context(app):
                async with committed.sessions() as session:
                    job = Job(kind="sample", user_id=asha.id, payload=PAYLOAD)
                    session.add(job)
                    await session.commit()
                async with asyncio.timeout(5):
                    while (await load(committed, job.id)).status != expected:
                        await asyncio.sleep(0.05)
                await asyncio.sleep(0.3)  # and it stays that way
                assert (await load(committed, job.id)).status == expected
            await get_engine().dispose()
    finally:
        fresh_settings()
