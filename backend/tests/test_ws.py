"""/ws end to end: a real uvicorn server, a real WebSocket client and real commits.

The other tests never commit for real (each is rolled back), and Postgres only delivers a NOTIFY
on commit. So these use their own sessions and empty the test database afterwards.
"""

import asyncio
import json
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import httpx2
import pytest
import uvicorn
from sqlalchemy import text
from websockets.asyncio.client import ClientConnection, connect
from websockets.exceptions import ConnectionClosed

from app.api import ws
from app.config import get_settings
from app.db import Base, get_engine, get_sessionmaker
from app.main import app
from app.models import MemberStatus, Team, TeamMember, TeamRole, User, Workspace
from app.realtime.messages import TeamAudience, Topic
from app.realtime.publish import CHANNEL, publish
from app.security import create_access_token

SERVICE_RESTART = 1012
WAIT = 10  # seconds before a test gives up on something that should be immediate


@dataclass
class Live:
    server: uvicorn.Server
    url: str
    team_id: uuid.UUID
    planner_id: uuid.UUID
    member_id: uuid.UUID


async def wait_until(condition) -> None:
    async with asyncio.timeout(WAIT):
        while not condition():
            await asyncio.sleep(0.02)


def clear_caches() -> None:
    for cached in (get_settings, get_engine, get_sessionmaker):
        cached.cache_clear()


@pytest.fixture
async def live(test_db_url: str, monkeypatch) -> AsyncIterator[Live]:
    """The app served for real on the test database, with one planner and one member."""
    monkeypatch.setenv("DATABASE_URL", test_db_url)
    clear_caches()
    server = uvicorn.Server(uvicorn.Config(app, port=0, log_level="warning"))
    serving = asyncio.create_task(server.serve())
    try:
        await wait_until(lambda: server.started and app.state.hub._live)
        port = server.servers[0].sockets[0].getsockname()[1]
        yield await seed(server, f"ws://127.0.0.1:{port}/ws")
    finally:
        server.should_exit = True
        await serving
        tables = ", ".join(table.name for table in Base.metadata.sorted_tables)
        async with get_engine().begin() as connection:
            await connection.execute(text(f"TRUNCATE {tables} CASCADE"))
        await get_engine().dispose()
        clear_caches()


async def seed(server: uvicorn.Server, url: str) -> Live:
    async with get_sessionmaker()() as session:
        planner, member = (
            User(email=f"{name}@example.com", password_hash="unused", full_name=name)
            for name in ("planner", "member")
        )
        session.add_all([planner, member])
        await session.flush()
        workspace = Workspace(name="Rao Weddings", owner_id=planner.id)
        session.add(workspace)
        await session.flush()
        team = Team(workspace_id=workspace.id, name="Decor", join_code="ABCD2345")
        session.add(team)
        await session.flush()
        session.add_all(
            TeamMember(team_id=team.id, user_id=user.id, role=role, status=MemberStatus.APPROVED)
            for user, role in ((planner, TeamRole.PLANNER), (member, TeamRole.MEMBER))
        )
        await session.commit()
        return Live(server, url, team.id, planner.id, member.id)


async def receive(socket: ClientConnection) -> dict:
    async with asyncio.timeout(WAIT):
        return json.loads(await socket.recv())


async def close_code(socket: ClientConnection) -> int:
    """Wait for the server to close the socket; returns its code. Checks that the last message
    announced the same code, for clients behind a proxy that loses the close."""
    last = None
    with pytest.raises(ConnectionClosed) as closed:
        async with asyncio.timeout(WAIT):
            while True:
                last = json.loads(await socket.recv())
    code = closed.value.rcvd.code
    if code != SERVICE_RESTART:  # sent by uvicorn itself when it stops
        assert last == {"type": "bye", "code": code}
    return code


async def log_in(socket: ClientConnection, token: str) -> None:
    await socket.send(json.dumps({"type": "auth", "token": token}))


@asynccontextmanager
async def socket_for(live: Live, user_id: uuid.UUID) -> AsyncIterator[ClientConnection]:
    async with connect(live.url) as socket:
        await log_in(socket, create_access_token(user_id))
        assert await receive(socket) == {"type": "ready"}
        yield socket


async def announce(live: Live, *, commit: bool = True, **kwargs) -> None:
    async with get_sessionmaker()() as session:
        await publish(session, Topic.TASK, team_id=live.team_id, **kwargs)
        if commit:
            await session.commit()
        else:
            await session.rollback()


# --- changes ------------------------------------------------------------------------------------


async def test_a_committed_change_reaches_the_right_people(live) -> None:
    task_id = uuid.uuid4()
    async with socket_for(live, live.planner_id) as planner, socket_for(live, live.member_id) as m:
        await announce(live, team=TeamAudience.PLANNERS, task_id=task_id)
        await announce(live, team=TeamAudience.EVERYONE)
        for_team = {"type": "change", "topic": "task", "team_id": str(live.team_id)}
        assert await receive(planner) == {**for_team, "task_id": str(task_id)}
        assert await receive(planner) == for_team
        # The member's first message is the second change: the planners-only one never arrived.
        assert await receive(m) == for_team


