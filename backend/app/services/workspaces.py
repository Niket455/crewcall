"""Workspaces and team creation."""

import secrets
import uuid
from datetime import UTC, datetime

from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import ConflictError, ForbiddenError
from app.models import MemberStatus, Team, TeamMember, TeamRole, User, Workspace
from app.services import activity, announce
from app.services.access import (
    TeamAccess,
    get_team_access,
    get_visible_workspace,
    list_team_access,
)

# No 0/O, 1/I/L: codes get read aloud and typed from WhatsApp messages.
JOIN_CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
JOIN_CODE_LENGTH = 8  # 31^8 ≈ 850 billion; guessing one still only yields a *pending* request


def new_join_code() -> str:
    return "".join(secrets.choice(JOIN_CODE_ALPHABET) for _ in range(JOIN_CODE_LENGTH))


async def unique_join_code(session: AsyncSession) -> str:
    # A collision is astronomically unlikely, but checking is cheap; the unique constraint is
    # the final guard either way.
    while True:
        code = new_join_code()
        if await session.scalar(select(Team.id).where(Team.join_code == code)) is None:
            return code


async def create_workspace(session: AsyncSession, user: User, name: str) -> Workspace:
    workspace = Workspace(name=name, owner_id=user.id)
    session.add(workspace)
    await session.flush()  # assigns workspace.id
    await announce.workspace_changed(session, workspace)
    await session.commit()
    return workspace


async def list_workspaces(session: AsyncSession, user: User) -> list[Workspace]:
    member_of = (
        select(Team.workspace_id)
        .join(TeamMember, TeamMember.team_id == Team.id)
        .where(TeamMember.user_id == user.id, TeamMember.status == MemberStatus.APPROVED)
    )
    result = await session.scalars(
        select(Workspace)
        .where(or_(Workspace.owner_id == user.id, Workspace.id.in_(member_of)))
        .order_by(Workspace.created_at)
    )
    return list(result)


async def create_team(
    session: AsyncSession, user: User, workspace_id: uuid.UUID, name: str
) -> TeamAccess:
    workspace = await get_visible_workspace(session, workspace_id, user)
    if workspace.owner_id != user.id:
        raise ForbiddenError("Only the workspace owner can create teams")

    team = Team(workspace_id=workspace.id, name=name, join_code=await unique_join_code(session))
    session.add(team)
    await _flush_unique_team_name(session)

    # The owner is on every team they create, as an approved planner.
    membership = TeamMember(
        team_id=team.id,
        user_id=user.id,
        role=TeamRole.PLANNER,
        status=MemberStatus.APPROVED,
        approved_at=datetime.now(UTC),
    )
    session.add(membership)
    activity.record(session, team_id=team.id, actor=user, action="team.created", name=team.name)
    await announce.team_changed(session, team.id, person=user.id)
    await session.commit()
    return TeamAccess(team=team, workspace=workspace, membership=membership, user_id=user.id)


async def list_teams(
    session: AsyncSession, user: User, workspace_id: uuid.UUID
) -> list[TeamAccess]:
    workspace = await get_visible_workspace(session, workspace_id, user)
    return await list_team_access(session, workspace, user)


async def _flush_unique_team_name(session: AsyncSession) -> None:
    try:
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        if getattr(exc.orig.diag, "constraint_name", None) == "uq_teams_workspace_id_name":
            raise ConflictError("A team with this name already exists in this workspace") from exc
        raise


# --- rename and delete (workspace owner only) ---------------------------------------------------


async def _owned_workspace(session: AsyncSession, user: User, workspace_id: uuid.UUID) -> Workspace:
    workspace = await get_visible_workspace(session, workspace_id, user)
    if workspace.owner_id != user.id:
        raise ForbiddenError("Only the workspace owner can do this")
    return workspace


async def rename_workspace(
    session: AsyncSession, user: User, workspace_id: uuid.UUID, name: str
) -> Workspace:
    workspace = await _owned_workspace(session, user, workspace_id)
    if workspace.name != name:
        workspace.name = name
        await announce.workspace_changed(session, workspace)
    await session.commit()
    return workspace


async def delete_workspace(session: AsyncSession, user: User, workspace_id: uuid.UUID) -> None:
    """Deletes everything in it: teams, memberships, events, tasks, comments, history.
    The client must confirm before calling this."""
    workspace = await _owned_workspace(session, user, workspace_id)
    await announce.workspace_changed(session, workspace)
    await session.delete(workspace)
    await session.commit()


async def rename_team(
    session: AsyncSession, user: User, team_id: uuid.UUID, name: str
) -> TeamAccess:
    access = await get_team_access(session, team_id, user)
    if not access.is_owner:
        raise ForbiddenError("Only the workspace owner can rename teams")
    if access.team.name != name:
        old = access.team.name
        access.team.name = name
        await _flush_unique_team_name(session)
        activity.record(
            session, team_id=team_id, actor=user, action="team.renamed", **{"from": old, "to": name}
        )
        await announce.team_changed(session, team_id)
    await session.commit()
    return access


async def delete_team(session: AsyncSession, user: User, team_id: uuid.UUID) -> None:
    """Deletes the team with its memberships, events, tasks, comments and history."""
    access = await get_team_access(session, team_id, user)
    if not access.is_owner:
        raise ForbiddenError("Only the workspace owner can delete teams")
    await announce.team_deleted(session, team_id)
    await session.delete(access.team)
    await session.commit()
