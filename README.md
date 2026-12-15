# Crewcall (working name)

AI-assisted operations app for event planners. A planner breaks an event (e.g. a 3-day wedding) into
functions and tasks, assigns them to team members, and tracks deadlines, with reminders, at-risk
detection and AI-drafted plans.

> **Status:** Phases 0-4 are done: the API (auth, teams, events, tasks, comments, activity log),
> the time engine (reminders, at-risk detection, notifications) and the web app (sign-in, teams,
> a day-by-day timeline, the task board, My Tasks, the planner dashboard and the Alerts bell),
> and live updates over WebSockets, all tested against real Postgres.
> See [CLAUDE.md](CLAUDE.md) for the full plan and the design rules.

## What works today

A complete REST API for:

- **Accounts:** register, log in, refresh, log out on one device or on all devices.
- **Workspaces and teams:** an owner runs several teams; people join with a code and a planner
  approves them. Roles: owner, co-planner, member.
- **Events → functions → tasks:** plan a multi-day event in its own timezone, split it into
  functions, and assign tasks with priority, status, due time and estimated duration.
- **Comments** on tasks and an **activity log** of every change.
- **Time engine:** a scan every minute sends reminders 24h and 2h before a deadline and when a
  task is overdue (each exactly once), and flags tasks that are at risk of running late.
- **A public demo:** "Try as planner" and "Try as helper" on the login page, no account needed.
- **Permissions** enforced in one place and covered by a test for each rule.

## Roadmap

| Phase | What | State |
|---|---|---|
| 0 | Foundations: repo, Postgres, lint, tests, CI | ✅ Done |
| 1 | Core backend: auth, teams, events/tasks, comments, activity log | ✅ Done |
| 2 | Time engine: scheduled scan, reminders, at-risk tasks, notifications | ✅ Done |
| 3 | Web app (Next.js): dashboard, timeline, task board, My Tasks, alerts | ✅ Done |
| 4 | Real-time updates (WebSockets, polling fallback) | ✅ Done |
| 5 | AI layer: plan generator with review, daily briefing, task from a sentence | Planned |
| 6 | Hardening: rate limits, pagination, indexes, logging, security tests | Planned |
| 7 | Ship: deploy, demo data (a 3-day wedding), demo video | In progress |
| 8 | Mobile app (Expo) with push notifications | Later |

## Stack

| Layer      | Choice                                   |
|------------|------------------------------------------|
| Backend    | Python 3.13 + FastAPI (Render)           |
| Database   | Postgres 17 (Supabase in prod, Docker locally) |
| ORM        | SQLAlchemy 2.1 async + psycopg 3, Alembic migrations |
| Web        | Next.js 16 + TypeScript (Vercel), TanStack Query, Tailwind + shadcn/ui |
| AI         | Gemini behind our own LLM wrapper        |
| Quality    | pytest, ruff, GitHub Actions             |

## Repo layout

```
backend/          FastAPI app
  app/            application code
    api/          routes (thin) and shared dependencies (deps.py: session, current user)
    services/     business logic; access.py holds every permission check, announce.py every
                  "who hears about this change" rule
    schemas/      Pydantic request/response models
    models/       SQLAlchemy tables
    realtime/     live updates: publish (NOTIFY), listener (LISTEN), hub (open sockets)
    security.py   password hashing and tokens
    demo.py       what the public demo's accounts may do
    errors.py     domain errors (not found / forbidden / conflict), mapped to HTTP in main.py
    timeutil.py   reads times without an offset in the event's timezone
    risk.py       the at-risk rule (Python for responses, SQL for filters)
  migrations/     Alembic migration scripts
  tests/          pytest tests (run against real Postgres)
  alembic.ini            Alembic config (DB URL comes from .env, not this file)
  requirements.txt       runtime deps
  requirements-dev.txt   runtime + test/lint tools
  pyproject.toml         ruff + pytest config
  scripts/        export_openapi.py: writes web/openapi.json (CI checks it is current)
web/              Next.js app
  src/app/        pages, plus /session/* route handlers (login, demo, register, refresh,
                  logout)
  src/lib/api/    typed API client; schema.d.ts is generated from openapi.json
  src/lib/auth/   session (access token in memory) and the AuthProvider
  src/lib/queries/ TanStack Query hooks, one file per area (teams, ...)
  src/lib/live/   the live connection, and which lists each change refreshes
  src/components/ shared UI; components/ui/ holds shadcn components (our own copies)
docs/deploy.md    how to put it online for $0, step by step
render.yaml       the API's hosting settings (Render); web/vercel.json has the web app's
docker/           Postgres init scripts (creates crewcall_test)
infra/supabase/   cron.sql: pg_cron jobs (the scan every minute, the demo every 6 hours, cleanup)
docker-compose.yml       local Postgres
.env.example             env vars template
.github/workflows/ci.yml lint, migration check and tests on every push/PR
```

