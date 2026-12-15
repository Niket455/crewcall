"""Limits on how often someone may try to log in or sign up, and on what the demo may do.

Counted in this process's memory: we run exactly one server process (free Render), so there is
nothing to share, and a restart only forgets the counts. With a second server this needs a shared
store (Redis or a table).

Who is "someone"? See `Visitor` in app/api/deps.py. A crew on one venue's Wi-Fi, or many phones
behind one mobile operator, look like a single visitor, so the per-visitor limits are generous.
"""

import math
import time
from collections import deque
from collections.abc import Callable

from app.errors import TooManyRequestsError

MINUTE = 60
MAX_KEYS = 10_000  # so that made-up emails can't fill the memory


class Limiter:
    """At most `limit` tries per key in any `window` seconds."""

    def __init__(self, limit: int, window: int, clock: Callable[[], float] = time.monotonic):
        self.limit = limit
        self.window = window
        self._clock = clock
        self._tries: dict[str, deque[float]] = {}

    def take(self, key: str) -> None:
        """Count one try, or raise if there were too many. A refused try isn't counted, so the
        wait never grows by trying again. Call it before the work, not after: otherwise a hundred
        tries sent at the same moment would all get through."""
        now = self._clock()
        tries = self._tries.get(key)
        if tries is None:
            self._make_room(now)
            tries = self._tries[key] = deque()
        self._drop_old(tries, now)
        if len(tries) >= self.limit:
            raise TooManyRequestsError(math.ceil(tries[0] + self.window - now))
        tries.append(now)

    def forget(self, key: str) -> None:
        self._tries.pop(key, None)

    def clear(self) -> None:
        self._tries.clear()

    def _drop_old(self, tries: deque[float], now: float) -> None:
        while tries and tries[0] <= now - self.window:
            tries.popleft()

    def _make_room(self, now: float) -> None:
        if len(self._tries) < MAX_KEYS:
            return
        for key, tries in list(self._tries.items()):
            self._drop_old(tries, now)
            if not tries:
                del self._tries[key]
        while len(self._tries) >= MAX_KEYS:
            del self._tries[next(iter(self._tries))]  # the one first seen longest ago


# Wrong passwords for one account from one visitor. The visitor is part of the key on purpose:
# counting per account alone would let anyone lock the owner out by guessing badly.
wrong_passwords = Limiter(10, 15 * MINUTE)
# All logins of one visitor, right or wrong: stops one password being tried on many accounts, and
# keeps the two password workers free for others.
logins = Limiter(100, 15 * MINUTE)
# New accounts per visitor. Room for a whole crew signing up at the venue on the same day.
sign_ups = Limiter(30, 60 * MINUTE)
# Taps on "Try as planner" or "Try as helper" per visitor. Each one adds a row to the database.
demo_sign_ins = Limiter(20, 60 * MINUTE)
# Changes by all demo visitors together (app/demo.py).
demo_changes = Limiter(300, 60 * MINUTE)

ALL_LIMITERS = (wrong_passwords, logins, sign_ups, demo_sign_ins, demo_changes)
