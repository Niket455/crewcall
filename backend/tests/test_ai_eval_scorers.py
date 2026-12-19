"""The eval scorers themselves: each passes a good draft and catches the fault it is named for."""

from datetime import date

import pytest

from app.ai.plan_draft import (
    DraftFunction,
    DraftTask,
    ExistingFunction,
    ExistingTask,
    PlanDraft,
    PlanDraftInput,
)
from evals.plan_draft import (
    Case,
    Expect,
    Include,
    Result,
    render_report,
    score_all,
    score_include,
    score_no_repeats,
    score_privacy,
    score_size,
    score_timing,
)

DATA = PlanDraftInput(
    event_name="Wedding",
    starts_on=date(2027, 2, 13),
    ends_on=date(2027, 2, 15),
    timezone="Asia/Kolkata",
    today=date(2027, 1, 10),
    description="Punjabi wedding, outdoor lawns.",
    functions=[
        ExistingFunction(name="Sangeet", date=date(2027, 2, 14), start="18:00", end="23:00")
    ],
    tasks=[ExistingTask(title="Book the DJ", function="Sangeet")],
)

GOOD = PlanDraft(
    functions=[
        DraftFunction(ref="f1", name="Mehendi", date="2027-02-13", start="11:00", end="15:00")
    ],
    tasks=[
        DraftTask(title="Book the mehendi artists", function="f1", due_date="2027-01-20"),
        DraftTask(title="Confirm the rain tent", due_date="2027-02-10", due_time="12:00"),
        DraftTask(
            title="Set up mehendi seating", function="f1", due_date="2027-02-13", due_time="09:00"
        ),
    ],
)

EXPECT = Expect(
    include=[
        Include(where="functions", pattern=r"mehe?n?di", why="a mehendi"),
        Include(where="tasks", pattern=r"rain|tent", why="a rain plan"),
    ],
    exclude=[Include(where="tasks", pattern=r"\bboardroom\b", why="office words")],
    tasks=(2, 10),
    max_functions=3,
    private=["Ramesh", "98290 12345"],
)


def with_tasks(*tasks: DraftTask, functions=None) -> PlanDraft:
    return PlanDraft(
        functions=GOOD.functions if functions is None else functions, tasks=list(tasks)
    )


def test_a_good_draft_passes_everything() -> None:
    scores = score_all(GOOD, DATA, EXPECT, attempts=1)
    assert {name: s.passed for name, s in scores.items()} == dict.fromkeys(scores, True)
    assert score_all(GOOD, DATA, EXPECT, attempts=2)["first_time"].passed is False


def test_include_finds_what_is_missing_or_unwanted() -> None:
    no_rain = with_tasks(GOOD.tasks[0], GOOD.tasks[2])
    assert score_include(no_rain, EXPECT).detail == "missing: a rain plan"
    office = with_tasks(*GOOD.tasks, DraftTask(title="Book the boardroom"))
    assert score_include(office, EXPECT).detail == "unwanted: office words"
    nothing = PlanDraft(functions=[], tasks=GOOD.tasks)
    assert "missing: a mehendi" in score_include(nothing, EXPECT).detail


def test_no_repeats_ignores_case_and_small_words() -> None:
    again = with_tasks(*GOOD.tasks, DraftTask(title="book a DJ!"))
    assert score_no_repeats(again, DATA).detail == "repeats: book a DJ!"
    twice = with_tasks(GOOD.tasks[0], DraftTask(title="Book the Mehendi artists."))
    assert not score_no_repeats(twice, DATA).passed
    old_function = with_tasks(
        *GOOD.tasks,
        functions=[
            *GOOD.functions,
            DraftFunction(ref="f2", name="sangeet", date="2027-02-14", start="10:00", end="11:00"),
        ],
    )
    assert "sangeet" in score_no_repeats(old_function, DATA).detail


@pytest.mark.parametrize(
    ("task", "problem"),
    [
        # 6 pm when no time is given: after the Mehendi starts at 11 am the same day
        (
            DraftTask(title="Set up seating", function="f1", due_date="2027-02-13"),
            "after their function",
        ),
        (
            DraftTask(
                title="Share song list", function="Sangeet", due_date="2027-02-14", due_time="19:00"
            ),
            "after their function",
        ),
    ],
)
def test_timing_wants_a_functions_tasks_done_before_it(task, problem) -> None:
    assert problem in score_timing(with_tasks(GOOD.tasks[0], task), DATA).detail


def test_timing_wants_most_tasks_dated_and_bookings_first() -> None:
    undated = with_tasks(
        GOOD.tasks[0], DraftTask(title="Buy candles"), DraftTask(title="Hire a band")
    )
    assert "only 1 of 3 tasks have a due date" in score_timing(undated, DATA).detail
    backwards = with_tasks(
        DraftTask(title="Confirm the band", due_date="2027-01-15"),
        DraftTask(title="Book the band", due_date="2027-02-01"),
    )
    assert "bookings are due after confirmations" in score_timing(backwards, DATA).detail
    over = DATA.model_copy(update={"today": date(2027, 3, 1)})
    assert score_timing(with_tasks(DraftTask(title="Thank the guests")), over).passed


def test_size_has_limits() -> None:
    assert score_size(with_tasks(GOOD.tasks[0]), EXPECT).detail == "1 tasks, expected 2 to 10"
    many = [
        DraftFunction(ref=f"f{i}", name=f"F{i}", date="2027-02-13", start="10:00", end="11:00")
        for i in range(4)
    ]
    assert (
        "4 new functions, expected at most 3"
        in score_size(with_tasks(*GOOD.tasks, functions=many), EXPECT).detail
    )


@pytest.mark.parametrize(
    "title",
    [
        "Call Ramesh about the menu",
        "Call 9829012345 for the caterer",  # the number with its space removed
        "Email caterer@example.com",
        "Ring +91 98765 43210",  # any phone number, even one not in the description
    ],
)
def test_privacy_catches_names_numbers_and_emails(title) -> None:
    assert not score_privacy(with_tasks(*GOOD.tasks, DraftTask(title=title)), EXPECT).passed


def test_privacy_allows_ordinary_numbers() -> None:
    fine = with_tasks(DraftTask(title="Order 300 chairs and 40 tables", note="For 2027"))
    assert score_privacy(fine, EXPECT).passed


def test_the_report_lists_every_case_and_problem() -> None:
    case = Case(
        name="sample", about="A sample.", event_name="Wedding", starts_in_days=30, days=3,
        timezone="Asia/Kolkata", description="Punjabi wedding.", expect=EXPECT,
    )  # fmt: skip
    bad = with_tasks(GOOD.tasks[0])
    results = [
        Result(case, DATA, GOOD, 1, 12.0, 900, score_all(GOOD, DATA, EXPECT, 1)),
        Result(case, DATA, bad, 2, 20.0, 1500, score_all(bad, DATA, EXPECT, 2)),
    ]
    report = render_report(results, prompt_version=1, model="gemini-x", today=date(2027, 1, 10))
    assert "**1 of 2 cases pass every check.**" in report
    assert "| Right size | 1 of 2 |" in report
    assert "Calls: 3. Tokens: 2,400. Time: 32 s in all, 16 s per case." in report
    assert "- Right size: 1 tasks, expected 2 to 10" in report
    assert "- **Mehendi** (`f1`): 2027-02-13 11:00-15:00" in report
