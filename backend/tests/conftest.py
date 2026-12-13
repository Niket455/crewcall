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
from collections.abc import AsyncIterator
from pathlib import Path

import httpx2
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from app.config import get_settings, to_sqlalchemy_url
from app.db import get_session
from app.main import app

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


@pytest.fixture
async def client(db_session: AsyncSession) -> AsyncIterator[httpx2.AsyncClient]:
    """HTTP client for the app, whose requests use the test's rolled-back db_session."""

    async def _session_override() -> AsyncIterator[AsyncSession]:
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
