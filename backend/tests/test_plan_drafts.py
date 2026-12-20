"""Draft a plan with AI: the prompt's rules, who may ask, the job, and "Add to plan".

The worker here runs on the test's own (rolled-back) session, so the usual `world` and `plan`
fixtures work and nothing is left behind. The model is the fake one, answering with DRAFT.
"""

from contextlib import asynccontextmanager
from datetime import date

import pytest
from sqlalchemy import select

from app.ai.fake import FakeClient
from app.ai.generate import AIRunner
from app.ai.limits import Limits
from app.ai.plan_draft import (
    MAX_TASKS,
    PLAN_DRAFT,
    DraftFunction,
    DraftTask,
    ExistingFunction,
    PlanDraft,
    PlanDraftInput,
    check,
)
from app.config import get_settings
from app.models import ActivityLog, AIGeneration, Function, Job, JobError, JobStatus, Task
from app.services import plan_drafts
from app.worker import Worker
from tests.conftest import World, utc

ROOMY = Limits(per_minute=100, per_day=100, demo_per_day=100, user_per_hour=100)
TODAY = date(2027, 1, 10)  # the wedding (13-15 Feb 2027) is a month away

# Mehendi and the ceremony are new; the song list goes to the Sangeet that is already planned.
DRAFT = PlanDraft(
    functions=[
        DraftFunction(ref="f1", name="Mehendi", date="2027-02-13", start="11:00", end="15:00"),
        DraftFunction(
            ref="f2", name="Wedding ceremony", date="2027-02-15", start="19:00", end="01:00",
            venue="Main lawn",
        ),
    ],
    tasks=[
        DraftTask(
            title="Book the mehendi artists", function="f1", priority="high", est_minutes=60,
            due_date="2027-01-20", note="Good artists are booked early.",
        ),
        DraftTask(
            title="Confirm the rain-plan tent", priority="urgent", due_date="2027-02-10",
            due_time="12:00",
        ),
        DraftTask(title="Share the song list with the DJ", function="sangeet"),
        DraftTask(
            title="Set up the mandap", function="f2", due_date="2027-02-15", due_time="15:00"
        ),
    ],
)  # fmt: skip


@pytest.fixture(autouse=True)
def ai_on(monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "ai_provider", "fake")
    monkeypatch.setattr(plan_drafts, "today", lambda _tz: TODAY)


def shared(session):
    @asynccontextmanager
    async def sessions():
        yield session

    return sessions


async def run_jobs(db_session, *answers) -> None:
    """Run every queued job, the way the worker would, with the fake model's answers."""
    runner = AIRunner(FakeClient(answers or (DRAFT.model_dump_json(),)), shared(db_session), ROOMY)
    work = Worker(runner, shared(db_session))
    while await work.run_once():
        pass


def url(plan, suffix: str = "") -> str:
    return f"/events/{plan.event_id}/plan-drafts{suffix}"


ASK = {"description": "Punjabi wedding in Jaipur, 300 guests, outdoor lawns."}


async def ask(world: World, plan, who: str = "planner") -> str:
    response = await world.client.post(url(plan), json=ASK, headers=getattr(world, who).headers)
    assert response.status_code == 202, response.text
    return response.json()["job_id"]


async def ready_draft(world: World, plan, db_session) -> str:
    job_id = await ask(world, plan)
    await run_jobs(db_session)
    return job_id


KEEP_ALL = {
    "functions": [{"ref": "f1", "name": "Mehendi"}, {"ref": "f2", "name": "Wedding ceremony"}],
    "tasks": [{"index": i, "title": t.title} for i, t in enumerate(DRAFT.tasks)],
}


# --- the prompt's own rules ----------------------------------------------------------------------


def event(**changes) -> PlanDraftInput:
    values = {
        "event_name": "Wedding",
        "starts_on": date(2027, 2, 13),
        "ends_on": date(2027, 2, 15),
        "timezone": "Asia/Kolkata",
        "today": TODAY,
        "description": "A wedding.",
        "functions": [
            ExistingFunction(name="Sangeet", date=date(2027, 2, 14), start="18:00", end="23:00")
        ],
    }
    return PlanDraftInput(**values | changes)


def test_a_good_draft_passes_and_the_prompts_example_is_good() -> None:
    assert check(DRAFT, event()) == []
    assert check(PLAN_DRAFT.example_output, PLAN_DRAFT.example_input) == []


