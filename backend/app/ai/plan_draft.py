"""The prompt behind "Draft with AI": new functions and tasks for an existing event.

What the model sees is the event (name, dates, timezone), today's date, the planner's description
and what the plan already has. Never emails, phone numbers or team members' names.

Times travel as the event's local "YYYY-MM-DD" and "HH:MM", the way planners (and models) think;
app/services/plan_drafts.py turns them into UTC with the event's timezone. The output shape is kept
simple on purpose (plain strings, no patterns): formats and every rule are checked in `check()`,
whose messages go back to the model for its one repair.
"""

import re
from datetime import date, datetime, time
from typing import Literal

from pydantic import BaseModel, Field

from app.ai.prompts import Prompt, register

MAX_FUNCTIONS = 12
MAX_TASKS = 60
MAX_EXISTING_TASKS = 150  # titles shown to the model so it doesn't repeat them
# A due date without a time: the end of a working day, so the reminders still come in daytime.
# Used when a draft is read (app/services/plan_drafts.py), checked (below) and scored (evals).
DEFAULT_DUE_TIME = time(18, 0)

# Contact details in the plan (v2): helpers read every task, so none may carry them. Names can't
# be told apart from venues and rituals by a pattern; the prompt rules those out, the evals check.
PHONE = re.compile(r"\+?\d[\d\s-]{7,}\d")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")

Priority = Literal["low", "medium", "high", "urgent"]


# --- what the model gets -------------------------------------------------------------------------


class ExistingFunction(BaseModel):
    name: str
    date: date
    start: str  # "HH:MM", local
    end: str
    venue: str | None = None


class ExistingTask(BaseModel):
    title: str
    function: str | None = None  # the function's name; None = event-wide


class PlanDraftInput(BaseModel):
    event_name: str
    starts_on: date
    ends_on: date
    timezone: str
    today: date
    description: str
    functions: list[ExistingFunction] = []
    tasks: list[ExistingTask] = []


# --- what it must give back ----------------------------------------------------------------------


class DraftFunction(BaseModel):
    ref: str = Field(description='A short id for this new function, like "f1"; tasks use it.')
    name: str
    date: str = Field(description="YYYY-MM-DD, one of the event's days")
    start: str = Field(description="HH:MM, 24-hour, local time")
    end: str = Field(description="HH:MM, 24-hour; earlier than start means after midnight")
    venue: str | None = None


class DraftTask(BaseModel):
    title: str = Field(description="A short instruction someone can act on")
    function: str | None = Field(
        default=None,
        description="A new function's ref, or an existing function's name; empty: event-wide",
    )
    priority: Priority = "medium"
    est_minutes: int | None = Field(default=None, description="Time the work takes, in minutes")
    due_date: str | None = Field(default=None, description="YYYY-MM-DD")
    due_time: str | None = Field(default=None, description="HH:MM, 24-hour, local time")
    note: str | None = Field(default=None, description="One sentence: why it matters")


class PlanDraft(BaseModel):
    functions: list[DraftFunction]
    tasks: list[DraftTask]


# --- reading local dates and times ---------------------------------------------------------------


def parse_date(value: str) -> date | None:
    try:
        return date.fromisoformat(value) if len(value) == 10 else None
    except ValueError:
        return None


def parse_time(value: str) -> time | None:
    try:
        return datetime.strptime(value, "%H:%M").time() if len(value) == 5 else None
    except ValueError:
        return None


def _key(name: str) -> str:
    return " ".join(name.split()).casefold()


# --- the rules -----------------------------------------------------------------------------------