async def test_a_planners_change_through_the_api_reaches_a_member(live) -> None:
    body = {"name": "Dinner", "timezone": "UTC", "starts_on": "2027-03-01", "ends_on": "2027-03-01"}
    headers = {"Authorization": f"Bearer {create_access_token(live.planner_id)}"}
    base_url = live.url.replace("ws://", "http://").removesuffix("/ws")
    async with (
        socket_for(live, live.member_id) as socket,
        httpx2.AsyncClient(base_url=base_url) as client,
    ):
        created = await client.post(f"/teams/{live.team_id}/events", json=body, headers=headers)
        assert created.status_code == 201, created.text
        change = await receive(socket)
        assert (change["topic"], change["event_id"]) == ("event", created.json()["id"])


async def test_a_rolled_back_change_is_never_announced(live) -> None:
    async with socket_for(live, live.member_id) as socket:
        undone, saved = uuid.uuid4(), uuid.uuid4()
        await announce(live, user_ids=[live.member_id], task_id=undone, commit=False)
        await announce(live, user_ids=[live.member_id], task_id=saved)
        assert (await receive(socket))["task_id"] == str(saved)


async def test_an_unreadable_signal_does_not_stop_the_listener(live) -> None:
    async with socket_for(live, live.member_id) as socket:
        async with get_engine().begin() as connection:
            await connection.execute(text(f"NOTIFY {CHANNEL}, 'not json'"))
        await announce(live, user_ids=[live.member_id])
        assert (await receive(socket))["type"] == "change"


async def test_losing_the_database_closes_sockets_then_recovers(live) -> None:
    async with socket_for(live, live.member_id) as socket:
        async with get_engine().begin() as connection:
            killed = await connection.execute(
                text(
                    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                    "WHERE datname = current_database() AND query LIKE 'LISTEN%'"
                )
            )
            assert killed.all() == [(True,)]
        assert await close_code(socket) == 1013
    await wait_until(lambda: app.state.hub._live)
    async with socket_for(live, live.member_id) as socket:
        await announce(live, user_ids=[live.member_id])
        assert (await receive(socket))["type"] == "change"


async def test_a_closed_socket_is_forgotten(live) -> None:
    async with socket_for(live, live.member_id):
        assert app.state.hub.user_ids == {live.member_id}
    await wait_until(lambda: not app.state.hub.user_ids)


async def test_stopping_the_server_closes_open_sockets(live) -> None:
    # Every deploy does this; a socket must not keep the old server from shutting down.
    async with socket_for(live, live.member_id) as socket:
        live.server.should_exit = True
        assert await close_code(socket) == 1012  # "service restart"


async def test_a_quiet_socket_gets_pings(live, monkeypatch) -> None:
    monkeypatch.setattr(ws, "PING_EVERY", 0.05)
    async with socket_for(live, live.member_id) as socket:
        assert await receive(socket) == {"type": "ping"}


# --- logging in ---------------------------------------------------------------------------------


async def test_bad_expired_and_unknown_tokens_are_refused(live) -> None:
    expired = create_access_token(live.member_id, now=datetime.now(UTC) - timedelta(hours=1))
    for token in ("nonsense", expired, create_access_token(uuid.uuid4())):
        async with connect(live.url) as socket:
            await log_in(socket, token)
            assert await close_code(socket) == 4401


async def test_a_disabled_account_is_refused(live) -> None:
    async with get_sessionmaker()() as session:
        (await session.get(User, live.member_id)).is_active = False
        await session.commit()
    async with connect(live.url) as socket:
        await log_in(socket, create_access_token(live.member_id))
        assert await close_code(socket) == 4401


@pytest.mark.parametrize("first", ["hello", '{"type": "subscribe"}', b"\x00\x01"])
async def test_the_first_message_must_be_the_login(live, first) -> None:
    async with connect(live.url) as socket:
        await socket.send(first)
        assert await close_code(socket) == 1008


async def test_saying_anything_after_logging_in_closes_the_socket(live) -> None:
    async with socket_for(live, live.member_id) as socket:
        await socket.send("hello?")
        assert await close_code(socket) == 1008


async def test_a_socket_that_never_logs_in_is_closed(live, monkeypatch) -> None:
    monkeypatch.setattr(ws, "AUTH_TIMEOUT", 0.05)
    async with connect(live.url) as socket:
        assert await close_code(socket) == 4401


async def test_the_socket_closes_when_the_token_expires(live) -> None:
    almost_expired = (
        datetime.now(UTC)
        - timedelta(minutes=get_settings().access_token_minutes)
        + timedelta(seconds=2)
    )
    async with connect(live.url) as socket:
        await log_in(socket, create_access_token(live.member_id, now=almost_expired))
        assert await receive(socket) == {"type": "ready"}
        assert await close_code(socket) == 4401
