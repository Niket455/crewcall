# Crewcall (working name)

AI-assisted operations app for event planners. A planner breaks an event (e.g. a 3-day wedding) into
functions and tasks, assigns them to team members, and tracks deadlines, with reminders, at-risk
detection and AI-drafted plans.

> Status: Phase 0 (foundations). See [CLAUDE.md](CLAUDE.md) for the full plan and phases.

## Stack

| Layer      | Choice                                   |
|------------|------------------------------------------|
| Backend    | Python 3.13 + FastAPI (Render)           |
| Database   | Postgres 17 (Supabase in prod, Docker locally) |
| Web        | Next.js + TypeScript (Vercel), Phase 3   |
| AI         | Gemini behind our own LLM wrapper        |
| Quality    | pytest, ruff, GitHub Actions             |

## Repo layout

```
backend/          FastAPI app
  app/            application code
  tests/          pytest tests
  requirements.txt       runtime deps
  requirements-dev.txt   runtime + test/lint tools
  pyproject.toml         ruff + pytest config
web/              Next.js app (Phase 3)
docker-compose.yml       local Postgres
.env.example             env vars template
.github/workflows/ci.yml lint + tests on every push/PR
```

## Local setup (Windows / PowerShell)

Prerequisites: Python 3.13, Git, Docker Desktop.

```powershell
# 1. Environment variables
Copy-Item .env.example .env

# 2. Start Postgres
docker compose up -d

# 3. Backend
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt

# 4. Run the API -> http://localhost:8000/health and http://localhost:8000/docs
uvicorn app.main:app --reload
```

macOS/Linux: use `cp` and `source .venv/bin/activate` instead.

## Quality checks (same as CI)

Run from `backend/`:

```powershell
ruff check .          # lint
ruff format .         # auto-format (CI runs --check)
pytest                # tests
```
