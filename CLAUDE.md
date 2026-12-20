# CLAUDE.md — Crewcall

Rules and design notes for anyone (or any coding assistant) working on this code.

## Project
An operations app for event planners (e.g. a 3-day wedding). The planner breaks an event into
functions and tasks, assigns them to team members, and tracks deadlines. FastAPI backend, Next.js web
app, everything on free hosting plans. An AI layer is partly built (checked on the real model, still
off on the live site); a mobile app is planned.

Keep the requirements files, `web/package.json`, `README.md` and `docs/` up to date in the same commit
as the code that needs them.

## Stack
| Layer | Choice |
|---|---|
| Backend | Python + FastAPI on Render |
| Database | Supabase Postgres (only Postgres + pg_cron; auth and logic stay in FastAPI) |
| ORM / migrations | SQLAlchemy 2.1 (async) + psycopg 3 + Alembic (sync env) |
| Scheduler | pg_cron calls `/internal/scan` every minute (reminders; keeps Render and Supabase awake) and `/internal/demo/rebuild` every 6 hours |
| Job queue | Postgres `jobs` table with `SELECT ... FOR UPDATE SKIP LOCKED`, worker inside the API (no Redis) |
| Real-time | WebSockets inside FastAPI, polling fallback |
| Web | Next.js + TypeScript on Vercel |
| Mobile (planned) | Expo (React Native), same API |
| AI | Gemini free tier (`google-genai`) behind our own wrapper, `app/ai/` (off unless `AI_PROVIDER` is set) |
| Errors | Sentry free plan, EU region (`sentry-sdk`, `@sentry/nextjs`); off unless a DSN is set |
| Quality | pytest, Vitest, Playwright (CI smoke test, gates deploys), ruff, GitHub Actions CI |

## Data model
Workspace (owner) -> Team (join_code) -> TeamMember (role: planner|member, status: pending|approved)
Workspace -> Event (team_id, timezone) -> Function (start_at, end_at, venue) -> Task (priority, status, assignee_id, due_at, est_duration)
Plus: Comment, ActivityLog, Notification (dedupe_key), Job (background work), AIGeneration (one row
per model call: prompt_version, model, tokens, latency_ms, outcome).
- One owner can run many teams; a user can be in many teams.
- Joining by code creates a pending request; a planner (or the owner) approves.
- Roles: workspace owner (everything in all its teams; auto-added to each team it creates as an
  approved planner, can't be removed or demoted); planner = co-planner of one team (plans events,
  approves/rejects requests, removes members, rotates join code); member (works on own tasks).
  Only the owner creates teams, changes roles and removes planners. Anyone may leave or cancel
  their own request, except the owner.
- Non-members (incl. pending) get 404 for a team, never 403; 403 is only for members lacking a role.
  All checks go through `app/services/access.py` (`get_team_access`, `get_visible_workspace`).
- Assignee must be an approved member of the event's team. Members see only their own tasks.
- A task always has `event_id`; `function_id` is optional (event-wide tasks allowed). The function
  must belong to the same event. Deleting a function moves its tasks to event level (SET NULL).
- Members read their team's events/functions, see only tasks assigned to them, and may change
  only `status` of those. Planners manage everything. Removing a member unassigns their tasks.
- Times sent without a UTC offset are read in the event's timezone (`app/timeutil.py`).
- Comments: whoever can see a task can read/add comments; authors edit their own; authors or
  planners delete.
- Activity log (`activity_log`, append-only): every write service calls `activity.record(...)`
  before its commit, so log and data share one transaction. Actions are dotted names
  (`task.status_changed`, `member.approved`, ...). Team log: planners only; event log: members
  see only entries about their own tasks. Deleted tasks/events keep their history.
- Ordering-sensitive timestamps (comments, activity) use `clock_timestamp()`, not `now()`.
- "Day" is not a table; it is the date of a function.
- All timestamps stored in UTC; each event has its own timezone.
- All primary keys are UUIDs (uuid4, generated in Python, `gen_random_uuid()` as DB fallback).
- Every table gets `created_at`/`updated_at` (timestamptz) via `TimestampMixin`.

