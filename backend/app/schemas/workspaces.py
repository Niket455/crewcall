import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints

from app.models import MemberStatus, TeamRole
from app.schemas.common import Name


class WorkspaceCreate(BaseModel):
    name: Name


class WorkspaceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    owner_id: uuid.UUID
    created_at: datetime


class WorkspaceUpdate(BaseModel):
    name: Name


class TeamCreate(BaseModel):
    name: Name


class TeamUpdate(BaseModel):
    name: Name


class TeamOut(BaseModel):
    id: uuid.UUID
    workspace_id: uuid.UUID
    name: str
    is_owner: bool  # caller owns the workspace
    my_role: TeamRole
    join_code: str | None  # only shown to planners: it's the key to request access
    created_at: datetime


class JoinTeamIn(BaseModel):
    # Codes are shown uppercase, but people type them however; normalized in the service.
    join_code: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20)]


class MyTeamOut(BaseModel):
    """One of the caller's memberships, including pending requests."""

    membership_id: uuid.UUID
    team_id: uuid.UUID
    team_name: str
    workspace_id: uuid.UUID
    workspace_name: str
    role: TeamRole
    status: MemberStatus


class MemberOut(BaseModel):
    id: uuid.UUID  # the membership id (used in approve/remove URLs)
    user_id: uuid.UUID
    full_name: str
    email: str
    role: TeamRole
    status: MemberStatus
    requested_at: datetime
    approved_at: datetime | None


class MemberRoleUpdate(BaseModel):
    role: TeamRole
