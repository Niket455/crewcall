import uuid
from datetime import UTC, date, datetime
from typing import Annotated
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    computed_field,
    model_validator,
)

from app.models import TaskPriority, TaskStatus, TeamRole
from app.risk import Risk, task_risk
from app.schemas.common import Name


def _check_timezone(value: str) -> str:
    try:
        ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError):
        raise ValueError("Unknown timezone; use an IANA name like 'Asia/Kolkata'") from None
    return value


Timezone = Annotated[str, AfterValidator(_check_timezone)]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Venue = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]
Description = Annotated[str, StringConstraints(max_length=5000)]
# Up to a week. A task estimated longer than that should be split.
EstMinutes = Annotated[int, Field(ge=1, le=7 * 24 * 60)]

TIMES_NOTE = (
    "Times without a UTC offset are read in the event's timezone. Responses are always UTC."
)


# --- events -------------------------------------------------------------------------------------


class EventCreate(BaseModel):
    name: Name
    timezone: Timezone
    starts_on: date
    ends_on: date

    @model_validator(mode="after")
    def _dates_in_order(self) -> "EventCreate":
        if self.ends_on < self.starts_on:
            raise ValueError("ends_on must be on or after starts_on")
        return self


class EventUpdate(BaseModel):
    name: Name | None = None
    timezone: Timezone | None = None
    starts_on: date | None = None
    ends_on: date | None = None


class EventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    team_id: uuid.UUID
    name: str
    timezone: str
    starts_on: date
    ends_on: date
    created_at: datetime


# --- functions ----------------------------------------------------------------------------------


class FunctionCreate(BaseModel):
    model_config = ConfigDict(json_schema_extra={"description": TIMES_NOTE})

    name: Name
    venue: Venue | None = None
    start_at: datetime
    end_at: datetime


class FunctionUpdate(BaseModel):
    name: Name | None = None
    venue: Venue | None = None
    start_at: datetime | None = None
    end_at: datetime | None = None


class FunctionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    event_id: uuid.UUID
    name: str
    venue: str | None
    start_at: datetime
    end_at: datetime


# --- tasks --------------------------------------------------------------------------------------


class TaskCreate(BaseModel):
    model_config = ConfigDict(json_schema_extra={"description": TIMES_NOTE})

    title: Title
    description: Description | None = None
    function_id: uuid.UUID | None = None  # None = an event-wide task
    assignee_id: uuid.UUID | None = None
    priority: TaskPriority = TaskPriority.MEDIUM
    due_at: datetime | None = None
    est_minutes: EstMinutes | None = None


class TaskUpdate(BaseModel):
    """Send only the fields to change. Sending null clears it (e.g. assignee_id: null)."""

    title: Title | None = None
    description: Description | None = None
    function_id: uuid.UUID | None = None
    assignee_id: uuid.UUID | None = None
    priority: TaskPriority | None = None
    status: TaskStatus | None = None
    due_at: datetime | None = None
    est_minutes: EstMinutes | None = None


class TaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    event_id: uuid.UUID
    function_id: uuid.UUID | None
    title: str
    description: str | None
    priority: TaskPriority
    status: TaskStatus
    assignee_id: uuid.UUID | None
    due_at: datetime | None
    est_minutes: int | None
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime

    @computed_field
    @property
    def risk(self) -> Risk | None:
        """ "overdue", "at_risk" or null, as of this response. Computed, never stored."""
        return task_risk(
            status=self.status,
            due_at=self.due_at,
            est_minutes=self.est_minutes,
            now=datetime.now(UTC),
        )


class MyTaskOut(TaskOut):
    """A task in "My Tasks", which spans events and teams. It carries what the list shows
    ("Sangeet · Rao-Mehta Wedding · Today, 3:00 pm"), so the app needs no request per event."""

    event_name: str
    event_timezone: str
    team_id: uuid.UUID
    team_name: str
    function_name: str | None
    my_role: TeamRole  # the caller's role in that team: planners may also edit the task