@pytest.mark.parametrize(
    ("function", "problem"),
    [
        ({"date": "2027-02-16"}, "outside the event (2027-02-13 to 2027-02-15)"),
        ({"date": "16/02/2027"}, "use YYYY-MM-DD"),
        ({"start": "7pm"}, "must be HH:MM"),
        ({"start": "11:00", "end": "11:00"}, "can't be the same time"),
        ({"name": " sangeet "}, "already in the plan"),
    ],
)
def test_a_new_function_must_fit_the_event(function, problem) -> None:
    bad = DRAFT.model_copy(
        update={"functions": [DRAFT.functions[0].model_copy(update=function), DRAFT.functions[1]]}
    )
    [message] = check(bad, event())
    assert message.startswith("functions[0]") and problem in message


@pytest.mark.parametrize(
    ("task", "problem"),
    [
        ({"function": "Haldi"}, "neither a new function's ref nor the name"),
        ({"due_date": "2027-02-16"}, "between today (2027-01-10) and the event's last day"),
        ({"due_date": "2027-01-09"}, "between today"),
        ({"due_date": None, "due_time": "10:00"}, "give due_date too"),
        ({"due_time": "25:00"}, "use HH:MM"),
        ({"est_minutes": 0}, "1 to 10080"),
        ({"title": "  "}, "1 to 200 characters"),
    ],
)
def test_a_task_must_fit_the_event(task, problem) -> None:
    bad = DRAFT.model_copy(update={"tasks": [DRAFT.tasks[0].model_copy(update=task)]})
    [message] = check(bad, event())
    assert message.startswith("tasks[0]") and problem in message


def test_a_draft_has_limits_and_no_repeats() -> None:
    one = DraftTask(title="Book the band")
    assert any("at most 60" in p for p in check(PlanDraft(functions=[], tasks=[one] * 61), event()))
    assert "appears twice" in check(PlanDraft(functions=[], tasks=[one, one]), event())[0]
    assert check(PlanDraft(functions=[], tasks=[]), event()) == ["tasks: give at least one task"]
    twice = [DRAFT.functions[0], DRAFT.functions[0]]
    problems = check(PlanDraft(functions=twice, tasks=[one]), event())
    assert any("own ref" in p for p in problems) and any("appears twice" in p for p in problems)
    assert MAX_TASKS == 60


@pytest.mark.parametrize(
    ("task", "due"),
    [
        # New functions: Mehendi (f1) starts 2027-02-13 11:00, the ceremony (f2) 2027-02-15 19:00;
        # the Sangeet, already planned, 2027-02-14 18:00. No time = 18:00.
        ({"function": "f2", "due_date": "2027-02-15", "due_time": "19:30"}, "2027-02-15 19:30"),
        ({"function": "f1", "due_date": "2027-02-13", "due_time": None}, "2027-02-13 18:00"),
        (
            {"function": "Sangeet", "due_date": "2027-02-14", "due_time": "18:01"},
            "2027-02-14 18:01",
        ),
    ],
)
def test_a_functions_task_is_due_by_its_start(task, due) -> None:
    bad = DRAFT.model_copy(update={"tasks": [DRAFT.tasks[0].model_copy(update=task)]})
    [message] = check(bad, event())
    assert message.startswith("tasks[0]") and f"due {due}, after its function starts" in message


def test_due_right_at_the_start_is_fine() -> None:
    task = {"function": "sangeet", "due_date": "2027-02-14", "due_time": None}  # 18:00 = its start
    good = DRAFT.model_copy(update={"tasks": [DRAFT.tasks[0].model_copy(update=task)]})
    assert check(good, event()) == []


@pytest.mark.parametrize(
    "words",
    ["Call the caterer on 98290 12345", "Mail ramesh.gupta@example.com", "Ring +91-98290-12345"],
)
def test_a_draft_carries_no_phone_numbers_or_emails(words) -> None:
    task = DRAFT.tasks[0].model_copy(update={"note": words})
    [message] = check(DRAFT.model_copy(update={"tasks": [task]}), event())
    assert message.startswith("tasks[0]") and "no phone numbers or email addresses" in message
    venue = DRAFT.functions[1].model_copy(update={"venue": words})
    bad = DRAFT.model_copy(update={"functions": [DRAFT.functions[0], venue]})
    assert any(m.startswith("functions[1]") and "no phone" in m for m in check(bad, event()))