## Local setup (Windows / PowerShell)

Prerequisites: Python 3.13, Git, Docker Desktop (running). Optional: GitHub CLI (`gh`) to check
CI from the terminal.

```powershell
# 1. Environment variables
Copy-Item .env.example .env

# 2. Start Postgres (creates the `crewcall` and `crewcall_test` databases on first run)
docker compose up -d

# 3. Backend
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt

# 4. Apply database migrations
alembic upgrade head

# 5. Run the API -> http://localhost:8000/health and http://localhost:8000/docs
uvicorn app.main:app --reload
```

Then the web app, in a second terminal (needs Node 24):

```powershell
cd web
npm install
npm run dev               # -> http://localhost:3000 (the API must be running on :8000)
```

The web app forwards `/api/*` to `API_URL` (default `http://localhost:8000`). To point it
elsewhere, put `API_URL=...` in `web/.env.local`. Live updates connect to `NEXT_PUBLIC_WS_URL`
(default `ws://localhost:8000/ws` with `npm run dev`). A production build has no default: set it to
`wss://<api host>/ws` **before building**, or the app only polls.

**Something to click around in.** Set `SEED_PASSWORD` (8+ characters) in `.env`, then from
`backend/`:

```powershell
python scripts/seed_dev.py           # "Sharma Weddings": 2 teams, a 4-day wedding, ~120 tasks
python scripts/seed_dev.py --reset   # throw the seed data away and build it again
python scripts/dev_scan_loop.py      # in its own terminal: reminders every minute, like pg_cron
```

The wedding starts yesterday whenever you seed it, so there are always done, late, at-risk, stuck
and unassigned tasks. Log in as `priya@seed.example.com` (owner, both teams),
`arjun@seed.example.com` (co-planner), `mohan@seed.example.com` (helper on both teams) or
`neha@seed.example.com` (still waiting to be let in), all with `SEED_PASSWORD`. Only
`@seed.example.com` users and their workspaces are ever deleted; the seed refuses to run in
production.

To try the demo buttons locally, build the demo with the API running (same wedding, own accounts):

```powershell
curl.exe -X POST http://localhost:8000/internal/demo/rebuild -H "X-Internal-Secret: dev-only-internal-secret-change-me-0123456789"
```

macOS/Linux: use `cp` and `source .venv/bin/activate` instead.

Day to day:

```powershell
docker compose up -d      # start Postgres (Docker Desktop must be running)
docker compose stop       # stop it; data is kept in the `pgdata` volume
docker compose down -v    # delete the database completely (fresh start)
gh run list --limit 5     # latest CI runs; `gh run watch` follows the current one
```

If `docker` is "not recognized", Docker Desktop's `resources\bin` folder is missing from your
PATH; add it and open a new terminal.

Windows note: always start uvicorn with `--reload` in development. On Windows that makes uvicorn
use the event loop psycopg's async mode needs; without it, database calls fail.

## Auth

