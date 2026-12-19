"""GET /ws: the live-updates socket.

Protocol (JSON text messages):
- The client's first and only message is {"type": "auth", "token": "<access token>"}. Not a
  header, because browsers can't set any on a WebSocket; not in the URL, because URLs get logged.
- The server answers {"type": "ready"}. A client should refetch what it shows after this, to
  catch up on anything it missed while disconnected.
- Then {"type": "change", "topic": ..., ids} per change, and {"type": "ping"} when it is quiet,
  so a phone can tell a silent connection from a dead one.
- {"type": "bye", "code": ...} just before the server closes the socket, with the CloseCode it
  closes with. Said twice because Render's proxy loses the close itself: clients behind it saw
  nothing for 20 s and then a broken connection (1006), with no hint that they need a new token.
- The socket closes when the access token expires (CloseCode.UNAUTHENTICATED): refresh, reconnect.

No Origin check: the token is sent by our own code, never attached by the browser like a cookie,
so another site opening this socket has nothing to log in with.
"""

import asyncio
import contextlib
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field, ValidationError

from app import logs
from app.db import get_sessionmaker
from app.models import User
from app.realtime.hub import (
    MAX_SOCKETS_PER_DEMO_USER,
    MAX_SOCKETS_PER_USER,
    CloseCode,
    Connection,
    Hub,
    RefusedError,
)
from app.security import AccessToken, InvalidTokenError, read_access_token

router = APIRouter()

AUTH_TIMEOUT = 10  # seconds to send the token
PING_EVERY = 25  # seconds of silence
CLOSE_TIMEOUT = 5

READY = '{"type":"ready"}'
PING = '{"type":"ping"}'


class AuthMessage(BaseModel):
    type: Literal["auth"]
    token: str = Field(max_length=4096)


@router.websocket("/ws")
async def live_updates(websocket: WebSocket) -> None:
    hub: Hub = websocket.app.state.hub
    await websocket.accept()
    try:
        token, user = await _log_in(websocket)
        limit = MAX_SOCKETS_PER_DEMO_USER if user.is_demo else MAX_SOCKETS_PER_USER
        connection = hub.connect(user.id, limit)
    except RefusedError as refused:
        await _close(websocket, refused.code)
        return
    except WebSocketDisconnect:
        return
    try:
        connection.send(READY)
        code = await _serve(websocket, connection, token.expires_at)
    finally:
        hub.disconnect(connection)
    if code is not None:
        await _close(websocket, code)


async def _log_in(websocket: WebSocket) -> tuple[AccessToken, User]:
    try:
        async with asyncio.timeout(AUTH_TIMEOUT):
            message = AuthMessage.model_validate_json(await websocket.receive_text())
        token = read_access_token(message.token)
    except (TimeoutError, InvalidTokenError):
        raise RefusedError(CloseCode.UNAUTHENTICATED) from None
    except (ValidationError, KeyError):  # KeyError: a binary frame instead of text
        raise RefusedError(CloseCode.PROTOCOL_ERROR) from None
    # Its own short session, not SessionDep: that one would stay checked out of the pool for as
    # long as the socket is open, and a handful of sockets would block the whole API.
    async with get_sessionmaker()() as session:
        user = await session.get(User, token.user_id)
    if user is None or not user.is_active:
        raise RefusedError(CloseCode.UNAUTHENTICATED)
    logs.set_user(user.id, user.is_demo)  # for the line written when the socket closes
    return token, user


async def _serve(
    websocket: WebSocket, connection: Connection, expires_at: datetime
) -> CloseCode | None:
    """Run the socket until something ends it. Returns the close code (None: the client left)."""
    reader = asyncio.create_task(_read(websocket))
    writer = asyncio.create_task(_write(websocket, connection))
    try:
        done, _ = await asyncio.wait(
            {reader, writer, connection.closing},
            timeout=max(0.0, (expires_at - datetime.now(UTC)).total_seconds()),
            return_when=asyncio.FIRST_COMPLETED,
        )
        if not done:
            return CloseCode.UNAUTHENTICATED
        if reader in done:
            return reader.result()
        if connection.closing in done:
            return connection.closing.result()
        return writer.result()
    finally:
        reader.cancel()
        writer.cancel()
        await asyncio.gather(reader, writer, return_exceptions=True)


async def _read(websocket: WebSocket) -> CloseCode | None:
    """Reading is how we notice the client left. It has nothing to say after logging in."""
    message = await websocket.receive()
    return None if message["type"] == "websocket.disconnect" else CloseCode.PROTOCOL_ERROR


async def _write(websocket: WebSocket, connection: Connection) -> None:
    with contextlib.suppress(WebSocketDisconnect):  # the client left while we were sending
        while True:
            try:
                message = await asyncio.wait_for(connection.outbox.get(), PING_EVERY)
            except TimeoutError:
                message = PING
            await websocket.send_text(message)


async def _close(websocket: WebSocket, code: CloseCode) -> None:
    # The client may already be gone, or too slow to answer the goodbye.
    with contextlib.suppress(RuntimeError, WebSocketDisconnect, TimeoutError):
        async with asyncio.timeout(CLOSE_TIMEOUT):
            await websocket.send_text(f'{{"type":"bye","code":{code.value}}}')
            await websocket.close(code)