def check(draft: PlanDraft, data: PlanDraftInput) -> list[str]:
    """Every problem, worded for the model (it sees them in the repair message)."""
    problems: list[str] = []
    days = f"{data.starts_on} to {data.ends_on}"

    if len(draft.functions) > MAX_FUNCTIONS:
        problems.append(f"functions: at most {MAX_FUNCTIONS}, not {len(draft.functions)}")
    if len(draft.tasks) > MAX_TASKS:
        problems.append(f"tasks: at most {MAX_TASKS}, not {len(draft.tasks)}")
    if not draft.tasks:
        problems.append("tasks: give at least one task")

    existing = {_key(f.name) for f in data.functions}
    starts: dict[object, datetime] = {  # when each function begins, local time
        ("existing", f.name): datetime.combine(f.date, start)
        for f in data.functions
        if (start := parse_time(f.start))
    }
    refs: set[str] = set()
    new_names: set[str] = set()
    for i, f in enumerate(draft.functions):
        where = f"functions[{i}]"
        if not f.ref.strip() or f.ref in refs:
            problems.append(f"{where}.ref: give each new function its own ref, like f{i + 1}")
        refs.add(f.ref)
        name = f.name.strip()
        if not 1 <= len(name) <= 120:
            problems.append(f"{where}.name: 1 to 120 characters")
        elif _key(name) in existing:
            problems.append(f"{where}.name: {name!r} is already in the plan; don't add it again")
        elif _key(name) in new_names:
            problems.append(f"{where}.name: {name!r} appears twice")
        new_names.add(_key(name))
        day = parse_date(f.date)
        if day is None:
            problems.append(f"{where}.date: use YYYY-MM-DD, not {f.date!r}")
        elif not data.starts_on <= day <= data.ends_on:
            problems.append(f"{where}.date: {f.date} is outside the event ({days})")
        start, end = parse_time(f.start), parse_time(f.end)
        if start is None or end is None:
            problems.append(f"{where}: start and end must be HH:MM (24-hour)")
        elif start == end:
            problems.append(f"{where}: start and end can't be the same time")
        if f.venue is not None and len(f.venue) > 200:
            problems.append(f"{where}.venue: at most 200 characters")
        if day is not None and start is not None:
            starts[("new", f.ref)] = datetime.combine(day, start)
        if _contact(f.name, f.venue):
            problems.append(f"{where}: no phone numbers or email addresses")

    last_day = data.ends_on
    seen_titles: set[tuple[str | None, str]] = set()
    for i, t in enumerate(draft.tasks):
        where = f"tasks[{i}]"
        title = t.title.strip()
        if not 1 <= len(title) <= 200:
            problems.append(f"{where}.title: 1 to 200 characters")
        link = resolve_function(t.function, refs, data)
        if link is _UNKNOWN:
            problems.append(
                f"{where}.function: {t.function!r} is neither a new function's ref nor the name of "
                "an existing function; leave it empty for an event-wide task"
            )
        key = (t.function if link is not _UNKNOWN else None, _key(title))
        if key in seen_titles:
            problems.append(f"{where}.title: {title!r} appears twice for the same function")
        seen_titles.add(key)
        if t.est_minutes is not None and not 1 <= t.est_minutes <= 7 * 24 * 60:
            problems.append(f"{where}.est_minutes: 1 to 10080")
        if t.due_time is not None and t.due_date is None:
            problems.append(f"{where}.due_time: give due_date too, or leave both empty")
        if t.due_time is not None and parse_time(t.due_time) is None:
            problems.append(f"{where}.due_time: use HH:MM (24-hour), not {t.due_time!r}")
        if t.due_date is not None:
            due = parse_date(t.due_date)
            if due is None:
                problems.append(f"{where}.due_date: use YYYY-MM-DD, not {t.due_date!r}")
            elif data.today > last_day:
                problems.append(f"{where}.due_date: the event is over; leave due dates empty")
            elif not data.today <= due <= last_day:
                problems.append(
                    f"{where}.due_date: {t.due_date} must be between today ({data.today}) and "
                    f"the event's last day ({last_day})"
                )
            elif isinstance(link, tuple) and link in starts:
                at = (parse_time(t.due_time) if t.due_time else None) or DEFAULT_DUE_TIME
                begins = starts[link]
                if datetime.combine(due, at) > begins:
                    problems.append(
                        f"{where}: due {t.due_date} {at:%H:%M}, after its function starts "
                        f"({begins:%Y-%m-%d %H:%M}); a function's tasks are due by its start "
                        "(a due date without a time counts as 18:00)"
                    )
        if t.note is not None and len(t.note) > 300:
            problems.append(f"{where}.note: at most 300 characters")
        if _contact(t.title, t.note):
            problems.append(
                f"{where}: no phone numbers or email addresses; name the role (the caterer)"
            )
    return problems


def _contact(*texts: str | None) -> bool:
    text = " ".join(t for t in texts if t)
    return bool(PHONE.search(text) or EMAIL.search(text))


_UNKNOWN = object()


def resolve_function(link: str | None, refs: set[str], data: PlanDraftInput) -> object:
    """None (event-wide), ("new", ref), ("existing", name as stored), or _UNKNOWN."""
    if link is None or not link.strip():
        return None
    if link in refs:
        return ("new", link)
    for f in data.functions:
        if _key(f.name) == _key(link):
            return ("existing", f.name)
    return _UNKNOWN


# --- the prompt ----------------------------------------------------------------------------------

