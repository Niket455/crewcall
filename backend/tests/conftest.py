"""Shared test fixtures.

Database tests run against a real Postgres (the `crewcall_test` database), never SQLite: we rely
on Postgres-only features (SKIP LOCKED, timestamptz, pg_cron), so testing elsewhere would lie.

Isolation: each test runs inside an outer transaction that is rolled back afterwards, so tests
never see each other's rows and no cleanup code is needed. Code under test may still call
`session.commit()`: with join_transaction_mode="create_savepoint" that commits a SAVEPOINT only.
"""

import asyncio
import os
import sys
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import httpx2
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

# Tests start with AI off, whatever the developer's .env says (environment variables beat .env).
# Tests that need AI switch it on themselves. Set before app imports read the settings.
os.environ["AI_PROVIDER"] = "off"
os.environ["GEMINI_API_KEY"] = ""

from app import rate_limit  # noqa: E402
from app.config import get_settings, to_sqlalchemy_url  # noqa: E402
from app.db import Base, get_session  # noqa: E402
from app.main import app  # noqa: E402
from app.models import User  # noqa: E402
from app.security import create_access_token  # noqa: E402
from app.services.scan import OldAlerts  # noqa: E402

BACKEND_DIR = Path(__file__).resolve().parents[1]


# psycopg's async mode cannot run on Windows' default Proactor loop, so use the Selector loop.
# Defined only on Windows: once this hook exists it must return a loop on every platform, and
# Linux/CI should keep pytest-asyncio's default.
if sys.platform == "win32":

    def pytest_asyncio_loop_factories(config, item):
        return {"selector": asyncio.SelectorEventLoop}


@pytest.fixture(scope="session")
def test_db_url() -> str:
    """A freshly migrated test database. Skips DB tests locally if Postgres is down; fails in CI."""
    settings = get_settings()
    if settings.test_database_url == settings.database_url:
        pytest.exit("TEST_DATABASE_URL must differ from DATABASE_URL: tests wipe the test DB.")
    url = to_sqlalchemy_url(settings.test_database_url)

    engine = create_engine(url, poolclass=NullPool)
    try:
        with engine.begin() as conn:
            # Start from an empty schema so a half-applied old run can't leak into this one.
            conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))
    except OperationalError as exc:
        if os.environ.get("CI"):
            raise
        reason = str(exc.orig).splitlines()[0]
        pytest.skip(f"Postgres not reachable ({reason}). Run `docker compose up -d`.")
    finally:
        engine.dispose()

    alembic_cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    alembic_cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(alembic_cfg, "head")
    return url


@pytest.fixture
def alembic_config(test_db_url: str) -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    cfg.set_main_option("sqlalchemy.url", test_db_url)
    return cfg


@pytest.fixture(autouse=True)
def fresh_rate_limits() -> None:
    """The counts live in memory, so without this one test's logins would block the next one's."""
    for limiter in rate_limit.ALL_LIMITERS:
        limiter.clear()


@pytest.fixture(autouse=True)
def fresh_alert_clean_up() -> None:
    """The scan's "last cleaned" time lives in memory too; each test starts as after a restart."""
    OldAlerts.last_run = None


@dataclass
class AuthedUser:
    user: User
    headers: dict[str, str]  # ready-made "Authorization: Bearer ..." header

    @property
    def id(self) -> str:
        return str(self.user.id)


@pytest.fixture
def make_user(db_session: AsyncSession) -> Callable[[str], Awaitable[AuthedUser]]:
    """Create a user straight in the DB (no slow Argon2) and give back auth headers."""

    async def _make(name: str = "Asha") -> AuthedUser:
        user = User(
            email=f"{name.lower()}-{uuid.uuid4().hex[:8]}@example.com",
            password_hash="not-used-in-these-tests",
            full_name=name,
        )
        db_session.add(user)
        await db_session.flush()
        token = create_access_token(user.id)
        return AuthedUser(user=user, headers={"Authorization": f"Bearer {token}"})

    return _make


@pytest.fixture
async def client(db_session: AsyncSession) -> AsyncIterator[httpx2.AsyncClient]:
    """HTTP client for the app, whose requests use the test's rolled-back db_session."""

    async def _session_override() -> AsyncIterator[AsyncSession]:
        # In production every request gets a fresh session. Here all requests share one, so drop
        # the cached objects first: each request must read the database, not leftovers from the
        # previous request (which would hide DB-side effects like ON DELETE SET NULL).
        db_session.expunge_all()
        yield db_session

    app.dependency_overrides[get_session] = _session_override
    transport = httpx2.ASGITransport(app=app)
    async with httpx2.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
async def db_session(test_db_url: str) -> AsyncIterator[AsyncSession]:
    """An AsyncSession whose work is rolled back when the test ends."""
    engine = create_async_engine(test_db_url, poolclass=NullPool)
    async with engine.connect() as conn:
        outer = await conn.begin()
        session = AsyncSession(
            bind=conn, join_transaction_mode="create_savepoint", expire_on_commit=False
        )
        try:
            yield session
        finally:
            await session.close()
            await outer.rollback()
    await engine.dispose()


