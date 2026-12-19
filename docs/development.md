# Development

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
uvicorn app.main:app --reload --no-access-log
```

Logs are readable text locally (`INFO app.access request request_id=... route=/tasks/mine
status=200 ms=12.4`) and JSON in production (`LOG_FORMAT`). The app writes its own access line,
so `--no-access-log` only turns off uvicorn's duplicate one.

Error reports go to Sentry only with `SENTRY_DSN` (in `.env`) and `NEXT_PUBLIC_SENTRY_DSN` (in
`web/.env.local`). To see them, and the error pages, on purpose: the API's `GET /dev/error`
(answers 500 with a request id) and the web's `/dev/error` page ("Break this page"). Both exist
only in development.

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

**AI** is off by default. Put `AI_PROVIDER=fake` in `.env` to try AI work without a key (every
call gets a canned answer), or see [ai.md](ai.md) for a real Gemini key.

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
    ai/           the AI layer: model clients (Gemini, fake), prompts, limits, generate()
    worker.py     runs background jobs (services/jobs.py) inside the API process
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
  scripts/        export_openapi.py: writes web/openapi.json (CI checks it is current);
                  ai_smoke.py: one real Gemini call, by hand;
                  bench/: a big fake data set and EXPLAIN ANALYZE of the heavy queries
                  (scratch *_bench database only; see the top of seed.sql)
web/              Next.js app
  src/app/        pages, plus /session/* route handlers (login, demo, register, refresh,
                  logout)
  src/lib/api/    typed API client; schema.d.ts is generated from openapi.json
  src/lib/auth/   session (access token in memory) and the AuthProvider
  src/lib/queries/ TanStack Query hooks, one file per area (teams, ...)
  src/lib/live/   the live connection, and which lists each change refreshes
  src/components/ shared UI; components/ui/ holds shadcn components (our own copies)
  e2e/            Playwright smoke tests (playwright.config.ts; see "Browser tests" below)
docs/             api.md, web-app.md, ai.md, hosting.md, deploy.md (how to put it online for $0),
                  images/
CLAUDE.md         design rules and conventions
render.yaml       the API's hosting settings (Render); web/vercel.json has the web app's
docker/           Postgres init scripts (creates crewcall_test)
infra/supabase/   cron.sql: pg_cron jobs (the scan every minute, the demo every 6 hours, cleanup)
docker-compose.yml       local Postgres
.env.example             env vars template
.github/workflows/ci.yml lint, migration check, tests and browser tests on every push/PR
```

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

How the tests work:

- They run against a **real Postgres** (`crewcall_test`), not SQLite or mocks, so constraints,
  cascades and time zones behave exactly as in production.
- The test database is migrated once per run; each test runs inside a transaction that is rolled
  back afterwards, so tests are isolated and fast. The exception is `tests/test_ws.py`: Postgres
  sends a NOTIFY only on a real commit, so it runs a real server and empties the tables after.
- Shared fixtures in `tests/conftest.py` build a team with an owner, a planner, a member, a
  pending user and an outsider, plus a sample wedding plan. Every permission rule has a test.

## Browser tests (Playwright)

Six smoke tests in `web/e2e/` walk the main paths in Chromium, at phone size and desktop size
(dragging a card only at desktop size),
against a **production build** of the web app and a local API on a throwaway seeded database. In
CI that's the `e2e` job, and Render and Vercel deploy only when it's green. Why and what each test
proves: [phase-6-hardening.md](phase-6-hardening.md) section 6.

They never run against the live site: `web/playwright.config.ts` refuses any `E2E_BASE_URL` that
isn't `localhost` or `127.0.0.1`. They write to the database (tasks, statuses, alerts), so give
them their own: below, `crewcall_e2e`, with the API on :8001 and the web app on :3100, next to
your normal dev servers.

Run in Git Bash (Windows) or any shell on macOS/Linux, from the repo root, with Postgres up. The
empty Sentry variables keep test errors out of Sentry: they beat the DSNs in `.env` and
`web/.env.local` (PowerShell would delete an empty variable instead, so the files would win).

```bash
docker exec crewcall-db-1 psql -U crewcall -d postgres -c "create database crewcall_e2e"  # once
export DATABASE_URL=postgresql://crewcall:crewcall@localhost:5432/crewcall_e2e
export SEED_PASSWORD=e2e-only-seed-password SENTRY_DSN= NEXT_PUBLIC_SENTRY_DSN= AI_PROVIDER=off
export API_URL=http://localhost:8001 NEXT_PUBLIC_WS_URL=ws://localhost:8001/ws
export E2E_BASE_URL=http://localhost:3100

(cd backend && alembic upgrade head && python scripts/seed_dev.py --reset)
# Two more terminals, same exports. On Windows the API needs the selector event loop.
(cd backend && uvicorn app.main:app --port 8001 --no-access-log --loop asyncio:SelectorEventLoop)
(cd web && npm run build && npx next start -p 3100)

cd web
npx playwright install chromium   # once
npm run e2e                       # -g "planner" for one test; --headed to watch
npx playwright show-trace test-results/<test>/trace.zip   # after a failure
```

- Rebuild and restart the web app after changing its code: `next start` serves the last build.
- Every request comes from the same "visitor", and the API allows 100 logins per visitor in 15
  minutes. A run uses about 12. If tests start failing with 429 on `/auth/login`, restart the API.
- Selectors are roles and labels (`getByRole("button", { name: "Start" })`), the words a person
  reads, never CSS classes. No fixed sleeps: `expect(...)` waits up to 10 s for the screen.
