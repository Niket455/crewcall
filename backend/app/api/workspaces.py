import uuid

from fastapi import APIRouter, Response, status

from app.api.deps import CurrentUser, SessionDep
from app.schemas.workspaces import (
    TeamCreate,
    TeamOut,
    WorkspaceCreate,
    WorkspaceOut,
    WorkspaceUpdate,
)
from app.services import workspaces as workspace_service
from app.services.access import TeamAccess, get_visible_workspace

router = APIRouter(prefix="/workspaces", tags=["workspaces"])


def team_out(access: TeamAccess) -> TeamOut:
    return TeamOut(
        id=access.team.id,
        workspace_id=access.team.workspace_id,
        name=access.team.name,
        is_owner=access.is_owner,
        my_role=access.my_role,
        join_code=access.team.join_code if access.is_planner else None,
        created_at=access.team.created_at,
    )


@router.post("", response_model=WorkspaceOut, status_code=status.HTTP_201_CREATED)
async def create_workspace(data: WorkspaceCreate, user: CurrentUser, session: SessionDep):
    return await workspace_service.create_workspace(session, user, data.name)


@router.get("", response_model=list[WorkspaceOut])
async def list_workspaces(user: CurrentUser, session: SessionDep):
    return await workspace_service.list_workspaces(session, user)


@router.get("/{workspace_id}", response_model=WorkspaceOut)
async def get_workspace(workspace_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    return await get_visible_workspace(session, workspace_id, user)


@router.patch("/{workspace_id}", response_model=WorkspaceOut)
async def rename_workspace(
    workspace_id: uuid.UUID, data: WorkspaceUpdate, user: CurrentUser, session: SessionDep
):
    """Owner only."""
    return await workspace_service.rename_workspace(session, user, workspace_id, data.name)


@router.delete("/{workspace_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_workspace(
    workspace_id: uuid.UUID, user: CurrentUser, session: SessionDep
) -> Response:
    """Owner only. Permanently deletes all teams, events, tasks and history in the workspace."""
    await workspace_service.delete_workspace(session, user, workspace_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{workspace_id}/teams", response_model=TeamOut, status_code=status.HTTP_201_CREATED)
async def create_team(
    workspace_id: uuid.UUID, data: TeamCreate, user: CurrentUser, session: SessionDep
):
    return team_out(await workspace_service.create_team(session, user, workspace_id, data.name))


@router.get("/{workspace_id}/teams", response_model=list[TeamOut])
async def list_teams(workspace_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    return [team_out(a) for a in await workspace_service.list_teams(session, user, workspace_id)]
