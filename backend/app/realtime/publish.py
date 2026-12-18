"""Sending a change signal. Services don't call this directly: app/services/announce.py does, and
holds the rules for who hears what.

Why Postgres NOTIFY and not a direct call into the hub:
- It is transactional. Postgres delivers it only if the commit succeeds, and only after it, so a
  client that refetches on the message always reads the new data.
- It reaches every server process (two overlap during each deploy) without adding Redis.
"""

import uuid
from collections.abc import Iterable
from itertools import batched

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.realtime.messages import Change, Signal, TeamAudience, Topic

CHANNEL = "crewcall_changes"

# NOTIFY payloads must stay under 8000 bytes. 100 ids are about 3900.
USERS_PER_SIGNAL = 100

# session.info[SILENT] = True: announce nothing. For a big rebuild that takes hundreds of steps and
# then announces its result once.
SILENT = "silent"


def build_signals(
    change: Change, team: TeamAudience, user_ids: Iterable[uuid.UUID | None]
) -> list[Signal]:
    """One signal normally; more when many users are named. Only the first addresses the team."""
    users = sorted({user_id for user_id in user_ids if user_id is not None})
    batches = [list(batch) for batch in batched(users, USERS_PER_SIGNAL, strict=False)]
    if team is not TeamAudience.NOBODY and not batches:
        batches = [[]]
    return [
        Signal(change=change, team=team if i == 0 else TeamAudience.NOBODY, user_ids=batch)
        for i, batch in enumerate(batches)
    ]


async def publish(
    session: AsyncSession,
    topic: Topic,
    *,
    team: TeamAudience = TeamAudience.NOBODY,
    user_ids: Iterable[uuid.UUID | None] = (),
    team_id: uuid.UUID | None = None,
    event_id: uuid.UUID | None = None,
    task_id: uuid.UUID | None = None,
    job_id: uuid.UUID | None = None,
) -> None:
    """Tell `team` (of team_id) and `user_ids` that something changed, once this commits.

    None in user_ids is skipped, so an unassigned task's `assignee_id` can be passed as is.
    """
    if team is not TeamAudience.NOBODY and team_id is None:
        raise ValueError("a team audience needs a team_id")
    if session.info.get(SILENT):
        return
    change = Change(topic=topic, team_id=team_id, event_id=event_id, task_id=task_id, job_id=job_id)
    for signal in build_signals(change, team, user_ids):
        await _notify(session, signal.model_dump_json(exclude_none=True))


async def _notify(session: AsyncSession, payload: str) -> None:
    await session.execute(select(func.pg_notify(CHANNEL, payload)))
