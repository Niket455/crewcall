# Draft a plan with AI

> **Status: Phase 5, slice 2. Approved 2026-12-19 with the picks below. Built**: the backend
> (prompt, endpoints, job, "Add to plan") and the review screen, tried
> with the fake model, then checked on the real model: prompt v2 after v1's eval run (results in
> `docs/ai.md`, "Results so far"). **Still to do:** switch it on live, then the final version
> moves into `docs/ai.md` and this file goes.

## What the planner gets

On an event's **Plan** tab, a planner taps **Draft with AI** and describes the event in their own
words:

> Punjabi wedding in Udaipur, about 300 guests. Mehendi and sangeet on the first day, haldi and
> the wedding on the second, reception on the third. Outdoor venue, so we need a rain plan.

10 to 30 seconds later they see a **draft**: new functions (Mehendi, Sangeet, ...) placed on the
event's days with times, and the tasks for each, such as "Book the mehendi artist" or "Confirm
tent supplier for the rain plan". Every item has a tick box and can be renamed. **Nothing is saved
until they tap "Add to plan"**, and then everything they kept is added in one go, the same as if
they had typed it.

*Why this is the first feature:* it is the most visible AI moment (a blank event turns into a
working plan), it saves the planner real typing, and the review step shows the rule we care
about: AI suggests, a person decides.

## Scope

- **On an existing event**, not "make a new event from a description". The event already has its
  name, dates and timezone, so the AI only fills in functions and tasks, and every time it gives
  can be checked against known dates.
- **It adds to what's there.** The AI sees the event's current functions and task titles, so it
  doesn't repeat them, and it may add tasks to an existing function ("Adds to Sangeet").
- **No assignees.** Who does what stays the planner's call; suggesting people is a later feature.
- **At most 12 new functions and 60 tasks per draft.** More is hard to review on a phone, and
  costs more of the day's quota.

## How it works

```
Plan tab: "Draft with AI"  ->  POST /events/{id}/plan-drafts {description}  ->  202 + job id
   worker: snapshot of the event -> prompt plan_draft v1 -> checks -> draft stored in the job
review screen /events/{id}/draft?job=...  (waits on the live "job" message, polls every 3 s)
   "Add to plan"  ->  POST /events/{id}/plan-drafts/{job_id}/apply {kept items, new names}
   one transaction: functions + tasks through the normal services, then back to the Plan tab
```

### 1. Asking for a draft

`POST /events/{event_id}/plan-drafts` with `{"description": "..."}` (10 to 1,500 characters).

- Planners only: a member gets 403, someone outside the team 404, as for every planner action.
- Answers 202 with the job (`GET /jobs/{id}` follows it). 503 when AI is off, 429 over a limit
  (from slice 1). The web hides the button when AI is off: a new `GET /ai` returns
  `{"enabled": true}`.
- The box says what's sent: *"This goes to Google's Gemini. Don't include phone numbers or
  anything private."*

### 2. The prompt (`app/ai/plan_draft.py`, version 1)

**What the model gets:** the event's name, dates and timezone; today's date; the description;
the existing functions (name, day, start and end time, venue) and up to 150 existing task titles.
Never emails, phone numbers or names of team members.

**What it must return** (Pydantic, sent to Gemini as the response schema):

```
functions: [{ ref: "f1", name, date: "YYYY-MM-DD", start: "HH:MM", end: "HH:MM", venue? }]
tasks:     [{ title, function?: "f1" or an existing function's name,
              priority: low|medium|high|urgent, est_minutes?, due_date?, due_time?, note? }]
```

- Times are **local to the event** ("18:00"), never UTC: that's how planners think and what
  models get right. The app converts them with the event's timezone, like typed times today.
- `note` (one sentence, optional) becomes the task's description: why it's needed.
- The system text tells it to plan like an experienced Indian event planner: concrete tasks
  someone can do, a sensible order (book early, confirm late), and no tasks that repeat
  existing ones.

**The prompt's own checks** (a failure gets the one repair from slice 1):

- Every function's date is inside the event's dates; start and end differ (an end before the
  start means "after midnight", as in the app).
- No new function has the name of an existing one; `function` refers to a new `ref` or an
  existing name.
- Due dates are between today and the event's last day.
- At most 12 functions and 60 tasks; no task title twice under the same function.

**Speed and size:** 60 tasks is about 6,000 output tokens. Slice 1's 30 s HTTP timeout is too
short for that, so this slice raises it to 90 s (and the overall limit to 100 s) and asks for
low "thinking". That still fits inside the 5 minutes after which a job counts as stuck.

### 3. The job

The handler takes a snapshot of the event in one short session, calls `generate()`, and stores
`{"draft": ..., "existing_functions": {name: id}, "prompt_version": 1}` as the job's result. If
the event was deleted meanwhile, the job fails with the new `error_code` `gone` and no call is
spent. `GET /events/{id}/plan-drafts/{job_id}` gives the draft with times already in UTC and links
resolved (`function_ref` for a new function, `function_id` for an existing one). The draft is only stored,
never applied.