@dataclass
class Committed:
    engine: AsyncEngine
    sessions: async_sessionmaker[AsyncSession]


@pytest.fixture
async def committed(test_db_url: str) -> AsyncIterator[Committed]:
    """Sessions that really commit, for code that opens its own (the AI layer, the job worker).

    The pool is small and fixed, like production's, so a test can see whether code holds a
    connection. The test database is emptied afterwards, like in tests/test_ws.py.
    """
    engine = create_async_engine(test_db_url, pool_size=3, max_overflow=0)
    try:
        yield Committed(engine, async_sessionmaker(engine, expire_on_commit=False))
    finally:
        tables = ", ".join(table.name for table in Base.metadata.sorted_tables)
        async with engine.begin() as connection:
            await connection.execute(text(f"TRUNCATE {tables} CASCADE"))
        await engine.dispose()


# --- a ready-made team, shared by the permission tests -----------------------------------------


@dataclass
class World:
    client: httpx2.AsyncClient
    owner: AuthedUser
    planner: AuthedUser
    member: AuthedUser
    pending: AuthedUser
    outsider: AuthedUser
    workspace_id: str
    team_id: str
    join_code: str
    memberships: dict[str, str]  # "owner"/"planner"/"member"/"pending" -> membership id

    def team_url(self, suffix: str = "") -> str:
        return f"/teams/{self.team_id}{suffix}"

    def member_url(self, who: str, suffix: str = "") -> str:
        return self.team_url(f"/members/{self.memberships[who]}{suffix}")


async def join_with_code(client: httpx2.AsyncClient, who: AuthedUser, code: str) -> str:
    response = await client.post("/teams/join", json={"join_code": code}, headers=who.headers)
    assert response.status_code == 201, response.text
    return response.json()["membership_id"]


@pytest.fixture
async def world(client: httpx2.AsyncClient, make_user) -> World:
    owner, planner, member, pending, outsider = [
        await make_user(n) for n in ("Owner", "Planner", "Member", "Pending", "Outsider")
    ]
    ws = await client.post("/workspaces", json={"name": "Rao Weddings"}, headers=owner.headers)
    assert ws.status_code == 201, ws.text
    workspace_id = ws.json()["id"]

    team = await client.post(
        f"/workspaces/{workspace_id}/teams", json={"name": "Decor"}, headers=owner.headers
    )
    assert team.status_code == 201, team.text
    team_id, code = team.json()["id"], team.json()["join_code"]

    memberships = {}
    for name, user in (("planner", planner), ("member", member), ("pending", pending)):
        memberships[name] = await join_with_code(client, user, code)
    for name in ("planner", "member"):
        response = await client.post(
            f"/teams/{team_id}/members/{memberships[name]}/approve", headers=owner.headers
        )
        assert response.status_code == 200, response.text
    response = await client.patch(
        f"/teams/{team_id}/members/{memberships['planner']}",
        json={"role": "planner"},
        headers=owner.headers,
    )
    assert response.status_code == 200, response.text

    roster = await client.get(f"/teams/{team_id}/members", headers=owner.headers)
    memberships["owner"] = next(m["id"] for m in roster.json() if m["user_id"] == owner.id)

    return World(
        client, owner, planner, member, pending, outsider, workspace_id, team_id, code, memberships
    )


# --- a ready-made wedding plan on that team -----------------------------------------------------

WEDDING = {
    "name": "Rao-Mehta Wedding",
    "timezone": "Asia/Kolkata",
    "starts_on": "2027-02-13",
    "ends_on": "2027-02-15",
}
# 18:00-23:00 in Jaipur, typed without an offset, as a planner would.
SANGEET = {
    "name": "Sangeet",
    "venue": "Rambagh Palace lawns",
    "start_at": "2027-02-14T18:00",
    "end_at": "2027-02-14T23:00",
}


def utc(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(UTC)


@dataclass
class Plan:
    event_id: str
    function_id: str
    member_task_id: str  # assigned to world.member, under the Sangeet
    planner_task_id: str  # assigned to world.planner, event-wide


@pytest.fixture
async def plan(world: World) -> Plan:
    c, planner = world.client, world.planner.headers
    event = await c.post(world.team_url("/events"), json=WEDDING, headers=planner)
    assert event.status_code == 201, event.text
    event_id = event.json()["id"]

    function = await c.post(f"/events/{event_id}/functions", json=SANGEET, headers=planner)
    assert function.status_code == 201, function.text
    function_id = function.json()["id"]

    member_task = await c.post(
        f"/events/{event_id}/tasks",
        json={
            "title": "Set up Sangeet stage",
            "function_id": function_id,
            "assignee_id": world.member.id,
            "due_at": "2027-02-14T15:00",
            "est_minutes": 180,
        },
        headers=planner,
    )
    assert member_task.status_code == 201, member_task.text
    planner_task = await c.post(
        f"/events/{event_id}/tasks",
        json={"title": "Book hotel block", "assignee_id": world.planner.id, "priority": "high"},
        headers=planner,
    )
    assert planner_task.status_code == 201, planner_task.text
    return Plan(event_id, function_id, member_task.json()["id"], planner_task.json()["id"])
