"""At-risk: the rule from the plan, in one place, twice.

    overdue  = not done AND due <= now
    at risk  = not done AND (time left < est_minutes OR (due within 2h AND status = todo))

`blocked` counts as started (agreed in the Phase 2 design), so only `todo` trips the 2h check.
Tasks with no due_at are never at risk; with no est_minutes only the 2h check applies.

Risk is computed when read, never stored: it changes on its own as the clock moves, so a stored
flag would be stale a minute later. `task_risk` serves API responses; `risk_condition` is the
same rule as SQL, for filtering lists (?risk=at_risk). A test checks that the two agree.
"""

from datetime import datetime, timedelta
from enum import StrEnum

from sqlalchemy import ColumnElement, func

from app.models import Task, TaskStatus

TWO_HOURS = timedelta(hours=2)


class Risk(StrEnum):
    OVERDUE = "overdue"
    AT_RISK = "at_risk"


def task_risk(
    *,
    status: TaskStatus,
    due_at: datetime | None,
    est_minutes: int | None,
    now: datetime,
) -> Risk | None:
    if status == TaskStatus.DONE or due_at is None:
        return None
    time_left = due_at - now
    if time_left <= timedelta(0):
        return Risk.OVERDUE
    if est_minutes is not None and time_left < timedelta(minutes=est_minutes):
        return Risk.AT_RISK
    if time_left <= TWO_HOURS and status == TaskStatus.TODO:
        return Risk.AT_RISK
    return None


def risk_condition(risk: Risk, now: datetime) -> ColumnElement[bool]:
    """SQL version of `task_risk(...) == risk`."""
    open_with_deadline = (Task.status != TaskStatus.DONE) & Task.due_at.is_not(None)
    if risk is Risk.OVERDUE:
        return open_with_deadline & (Task.due_at <= now)
    time_left = Task.due_at - now
    est = func.make_interval(0, 0, 0, 0, 0, Task.est_minutes)  # mins = est_minutes
    return (
        open_with_deadline
        & (Task.due_at > now)
        & (
            (Task.est_minutes.is_not(None) & (time_left < est))
            | ((time_left <= TWO_HOURS) & (Task.status == TaskStatus.TODO))
        )
    )
