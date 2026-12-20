# Crewcall

**Keeps an event crew on time.** A planner splits an event, like a four-day wedding, into functions and
tasks and gives them to the crew. Helpers see only their own tasks on their phone, with big Start, Done
and Stuck buttons. Crewcall sends reminders and shows the planner what needs attention first.

### [Try the live demo →](https://crewcall-omega.vercel.app/login)

No account needed: tap **Try as planner** or **Try as helper**. Open both in two browsers (one of them
private) and watch a task you give out appear on the helper's screen in about a second.

![The planner's task board, with To do, Doing, Stuck and Done columns](docs/images/board.webp)

| The planner's dashboard | A helper's phone | One task |
|---|---|---|
| ![Planner dashboard listing late tasks first](docs/images/dashboard.webp) | ![My tasks on a phone, grouped by Late and Today](docs/images/my-tasks-phone.webp) | ![A task with four big status buttons and comments](docs/images/task-phone.webp) |

## What it does

- **Plan:** events with their own timezone, split into functions (Mehendi, Sangeet, ...) and tasks with a
  person, due time, priority and time needed.
- **Run:** a task board for planners (drag cards between columns on a computer), "My tasks" for helpers,
  comments, and a history of every change.
- **Never miss a deadline:** reminders 24 and 2 hours before, and when a task is late. Tasks that can't be
  finished in the time left are marked "At risk" before they are late.
- **Live:** changes show up on everyone's screen by themselves. If the connection drops, the app checks
  every minute instead.
- **Teams:** people join with a link, a planner lets them in, and roles decide who sees and changes what.

## How it works

```mermaid
flowchart LR
    B["Browser"] -- "pages, /api, /session" --> N["Next.js on Vercel"]
    N -- "REST" --> F["FastAPI on Render"]
    B <-- "WebSocket: 'something changed'" --> F
    F -- "SQL + NOTIFY" --> P[("Postgres on Supabase")]
    P -- "LISTEN" --> F
    P -- "pg_cron: scan every minute" --> F
```

| Layer | Choice |
|---|---|
| Backend | Python 3.13, FastAPI, SQLAlchemy 2.1 (async), psycopg 3, Alembic |
| Database | Postgres 17, also used for scheduling (pg_cron) and live updates (LISTEN/NOTIFY) |
| Web | Next.js 16, TypeScript, TanStack Query, Tailwind, shadcn/ui |
| Quality | pytest against a real Postgres, Vitest, Playwright, ruff, ESLint, GitHub Actions |

## Data model

```mermaid
erDiagram
    workspaces ||--o{ teams : has
    teams ||--o{ team_members : "role + status"
    users ||--o{ team_members : joins
    teams ||--o{ events : runs
    events ||--o{ functions : "split into"
    events ||--o{ tasks : contains
    functions ||--o{ tasks : groups
    users ||--o{ tasks : "assigned to"
    tasks ||--o{ comments : has
    tasks ||--o{ notifications : "reminds about"
    users ||--o{ notifications : receives
    teams ||--o{ activity_log : records
    users ||--o{ refresh_tokens : "signs in with"
    users ||--o{ jobs : "starts (AI)"
    jobs ||--o{ ai_generations : produces
```

- `team_members` is unique per (team, person) and carries the role and whether the planner has let
  them in. Every read and write is checked against it.
- `notifications.dedupe_key` is unique. That is how a reminder is sent exactly once.
- `tasks.assignee_id` is indexed for "My tasks", and `notifications` has a partial index on unread
  rows for the bell count.

## Design choices worth a look

- **Reminders are sent exactly once, even if the scan runs twice or misses a minute.** Each reminder has a
  unique key and a time window instead of an exact minute, and the database refuses duplicates.
  [`scan.py`](backend/app/services/scan.py)
- **Live messages say what changed, never the data.** Browsers refetch through the normal API, so
  permissions live in one place, and a lost message does no harm. Postgres sends the message only if the
  change was saved, so there is no Redis. [`announce.py`](backend/app/services/announce.py)
- **Outsiders get 404, not 403.** A 403 would confirm that a team exists. Every permission check goes
  through one file, and each rule has a test. [`access.py`](backend/app/services/access.py)
- **A stolen refresh token stops working.** Tokens change on every use, and using an old one ends that
  login. Page scripts can't read it: it sits in an httpOnly cookie. [`auth.py`](backend/app/services/auth.py)
- **Saving a form never undoes someone else's change.** Forms remember what they opened with and send only
  the fields you changed. [`only-changed.ts`](web/src/lib/only-changed.ts)
- **The public demo is closed by default.** A test walks every endpoint, so a new one can't open up to
  strangers by accident. [`demo.py`](backend/app/demo.py)
- **A broken main screen can't go live.** Before every deploy, a real browser signs in as a helper and a
  planner on a throwaway copy of the app, at phone and desktop size, and walks the main paths, including
  a live update between two people. The API and the web app both wait for it.
  [`smoke.spec.ts`](web/e2e/smoke.spec.ts)
- **It runs for $0.** That means 15 database connections, 512 MB of memory and a tenth of a CPU, which
  shaped the connection pool, password hashing and deploys. [docs/hosting.md](docs/hosting.md)

## Run it yourself

You need Docker, Python 3.13 and Node 24. From the repo root, in PowerShell:

```powershell
Copy-Item .env.example .env
docker compose up -d
cd backend
python -m venv .venv; .venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
alembic upgrade head
uvicorn app.main:app --reload --no-access-log    # the API on :8000
```

Then, in a second terminal, the web app on http://localhost:3000:

```powershell
cd web
npm install
npm run dev
```

macOS and Linux commands, sample data and tests: [docs/development.md](docs/development.md).

## Read more

| | |
|---|---|
| [docs/api.md](docs/api.md) | Endpoints, roles, reminders and the live-updates protocol |
| [docs/web-app.md](docs/web-app.md) | Screens, sign-in and how the front end is put together |
| [docs/development.md](docs/development.md) | Setup, repo layout, migrations and tests |
| [docs/ai.md](docs/ai.md) | The AI layer: model wrapper, limits, background jobs, plan drafts, evals |
| [docs/hosting.md](docs/hosting.md) | What the free plans shaped, the public demo, limits |
| [docs/deploy.md](docs/deploy.md) | Putting it online, step by step |
| [CLAUDE.md](CLAUDE.md) | Design rules and conventions |

## What's next

- **AI help for planners.** Built, and switched off on the live site until it has run on the real model:
  "Draft with AI" writes a first plan from a short description, which the planner reviews (tick and
  rename) before anything is saved, with an eval suite that scores the model's drafts. Next: adding a
  task from a sentence, and a daily briefing.
- **A mobile app** with push notifications, on the same API.

## How it was built

A solo project, built step by step with Claude Code as the coding assistant. I set the requirements and
approved each design before it was built.
