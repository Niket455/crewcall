"""Time-zone handling. The one rule: everything is stored in UTC."""

from datetime import UTC, datetime
from zoneinfo import ZoneInfo


def to_utc(value: datetime, event_timezone: str) -> datetime:
    """UTC version of `value`. A time without an offset is read in the event's timezone.

    So a planner can send "2027-02-14T18:00" for a Sangeet in Jaipur and mean 6 pm in Jaipur,
    while a client that sends "...+05:30" or "...Z" gets exactly what it sent.
    """
    if value.tzinfo is None:
        value = value.replace(tzinfo=ZoneInfo(event_timezone))
    return value.astimezone(UTC)
