"""Database plumbing: the declarative Base, the async engine and the per-request session."""

from collections.abc import AsyncIterator
from datetime import datetime
from functools import lru_cache

from sqlalchemy import DateTime, MetaData
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.config import get_settings

# Fixed names for indexes and constraints. Without this, Postgres invents names, and Alembic
# cannot reliably drop or alter them in later migrations.
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",  # all columns: uq_team_members_team_id_user_id
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)
    # Every `Mapped[datetime]` becomes timestamptz. Naive timestamps are a classic bug source;
    # with this, "all timestamps in UTC" is enforced by the type, not by remembering.
    type_annotation_map = {datetime: DateTime(timezone=True)}


@lru_cache
def get_engine() -> AsyncEngine:
    # pool_pre_ping: Supabase/Render can drop idle connections; check before reuse.
    # max_overflow=0: pool_size is a hard limit, so requests wait for a free connection instead
    # of opening more than the database allows.
    settings = get_settings()
    return create_async_engine(
        settings.sqlalchemy_url,
        pool_pre_ping=True,
        pool_size=settings.db_pool_size,
        max_overflow=0,
    )


@lru_cache
def get_sessionmaker() -> async_sessionmaker[AsyncSession]:
    # expire_on_commit=False: objects stay readable after commit (no surprise lazy reloads,
    # which async SQLAlchemy cannot do implicitly).
    return async_sessionmaker(get_engine(), expire_on_commit=False)


async def get_session() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency: one session per request, closed afterwards."""
    async with get_sessionmaker()() as session:
        yield session
