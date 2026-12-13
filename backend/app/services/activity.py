"""The activity log: writing entries (from other services) and reading them (with permissions).

Writing: services call `record(...)` *before* their `session.commit()`, so the entry is saved in
the same transaction as the change. If the change fails, no entry; if the entry fails, no change.
"""

import uuid
from datetime import date, datetime
from enum import Enum
from typing import Any

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import ForbiddenError
from app.models import ActivityLog, Task, User
from app.services.access import get_event_access, get_task_access, get_team_access


def _jsonable(value: Any) -> Any:
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, datetime | date):
        return value.isoformat()
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, dict):
        return {key: _jsonable(item) for key, item in value.items()}
    if isinstance(value, list | tuple):
        return [_jsonable(item) for item in value]
    return value


def record(
    session: AsyncSession,
    *,
    team_id: uuid.UUID,
    actor: User,
    action: str,
    event_id: uuid.UUID | None = None,
    task_id: uuid.UUID | None = None,
    **details: Any,
) -> None:
    session.add(
        ActivityLog(
            team_id=team_id,
            event_id=event_id,
            task_id=task_id,
            actor_id=actor.id,
            action=action,
            details=_jsonable(details),
        )
    )


def diff(obj: Any, changes: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """{"field": {"from": old, "to": new}} for every field whose value actually changes."""
    return {
        field: {"from": getattr(obj, field), "to": new}
        for field, new in changes.items()
        if getattr(obj, field) != new
    }


# --- reading ------------------------------------------------------------------------------------


async def _page(
    session: AsyncSession, query: Select, limit: int, before: datetime | None
) -> list[tuple[ActivityLog, User | None]]:
    """Newest first. Pass the oldest created_at you have as `before` to get the next page."""
    if before is not None:
        query = query.where(ActivityLog.created_at < before)
    query = (
        query.add_columns(User)
        .outerjoin(User, User.id == ActivityLog.actor_id)
        .order_by(ActivityLog.created_at.desc())
        .limit(limit)
    )
    return [tuple(row) for row in (await session.execute(query)).all()]


async def team_activity(
    session: AsyncSession, user: User, team_id: uuid.UUID, limit: int, before: datetime | None
):
    """Everything in a team. Planners only: it includes all members' tasks."""
    access = await get_team_access(session, team_id, user)
    if not access.is_planner:
        raise ForbiddenError("Only planners can see the whole team's activity")
    query = select(ActivityLog).where(ActivityLog.team_id == team_id)
    return await _page(session, query, limit, before)


async def event_activity(
    session: AsyncSession, user: User, event_id: uuid.UUID, limit: int, before: datetime | None
):
    """Planners: the whole event. Members: only entries about tasks currently assigned to them."""
    access = await get_event_access(session, event_id, user)
    query = select(ActivityLog).where(ActivityLog.event_id == event_id)
    if not access.team.is_planner:
        my_tasks = select(Task.id).where(Task.event_id == event_id, Task.assignee_id == user.id)
        query = query.where(ActivityLog.task_id.in_(my_tasks))
    return await _page(session, query, limit, before)


async def task_activity(
    session: AsyncSession, user: User, task_id: uuid.UUID, limit: int, before: datetime | None
):
    """History of one task, for anyone who can see the task."""
    await get_task_access(session, task_id, user)
    query = select(ActivityLog).where(ActivityLog.task_id == task_id)
    return await _page(session, query, limit, before)