| Endpoint | What it does |
|---|---|
| `POST /auth/register` | Create an account (`email`, `password` 8–128 chars, `full_name`) |
| `POST /auth/login` | Returns `access_token` (15 min) + `refresh_token` (30 days) |
| `POST /auth/demo` | The same tokens for a demo account (`role`: `planner` or `helper`), no password |
| `POST /auth/refresh` | Trade a refresh token for a new pair; the old one stops working |
| `POST /auth/logout` | Revoke this device's session |
| `POST /auth/logout-all` | Sign out on every device (needs the access token) |
| `GET /auth/me` | Current user; send `Authorization: Bearer <access_token>` |

- Passwords: Argon2id (`pwdlib`). Access tokens: HS256 JWT signed with `JWT_SECRET`.
- Refresh tokens are random, stored only as SHA-256 hashes, and rotated on every use. Replaying an
  already-used refresh token revokes that whole login session (stolen-token detection).
- Try it at http://localhost:8000/docs: log in, then click **Authorize** and paste the access token.

## Workspaces and teams

A **workspace** (e.g. a planning company) has **teams**. People join a team with its 8-character
join code; that creates a pending request a planner approves.

| Action | Owner | Planner | Member | Pending / outsider |
|---|:-:|:-:|:-:|:-:|
| See workspace, team, roster | ✅ | ✅ | ✅ | 404 |
| See join code and pending requests | ✅ | ✅ | – | 404 |
| Create teams | ✅ | 403 | 403 | 404 |
| Approve / reject requests, remove members | ✅ | ✅ | 403 | 404 |
| Rotate join code | ✅ | ✅ | 403 | 404 |
| Change roles, remove planners | ✅ | 403 | 403 | 404 |
| Rename / delete workspace or team | ✅ | 403 | 403 | 404 |
| Leave the team / cancel own request | – | ✅ | ✅ | ✅ (cancel) |

Endpoints: `/workspaces`, `/workspaces/{id}/teams`, `/teams` (my memberships), `/teams/join`,
`/teams/{id}`, `/teams/{id}/members`, `/teams/{id}/members/{membership_id}[/approve]`,
`/teams/{id}/join-code`. Full details at `/docs`.

## Events, functions and tasks

An **event** (a wedding) belongs to a team and has an IANA timezone. It has **functions**
(Mehendi, Sangeet, ...) with a venue and start/end time. A **task** belongs to the event and,
optionally, to one of its functions.

- **Time zones:** everything is stored in UTC. Send times with an offset (`...Z`, `...+05:30`), or
  without one to mean the event's local time (`2027-02-14T18:00` = 6 pm at the venue).
- **Planners** create and edit events, functions and tasks. **Members** can read events and
  functions, see only the tasks assigned to them (`GET /tasks/mine`), and change only their status.
- The assignee must be an approved member of the event's team. Removing someone from the team
  unassigns their tasks there. Deleting a function keeps its tasks on the event.

| Endpoint | What it does |
|---|---|
| `POST/GET /teams/{id}/events` | Create (planner) / list a team's events |
| `GET/PATCH/DELETE /events/{id}` | Read / edit / delete an event (edit and delete: planner) |
| `POST/GET /events/{id}/functions` | Add (planner) / list functions, in time order |
| `PATCH/DELETE /functions/{id}` | Edit / delete a function (planner) |
| `POST/GET /events/{id}/tasks` | Add (planner) / list tasks; filter by `function_id`, `status`, `assignee_id`, `risk` |
| `GET /tasks/mine` | My tasks across all my teams, each with its event name and timezone, team, function name and my role there |
| `GET/PATCH/DELETE /tasks/{id}` | Read / edit (members: status only) / delete (planner) |
| `GET /teams/{id}/dashboard` | Planners: per unfinished event, counts of late / at risk / stuck / not given out and done of total (also per function), plus the 20 most urgent tasks ("Needs you now") |

Task status: `todo`, `in_progress`, `blocked`, `done`. Priority: `low`, `medium`, `high`, `urgent`.

## Comments and activity

