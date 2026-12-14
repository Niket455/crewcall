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

## Phases (build order: 0, 1, 2, 3, 5, 4, 6, 7, then 8, 9)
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
- **Phase 3 (web app): in progress.** Approved design:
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
  - **Next: slice 4 (task board + task drawer). Handoff notes:**
    - Start with a short design proposal for Niket's approval (no code first).
    - Backend is ready (Phase 1), so no API changes are expected:
      `POST/GET /events/{id}/tasks` (filters `function_id`, `status`, `assignee_id`, `risk`),
      `GET/PATCH/DELETE /tasks/{id}`, `GET /tasks/mine`; comments
      `POST/GET /tasks/{id}/comments`, `PATCH/DELETE /comments/{id}`; activity
      `GET /tasks/{id}/activity`. TaskCreate: title, description?, function_id? (none = whole
      event), assignee_id? (approved team member), priority (low|medium|high|urgent, default
      medium), due_at?, est_minutes?. Status: todo|in_progress|blocked|done. `TaskOut.risk`.
    - Rules the UI must mirror: members see only their own tasks and may change only `status`;
      planners do everything. Due times without an offset are read in the event's timezone
      (send local "YYYY-MM-DDTHH:MM", like functions in slice 3).
    - Likely shape: a "Tasks" view on `/events/[id]` (next to the timeline), grouped by status
      columns on desktop and a status filter on phones; tap a task to open a drawer (edit,
      assignee picker from `useMembers`, comments, history). Words: To do / Doing / Stuck / Done,
      "Late", "At risk" (colour plus word). Undo toast for status changes.
    - Reuse: `src/lib/queries/events.ts` pattern for a new `queries/tasks.ts`; `event-time.ts`
      for due dates; `ConfirmButton`, `PageShell`/`Panel`/`Section`, `FormField`, `errorText`.
    - Local test data (dev DB only): owner `asha.web-test@example.com`, planner
      `ravi.web-test@example.com` (password not stored in the repo; if unknown, register fresh
      test users through the UI), team Decor, and Niket's own event "Niket Wedding". No member-role test user yet: create one through the
      join link to check the read-only view.
    - Dev servers: `.claude/launch.json` configs "api" and "web"; Docker must be running.
- Decided: team members can be co-planners (role `planner`). Open: product name.

## Code conventions
- Routes in `app/api` stay thin; logic in `app/services`; shapes in `app/schemas`.
- Services raise `app/errors.py` errors (NotFound/Forbidden/Conflict/InvalidInput); one
  handler in `main.py` maps them to HTTP.
- Permission checks only via `app/services/access.py`.
- Every write calls `activity.record(...)` before commit. Exceptions: the scan's notification
  inserts and marking notifications read (system output / personal inbox state).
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
- PowerShell 5.1 mangles double quotes in `git commit -m` here-strings. Write the message to a
  file and use `git commit -F <file>`.
- Workflow: commit or push only when Niket asks. Commit messages end with a `Co-Authored-By` line.
