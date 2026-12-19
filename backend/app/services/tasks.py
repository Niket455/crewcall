"""Tasks. Planners manage all of a team's tasks; members see and update only their own."""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import ForbiddenError, InvalidInputError
from app.models import (
    Event,
    Function,
    MemberStatus,
    Task,
    TaskStatus,
    Team,
    TeamMember,
    TeamRole,
    User,
)
from app.risk import Risk, risk_condition
from app.schemas.events import TaskCreate
from app.services import activity, announce
from app.services.access import EventAccess, get_event_access, get_my_teams, get_task_access
from app.timeutil import to_utc

NOT_NULLABLE = {"title", "priority", "status"}
MEMBER_EDITABLE = {"status"}  # a member reports progress; planners own everything else


async def _check_function(session: AsyncSession, event: Event, function_id: uuid.UUID) -> None:
    function = await session.get(Function, function_id)
    if function is None or function.event_id != event.id:
        raise InvalidInputError("function_id must be a function of this event")


async def _check_assignee(session: AsyncSession, event: Event, user_id: uuid.UUID) -> None:
    """The rule from the plan: assignee must be an approved member of the event's team."""
    is_member = await session.scalar(
        select(TeamMember.id).where(
            TeamMember.team_id == event.team_id,
            TeamMember.user_id == user_id,
            TeamMember.status == MemberStatus.APPROVED,
        )
    )
    if is_member is None:
        raise InvalidInputError("Assignee must be an approved member of this team")


def _apply_status(task: Task, status: TaskStatus) -> None:
    if status == TaskStatus.DONE and task.status != TaskStatus.DONE:
        task.completed_at = datetime.now(UTC)
    elif status != TaskStatus.DONE:
        task.completed_at = None  # reopened
    task.status = status


async def create_task(
    session: AsyncSession, user: User, event_id: uuid.UUID, data: TaskCreate
) -> Task:
    event = (await get_event_access(session, event_id, user, planner=True)).event
    if data.function_id is not None:
        await _check_function(session, event, data.function_id)
    if data.assignee_id is not None:
        await _check_assignee(session, event, data.assignee_id)

    values = data.model_dump()
    if data.due_at is not None:
        values["due_at"] = to_utc(data.due_at, event.timezone)
    task = await add_task(session, event, user, values)
    await announce.task_changed(session, event.team_id, task)
    await session.commit()
    return task


async def add_task(
    session: AsyncSession, event: Event, user: User, values: dict[str, Any], **log: Any
) -> Task:
    """Add a checked task and its activity entry, without committing or announcing: the caller
    does, once for everything it adds. `values` are Task columns (times in UTC)."""
    task = Task(event_id=event.id, **values)
    session.add(task)
    await session.flush()
    activity.record(
        session,
        team_id=event.team_id,
        actor=user,
        action="task.created",
        event_id=event.id,
        task_id=task.id,
        title=task.title,
        assignee_id=task.assignee_id,
        **log,
    )
    return task


async def list_event_tasks(
    session: AsyncSession,
    user: User,
    event_id: uuid.UUID,
    *,
    function_id: uuid.UUID | None = None,
    status: TaskStatus | None = None,
    assignee_id: uuid.UUID | None = None,
    risk: Risk | None = None,
) -> list[Task]:
    access = await get_event_access(session, event_id, user)
    query = select(Task).where(Task.event_id == event_id)
    if not access.team.is_planner:
        query = query.where(Task.assignee_id == user.id)  # members: own tasks only, always
    if function_id is not None:
        query = query.where(Task.function_id == function_id)
    if status is not None:
        query = query.where(Task.status == status)
    if assignee_id is not None:
        query = query.where(Task.assignee_id == assignee_id)
    if risk is not None:
        query = query.where(risk_condition(risk, datetime.now(UTC)))
    query = query.order_by(Task.due_at.asc().nulls_last(), Task.created_at)
    return list(await session.scalars(query))


MyTaskRow = tuple[Task, Event, Team, str | None, TeamRole]


