"""Draft a plan with AI: ask for a draft, follow it, add what the planner kept (docs/ai.md).

Rules:
- Planners only, like every change to a plan. A draft belongs to the planner who asked; anyone
  else gets 404.
- The model's answer is stored in the job and never applied by itself. "Add to plan" takes only
  the selection and new names from the client; times, priorities and links come from the stored
  draft, which passed the prompt's checks.
- Adding is all or nothing, once per draft, through the same code as the normal create
  endpoints, so the activity log and live updates work as usual.
"""

import uuid
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.plan_draft import (
    MAX_EXISTING_TASKS,
    PLAN_DRAFT,
    DraftFunction,
    DraftTask,
    ExistingFunction,
    ExistingTask,
    PlanDraft,
    PlanDraftInput,
    parse_date,
    parse_time,
)
from app.errors import ConflictError, InvalidInputError, NotFoundError
from app.models import Event, Function, Job, JobStatus, Task, TaskPriority, User
from app.schemas.ai import (
    ApplyDraft,
    DraftApplied,
    DraftFunctionOut,
    DraftTaskOut,
    PlanDraftOut,
)
from app.services import activity, announce, jobs
from app.services.access import get_event_access
from app.services.events import add_function
from app.services.tasks import add_task

KIND = "plan_draft"
# A due date without a time: the end of a working day, so the reminders still come in daytime.
DEFAULT_DUE_TIME = time(18, 0)


# --- asking and reading --------------------------------------------------------------------------


async def request_draft(
    session: AsyncSession, user: User, event_id: uuid.UUID, description: str
) -> PlanDraftOut:
    access = await get_event_access(session, event_id, user, planner=True)
    job = await jobs.enqueue(
        session,
        user,
        kind=KIND,
        payload={"event_id": str(event_id), "description": description},
        team_id=access.team_id,
    )
    return _view(job, access.event, set())


async def get_draft(
    session: AsyncSession, user: User, event_id: uuid.UUID, job_id: uuid.UUID
) -> PlanDraftOut:
    access = await get_event_access(session, event_id, user, planner=True)
    job = await _own_job(session, user, event_id, job_id)
    return _view(job, access.event, await _function_ids(session, event_id))


async def _own_job(
    session: AsyncSession, user: User, event_id: uuid.UUID, job_id: uuid.UUID, *, lock: bool = False
) -> Job:
    query = select(Job).where(Job.id == job_id)
    if lock:  # two taps on "Add to plan" must not add it twice
        query = query.with_for_update()
    job = (await session.scalars(query)).one_or_none()
    if (
        job is None
        or job.user_id != user.id
        or job.kind != KIND
        or job.payload.get("event_id") != str(event_id)
    ):
        raise NotFoundError("Draft not found")
    return job


async def _function_ids(session: AsyncSession, event_id: uuid.UUID) -> set[str]:
    ids = await session.scalars(select(Function.id).where(Function.event_id == event_id))
    return {str(i) for i in ids}


def _view(job: Job, event: Event, function_ids: set[str]) -> PlanDraftOut:
    out = PlanDraftOut(
        job_id=job.id,
        event_id=event.id,
        description=job.payload.get("description", ""),
        status=job.status,
        error_code=job.error_code,
        retry_at=job.retry_at,
        used=job.used_at is not None,
        created_at=job.created_at,
        functions=[],
        tasks=[],
    )
    if job.status != JobStatus.DONE or not job.result:
        return out
    draft = PlanDraft.model_validate(job.result["draft"])
    existing: dict[str, str] = job.result.get("existing_functions", {})
    tz = ZoneInfo(event.timezone)
    names = {f.ref: f.name for f in draft.functions}
    for f in draft.functions:
        start_at, end_at = _span(f, tz)
        out.functions.append(
            DraftFunctionOut(
                ref=f.ref, name=f.name, venue=f.venue, start_at=start_at, end_at=end_at
            )
        )
    for i, t in enumerate(draft.tasks):
        ref, function_id, name = _link(t, names, existing, function_ids)
        out.tasks.append(
            DraftTaskOut(
                index=i,
                title=t.title,
                function_ref=ref,
                function_id=function_id,
                function_name=name,
                priority=TaskPriority(t.priority),
                est_minutes=t.est_minutes,
                due_at=_due(t, tz),
                note=t.note,
            )
        )
    return out


# --- the job -------------------------------------------------------------------------------------


@jobs.handles(KIND)
async def run(job: Job, ctx: jobs.JobContext) -> dict[str, Any]:
    """Snapshot the event in one short session, then ask the model (with no session held)."""
    async with ctx.ai.sessions() as session:
        event = await session.get(Event, uuid.UUID(job.payload["event_id"]))
        if event is None:
            raise jobs.JobGone("the event was deleted")
        data, existing = await _snapshot(session, event, job.payload["description"])
    draft = await ctx.ai.generate(PLAN_DRAFT, data, ctx.caller)
    return {
        "draft": draft.model_dump(mode="json"),
        "existing_functions": existing,  # name -> id, as they were when the draft was made
        "prompt_version": PLAN_DRAFT.version,
    }


