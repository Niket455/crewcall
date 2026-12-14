"""The planner dashboard: "how is my event going, and what needs me now?"."""

import uuid
from enum import StrEnum

from pydantic import BaseModel

from app.schemas.events import TaskOut


class AttentionReason(StrEnum):
    """Why a task is on the "Needs you now" list; the list is sorted in this order."""

    LATE = "late"
    STUCK = "stuck"
    AT_RISK = "at_risk"
    NOT_GIVEN_OUT = "not_given_out"


class FunctionProgress(BaseModel):
    """Done vs total for one function; function_id/name are null for event-wide tasks."""

    function_id: uuid.UUID | None
    name: str | None
    total: int
    done: int


class EventSummary(BaseModel):
    """Counts for one event. A task can be in more than one bucket (stuck AND late)."""

    event_id: uuid.UUID
    total: int
    done: int
    late: int
    at_risk: int  # excludes late, like TaskOut.risk
    stuck: int
    not_given_out: int  # open tasks with no assignee
    functions: list[FunctionProgress]  # by start time, then event-wide tasks last


class AttentionItem(TaskOut):
    reason: AttentionReason
    event_name: str
    event_timezone: str
    function_name: str | None


class TeamDashboardOut(BaseModel):
    """Only events that haven't finished (ends_on >= today in the event's timezone)."""

    events: list[EventSummary]
    needs_attention: list[AttentionItem]  # at most ATTENTION_LIMIT, most urgent first
    needs_attention_total: int  # how many there are in all, so the page can say "and 14 more"
