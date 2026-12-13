import uuid
from datetime import timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import User


def make_user(email: str = "asha@example.com") -> User:
    return User(email=email, password_hash="not-a-real-hash", full_name="Asha Rao")


def test_email_is_normalized() -> None:
    assert make_user("  Asha@Example.COM ").email == "asha@example.com"


async def test_saved_user_gets_uuid_and_utc_timestamps(db_session: AsyncSession) -> None:
    user = make_user()
    db_session.add(user)
    await db_session.flush()
    await db_session.refresh(user)

    assert isinstance(user.id, uuid.UUID)
    assert user.is_active is True
    assert user.created_at.utcoffset() == timedelta(0)  # timezone-aware, UTC
    assert user.updated_at == user.created_at


async def test_email_is_unique_regardless_of_case(db_session: AsyncSession) -> None:
    db_session.add(make_user("asha@example.com"))
    await db_session.flush()

    db_session.add(make_user("ASHA@example.com"))
    with pytest.raises(IntegrityError, match="uq_users_email"):
        await db_session.flush()


async def test_database_rejects_uppercase_email_from_raw_sql(db_session: AsyncSession) -> None:
    # Seeds or manual SQL bypass the ORM's normalization; the CHECK constraint still holds.
    with pytest.raises(IntegrityError, match="ck_users_email_lowercase"):
        await db_session.execute(
            text(
                "INSERT INTO users (email, password_hash, full_name) "
                "VALUES ('Asha@Example.com', 'x', 'Asha')"
            )
        )