### 4. The review screen (`/events/[eventId]/draft?job=<id>`)

Built in `web/src/app/events/[eventId]/draft/` and `web/src/components/ai/` (rules and words in
`web/src/lib/plan-draft.ts`, queries in `web/src/lib/queries/ai.ts`). As built: "Draft with AI"
opens a box on the Plan tab (planners, demo planners too, only when `GET /ai` says on); a failed
draft shows its reason with the description ready to send again; a used draft says so; ticking
a task of an unticked new function ticks the function back; task names grow to fit on a phone.

- **While waiting:** "Drafting your plan... this usually takes 10 to 30 seconds." Leaving and
  coming back works: the job id is in the URL.
- **If it fails,** plain words per `error_code`, for example "AI help has done enough for today.
  Try again after 1:30 pm." (from `retry_at`). Or: "The draft didn't come out right. Try again,
  or add a bit more detail."
- **The draft, day by day** (like the timeline): new functions marked **New**, tasks under the
  function they belong to (existing ones marked "Adds to Sangeet"), event-wide tasks last.
  Each task shows its title, due time ("Tue 14 Feb, 3:00 pm"), priority and note.
- **Tick boxes:** everything starts ticked. Unticking a function unticks its tasks.
- **Rename only:** tap a title to change it. Times, priority and the rest are changed after
  saving, in the screens that already exist. That keeps this screen small on a phone.
- **A sticky bar:** "Add 7 functions and 43 tasks to the plan" (big button), plus "Try again"
  (same description, editable) and "Throw away".

### 5. Adding it to the plan

`POST /events/{event_id}/plan-drafts/{job_id}/apply` with what was kept:
`{"functions": [{"ref": "f1", "name": "..."}], "tasks": [{"index": 3, "title": "..."}]}`.

- **Only the selection and new names come from the client.** Times, priorities and links are
  taken from the stored draft, so nothing the model wasn't checked on can slip in, and the
  apply request can't be used to send anything else.
- **All or nothing, in one transaction**, through the same code the normal create endpoints use
  (split into a part that adds and a part that commits). The activity log gets the usual
  `function.created` and `task.created` entries, each marked `source: "ai_draft"`, plus one
  `plan.draft_added` entry with the counts and prompt version. Live updates: one message for the
  event and one for its tasks, not 70.
- **Once only:** a new `jobs.used_at` column. A second apply is 409 ("Already added").
- **Checked again at apply:** if the event's dates changed so a function no longer fits, 409 with
  "The event's dates changed since this draft. Make a new one." If an existing function the
  draft adds to was deleted, its tasks become event-wide.
- Someone else's job is 404, a job that isn't done is 409. Answers with the counts; the web goes
  back to the Plan tab with "Added 7 functions and 43 tasks."

## Checking quality before building the screen

Done by slice 3's eval suite (`docs/ai.md`, "Evals"): the first live run of
`scripts/ai_eval.py` **needs your Gemini key** and about 10-16 of the day's calls. We read the
drafts in its report together and tune the prompt (still version 1, since nothing is recorded in
production yet).

## Tests

- **Prompt checks:** each rule above, with drafts that break it.
- **Requesting:** planner 202, member 403, outsider 404, AI off 503, too long or empty 422.
- **The handler, with the fake model:** a scripted draft becomes the job's result, and existing
  functions and titles reach the prompt.
- **Applying:**
  - only ticked items are created, with the new names;
  - times converted with the event's timezone;
  - all or nothing (a broken item creates nothing);
  - a second apply is 409;
  - someone else's job is 404, an unfinished one 409;
  - changed dates give 409, and a deleted function makes its tasks event-wide;
  - the activity entries are written;
  - one announcement for the event and one for its tasks.
- **Web:**
  - the waiting, failed and draft states;
  - unticking a function unticks its tasks;
  - renaming;
  - the apply request sends only the selection and the new names;
  - the button is hidden when AI is off and for members.

## Decisions (Niket took all four picks on 2026-12-19; the key is still to come)

1. **On an existing event only** (my pick), or also "new event from a description"? The second
   needs the AI to guess dates and a timezone, which the planner then has to check anyway.
2. **Can demo visitors add the draft to the plan,** not just see it? My pick: yes, as Arjun
   (co-planner). It shows the whole loop, the demo wedding is rebuilt every 6 hours, and the
   shared 30 calls a day limit how much they can add. If no, the button says "Create your own
   account to save this plan".
3. **Rename only on the review screen** (my pick), or full editing of times and priorities there
   too? Full editing roughly doubles the screen's work and is harder on a phone.
4. **Limits: 12 functions and 60 tasks per draft.** Enough for a 3-4 day wedding?
5. **Your Gemini key, for the quality check.** Ready when you are; it goes into your local `.env`
   only.
