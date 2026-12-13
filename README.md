# Crewcall (working name)

AI-assisted operations app for event planners. A planner breaks an event (e.g. a 3-day wedding) into
functions and tasks, assigns them to team members, and tracks deadlines, with reminders, at-risk
detection and AI-drafted plans.

> Status: Phase 1 (core backend) in progress. See [CLAUDE.md](CLAUDE.md) for the full plan and phases.

## Stack

| Layer      | Choice                                   |
|------------|------------------------------------------|
| Backend    | Python 3.13 + FastAPI (Render)           |
| Database   | Postgres 17 (Supabase in prod, Docker locally) |
| ORM        | SQLAlchemy 2.1 async + psycopg 3, Alembic migrations |
| Web        | Next.js + TypeScript (Vercel), Phase 3   |
| AI         | Gemini behind our own LLM wrapper        |
| Quality    | pytest, ruff, GitHub Actions             |

## Repo layout

```
backend/          FastAPI app
  app/            application code
    api/          routes (thin) and shared dependencies (deps.py: session, current user)
    services/     business logic
    schemas/      Pydantic request/response models
    models/       SQLAlchemy tables
    security.py   password hashing and tokens
  migrations/     Alembic migration scripts
  tests/          pytest tests (run against real Postgres)
  alembic.ini            Alembic config (DB URL comes from .env, not this file)
  requirements.txt       runtime deps
  requirements-dev.txt   runtime + test/lint tools
  pyproject.toml         ruff + pytest config
web/              Next.js app (Phase 3)
docker/           Postgres init scripts (creates crewcall_test)
docker-compose.yml       local Postgres
.env.example             env vars template
.github/workflows/ci.yml lint, migration check and tests on every push/PR
```

## Local setup (Windows / PowerShell)

Prerequisites: Python 3.13, Git, Docker Desktop.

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

macOS/Linux: use `cp` and `source .venv/bin/activate` instead.

Windows note: always start uvicorn with `--reload` in development. On Windows that makes uvicorn
use the event loop psycopg's async mode needs; without it, database calls fail.

## Auth

| Endpoint | What it does |
|---|---|
| `POST /auth/register` | Create an account (`email`, `password` 8–128 chars, `full_name`) |
| `POST /auth/login` | Returns `access_token` (15 min) + `refresh_token` (30 days) |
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

## Comments and activity

- **Comments** (`/tasks/{id}/comments`, `/comments/{id}`): anyone who can see a task can read and
  add comments. Authors edit their own; authors or planners delete.
- **Activity log** (`/teams/{id}/activity`, `/events/{id}/activity`, `/tasks/{id}/activity`):
  append-only history of who did what, newest first, paged with `limit` and `before`. Written in
  the same transaction as each change. Team history is for planners; members see only the
  history of their own tasks.

## Database migrations

Run from `backend/`:

```powershell
alembic revision --autogenerate -m "add users table"   # after changing models; review the file!
alembic upgrade head                                     # apply
alembic downgrade -1                                     # undo the last one
alembic check                                            # fails if models and migrations differ
```

## Quality checks (same as CI)

Run from `backend/`:

```powershell
ruff check .          # lint
ruff format .         # auto-format (CI runs --check)
pytest                # tests; DB tests skip locally if Postgres is not running (never in CI)
```
