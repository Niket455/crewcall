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
  app/            application code (config.py, db.py, models/)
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
