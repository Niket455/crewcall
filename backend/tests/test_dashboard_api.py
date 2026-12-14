"""Phase 3 slice 6: the planner dashboard (GET /teams/{id}/dashboard).

The service takes `now`, so the count tests call it at fixed moments around the `plan` fixture
(Rao-Mehta Wedding, 13-15 Feb 2027, Asia/Kolkata = UTC+05:30).
"""

import uuid
from datetime import datetime

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.dashboard import ATTENTION_LIMIT, team_dashboard
from tests.conftest import Plan, World, utc

# 12:30 pm in Jaipur on the Sangeet day. The plan's member task (due 15:00 local = 09:30Z,
# 180 min estimate) has 2.5 h left, less than its estimate: at risk.
NOW = utc("2027-02-14T07:00:00Z")


async def add_task(world: World, plan: Plan, **fields) -> str:
    response = await world.client.post(
        f"/events/{plan.event_id}/tasks", json=fields, headers=world.planner.headers
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def set_status(world: World, task_id: str, status: str) -> None:
    response = await world.client.patch(
        f"/tasks/{task_id}", json={"status": status}, headers=world.planner.headers
    )
    assert response.status_code == 200, response.text


async def dashboard(db_session: AsyncSession, world: World, now: datetime):
    return await team_dashboard(db_session, world.planner.user, uuid.UUID(world.team_id), now)


# --- permissions --------------------------------------------------------------------------------


@pytest.mark.parametrize(("who", "expected"), [("owner", 200), ("planner", 200)])
async def test_planners_and_owner_get_the_dashboard(
    world: World, plan: Plan, who: str, expected: int
):
    response = await world.client.get(
        world.team_url("/dashboard"), headers=getattr(world, who).headers
    )
    assert response.status_code == expected, response.text
    body = response.json()
    assert [e["event_id"] for e in body["events"]] == [plan.event_id]
    assert body["events"][0]["total"] == 2


async def test_member_gets_403(world: World, plan: Plan):
    response = await world.client.get(world.team_url("/dashboard"), headers=world.member.headers)
    assert response.status_code == 403


@pytest.mark.parametrize("who", ["pending", "outsider"])
async def test_non_members_get_404(world: World, plan: Plan, who: str):
    response = await world.client.get(
        world.team_url("/dashboard"), headers=getattr(world, who).headers
    )
    assert response.status_code == 404


async def test_unknown_team_is_404(world: World):
    response = await world.client.get(
        f"/teams/{uuid.uuid4()}/dashboard", headers=world.owner.headers
    )
    assert response.status_code == 404


async def test_needs_login(world: World):
    response = await world.client.get(world.team_url("/dashboard"))
    assert response.status_code == 401


# --- counts and the list ------------------------------------------------------------------------


async def test_team_without_events(world: World, db_session: AsyncSession):
    result = await dashboard(db_session, world, NOW)
    assert result.events == []
    assert result.needs_attention == []
    assert result.needs_attention_total == 0


async def test_counts_progress_and_needs_attention(
    world: World, plan: Plan, db_session: AsyncSession
):
    # Stuck AND late (due yesterday morning), under the Sangeet.
    stuck_late = await add_task(
        world,
        plan,
        title="Confirm flower van",
        function_id=plan.function_id,
        assignee_id=world.member.id,
        due_at="2027-02-13T10:00",
    )
    await set_status(world, stuck_late, "blocked")
    # Done, under the Sangeet: counts toward progress, never on the list.
    done = await add_task(
        world,
        plan,
        title="Order marigolds",
        function_id=plan.function_id,
        due_at="2027-02-13T09:00",
    )
    await set_status(world, done, "done")
    # Not given out and late (due 12:00 today), event-wide.
    unassigned_late = await add_task(
        world, plan, title="Pay tent deposit", due_at="2027-02-14T12:00"
    )
    # Not given out, due tomorrow morning: inside the 48 h window, so listed.
    unassigned_soon = await add_task(
        world, plan, title="Pack return gifts", due_at="2027-02-15T10:00"
    )
    # Not given out, no due time: counted, not listed.
    await add_task(world, plan, title="Find a backup DJ")

    result = await dashboard(db_session, world, NOW)

    [event] = result.events
    assert str(event.event_id) == plan.event_id
    # plan's 2 tasks + 5 here
    assert (event.total, event.done) == (7, 1)
    assert (event.late, event.at_risk, event.stuck, event.not_given_out) == (2, 1, 1, 3)

    [sangeet, whole_event] = event.functions
    assert (str(sangeet.function_id), sangeet.name) == (plan.function_id, "Sangeet")
    assert (sangeet.total, sangeet.done) == (3, 1)  # member task, stuck_late, done
    assert (whole_event.function_id, whole_event.name) == (None, None)
    assert (whole_event.total, whole_event.done) == (4, 0)

    listed = [(str(t.id), t.reason.value) for t in result.needs_attention]
    assert listed == [
        (stuck_late, "late"),  # late wins over stuck; listed once; soonest due first
        (unassigned_late, "late"),
        (plan.member_task_id, "at_risk"),
        (unassigned_soon, "not_given_out"),
    ]
    assert result.needs_attention_total == 4
    first = result.needs_attention[0]
    assert (first.event_name, first.event_timezone) == ("Rao-Mehta Wedding", "Asia/Kolkata")
    assert first.function_name == "Sangeet"
    assert result.needs_attention[1].function_name is None


async def test_stuck_without_deadline_is_listed_as_stuck(
    world: World, plan: Plan, db_session: AsyncSession
):
    await set_status(world, plan.planner_task_id, "blocked")  # no due time at all
    result = await dashboard(db_session, world, utc("2027-01-01T00:00:00Z"))
    assert [(str(t.id), t.reason.value) for t in result.needs_attention] == [
        (plan.planner_task_id, "stuck")
    ]


async def test_function_without_tasks_shows_and_deleted_function_moves_to_event(
    world: World, plan: Plan, db_session: AsyncSession
):
    haldi = await world.client.post(
        f"/events/{plan.event_id}/functions",
        json={"name": "Haldi", "start_at": "2027-02-13T09:00", "end_at": "2027-02-13T12:00"},
        headers=world.planner.headers,
    )
    assert haldi.status_code == 201, haldi.text

    [event] = (await dashboard(db_session, world, NOW)).events
    assert [(f.name, f.total) for f in event.functions] == [
        ("Haldi", 0),  # earlier start comes first
        ("Sangeet", 1),
        (None, 1),
    ]

    response = await world.client.delete(
        f"/functions/{plan.function_id}", headers=world.planner.headers
    )
    assert response.status_code == 204
    [event] = (await dashboard(db_session, world, NOW)).events
    assert [(f.name, f.total) for f in event.functions] == [("Haldi", 0), (None, 2)]


async def test_list_is_capped_but_total_counts_everything(
    world: World, plan: Plan, db_session: AsyncSession
):
    for i in range(ATTENTION_LIMIT + 2):
        await add_task(world, plan, title=f"Late {i}", due_at="2027-02-14T08:00")
    result = await dashboard(db_session, world, NOW)
    assert len(result.needs_attention) == ATTENTION_LIMIT
    # 22 late + the plan's at-risk member task
    assert result.needs_attention_total == ATTENTION_LIMIT + 3
    assert result.events[0].late == ATTENTION_LIMIT + 2


@pytest.mark.parametrize(
    ("now", "shown"),
    [
        (utc("2027-02-15T18:29:00Z"), True),  # 23:59 on 15 Feb in Jaipur: last day still on
        (utc("2027-02-15T18:30:00Z"), False),  # midnight in Jaipur: the wedding is over
    ],
)
async def test_finished_events_drop_off_in_the_events_timezone(
    world: World, plan: Plan, db_session: AsyncSession, now: datetime, shown: bool
):
    result = await dashboard(db_session, world, now)
    assert bool(result.events) is shown
    if not shown:
        assert result.needs_attention == []
