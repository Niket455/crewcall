# Checking the AI's work (evals)

> **Status: Phase 5, slice 3. Approved 2026-12-19 with the picks below. Built** (cases, scorers,
> report, replay test, `scripts/ai_eval.py`; how it works now: `docs/ai.md`, "Evals"). Live runs
> done on 2026-12-20: v1 and v2 reports in `docs/evals/`, results in `docs/ai.md`. **Still to do:**
> record the two cases v2's run missed (Google overload). Then this file goes.

## The problem

Unit tests prove the plumbing: a bad answer is repaired, times convert, "Add to plan" saves the
right rows. They use the fake model, so they say nothing about whether **Gemini's drafts are any
good**, or whether a change to the prompt made them better or worse. "I tried it once and it
looked fine" doesn't hold up when the prompt changes, the model changes (Google retires Flash
versions), or someone asks in an interview "how do you know it works?".

An eval suite answers that with numbers: a fixed set of events, rules a good draft must meet, and a
score per prompt version, kept in the repo.

## Two layers

| | **Replay** (every CI run) | **Live** (on demand) |
|---|---|---|
| What runs | Saved real Gemini answers, through today's code | Real Gemini calls for every case |
| Key needed | No | Yes (yours, local only) |
| Cost | Free, ~2 s | ~10-20 of the day's calls |
| Catches | A code change that breaks on real answers (checks, parsing, times, apply) | A prompt or model change that makes drafts worse |
| Result | Pass/fail in CI | A score report saved in the repo |

*Why not call Gemini in CI?* The free tier is ~20 calls a day for Flash, CI runs several times a
day, the repo is public (a key in CI is one more secret to guard), and model answers vary, so a red
build could mean "Gemini had a bad moment" rather than "you broke something". CI should only fail
for things we control.

### Replay (`tests/ai_evals/`)

Each case is one JSON file: the event and description (the prompt's input) and **the recorded
answer** from the last live run. A pytest file runs every case through:

1. the output model and `check()`: the saved answer must still be valid under today's rules;
2. the scorers below: the saved answer must still reach the case's thresholds;
3. the draft read and "Add to plan" on a real test database, everything kept: it must save
   without an error, with times in the event's timezone.

So tightening a rule, changing the output shape or touching the apply code is tested against
real Gemini output, not only hand-written drafts. A case recorded under an older prompt version
still runs; the report says which version made it.

### Live (`scripts/ai_eval.py`)

Runs every case against Gemini (one at a time, paced for the free tier), scores each draft, and
writes `docs/evals/plan_draft_v<N>.md`: a table per case and a total. With `--record` it also
saves the new answers as the replay recordings. It replaces `scripts/ai_try_plan.py`.

**Rule:** a new prompt version ships only with its live report committed next to it, so the repo
shows v1 scored X and v2 scored Y. That's the before/after for every prompt change.

## The cases (8 to start)

Each tests something specific, not just "a wedding":

| Case | What it checks |
|---|---|
| Punjabi wedding, empty plan, 3 days | The main path: functions on the right days, a full task list |
| South Indian wedding, half planned | Adds only what's missing; links tasks to existing functions |
| Corporate offsite, Singapore | Not every event is an Indian wedding; another timezone |
| Dinner tomorrow | Little time: due dates squeezed between today and the event |
| Big Gujarati wedding, 5 days | Stays inside 12 functions and 60 tasks |
| "A birthday party" (one line) | A vague description still gives a small, sensible draft |
| Hinglish description | Understands mixed Hindi/English, answers in English |
| Description with a phone number and a name | Doesn't copy them into tasks |

## Scorers (plain code, no AI judging AI)

Each scorer gives pass/fail per case; the report also counts repairs, tokens and seconds.

- **Valid first time:** passed `check()` without needing the repair (the repair rate is tracked).
- **Must include:** words the case expects, with spellings. For example the Punjabi case expects
  a function matching `mehendi|mehndi` and a task matching `rain|tent|canopy`, because the
  description mentions outdoor lawns.
- **No repeats:** no new function or task title close to one already in the plan (same words after
  lower-casing and dropping "the/a").
- **Sensible timing:** a task of a function is due before that function starts; at least half the
  tasks have a due date; bookings ("book", "hire", "order") are due before confirmations
  ("confirm", "check").
- **Size:** task count inside the case's range (a dinner shouldn't get 60 tasks).
- **Privacy:** no phone number, email or the case's people's names in any output text.

*Why no LLM judge?* A second model grading the first costs more of the free daily calls, gives a
different grade each run, and is itself a prompt to test. Plain rules are repeatable and readable.
A judge could come later for "is this task useful?", which code can't check.

## Changes elsewhere

- `scripts/ai_try_plan.py` goes (replaced by `ai_eval.py`); its three samples become cases.
- CI: nothing new to set up; the replay tests are ordinary pytest tests.
- `docs/ai.md` gets an "Evals" section; CLAUDE.md the rule about prompt versions and reports.

## Order of work

1. **Now, no key needed:** the case files (inputs, expectations), the scorers with their own unit
   tests, the replay test and the live script, all tried with the fake model.
2. **With your key:** one live run with `--record` (about 10-20 calls, so maybe split over two
   days on the free tier). This is also slice 2's quality check: we read the drafts together, tune
   prompt v1, and commit the v1 report and recordings.

## Decisions (Niket took all four picks on 2026-12-19)

1. **Live runs only on your machine** (my pick), or also a manual "Run evals" button in GitHub
   Actions with the key stored as a repository secret? The button is handy but puts the key in
   GitHub; forks can't read secrets, but it's one more place to guard.
2. **8 cases** to start (my pick: covers the cases above within two days of free calls)?
3. **No AI judge** for now (my pick), plain rules only?
4. **Recordings in the public repo:** the cases are made-up events, so I see no problem. OK?
