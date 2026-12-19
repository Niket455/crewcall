import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints

from app.ai.plan_draft import MAX_FUNCTIONS, MAX_TASKS
from app.models import JobError, JobStatus, TaskPriority
from app.schemas.common import Name
from app.schemas.events import Title


class AIStatus(BaseModel):
    enabled: bool  # false: AI requests answer 503, so apps hide their AI buttons


Description = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=10, max_length=1500)
]


class PlanDraftRequest(BaseModel):
    description: Description


class DraftFunctionOut(BaseModel):
    ref: str  # the draft's own id for it; "Add to plan" names the ones to keep by ref
    name: str
    venue: str | None
    start_at: datetime  # UTC, like every time the API gives
    end_at: datetime


class DraftTaskOut(BaseModel):
    index: int  # its place in the draft; "Add to plan" names the ones to keep by index
    title: str
    function_ref: str | None  # a new function of this draft
    function_id: uuid.UUID | None  # or a function already in the plan
    function_name: str | None  # either one's name; all three None = event-wide
    priority: TaskPriority
    est_minutes: int | None
    due_at: datetime | None
    note: str | None  # becomes the task's description


class PlanDraftOut(BaseModel):
    """A draft plan and how far along it is. Nothing in it is saved until "Add to plan"."""

    job_id: uuid.UUID
    event_id: uuid.UUID
    description: str
    status: JobStatus
    error_code: JobError | None
    retry_at: datetime | None
    used: bool  # already added to the plan
    created_at: datetime
    functions: list[DraftFunctionOut]  # empty until status is done
    tasks: list[DraftTaskOut]


class KeptFunction(BaseModel):
    ref: str
    name: Name  # possibly renamed


class KeptTask(BaseModel):
    index: int = Field(ge=0)
    title: Title  # possibly renamed


class ApplyDraft(BaseModel):
    """What to keep. Everything else (times, priorities, links) comes from the stored draft."""

    functions: list[KeptFunction] = Field(default=[], max_length=MAX_FUNCTIONS)
    tasks: list[KeptTask] = Field(default=[], max_length=MAX_TASKS)


class DraftApplied(BaseModel):
    functions_created: int
    tasks_created: int