SYSTEM = """\
You are an experienced event planner in India. A planner gives you an event that is already in
their planning app: its name, dates, timezone, a description in their own words, and what the plan
already has. You suggest what is missing: new functions (the parts of the event, such as Mehendi,
Sangeet or the wedding ceremony) and the tasks the team must do.

Rules:
- Add only what is missing. Never repeat a function or task that is already in the plan.
- Every new function is on one of the event's days, with a realistic start and end time
  (24-hour HH:MM, local time). An end earlier than the start means it ends after midnight.
- Tasks are concrete jobs one person can do and tick off, starting with a verb: "Book the
  mehendi artist", "Confirm the tent supplier for the rain plan". No vague tasks like "Plan the
  decor".
- Link a task to a new function by its ref, or to an existing function by its exact name. Tasks
  for the whole event (guest list, hotel rooms, transport) have no function.
- Order matters: book early, confirm a few days before, set up on the day. Give due dates and
  times between today and the event's last day. Leave a task's due date empty when no date makes
  sense.
- A task linked to a function is due by the time that function starts, never later. Work on the
  day itself needs a due_time before the start: a due date without a time counts as 18:00.
- Priority: urgent only for what blocks the event if late; most tasks are medium.
- est_minutes is the time the work itself takes.
- A note, if any, is one short sentence on why the task matters.
- Use what the description says (guest count, venue, traditions, weather).
- Never put a person's name, a phone number or an email address in a function or task, even when
  the description gives them: the whole team reads these tasks. Say who by their role: "Confirm
  the menu with the caterer", "Brief the photographer on the shot list". Don't invent names.
- Size the plan to the event. Cover each function's booking, confirming and on-the-day work:
  usually 4 to 8 tasks per function, plus the event-wide work (guest list, rooms, transport,
  payments). A small dinner needs a handful of tasks; a big wedding over several days needs 30
  or more. Every task is one a planner would really tick off, never filler.
- At most 12 new functions and 60 tasks.
"""


def render(data: PlanDraftInput) -> str:
    days = (data.ends_on - data.starts_on).days + 1
    lines = [
        f"Event: {data.event_name}",
        f"Days: {data.starts_on} to {data.ends_on} ({days} day{'s' if days > 1 else ''}), "
        f"timezone {data.timezone}. Today is {data.today}.",
        "",
        "The planner's description:",
        '"""',
        data.description.strip(),
        '"""',
        "",
        "Functions already in the plan:",
    ]
    if data.functions:
        for f in data.functions:
            venue = f", at {f.venue}" if f.venue else ""
            lines.append(f"- {f.name}: {f.date} {f.start}-{f.end}{venue}")
    else:
        lines.append("(none)")
    lines += ["", "Tasks already in the plan:"]
    if data.tasks:
        for t in data.tasks:
            lines.append(f"- [{t.function}] {t.title}" if t.function else f"- {t.title}")
    else:
        lines.append("(none)")
    lines += ["", "Suggest the functions and tasks that are still missing."]
    return "\n".join(lines)


EXAMPLE_INPUT = PlanDraftInput(
    event_name="Riya & Kabir's wedding",
    starts_on=date(2027, 2, 14),
    ends_on=date(2027, 2, 15),
    timezone="Asia/Kolkata",
    today=date(2027, 1, 10),
    description="Punjabi wedding in Udaipur, 300 guests. Outdoor lawns, so we need a rain plan.",
    functions=[
        ExistingFunction(name="Sangeet", date=date(2027, 2, 14), start="19:00", end="23:30")
    ],
    tasks=[ExistingTask(title="Book the DJ", function="Sangeet")],
)

EXAMPLE_OUTPUT = PlanDraft(
    functions=[
        DraftFunction(ref="f1", name="Mehendi", date="2027-02-14", start="11:00", end="15:00"),
        DraftFunction(
            ref="f2", name="Wedding ceremony", date="2027-02-15", start="18:00", end="01:00",
            venue="Main lawn",
        ),
    ],
    tasks=[
        DraftTask(
            title="Book the mehendi artists", function="f1", priority="high", est_minutes=60,
            due_date="2027-01-20", note="Good artists are booked months ahead in February.",
        ),
        DraftTask(
            title="Confirm the rain-plan tent with the venue", priority="urgent", est_minutes=30,
            due_date="2027-02-10", due_time="12:00",
        ),
        DraftTask(
            title="Share the Sangeet song list with the DJ", function="Sangeet", est_minutes=30,
            due_date="2027-02-07",
        ),
    ],
)  # fmt: skip

PLAN_DRAFT = register(
    Prompt(
        name="plan_draft",
        # v2: no names or contact details, tasks due by their function's start, a size guide.
        # Why: docs/evals/plan_draft_v1.md (v1 copied names and planned too little for big events).
        version=2,
        system=SYSTEM,
        input=PlanDraftInput,
        output=PlanDraft,
        render=render,
        example_input=EXAMPLE_INPUT,
        example_output=EXAMPLE_OUTPUT,
        check=check,
        temperature=0.4,  # some variety: "Try again" should give a different draft
        max_output_tokens=16_384,
        low_thinking=True,
    )
)