- **Comments** (`/tasks/{id}/comments`, `/comments/{id}`): anyone who can see a task can read and
  add comments. Authors edit their own (shown with `edited_at`); authors or planners delete.
- **Activity log** (`/teams/{id}/activity`, `/events/{id}/activity`, `/tasks/{id}/activity`):
  append-only history of who did what, newest first, paged with `limit` (max 200) and `before`
  (a `created_at` from the previous page).
  - Written in the same database transaction as each change, so the log never disagrees with
    the data.
  - Team history is for planners; members see only the history of their own tasks.
  - History outlives deletes: a deleted task or event keeps its entries.
  - Actions include `task.created`, `task.status_changed`, `task.assigned`, `task.updated`,
    `task.deleted`, `comment.added`, `event.*`, `function.*`, `member.join_requested`,
    `member.approved`, `member.role_changed`, `member.removed`, `member.left`, `team.created`,
    `team.renamed`, `team.join_code_rotated`.

## Time engine: reminders, at-risk, notifications

**Reminders.** `POST /internal/scan` checks every open, assigned task with a deadline and creates
the notifications that are due:

| Kind | When | Who |
|---|---|---|
| `due_24h` | from 24h to 2h before the deadline | assignee |
| `due_2h` | in the last 2h before the deadline | assignee |
| `overdue` | from the deadline on | assignee + the team's planners and owner |

- **Exactly once:** each notification has a unique `dedupe_key`
  (`kind:task:user:deadline`), and the scan inserts with `ON CONFLICT DO NOTHING`. Moving a
  deadline or reassigning a task starts fresh reminders; reopening a done task does not repeat old ones.
- **Windows, not exact minutes:** a missed scan is caught up by the next one. A task added 1 hour
  before its deadline gets only the 2h reminder.
- Done and unassigned tasks, and tasks with no deadline, get no reminders.
- The scan is protected by the `X-Internal-Secret` header (`INTERNAL_SECRET` env var). In
  production Supabase's pg_cron calls it every minute (`infra/supabase/cron.sql`). Locally,
  `python scripts/dev_scan_loop.py` (from `backend/`) does the same every minute, or once:

  ```powershell
  curl.exe -X POST http://localhost:8000/internal/scan -H "X-Internal-Secret: dev-only-internal-secret-change-me-0123456789"
  ```

**At risk.** Every task response has a `risk` field: `overdue`, `at_risk` or `null`.
A task is at risk when it is not done and either the time left is less than `est_minutes`, or it
is due within 2 hours and still `todo` (`blocked` counts as started). Computed on every read,
never stored. Filter with `GET /events/{id}/tasks?risk=at_risk` (or `overdue`).

