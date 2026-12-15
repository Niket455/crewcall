"""The open sockets of this server process, by user. Pure in-memory: no database, no network.

Everything here runs on the event loop without awaiting, so no locks are needed.
"""

import asyncio
import uuid
from collections.abc import Iterable
from enum import IntEnum

# A phone, a laptop and a few tabs. Stops one account from using up the server's sockets.
MAX_SOCKETS_PER_USER = 10
# Everyone trying the demo shares two accounts.
MAX_SOCKETS_PER_DEMO_USER = 50

# Messages waiting for a slow client. When full the socket is closed: the client reconnects and
# refetches everything, which is cheaper than keeping an endless backlog in memory.
OUTBOX_SIZE = 100


class CloseCode(IntEnum):
    """Why the server closed a socket. 4000-4999 is the range reserved for applications."""

    PROTOCOL_ERROR = 1008
    TRY_LATER = 1013  # not receiving changes right now, or this client is too slow
    UNAUTHENTICATED = 4401  # bad or expired access token: refresh it, then reconnect
    TOO_MANY = 4429


class RefusedError(Exception):
    def __init__(self, code: CloseCode) -> None:
        super().__init__(code.name)
        self.code = code


class Connection:
    """One socket's outbox. The /ws endpoint drains it; the hub only ever adds to it."""

    def __init__(self, user_id: uuid.UUID) -> None:
        self.user_id = user_id
        self.outbox: asyncio.Queue[str] = asyncio.Queue(OUTBOX_SIZE)
        self.closing: asyncio.Future[CloseCode] = asyncio.get_running_loop().create_future()

    def send(self, message: str) -> None:
        try:
            self.outbox.put_nowait(message)
        except asyncio.QueueFull:
            self.close(CloseCode.TRY_LATER)

    def close(self, code: CloseCode) -> None:
        if not self.closing.done():
            self.closing.set_result(code)


class Hub:
    """Accepts sockets only while the listener is receiving changes, so an open socket always
    means live updates. Otherwise clients would trust it and poll less while missing changes."""

    def __init__(self) -> None:
        self._by_user: dict[uuid.UUID, set[Connection]] = {}
        self._live = False

    @property
    def user_ids(self) -> set[uuid.UUID]:
        return set(self._by_user)

    def connect(self, user_id: uuid.UUID, limit: int = MAX_SOCKETS_PER_USER) -> Connection:
        if not self._live:
            raise RefusedError(CloseCode.TRY_LATER)
        if len(self._by_user.get(user_id, ())) >= limit:
            raise RefusedError(CloseCode.TOO_MANY)
        connection = Connection(user_id)
        self._by_user.setdefault(user_id, set()).add(connection)
        return connection

    def disconnect(self, connection: Connection) -> None:
        mine = self._by_user.get(connection.user_id)
        if mine is None:
            return
        mine.discard(connection)
        if not mine:
            del self._by_user[connection.user_id]

    def send(self, user_ids: Iterable[uuid.UUID], message: str) -> None:
        for user_id in user_ids:
            for connection in self._by_user.get(user_id, ()):
                connection.send(message)

    def open(self) -> None:
        self._live = True

    def shut(self) -> None:
        """Changes may be missed from now on: send everyone back to polling and reconnecting."""
        self._live = False
        for connections in self._by_user.values():
            for connection in connections:
                connection.close(CloseCode.TRY_LATER)
