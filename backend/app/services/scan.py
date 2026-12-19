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
- Overdue has a catch-up window (OVERDUE_CATCH_UP), not "any time after the deadline". Without
  it every forgotten open task was selected again every minute and bounced by ON CONFLICT:
  36,060 checks and 1.5-2.5 s per scan in the Phase 6 measurements, growing forever. A missed
  scan is still caught up; the board keeps showing the task as Late.
- Clean-up: alerts older than KEEP_ALERTS are deleted, at most once an hour (OldAlerts). Alerts
  are nudges about deadlines, not records (the activity log is the record); without this the
  alerts list slows down for long-time users and the table only grows.

Who is told (decided in the Phase 2 design):
- due_24h, due_2h: the assignee.
- overdue: the assignee and the team's approved planners (the owner is one of them).
- Unassigned tasks get no reminders; the dashboard shows them as at risk instead.
"""

import uuid
from datetime import datetime, timedelta

from sqlalchemy import ColumnElement, Select, delete, func, literal, select, union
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
OVERDUE_CATCH_UP = timedelta(days=7)

KEEP_ALERTS = timedelta(days=60)
CLEAN_UP_EVERY = timedelta(hours=1)
CLEAN_UP_BATCH = 5000  # rows per clean-up; a backlog shrinks by this much each hour


def _window(kind: NotificationKind, now: datetime) -> ColumnElement[bool]:
    """Which deadlines a kind fires for. Written on due_at so the index can serve it.

    due_24h: due - 24h <= now < due - 2h   (the upper bound: a task due in 1 hour gets only the
                                           2h reminder, not both at once)
    due_2h:  due - 2h  <= now < due
    overdue: due <= now < due + 7 days   (catch-up window, see OVERDUE_CATCH_UP)
    """
    if kind is NotificationKind.DUE_24H:
        return (Task.due_at > now + TWO_HOURS) & (Task.due_at <= now + DAY)
    if kind is NotificationKind.DUE_2H:
        return (Task.due_at > now) & (Task.due_at <= now + TWO_HOURS)
    return (Task.due_at <= now) & (Task.due_at > now - OVERDUE_CATCH_UP)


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


class OldAlerts:
    """When the last clean-up ran, in this process. In memory on purpose: after a restart the
    first scan simply cleans up once more, which is harmless."""

    last_run: datetime | None = None

    @classmethod
    def due(cls, now: datetime) -> bool:
        return cls.last_run is None or now - cls.last_run >= CLEAN_UP_EVERY

    @classmethod
    async def delete(cls, session: AsyncSession, now: datetime) -> list[uuid.UUID]:
        """Delete up to CLEAN_UP_BATCH alerts older than KEEP_ALERTS. Returns whose went."""
        cls.last_run = now
        oldest = (
            select(Notification.id)
            .where(Notification.created_at < now - KEEP_ALERTS)
            .limit(CLEAN_UP_BATCH)
        )
        statement = (
            delete(Notification)
            .where(Notification.id.in_(oldest.scalar_subquery()))
            .returning(Notification.user_id)
        )
        return list(await session.scalars(statement))


async def run_scan(session: AsyncSession, now: datetime) -> dict[str, int] | None:
    """Create every notification that is due at `now`, and once an hour delete old ones.
    Returns counts per kind, or None when another scan holds the lock (that scan does the same
    work)."""
    if not await session.scalar(select(func.pg_try_advisory_xact_lock(SCAN_LOCK_ID))):
        return None
    # Clean up first, so it never sees the rows this scan is about to add.
    cleared = await OldAlerts.delete(session, now) if OldAlerts.due(now) else []
    told = {kind.value: await _insert(session, kind, now) for kind in NotificationKind}
    # Clearing can change someone's unread count, so they hear about it too.
    await announce.notifications_changed(
        session, [user for users in [*told.values(), cleared] for user in users]
    )
    # No activity_log entry: notifications are system output, not a team member's action
    # (an agreed exception to "every write calls activity.record").
    await session.commit()  # also releases the advisory lock (it is per transaction)
    return {kind: len(users) for kind, users in told.items()}
