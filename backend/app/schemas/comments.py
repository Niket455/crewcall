import uuid
from datetime import datetime
from typing import Annotated, Any

from pydantic import BaseModel, StringConstraints

Body = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)]


class CommentIn(BaseModel):
    body: Body


class CommentOut(BaseModel):
    id: uuid.UUID
    task_id: uuid.UUID
    author_id: uuid.UUID | None
    author_name: str | None  # None if the author's account no longer exists
    body: str
    created_at: datetime
    edited_at: datetime | None


class ActivityOut(BaseModel):
    id: uuid.UUID
    team_id: uuid.UUID
    event_id: uuid.UUID | None
    task_id: uuid.UUID | None
    actor_id: uuid.UUID | None
    actor_name: str | None
    action: str
    details: dict[str, Any]
    created_at: datetime