## Key rules
- At risk = not done AND (time left < est_duration OR due within 2h and not started).
- Reminders at 24h and 2h before due, and on overdue; each exactly once via unique `dedupe_key`.
- AI output is validated with Pydantic and shown as a draft; only the planner's approval saves it.
- Every query is scoped by workspace/team membership; permission tests cover each rule.

## Phases
0 foundations, 1 core backend, 2 time engine, 3 web app, 4 real-time and 7 deploy are built. 5 AI layer:
slice 1 (wrapper, record, jobs, limits) is built; slices 2 (draft a plan) and 3 (evals) are built and evaluated
live (prompt v2), off on the live site; then task from a sentence and the daily briefing. 6 hardening is built
(all 6 slices: faster queries, paging, request ids + JSON logs, error tracking,
Playwright smoke test, board drag-and-drop).
Then 8 mobile app (Expo). Later: RAG over past events, assignee suggestions, task dependencies.

## Design notes by phase
- Phase 1 (core backend):
  - Auth: Argon2id via pwdlib; 15-min HS256 JWT access tokens; 30-day refresh tokens stored
    hashed and rotated per use, where reuse revokes the family; logout-all.
  - Workspaces, teams, join + approval, roles, rename/delete.
  - Events, functions and tasks; comments; activity log.
- Phase 2 (time engine):
  - `notifications` table (kind `due_24h|due_2h|overdue`, `due_at` snapshot, unique `dedupe_key`
    = `kind:task:user:due_at`, `read_at`). `app/services/scan.py` `run_scan(session, now)`: one
    INSERT ... SELECT ... ON CONFLICT DO NOTHING per kind, guarded by an advisory xact lock.
  - Windows: 24h when due-24h <= now < due-2h; 2h when due-2h <= now < due; overdue when
    due <= now < due+7d (catch-up window, Phase 6: without it forgotten tasks were re-checked
    every minute forever). Reminders go to the assignee; overdue also to approved planners (incl. owner). Unassigned tasks: none.
  - `POST /internal/scan` needs `X-Internal-Secret` = `INTERNAL_SECRET` (prod refuses dev value).
    Supabase setup: `infra/supabase/cron.sql` (pg_cron + pg_net + Vault).
  - At-risk in `app/risk.py` (Python `task_risk` + SQL `risk_condition`, tested to agree);
    `TaskOut.risk`, `?risk=` filter. `blocked` counts as started. Never stored.
  - Notifications visible only while the user can still see the task (approved member AND
    planner or assignee). Endpoints: list, unread-count, `{id}/read`, read-all.
  - Agreed exception: scan inserts and mark-read write no activity_log entry.
  - Alerts older than 60 days are deleted by `run_scan` (`OldAlerts`, at most once an hour,
    5000 per batch, before the inserts; in memory, so a restart just cleans once more).
