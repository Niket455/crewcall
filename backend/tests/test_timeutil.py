"""Unit tests for time-zone handling. No database needed."""

from datetime import UTC, datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from app.schemas.events import EventCreate
from app.timeutil import to_utc


def test_naive_time_is_read_in_event_timezone() -> None:
    assert to_utc(datetime(2027, 2, 14, 18, 0), "Asia/Kolkata") == datetime(
        2027, 2, 14, 12, 30, tzinfo=UTC
    )


def test_time_with_offset_is_kept() -> None:
    sent = datetime(2027, 2, 14, 18, 0, tzinfo=timezone(timedelta(hours=1)))
    assert to_utc(sent, "Asia/Kolkata") == datetime(2027, 2, 14, 17, 0, tzinfo=UTC)


def test_daylight_saving_is_respected() -> None:
    # A London wedding: 18:00 is UTC+0 in January but UTC+1 in July.
    assert to_utc(datetime(2027, 1, 10, 18), "Europe/London").hour == 18
    assert to_utc(datetime(2027, 7, 10, 18), "Europe/London").hour == 17


def test_result_is_always_utc() -> None:
    assert to_utc(datetime(2027, 2, 14, 18), "America/New_York").tzinfo == UTC


def test_event_schema_rejects_unknown_timezone_and_reversed_dates() -> None:
    good = {
        "name": "W",
        "timezone": "Asia/Kolkata",
        "starts_on": "2027-02-13",
        "ends_on": "2027-02-15",
    }
    EventCreate(**good)
    with pytest.raises(ValidationError, match="timezone"):
        EventCreate(**good | {"timezone": "Mars/Olympus"})
    with pytest.raises(ValidationError, match="ends_on"):
        EventCreate(**good | {"ends_on": "2027-02-01"})
