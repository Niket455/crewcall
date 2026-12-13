"""Workspace -> Team -> TeamMember.

Permission model:
- The workspace owner can do everything in every team of the workspace. When they create a team
  they are added to it as an approved planner, so "who is on this team" has one answer.
- A planner (co-planner) runs one team: plans its events and approves join requests.
- A member works on the tasks assigned to them.
"""

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin, text_enum


class TeamRole(StrEnum):
    PLANNER = "planner"
    MEMBER = "member"


class MemberStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"


class Workspace(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "workspaces"

    name: Mapped[str] = mapped_column(String(120))
    # RESTRICT: a user who owns a workspace can't be deleted out from under it by accident.
    owner_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )


class Team(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "teams"
    __table_args__ = (UniqueConstraint("workspace_id", "name"),)

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(120))
    join_code: Mapped[str] = mapped_column(String(8), unique=True)


class TeamMember(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "team_members"
    # One row per (team, user): a second join request is a 409, never a duplicate row.
    # The constraint's index also serves "who is on team X" lookups.
    __table_args__ = (UniqueConstraint("team_id", "user_id"),)

    team_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("teams.id", ondelete="CASCADE"))
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,  # index: "my teams"
    )
    role: Mapped[TeamRole] = mapped_column(text_enum(TeamRole, "team_role"))
    status: Mapped[MemberStatus] = mapped_column(text_enum(MemberStatus, "member_status"))
    approved_at: Mapped[datetime | None]