- Phase 3 (web app):
  - Next.js App Router + TS in `web/`, TanStack Query, Tailwind + shadcn/ui, types generated from
    `web/openapi.json` (openapi-typescript; backend CI checks the file is current).
  - Auth: Next rewrites `/api/*` to FastAPI (same origin, no CORS). Refresh token in an httpOnly
    SameSite=Strict cookie set by Next route handlers `/session/{login,refresh,logout}`; access
    token in memory only. Backend auth unchanged (mobile uses JSON tokens).
  - Events and timeline: planners (incl. owner) create/edit/delete events on the team's Events tab
    (`/teams/[id]/events/new`; delete needs the name typed) and functions on `/events/[id]`, a
    day-by-day timeline. Times always show in the EVENT's timezone; calendar
    dates stay "YYYY-MM-DD" strings (helpers in `src/lib/event-time.ts`); an end time before the
    start means "ends after midnight". Members see the same pages read-only.
  - Teams: home (my teams, waiting requests, join by code, "Set up a team" that also
    creates the company/workspace), `/join/[code]` (signed out -> register, one-tap join),
    `/teams/[id]` (events) and `/teams/[id]/people` (invite link + WhatsApp share,
    let in/decline, roles, remove, leave, owner rename/delete). Query hooks in
    `src/lib/queries/`, button rules in `src/lib/team-permissions.ts`, UI words in
    `src/lib/words.ts`. Dynamic routes: server `page.tsx` wraps a client screen in <Suspense>.
  - After any API change: `python scripts/export_openapi.py`
    (backend/) then `npm run gen:api` (web/); commit both files.
  - Next.js 16.5 here: read `web/node_modules/next/dist/docs/` before using an API (Cache
    Components is on; session-dependent UI is client-side and starts in a "loading" state).
  - Web commands (from `web/`): `npm run lint`, `npm run typecheck`, `npm test`, `npm run build`,
    `npm run e2e` (needs a running API + production build; docs/development.md "Browser tests").
    `typecheck` runs `next typegen` first: globals like `LayoutProps` live in gitignored `.next/`.
  - **UI must be simple enough for non-tech-savvy helpers**: members land on
    My Tasks with big Start / Done / Stuck buttons; plain words (To do / Doing / Stuck / Done,
    "Today, 3:00 pm", "Late"); colour plus a word, never colour alone; one-tap join links
    `/join/CODE`; phone first, large tap targets, labelled icons, undo for status changes.
  - Task board: `/events/[id]` has Plan / Tasks tabs (`?view=`; planners default to Plan,
    members to Tasks, labelled "My tasks"). Board: 4 status columns at >=1024px, else one list
    with status chips (default "Not done"); function + person filters, client-side on one
    `GET /events/{id}/tasks`. Card = stretched title button + one next-step button (Start / Done /
    Start again); Stuck only in the drawer. Status changes are optimistic with an Undo toast
    (`components/tasks/use-change-status.ts`). Drawer = shadcn Sheet at `?task=<id|new>`
    (pushState, so Back closes it; `src/lib/use-url-param.ts`): status buttons, details, planner
    edit/delete, comments, history (lazy). Edits PATCH only changed fields (`changedFields` in
    `src/lib/task-board.ts`). Task form: due date + time both or neither; on a one-day event a
    picked time fills in the day (`onlyEventDay`), never up front (a name alone must save).
    Words in `src/lib/task-words.ts`, rules in `task-permissions.ts`.
    `PageShell wide` + `<Narrow>` give the board room.
  - "My tasks" is the first section of `/` (`components/tasks/my-tasks.tsx`),
    grouped Late / Today / Coming up / No due time / Done (folded), in each event's timezone
    (`src/lib/my-tasks.ts`). `GET /tasks/mine` returns `MyTaskOut` (TaskOut + event_name,
    event_timezone, team_id, team_name, function_name, my_role) from one joined query (open
    tasks; done ones are paged, see Phase 6 slice 2). Its
    drawer (shared `TaskSheet`) has status, details, comments, history; planners get "Open in
    the event to edit". `useSetTaskStatus()` patches the event list and both My Tasks
    caches (`patchTask`);
  - Planner dashboard: `GET /teams/{id}/dashboard` (planners only; members 403,
    pending/outsiders 404) in `app/services/dashboard.py`, 5 queries however many events. Covers
    events not yet finished (ends_on >= today in the event's timezone). Per event: total, done,
    late, at_risk (excludes late), stuck, not_given_out (a task can be in several), plus done of
    total per function (all functions, event-wide tasks last as name null). `needs_attention`:
    max 20 + `needs_attention_total`; each task once under its most urgent reason, order late >
    stuck > at_risk > not_given_out; unassigned tasks only listed if due within 48 h. Web: the
    team Events tab (`team-events-screen.tsx`) shows planners "Needs you now"
    (`components/dashboard/needs-attention.tsx`) and an `EventProgress` block under each
    current event card; members see the old page and never request it. A row links to
    `/events/{id}?view=tasks&task={id}` (full planner drawer; Back returns).
    Task/event/function mutations invalidate `dashboardKeys.all`. Helpers in `src/lib/dashboard.ts`.
    `Section` labels its `<section>` by its heading (a named region). `Meta` is exported from
    `task-card.tsx`.
  - No Prettier config in `web/`: never run `npx prettier` on existing files (it reflows them at
    80 columns). Hand-format to ~100 columns like the surrounding code.
  - Alerts, scan loop, seed: `NotificationOut.event_timezone` (the web
    words alerts itself; `message` kept for mobile). Header "Alerts" link with a red unread count
    (`useUnreadCount`); `/notifications` page: Late / Due soon / Due within a day,
    "New" on unread, tap = mark read (optimistic) + open `/events/{id}?view=tasks&task={id}`,
    "Mark all as read". Words in `src/lib/notification-words.ts`, hooks in
    `src/lib/queries/notifications.ts`. `backend/scripts/dev_scan_loop.py` calls
    `POST /internal/scan` every minute (`--once`, `--every`, `--api`); kept outside FastAPI to
    mirror pg_cron and survive `--reload`. Seed: `app/dev_seed.py` (through the real services) +
    `backend/scripts/seed_dev.py [--reset]`; workspace "Sharma Weddings", teams "Wedding Crew"
    (wedding starts yesterday, 4 days, 8 functions, 108 tasks incl. some timed from now so every
    dashboard state exists) and "Small Events" (dinner in 6 days, 12 tasks); 11 users
    `<name>@seed.example.com`, password `SEED_PASSWORD` in `.env`.
    Refuses prod; `--reset` deletes only seed users and their workspaces.
- Phase 4 (real-time):
  - Hints, not data: `{"type":"change","topic",ids}`; clients refetch via REST. Flow: service ->
    `publish()` (pg NOTIFY `crewcall_changes`, before commit) -> `Listener` -> `Hub` -> `/ws`.
    Code in `app/realtime/` + `app/api/ws.py`. LISTEN needs Supabase port 5432, never 6543.
  - Server: the first message logs in; close codes:
    4401 token bad/expired, 4429 over 10 sockets per user, 1013 listener down or slow client,
    1012 server stopping, 1008 protocol error. Listener down = all sockets closed and new ones
    refused, so an open socket always means live. Recipients are read from team membership at
    delivery. Never hold `SessionDep` in a WebSocket (it keeps a pool connection for its lifetime).
    `tests/test_ws.py` commits for real and truncates the test DB; all other tests roll back.
  - Every write and the scan announce their change. All audience rules are in
    `app/services/announce.py` (table in `docs/api.md`); tests in `tests/test_announce.py` (`heard`
    fixture records payloads and resolves recipients), incl. a guard that every service function
    with a `session.commit()` also calls `announce.` (auth.py exempt). No-op saves are silent.
    A missing id means "several" (`task` with only `team_id` = refresh all event
    boards; `team` without `team_id` = refresh all teams and workspaces). `task`, `event` and
    `team` changes must also refresh `notificationKeys.all`: reassigning, deleting or leaving
    hides old alerts, and no `notification` message is sent for that.
  - Web client (`web/src/lib/live/`): `connection.ts` (`LiveConnection`, no React:
    backoff, 4401 -> refresh token and reconnect at once, 4429 -> 5 min, 60 s silence = dead,
    wakes on online/visible), `refresh.ts` (`staleKeys(change)` topic -> query keys; `Refresher`
    gathers 250 ms, holds while a mutation is pending, max 5 s), `status.ts` (`usePollInterval()`:
    60 s, or 5 min while live; use it for every polled query), `live-updates.tsx` (mounted in
    `Providers`). `ready` refetches everything on screen. `NEXT_PUBLIC_WS_URL` is fixed at build
    time; unset in production = polling only.
  - Living with changes under an open screen. Rules for new screens and forms:
    - Edit forms keep a snapshot of what they opened with and PATCH only what differs from it
      (`onlyChanged`, or `changedFields` for tasks). Never diff against the live query data: that
      silently undoes other people's changes (this was a real bug in the task form; event and
      function forms sent every field).
    - Use `blockingError(query)` (`lib/api/unwrap.ts`), never `query.isError`, to replace a
      screen: TanStack sets `isError` when a background refetch fails even though data is there.
    - `useGoneTask` words a task that vanishes while open. An unsent comment on it is lost.
    - `LiveStatus` note in the header after 10 s without a connection, only if it once worked.
    - To test as two people side by side, open `http://priya.localhost:3000`: it has its own
      cookies, so a second person can sign in without logging the first out
      (`127.0.0.1:3000` does not work: Next dev blocks its scripts).
