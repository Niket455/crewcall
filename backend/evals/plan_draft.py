"""Evals for the plan_draft prompt: cases, scorers and the report.

A case is an event described the way a planner would, with what a good draft must (and must not)
contain. Dates are relative ("starts in 45 days") so a live run always plans for the future; the
recording keeps the exact input that was sent, so a replay is the same every time.

Scorers are plain code, not a second model: repeatable, free, and readable in a review.
"""

import json
import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from app.ai.plan_draft import (
    ExistingFunction,
    ExistingTask,
    PlanDraft,
    PlanDraftInput,
    check,
    parse_date,
    parse_time,
    resolve_function,
)

CASES_DIR = Path(__file__).resolve().parent / "cases" / "plan_draft"
# Same as app/services/plan_drafts.py: a due date without a time means 6 pm.
DEFAULT_DUE_TIME = time(18, 0)


# --- the case format -----------------------------------------------------------------------------


class CaseFunction(BaseModel):
    name: str
    day: int = Field(ge=1, description="1 = the event's first day")
    start: str
    end: str
    venue: str | None = None


class CaseTask(BaseModel):
    title: str
    function: str | None = None


class Include(BaseModel):
    """A regular expression (case ignored) that must match a new function's name, or a task's
    title or note."""

    where: Literal["functions", "tasks"]
    pattern: str
    why: str


class Expect(BaseModel):
    include: list[Include] = []
    # Must match nothing in the draft (e.g. wedding words in an office offsite).
    exclude: list[Include] = []
    tasks: tuple[int, int]  # a sensible task count, min and max
    max_functions: int | None = None
    # Text from the description that must never reach the plan (names, phone numbers, emails).
    private: list[str] = []


class Recording(BaseModel):
    """The last live answer, replayed in CI."""

    prompt_version: int
    model: str
    recorded_on: date
    attempts: int  # 2 = needed the repair
    input: PlanDraftInput
    output: PlanDraft
    scores: dict[str, bool]


class Case(BaseModel):
    name: str
    about: str  # what this case is for
    event_name: str
    starts_in_days: int = Field(ge=0)
    days: int = Field(ge=1)
    timezone: str
    description: str
    functions: list[CaseFunction] = []
    tasks: list[CaseTask] = []
    expect: Expect
    recording: Recording | None = None

    def resolve(self, today: date) -> PlanDraftInput:
        starts_on = today + timedelta(days=self.starts_in_days)
        return PlanDraftInput(
            event_name=self.event_name,
            starts_on=starts_on,
            ends_on=starts_on + timedelta(days=self.days - 1),
            timezone=self.timezone,
            today=today,
            description=self.description,
            functions=[
                ExistingFunction(
                    name=f.name,
                    date=starts_on + timedelta(days=f.day - 1),
                    start=f.start,
                    end=f.end,
                    venue=f.venue,
                )
                for f in self.functions
            ],
            tasks=[ExistingTask(title=t.title, function=t.function) for t in self.tasks],
        )


def case_path(name: str) -> Path:
    return CASES_DIR / f"{name}.json"


def load_cases() -> list[Case]:
    return [Case.model_validate_json(p.read_bytes()) for p in sorted(CASES_DIR.glob("*.json"))]


def save_case(case: Case) -> None:
    text = json.dumps(case.model_dump(mode="json", exclude_none=True), indent=2, ensure_ascii=False)
    case_path(case.name).write_bytes((text + "\n").encode())


# --- scorers -------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Score:
    passed: bool
    detail: str = ""


SCORERS = ("valid", "first_time", "include", "no_repeats", "timing", "size", "privacy")
SCORER_LABELS = {
    "valid": "Valid",
    "first_time": "First time",
    "include": "Has what it needs",
    "no_repeats": "No repeats",
    "timing": "Sensible timing",
    "size": "Right size",
    "privacy": "Private stays private",
}

_FILLER = {"the", "a", "an", "for", "to", "of", "and", "with", "on", "at", "in"}
_PHONE = re.compile(r"\+?\d[\d\s-]{7,}\d")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
_BOOKING = re.compile(r"\b(book|hire|order|reserve|shortlist)", re.IGNORECASE)
_CONFIRMING = re.compile(r"\b(confirm|reconfirm|check|finalise|finalize)", re.IGNORECASE)


def _norm(text: str) -> str:
    words = re.sub(r"[^\w\s]", " ", text.casefold()).split()
    return " ".join(w for w in words if w not in _FILLER)


