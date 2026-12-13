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
Phase 0 done (FastAPI skeleton with /health, Postgres 17 in Docker Compose, ruff, pytest, CI).
Phase 1 in progress: DB layer (async SQLAlchemy, Alembic), `users`, and auth done (Argon2id via
pwdlib, 15-min HS256 JWT access tokens, 30-day refresh tokens stored hashed, rotated per use,
reuse revokes the family). Workspaces, teams, join + approval, roles done. Events, functions
and tasks done. Comments, activity log, sign-out-everywhere, rename/delete workspace and team
done. Phase 1 code complete; needs a green CI run (DB tests only run in CI). Next: Phase 2.
Code layout: routes in `app/api` stay thin; logic in `app/services`; shapes in `app/schemas`.
Services raise `app/errors.py` errors (NotFound/Forbidden/Conflict); one handler maps them to HTTP.
Decided: team members can be co-planners (role `planner`).
Open: product name.