- Phase 7 (deploy; every push to `main` goes live once CI is green: Render via `checksPass`,
  Vercel via its Deployment Checks on `backend`, `web`, `e2e`):
  - Hosting: `render.yaml`, `web/vercel.json` (sin1), `docs/deploy.md`, cron history cleanup in
    `cron.sql`. Pool is a hard 5 (`DB_POOL_SIZE`) + 1 listener, because Supabase's free session
    pooler allows 15 and two servers overlap during a deploy; always one uvicorn worker. Argon2
    runs in its own 2 threads (64 MB each, 512 MB server) and login gives its DB connection back
    first. Prod config refuses dev secrets, the dev DB, port 6543 and a `DATABASE_URL` without
    exactly one `@`, adds `sslmode=require`, and its errors hide the values. A Vercel build without
    `API_URL` or `WEB_PROXY_SECRET` fails. Rehearse a prod start on Windows with
    `uvicorn ... --loop asyncio:SelectorEventLoop` on a scratch database.
  - A WebSocket's close code never arrives through Render (clients saw 1006 after 20 s;
    the same command is fine locally, so probably their proxy). So the server says
    `{"type":"bye","code"}` first and the web client acts on that; confirmed live (0.4 s).
  - Limits: `app/rate_limit.py` (in memory, one process): 10 wrong passwords per visitor+account
    and 100 logins per visitor in 15 min, 30 sign-ups per visitor per hour; 429 with `Retry-After`.
    `Visitor` in `api/deps.py` believes an address only with `WEB_PROXY_SECRET` (same value in
    Render and Vercel), else everyone is "direct" and shares one count. Never use
    X-Forwarded-For: Render passes on fakes. Sign-up therefore goes through `/session/register`,
    not `/api`. IPv6 counts per /64. In Vercel the secret is set for Production only, so a preview
    build (any other branch) would fail until it is added there too.
  - Demo: `app/demo.py`: an `@demo.example.com` account
    (`User.is_demo`, also in `/auth/me`) is refused every write unless the endpoint is marked
    `@demo_allowed` (create/edit task, add/edit comment, mark alerts read); `tests/test_demo.py`
    walks every endpoint, so opening a new one means editing its `ALLOWED` set too. Web:
    `useIsDemo()` hides buttons that would fail; do the same on new screens.
    - `POST /auth/demo` {role} signs in as Arjun (co-planner) or Mohan (helper); no password exists.
      Limits: `demo_sign_ins` 20/h per visitor, `demo_changes` 300/h for all visitors together.
    - `services/demo.py` `rebuild()` builds only the wedding (`Seeder` in `app/dev_seed.py`, shared
      with the dev seed) in one transaction, then deletes the old one; people and sessions stay.
      `session.info[SILENT]` mutes its announcements; it sends one at the end. ~2-3 s locally.
    - Every 6 hours, not nightly: after a day 33 of 108 tasks would be late.
    - On Render the rebuild takes about 7 s; the cron call waits 120 s.
    - Next keeps visited pages alive but hidden (Cache Components), state and typed text included.
      Login and sign-up therefore reset themselves when left; "Log out" goes to a plain `/login`.

