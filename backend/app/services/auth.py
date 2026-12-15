"""Registration, login, refresh-token rotation and logout."""

import asyncio
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.demo import is_demo_email
from app.errors import InvalidInputError
from app.models import RefreshToken, User
from app.schemas.auth import RegisterIn, TokenPair
from app.security import (
    create_access_token,
    hash_password,
    hash_refresh_token,
    new_refresh_token,
    verify_password,
)

# Argon2 is deliberately slow, so it runs in worker threads and the event loop keeps serving others.
# Its own two threads, not asyncio.to_thread's shared pool: each hash also takes 64 MB of memory,
# and Render's free server has 512 MB in total. More logins than that wait their turn.
PASSWORD_WORKERS = 2
_password_workers = ThreadPoolExecutor(PASSWORD_WORKERS, thread_name_prefix="password")


async def in_password_worker[T](work: Callable[..., T], *args: object) -> T:
    return await asyncio.get_running_loop().run_in_executor(_password_workers, work, *args)


class EmailTakenError(Exception):
    pass


class InvalidCredentialsError(Exception):
    pass


class InvalidRefreshTokenError(Exception):
    pass


async def register_user(session: AsyncSession, data: RegisterIn) -> User:
    if is_demo_email(data.email):
        raise InvalidInputError("Please use your own email address")
    password_hash = await in_password_worker(hash_password, data.password)
    user = User(email=data.email, password_hash=password_hash, full_name=data.full_name)
    session.add(user)
    try:
        # No "SELECT first, then INSERT": two parallel sign-ups could both pass the check.
        # The unique constraint is the single source of truth.
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        if getattr(exc.orig.diag, "constraint_name", None) == "uq_users_email":
            raise EmailTakenError from exc
        raise
    await session.commit()
    return user


async def authenticate(session: AsyncSession, email: str, password: str) -> User:
    """Return the user, or raise one generic error for every failure reason."""
    user = await session.scalar(select(User).where(User.email == email.strip().lower()))
    # Give the connection back before the slow part. Otherwise a few people logging in at once
    # would hold the whole pool while they wait for a password worker, and block everyone else.
    await session.commit()
    # Verify even when the user doesn't exist (against a dummy hash) so timing doesn't leak it.
    ok = await in_password_worker(verify_password, password, user.password_hash if user else None)
    if user is None or not ok or not user.is_active:
        raise InvalidCredentialsError
    return user


async def issue_tokens(
    session: AsyncSession, user: User, family_id: uuid.UUID | None = None
) -> TokenPair:
    """Create a new refresh token (new family on login, same family on refresh) and commit."""
    settings = get_settings()
    raw = new_refresh_token()
    session.add(
        RefreshToken(
            user_id=user.id,
            family_id=family_id or uuid.uuid4(),
            token_hash=hash_refresh_token(raw),
            expires_at=datetime.now(UTC) + timedelta(days=settings.refresh_token_days),
        )
    )
    await session.commit()
    return TokenPair(
        access_token=create_access_token(user.id),
        refresh_token=raw,
        expires_in=settings.access_token_minutes * 60,
    )


async def rotate_refresh_token(session: AsyncSession, raw: str) -> TokenPair:
    now = datetime.now(UTC)
    # FOR UPDATE: two simultaneous refreshes with the same token are serialized, so only one
    # can win; the loser sees a revoked token.
    token = await session.scalar(
        select(RefreshToken)
        .where(RefreshToken.token_hash == hash_refresh_token(raw))
        .with_for_update()
    )
    if token is None:
        raise InvalidRefreshTokenError

    if token.revoked_at is not None:
        # Reuse of a rotated token: someone holds a stolen copy. Kill the whole session.
        await _revoke_family(session, token.family_id, now)
        await session.commit()
        raise InvalidRefreshTokenError

    if token.expires_at <= now:
        raise InvalidRefreshTokenError

    user = await session.get(User, token.user_id)
    if user is None or not user.is_active:
        await _revoke_family(session, token.family_id, now)
        await session.commit()
        raise InvalidRefreshTokenError

    token.revoked_at = now
    return await issue_tokens(session, user, family_id=token.family_id)


async def logout(session: AsyncSession, raw: str) -> None:
    """End this device's session. Unknown tokens are ignored (nothing to reveal, safe to retry)."""
    token = await session.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == hash_refresh_token(raw))
    )
    if token is not None:
        await _revoke_family(session, token.family_id, datetime.now(UTC))
        await session.commit()


async def logout_all(session: AsyncSession, user: User) -> None:
    """Revoke every refresh token of the user: all devices must log in again."""
    await session.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )
    await session.commit()


async def _revoke_family(session: AsyncSession, family_id: uuid.UUID, now: datetime) -> None:
    await session.execute(
        update(RefreshToken)
        .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )
