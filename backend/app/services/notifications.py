"""Reading and marking the caller's own notifications.

Visibility follows the task: you see a notification only while you could still see its task,
i.e. you are an approved member of its team AND (you are a planner there OR it is your task).
So leaving a team, being removed, being demoted, or the task being reassigned all hide old
notifications at once, without deleting anything. Someone else's notification is a 404.
(The scan deletes alerts older than 60 days, read or not: services/scan.py, OldAlerts.)

Marking read writes no activity_log entry: it is personal inbox state, not a team action (an
agreed exception to "every write calls activity.record").
"""

import uuid
from datetime import datetime

from sqlalchemy import Select, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.errors import NotFoundError
from app.models import Event, Notification, Task, User
from app.services import announce
from app.services.access import MyTeams, get_my_teams


def _visible(user: User, teams: MyTeams, query: Select, notification=Notification) -> Select:
    """Restrict a query over Notification (+ Task, Event) to what `user` may still see.

    The memberships come in as plain values (`MyTeams`, read first), not as a join: see there.
    """
    return (
        query.join(Task, Task.id == notification.task_id)
        .join(Event, Event.id == Task.event_id)
        .where(
            notification.user_id == user.id,
            Event.team_id.in_(teams.ids),
            Event.team_id.in_(teams.planning) | (Task.assignee_id == user.id),
        )
    )


async def list_notifications(
    session: AsyncSession,
    user: User,
    *,
    unread_only: bool,
    limit: int,
    before: datetime | None,
) -> list[tuple[Notification, Task, Event]]:
    """Newest first. Pass the oldest created_at you have as `before` to get the next page.

    Starts from the person's own alerts (a MATERIALIZED CTE, so Postgres can't fold it back into
    a plan that starts from the team), then checks visibility on each by primary keys. Kept fast
    by the scan deleting alerts older than KEEP_ALERTS (services/scan.py).
    """
    teams = await get_my_teams(session, user)
    if not teams.roles:
        return []
    mine = select(Notification).where(Notification.user_id == user.id)
    if unread_only:
        mine = mine.where(Notification.read_at.is_(None))
    if before is not None:
        mine = mine.where(Notification.created_at < before)
    cte = mine.cte("mine").prefix_with("MATERIALIZED")
    alert = aliased(Notification, cte)
    query = _visible(user, teams, select(alert, Task, Event), notification=alert)
    query = query.order_by(alert.created_at.desc()).limit(limit)
    return [tuple(row) for row in await session.execute(query)]


async def unread_count(session: AsyncSession, user: User) -> int:
    teams = await get_my_teams(session, user)
    if not teams.roles:
        return 0
    query = _visible(user, teams, select(func.count(Notification.id))).where(
        Notification.read_at.is_(None)
    )
    return await session.scalar(query) or 0


async def mark_read(
    session: AsyncSession, user: User, notification_id: uuid.UUID
) -> tuple[Notification, Task, Event]:
    teams = await get_my_teams(session, user)
    query = _visible(user, teams, select(Notification, Task, Event)).where(
        Notification.id == notification_id
    )
    row = (await session.execute(query)).one_or_none()
    if row is None:
        raise NotFoundError("Notification not found")
    notification, task, event = row
    if notification.read_at is None:  # idempotent: keep the first read time
        notification.read_at = func.now()
        await announce.notifications_changed(session, [user.id])
        await session.commit()
        await session.refresh(notification, ["read_at"])
    return notification, task, event


async def mark_all_read(session: AsyncSession, user: User) -> int:
    """Marks every unread notification of the caller (hidden ones too: harmless, and simpler)."""
    result = await session.execute(
        update(Notification)
        .where(Notification.user_id == user.id, Notification.read_at.is_(None))
        .values(read_at=func.now())
    )
    if result.rowcount:
        await announce.notifications_changed(session, [user.id])
    await session.commit()
    return result.rowcount
