"""The shapes that travel: `Change` goes to clients, `Signal` goes through Postgres NOTIFY."""

import uuid
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel


class Topic(StrEnum):
    TASK = "task"
    COMMENT = "comment"
    EVENT = "event"  # an event or one of its functions
    TEAM = "team"  # the team itself, its members or their roles
    NOTIFICATION = "notification"
    JOB = "job"  # a background job (AI) changed status; only its owner hears it


class TeamAudience(StrEnum):
    """Which approved team members hear about a change, besides the users named in the signal."""

    NOBODY = "nobody"
    PLANNERS = "planners"
    EVERYONE = "everyone"


class Change(BaseModel):
    """What a client receives. Ids only: the client refetches what it is allowed to see."""

    type: Literal["change"] = "change"
    topic: Topic
    team_id: uuid.UUID | None = None
    event_id: uuid.UUID | None = None
    task_id: uuid.UUID | None = None
    job_id: uuid.UUID | None = None


class Signal(BaseModel):
    """What goes through NOTIFY: the change plus who should hear it. Never sent to clients."""

    change: Change
    team: TeamAudience = TeamAudience.NOBODY
    user_ids: list[uuid.UUID] = []
