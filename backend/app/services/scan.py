"""The time engine's scan: turn deadlines into reminder notifications.

pg_cron calls POST /internal/scan every minute. Each call checks every open task's deadline
against `now` and inserts the notifications that are due. Design choices:

- Windows, not exact minutes. A reminder is due while `now` is inside its window, so a missed
  scan (Render asleep, a network blip) is caught up by the next one.
- Exactly once via the database. Each notification has a unique `dedupe_key`, and every insert
  is ON CONFLICT DO NOTHING. Re-running a scan, or two overlapping scans, cannot duplicate.
- Set-based SQL. One INSERT ... SELECT per kind, never a Python loop over tasks: the work stays
  in Postgres, uses the partial index ix_tasks_open_due_at, and is one round trip per kind.
- `now` is a parameter, so tests pick any moment without mocking the clock.

Who is told (decided in the Phase 2 design):
- due_24h, due_2h: the assignee.
- overdue: the assignee and the team's approved planners (the owner is one of them).
- Unassigned tasks get no reminders; the dashboard shows them as at risk instead.
"""

import uuid
from datetime import datetime, timedelta

from sqlalchemy import ColumnElement, Select, func, literal, select, union
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    Event,
    MemberStatus,
    Notification,
    NotificationKind,
    Task,
    TaskStatus,
    TeamMember,
    TeamRole,
)
from app.services import announce

# Any fixed number, unique to this job: pg_try_advisory_xact_lock(SCAN_LOCK_ID) lets one scan run
# at a time. A second scan that starts while one is running skips instead of repeating the work.
SCAN_LOCK_ID = 2_000_000_001

DAY = timedelta(hours=24)
TWO_HOURS = timedelta(hours=2)


def _window(kind: NotificationKind, now: datetime) -> ColumnElement[bool]:
    """Which deadlines a kind fires for. Written on due_at so the index can serve it.

    due_24h: due - 24h <= now < due - 2h   (the upper bound: a task due in 1 hour gets only the
                                           2h reminder, not both at once)
    due_2h:  due - 2h  <= now < due
    overdue: due <= now
    """
    if kind is NotificationKind.DUE_24H:
        return (Task.due_at > now + TWO_HOURS) & (Task.due_at <= now + DAY)
    if kind is NotificationKind.DUE_2H:
        return (Task.due_at > now) & (Task.due_at <= now + TWO_HOURS)
    return Task.due_at <= now


def _recipients(kind: NotificationKind, now: datetime) -> Select:
    """(task_id, user_id, due_at) rows: who should get this kind of reminder right now."""
    open_with_deadline = (
        (Task.status != TaskStatus.DONE)
        & Task.assignee_id.is_not(None)
        & Task.due_at.is_not(None)
        & _window(kind, now)
    )
    assignees = select(
        Task.id.label("task_id"), Task.assignee_id.label("user_id"), Task.due_at
    ).where(open_with_deadline)
    if kind is not NotificationKind.OVERDUE:
        return assignees

    planners = (
        select(Task.id.label("task_id"), TeamMember.user_id.label("user_id"), Task.due_at)
        .join(Event, Event.id == Task.event_id)
        .join(
            TeamMember,
            (TeamMember.team_id == Event.team_id)
            & (TeamMember.role == TeamRole.PLANNER)
            & (TeamMember.status == MemberStatus.APPROVED),
        )
        .where(open_with_deadline)
    )
    # UNION (not UNION ALL) drops the duplicate row when the assignee is also a planner.
    return union(assignees, planners)


def dedupe_key_sql(kind: NotificationKind, task_id, user_id, due_at) -> ColumnElement[str]:
    """'{kind}:{task_id}:{user_id}:{due_at as UTC ISO, microseconds}', built inside Postgres."""
    due_utc = func.to_char(func.timezone("UTC", due_at), 'YYYY-MM-DD"T"HH24:MI:SS.US"Z"')
    return func.concat_ws(":", literal(kind.value), task_id, user_id, due_utc)


async def _insert(session: AsyncSession, kind: NotificationKind, now: datetime) -> list[uuid.UUID]:
    """Insert the reminders of one kind. Returns who got one, once per new reminder."""
    rows = _recipients(kind, now).subquery()
    source = select(
        # The id is made per row in Postgres. Left out, SQLAlchemy would fill in its Python
        # uuid4 default ONCE for the whole INSERT ... SELECT, and every row would share it.
        func.gen_random_uuid(),
        rows.c.user_id,
        rows.c.task_id,
        literal(kind.value).label("kind"),
        rows.c.due_at,
        dedupe_key_sql(kind, rows.c.task_id, rows.c.user_id, rows.c.due_at),
    )
    statement = (
        insert(Notification)
        .from_select(["id", "user_id", "task_id", "kind", "due_at", "dedupe_key"], source)
        .on_conflict_do_nothing(index_elements=["dedupe_key"])
        .returning(Notification.user_id)  # only rows actually inserted come back, never conflicts
    )
    return list(await session.scalars(statement))


async def run_scan(session: AsyncSession, now: datetime) -> dict[str, int] | None:
    """Create every notification that is due at `now`. Returns counts per kind, or None when
    another scan holds the lock (that scan does the same work)."""
    if not await session.scalar(select(func.pg_try_advisory_xact_lock(SCAN_LOCK_ID))):
        return None
    told = {kind.value: await _insert(session, kind, now) for kind in NotificationKind}
    await announce.notifications_changed(
        session, [user for users in told.values() for user in users]
    )
    # No activity_log entry: notifications are system output, not a team member's action
    # (an agreed exception to "every write calls activity.record").
    await session.commit()  # also releases the advisory lock (it is per transaction)
    return {kind: len(users) for kind, users in told.items()}
