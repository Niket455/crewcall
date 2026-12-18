"""How much the app may ask of the model, so that we stay inside Google's free quota and the public
demo can't use it up.

- Per minute: counted in memory (one server process), and the caller waits instead of failing.
- Per day: counted from ai_generations, so a restart forgets nothing. The day starts at midnight
  Pacific time, when Google resets its own daily count.
- Per person per hour: counted from jobs, when a request is made (services/jobs.py).
"""

import asyncio
import time
from collections import deque
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.client import QuotaExhausted
from app.config import Settings
from app.models import AIGeneration

GOOGLE_DAY = ZoneInfo("America/Los_Angeles")
MINUTE = 60.0


@dataclass(frozen=True)
class Limits:
    per_minute: int
    per_day: int
    demo_per_day: int
    user_per_hour: int

    @classmethod
    def from_settings(cls, settings: Settings) -> "Limits":
        return cls(
            per_minute=settings.ai_rpm,
            per_day=settings.ai_daily_limit,
            demo_per_day=settings.ai_demo_daily_limit,
            user_per_hour=settings.ai_user_hourly_limit,
        )


def day_bounds(now: datetime) -> tuple[datetime, datetime]:
    """Start and end of Google's current quota day, in UTC-aware datetimes."""
    local = now.astimezone(GOOGLE_DAY)
    start = local.replace(hour=0, minute=0, second=0, microsecond=0)
    # Add a calendar day in local time: a day can be 23 or 25 hours long.
    end = (start.replace(tzinfo=None) + timedelta(days=1)).replace(tzinfo=GOOGLE_DAY)
    return start, end


async def check_daily(
    session: AsyncSession, limits: Limits, *, is_demo: bool, now: datetime
) -> None:
    """Raise QuotaExhausted if today's calls are used up: the app's, or the demo's share."""
    start, end = day_bounds(now)
    today = select(func.count(AIGeneration.id)).where(AIGeneration.created_at >= start)
    if (await session.scalar(today) or 0) >= limits.per_day:
        raise QuotaExhausted("the app's daily limit is reached", retry_at=end)
    if is_demo:
        demo_today = today.where(AIGeneration.is_demo)
        if (await session.scalar(demo_today) or 0) >= limits.demo_per_day:
            raise QuotaExhausted("the demo's daily limit is reached", retry_at=end)


class Pacer:
    """At most `per_minute` calls in any 60 seconds. `wait()` sleeps until the next one may go."""

    def __init__(
        self,
        per_minute: int,
        *,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self.per_minute = per_minute
        self._clock = clock
        self._sleep = sleep
        self._calls: deque[float] = deque()
        self._lock = asyncio.Lock()

    async def wait(self) -> None:
        # One caller at a time, so two can't both see a free slot and both take it.
        async with self._lock:
            while True:
                now = self._clock()
                while self._calls and self._calls[0] <= now - MINUTE:
                    self._calls.popleft()
                if len(self._calls) < self.per_minute:
                    self._calls.append(now)
                    return
                await self._sleep(self._calls[0] + MINUTE - now)
