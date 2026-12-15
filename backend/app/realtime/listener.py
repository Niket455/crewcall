"""One Postgres connection per server process that LISTENs for changes and feeds the hub.

It has its own connection, outside the pool, because LISTEN belongs to a session. For the same
reason it can't run through a transaction-mode pooler (Supabase port 6543); use port 5432.
"""

import asyncio
import logging
import uuid

import psycopg
from psycopg import sql
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models import MemberStatus, TeamMember, TeamRole
from app.realtime.hub import Hub
from app.realtime.messages import Signal, TeamAudience
from app.realtime.publish import CHANNEL

logger = logging.getLogger(__name__)

CHECK_EVERY = 30  # seconds of silence before checking that the connection is still alive
CHECK_TIMEOUT = 10
MAX_RETRY_DELAY = 30


async def find_recipients(
    session: AsyncSession, signal: Signal, connected: set[uuid.UUID]
) -> set[uuid.UUID]:
    """Who among the connected users should hear this signal.

    Team membership is read now, after the commit, not cached when the socket opened: someone
    removed or demoted a second ago is already out.
    """
    recipients = connected & set(signal.user_ids)
    if signal.team is TeamAudience.NOBODY or not connected - recipients:
        return recipients
    query = select(TeamMember.user_id).where(
        TeamMember.team_id == signal.change.team_id,
        TeamMember.status == MemberStatus.APPROVED,
        TeamMember.user_id.in_(connected),
    )
    if signal.team is TeamAudience.PLANNERS:  # the workspace owner is always one of them
        query = query.where(TeamMember.role == TeamRole.PLANNER)
    return recipients | set(await session.scalars(query))


class Listener:
    def __init__(self, hub: Hub, dsn: str, sessions: async_sessionmaker[AsyncSession]) -> None:
        self._hub = hub
        self._dsn = dsn
        self._sessions = sessions
        self._retry_delay = 1

    async def run(self) -> None:
        """Listen until cancelled, reconnecting with a growing delay whenever it fails."""
        while True:
            try:
                await self._listen()
            except Exception as exc:
                # Type only: a connection error's text can include the host and user name.
                logger.warning(
                    "Live updates are down (%s); retrying in %ss",
                    type(exc).__name__,
                    self._retry_delay,
                )
            finally:
                self._hub.shut()
            await asyncio.sleep(self._retry_delay)
            self._retry_delay = min(self._retry_delay * 2, MAX_RETRY_DELAY)

    async def _listen(self) -> None:
        connection = await psycopg.AsyncConnection.connect(
            self._dsn, autocommit=True, connect_timeout=CHECK_TIMEOUT
        )
        async with connection:
            await connection.execute(sql.SQL("LISTEN {}").format(sql.Identifier(CHANNEL)))
            self._hub.open()
            self._retry_delay = 1
            while True:
                async for notify in connection.notifies(timeout=CHECK_EVERY):
                    await self._deliver(notify.payload)
                # A connection can die without an error, and waiting on it would last forever.
                async with asyncio.timeout(CHECK_TIMEOUT):
                    await connection.execute("SELECT 1")

    async def _deliver(self, payload: str) -> None:
        try:
            signal = Signal.model_validate_json(payload)
        except ValidationError:
            # e.g. sent by a newer version of the app during a deploy
            logger.warning("Ignored an unreadable change signal")
            return
        connected = self._hub.user_ids
        if not connected:
            return
        # A database error here is not caught: run() then drops the sockets, and the clients
        # refetch when they reconnect, so the change is not silently lost.
        async with self._sessions() as session:
            recipients = await find_recipients(session, signal, connected)
        self._hub.send(recipients, signal.change.model_dump_json(exclude_none=True))
