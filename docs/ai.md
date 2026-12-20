# AI layer

The plumbing that every AI feature uses: one way to call a model, a record of every call,
background jobs, and limits that keep us inside Google's free quota. Built in Phase 5, slice 1.
The first feature on top, **Draft with AI** (a draft plan that the planner reviews before
anything is saved), is in [ai-plan-draft.md](ai-plan-draft.md): its backend is built
(`app/ai/plan_draft.py`, `app/services/plan_drafts.py`, `app/api/ai.py`), and so is its review
screen. It has been run on the real model (prompt v2, see "Results so far" below); it stays off
on the live site until switched on there.

## What shaped it

- **The free quota is small and unpublished.** Google's docs don't print free-tier limits for the
  text models; your project's numbers are in AI Studio. Developers report about 5 calls a minute
  and 20 a day on Flash, more on Flash-Lite. The day resets at midnight Pacific time and counts per
  Google project, not per key. So every limit is a setting, and we stop before Google does.
- **On the free tier, Google may use prompts and answers to improve its products.** Features send
  only what they need (event, function and task names), never emails or phone numbers. Sign-up
  already says not to enter real client data.
- **The database pool has 5 connections** and a model call takes 5-30 s, so no connection is ever
  held while the model thinks.
- **One server process** (free Render). The worker runs inside the API; two servers overlap for a
  minute during a deploy, so the queue is safe with two workers.

## How a call works (`backend/app/ai/`)

| File | What it is |
|---|---|
| `client.py` | `LLMClient`: one method, `complete(request)`. Our own request/result types and errors |
| `gemini.py` | Gemini through Google's `google-genai` SDK; the only file that imports it |
| `fake.py` | Scripted answers, for tests and for local work without a key |
| `prompts.py` | `Prompt`: name, version, system text, input and output models, example, extra checks |
| `limits.py` | Calls per minute (in memory) and per day (from `ai_generations`) |
| `generate.py` | `AIRunner.generate(prompt, input, caller)`: the one way to get an answer |

`generate()` checks today's limits, waits for a free slot this minute, calls the model (100 s at
most; the Gemini client itself gives up after 90 s), and reads the answer as the prompt's output model plus the prompt's own checks. A wrong
answer gets **one repair**: the model sees its answer and the list of problems. Still wrong means
`InvalidOutput`. Every call, whatever happened, is one row in `ai_generations`.

Errors, in our own words:

| Error | When | The job then |
|---|---|---|
| `RateLimited` | Google's per-minute limit (429) | waits (Google's `retryDelay`, else 30 s); 3 attempts in all |
| `QuotaExhausted` | Google's daily quota, or ours | fails with `limit_reached` and `retry_at` |
| `ProviderError` | 5xx, timeout, network | waits 10 s, then 60 s; 3 attempts in all |
| `ProviderError` (not retryable) | any other 4xx: wrong key, unknown model | fails with `unavailable` |
| `Refused` | safety filters | fails with `refused` |
| `InvalidOutput` | still wrong after the repair | fails with `invalid_output` |

**Prompts are versioned code.** Any change to a prompt's text, input, output shape or settings
means the next version number. `tests/test_ai_prompts.py` keeps every version's fingerprint and
fails when one changes without a new number, so a row in `ai_generations` always says exactly
which prompt produced it.

**Trying a prompt for real:** the eval suite below.

## The record (`ai_generations`)

One row per model call: who (`user_id`, `team_id`, `is_demo`), which prompt and version, model,
outcome, attempt (2 = the repair), tokens in and out, time taken, the last message sent and the
answer. The words are emptied after 30 days by the worker; the numbers stay. The same facts go to
the log as one line per call:

```
INFO app.ai.generate ai.call prompt=plan_draft v=1 model=gemini-3.8-flash outcome=ok attempt=1 in=812 out=1440 ms=6210 demo=False
```

## Background jobs (`jobs`, `app/services/jobs.py`, `app/worker.py`)

1. A feature's endpoint calls `jobs.enqueue(...)`, which checks the limits it can check now, saves
   the job and answers at once (202 with the job's id).
2. The worker claims the next job in one short transaction (`UPDATE ... WHERE id = (SELECT ... FOR
   UPDATE SKIP LOCKED)`) and commits. Two workers never take the same job, and neither waits for
   the other.
3. It runs the job's handler (`@jobs.handles("kind")`) with no database connection held.
4. It saves the result, schedules a retry, or fails the job, each in a second short transaction.
   Each step sends the live `job` message to the person who asked.

- **The attempt number is a claim ticket.** A worker may only finish a job that is still running
  under the number it claimed, so a slow worker can't overwrite a newer run.
- **Stopping the server gives the running job back** at once. A job left running by a server that
  died goes back after 5 minutes; after 3 attempts it fails.
- **Waking up:** a new job wakes the worker directly (one process); it also looks every 10 s.
- **Reading a job:** `GET /jobs/{id}`, for the person who asked only (anyone else gets 404).
  `result` is always a draft. Nothing is saved to the plan until a person approves it, and saving
  goes through the normal services and the activity log.
- Finished jobs are deleted after 30 days.

Jobs and `ai_generations` write no activity-log entry: they are system records, not changes to
the team's plan (an agreed exception, like the scan's reminders).

