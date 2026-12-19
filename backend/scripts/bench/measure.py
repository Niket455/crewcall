"""Measure the heavy read paths and the scan on the big data set from seed.sql.

Calls the real service functions, records the SQL they send (SQLAlchemy's before_cursor_execute),
then runs EXPLAIN (ANALYZE, BUFFERS) on each statement with the same parameters, inside a
savepoint that is rolled back. Prints the median of runs 2-5 (run 1 warms the cache). Nothing is
kept: every write (the scan's inserts, the clean-up) is rolled back at the end.

Not run in CI: it needs ~600 MB of data, and timings on shared CI machines are noise.
Numbers and what they led to: docs/phase-6-hardening.md, section 2.

Run from backend/ (refuses any database whose name doesn't end in _bench):
    DATABASE_URL=postgresql://crewcall:crewcall@localhost:5432/crewcall_bench \\
        python scripts/bench/measure.py [--plans]
"""

import asyncio
import re
import statistics
import sys
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # backend/, for `app`

from sqlalchemy import event, select, text  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession  # noqa: E402

from app.db import get_engine, get_sessionmaker  # noqa: E402
from app.models import NotificationKind, User  # noqa: E402
from app.services import comments, dashboard, notifications, scan, tasks  # noqa: E402

SHOW_PLANS = "--plans" in sys.argv
RUNS = 5
captured: list[tuple[str, Any]] = []


def capture(_conn, _cursor, statement, parameters, _context, _executemany) -> None:
    captured.append((statement, parameters))


async def explain(session: AsyncSession, statement: str, parameters: Any) -> tuple[float, list]:
    times, plan = [], []
    for _ in range(RUNS):
        savepoint = await session.begin_nested()
        connection = await session.connection()
        result = await connection.exec_driver_sql(
            "EXPLAIN (ANALYZE, BUFFERS) " + statement, parameters
        )
        plan = [row[0] for row in result]
        await savepoint.rollback()
        times.append(float(re.search(r"Execution Time: ([\d.]+)", "\n".join(plan)).group(1)))
    return statistics.median(times[1:]), plan


async def measure(
    label: str, session: AsyncSession, call: Callable[[], Awaitable[Any]], kinds=("SELECT", "WITH")
) -> None:
    captured.clear()
    await call()
    statements = [
        (s, p)
        for s, p in captured
        if s.lstrip().upper().startswith(kinds) and "pg_try_advisory_xact_lock" not in s
    ]
    print(f"\n=== {label}")
    total = 0.0
    for i, (statement, parameters) in enumerate(statements, 1):
        ms, plan = await explain(session, statement, parameters)
        total += ms
        print(f"  [{i}] {ms:9.2f} ms  {statement.strip().splitlines()[0][:80]}")
        if SHOW_PLANS:
            print("\n".join("        " + line for line in plan))
    print(f"  total {total:.2f} ms")


async def bench_user(session: AsyncSession, n: int) -> User:
    return await session.scalar(select(User).where(User.email == f"bench{n}@bench.example.com"))


async def main() -> None:
    engine = get_engine()
    async with get_sessionmaker()() as session:
        database = await session.scalar(text("SELECT current_database()"))
        if not database.endswith("_bench"):
            sys.exit(f"Refusing to run on {database!r}: only on a *_bench database (seed.sql).")
        event.listen(engine.sync_engine, "before_cursor_execute", capture)

        now = datetime.now(UTC)
        owner = await bench_user(session, 1)  # owner of the big team: every overdue alert
        busy = await bench_user(session, 11)  # 8,000 tasks over 3 years
        typical = await bench_user(session, 50)  # ~490 tasks
        team_id = await session.scalar(text("SELECT id FROM teams WHERE name = 'Bench Team 1'"))
        busy_task = await session.scalar(text("SELECT busy_task FROM bench_marks"))

        await measure(
            "dashboard, big team",
            session,
            lambda: dashboard.team_dashboard(session, owner, team_id, now),
        )
        for who, name in ((busy, "busy helper"), (typical, "typical member")):
            await measure(
                f"/tasks/mine (open), {name}",
                session,
                lambda w=who: tasks.list_my_tasks(session, w),
            )
            await measure(
                f"/tasks/mine?done=true, first 50, {name}",
                session,
                lambda w=who: tasks.list_my_tasks(session, w, done=True),
            )
        for who, name in ((owner, "owner"), (busy, "busy helper")):
            await measure(
                f"unread count, {name}",
                session,
                lambda w=who: notifications.unread_count(session, w),
            )
            await measure(
                f"alerts list, first page, {name}",
                session,
                lambda w=who: notifications.list_notifications(
                    session, w, unread_only=False, limit=50, before=None
                ),
            )
        await measure(
            "comments, task with 300",
            session,
            lambda: comments.list_comments(session, owner, busy_task),
        )

        for kind in NotificationKind:
            await measure(
                f"scan insert {kind.value}",
                session,
                lambda k=kind: scan._insert(session, k, now),
                kinds=("INSERT",),
            )
        await measure(
            "scan clean-up (one batch)",
            session,
            lambda: scan.OldAlerts.delete(session, now),
            kinds=("DELETE",),
        )

        # The same alert reads once every alert older than KEEP_ALERTS is gone.
        await session.execute(
            text("DELETE FROM notifications WHERE created_at < :cutoff"),
            {"cutoff": now - scan.KEEP_ALERTS},
        )
        await session.execute(text("ANALYZE notifications"))
        for who, name in ((owner, "owner"), (busy, "busy helper")):
            await measure(
                f"after clean-up: unread count, {name}",
                session,
                lambda w=who: notifications.unread_count(session, w),
            )
            await measure(
                f"after clean-up: alerts list, first page, {name}",
                session,
                lambda w=who: notifications.list_notifications(
                    session, w, unread_only=False, limit=50, before=None
                ),
            )
        await session.rollback()


if __name__ == "__main__":
    asyncio.run(main(), loop_factory=asyncio.SelectorEventLoop)