async def list_my_tasks(
    session: AsyncSession,
    user: User,
    *,
    done: bool = False,
    limit: int = 50,
    before: datetime | None = None,
) -> list[MyTaskRow]:
    """Tasks assigned to the caller, across every team they are still an approved member of,
    each with its event, team, function name and the caller's role there. My teams first (see
    `MyTeams`), then one query.

    done=False: every open task, soonest due first, not paged: it's the work in flight, and My
    Tasks groups all of it (Late / Today / Coming up / No due time).
    done=True: done tasks, most recently finished first, `limit` at a time; pass the oldest
    `completed_at` you have as `before` for the next page. Done tasks only pile up, so they page.
    """
    teams = await get_my_teams(session, user)
    if not teams.roles:
        return []
    query = (
        select(Task, Event, Team, Function.name)
        .join(Event, Event.id == Task.event_id)
        .join(Team, Team.id == Event.team_id)
        .outerjoin(Function, Function.id == Task.function_id)
        .where(Task.assignee_id == user.id, Event.team_id.in_(teams.ids))
    )
    if done:
        query = query.where(Task.status == TaskStatus.DONE)
        if before is not None:
            query = query.where(Task.completed_at < before)
        # Same order as ix_tasks_done_assignee, so a page is read straight from the index.
        query = query.order_by(Task.completed_at.desc(), Task.id.desc()).limit(limit)
    else:
        query = query.where(Task.status != TaskStatus.DONE).order_by(
            Task.due_at.asc().nulls_last(), Task.created_at
        )
    return [
        (task, event, team, function_name, teams.roles[team.id])
        for task, event, team, function_name in await session.execute(query)
    ]


async def get_task(session: AsyncSession, user: User, task_id: uuid.UUID) -> Task:
    return (await get_task_access(session, task_id, user))[0]


async def update_task(
    session: AsyncSession, user: User, task_id: uuid.UUID, changes: dict[str, Any]
) -> Task:
    task, access = await get_task_access(session, task_id, user)
    if not access.team.is_planner and changes.keys() - MEMBER_EDITABLE:
        raise ForbiddenError("Members can only change the status of their tasks")

    for field in NOT_NULLABLE & changes.keys():
        if changes[field] is None:
            raise InvalidInputError(f"{field} can't be empty")
    if changes.get("function_id") is not None:
        await _check_function(session, access.event, changes["function_id"])
    if changes.get("assignee_id") is not None:
        await _check_assignee(session, access.event, changes["assignee_id"])
    if changes.get("due_at") is not None:
        changes["due_at"] = to_utc(changes["due_at"], access.event.timezone)

    changed = activity.diff(task, changes)
    previous_assignee = task.assignee_id
    _log_task_changes(session, user, task, access, dict(changed))
    if "status" in changes:
        _apply_status(task, changes.pop("status"))
    for field, value in changes.items():
        setattr(task, field, value)
    if changed:
        await announce.task_changed(
            session, access.team_id, task, previous_assignee=previous_assignee
        )
    await session.commit()
    return task


def _log_task_changes(
    session: AsyncSession,
    user: User,
    task: Task,
    access: EventAccess,
    changed: dict[str, dict[str, Any]],
) -> None:
    """Status and assignment get their own entries: they are what reminders, the dashboard and
    the daily briefing care about. Everything else is one "task.updated" entry."""
    common = {
        "team_id": access.team_id,
        "actor": user,
        "event_id": task.event_id,
        "task_id": task.id,
    }
    if "status" in changed:
        activity.record(session, action="task.status_changed", **common, **changed.pop("status"))
    if "assignee_id" in changed:
        activity.record(session, action="task.assigned", **common, **changed.pop("assignee_id"))
    if "description" in changed:  # don't copy long text into the log
        changed["description"] = {"from": "…", "to": "…"}
    if changed:
        activity.record(session, action="task.updated", **common, changes=changed)


async def delete_task(session: AsyncSession, user: User, task_id: uuid.UUID) -> None:
    task, access = await get_task_access(session, task_id, user)
    if not access.team.is_planner:
        raise ForbiddenError("Only planners can delete tasks")
    activity.record(
        session,
        team_id=access.team_id,
        actor=user,
        action="task.deleted",
        event_id=task.event_id,
        task_id=task.id,  # no FK on activity_log.task_id, so this survives the delete
        title=task.title,
    )
    await announce.task_changed(session, access.team_id, task)
    await session.delete(task)
    await session.commit()
