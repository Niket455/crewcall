# CLAUDE.md — Event Ops App

## Working style
- Niket is the boss; Claude is the build assistant. Build everything from scratch, step by step.
- Discuss before big decisions. Ask questions when something is unclear.
- Push back honestly when an idea is weak or out of scope. Be practical, not academic.
- Explain the reasoning behind each design choice so Niket can defend it in interviews.
- Keep `backend/requirements.txt`, `backend/requirements-dev.txt`, `web/package.json` and `README.md` up to date in the same commit as the code that needs them.

## Project
AI-assisted operations app for event planners (e.g. a 3-day wedding). The planner breaks an event into functions and tasks, assigns them to team members, and tracks deadlines. Solo portfolio project showing AI engineering on top of a solid Python backend. Running cost: $0 until there are paying customers.

Full plan: https://claude.ai/artifact/TWo7NEh6k21xGB5GvuUiRU
Name: not decided (shortlist: Sutradhar, Crewcall, Cuebook, Baton).

## Stack (all free tier)
| Layer | Choice |
|---|---|
| Backend | Python + FastAPI on Render |
| Database | Supabase Postgres (only Postgres + pg_cron; auth and logic stay in FastAPI) |
| ORM / migrations | SQLAlchemy 2.1 (async) + psycopg 3 + Alembic (sync env) |
| Scheduler | pg_cron calls `/internal/scan` every minute (reminders, jobs; keeps Render and Supabase awake) |
| Job queue | Postgres `jobs` table with `SELECT ... FOR UPDATE SKIP LOCKED` (no Redis yet) |
| Real-time | WebSockets inside FastAPI, polling fallback |
| Web | Next.js + TypeScript on Vercel |
| Mobile (Stage 2) | Expo (React Native), same API |
| AI | Gemini free tier behind our own LLM wrapper |
| Quality | pytest, ruff, GitHub Actions CI |

## Data model
Workspace (owner) -> Team (join_code) -> TeamMember (role: planner|member, status: pending|approved)
Workspace -> Event (team_id, timezone) -> Function (start_at, end_at, venue) -> Task (priority, status, assignee_id, due_at, est_duration)
Plus: Comment, ActivityLog, Notification (dedupe_key), Job, AIGeneration (prompt_version, model, tokens, latency_ms).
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

## Phases (build order: 0, 1, 2, 3, 4, then 5, 6, 7 (order to confirm), then 8, 9)
0. Foundations: monorepo (`backend/`, `web/`), Docker Compose Postgres, `.env.example`, ruff, pytest, CI, requirements files, README.
1. Core backend: auth (access + refresh tokens), workspaces, teams, join + approval, events/functions/tasks, comments, activity log, permission tests.
2. Time engine: `/internal/scan` + pg_cron, reminders, at-risk, notifications with dedupe.
3. Web app: planner dashboard, timeline, task board, team management, member "My Tasks", notification center.
5. AI layer: LLM wrapper (retries, fallback, cost/latency logs), plan generator with review screen, Postgres job queue, versioned prompts, eval suite (~20 cases) in CI, daily briefing, task from a sentence.
4. Real-time: WebSockets with polling fallback.
6. Hardening: rate limits, pagination, indexes, structured logs, error tracking, security tests.
7. Ship: deploy, seed a 3-day wedding (~8 functions, ~120 tasks, 2 teams), demo accounts, README, demo video.
8. Stage 2 mobile app (Expo, push notifications).
9. Later: RAG over past events, assignee suggestions, task dependencies, ops copilot agent, attachments, WhatsApp.

## Current status
- Phase 0 done: FastAPI skeleton with /health, Postgres 17 in Docker Compose, ruff, pytest, CI.
- Phase 1 done (115 tests pass locally and in CI):
  - Auth: Argon2id via pwdlib; 15-min HS256 JWT access tokens; 30-day refresh tokens stored
    hashed and rotated per use, where reuse revokes the family; logout-all.
  - Workspaces, teams, join + approval, roles, rename/delete.
  - Events, functions and tasks; comments; activity log.