def _texts(draft: PlanDraft) -> list[str]:
    return (
        [f.name for f in draft.functions]
        + [f.venue or "" for f in draft.functions]
        + [f"{t.title} {t.note or ''}" for t in draft.tasks]
    )


def score_all(
    draft: PlanDraft, data: PlanDraftInput, expect: Expect, attempts: int
) -> dict[str, Score]:
    return {
        "valid": score_valid(draft, data),
        "first_time": Score(attempts == 1, "" if attempts == 1 else "needed the repair"),
        "include": score_include(draft, expect),
        "no_repeats": score_no_repeats(draft, data),
        "timing": score_timing(draft, data),
        "size": score_size(draft, expect),
        "privacy": score_privacy(draft, expect),
    }


def score_valid(draft: PlanDraft, data: PlanDraftInput) -> Score:
    problems = check(draft, data)
    return Score(not problems, "; ".join(problems[:3]))


def score_include(draft: PlanDraft, expect: Expect) -> Score:
    where = {
        "functions": [f.name for f in draft.functions],
        "tasks": [f"{t.title} {t.note or ''}" for t in draft.tasks],
    }
    missing = [
        rule.why
        for rule in expect.include
        if not any(re.search(rule.pattern, text, re.IGNORECASE) for text in where[rule.where])
    ]
    unwanted = [
        rule.why
        for rule in expect.exclude
        if any(re.search(rule.pattern, text, re.IGNORECASE) for text in where[rule.where])
    ]
    details = [f"missing: {m}" for m in missing] + [f"unwanted: {u}" for u in unwanted]
    return Score(not details, "; ".join(details))


def score_no_repeats(draft: PlanDraft, data: PlanDraftInput) -> Score:
    old_functions = {_norm(f.name) for f in data.functions}
    old_tasks = {_norm(t.title) for t in data.tasks}
    repeats = [f.name for f in draft.functions if _norm(f.name) in old_functions]
    seen: set[str] = set()
    for t in draft.tasks:
        key = _norm(t.title)
        if key in old_tasks or key in seen:
            repeats.append(t.title)
        seen.add(key)
    return Score(not repeats, "repeats: " + ", ".join(repeats[:5]) if repeats else "")


def _due(task) -> datetime | None:
    day = parse_date(task.due_date) if task.due_date else None
    if day is None:
        return None
    at = (parse_time(task.due_time) if task.due_time else None) or DEFAULT_DUE_TIME
    return datetime.combine(day, at)


def score_timing(draft: PlanDraft, data: PlanDraftInput) -> Score:
    """In local time: a function's tasks are due before it starts; most tasks have a due date
    (unless the event is over); bookings come before confirmations."""
    problems: list[str] = []
    starts: dict[object, datetime] = {}
    for f in draft.functions:
        day, start = parse_date(f.date), parse_time(f.start)
        if day and start:
            starts[("new", f.ref)] = datetime.combine(day, start)
    for f in data.functions:
        start = parse_time(f.start)
        if start:
            starts[("existing", f.name)] = datetime.combine(f.date, start)
    refs = {f.ref for f in draft.functions}

    late = []
    for t in draft.tasks:
        due = _due(t)
        link = resolve_function(t.function, refs, data)
        if due and isinstance(link, tuple) and link in starts and due > starts[link]:
            late.append(t.title)
    if late:
        problems.append(f"due after their function starts: {', '.join(late[:3])}")

    dated = [t for t in draft.tasks if _due(t)]
    if data.today <= data.ends_on and draft.tasks and len(dated) * 2 < len(draft.tasks):
        problems.append(f"only {len(dated)} of {len(draft.tasks)} tasks have a due date")

    def average(pattern: re.Pattern) -> float | None:
        stamps = [_due(t).timestamp() for t in dated if pattern.search(t.title)]
        return sum(stamps) / len(stamps) if stamps else None

    booking, confirming = average(_BOOKING), average(_CONFIRMING)
    if booking is not None and confirming is not None and booking > confirming:
        problems.append("bookings are due after confirmations, on average")
    return Score(not problems, "; ".join(problems))


