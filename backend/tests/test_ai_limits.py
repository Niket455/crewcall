"""The per-minute pacer and Google's quota day (midnight Pacific time)."""

from datetime import UTC, datetime, timedelta

from app.ai.limits import Pacer, day_bounds


def test_the_day_starts_at_midnight_pacific() -> None:
    # 2:00 pm in India on 18 Dec = 08:30 UTC = 0:30 am in California (PST, UTC-8)
    start, end = day_bounds(datetime(2026, 12, 18, 8, 30, tzinfo=UTC))
    assert start.astimezone(UTC) == datetime(2026, 12, 18, 8, 0, tzinfo=UTC)
    assert end.astimezone(UTC) == datetime(2026, 12, 19, 8, 0, tzinfo=UTC)


def test_a_day_when_the_clocks_change_is_23_hours() -> None:
    start, end = day_bounds(datetime(2027, 3, 14, 12, 0, tzinfo=UTC))  # US clocks go forward
    # Same-zone subtraction in Python counts wall-clock time, so compare in UTC.
    assert end.astimezone(UTC) - start.astimezone(UTC) == timedelta(hours=23)
    assert end.astimezone(UTC) == datetime(2027, 3, 15, 7, 0, tzinfo=UTC)  # PDT, UTC-7


class FakeTime:
    def __init__(self) -> None:
        self.now = 1000.0
        self.slept: list[float] = []

    def clock(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds


async def test_the_pacer_waits_for_a_free_slot_instead_of_failing() -> None:
    time = FakeTime()
    pacer = Pacer(2, clock=time.clock, sleep=time.sleep)
    await pacer.wait()
    time.now += 20
    await pacer.wait()
    assert time.slept == []
    await pacer.wait()  # the third in a minute waits until the first is a minute old
    assert time.slept == [40.0]
    await pacer.wait()  # and the fourth until the second is
    assert time.slept == [40.0, 20.0]