def test_once_the_event_is_over_no_task_gets_a_due_date() -> None:
    [message] = check(
        PlanDraft(functions=[], tasks=[DRAFT.tasks[1]]), event(today=date(2027, 3, 1))
    )
    assert "the event is over" in message


# --- asking --------------------------------------------------------------------------------------


async def test_apps_can_ask_whether_ai_is_on(world: World, monkeypatch) -> None:
    c, h = world.client, world.member.headers
    assert (await c.get("/ai", headers=h)).json() == {"enabled": True}
    monkeypatch.setattr(get_settings(), "ai_provider", "off")
    assert (await c.get("/ai", headers=h)).json() == {"enabled": False}
    assert (await c.get("/ai")).status_code == 401


@pytest.mark.parametrize(
    ("who", "status"),
    [("owner", 202), ("planner", 202), ("member", 403), ("pending", 404), ("outsider", 404)],
)
async def test_only_planners_may_ask_for_a_draft(world: World, plan, who, status) -> None:
    response = await world.client.post(url(plan), json=ASK, headers=getattr(world, who).headers)
    assert response.status_code == status, response.text
    if status == 202:
        body = response.json()
        assert (body["status"], body["functions"], body["used"]) == ("queued", [], False)


async def test_a_draft_needs_a_real_description_and_ai_on(world: World, plan, monkeypatch) -> None:
    c, h = world.client, world.planner.headers
    assert (await c.post(url(plan), json={"description": "party"}, headers=h)).status_code == 422
    too_long = {"description": "x" * 1501}
    assert (await c.post(url(plan), json=too_long, headers=h)).status_code == 422
    monkeypatch.setattr(get_settings(), "ai_provider", "off")
    assert (await c.post(url(plan), json=ASK, headers=h)).status_code == 503


# --- the job and the draft -----------------------------------------------------------------------


async def test_the_draft_comes_back_in_utc_with_its_links(world: World, plan, db_session) -> None:
    job_id = await ready_draft(world, plan, db_session)
    response = await world.client.get(url(plan, f"/{job_id}"), headers=world.planner.headers)
    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["status"], body["description"], body["used"]) == (
        "done",
        ASK["description"],
        False,
    )

    mehendi, ceremony = body["functions"]
    assert (mehendi["ref"], utc(mehendi["start_at"]), utc(mehendi["end_at"])) == (
        "f1", utc("2027-02-13T05:30Z"), utc("2027-02-13T09:30Z")  # 11:00-15:00 in India
    )  # fmt: skip
    # 19:00 to 01:00: ends after midnight, on the next day
    assert (utc(ceremony["start_at"]), utc(ceremony["end_at"])) == (
        utc("2027-02-15T13:30Z"), utc("2027-02-15T19:30Z")
    )  # fmt: skip
    artists, tent, songs, mandap = body["tasks"]
    assert (artists["function_ref"], artists["function_name"]) == ("f1", "Mehendi")
    assert utc(artists["due_at"]) == utc("2027-01-20T12:30Z")  # no time given: 6 pm
    assert (artists["priority"], artists["est_minutes"]) == ("high", 60)
    assert (tent["function_ref"], tent["function_id"], tent["function_name"]) == (None, None, None)
    assert utc(tent["due_at"]) == utc("2027-02-10T06:30Z")
    assert (songs["function_id"], songs["function_name"], songs["due_at"]) == (
        plan.function_id, "Sangeet", None
    )  # fmt: skip
    assert (mandap["index"], mandap["function_ref"]) == (3, "f2")


async def test_the_model_sees_the_plan_but_no_people(world: World, plan, db_session) -> None:
    await ready_draft(world, plan, db_session)
    [call] = await db_session.scalars(select(AIGeneration))
    assert (call.prompt_name, call.outcome, str(call.team_id)) == (
        "plan_draft",
        "ok",
        world.team_id,
    )
    text = call.input_text
    assert "Rao-Mehta Wedding" in text and "Today is 2027-01-10" in text
    assert "- Sangeet: 2027-02-14 18:00-23:00, at Rambagh Palace lawns" in text
    assert "- [Sangeet] Set up Sangeet stage" in text and "- Book hotel block" in text
    for person in ("owner", "planner", "member"):
        user = getattr(world, person).user
        assert user.full_name not in text and user.email not in text