- Phase 2 done (time engine):
  - `notifications` table (kind `due_24h|due_2h|overdue`, `due_at` snapshot, unique `dedupe_key`
    = `kind:task:user:due_at`, `read_at`). `app/services/scan.py` `run_scan(session, now)`: one
    INSERT ... SELECT ... ON CONFLICT DO NOTHING per kind, guarded by an advisory xact lock.
  - Windows: 24h when due-24h <= now < due-2h; 2h when due-2h <= now < due; overdue when
    now >= due. Reminders go to the assignee; overdue also to approved planners (incl. owner). Unassigned tasks: none.
  - `POST /internal/scan` needs `X-Internal-Secret` = `INTERNAL_SECRET` (prod refuses dev value).
    Supabase setup: `infra/supabase/cron.sql` (pg_cron + pg_net + Vault), applied in Phase 7.
  - At-risk in `app/risk.py` (Python `task_risk` + SQL `risk_condition`, tested to agree);
    `TaskOut.risk`, `?risk=` filter. `blocked` counts as started. Never stored.
  - Notifications visible only while the user can still see the task (approved member AND
    planner or assignee). Endpoints: list, unread-count, `{id}/read`, read-all.
  - Agreed exception: scan inserts and mark-read write no activity_log entry.
- **Phase 3 (web app): done** (slices 1-7). Approved design:
  - Next.js App Router + TS in `web/`, TanStack Query, Tailwind + shadcn/ui, types generated from
    `web/openapi.json` (openapi-typescript; backend CI checks the file is current).
  - Auth: Next rewrites `/api/*` to FastAPI (same origin, no CORS). Refresh token in an httpOnly
    SameSite=Strict cookie set by Next route handlers `/session/{login,refresh,logout}`; access
    token in memory only. Backend auth unchanged (mobile uses JSON tokens).
  - Slices (one commit each): 1 scaffold+auth, 2 teams+manage, 3 events+timeline, 4 board+task
    drawer, 5 My Tasks, 6 dashboard, 7 notification bell + dev scan loop + dev seed.
  - Later: board drag-and-drop and a Playwright smoke test (Phase 6); visual polish pass.
  - Slice 3 done: planners (incl. owner) create/edit/delete events on the team's Events tab
    (`/teams/[id]/events/new`; delete needs the name typed) and functions on `/events/[id]`, a
    day-by-day timeline. Nothing is seeded. Times always show in the EVENT's timezone; calendar
    dates stay "YYYY-MM-DD" strings (helpers in `src/lib/event-time.ts`); an end time before the
    start means "ends after midnight". Members see the same pages read-only.
  - Slice 2 done: home (my teams, waiting requests, join by code, "Set up a team" that also
    creates the company/workspace), `/join/[code]` (signed out -> register, one-tap join),
    `/teams/[id]` (Events placeholder) and `/teams/[id]/people` (invite link + WhatsApp share,
    let in/decline, roles, remove, leave, owner rename/delete). Query hooks in
    `src/lib/queries/`, button rules in `src/lib/team-permissions.ts`, UI words in
    `src/lib/words.ts`. Dynamic routes: server `page.tsx` wraps a client screen in <Suspense>.
  - Slice 1 done: scaffold, session handlers, typed client (openapi-fetch), AuthProvider,
    login/register, web CI job. After any API change: `python scripts/export_openapi.py`
    (backend/) then `npm run gen:api` (web/); commit both files.
  - Next.js 16.5 here: read `web/node_modules/next/dist/docs/` before using an API (Cache
    Components is on; session-dependent UI is client-side and starts in a "loading" state).
  - Web commands (from `web/`): `npm run lint`, `npm run typecheck`, `npm test`, `npm run build`.
    `typecheck` runs `next typegen` first: globals like `LayoutProps` live in gitignored `.next/`.
  - **UI must be simple enough for non-tech-savvy helpers** (Niket's condition): members land on
    My Tasks with big Start / Done / Stuck buttons; plain words (To do / Doing / Stuck / Done,
    "Today, 3:00 pm", "Late"); colour plus a word, never colour alone; one-tap join links
    `/join/CODE`; phone first, large tap targets, labelled icons, undo for status changes.
  - Slice 4 done: `/events/[id]` has Plan / Tasks tabs (`?view=`; planners default to Plan,
    members to Tasks, labelled "My tasks"). Board: 4 status columns at >=1024px, else one list
    with status chips (default "Not done"); function + person filters, client-side on one
    `GET /events/{id}/tasks`. Card = stretched title button + one next-step button (Start / Done /
    Start again); Stuck only in the drawer. Status changes are optimistic with an Undo toast
    (`components/tasks/use-change-status.ts`). Drawer = shadcn Sheet at `?task=<id|new>`
    (pushState, so Back closes it; `src/lib/use-url-param.ts`): status buttons, details, planner
    edit/delete, comments, history (lazy). Edits PATCH only changed fields (`changedFields` in
    `src/lib/task-board.ts`). Words in `src/lib/task-words.ts`, rules in `task-permissions.ts`.
    `PageShell wide` + `<Narrow>` give the board room.
  - Slice 5 done: "My tasks" is the first section of `/` (`components/tasks/my-tasks.tsx`),
    grouped Late / Today / Coming up / No due time / Done (folded), in each event's timezone
    (`src/lib/my-tasks.ts`). `GET /tasks/mine` now returns `MyTaskOut` (TaskOut + event_name,
    event_timezone, team_id, team_name, function_name, my_role) from one joined query. Its
    drawer (shared `TaskSheet`) has status, details, comments, history; planners get "Open in
    the event to edit". `useSetTaskStatus()` patches both the event list and `taskKeys.mine`
    caches (`patchTask`); My Tasks polls every 60 s. Member view clicked through in a browser.
  - Slice 6 done (planner dashboard): `GET /teams/{id}/dashboard` (planners only; members 403,
    pending/outsiders 404) in `app/services/dashboard.py`, 5 queries however many events. Covers
    events not yet finished (ends_on >= today in the event's timezone). Per event: total, done,
    late, at_risk (excludes late), stuck, not_given_out (a task can be in several), plus done of
    total per function (all functions, event-wide tasks last as name null). `needs_attention`:
    max 20 + `needs_attention_total`; each task once under its most urgent reason, order late >
    stuck > at_risk > not_given_out; unassigned tasks only listed if due within 48 h. Web: the
    team Events tab (`team-events-screen.tsx`) shows planners "Needs you now"
    (`components/dashboard/needs-attention.tsx`) and an `EventProgress` block under each
    current event card; members see the old page and never request it. A row links to
    `/events/{id}?view=tasks&task={id}` (full planner drawer; Back returns). Polls every 60 s;
    task/event/function mutations invalidate `dashboardKeys.all`. Helpers in `src/lib/dashboard.ts`.
    `Section` now labels its `<section>` by its heading (a named region). `Meta` is exported from
    `task-card.tsx`. Planner view clicked through in a browser (desktop + phone).
  - No Prettier config in `web/`: never run `npx prettier` on existing files (it reflows them at
    80 columns). Hand-format to ~100 columns like the surrounding code.
  - Slice 7 done (alerts, scan loop, seed): `NotificationOut.event_timezone` added (the web
    words alerts itself; `message` kept for mobile). Header "Alerts" link with a red unread count
    (`useUnreadCount`, polls 60 s); `/notifications` page: Late / Due soon / Due within a day,
    "New" on unread, tap = mark read (optimistic) + open `/events/{id}?view=tasks&task={id}`,
    "Mark all as read". Words in `src/lib/notification-words.ts`, hooks in
    `src/lib/queries/notifications.ts`. `backend/scripts/dev_scan_loop.py` calls
    `POST /internal/scan` every minute (`--once`, `--every`, `--api`); kept outside FastAPI to
    mirror pg_cron and survive `--reload`. Seed: `app/dev_seed.py` (through the real services) +
    `backend/scripts/seed_dev.py [--reset]`; workspace "Sharma Weddings", teams "Wedding Crew"
    (wedding starts yesterday, 4 days, 8 functions, 108 tasks incl. some timed from now so every
    dashboard state exists) and "Small Events" (dinner in 6 days, 12 tasks); 11 users
    `<name>@seed.example.com`, password `SEED_PASSWORD` in `.env` (set locally, not in the repo).
    Refuses prod; `--reset` deletes only seed users and their workspaces.
  - Local test data (dev DB only): owner `asha.web-test@example.com`, planner
    `ravi.web-test@example.com` (passwords not stored in the repo; register fresh test users
    through the UI if unknown), team Decor, Niket's own event "Niket Wedding" (leave it alone),
    and "Slice 4 Test Event" with one task. Slice 5 added planner `tara.slice5@example.com`
    (owner of team "Slice 5 Crew") and member `mohan.slice5@example.com` with five tasks on
    "Slice 5 Test Wedding" (passwords not stored in the repo either). Slice 6 added a planner
    view for Mohan without logging out: Mohan owns workspace "Slice 6 Check Co" / team "Slice 6
    Dashboard Check" with planner `ravi.slice6@example.com` and event "Slice 6 Check Wedding"
    (14-16 Dec 2026, six tasks in every dashboard state). The seed (slice 7) now exists, so the
    Slice 4/5/6 test data can be deleted, but only once Niket says so.
  - Dev servers: `.claude/launch.json` configs "api" and "web"; Docker must be running. If
    another session already runs `next dev` in `web/`, a second one refuses to start: use :3000.
- **Phase 4 (real-time): done** (slices 1-4). Design approved by Niket (2026-12-15):
  - Hints, not data: `{"type":"change","topic",ids}`; clients refetch via REST. Flow: service ->
    `publish()` (pg NOTIFY `crewcall_changes`, before commit) -> `Listener` -> `Hub` -> `/ws`.
    Code in `app/realtime/` + `app/api/ws.py`. LISTEN needs Supabase port 5432, never 6543.
  - Slice 1 done (plumbing only, nothing publishes yet). First message logs in; close codes:
    4401 token bad/expired, 4429 over 10 sockets per user, 1013 listener down or slow client,
    1012 server stopping, 1008 protocol error. Listener down = all sockets closed and new ones
    refused, so an open socket always means live. Recipients are read from team membership at
    delivery. Never hold `SessionDep` in a WebSocket (it keeps a pool connection for its lifetime).
    `tests/test_ws.py` commits for real and truncates the test DB; all other tests roll back.
  - Slice 2 done: every write and the scan announce their change. All audience rules are in
    `app/services/announce.py` (table in README); tests in `tests/test_announce.py` (`heard`
    fixture records payloads and resolves recipients), incl. a guard that every service function
    with a `session.commit()` also calls `announce.` (auth.py exempt). No-op saves are silent.
    For slice 3: a missing id means "several" (`task` with only `team_id` = refresh all event
    boards; `team` without `team_id` = refresh all teams and workspaces). `task`, `event` and
    `team` changes must also refresh `notificationKeys.all`: reassigning, deleting or leaving
    hides old alerts, and no `notification` message is sent for that.
  - Slice 3 done (web client, `web/src/lib/live/`): `connection.ts` (`LiveConnection`, no React:
    backoff, 4401 -> refresh token and reconnect at once, 4429 -> 5 min, 60 s silence = dead,
    wakes on online/visible), `refresh.ts` (`staleKeys(change)` topic -> query keys; `Refresher`
    gathers 250 ms, holds while a mutation is pending, max 5 s), `status.ts` (`usePollInterval()`:
    60 s, or 5 min while live; use it for every polled query), `live-updates.tsx` (mounted in
    `Providers`). `ready` refetches everything on screen. `NEXT_PUBLIC_WS_URL` is fixed at build
    time; unset in production = polling only (set it in Phase 7). Checked in a browser as Mohan:
    changes showed in ~0.4 s, quick taps didn't flicker, recovered from a server restart.
  - Slice 4 done (living with changes under an open screen). Rules for new screens and forms:
    - Edit forms keep a snapshot of what they opened with and PATCH only what differs from it
      (`onlyChanged`, or `changedFields` for tasks). Never diff against the live query data: that
      silently undoes other people's changes (this was a real bug in the task form; event and
      function forms sent every field).
    - Use `blockingError(query)` (`lib/api/unwrap.ts`), never `query.isError`, to replace a
      screen: TanStack sets `isError` when a background refetch fails even though data is there.
    - `useGoneTask` words a task that vanishes while open. An unsent comment on it is lost.
    - `LiveStatus` note in the header after 10 s without a connection, only if it once worked.
    - Two-person check done (planner + helper side by side). Trick: `http://priya.localhost:3000`
      has its own cookies, so a second person can sign in without logging the first out
      (`127.0.0.1:3000` does not work: Next dev blocks its scripts).
- **Phase 5 (AI layer): skipped for now** (Niket's decision, 2026-12-15). It is the project's
  headline ("AI engineering on top of a solid backend"), so it comes back later, not never. When
  it does: start with a design proposal (LLM wrapper, Gemini free tier, jobs table, prompt
  versioning, eval suite) for Niket's approval before code.
- **Phase 7 (deploy): in progress** (approved by Niket 2026-12-15, before Phase 5).
  One commit per slice; commit/push only when asked.
  - Slices: 1 ready for hosting (done), 2 first deploy with the link not shared (Niket follows
    `docs/deploy.md`; add a live-check script; fix what breaks), 3 rate limits, 4 demo, 5 go
    public (full live tests, README link and screenshots, demo video script).
  - Slice 1 done: `render.yaml`, `web/vercel.json` (sin1), `docs/deploy.md`, cron history cleanup
    in `cron.sql`. Pool is a hard 5 (`DB_POOL_SIZE`) + 1 listener, because Supabase's free session
    pooler allows 15 and two servers overlap during a deploy; always one uvicorn worker. Argon2
    runs in its own 2 threads (64 MB each, 512 MB server) and login gives its DB connection back
    first. Prod config refuses the dev DB and port 6543, adds `sslmode=require`, and its errors
    hide the values. A Vercel build without `API_URL` fails. Rehearse a prod start on Windows with
    `uvicorn ... --loop asyncio:SelectorEventLoop` on a scratch database.
  - Decisions: everything in Singapore; never add a payment card; sign-up stays open, with a
    "don't enter real client data" note; the GitHub repo goes public in slice 5 after a scan of
    the whole history for secrets; Vercel may train on Hobby content, accepted for that reason.
  - Slice 3 (rate limits): `app/rate_limit.py` (in memory, one process): 10 wrong passwords per
    visitor+account and 100 logins per visitor in 15 min, 30 sign-ups per visitor per hour; 429 with
    `Retry-After`. `Visitor` in `api/deps.py` believes an address only with `WEB_PROXY_SECRET`
    (required in prod on both sides; same value in Render and Vercel), else everyone is "direct" and
    shares one count. Never use X-Forwarded-For: Render passes on fakes. Sign-up therefore goes
    through `/session/register`, not `/api`. IPv6 counts per /64. Slice 4's demo buttons need a
    limiter too: add it to `ALL_LIMITERS` so tests reset it.
  - Slice 4 plan: one shared demo, rebuilt every night by pg_cron through a secret-protected
    endpoint (the seed's dates go stale otherwise). Login page gets "Try as planner" / "Try as
    helper"; the password stays on the server. Demo accounts can create and edit tasks, change
    status and comment, but not delete or rename teams/events, change roles, remove people, rotate
    join codes or log out everywhere. `seed_dev.py` keeps refusing prod. Never reuse the local
    `SEED_PASSWORD` in public. Block public sign-ups on the demo email domain.
  - Creating the accounts and entering the secrets is Niket's part, not Claude's.
  - Slice 2 (online since 2026-12-15, link not shared): web `https://crewcall-omega.vercel.app`,
    API `https://crewcall-api-wjbf.onrender.com`, Supabase Postgres 17.12, both cron jobs running.
    `backend/scripts/live_check.py` passed 14 of 14 (login, refresh rotation and reuse, a live
    change, a reminder exactly once). It makes two accounts on the live site and prints the SQL
    that removes them: ask Niket before each run.
  - Found live: the close code of a WebSocket never arrives through Render (clients saw 1006 after
    20 s; the same command is fine locally, so probably their proxy). The server now says
    `{"type":"bye","code"}` first and the web client acts on that. Confirm it once deployed. Also,
    config refuses a `DATABASE_URL` without exactly one `@`.
  - Still to check live: the goodbye message, a redeploy ("Reconnecting…" clears), a cold start.
- **Local state (2026-12-15).** The untracked handbook PDF in the repo root is Niket's; never
  commit it.
  - Browser state: the in-app browser is signed in as `mohan@seed.example.com` (seed helper,
    password = `SEED_PASSWORD` in the local `.env`). Ask Niket before logging anyone out; for a
    second person use `http://priya.localhost:3000`.
  - Dev servers: Docker (Postgres) must be up. A uvicorn on :8000 and `next dev` on :3000 may
    still be running from earlier sessions; check before starting (`.claude/launch.json` configs
    "api" and "web"). Rebuild demo data any time with `python scripts/seed_dev.py --reset`
    (from `backend/`), and run `python scripts/dev_scan_loop.py` for alerts.
  - Waiting on Niket: whether to delete the old hand-made Slice 4/5/6 test data (listed under
    "Local test data" above), and the product name.
- Decided: team members can be co-planners (role `planner`). Open: product name.

## Code conventions
- Routes in `app/api` stay thin; logic in `app/services`; shapes in `app/schemas`.
- Services raise `app/errors.py` errors (NotFound/Forbidden/Conflict/InvalidInput); one
  handler in `main.py` maps them to HTTP.
- Permission checks only via `app/services/access.py`.
- Every write calls `activity.record(...)` before commit. Exceptions: the scan's notification
  inserts and marking notifications read (system output / personal inbox state).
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

## Dev environment (Niket's Windows machine)
- Python 3.13 venv at `backend\.venv`. Node 24 for `web/` (`npm run dev` on :3000, API on :8000).
- Docker Desktop: start it from the Start menu (it does not start with Windows), then run
  `docker compose up -d` from the repo root. `.env` exists locally (copied from `.env.example`).
- `gh` is signed in. Use `gh run list` / `gh run watch` to check CI after a push.
- Start uvicorn with `--reload` on Windows (psycopg async needs the selector event loop).
- When uvicorn is started from Claude's tools, `--reload` logs "Reloading..." but never restarts
  the worker, so :8000 keeps serving old code. Stop and start it after backend changes.
- PowerShell 5.1 mangles double quotes in `git commit -m` here-strings. Write the message to a
  file and use `git commit -F <file>`.
- Workflow: commit or push only when Niket asks. Commit messages end with a `Co-Authored-By` line.
