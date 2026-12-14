import uuid
from datetime import datetime
from zoneinfo import ZoneInfo

from pydantic import BaseModel

from app.models import Event, Notification, NotificationKind, Task


class NotificationOut(BaseModel):
    id: uuid.UUID
    kind: NotificationKind
    message: str  # ready to show, with the time in the event's timezone
    task_id: uuid.UUID
    task_title: str
    event_id: uuid.UUID
    event_name: str
    event_timezone: str  # so apps can word the time themselves ("Today, 3:00 pm")
    due_at: datetime  # the deadline this was about (UTC), even if the task's due_at moved since
    read_at: datetime | None
    created_at: datetime


class UnreadCount(BaseModel):
    unread: int


class MarkedRead(BaseModel):
    marked_read: int


def _when(due_at: datetime, timezone: str) -> str:
    """'Sun 14 Feb, 15:00 IST': local time of the event, as the planner thinks of it."""
    return due_at.astimezone(ZoneInfo(timezone)).strftime("%a %d %b, %H:%M %Z")


def message(kind: NotificationKind, title: str, due_at: datetime, timezone: str) -> str:
    when = _when(due_at, timezone)
    if kind is NotificationKind.DUE_24H:
        return f"Due within 24 hours: {title} ({when})"
    if kind is NotificationKind.DUE_2H:
        return f"Due within 2 hours: {title} ({when})"
    return f"Overdue: {title} (was due {when})"


def notification_out(notification: Notification, task: Task, event: Event) -> NotificationOut:
    return NotificationOut(
        id=notification.id,
        kind=notification.kind,
        message=message(notification.kind, task.title, notification.due_at, event.timezone),
        task_id=task.id,
        task_title=task.title,
        event_id=event.id,
        event_name=event.name,
        event_timezone=event.timezone,
        due_at=notification.due_at,
        read_at=notification.read_at,
        created_at=notification.created_at,
    )
