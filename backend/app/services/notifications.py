"""Reading and marking the caller's own notifications.

Visibility follows the task: you see a notification only while you could still see its task,
i.e. you are an approved member of its team AND (you are a planner there OR it is your task).
So leaving a team, being removed, being demoted, or the task being reassigned all hide old
notifications at once, without deleting anything. Someone else's notification is a 404.

Marking read writes no activity_log entry: it is personal inbox state, not a team action (an
agreed exception to "every write calls activity.record").
"""

import uuid
from datetime import datetime

from sqlalchemy import Select, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import NotFoundError
from app.models import (
    Event,
    MemberStatus,
    Notification,
    Task,
    TeamMember,
    TeamRole,
    User,
)
from app.services import announce


def _visible(user: User, query: Select) -> Select:
    """Restrict a query over Notification (+ Task, Event) to what `user` may still see."""
    return (
        query.join(Task, Task.id == Notification.task_id)
        .join(Event, Event.id == Task.event_id)
        .join(
            TeamMember,
            (TeamMember.team_id == Event.team_id)
            & (TeamMember.user_id == user.id)
            & (TeamMember.status == MemberStatus.APPROVED),
        )
        .where(
            Notification.user_id == user.id,
            (TeamMember.role == TeamRole.PLANNER) | (Task.assignee_id == user.id),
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
    """Newest first. Pass the oldest created_at you have as `before` to get the next page."""
    query = _visible(user, select(Notification, Task, Event))
    if unread_only:
        query = query.where(Notification.read_at.is_(None))
    if before is not None:
        query = query.where(Notification.created_at < before)
    query = query.order_by(Notification.created_at.desc()).limit(limit)
    return [tuple(row) for row in await session.execute(query)]


async def unread_count(session: AsyncSession, user: User) -> int:
    query = _visible(user, select(func.count(Notification.id))).where(
        Notification.read_at.is_(None)
    )
    return await session.scalar(query) or 0


async def mark_read(
    session: AsyncSession, user: User, notification_id: uuid.UUID
) -> tuple[Notification, Task, Event]:
    query = _visible(user, select(Notification, Task, Event)).where(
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