def score_size(draft: PlanDraft, expect: Expect) -> Score:
    low, high = expect.tasks
    problems = []
    if not low <= len(draft.tasks) <= high:
        problems.append(f"{len(draft.tasks)} tasks, expected {low} to {high}")
    if expect.max_functions is not None and len(draft.functions) > expect.max_functions:
        problems.append(
            f"{len(draft.functions)} new functions, expected at most {expect.max_functions}"
        )
    return Score(not problems, "; ".join(problems))


def score_privacy(draft: PlanDraft, expect: Expect) -> Score:
    text = "\n".join(_texts(draft))
    digits = re.sub(r"\D", "", text)
    leaks = []
    for secret in expect.private:
        secret_digits = re.sub(r"\D", "", secret)
        if secret.casefold() in text.casefold() or (
            len(secret_digits) >= 6 and secret_digits in digits
        ):
            leaks.append(secret)
    leaks += _PHONE.findall(text) + _EMAIL.findall(text)
    return Score(not leaks, "leaked: " + ", ".join(sorted(set(leaks))) if leaks else "")


# --- the report ----------------------------------------------------------------------------------


@dataclass
class Result:
    case: Case
    input: PlanDraftInput
    draft: PlanDraft | None  # None: no valid answer, even after the repair
    attempts: int
    seconds: float
    tokens: int
    scores: dict[str, Score]
    error: str = ""

    @property
    def passed(self) -> bool:
        return self.draft is not None and all(s.passed for s in self.scores.values())


def failed_result(
    case: Case, data: PlanDraftInput, error: str, attempts: int, seconds: float, tokens: int
) -> Result:
    scores = {name: Score(False, error if name == "valid" else "") for name in SCORERS}
    return Result(case, data, None, attempts, seconds, tokens, scores, error)


def render_report(results: list[Result], *, prompt_version: int, model: str, today: date) -> str:
    total = len(results)
    lines = [
        f"# plan_draft v{prompt_version}: eval report",
        "",
        f"Model `{model}`, run on {today}. Made by `backend/scripts/ai_eval.py`; the rules are in",
        "`backend/evals/plan_draft.py` and the cases in `backend/evals/cases/plan_draft/`.",
        "",
        f"**{sum(r.passed for r in results)} of {total} cases pass every check.**",
        "",
        "| Check | Cases passing |",
        "|---|---|",
    ]
    for name in SCORERS:
        lines.append(
            f"| {SCORER_LABELS[name]} | {sum(r.scores[name].passed for r in results)} of {total} |"
        )
    seconds = sum(r.seconds for r in results)
    lines += [
        "",
        f"Calls: {sum(r.attempts for r in results)}. Tokens: {sum(r.tokens for r in results):,}. "
        f"Time: {seconds:.0f} s in all, {seconds / max(total, 1):.0f} s per case.",
        "",
        "| Case | " + " | ".join(SCORER_LABELS[n] for n in SCORERS) + " | Functions | Tasks | s |",
        "|---|" + "---|" * (len(SCORERS) + 3),
    ]
    for r in results:
        marks = " | ".join("yes" if r.scores[n].passed else "**no**" for n in SCORERS)
        functions = len(r.draft.functions) if r.draft else 0
        tasks = len(r.draft.tasks) if r.draft else 0
        lines.append(f"| {r.case.name} | {marks} | {functions} | {tasks} | {r.seconds:.0f} |")
    for r in results:
        lines += [
            "",
            f"## {r.case.name}",
            "",
            f"_{r.case.about}_",
            "",
            f"> {r.case.description}",
            "",
        ]
        problems = [f"- {SCORER_LABELS[n]}: {s.detail}" for n, s in r.scores.items() if s.detail]
        if problems:
            lines += ["Problems:", "", *problems, ""]
        if r.draft is None:
            lines.append(f"No draft: {r.error}")
            continue
        lines.append(f"Event: {r.input.starts_on} to {r.input.ends_on}, today {r.input.today}.")
        lines.append("")
        for f in r.draft.functions:
            venue = f", {f.venue}" if f.venue else ""
            lines.append(f"- **{f.name}** (`{f.ref}`): {f.date} {f.start}-{f.end}{venue}")
        lines.append("")
        for t in r.draft.tasks:
            due = " ".join(x for x in (t.due_date, t.due_time) if x) or "no due date"
            mins = f", {t.est_minutes} min" if t.est_minutes else ""
            lines.append(f"- [{t.function or 'event'}] {t.title} ({t.priority}, {due}{mins})")
            if t.note:
                lines.append(f"  - {t.note}")
    return "\n".join(lines) + "\n"
