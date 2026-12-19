"""Who may see and do what. Every workspace/team lookup in the app goes through here.

Rules:
- Workspace owner: full rights on all of the workspace's teams.
- Approved planner: runs their team (plans events, approves join requests, rotates the code).
- Approved member: sees their team, roster, events and functions (read-only), and only the
  tasks assigned to them; may change the status of those tasks.
- Pending or no membership: the team is invisible (404), so ids can't be probed.
"""

import uuid
from dataclasses import dataclass

from sqlalchemy import and_, exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import ForbiddenError, NotFoundError
from app.models import (
    Event,
    Function,
    MemberStatus,
    Task,
    Team,
    TeamMember,
    TeamRole,
    User,
    Workspace,
)


@dataclass(frozen=True)
class TeamAccess:
    team: Team
    workspace: Workspace
    membership: TeamMember | None  # the caller's APPROVED membership, if any
    user_id: uuid.UUID

    @property
    def is_owner(self) -> bool:
        return self.workspace.owner_id == self.user_id

    @property
    def is_planner(self) -> bool:
        return self.is_owner or (
            self.membership is not None and self.membership.role == TeamRole.PLANNER
        )

    @property
    def my_role(self) -> TeamRole:
        return TeamRole.PLANNER if self.is_planner else TeamRole.MEMBER


@dataclass(frozen=True)
class EventAccess:
    event: Event
    team: TeamAccess

    @property
    def team_id(self) -> uuid.UUID:
        return self.event.team_id


async def get_event_access(
    session: AsyncSession, event_id: uuid.UUID, user: User, *, planner: bool = False
) -> EventAccess:
    """Approved team members may read an event; planner=True is needed to change it."""
    event = await session.get(Event, event_id)
    if event is None:
        raise NotFoundError("Event not found")
    try:
        team = await get_team_access(session, event.team_id, user, planner=planner)
    except NotFoundError:
        raise NotFoundError("Event not found") from None
    return EventAccess(event=event, team=team)


async def get_function_access(
    session: AsyncSession, function_id: uuid.UUID, user: User, *, planner: bool = False
) -> tuple[Function, EventAccess]:
    function = await session.get(Function, function_id)
    if function is None:
        raise NotFoundError("Function not found")
    try:
        access = await get_event_access(session, function.event_id, user, planner=planner)
    except NotFoundError:
        raise NotFoundError("Function not found") from None
    return function, access


async def get_task_access(
    session: AsyncSession, task_id: uuid.UUID, user: User
) -> tuple[Task, EventAccess]:
    """Planners see every task of their team; members only the tasks assigned to them.

    Someone else's task is a 404 for a member, the same as a task that doesn't exist.
    """
    task = await session.get(Task, task_id)
    if task is None:
        raise NotFoundError("Task not found")
    try:
        access = await get_event_access(session, task.event_id, user)
    except NotFoundError:
        raise NotFoundError("Task not found") from None
    if not access.team.is_planner and task.assignee_id != user.id:
        raise NotFoundError("Task not found")
    return task, access


def _approved_membership_of(user_id: uuid.UUID):
    """Join condition: the given user's approved membership row for each team."""
    return and_(
        TeamMember.team_id == Team.id,
        TeamMember.user_id == user_id,
        TeamMember.status == MemberStatus.APPROVED,
    )


async def get_team_access(
    session: AsyncSession, team_id: uuid.UUID, user: User, *, planner: bool = False
) -> TeamAccess:
    """Load a team the user may see, or raise. planner=True also requires planner rights."""
    row = (
        await session.execute(
            select(Team, Workspace, TeamMember)
            .join(Workspace, Workspace.id == Team.workspace_id)
            .outerjoin(TeamMember, _approved_membership_of(user.id))
            .where(Team.id == team_id)
        )
    ).one_or_none()
    if row is None:
        raise NotFoundError("Team not found")

    access = TeamAccess(team=row[0], workspace=row[1], membership=row[2], user_id=user.id)
    if not access.is_owner and access.membership is None:
        raise NotFoundError("Team not found")
    if planner and not access.is_planner:
        raise ForbiddenError("Only planners can do this")
    return access


@dataclass(frozen=True)
class MyTeams:
    """The caller's approved memberships: team id -> role.

    For queries across all of a person's teams ("my tasks", "my alerts"): read these first (one
    tiny query), then pass the ids into the real query as plain values. Written as a join instead,
    Postgres guesses a team's size from the average (events per team), and for a big team picked
    plans that walked every one of its tasks: 441 ms instead of 3-5 ms in the Phase 6
    measurements (docs/phase-6-hardening.md, 2.3 b). With literal ids it uses its per-value
    statistics and starts from the person's own rows.
    """

    roles: dict[uuid.UUID, TeamRole]

    @property
    def ids(self) -> list[uuid.UUID]:
        return list(self.roles)

    @property
    def planning(self) -> list[uuid.UUID]:
        return [team_id for team_id, role in self.roles.items() if role == TeamRole.PLANNER]


async def get_my_teams(session: AsyncSession, user: User) -> MyTeams:
    rows = await session.execute(
        select(TeamMember.team_id, TeamMember.role).where(
            TeamMember.user_id == user.id, TeamMember.status == MemberStatus.APPROVED
        )
    )
    return MyTeams(roles={team_id: role for team_id, role in rows})


async def get_visible_workspace(
    session: AsyncSession, workspace_id: uuid.UUID, user: User
) -> Workspace:
    """A workspace is visible to its owner and to approved members of any of its teams."""
    workspace = await session.get(Workspace, workspace_id)
    if workspace is None:
        raise NotFoundError("Workspace not found")
    if workspace.owner_id == user.id:
        return workspace

    is_member = await session.scalar(
        select(
            exists().where(
                TeamMember.user_id == user.id,
                TeamMember.status == MemberStatus.APPROVED,
                TeamMember.team_id.in_(select(Team.id).where(Team.workspace_id == workspace.id)),
            )
        )
    )
    if not is_member:
        raise NotFoundError("Workspace not found")
    return workspace


async def list_team_access(
    session: AsyncSession, workspace: Workspace, user: User
) -> list[TeamAccess]:
    """Teams of a workspace the user may see: all of them for the owner, else their own."""
    query = (
        select(Team, TeamMember)
        .outerjoin(TeamMember, _approved_membership_of(user.id))
        .where(Team.workspace_id == workspace.id)
        .order_by(Team.name)
    )
    if workspace.owner_id != user.id:
        query = query.where(TeamMember.id.is_not(None))
    rows = (await session.execute(query)).all()
    return [
        TeamAccess(team=team, workspace=workspace, membership=membership, user_id=user.id)
        for team, membership in rows
    ]
