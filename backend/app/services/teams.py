"""Joining teams, approving requests, roles and removal."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import ConflictError, ForbiddenError, NotFoundError
from app.models import Event, MemberStatus, Task, Team, TeamMember, TeamRole, User, Workspace
from app.services import activity, announce
from app.services.access import TeamAccess, get_team_access
from app.services.workspaces import unique_join_code


def normalize_join_code(code: str) -> str:
    return code.strip().upper().replace("-", "").replace(" ", "")


async def join_team(
    session: AsyncSession, user: User, join_code: str
) -> tuple[TeamMember, Team, Workspace]:
    """Create a PENDING membership. A planner must approve it before the team becomes visible."""
    row = (
        await session.execute(
            select(Team, Workspace)
            .join(Workspace, Workspace.id == Team.workspace_id)
            .where(Team.join_code == normalize_join_code(join_code))
        )
    ).one_or_none()
    if row is None:
        raise NotFoundError("No team with this join code")
    team, workspace = row
    # The demo's code is there for anyone to see. A stranger who uses it would wait forever (the
    # demo can't let people in), with their name on show to every visitor.
    if not user.is_demo and (await session.get(User, workspace.owner_id)).is_demo:
        raise NotFoundError("No team with this join code")

    existing = await session.scalar(
        select(TeamMember).where(TeamMember.team_id == team.id, TeamMember.user_id == user.id)
    )
    if existing is not None:
        if existing.status == MemberStatus.PENDING:
            raise ConflictError("Your request to join this team is already pending")
        raise ConflictError("You are already a member of this team")

    membership = TeamMember(
        team_id=team.id, user_id=user.id, role=TeamRole.MEMBER, status=MemberStatus.PENDING
    )
    session.add(membership)
    try:
        await session.flush()
    except IntegrityError as exc:  # the same user double-clicked "join"
        await session.rollback()
        raise ConflictError("Your request to join this team is already pending") from exc
    activity.record(
        session, team_id=team.id, actor=user, action="member.join_requested", user_id=user.id
    )
    await announce.join_request_changed(session, team.id, user.id)
    await session.commit()
    return membership, team, workspace


async def list_my_teams(
    session: AsyncSession, user: User
) -> list[tuple[TeamMember, Team, Workspace]]:
    rows = await session.execute(
        select(TeamMember, Team, Workspace)
        .join(Team, Team.id == TeamMember.team_id)
        .join(Workspace, Workspace.id == Team.workspace_id)
        .where(TeamMember.user_id == user.id)
        .order_by(Workspace.name, Team.name)
    )
    return [tuple(row) for row in rows.all()]


async def list_members(
    session: AsyncSession, user: User, team_id: uuid.UUID
) -> list[tuple[TeamMember, User]]:
    access = await get_team_access(session, team_id, user)
    query = (
        select(TeamMember, User)
        .join(User, User.id == TeamMember.user_id)
        .where(TeamMember.team_id == team_id)
        .order_by(TeamMember.status, User.full_name)
    )
    if not access.is_planner:  # pending requests are the planners' business
        query = query.where(TeamMember.status == MemberStatus.APPROVED)
    return [tuple(row) for row in (await session.execute(query)).all()]


async def _get_member(
    session: AsyncSession, team_id: uuid.UUID, membership_id: uuid.UUID
) -> TeamMember:
    target = await session.get(TeamMember, membership_id)
    if target is None or target.team_id != team_id:
        raise NotFoundError("Member not found")
    return target


async def approve_member(
    session: AsyncSession, user: User, team_id: uuid.UUID, membership_id: uuid.UUID
) -> tuple[TeamMember, User]:
    await get_team_access(session, team_id, user, planner=True)
    target = await _get_member(session, team_id, membership_id)
    if target.status == MemberStatus.APPROVED:
        raise ConflictError("Already approved")
    target.status = MemberStatus.APPROVED
    target.approved_at = datetime.now(UTC)
    activity.record(
        session, team_id=team_id, actor=user, action="member.approved", user_id=target.user_id
    )
    await announce.team_changed(session, team_id, person=target.user_id)
    await session.commit()
    return target, await session.get(User, target.user_id)


async def change_role(
    session: AsyncSession,
    user: User,
    team_id: uuid.UUID,
    membership_id: uuid.UUID,
    role: TeamRole,
) -> tuple[TeamMember, User]:
    access = await get_team_access(session, team_id, user, planner=True)
    if not access.is_owner:
        # Planners can't promote each other or friends: the owner decides who plans.
        raise ForbiddenError("Only the workspace owner can change roles")
    target = await _get_member(session, team_id, membership_id)
    if target.user_id == access.workspace.owner_id:
        raise ForbiddenError("The workspace owner is always a planner")
    if target.status != MemberStatus.APPROVED:
        raise ConflictError("Approve the join request first")
    if target.role != role:
        activity.record(
            session,
            team_id=team_id,
            actor=user,
            action="member.role_changed",
            user_id=target.user_id,
            **{"from": target.role, "to": role},
        )
        await announce.team_changed(session, team_id, person=target.user_id)
    target.role = role
    await session.commit()
    return target, await session.get(User, target.user_id)


async def remove_member(
    session: AsyncSession, user: User, team_id: uuid.UUID, membership_id: uuid.UUID
) -> None:
    """Reject a request, remove someone, or leave the team (when it's your own membership)."""
    target = await _get_member(session, team_id, membership_id)

    if target.user_id == user.id:
        # Leaving, or cancelling one's own pending request. Allowed for everyone but the owner.
        team = await session.get(Team, team_id)
        workspace = await session.get(Workspace, team.workspace_id)
        if workspace.owner_id == user.id:
            raise ForbiddenError("The workspace owner can't leave their own team")
    else:
        # Permission check first, so outsiders get a 404 and learn nothing about the target.
        access = await get_team_access(session, team_id, user, planner=True)
        if target.user_id == access.workspace.owner_id:
            raise ForbiddenError("The workspace owner can't be removed from their team")
        if target.role == TeamRole.PLANNER and not access.is_owner:
            raise ForbiddenError("Only the workspace owner can remove a planner")

    # Keep "assignee is an approved member" true: their tasks in this team go back to unassigned
    # (visible to planners for reassignment), in the same transaction as the removal.
    unassigned = await session.execute(
        update(Task)
        .where(
            Task.assignee_id == target.user_id,
            Task.event_id.in_(select(Event.id).where(Event.team_id == team_id)),
        )
        .values(assignee_id=None)
    )
    leaving = target.user_id == user.id
    pending = target.status == MemberStatus.PENDING
    action = {
        (True, True): "member.request_cancelled",
        (True, False): "member.left",
        (False, True): "member.request_rejected",
        (False, False): "member.removed",
    }[(leaving, pending)]
    activity.record(session, team_id=team_id, actor=user, action=action, user_id=target.user_id)
    if pending:
        await announce.join_request_changed(session, team_id, target.user_id)
    else:
        await announce.team_changed(session, team_id, person=target.user_id)
    if unassigned.rowcount:
        await announce.tasks_unassigned(session, team_id)
    await session.delete(target)
    await session.commit()


async def rotate_join_code(session: AsyncSession, user: User, team_id: uuid.UUID) -> TeamAccess:
    """New code; the old one stops working (e.g. after it was shared too widely)."""
    access = await get_team_access(session, team_id, user, planner=True)
    access.team.join_code = await unique_join_code(session)
    activity.record(session, team_id=team_id, actor=user, action="team.join_code_rotated")
    await announce.join_code_changed(session, team_id)
    await session.commit()
    return access
