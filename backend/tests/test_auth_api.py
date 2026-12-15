"""End-to-end tests of the /auth endpoints against a real (rolled-back) Postgres."""

import asyncio
import threading
import time
import uuid
from datetime import UTC, datetime, timedelta

import httpx2
import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import RefreshToken, User
from app.security import create_access_token
from app.services import auth as auth_service

PASSWORD = "correct horse battery"


async def register(client: httpx2.AsyncClient, email: str = "asha@example.com") -> httpx2.Response:
    return await client.post(
        "/auth/register", json={"email": email, "password": PASSWORD, "full_name": "Asha Rao"}
    )


async def login(client: httpx2.AsyncClient, email: str = "asha@example.com") -> dict:
    response = await client.post("/auth/login", json={"email": email, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return response.json()


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


# --- register ---------------------------------------------------------------------------------


async def test_register_creates_user_without_exposing_hash(client: httpx2.AsyncClient) -> None:
    response = await register(client, "  Asha@Example.com ")
    assert response.status_code == 201
    body = response.json()
    assert body["email"] == "asha@example.com"
    assert uuid.UUID(body["id"])
    assert "password" not in str(body) and "hash" not in str(body)


async def test_register_duplicate_email_any_case_is_409(client: httpx2.AsyncClient) -> None:
    await register(client, "asha@example.com")
    response = await register(client, "ASHA@example.com")
    assert response.status_code == 409


async def test_register_validates_input(client: httpx2.AsyncClient) -> None:
    bad_bodies = [
        {"email": "not-an-email", "password": PASSWORD, "full_name": "A"},
        {"email": "a@example.com", "password": "short", "full_name": "A"},
        {"email": "a@example.com", "password": PASSWORD, "full_name": "   "},
    ]
    for body in bad_bodies:
        response = await client.post("/auth/register", json=body)
        assert response.status_code == 422, body


# --- login --------------------------------------------------------------------------------------


async def test_login_returns_token_pair(client: httpx2.AsyncClient) -> None:
    await register(client)
    tokens = await login(client, "ASHA@example.com")  # email case doesn't matter
    assert tokens["token_type"] == "bearer"
    assert tokens["expires_in"] == 15 * 60
    assert tokens["access_token"] and tokens["refresh_token"]


async def test_login_failures_share_one_message(client: httpx2.AsyncClient) -> None:
    await register(client)
    wrong_password = await client.post(
        "/auth/login", json={"email": "asha@example.com", "password": "wrong-password"}
    )
    unknown_email = await client.post(
        "/auth/login", json={"email": "nobody@example.com", "password": PASSWORD}
    )
    assert wrong_password.status_code == unknown_email.status_code == 401
    assert wrong_password.json() == unknown_email.json()


async def test_disabled_user_cannot_log_in(
    client: httpx2.AsyncClient, db_session: AsyncSession
) -> None:
    await register(client)
    await db_session.execute(update(User).values(is_active=False))
    response = await client.post(
        "/auth/login", json={"email": "asha@example.com", "password": PASSWORD}
    )
    assert response.status_code == 401


async def test_refresh_token_is_stored_only_as_hash(
    client: httpx2.AsyncClient, db_session: AsyncSession
) -> None:
    await register(client)
    tokens = await login(client)
    stored = (await db_session.scalars(select(RefreshToken.token_hash))).all()
    assert len(stored) == 1
    assert tokens["refresh_token"] not in stored


# --- /me and access tokens ---------------------------------------------------------------------


async def test_me_returns_current_user(client: httpx2.AsyncClient) -> None:
    await register(client)
    tokens = await login(client)
    response = await client.get("/auth/me", headers=bearer(tokens["access_token"]))
    assert response.status_code == 200
    assert response.json()["email"] == "asha@example.com"


async def test_me_rejects_missing_bad_and_expired_tokens(client: httpx2.AsyncClient) -> None:
    created = await register(client)
    user_id = uuid.UUID(created.json()["id"])
    expired = create_access_token(user_id, now=datetime.now(UTC) - timedelta(hours=1))

    for headers in [{}, bearer("garbage"), bearer(expired)]:
        response = await client.get("/auth/me", headers=headers)
        assert response.status_code == 401
        assert response.headers["www-authenticate"] == "Bearer"


async def test_disabled_user_is_locked_out_immediately(
    client: httpx2.AsyncClient, db_session: AsyncSession
) -> None:
    await register(client)
    tokens = await login(client)
    await db_session.execute(update(User).values(is_active=False))
    response = await client.get("/auth/me", headers=bearer(tokens["access_token"]))
    assert response.status_code == 401  # still-valid access token no longer works


# --- refresh rotation ---------------------------------------------------------------------------


async def test_refresh_rotates_tokens(client: httpx2.AsyncClient) -> None:
    await register(client)
    first = await login(client)

    response = await client.post("/auth/refresh", json={"refresh_token": first["refresh_token"]})
    assert response.status_code == 200
    second = response.json()
    assert second["refresh_token"] != first["refresh_token"]

    me = await client.get("/auth/me", headers=bearer(second["access_token"]))
    assert me.status_code == 200


async def test_reusing_a_rotated_token_revokes_the_whole_session(
    client: httpx2.AsyncClient,
) -> None:
    await register(client)
    stolen = (await login(client))["refresh_token"]

    # The real user refreshes first...
    legit = await client.post("/auth/refresh", json={"refresh_token": stolen})
    newest = legit.json()["refresh_token"]

    # ...then the thief replays the old token: rejected, and the family is burned.
    replay = await client.post("/auth/refresh", json={"refresh_token": stolen})
    assert replay.status_code == 401
    after = await client.post("/auth/refresh", json={"refresh_token": newest})
    assert after.status_code == 401


async def test_reuse_only_revokes_that_session(client: httpx2.AsyncClient) -> None:
    await register(client)
    laptop = (await login(client))["refresh_token"]
    phone = (await login(client))["refresh_token"]

    await client.post("/auth/refresh", json={"refresh_token": laptop})
    await client.post("/auth/refresh", json={"refresh_token": laptop})  # reuse -> laptop killed

    response = await client.post("/auth/refresh", json={"refresh_token": phone})
    assert response.status_code == 200  # the phone's session is unaffected


async def test_expired_refresh_token_is_rejected(
    client: httpx2.AsyncClient, db_session: AsyncSession
) -> None:
    await register(client)
    tokens = await login(client)
    await db_session.execute(
        update(RefreshToken).values(expires_at=datetime.now(UTC) - timedelta(seconds=1))
    )
    response = await client.post("/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert response.status_code == 401


async def test_unknown_refresh_token_is_rejected(client: httpx2.AsyncClient) -> None:
    response = await client.post("/auth/refresh", json={"refresh_token": "made-up"})
    assert response.status_code == 401


# --- logout -------------------------------------------------------------------------------------


async def test_logout_ends_the_session(client: httpx2.AsyncClient) -> None:
    await register(client)
    tokens = await login(client)

    response = await client.post("/auth/logout", json={"refresh_token": tokens["refresh_token"]})
    assert response.status_code == 204

    response = await client.post("/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert response.status_code == 401


async def test_logout_with_unknown_token_is_still_204(client: httpx2.AsyncClient) -> None:
    response = await client.post("/auth/logout", json={"refresh_token": "made-up"})
    assert response.status_code == 204


# --- password checks on a small server ------------------------------------------------------------


async def test_only_a_few_passwords_are_checked_at_once() -> None:
    """Each check takes 64 MB: a burst of logins must queue, not run out of memory together."""
    running = most = 0
    lock = threading.Lock()

    def slow_check(password: str, password_hash: str | None) -> bool:
        nonlocal running, most
        with lock:
            running += 1
            most = max(most, running)
        time.sleep(0.05)
        with lock:
            running -= 1
        return False

    work = [auth_service._in_password_worker(slow_check, "pw", None) for _ in range(8)]
    assert await asyncio.gather(*work) == [False] * 8
    assert most == auth_service.PASSWORD_WORKERS


async def test_login_holds_no_database_connection_while_checking_the_password(
    db_session: AsyncSession, monkeypatch
) -> None:
    in_transaction = []

    def check(password: str, password_hash: str | None) -> bool:
        in_transaction.append(session.in_transaction())
        return False

    monkeypatch.setattr(auth_service, "verify_password", check)
    connection = await db_session.connection()
    async with AsyncSession(
        bind=connection, expire_on_commit=False, join_transaction_mode="create_savepoint"
    ) as session:
        with pytest.raises(auth_service.InvalidCredentialsError):
            await auth_service.authenticate(session, "nobody@example.com", "wrong")
    assert in_transaction == [False]
