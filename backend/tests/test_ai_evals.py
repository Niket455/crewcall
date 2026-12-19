"""Replaying the eval cases' recorded Gemini answers through today's code (docs/ai.md, "Evals").

For every case with a recording: the answer must still be valid, score no worse than when it was
recorded, and save through "Add to plan" with the right local times. Cases without a recording are
skipped (record them with `python scripts/ai_eval.py --record`). The same steps also run on the
prompt's own example, so they are tested before any recording exists.
"""

import re
from datetime import date, timedelta
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import func, select

from app.ai.plan_draft import PLAN_DRAFT, PlanDraft, PlanDraftInput
from app.models import Job, JobStatus, Task
from evals.plan_draft import SCORERS, load_cases, score_all
from tests.conftest import World, utc

CASES = load_cases()
RECORDED = [c for c in CASES if c.recording is not None]


def test_the_cases_are_well_formed() -> None:
    assert len(CASES) >= 8
    assert len({c.name for c in CASES}) == len(CASES)
    for case in CASES:
        data = case.resolve(date(2027, 1, 1))
        assert data.starts_on >= data.today, case.name
        for rule in [*case.expect.include, *case.expect.exclude]:
            re.compile(rule.pattern)
        low, high = case.expect.tasks
        assert 1 <= low <= high <= 60, case.name
        for f in data.functions:  # existing functions are on the event's days
            assert data.starts_on <= f.date <= data.ends_on, case.name


@pytest.mark.parametrize("case", RECORDED, ids=lambda c: c.name)
def test_a_recording_is_still_valid_and_scores_no_worse(case) -> None:
    rec = case.recording
    scores = score_all(rec.output, rec.input, case.expect, rec.attempts)
    assert scores["valid"].passed, scores["valid"].detail
    worse = [n for n in SCORERS if rec.scores.get(n) and not scores[n].passed]
    assert not worse, {n: scores[n].detail for n in worse}


@pytest.mark.parametrize("case", RECORDED, ids=lambda c: c.name)
async def test_a_recording_is_added_to_the_plan(case, world: World, db_session) -> None:
    await add_everything(world, db_session, case.recording.input, case.recording.output)


async def test_the_prompts_example_is_added_to_the_plan(world: World, db_session) -> None:
    """The replay steps, before any recording exists."""
    await add_everything(world, db_session, PLAN_DRAFT.example_input, PLAN_DRAFT.example_output)


async def add_everything(world: World, db_session, data: PlanDraftInput, draft: PlanDraft) -> None:
    """Make the recorded event, store the answer as a finished draft, and keep all of it."""
    c, h = world.client, world.planner.headers
    event = await c.post(
        world.team_url("/events"),
        json={
            "name": data.event_name,
            "timezone": data.timezone,
            "starts_on": str(data.starts_on),
            "ends_on": str(data.ends_on),
        },
        headers=h,
    )
    assert event.status_code == 201, event.text
    event_id = event.json()["id"]
    existing: dict[str, str] = {}
    for f in data.functions:
        end_day = f.date + timedelta(days=1) if f.end <= f.start else f.date
        body = {
            "name": f.name,
            "venue": f.venue,
            "start_at": f"{f.date}T{f.start}",
            "end_at": f"{end_day}T{f.end}",
        }
        response = await c.post(f"/events/{event_id}/functions", json=body, headers=h)
        assert response.status_code == 201, response.text
        existing[f.name] = response.json()["id"]
    for t in data.tasks:
        body = {"title": t.title, "function_id": existing.get(t.function or "")}
        response = await c.post(f"/events/{event_id}/tasks", json=body, headers=h)
        assert response.status_code == 201, response.text

    job = Job(
        kind="plan_draft",
        status=JobStatus.DONE,
        user_id=world.planner.user.id,
        team_id=world.team_id,
        payload={"event_id": event_id, "description": data.description},
        result={
            "draft": draft.model_dump(mode="json"),
            "existing_functions": existing,
            "prompt_version": PLAN_DRAFT.version,
        },
        attempts=1,
    )
    db_session.add(job)
    await db_session.flush()
    url = f"/events/{event_id}/plan-drafts/{job.id}"

    shown = (await c.get(url, headers=h)).json()
    assert shown["status"] == "done"
    tz = ZoneInfo(data.timezone)
    for f, out in zip(draft.functions, shown["functions"], strict=True):
        start = utc(out["start_at"]).astimezone(tz)
        assert (str(start.date()), start.strftime("%H:%M")) == (f.date, f.start), f.name

    keep = {
        "functions": [{"ref": f.ref, "name": f.name} for f in draft.functions],
        "tasks": [{"index": i, "title": t.title} for i, t in enumerate(draft.tasks)],
    }
    response = await c.post(f"{url}/apply", json=keep, headers=h)
    assert response.status_code == 201, response.text
    assert response.json() == {
        "functions_created": len(draft.functions),
        "tasks_created": len(draft.tasks),
    }
    count = await db_session.scalar(
        select(func.count()).select_from(Task).where(Task.event_id == event_id)
    )
    assert count == len(data.tasks) + len(draft.tasks)