## Evals: are the drafts any good? (`backend/evals/`)

Unit tests use the fake model, so they prove the code, not the AI. Evals score real Gemini
answers on fixed cases, with plain-code rules (no second model judging the first: that would
spend free calls, grade differently each run, and need testing itself). Design and decisions:
[ai-evals.md](ai-evals.md).

- **Cases** (`evals/cases/plan_draft/*.json`, 8): each an event with a planner's description and
  dates relative to today, what a good draft must include (or must not), a sensible task count,
  and private text that must never reach the plan. Together they cover an empty plan, a half
  planned one, a non-wedding abroad, a dinner tomorrow, a five-day wedding, a one-line
  description, Hinglish, and a description with a name, phone number and email.
- **Scorers** (`evals/plan_draft.py`): valid (passes `check()`), first time (no repair needed),
  has what it needs, no repeats of the existing plan, sensible timing (a function's tasks due
  before it starts, most tasks dated, bookings before confirmations), right size, private stays
  private (also any phone number or email).
- **Live** (`python scripts/ai_eval.py [case ...] [--record]`, from `backend/`, needs the key,
  never in CI): runs the cases against Gemini at 4 calls a minute, prints pass/fail and writes
  `docs/evals/plan_draft_v<N>.md`: totals, a table per case, and every draft in full for
  reading. `--record` saves each answer, with the exact input sent and its scores, into its case
  file. `--fake` tries the script without a key (every case fails: the fake answer fits none).
- **Replay in CI** (`tests/test_ai_evals.py`): every recorded answer must still be valid, score no
  worse than when recorded, and go through "Add to plan" on the test database with its local
  times intact. The same steps run on the prompt's own example, so they are tested before any
  recording exists. Cases without a recording are skipped.
- **Rule:** a new prompt version ships with its live report committed, so the repo shows how each
  version scored.

### Results so far (`gemini-3.8-flash`, 2026-12-20)

| Prompt | Report | Passed | What failed |
|---|---|---|---|
| v1 | [plan_draft_v1.md](evals/plan_draft_v1.md) | 5 of 8 | Too few tasks for big weddings (15 and 13); the caterer's and photographer's names copied into task titles; two on-the-day tasks due after their function started |
| v2 | [plan_draft_v2.md](evals/plan_draft_v2.md) | 5 of 6 answered | Punjabi wedding needed one repair (a task due after its function started); two cases got no answer (Google's free tier was overloaded: 503 / 504) |

v2 says: never a person's name, phone or email ("the caterer"); a function's tasks are due by
its start; usually 4 to 8 tasks per function plus event-wide work. `check()` now refuses a task
due after its function starts and any phone number or email, so those go to the repair instead
of the planner. v1's report holds 7 cases (the eighth, dinner_tomorrow, passed in a run of its
own). In v2's run the three v1 failures pass (31 and 27 tasks, no names). Answers took 14-28 s,
54 s with a repair; during Google's overloads calls failed at the 90 s timeout. The two missing
cases are recorded again on a calm day; `south_indian_half_planned` still holds its v1 answer,
which also passes v2's checks.

## Limits

| Limit | Setting (default) | Counted |
|---|---|---|
| Model calls per minute, whole app | `AI_RPM` (5) | in memory; the worker waits for a free slot |
| Model calls per day, whole app | `AI_DAILY_LIMIT` (200) | `ai_generations` since midnight Pacific |
| Of those, all demo visitors together | `AI_DEMO_DAILY_LIMIT` (30) | the same, `is_demo` rows |
| AI requests per person per hour | `AI_USER_HOURLY_LIMIT` (10) | `jobs` of the last hour |

Requests over a limit get 429 with `Retry-After`; the daily ones are checked again before each
call, because a job may wait in the queue. Set `AI_DAILY_LIMIT` a little below your project's real
daily number in AI Studio.

## Turning it on

AI is off unless `AI_PROVIDER` says otherwise (`off`: AI requests get 503 and no worker runs).

- **Locally without a key:** `AI_PROVIDER=fake` in `.env`. Every call gets the prompt's example
  answer.
- **Locally with Gemini:** make a key in Google AI Studio, put `GEMINI_API_KEY=...` and
  `AI_PROVIDER=gemini` in `.env`, then check it with one real call (it spends one call of the
  day's quota):

  ```powershell
  python scripts/ai_smoke.py           # from backend/; --model to try another model
  ```

- **On Render:** add `GEMINI_API_KEY` and `AI_PROVIDER=gemini` on the service's Environment page.
  The API refuses to start with `gemini` but no key, and refuses `fake` in production.

Other settings: `AI_MODEL` (default `gemini-3.8-flash`), `AI_CONCURRENCY` (jobs at once, default 1).
