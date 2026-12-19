"""Who hears about each change. Every live-updates audience rule is here, like access.py for
permissions. Services call one of these before their `session.commit()`, next to activity.record.

The rule behind the rules: you hear about a change only if you could see the thing before or
after it. Members are never told about someone else's task, not even its id.

A change without an id means "several": a task change with only a team_id says some of the team's
tasks changed, and a team change without a team_id says some of your teams did.
"""

import uuid
from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Job, Task, Team, TeamMember, Workspace
from app.realtime.messages import TeamAudience, Topic
from app.realtime.publish import publish


async def task_changed(
    session: AsyncSession,
    team_id: uuid.UUID,
    task: Task,
    *,
    previous_assignee: uuid.UUID | None = None,
) -> None:
    """Planners and the assignee; also whoever had the task before, so it leaves their list."""
    await publish(
        session,
        Topic.TASK,
        team=TeamAudience.PLANNERS,
        user_ids=[task.assignee_id, previous_assignee],
        team_id=team_id,
        event_id=task.event_id,
        task_id=task.id,
    )


async def tasks_added(session: AsyncSession, team_id: uuid.UUID, event_id: uuid.UUID) -> None:
    """Many unassigned tasks added to one event at once (an AI draft). Nobody else can see an
    unassigned task, so only planners are told, once."""
    await publish(
        session, Topic.TASK, team=TeamAudience.PLANNERS, team_id=team_id, event_id=event_id
    )


async def tasks_unassigned(session: AsyncSession, team_id: uuid.UUID) -> None:
    """Someone left the team and their tasks went back to nobody. Planners give them out again."""
    await publish(session, Topic.TASK, team=TeamAudience.PLANNERS, team_id=team_id)


async def comment_changed(session: AsyncSession, team_id: uuid.UUID, task: Task) -> None:
    """Everyone who can see the task: planners and the assignee."""
    await publish(
        session,
        Topic.COMMENT,
        team=TeamAudience.PLANNERS,
        user_ids=[task.assignee_id],
        team_id=team_id,
        event_id=task.event_id,
        task_id=task.id,
    )


async def event_changed(session: AsyncSession, team_id: uuid.UUID, event_id: uuid.UUID) -> None:
    """An event or one of its functions. The whole team sees those."""
    await publish(
        session, Topic.EVENT, team=TeamAudience.EVERYONE, team_id=team_id, event_id=event_id
    )


async def team_changed(
    session: AsyncSession, team_id: uuid.UUID, *, person: uuid.UUID | None = None
) -> None:
    """The team's name, members or roles. `person` is who it happened to: they hear it even when
    it means they are no longer on the team."""
    await publish(
        session, Topic.TEAM, team=TeamAudience.EVERYONE, user_ids=[person], team_id=team_id
    )


async def join_request_changed(
    session: AsyncSession, team_id: uuid.UUID, person: uuid.UUID
) -> None:
    """A request made, cancelled or declined: planners and the person asking. Members can't see
    who is waiting, so they aren't told."""
    await publish(
        session, Topic.TEAM, team=TeamAudience.PLANNERS, user_ids=[person], team_id=team_id
    )


async def join_code_changed(session: AsyncSession, team_id: uuid.UUID) -> None:
    """Only planners see the code."""
    await publish(session, Topic.TEAM, team=TeamAudience.PLANNERS, team_id=team_id)


async def team_deleted(session: AsyncSession, team_id: uuid.UUID) -> None:
    """Everyone on the team, and those waiting to join. Named one by one, because by the time the
    message is delivered the membership rows are gone. Call it before deleting."""
    people = await session.scalars(select(TeamMember.user_id).where(TeamMember.team_id == team_id))
    await publish(session, Topic.TEAM, user_ids=people, team_id=team_id)


async def workspace_changed(session: AsyncSession, workspace: Workspace) -> None:
    """Created, renamed or deleted (call it before deleting): the owner and everyone on its teams,
    who see its name next to the team's."""
    people = await session.scalars(
        select(TeamMember.user_id)
        .join(Team, Team.id == TeamMember.team_id)
        .where(Team.workspace_id == workspace.id)
    )
    await publish(session, Topic.TEAM, user_ids=[workspace.owner_id, *people])


async def notifications_changed(session: AsyncSession, user_ids: Iterable[uuid.UUID]) -> None:
    """New reminders, or ones read on another device. Only the people whose they are."""
    await publish(session, Topic.NOTIFICATION, user_ids=user_ids)


async def job_changed(session: AsyncSession, job: Job) -> None:
    """A background job was queued, started, retried or finished. Only the person who asked."""
    await publish(session, Topic.JOB, user_ids=[job.user_id], job_id=job.id)
