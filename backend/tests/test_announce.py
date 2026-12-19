"""Who hears about each change, one test per rule. The rules are in app/services/announce.py.

These tests roll back, so Postgres never delivers their NOTIFYs. The `heard` fixture records the
payloads instead and works out the recipients with the listener's own function, as if everybody
were connected. Real delivery is covered by test_ws.py.
"""

import ast
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from app.config import get_settings
from app.realtime import publish as publish_module
from app.realtime.listener import find_recipients
from app.realtime.messages import Signal
from app.services import jobs, plan_drafts
from app.services.scan import run_scan

SERVICES = Path(__file__).resolve().parents[1] / "app" / "services"


class Heard:
    def __init__(self, session, world) -> None:
        self._session = session
        self._names = {
            getattr(world, name).user.id: name
            for name in ("owner", "planner", "member", "pending", "outsider")
        }
        self.payloads: list[str] = []
        self.changes: list[dict] = []  # what the clients got, from the last call

    async def __call__(self) -> list[tuple[str, set[str]]]:
        """(topic, who heard it) for each change since the last call."""
        signals = [Signal.model_validate_json(payload) for payload in self.payloads]
        self.payloads.clear()
        self.changes = [s.change.model_dump(mode="json", exclude_none=True) for s in signals]
        result = []
        for signal in signals:
            people = await find_recipients(self._session, signal, set(self._names))
            result.append((signal.change.topic.value, {self._names[person] for person in people}))
        return result


@pytest.fixture
async def heard(world, db_session, monkeypatch) -> Heard:
    recorder = Heard(db_session, world)

    async def record(_session, payload: str) -> None:
        recorder.payloads.append(payload)

    monkeypatch.setattr(publish_module, "_notify", record)
    return recorder


@pytest.fixture
async def planned(plan, heard):
    """The sample plan, with the changes it took to build it forgotten."""
    await heard()
    return plan


PLANNERS = {"owner", "planner"}
TEAM = PLANNERS | {"member"}


async def ok(request, status: int = 200):
    response = await request
    assert response.status_code == status, response.text
    return response


def members_task(plan) -> str:
    return f"/tasks/{plan.member_task_id}"


def planners_task(plan) -> str:
    return f"/tasks/{plan.planner_task_id}"


# --- tasks --------------------------------------------------------------------------------------


async def test_a_task_is_heard_by_planners_and_its_assignee(world, planned, heard) -> None:
    body = {"status": "in_progress"}
    await ok(world.client.patch(members_task(planned), json=body, headers=world.member.headers))
    assert await heard() == [("task", TEAM)]
    assert heard.changes == [
        {
            "type": "change",
            "topic": "task",
            "team_id": world.team_id,
            "event_id": planned.event_id,
            "task_id": planned.member_task_id,
        }
    ]


async def test_a_member_never_hears_about_someone_elses_task(world, planned, heard) -> None:
    c, h = world.client, world.planner.headers
    await ok(c.patch(planners_task(planned), json={"title": "Book rooms"}, headers=h))
    await ok(c.post(f"{planners_task(planned)}/comments", json={"body": "Done?"}, headers=h), 201)
    await ok(c.post(f"/events/{planned.event_id}/tasks", json={"title": "New"}, headers=h), 201)
    await ok(c.delete(planners_task(planned), headers=h), 204)
    assert await heard() == [(topic, PLANNERS) for topic in ("task", "comment", "task", "task")]


async def test_reassigning_tells_the_old_and_the_new_assignee(world, planned, heard) -> None:
    c, h = world.client, world.planner.headers
    await ok(c.post(world.member_url("pending", "/approve"), headers=h))
    await heard()
    body = {"assignee_id": world.pending.id}
    await ok(c.patch(members_task(planned), json=body, headers=h))
    assert await heard() == [("task", TEAM | {"pending"})]
    # From now on it is no longer the first member's business.
    await ok(c.patch(members_task(planned), json={"title": "Stage"}, headers=h))
    assert await heard() == [("task", PLANNERS | {"pending"})]


async def test_unassigning_tells_the_person_who_had_it(world, planned, heard) -> None:
    body = {"assignee_id": None}
    await ok(world.client.patch(members_task(planned), json=body, headers=world.planner.headers))
    assert await heard() == [("task", TEAM)]


async def test_creating_and_deleting_tell_the_assignee(world, planned, heard) -> None:
    c, h = world.client, world.planner.headers
    body = {"title": "Hang lights", "assignee_id": world.member.id}
    await ok(c.post(f"/events/{planned.event_id}/tasks", json=body, headers=h), 201)
    await ok(c.delete(members_task(planned), headers=h), 204)
    assert await heard() == [("task", TEAM), ("task", TEAM)]


