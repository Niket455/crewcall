"""Phase 2: the scan (reminder windows, exactly-once, recipients) and /internal/scan.

The scan takes `now` as a parameter, so these tests call `run_scan` with fixed moments around
the `plan` fixture's member task: due 2027-02-14 15:00 in Jaipur = 09:30 UTC, 180 min estimate.
"""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import create_engine, select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.pool import NullPool

from app.config import get_settings
from app.models import Notification
from app.services.scan import KEEP_ALERTS, SCAN_LOCK_ID, OldAlerts, run_scan
from tests.conftest import Plan, World, utc

DUE = utc("2027-02-14T09:30:00Z")
H = timedelta(hours=1)
M = timedelta(minutes=1)
DAY = timedelta(days=1)


async def scan(db_session: AsyncSession, now: datetime) -> dict[str, int]:
    counts = await run_scan(db_session, now)
    assert counts is not None
    return counts


async def kinds(world: World, who) -> list[str]:
    """The caller's notification kinds, newest first."""
    response = await world.client.get("/notifications", headers=who.headers)
    assert response.status_code == 200, response.text
    return [n["kind"] for n in response.json()]


async def patch_task(world: World, task_id: str, **changes) -> None:
    response = await world.client.patch(
        f"/tasks/{task_id}", json=changes, headers=world.planner.headers
    )
    assert response.status_code == 200, response.text


# --- windows ------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("offset", "expected"),
    [
        (-25 * H, []),  # more than a day out: nothing yet
        (-24 * H, ["due_24h"]),  # window opens exactly 24h before
        (-2 * H - M, ["due_24h"]),
        (-2 * H, ["due_2h"]),  # 2h window opens; 24h window has closed
        (-M, ["due_2h"]),
        (0 * H, ["overdue"]),  # at the deadline it is overdue
        (3 * H, ["overdue"]),
        (7 * DAY - M, ["overdue"]),  # a missed scan is still caught up for a week
        (7 * DAY, []),  # then never again: forgotten tasks aren't re-checked every minute
    ],
)
async def test_reminder_windows(
    world: World, plan: Plan, db_session: AsyncSession, offset: timedelta, expected: list[str]
) -> None:
    await scan(db_session, DUE + offset)
    assert await kinds(world, world.member) == expected


async def test_full_lifecycle_sends_each_reminder_once(
    world: World, plan: Plan, db_session: AsyncSession
) -> None:
    # Scans every few minutes across two days: each kind still arrives exactly once.
    now = DUE - 30 * H
    while now <= DUE + 5 * H:
        await scan(db_session, now)
        now += 7 * M
    assert await kinds(world, world.member) == ["overdue", "due_2h", "due_24h"]


async def test_scan_twice_at_the_same_moment_adds_nothing(
    world: World, plan: Plan, db_session: AsyncSession
) -> None:
    assert (await scan(db_session, DUE - H))["due_2h"] == 1
    assert await scan(db_session, DUE - H) == {"due_24h": 0, "due_2h": 0, "overdue": 0}


async def test_missed_scans_catch_up(world: World, plan: Plan, db_session: AsyncSession) -> None:
    # Nothing ran for two days (e.g. the server slept). The first scan back sends overdue only:
    # the stale 24h/2h warnings would be noise by now.
    await scan(db_session, DUE + 48 * H)
    assert await kinds(world, world.member) == ["overdue"]


async def test_task_created_close_to_its_deadline_gets_only_the_2h_reminder(
    world: World, plan: Plan, db_session: AsyncSession
) -> None:
    counts = await scan(db_session, DUE - 90 * M)
    assert counts["due_24h"] == 0 and counts["due_2h"] == 1


# --- which tasks --------------------------------------------------------------------------------


async def test_done_tasks_get_no_reminders_until_reopened(
    world: World, plan: Plan, db_session: AsyncSession
) -> None:
    await patch_task(world, plan.member_task_id, status="done")
    assert await scan(db_session, DUE + H) == {"due_24h": 0, "due_2h": 0, "overdue": 0}

    await patch_task(world, plan.member_task_id, status="in_progress")
    assert (await scan(db_session, DUE + H))["overdue"] > 0


async def test_unassigned_tasks_get_no_reminders(
    world: World, plan: Plan, db_session: AsyncSession
) -> None:
    await patch_task(world, plan.member_task_id, assignee_id=None)
    assert await scan(db_session, DUE + H) == {"due_24h": 0, "due_2h": 0, "overdue": 0}


async def test_tasks_without_a_deadline_get_no_reminders(
    world: World, plan: Plan, db_session: AsyncSession
) -> None:
    await patch_task(world, plan.member_task_id, due_at=None)
    assert await scan(db_session, DUE + H) == {"due_24h": 0, "due_2h": 0, "overdue": 0}


async def test_moved_deadline_gets_fresh_reminders(
    world: World, plan: Plan, db_session: AsyncSession
) -> None:
    await scan(db_session, DUE - H)
    new_due = DUE + 24 * H
    await patch_task(world, plan.member_task_id, due_at=new_due.isoformat())
    await scan(db_session, new_due - H)
    assert await kinds(world, world.member) == ["due_2h", "due_2h"]


