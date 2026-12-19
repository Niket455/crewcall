# API and rules

What the backend does and why. Interactive docs run at `/docs` on a local server.

Every response carries an `X-Request-ID` header: the caller's own if it is 8-64 letters, digits or
dashes, otherwise a new one. An unexpected error answers 500 with
`{"detail": "Something went wrong", "request_id": "..."}`; that id finds the request's log lines
(`app/request_ids.py`, `app/logs.py`) and its Sentry report (`app/error_reports.py`).

`GET /health` says the server runs (Render restarts it when this fails, so it never touches the
database). `GET /health/db` says whether the database answers: `200 {"db": "ok", "ms": 3.1}` or
`503 {"db": "down"}`, within 2 seconds, with no error text.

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
| `GET /tasks/mine` | My open tasks across all my teams (all of them, soonest due first), each with its event name and timezone, team, function name and my role there. `done=true`: my done tasks instead, most recently finished first, paged with `limit` (default 50, max 200) and `before` (the last `completed_at` of the previous page) |
| `GET/PATCH/DELETE /tasks/{id}` | Read / edit (members: status only) / delete (planner) |
| `GET /teams/{id}/dashboard` | Planners: per unfinished event, counts of late / at risk / stuck / not given out and done of total (also per function), plus the 20 most urgent tasks ("Needs you now") |

Task status: `todo`, `in_progress`, `blocked`, `done`. Priority: `low`, `medium`, `high`, `urgent`.

## Comments and activity

- **Comments** (`/tasks/{id}/comments`, `/comments/{id}`): anyone who can see a task can read and
  add comments. Authors edit their own (shown with `edited_at`); authors or planners delete.
  The list returns the newest `limit` comments (default 50, max 200) older than `before`, oldest
  first inside the page; for earlier ones pass the first comment's `created_at` as `before`.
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
| `overdue` | from the deadline, for 7 days | assignee + the team's planners and owner |

- **Exactly once:** each notification has a unique `dedupe_key`
  (`kind:task:user:deadline`), and the scan inserts with `ON CONFLICT DO NOTHING`. Moving a
  deadline or reassigning a task starts fresh reminders; reopening a done task does not repeat old ones.
- **Windows, not exact minutes:** a missed scan is caught up by the next one. A task added 1 hour
  before its deadline gets only the 2h reminder. Overdue is caught up for 7 days; after that a
  forgotten open task is no longer checked every minute (the board still shows it as Late).
- **Old alerts are deleted** after 60 days, at most once an hour, by the scan itself.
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

## Background jobs (AI)

AI work runs as a background job (how it works: [ai.md](ai.md)). A feature's endpoint starts one
and answers 202 with its id.

| Endpoint | What it does |
|---|---|
| `GET /jobs/{id}` | `status` (`queued`, `running`, `done`, `failed`), `result` when done (always a draft), `error_code` and `retry_at` when failed. Only the person who asked; anyone else gets 404 |

Starting AI work can answer **503** (AI is switched off) or **429** with `Retry-After` (over a limit:
per person per hour, or the day's calls are used up). A failed job's `error_code`:
`limit_reached` (try again after `retry_at`), `busy`, `unavailable`, `refused`, `invalid_output`,
`gone` (what it was for was deleted), `internal`.

`GET /ai` (any signed-in user) says `{"enabled": true|false}`; apps hide AI buttons when it's off.

### Draft a plan with AI

Planners only (members 403, anyone else 404); a draft belongs to the planner who asked (others
404). Demo accounts may use both POSTs. Design: [ai-plan-draft.md](ai-plan-draft.md).

| Endpoint | What it does |
|---|---|
| `POST /events/{id}/plan-drafts` | `{description}` (10-1,500 characters) -> 202 with the draft's `job_id` and `status` |
| `GET /events/{id}/plan-drafts/{job_id}` | `status`, `error_code`, `retry_at`, `used`, and once done the new `functions` (`ref`, name, venue, `start_at`/`end_at` in UTC) and `tasks` (`index`, title, `function_ref` or `function_id`, priority, `est_minutes`, `due_at` in UTC, `note`) |
| `POST /events/{id}/plan-drafts/{job_id}/apply` | `{functions: [{ref, name}], tasks: [{index, title}]}`: what to keep, possibly renamed -> 201 with the counts |

"Add to plan" takes only the selection and names; everything else comes from the stored draft,
which passed the prompt's checks. It's all or nothing and once only (409 the second time, or
before the draft is done). 422 when the selection doesn't match the draft (an unknown item, or a
task whose new function isn't kept), 409 if the event's dates changed so a function no longer
fits. A task for an existing function that was deleted since becomes event-wide. Activity:
`function.created` / `task.created` with `source: "ai_draft"`, plus one `plan.draft_added`.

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
| Reminder created, read on another device, or deleted as old | `notification` | That person only |
| Background job queued, started, retried or finished | `job` | The person who asked only |
| AI draft added to the plan | `event`, then one `task` (no `task_id`) | The whole team; the tasks (all unassigned) planners only |

Members never hear about someone else's task, not even its id. A change without an id means
"several": a `task` change with only a `team_id` says some of that team's tasks changed.

`GET /ws` protocol (JSON text):

| Step | Message |
|---|---|
| Client, first and only message (within 10 s) | `{"type":"auth","token":"<access token>"}` (not in the URL, which would be logged) |
| Server, logged in | `{"type":"ready"}`: now refetch, to catch up on anything missed |
| Server, per change | `{"type":"change","topic":...}` plus `team_id`, `event_id`, `task_id`, `job_id` where they apply |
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