async def test_saving_without_a_change_is_silent(world, planned, heard) -> None:
    c, h = world.client, world.owner.headers
    await ok(c.patch(members_task(planned), json={"status": "todo"}, headers=h))
    await ok(c.patch(f"/functions/{planned.function_id}", json={"name": "Sangeet"}, headers=h))
    await ok(c.patch(world.member_url("planner"), json={"role": "planner"}, headers=h))
    await ok(c.patch(f"/workspaces/{world.workspace_id}", json={"name": "Rao Weddings"}, headers=h))
    await ok(c.post("/notifications/read-all", headers=h))
    assert await heard() == []


async def test_a_refused_change_is_silent(world, planned, heard) -> None:
    body = {"title": "Mine now"}
    await ok(
        world.client.patch(members_task(planned), json=body, headers=world.member.headers), 403
    )
    assert await heard() == []


# --- comments -----------------------------------------------------------------------------------


async def test_comments_are_heard_by_whoever_sees_the_task(world, planned, heard) -> None:
    c, h = world.client, world.member.headers
    added = await ok(
        c.post(f"{members_task(planned)}/comments", json={"body": "On it"}, headers=h), 201
    )
    comment = f"/comments/{added.json()['id']}"
    await ok(c.patch(comment, json={"body": "Almost there"}, headers=h))
    await ok(c.delete(comment, headers=h), 204)
    assert await heard() == [("comment", TEAM)] * 3
    assert {change["task_id"] for change in heard.changes} == {planned.member_task_id}


# --- events and functions -----------------------------------------------------------------------


async def test_events_and_functions_are_heard_by_the_whole_team(world, planned, heard) -> None:
    c, h = world.client, world.planner.headers
    event = f"/events/{planned.event_id}"
    function = f"/functions/{planned.function_id}"
    times = {"start_at": "2027-02-13T10:00", "end_at": "2027-02-13T12:00"}
    await ok(c.patch(event, json={"name": "The Big Wedding"}, headers=h))
    await ok(c.post(f"{event}/functions", json={"name": "Haldi", **times}, headers=h), 201)
    await ok(c.patch(function, json={"venue": "Indoors"}, headers=h))
    await ok(c.delete(function, headers=h), 204)
    await ok(c.delete(event, headers=h), 204)
    assert await heard() == [("event", TEAM)] * 5
    assert {change["event_id"] for change in heard.changes} == {planned.event_id}


async def test_a_new_event_is_heard_by_the_whole_team(world, heard) -> None:
    body = {"name": "Dinner", "timezone": "UTC", "starts_on": "2027-03-01", "ends_on": "2027-03-01"}
    await heard()
    await ok(
        world.client.post(world.team_url("/events"), json=body, headers=world.owner.headers), 201
    )
    assert await heard() == [("event", TEAM)]


# --- teams --------------------------------------------------------------------------------------


async def test_join_requests_are_heard_by_planners_and_the_person_asking(world, heard) -> None:
    c = world.client
    code = {"join_code": world.join_code}
    joined = await ok(c.post("/teams/join", json=code, headers=world.outsider.headers), 201)
    assert await heard() == [("team", PLANNERS | {"outsider"})]
    # cancelled by the person
    mine = world.team_url(f"/members/{joined.json()['membership_id']}")
    await ok(c.delete(mine, headers=world.outsider.headers), 204)
    # declined by a planner
    await ok(c.delete(world.member_url("pending"), headers=world.planner.headers), 204)
    assert await heard() == [("team", PLANNERS | {"outsider"}), ("team", PLANNERS | {"pending"})]


async def test_approvals_and_role_changes_are_heard_by_the_whole_team(world, heard) -> None:
    c, h = world.client, world.owner.headers
    await ok(c.post(world.member_url("pending", "/approve"), headers=h))
    await ok(c.patch(world.member_url("member"), json={"role": "planner"}, headers=h))
    assert await heard() == [("team", TEAM | {"pending"})] * 2


async def test_a_removed_member_hears_it_and_planners_see_the_freed_tasks(
    world, planned, heard
) -> None:
    await ok(world.client.delete(world.member_url("member"), headers=world.owner.headers), 204)
    assert await heard() == [("team", TEAM), ("task", PLANNERS)]
    # "Some of this team's tasks": no single event or task to point at.
    assert heard.changes[1] == {"type": "change", "topic": "task", "team_id": world.team_id}


async def test_leaving_without_tasks_is_only_a_team_change(world, heard) -> None:
    await ok(world.client.delete(world.member_url("member"), headers=world.member.headers), 204)
    assert await heard() == [("team", TEAM)]


async def test_a_new_join_code_is_heard_by_planners_only(world, heard) -> None:
    await ok(world.client.post(world.team_url("/join-code"), headers=world.planner.headers))
    assert await heard() == [("team", PLANNERS)]


async def test_renaming_a_team_is_heard_by_the_whole_team(world, heard) -> None:
    body = {"name": "Decor and Lights"}
    await ok(world.client.patch(world.team_url(), json=body, headers=world.owner.headers))
    assert await heard() == [("team", TEAM)]


