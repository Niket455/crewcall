import uuid

from fastapi import APIRouter, Response, status

from app.api.deps import CurrentUser, SessionDep
from app.api.workspaces import team_out
from app.models import Team, TeamMember, User, Workspace
from app.schemas.workspaces import (
    JoinTeamIn,
    MemberOut,
    MemberRoleUpdate,
    MyTeamOut,
    TeamOut,
    TeamUpdate,
)
from app.services import teams as team_service
from app.services import workspaces as workspace_service
from app.services.access import get_team_access

router = APIRouter(prefix="/teams", tags=["teams"])


def my_team_out(membership: TeamMember, team: Team, workspace: Workspace) -> MyTeamOut:
    return MyTeamOut(
        membership_id=membership.id,
        team_id=team.id,
        team_name=team.name,
        workspace_id=workspace.id,
        workspace_name=workspace.name,
        role=membership.role,
        status=membership.status,
    )


def member_out(membership: TeamMember, user: User) -> MemberOut:
    return MemberOut(
        id=membership.id,
        user_id=user.id,
        full_name=user.full_name,
        email=user.email,
        role=membership.role,
        status=membership.status,
        requested_at=membership.created_at,
        approved_at=membership.approved_at,
    )


@router.get("", response_model=list[MyTeamOut])
async def list_my_teams(user: CurrentUser, session: SessionDep):
    """All of the caller's memberships, including pending join requests."""
    return [my_team_out(*row) for row in await team_service.list_my_teams(session, user)]


@router.post("/join", response_model=MyTeamOut, status_code=status.HTTP_201_CREATED)
async def join_team(data: JoinTeamIn, user: CurrentUser, session: SessionDep):
    """Request to join a team by its code. A planner must approve the request."""
    return my_team_out(*await team_service.join_team(session, user, data.join_code))


@router.get("/{team_id}", response_model=TeamOut)
async def get_team(team_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    return team_out(await get_team_access(session, team_id, user))


@router.patch("/{team_id}", response_model=TeamOut)
async def rename_team(team_id: uuid.UUID, data: TeamUpdate, user: CurrentUser, session: SessionDep):
    """Workspace owner only."""
    return team_out(await workspace_service.rename_team(session, user, team_id, data.name))


@router.delete("/{team_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_team(team_id: uuid.UUID, user: CurrentUser, session: SessionDep) -> Response:
    """Workspace owner only. Permanently deletes the team's events, tasks and history."""
    await workspace_service.delete_team(session, user, team_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{team_id}/join-code", response_model=TeamOut)
async def rotate_join_code(team_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    """Replace the join code; the old one stops working. Planners only."""
    return team_out(await team_service.rotate_join_code(session, user, team_id))


@router.get("/{team_id}/members", response_model=list[MemberOut])
async def list_members(team_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    """Approved roster; planners also see pending requests."""
    return [member_out(*row) for row in await team_service.list_members(session, user, team_id)]


@router.post("/{team_id}/members/{membership_id}/approve", response_model=MemberOut)
async def approve_member(
    team_id: uuid.UUID, membership_id: uuid.UUID, user: CurrentUser, session: SessionDep
):
    return member_out(*await team_service.approve_member(session, user, team_id, membership_id))


@router.patch("/{team_id}/members/{membership_id}", response_model=MemberOut)
async def change_role(
    team_id: uuid.UUID,
    membership_id: uuid.UUID,
    data: MemberRoleUpdate,
    user: CurrentUser,
    session: SessionDep,
):
    """Make someone a planner or a member. Workspace owner only."""
    return member_out(
        *await team_service.change_role(session, user, team_id, membership_id, data.role)
    )


@router.delete("/{team_id}/members/{membership_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_member(
    team_id: uuid.UUID, membership_id: uuid.UUID, user: CurrentUser, session: SessionDep
) -> Response:
    """Reject a request, remove a member, or leave (when it's your own membership)."""
    await team_service.remove_member(session, user, team_id, membership_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