async def test_a_draft_is_only_for_the_planner_who_asked(world: World, plan, db_session) -> None:
    job_id = await ready_draft(world, plan, db_session)
    for who, status in (("owner", 404), ("member", 403), ("outsider", 404)):
        headers = getattr(world, who).headers
        response = await world.client.get(url(plan, f"/{job_id}"), headers=headers)
        assert response.status_code == status, (who, response.text)
        response = await world.client.post(
            url(plan, f"/{job_id}/apply"), json=KEEP_ALL, headers=headers
        )
        assert response.status_code == status, (who, response.text)
    # the same job under another event is not found either
    other = await world.client.post(
        world.team_url("/events"),
        json={
            "name": "Other",
            "timezone": "UTC",
            "starts_on": "2027-03-01",
            "ends_on": "2027-03-01",
        },
        headers=world.planner.headers,
    )
    wrong = f"/events/{other.json()['id']}/plan-drafts/{job_id}"
    assert (await world.client.get(wrong, headers=world.planner.headers)).status_code == 404


async def test_a_bad_answer_is_repaired_once(world: World, plan, db_session) -> None:
    outside = DRAFT.model_copy(
        update={"functions": [DRAFT.functions[0].model_copy(update={"date": "2027-03-01"})]}
    )
    await ask(world, plan)
    await run_jobs(db_session, outside.model_dump_json(), DRAFT.model_dump_json())
    calls = (await db_session.scalars(select(AIGeneration).order_by(AIGeneration.attempt))).all()
    assert [c.outcome for c in calls] == ["invalid_output", "ok"]
    # the model is told what was wrong, in words it can act on
    assert "functions[0].date: 2027-03-01 is outside the event" in calls[1].input_text


async def test_a_draft_that_stays_bad_fails(world: World, plan, db_session) -> None:
    job_id = await ask(world, plan)
    await run_jobs(db_session, "not json", "still not json")
    job = await db_session.get(Job, job_id)
    assert (job.status, job.error_code) == (JobStatus.FAILED, JobError.INVALID_OUTPUT)
    body = (await world.client.get(url(plan, f"/{job_id}"), headers=world.planner.headers)).json()
    assert (body["status"], body["error_code"], body["tasks"]) == ("failed", "invalid_output", [])


async def test_a_draft_for_a_deleted_event_is_gone(world: World, plan, db_session) -> None:
    job_id = await ask(world, plan)
    # The job keeps only the team, so it outlives the event; the handler must notice.
    response = await world.client.delete(f"/events/{plan.event_id}", headers=world.planner.headers)
    assert response.status_code == 204
    await run_jobs(db_session)
    job = await db_session.get(Job, job_id)
    assert (job.status, job.error_code) == (JobStatus.FAILED, JobError.GONE)
    assert await db_session.scalar(select(AIGeneration.id)) is None  # no model call was spent


# --- adding it to the plan -----------------------------------------------------------------------


async def test_adding_saves_what_was_kept_with_new_names(world: World, plan, db_session) -> None:
    job_id = await ready_draft(world, plan, db_session)
    keep = {
        "functions": [{"ref": "f1", "name": "Mehndi"}],  # renamed; the ceremony is dropped
        "tasks": [
            {"index": 0, "title": "Book two mehndi artists"},
            {"index": 1, "title": "Confirm the rain-plan tent"},
            {"index": 2, "title": "Share the song list with the DJ"},
        ],
    }
    response = await world.client.post(
        url(plan, f"/{job_id}/apply"), json=keep, headers=world.planner.headers
    )
    assert response.status_code == 201, response.text
    assert response.json() == {"functions_created": 1, "tasks_created": 3}

    tasks = (
        await world.client.get(f"/events/{plan.event_id}/tasks", headers=world.planner.headers)
    ).json()
    by_title = {t["title"]: t for t in tasks}
    [mehndi] = (await db_session.scalars(select(Function).where(Function.name == "Mehndi"))).all()
    artists = by_title["Book two mehndi artists"]
    assert artists["function_id"] == str(mehndi.id)
    assert (artists["priority"], artists["est_minutes"], artists["status"]) == ("high", 60, "todo")
    assert (artists["description"], artists["assignee_id"]) == (
        "Good artists are booked early.",
        None,
    )
    assert utc(artists["due_at"]) == utc("2027-01-20T12:30Z")
    assert by_title["Share the song list with the DJ"]["function_id"] == plan.function_id
    assert by_title["Confirm the rain-plan tent"]["function_id"] is None
    assert "Set up the mandap" not in by_title

    # the history says where it came from
    actions = (
        await db_session.scalars(
            select(ActivityLog)
            .where(ActivityLog.event_id == plan.event_id)
            .order_by(ActivityLog.created_at)
        )
    ).all()
    added = [a for a in actions if a.details.get("source") == "ai_draft"]
    assert [a.action for a in added] == ["function.created"] + ["task.created"] * 3
    assert all(a.details["job_id"] == job_id for a in added)
    summary = actions[-1]
    assert (summary.action, summary.details["functions"], summary.details["tasks"]) == (
        "plan.draft_added", 1, 3
    )  # fmt: skip
    assert summary.details["prompt_version"] == PLAN_DRAFT.version

    draft = (await world.client.get(url(plan, f"/{job_id}"), headers=world.planner.headers)).json()
    assert draft["used"] is True