async def test_new_assignee_gets_reminders_too(
    world: World, plan: Plan, db_session: AsyncSession
) -> None:
    await scan(db_session, DUE - H)
    await patch_task(world, plan.member_task_id, assignee_id=world.planner.id)
    assert (await scan(db_session, DUE - H))["due_2h"] == 1
    assert await kinds(world, world.planner) == ["due_2h"]


# --- who is told --------------------------------------------------------------------------------


async def test_overdue_also_goes_to_planners_and_the_owner(
    world: World, plan: Plan, db_session: AsyncSession
) -> None:
    await scan(db_session, DUE - H)
    assert await kinds(world, world.planner) == []  # 24h/2h: assignee only

    assert (await scan(db_session, DUE + H))["overdue"] == 3  # member, planner, owner
    for who in (world.member, world.planner, world.owner):
        assert "overdue" in await kinds(world, who)
    for who in (world.pending, world.outsider):
        assert await kinds(world, who) == []


async def test_a_planner_assignee_gets_one_overdue_not_two(
    world: World, plan: Plan, db_session: AsyncSession
) -> None:
    await patch_task(world, plan.planner_task_id, due_at=DUE.isoformat())
    await scan(db_session, DUE + H)
    assert await kinds(world, world.planner) == ["overdue", "overdue"]  # one per task
    response = await world.client.get("/notifications", headers=world.planner.headers)
    assert sorted(n["task_id"] for n in response.json()) == sorted(
        [plan.member_task_id, plan.planner_task_id]
    )


async def test_dedupe_key_format(world: World, plan: Plan, db_session: AsyncSession) -> None:
    await scan(db_session, DUE - H)
    key = await db_session.scalar(select(Notification.dedupe_key))
    assert key == f"due_2h:{plan.member_task_id}:{world.member.id}:2027-02-14T09:30:00.000000Z"


async def test_scan_skips_while_another_scan_holds_the_lock(
    plan: Plan, db_session: AsyncSession, test_db_url: str
) -> None:
    other = create_engine(test_db_url, poolclass=NullPool)
    try:
        with other.connect() as conn:
            conn.execute(text("SELECT pg_advisory_lock(:id)"), {"id": SCAN_LOCK_ID})
            assert await run_scan(db_session, DUE + H) is None
            conn.execute(text("SELECT pg_advisory_unlock(:id)"), {"id": SCAN_LOCK_ID})
    finally:
        other.dispose()


# --- /internal/scan -----------------------------------------------------------------------------


async def test_internal_scan_needs_the_secret(world: World) -> None:
    c = world.client
    assert (await c.post("/internal/scan")).status_code == 401
    wrong = {"X-Internal-Secret": "nope"}
    assert (await c.post("/internal/scan", headers=wrong)).status_code == 401
    # A user's token is not enough either: this endpoint is for pg_cron only.
    assert (await c.post("/internal/scan", headers=world.owner.headers)).status_code == 401


async def test_internal_scan_runs_with_the_secret(world: World, plan: Plan) -> None:
    # A task that is overdue in real time (inside the 7-day catch-up window), so the endpoint's
    # real clock finds it.
    due = (datetime.now(UTC) - H).isoformat()
    response = await world.client.post(
        f"/events/{plan.event_id}/tasks",
        json={"title": "Late task", "assignee_id": world.member.id, "due_at": due},
        headers=world.planner.headers,
    )
    assert response.status_code == 201

    headers = {"X-Internal-Secret": get_settings().internal_secret}
    response = await world.client.post("/internal/scan", headers=headers)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["skipped"] is False and body["created"]["overdue"] == 3
    assert body["took_ms"] >= 0


# --- clean-up of old alerts ---------------------------------------------------------------------


async def made_at(db_session: AsyncSession, at: datetime, user_id: str | None = None) -> None:
    """Set when alerts were made (rows get the real clock; these tests run in 2027)."""
    await db_session.execute(
        text(
            "UPDATE notifications SET created_at = :at"
            " WHERE CAST(:user_id AS uuid) IS NULL OR user_id = CAST(:user_id AS uuid)"
        ),
        {"at": at, "user_id": user_id},
    )


async def count_for(db_session: AsyncSession, user_id: str) -> int:
    return await db_session.scalar(
        text("SELECT count(*) FROM notifications WHERE user_id = :user_id"), {"user_id": user_id}
    )


async def test_old_alerts_are_deleted_once_an_hour(
    world: World, plan: Plan, db_session: AsyncSession
) -> None:
    await scan(db_session, DUE)  # overdue: member (assignee), planner, owner
    await made_at(db_session, DUE)
    old = DUE - KEEP_ALERTS - DAY
    await made_at(db_session, old, world.member.id)

    # Scans after the task's windows have closed, so nothing is made again once deleted.
    later = DUE + 8 * DAY
    await scan(db_session, later)
    assert await count_for(db_session, world.member.id) == 0
    assert await count_for(db_session, world.planner.id) == 1  # recent: kept

    await made_at(db_session, old, world.planner.id)
    await scan(db_session, later + 59 * M)  # within the hour: no second clean-up
    assert await count_for(db_session, world.planner.id) == 1
    await scan(db_session, later + H)
    assert await count_for(db_session, world.planner.id) == 0
    assert await count_for(db_session, world.owner.id) == 1


async def test_clean_up_runs_on_the_first_scan_after_a_restart() -> None:
    assert OldAlerts.last_run is None  # reset per test by conftest
    assert OldAlerts.due(DUE)