**Notifications** (your own only; someone else's is a 404):

| Endpoint | What it does |
|---|---|
| `GET /notifications` | Newest first; `unread=true`, `limit`, `before` for paging |
| `GET /notifications/unread-count` | `{"unread": n}` for the bell badge |
| `POST /notifications/{id}/read` | Mark one read (idempotent) |
| `POST /notifications/read-all` | Mark all read |

Each notification carries a ready-made `message` with the time in the event's timezone, e.g.
"Due within 2 hours: Set up Sangeet stage (Sun 14 Feb, 15:00 IST)", plus `event_timezone` so an
app can word the time itself (the web app says "Late · Was due Today, 3:00 pm"). You see a notification only
while you can still see its task: leaving the team, being demoted, or the task being reassigned
hides it.

## Live updates (WebSocket)

When a planner gives out a task, it appears on the helper's phone by itself, usually in under a
second. If the live connection drops, the web app goes back to checking every minute.

```
service -> announce.*() -> publish() -> Postgres NOTIFY (on commit) -> listener -> hub -> /ws sockets
```

- **Messages say what changed, never the data:** `{"type":"change","topic":"task","task_id":...}`.
  The client refetches through the normal API, so permissions stay in one place and a lost or
  repeated message does no harm. Topics: `task`, `comment`, `event`, `team`, `notification`.
- **Postgres NOTIFY** is part of the transaction: a rolled-back change is never announced, and a
  client that refetches always sees the new data. It also works with several server processes,
  with no Redis. It needs a direct or session-mode connection (Supabase port 5432, not 6543).
- **Who hears it** is decided at delivery from the current team membership, so someone removed a
  moment ago is already out.
- **The rules** are all in `services/announce.py`, each with a test. A guard test fails if a
  service saves something without announcing it.

| Change | Topic | Who hears it |
|---|---|---|
| Task created, edited, moved, reassigned, deleted | `task` | Planners, the assignee, and whoever had it before |
| Comment added, edited, deleted | `comment` | Planners and the assignee |
| Event or function created, edited, deleted | `event` | The whole team |
| Approval, role change, removal, rename | `team` | The whole team and the person affected |
| Join request made, cancelled, declined; new join code | `team` | Planners (and the person asking) |
| Team or workspace deleted, workspace renamed | `team` | Everyone on its teams, and people waiting to join |
| Reminder created, or read on another device | `notification` | That person only |

Members never hear about someone else's task, not even its id. A change without an id means
"several": a `task` change with only a `team_id` says some of that team's tasks changed.

`GET /ws` protocol (JSON text):

| Step | Message |
|---|---|
| Client, first and only message (within 10 s) | `{"type":"auth","token":"<access token>"}` (not in the URL, which would be logged) |
| Server, logged in | `{"type":"ready"}`: now refetch, to catch up on anything missed |
| Server, per change | `{"type":"change","topic":...}` plus `team_id`, `event_id`, `task_id` where they apply |
| Server, after 25 s of silence | `{"type":"ping"}` |
| Server, just before it closes the socket | `{"type":"bye","code":4401}`: the close code below, because Render's proxy loses the real one |

| Close code | Meaning | Client should |
|---|---|---|
| 4401 | Token bad or expired (a socket lives as long as its access token) | Refresh the token, reconnect |
| 4429 | More than 10 sockets for this user | Keep polling |
| 1012, 1013 | Server restarting, or not receiving changes right now | Poll, retry with a growing delay |
| 1008 | Client broke the protocol | Fix the client |

If the listener loses the database it closes every socket and refuses new ones until it is back,
so an open socket always means live updates.

**In the web app** (`src/lib/live/`)

- One connection per tab while signed in (`connection.ts`). It reconnects after 1 s, 2 s, 4 s ...
  30 s, and at once when the network returns or the phone wakes up. 60 s of silence counts as dead.
- Each message marks the matching lists as stale (`refresh.ts`): those on screen refetch now, the
  rest when next opened. Bursts are gathered for 250 ms into one request per list.
- Refreshes wait until your own change is saved, so tapping Start then Done quickly never flickers.
- **Polling:** every minute without a connection; every 5 minutes with one, because "at risk"
  depends on the clock and no one writes it, so there is no message for it.
- **When something changes under an open screen:** forms keep what they showed when opened and
  send only the fields you changed, so saving never undoes someone else's change. A task that is
  deleted or given away while open says so, under its own name.
- **When a refresh fails**, the screen keeps what it had (and anything half-typed). Only "not
  found" or "not allowed" replaces it, since the person just lost access. After 10 s without a
  connection a small "Reconnecting… Updates may be late." appears.
- The browser connects to FastAPI directly (`NEXT_PUBLIC_WS_URL`), not through the `/api/*`
  rewrite, which isn't a documented way to carry WebSockets on Vercel.

## Web app

**Simple by design.** Many users are event helpers, not tech people, often on a phone at the
venue. So: big buttons and text (44px+ tap targets), plain words ("To do / Doing / Stuck /
Done", "Today, 3:00 pm"), a word next to every colour, and helpers land straight on their tasks.

**Screens so far**

| Screen | Who | What |
|---|---|---|
| `/login`, `/register` | everyone | Big fields, "Show" for passwords, errors in plain words |
| `/` | everyone | **My tasks** first (below), then your teams, requests waiting for approval, "Join a team" with a code, and "Set up a team" for planners |
| `/join/CODE` | everyone | The link planners share (e.g. on WhatsApp). Signed out: create an account first, then one tap to join |
| `/teams/[id]/people` | team | Invite link and code, let people in, roles, remove, leave; owner can rename or delete the team |
| `/teams/[id]` | team | The team's events; planners add new ones (`/teams/[id]/events/new`). Planners also get the dashboard (below) |
| `/events/[id]` | team | **Plan:** the event day by day, with its functions. **Tasks:** the task board (below) |
| `/notifications` | everyone | **Alerts**: "Late", "Due soon", "Due within a day", newest first, new ones marked "New". Tapping one marks it read and opens the task. The header's "Alerts 3" link shows the unread count |

**Planner dashboard** (on `/teams/[id]`, planners only)

- "Needs you now": late first, then stuck, at risk, and tasks nobody has yet that are due within
  two days. Each row opens the task on its event's board, drawer open, so the planner can
  reassign it or move its due time; Back returns to the list.
- Under each upcoming event: "Late 3 · Stuck 1 · Not given out 5" (zeros left out, colour plus a
  word), "42 of 60 done" with a bar, and "Progress by part" ("Sangeet: 8 of 12 done").
- One request per team (`GET /teams/{id}/dashboard`, a fixed 4 SQL queries) rather than one
  task list per event; "late" and "at risk" reuse the same SQL rule as the board's badges.

**Task board** (`/events/[id]?view=tasks`)

- Planners land on Plan, members on Tasks ("My tasks": the API only sends members their own).
- Desktop: four columns, To do / Doing / Stuck / Done. Phone: one list with big status chips
  ("Not done · 4"). Filters for part of the event and (planners) person; filtering happens in the
  browser on one cached list, so it's instant.
- Each card has one big next-step button (Start / Done / Start again) and shows "Late" or
  "At risk" as a word plus colour. Status changes show at once and come with an **Undo** toast,
  not an "Are you sure?" dialog.
- Tap a card for the task drawer (`?task=<id>`, so Back closes it): status buttons incl. Stuck,
  details, planner editing (only changed fields are sent, so the history stays clean),
  comments, and a plain-words history ("Asha gave it to Ravi").

**My tasks** (top of `/`)

- Everything given to me across teams and events, grouped **Late / Today / Coming up / No due
  time**, with **Done** folded away. "Today" is the event's day, in the event's timezone.
- Same cards as the board (event name added, "Who" left out), same Undo, and a drawer with
  status, details, comments and history. Planners get a link to edit the task in its event.
- `/tasks/mine` returns the event, team and function names with each task, so this screen is one
  request. A status change updates My Tasks and the event board together.

**How sign-in works**

- The browser only talks to the web app's own origin. Next.js forwards `/api/*` to FastAPI, so
  there is no CORS and no third-party cookie (the app and API live on different domains in
  production, and browsers block cross-site cookies more and more).
- The **refresh token** (30 days) is kept in an `httpOnly`, `SameSite=Strict` cookie that only
  the `/session/*` route handlers see. Page JavaScript can't read it, so an XSS bug can't steal it.
- The **access token** (15 min) lives only in memory. On page load, and on any 401, the app calls
  `/session/refresh` once and retries. Refreshes are serialised across tabs (Web Locks API):
  refresh tokens rotate, and two tabs refreshing with the same token at once would look like theft.
- The backend's JSON token API is unchanged, so the mobile app (Phase 8) uses it directly.

**API types.** `web/openapi.json` is exported from FastAPI (`python scripts/export_openapi.py` in
`backend/`) and turned into TypeScript with `npm run gen:api`. Both files are committed; CI fails
if either is stale, so an API change can't silently break the front end.

Run from `web/`:

```powershell
npm run dev          # dev server on :3000
npm run lint         # ESLint
npm run typecheck    # next typegen (route types), then tsc
npm test             # Vitest
npm run build        # production build
npm run gen:api      # regenerate src/lib/api/schema.d.ts after exporting openapi.json
```

## Database migrations

Run from `backend/`:

```powershell
alembic revision --autogenerate -m "add users table"   # after changing models; review the file!
alembic upgrade head                                     # apply
alembic downgrade -1                                     # undo the last one
alembic check                                            # fails if models and migrations differ
```

## Deployment

Supabase (Postgres + pg_cron), Render (API) and Vercel (web), all on free plans. The steps are in
[docs/deploy.md](docs/deploy.md). What the free plans shaped:

- **Few database connections.** Supabase's free pooler allows 15, and two API servers overlap
  during a deploy. Each opens at most 6 (`DB_POOL_SIZE` 5, plus the live-updates listener).
- **Two password checks at a time.** Argon2 takes 64 MB per check and the server has 512 MB, so a
  burst of logins waits its turn, without holding a database connection meanwhile.
- **Limits are counted in memory**, because there is one server process. See below.
- **Migrations run in the build**, so a broken one cancels the deploy.
- **Bad settings stop the deploy.** In production the API refuses dev secrets, the dev database and
  the pooler port that breaks live updates, and always encrypts its database connection.

### The public demo

One wedding, shared by everyone who taps "Try as planner" or "Try as helper".

- **Closed by default.** A demo account gets 403 for every change, except at endpoints marked
  `@demo_allowed`: add and edit tasks (status included), add and edit comments, mark alerts read. A
  test walks the API's own endpoint list, so a new endpoint can't open up unnoticed.
- **No password exists.** `POST /auth/demo` opens a session directly, and nobody can sign up with an
  `@demo.example.com` address.
- **Rebuilt every 6 hours** (`POST /internal/demo/rebuild`, called by pg_cron). Its dates are relative
  to the moment it is built; a once-a-day rebuild would leave a third of its tasks late by midnight.
- **One transaction.** Visitors see the old wedding until the new one is complete, and a failure
  keeps the old one. The people are kept, so nobody is signed out.
- **Strangers stay out.** The demo team's join code works for nobody, so no stranger's name shows up
  in front of every visitor.

### Limits on logins and sign-ups

| What | Limit | Counted per |
|---|---|---|
| Wrong passwords | 10 in 15 minutes | Visitor **and** account |
| All logins | 100 in 15 minutes | Visitor |
| New accounts | 30 in an hour | Visitor |
| Demo sign-ins | 20 in an hour | Visitor |
| Changes in the demo | 300 in an hour | All demo visitors together |

Over a limit, the API answers 429 with a `Retry-After` header and says how long to wait.

- **Nobody can lock you out.** Counting wrong passwords per account alone would let anyone block its
  owner by guessing badly. The price: someone with many addresses gets ten tries from each.
- **A visitor is an address, and addresses can be faked.** Render passes on any `X-Forwarded-For` a
  caller invents. So the API believes only the website's server, which sends the address Vercel saw
  together with a shared secret (`WEB_PROXY_SECRET`). All direct callers share one count.
- **The per-visitor limits are generous** because a crew on the venue's Wi-Fi is one address.

## Quality checks (same as CI)

Run from `backend/`:

```powershell
ruff check .          # lint
ruff format .         # auto-format (CI runs --check)
pytest                # tests; DB tests skip locally if Postgres is not running (never in CI)
```

How the tests work:

- They run against a **real Postgres** (`crewcall_test`), not SQLite or mocks, so constraints,
  cascades and time zones behave exactly as in production.
- The test database is migrated once per run; each test runs inside a transaction that is rolled
  back afterwards, so tests are isolated and fast. The exception is `tests/test_ws.py`: Postgres
  sends a NOTIFY only on a real commit, so it runs a real server and empties the tables after.
- Shared fixtures in `tests/conftest.py` build a team with an owner, a planner, a member, a
  pending user and an outsider, plus a sample wedding plan. Every permission rule has a test.