async def _snapshot(
    session: AsyncSession, event: Event, description: str
) -> tuple[PlanDraftInput, dict[str, str]]:
    """What the model may know about the event: no people, no contact details."""
    tz = ZoneInfo(event.timezone)
    functions = list(
        await session.scalars(
            select(Function).where(Function.event_id == event.id).order_by(Function.start_at)
        )
    )
    names = {f.id: f.name for f in functions}
    tasks = await session.execute(
        select(Task.title, Task.function_id)
        .where(Task.event_id == event.id)
        .order_by(Task.created_at)
        .limit(MAX_EXISTING_TASKS)
    )
    data = PlanDraftInput(
        event_name=event.name,
        starts_on=event.starts_on,
        ends_on=event.ends_on,
        timezone=event.timezone,
        today=today(tz),
        description=description,
        functions=[
            ExistingFunction(
                name=f.name,
                date=f.start_at.astimezone(tz).date(),
                start=f.start_at.astimezone(tz).strftime("%H:%M"),
                end=f.end_at.astimezone(tz).strftime("%H:%M"),
                venue=f.venue,
            )
            for f in functions
        ],
        tasks=[
            ExistingTask(title=title, function=names.get(function_id))
            for title, function_id in tasks
        ],
    )
    return data, {f.name: str(f.id) for f in functions}


def today(tz: ZoneInfo) -> date:
    """Today in the event's timezone (a function, so tests can fix the date)."""
    return datetime.now(tz).date()


# --- adding it to the plan -----------------------------------------------------------------------


async def apply_draft(
    session: AsyncSession, user: User, event_id: uuid.UUID, job_id: uuid.UUID, kept: ApplyDraft
) -> DraftApplied:
    access = await get_event_access(session, event_id, user, planner=True)
    event = access.event
    job = await _own_job(session, user, event_id, job_id, lock=True)
    if job.status != JobStatus.DONE:
        raise ConflictError("This draft isn't ready yet.")
    if job.used_at is not None:
        raise ConflictError("This draft is already in the plan.")
    if not kept.functions and not kept.tasks:
        raise InvalidInputError("Keep at least one function or task.")

    draft = PlanDraft.model_validate(job.result["draft"])
    by_ref = {f.ref: f for f in draft.functions}
    new_names: dict[str, str] = {}
    for k in kept.functions:
        if k.ref not in by_ref or k.ref in new_names:
            raise InvalidInputError(f"Unknown or repeated function {k.ref!r}")
        new_names[k.ref] = k.name
    titles: dict[int, str] = {}
    for k in kept.tasks:
        if k.index >= len(draft.tasks) or k.index in titles:
            raise InvalidInputError(f"Unknown or repeated task {k.index}")
        link = draft.tasks[k.index].function
        if link in by_ref and link not in new_names:
            raise InvalidInputError(f"Task {k.index} belongs to a function you didn't keep.")
        titles[k.index] = k.title

    tz = ZoneInfo(event.timezone)
    source = {"source": "ai_draft", "job_id": job.id}
    created: dict[str, uuid.UUID] = {}
    for ref, name in new_names.items():
        f = by_ref[ref]
        day = parse_date(f.date)
        if day is None or not event.starts_on <= day <= event.ends_on:
            raise ConflictError("The event's dates changed since this draft. Make a new one.")
        start_at, end_at = _span(f, tz)
        function = await add_function(
            session, access, user, name=name, venue=f.venue, start_at=start_at, end_at=end_at,
            **source,
        )  # fmt: skip
        created[ref] = function.id

    existing: dict[str, str] = job.result.get("existing_functions", {})
    still_there = await _function_ids(session, event_id)
    for index, title in titles.items():
        t = draft.tasks[index]
        if t.function in created:
            function_id = created[t.function]
        else:
            _, existing_id, _ = _link(t, {}, existing, still_there)
            function_id = existing_id  # None if it was deleted: the task becomes event-wide
        values = {
            "title": title,
            "description": t.note or None,
            "function_id": function_id,
            "priority": TaskPriority(t.priority),
            "est_minutes": t.est_minutes,
            "due_at": _due(t, tz),
        }
        await add_task(session, event, user, values, **source)

    activity.record(
        session,
        team_id=access.team_id,
        actor=user,
        action="plan.draft_added",
        event_id=event_id,
        job_id=job.id,
        functions=len(new_names),
        tasks=len(titles),
        prompt_version=job.result.get("prompt_version"),
    )
    job.used_at = datetime.now(UTC)
    if new_names:
        await announce.event_changed(session, access.team_id, event_id)
    if titles:
        await announce.tasks_added(session, access.team_id, event_id)
    await announce.job_changed(session, job)
    await session.commit()
    return DraftApplied(functions_created=len(new_names), tasks_created=len(titles))


# --- local times -> UTC ---------------------------------------------------------------------------


def _at(day: date, at: time, tz: ZoneInfo) -> datetime:
    return datetime.combine(day, at, tzinfo=tz).astimezone(UTC)


def _span(f: DraftFunction, tz: ZoneInfo) -> tuple[datetime, datetime]:
    """An end earlier than the start means after midnight, as everywhere in the app."""
    day, start, end = parse_date(f.date), parse_time(f.start), parse_time(f.end)
    assert day and start and end, "checked when the draft was made"
    start_at = _at(day, start, tz)
    end_at = _at(day + timedelta(days=1) if end < start else day, end, tz)
    return start_at, end_at


def _due(t: DraftTask, tz: ZoneInfo) -> datetime | None:
    day = parse_date(t.due_date) if t.due_date else None
    if day is None:
        return None
    at = (parse_time(t.due_time) if t.due_time else None) or DEFAULT_DUE_TIME
    return _at(day, at, tz)


def _link(
    t: DraftTask, new_names: dict[str, str], existing: dict[str, str], still_there: set[str]
) -> tuple[str | None, uuid.UUID | None, str | None]:
    """(new function ref, existing function id, its name) for a task; all None = event-wide."""
    if not t.function or not t.function.strip():
        return None, None, None
    if t.function in new_names:
        return t.function, None, new_names[t.function]
    key = " ".join(t.function.split()).casefold()
    for name, function_id in existing.items():
        if " ".join(name.split()).casefold() == key and function_id in still_there:
            return None, uuid.UUID(function_id), name
    return None, None, None
