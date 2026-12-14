"""Phase 2: the at-risk rule, as Python and as SQL, and its use in the task API."""

import itertools
import uuid
from datetime import timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Task, TaskStatus
from app.risk import Risk, risk_condition, task_risk
from tests.conftest import Plan, World, utc

NOW = utc("2027-02-14T06:00:00Z")
M = timedelta(minutes=1)
H = timedelta(hours=1)


@pytest.mark.parametrize(
    ("status", "due_in", "est_minutes", "expected"),
    [
        ("todo", None, 60, None),  # no deadline: never at risk
        ("done", -H, 60, None),  # done: never at risk, even if late
        ("todo", -M, None, Risk.OVERDUE),
        ("in_progress", 0 * H, None, Risk.OVERDUE),  # at the deadline = overdue
        ("in_progress", 59 * M, 60, Risk.AT_RISK),  # less time left than the estimate
        ("in_progress", 60 * M, 60, None),  # exactly enough time: fine
        ("in_progress", H, None, None),  # started, no estimate: fine
        ("todo", 2 * H, None, Risk.AT_RISK),  # due within 2h and not started
        ("todo", 2 * H + M, None, None),
        ("todo", 2 * H + M, 30, None),
        ("blocked", H, None, None),  # blocked counts as started
        ("todo", 10 * H, 11 * 60, Risk.AT_RISK),  # far off but a long job
    ],
)
def test_task_risk(status, due_in, est_minutes, expected) -> None:
    due_at = None if due_in is None else NOW + due_in
    risk = task_risk(status=TaskStatus(status), due_at=due_at, est_minutes=est_minutes, now=NOW)
    assert risk == expected


async def test_sql_rule_matches_python_rule(
    world: World, plan: Plan, db_session: AsyncSession
) -> None:
    """Every combination of status, deadline and estimate: SQL and Python agree."""
    statuses = list(TaskStatus)
    due_ins = [None, -H, 0 * H, 30 * M, 2 * H, 2 * H + M, 5 * H]
    estimates = [None, 29, 30, 31, 300]
    tasks = [
        Task(
            event_id=uuid.UUID(plan.event_id),
            title="grid",
            status=status,
            due_at=None if due_in is None else NOW + due_in,
            est_minutes=est,
        )
        for status, due_in, est in itertools.product(statuses, due_ins, estimates)
    ]
    db_session.add_all(tasks)
    await db_session.flush()
    ids = [t.id for t in tasks]

    for risk in Risk:
        in_sql = set(
            await db_session.scalars(
                select(Task.id).where(Task.id.in_(ids), risk_condition(risk, NOW))
            )
        )
        in_python = {
            t.id
            for t in tasks
            if task_risk(status=t.status, due_at=t.due_at, est_minutes=t.est_minutes, now=NOW)
            == risk
        }
        assert in_sql == in_python, risk
        assert in_sql  # the grid really covers this case


async def test_task_responses_carry_risk_and_lists_filter_by_it(world: World, plan: Plan) -> None:
    c, planner = world.client, world.planner.headers
    late = await c.post(
        f"/events/{plan.event_id}/tasks",
        json={"title": "Print menus", "due_at": "2020-01-01T10:00"},
        headers=planner,
    )
    assert late.status_code == 201 and late.json()["risk"] == "overdue"

    sangeet = await c.get(f"/tasks/{plan.member_task_id}", headers=planner)
    assert sangeet.json()["risk"] is None  # due in 2027

    overdue = await c.get(f"/events/{plan.event_id}/tasks?risk=overdue", headers=planner)
    assert [t["title"] for t in overdue.json()] == ["Print menus"]
    at_risk = await c.get(f"/events/{plan.event_id}/tasks?risk=at_risk", headers=planner)
    assert at_risk.json() == []
    bad = await c.get(f"/events/{plan.event_id}/tasks?risk=soon", headers=planner)
    assert bad.status_code == 422


async def test_members_risk_filter_still_shows_only_their_tasks(world: World, plan: Plan) -> None:
    await world.client.post(
        f"/events/{plan.event_id}/tasks",
        json={"title": "Planner's late task", "due_at": "2020-01-01T10:00"},
        headers=world.planner.headers,
    )
    response = await world.client.get(
        f"/events/{plan.event_id}/tasks?risk=overdue", headers=world.member.headers
    )
    assert response.json() == []