async def test_a_draft_is_added_only_once(world: World, plan, db_session) -> None:
    job_id = await ready_draft(world, plan, db_session)
    apply = url(plan, f"/{job_id}/apply")
    h = world.planner.headers
    assert (await world.client.post(apply, json=KEEP_ALL, headers=h)).status_code == 201
    again = await world.client.post(apply, json=KEEP_ALL, headers=h)
    assert again.status_code == 409 and "already in the plan" in again.text
    count = await db_session.scalar(select(Task.id).where(Task.title == "Set up the mandap"))
    assert count is not None


async def test_a_draft_cant_be_added_before_it_is_ready(world: World, plan) -> None:
    job_id = await ask(world, plan)
    response = await world.client.post(
        url(plan, f"/{job_id}/apply"), json=KEEP_ALL, headers=world.planner.headers
    )
    assert response.status_code == 409 and "isn't ready" in response.text


@pytest.mark.parametrize(
    ("keep", "problem"),
    [
        ({"functions": [], "tasks": []}, "Keep at least one"),
        ({"tasks": [{"index": 3, "title": "Mandap"}]}, "function you didn't keep"),
        ({"tasks": [{"index": 9, "title": "Nope"}]}, "Unknown or repeated task"),
        ({"functions": [{"ref": "f9", "name": "Nope"}]}, "Unknown or repeated function"),
        (
            {"functions": [{"ref": "f1", "name": "A"}, {"ref": "f1", "name": "B"}]},
            "Unknown or repeated function",
        ),
    ],
)
async def test_what_to_keep_must_match_the_draft(world, plan, db_session, keep, problem) -> None:
    job_id = await ready_draft(world, plan, db_session)
    response = await world.client.post(
        url(plan, f"/{job_id}/apply"), json=keep, headers=world.planner.headers
    )
    assert response.status_code == 422 and problem in response.text, response.text
    job = await db_session.get(Job, job_id)
    assert job.used_at is None


async def test_nothing_is_added_if_the_event_moved(world: World, plan, db_session) -> None:
    job_id = await ready_draft(world, plan, db_session)
    h = world.planner.headers
    moved = {"starts_on": "2027-02-14", "ends_on": "2027-02-16"}  # Mehendi was on the 13th
    assert (
        await world.client.patch(f"/events/{plan.event_id}", json=moved, headers=h)
    ).status_code == 200
    response = await world.client.post(url(plan, f"/{job_id}/apply"), json=KEEP_ALL, headers=h)
    assert response.status_code == 409 and "dates changed" in response.text
    names = (await db_session.scalars(select(Function.name))).all()
    assert names == ["Sangeet"]
    assert (await db_session.get(Job, job_id)).used_at is None


async def test_a_task_for_a_deleted_function_becomes_event_wide(world, plan, db_session) -> None:
    job_id = await ready_draft(world, plan, db_session)
    h = world.planner.headers
    assert (
        await world.client.delete(f"/functions/{plan.function_id}", headers=h)
    ).status_code == 204
    keep = {"tasks": [{"index": 2, "title": "Share the song list with the DJ"}]}
    response = await world.client.post(url(plan, f"/{job_id}/apply"), json=keep, headers=h)
    assert response.status_code == 201, response.text
    task = await db_session.scalar(
        select(Task).where(Task.title == "Share the song list with the DJ")
    )
    assert task.function_id is None