async def test_deleting_a_team_is_also_heard_by_people_waiting_to_join(world, heard) -> None:
    await ok(world.client.delete(world.team_url(), headers=world.owner.headers), 204)
    assert await heard() == [("team", TEAM | {"pending"})]


async def test_workspace_changes_are_heard_by_everyone_on_its_teams(world, heard) -> None:
    c, h = world.client, world.owner.headers
    workspace = f"/workspaces/{world.workspace_id}"
    await ok(c.patch(workspace, json={"name": "Rao & Co"}, headers=h))
    await ok(c.delete(workspace, headers=h), 204)
    assert await heard() == [("team", TEAM | {"pending"})] * 2


async def test_a_new_workspace_and_its_first_team_are_heard_by_the_owner(world, heard) -> None:
    c, h = world.client, world.outsider.headers
    created = await ok(c.post("/workspaces", json={"name": "Solo"}, headers=h), 201)
    teams = f"/workspaces/{created.json()['id']}/teams"
    await ok(c.post(teams, json={"name": "Crew"}, headers=h), 201)
    assert await heard() == [("team", {"outsider"})] * 2


# --- notifications ------------------------------------------------------------------------------


async def test_the_scan_tells_exactly_the_people_it_reminded(
    world, planned, heard, db_session
) -> None:
    task = await ok(world.client.get(members_task(planned), headers=world.owner.headers))
    due = datetime.fromisoformat(task.json()["due_at"])

    await run_scan(db_session, due - timedelta(hours=5))
    assert await heard() == [("notification", {"member"})]
    await run_scan(db_session, due - timedelta(hours=5))  # nothing new, nobody disturbed
    assert await heard() == []
    await run_scan(db_session, due + timedelta(minutes=1))
    assert await heard() == [("notification", TEAM)]


async def test_reading_alerts_is_heard_by_that_person_only(
    world, planned, heard, db_session
) -> None:
    c, h = world.client, world.planner.headers
    await run_scan(db_session, datetime(2027, 2, 14, 12, tzinfo=UTC))  # the member's task is late
    await heard()
    alert = (await ok(c.get("/notifications", headers=h))).json()[0]["id"]
    await ok(c.post(f"/notifications/{alert}/read", headers=h))
    await ok(c.post(f"/notifications/{alert}/read", headers=h))  # already read: silent
    assert await heard() == [("notification", {"planner"})]
    await ok(c.post("/notifications/read-all", headers=world.member.headers))
    assert await heard() == [("notification", {"member"})]


# --- jobs ---------------------------------------------------------------------------------------


async def test_a_job_is_heard_only_by_the_person_who_asked(
    world, heard, db_session, monkeypatch
) -> None:
    async def nothing(job, ctx):
        return {}

    monkeypatch.setattr(get_settings(), "ai_provider", "fake")
    monkeypatch.setitem(jobs.HANDLERS, "nothing", nothing)
    await heard()
    job = await jobs.enqueue(db_session, world.member.user, kind="nothing", payload={})
    assert await heard() == [("job", {"member"})]
    assert await jobs.claim_next(db_session) is not None  # started: still only them
    assert await jobs.finish(db_session, job.id, 1, {}) is True
    assert await heard() == [("job", {"member"}), ("job", {"member"})]


async def test_adding_an_ai_draft_is_one_event_and_one_task_change(
    world, plan, heard, db_session, monkeypatch
) -> None:
    """Many new functions and tasks, two messages. New tasks are unassigned: planners only."""
    from tests.test_plan_drafts import KEEP_ALL, ready_draft

    monkeypatch.setattr(get_settings(), "ai_provider", "fake")
    monkeypatch.setattr(plan_drafts, "today", lambda _tz: date(2027, 1, 10))
    job_id = await ready_draft(world, plan, db_session)
    await heard()
    response = await world.client.post(
        f"/events/{plan.event_id}/plan-drafts/{job_id}/apply",
        json=KEEP_ALL,
        headers=world.planner.headers,
    )
    assert response.status_code == 201, response.text
    assert await heard() == [("event", TEAM), ("task", PLANNERS), ("job", {"planner"})]


# --- nothing forgotten --------------------------------------------------------------------------


def test_every_service_that_commits_announces_its_change() -> None:
    """Guards future writes: without an announcement the change only shows up on the next poll."""
    silent_on_purpose = {"auth.py"}  # accounts and sessions: nobody else's screen shows them
    forgotten = []
    for path in SERVICES.glob("*.py"):
        if path.name in silent_on_purpose:
            continue
        source = path.read_text(encoding="utf-8")
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, ast.AsyncFunctionDef):
                body = ast.get_source_segment(source, node)
                if "session.commit()" in body and "announce." not in body:
                    forgotten.append(f"{path.name}: {node.name}")
    assert forgotten == []