- Phase 5 (AI layer; full description in `docs/ai.md`):
  - Slice 1, plumbing only (no user feature yet). `app/ai/`: `LLMClient` protocol (`client.py`,
    our own errors: RateLimited, QuotaExhausted, ProviderError(retryable), Refused,
    InvalidOutput), `GeminiClient` (the only importer of the SDK; SDK retries off, 90 s timeout;
    429 with a `PerDay` quota id = QuotaExhausted, else RateLimited with Google's `retryDelay`),
    `FakeClient` (scripted; with no script it returns the prompt's example), `Prompt` (versioned,
    `check()` for rules Pydantic can't express, fingerprints in `tests/test_ai_prompts.py`),
    `AIRunner.generate()` (daily limits -> pacer -> call (100 s) -> validate -> one repair ->
    record). `build_runner(settings)` in `app/ai/__init__.py`; `AI_PROVIDER` off|fake|gemini
    (prod refuses fake; gemini needs `GEMINI_API_KEY`).
  - `ai_generations`: one row per call, also failed ones; daily limits count it (midnight Pacific,
    Google's reset). `is_demo` for the demo's share. Words emptied after 30 days, jobs deleted
    after 30 days (`Worker.clean_up`, hourly).
  - Jobs: `services/jobs.py` (`enqueue` checks AI on, per-person hourly and daily limits -> 429
    `AILimitError` / 503 `AIUnavailableError`; `claim_next`, `finish`, `fail`, `retry_later`,
    `requeue_stale`; handlers via `@jobs.handles(kind)`), `app/worker.py` (`Worker`, started in
    `main.py`'s lifespan only when AI is on). Claim = short committed transaction with SKIP
    LOCKED; `attempts` is the claim ticket (finish only if unchanged); stale after 5 min; 3
    attempts; cancel gives the job back. `GET /jobs/{id}` owner only (else 404); live topic `job`
    with `job_id`, to the owner only (`announce.job_changed`).
  - `tests/conftest.py` `committed` fixture: real commits on a fixed pool of 3, test DB emptied
    afterwards; for code that opens its own sessions. `tests/ai_samples.py` has a sample prompt.
  - `scripts/ai_smoke.py`: one real Gemini call (needs the key); never in CI.
  - Logging: `main.py` sends `app.*` loggers to stderr at INFO; one `ai.call ...` line per call.
  - Slice 2, draft a plan (`docs/ai-plan-draft.md`; built and evaluated live). Prompt
    `app/ai/plan_draft.py` v2 (v1's eval: names leaked, too few tasks, late due times): input = event, today, description, existing functions and up to 150
    task titles (never people); output in event-local "YYYY-MM-DD"/"HH:MM" with refs `f1`...;
    `check()` words every rule for the repair, incl. a function's task due after its start (no
    time = `DEFAULT_DUE_TIME` 18:00) and any phone/email (`PHONE`, `EMAIL`; evals import all
    three); prompt says no names ("the caterer"), 4-8 tasks per function; max 12 functions, 60 tasks; temperature 0.4, low
    thinking, 16k output. `services/plan_drafts.py`: request (planner, 202), handler (snapshot in
    one short session, then the call; event gone = `JobGone` -> error `gone`), read (UTC, links
    resolved), apply (only selection + names from the client; one transaction via
    `events.add_function` / `tasks.add_task`, the commit-free halves of the create services;
    `source: "ai_draft"` + `plan.draft_added`; `jobs.used_at` = once only; `announce.tasks_added`
    = one planners-only message). `GET /ai` -> `{enabled}`. Both POSTs are `@demo_allowed`.
    `plan_drafts.today()` is patched in tests.
    Web: "Draft with AI" on the Plan tab (`components/ai/draft-request.tsx`, `isPlanner` and
    `useAIEnabled()`; demo planners too) -> `/events/[id]/draft?job=` (`draft-screen.tsx` +
    `components/ai/draft-review.tsx`): waiting (polls 3 s + live `job`), failed (`failureText`, form
    to retry), used, or the review (ticks + rename only, sticky "Add N ... to the plan").
    Rules in `src/lib/plan-draft.ts`; draft query key sits under `jobKeys.job(id)`.
  - Slice 3, evals (`docs/ai.md` "Evals" and "Results so far"; built, run live on v1 and v2). `backend/evals/`:
    `plan_draft.py` (Case with relative dates + `resolve(today)`, Expect, Recording, scorers
    valid / first_time / include / no_repeats / timing / size / privacy, `render_report`) and
    `cases/plan_draft/*.json` (8). `scripts/ai_eval.py [cases] [--record] [--fake]` -> report in
    `docs/evals/plan_draft_v<N>.md`; `--record` writes the answer into the case file.
    `tests/test_ai_evals.py` replays recordings (valid, no worse, applies with local times);
    `tests/test_ai_eval_scorers.py`. A new prompt version ships with its live report. A run
    with case names overwrites the whole report: rerun all cases for a full one.

- Phase 6 (hardening, built; design, numbers and decisions in `docs/phase-6-hardening.md`):
  - Slice 1, faster queries (built). Measured on a scratch `*_bench` database with
    `backend/scripts/bench/` (`seed.sql` ~280k tasks, `measure.py` = EXPLAIN ANALYZE of the real
    service SQL); both refuse any other database. Never add an index by guess: measure there.
  - "My teams first": queries across all of a person's teams read `access.get_my_teams()` (team
    id -> role) and pass the ids as values (`Event.team_id.in_(...)`), never a
    `team_members -> events` join: Postgres guesses team size from the average and walked a big
    team's every task. Used by `/tasks/mine`, unread count, alerts list and mark-read.
  - The alerts list starts from the person's own rows (`MATERIALIZED` CTE), then checks
    visibility. Partial indexes: `ix_tasks_open_assignee`, `ix_tasks_done_assignee`,
    `ix_notifications_unread_user`. No indexes on `activity_log.actor_id` / `comments.author_id`
    on purpose: they only help deleting users, which nothing does; add them with that feature.
  - Slice 2, paging (built). `GET /tasks/mine` = all open tasks (unpaged: the work in hand);
    `?done=true&limit&before=<completed_at>` = done tasks newest finished first. Comments:
    `limit` + `before`, newest page first, oldest first inside a page. Web: `useMyDoneTasks()` and
    `useComments()` are `useInfiniteQuery` ("Show more done tasks", "Show earlier comments");
    helpers in `src/lib/paging.ts`. The first done page loads with My Tasks (not on opening
    Done) so Undo stays instant. Keys: `taskKeys.mineOpen` / `mineDone` under the prefix
    `taskKeys.mine`; `patchTask` updates both; `mergeMyTasks` shows each task once.
  - Slice 3, request ids + logs (built). `app/request_ids.py`: pure ASGI `RequestIdMiddleware`
    (not BaseHTTPMiddleware): `X-Request-ID` kept only if `^[A-Za-z0-9-]{8,64}$`, else uuid4 hex;
    echoed as a header and in 500 bodies (`{"detail": "Something went wrong", "request_id"}`);
    one `app.access` line per request (method, route TEMPLATE, status, ms) and per accepted
    WebSocket (close_code, closed_by, seconds_open); unhandled errors on `app.errors`.
    `app/logs.py`: `LogContext` (mutable object in a contextvar: request_id, user_id, demo,
    job_id; `logs.set_user()` in `get_current_user` and the WS login; the worker sets the job's).
    The formatter writes only names in `logs.FIELDS`: a new field means adding it there, and it
    must be an id, number or template, never headers, cookies, tokens, emails, names, IPs, paths,
    query strings, bodies or AI text. JSON (prod default, `LOG_FORMAT`) writes an exception as
    type + stack only, never its message; prod refuses `text`. Uvicorn's handlers are replaced by
    ours and its `<address> - "WebSocket ..."` line is filtered out; uvicorn runs with
    `--no-access-log` (render.yaml, launch.json). Test lines with a handler that formats at emit
    time (the context is gone afterwards), as in `tests/test_request_ids.py`.
  - Slice 4, error reports + error pages + `/health/db` (built; details in design 5.6). Backend
    `app/error_reports.py`: Sentry only with `SENTRY_DSN`; `DATA_COLLECTION` turns off user info,
    cookies, headers (but user-agent), bodies, query strings, local variables, SQL values, AI
    text; `scrub()` (before_send) keeps method + user-agent, tags request_id/job_id/demo, user =
    uuid, extra only `logs.FIELDS`, hides `sqlalchemy`/`psycopg` exception text. Events come from
    error log lines (`event_level=ERROR`; `level=None` = no Sentry log store; `app.access` ignored
    via `ignore_logger_for_events`). sentry-sdk 3 renamed options: read its source before changing.
    `GET /health/db` (SELECT 1, 2 s, 503 `{"db":"down"}`, no error text); `/health` never touches
    the DB. Dev only: API `GET /dev/error`, web `/dev/error` ("Break this page").
    Web: `src/lib/error-reports.ts` (options with `dataCollection`, URL/breadcrumb scrubbing, no
    console/click breadcrumbs, `shortCode` = first 8 characters), `src/instrumentation*.ts` (init
    only with `NEXT_PUBLIC_SENTRY_DSN`; Node.js only, no edge), `withSentryConfig` (no upload, no
    release, no telemetry). `ErrorScreen` (`app/error.tsx`, `global-error.tsx`; props
    `{error: unknown, retry}` in Next 16.5) reports with its own `event_id` and shows its first 8
    characters (else Next's digest); `not-found.tsx`. `ApiError.requestId` is set for 5xx from the
    body or `X-Request-ID`, and `errorText` adds "Code: xxxxxxxx". Words in `PAGE_TROUBLE`.
  - Slice 5, Playwright smoke test (built; details in design 6.1). CI job `e2e`: Postgres
    service, migrations, `seed_dev.py` (`SEED_PASSWORD` a plain CI value), uvicorn on :8000 (waits
    for `/health/db`), `npm run build` + `npm start` on :3000, `npm run e2e`; on failure it prints
    both server logs and uploads `playwright-traces`. The job has no secrets: API and web run on
    their dev defaults. `web/playwright.config.ts` refuses any `E2E_BASE_URL` that isn't
    localhost/127.0.0.1; projects `phone` (Pixel 7) and `desktop`, Chromium only; `workers: 1`,
    one retry in CI, trace kept on failure. Tests in `web/e2e/smoke.spec.ts`, helpers in
    `support.ts`: each test makes its own uniquely named task through `/api` as Arjun, people
    come from the seed (Arjun planner, Mohan helper, Wedding Crew). Role/label selectors, no
    fixed sleeps. A run logs in ~12 times; the API allows 100 per visitor per 15 min, so locally
    restart the API on 429s. Local run: docs/development.md "Browser tests" (own database
    `crewcall_e2e`, API :8001, web :3100). Renaming a button or label that a test uses means
    editing the test in the same change.
  - Slice 6, board drag-and-drop (built; design 7.1). `@dnd-kit/core` 6 in
    `components/tasks/board-columns.tsx`, used by `task-board.tsx` only when wide (>= 1024 px).
    Columns are droppables (id = status), cards draggable only if `canChangeStatus`; a drop calls
    the same `change()` as the buttons; `dropStatus(task, overId)` in `src/lib/task-board.ts`
    decides (null = nothing). Mouse sensor (8 px) + touch sensor (250 ms hold), no keyboard
    sensor and no `attributes` spread (buttons and drawer cover the keyboard), `autoScroll`
    off (columns are full height; on, a tall card near the screen's bottom scrolled the page and
    the overlay drifted), overlay `bg-card` (the card's hover style is see-through). E2E test
    "a planner drags a card..." runs on `desktop` only.

## Code conventions
- Routes in `app/api` stay thin; logic in `app/services`; shapes in `app/schemas`.
- Services raise `app/errors.py` errors (NotFound/Forbidden/Conflict/InvalidInput); one
  handler in `main.py` maps them to HTTP.
- Permission checks only via `app/services/access.py`.
- Every write calls `activity.record(...)` before commit. Exceptions: the scan's notification
  inserts, marking notifications read, and job / `ai_generations` rows (system output, personal
  inbox state, system records). An approved AI draft is saved through the normal services.
- AI: only `app/ai/gemini.py` imports the SDK; everything else calls `AIRunner.generate()`. Never
  hold a database session across a model call. A changed prompt gets a new version.
- Every write also calls one of `app/services/announce.py`'s functions before commit (live
  updates). Deletes announce before the row goes.
- Models: `UUIDPrimaryKeyMixin` and `TimestampMixin` (from `app/models/base.py`, which also sets
  `eager_defaults`); enums via `text_enum` (VARCHAR + CHECK, not native ENUM). Export new models
  in `app/models/__init__.py`.
- Migrations: one per feature in `backend/migrations/versions/`, named `YYYY_MM_DD_HHMM-<rev>_<slug>.py`.
  With the local DB running, `alembic revision --autogenerate` works; always review the file,
  then run `alembic upgrade head` and `alembic check`.
- Tests: real Postgres. Shared fixtures in `tests/conftest.py`: `client`, `make_user`, `world`
  (owner/planner/member/pending/outsider on the Decor team) and `plan` (wedding event, Sangeet
  function, one task for the member, one for the planner). Add one test per permission rule.
- ruff line length 100. Run from `backend/`: `ruff check .`, `ruff format .`, `pytest`.

## Dev environment
- Python 3.13 venv at `backend/.venv`, Node 24, Docker for Postgres. Setup: `docs/development.md`.
- On Windows, start uvicorn with `--reload` (psycopg async needs the selector event loop).
