# Phase 6: hardening (design proposal)

Status: **approved 2026-12-19 with every recommended pick (D1-D9).** Slices 1 (faster queries)
and 2 (paging) are built; slices 3-6 to come. Designed on `main` at fb68f32.

Phase 6 makes Crewcall hold up once real teams use it for months: queries that stay fast as data
piles up, lists that page, logs you can follow one request through, errors that reach us instead
of vanishing into a 500, and a browser test that catches a broken screen before it goes live.
Board drag-and-drop comes last.

Rules that still hold, and that every slice below keeps:

- $0, free plans only. No new paid service, no payment card anywhere.
- One uvicorn worker. Database pool a hard 5 + 1 listener connection.
- No Redis. Nothing that needs a second process.
- Every new endpoint goes into `tests/test_demo.py` `ALLOWED` or stays refused for demo visitors.
- Every write calls `activity.record(...)` and `announce.*` (the agreed exceptions stay as they are).
- Docs, `CLAUDE.md`, requirements files and `web/package.json` change in the same commit as the code.

---

## 1. The handover notes, checked again

`main` has not moved since the handover was written (still fb68f32), and the code matches it.
What I re-checked today:

| Handover note | Checked against the code | Still true? |
|---|---|---|
| Activity (3 routes) and alerts page with `limit` (default 50, max 200) + `before` | `api/comments.py`, `api/notifications.py`, `services/activity.py` `_page` | Yes |
| `/tasks/mine` returns every task ever given to the person, done ones too | `services/tasks.py` `list_my_tasks`: no limit, no status filter | Yes |
| `/tasks/{id}/comments` is not paged | `services/comments.py` `list_comments`: all rows, oldest first | Yes |
| Event, function, member, team, workspace lists unpaged but small | routes in `api/` | Yes |
| FK columns with no index: `activity_log.actor_id`, `comments.author_id`, `jobs.team_id` | `\d` on the dev database | Yes |
| Logs: plain text, 8 log calls, no request id | `main.py`, `grep logger.` | Yes (7 call sites + the formatter) |
| No error tracking, no web `error.tsx` / `not-found.tsx` | `web/src/app` | Yes |
| `/health` doesn't touch the database | `main.py` | Yes, and Render uses it as its health check (`render.yaml` `healthCheckPath: /health`) |

One thing the handover didn't say, found today: **there is no "delete my account" anywhere in the
API.** Users are only deleted by `seed_dev.py --reset`. That matters for the FK-index question
(section 2.4).

---

## 2. Measuring before deciding indexes

### 2.1 How I measured

- A **scratch database** `crewcall_bench` on the dev Postgres container (17.12, same as Supabase),
  migrated with `alembic upgrade head`. I used a separate database rather than the dev one so the
  fake data never mixes with the seed, Niket's own test events or the demo; it is dropped with one
  command when we're done.
- Seeded with plain SQL (`generate_series`), deliberately bigger than any real customer for years:

  | | Rows | Notes |
  |---|---:|---|
  | Teams | 501 | 1 big company + 500 small ones |
  | Users | 5,000 | |
  | Events | 2,400 | big team: 400 events over ~3 years, 10 not finished yet |
  | Tasks | 280,000 | big team: 200 per event (80,000) |
  | Open tasks with a due time | 50,470 | incl. 2% "forgotten" open tasks on finished events |
  | Alerts (notifications) | 424,494 | steady state: every reminder already sent, 95% read |
  | Activity log | 840,000 | 3 entries per task |
  | Comments | 70,300 | one task has 300 |
  | Database size | 581 MB | activity_log 270 MB, notifications 222 MB, tasks 62 MB |

  Two people to watch: a **busy helper** (8,000 tasks over 3 years, 15,715 alerts, 816 unread)
  and a **typical member** (491 tasks). The **owner** gets every overdue alert of the big team.
- I didn't hand-write the queries. A small script called the **real service functions**,
  recorded the SQL they sent (SQLAlchemy `before_cursor_execute`), then ran
  `EXPLAIN (ANALYZE, BUFFERS)` on each, with the same parameters, inside a savepoint that is
  rolled back. Times are the median of runs 2-5 (run 1 warms the cache).
- Caveat: this is a desktop machine. Supabase's free instance is a small shared one, so expect
  real numbers to be several times higher. What counts here is the *ratio* and the *shape* of
  each plan, not the absolute milliseconds.

### 2.2 What is slow today

| Query (real service code) | Who | Time | Verdict |
|---|---|---:|---|
| Dashboard, all 6 statements | owner, team with 400 events | **17.6 ms** total (largest: "Needs you now", 12.5 ms) | Fine. No change. |
| `/tasks/mine` | typical member (491 rows) | **54 ms** | Wrong plan, and returns old done tasks |
| `/tasks/mine` | busy helper (8,000 rows) | **85 ms** + 8,000 rows to the phone | Needs paging |
| Unread count (the red badge, polled) | owner | **441 ms** | Wrong plan |
| Unread count | busy helper | **100 ms** | Wrong plan |
| Alerts list, first page | owner | **464 ms** | Wrong plan |
| Comments, task with 300 | anyone | **2.4 ms** | Fine (paging is about payload) |
| Scan: `due_24h` / `due_2h` inserts | pg_cron, every minute | **1.7 ms / 0.4 ms** | Fine |
| Scan: `overdue` insert | pg_cron, every minute | **1,547 ms** (another run 2,489 ms) | **The worst one** |
| Delete a user (FK checks) | — | 428 ms (`activity_log.actor_id` 170 ms, `comments.author_id` 11 ms) | See 2.4 |

### 2.3 Why, and the fixes (with before/after numbers)

**a) The overdue scan re-checks every forgotten task, every minute, forever.**
The overdue window is "due <= now" with no lower end. Every open task that is past its deadline
(including ones on weddings that ended years ago and nobody closed) is selected again each minute
and bounced by `ON CONFLICT DO NOTHING`. In the run above: **36,060 conflict checks, 0 rows
inserted, ~1.5-2.5 s, every minute.** It grows with every task anyone forgets to close.

Fix: give overdue a **catch-up window**: fire while `due <= now < due + 7 days`. The index
`ix_tasks_open_due_at` then reads a narrow range. The selection step went from **25.7 ms to
0.16 ms**, and the conflict checks drop to "tasks that went overdue in the last week" (near zero).

- Why it's safe: the 7 days only exist to catch up after a missed scan (Render asleep, an outage).
  A scan outage longer than a week means bigger problems. The board and dashboard still show the
  task as Late forever; only the *alert* is not sent.
- One honest edge case: a planner who sets a due time more than 7 days in the past gets no
  overdue alert for it. That's arguably right (it's not news).
- This is a rule change (CLAUDE.md "Windows"), so it's decision D1.

**b) Wrong plans for "my tasks" and "my alerts": the planner guesses ~5 events per team.**
Both queries check "am I still an approved member of this task's team?" with a join
`team_members -> events -> tasks`. Postgres estimates how many events a team has from the
*average* (2,400 events / 501 teams = ~5). The big team has 400, so the planner picks a plan that
starts from the team and walks **all 80,000 of its tasks** (or all their alerts), instead of
starting from "rows that belong to this person" and checking membership afterwards. An index alone
does not fix this: I added the obvious partial index for unread alerts and the plan didn't change
(427 ms).

Fix: **"my teams first"**. One tiny query reads the person's approved memberships
(`team_id -> role`, usually 1-3 rows, ~0.1 ms), then the real query gets those ids as plain values
(`events.team_id = ANY(:my_teams)` and `... OR events.team_id = ANY(:teams_where_i_plan)`). With
literal values Postgres can use its per-value statistics (the big team is in its most-common-values
list), so it estimates correctly. Visibility rules don't change at all; they're just expressed as
values instead of a join. It goes in one helper in `services/access.py` (e.g.
`my_team_roles(session, user)`), so the rule still lives in one place.

Plus three partial indexes that match the new queries:

```sql
CREATE INDEX ix_notifications_unread_user ON notifications (user_id) WHERE read_at IS NULL;
CREATE INDEX ix_tasks_open_assignee ON tasks (assignee_id, due_at) WHERE status <> 'done';
CREATE INDEX ix_tasks_done_assignee ON tasks (assignee_id, completed_at DESC, id DESC) WHERE status = 'done';
```

| Query | Today | "My teams first", no new index | + the indexes |
|---|---:|---:|---:|
| My open tasks, busy helper (147 rows) | 85 ms (all 8,000) | 3.8 ms | **1.0 ms** |
| My open tasks, typical (25 rows) | 54 ms (all 491) | 9.1 ms | **0.5 ms** |
| My done tasks, first 50, busy | — | 35 ms | **0.5 ms** |
| My done tasks, first 50, typical | — | 5.6 ms | **1.0 ms** |
| Unread count, owner | 441 ms | 6-7 ms | **3-5 ms** |
| Unread count, busy (816 unread) | 100 ms | 65 ms | **30 ms** |

Why partial indexes: each one only holds the rows its query asks about (open tasks, done tasks,
unread alerts), so they stay small and cheap to update, and the "done" one is already in the order
the page needs, so the database reads 50 entries and stops.

**c) The alerts list needs one more step: alerts pile up forever.**
"My teams first" didn't fix the list (237-283 ms): to sort *all* of a person's visible alerts by
time it still has to touch them all. Starting from the person's own alerts (a `MATERIALIZED` CTE
on `notifications.user_id`, then the membership check by primary keys) gets the owner to **31 ms**,
but the busy helper with 15,715 alerts from 3 years is still **125-147 ms**. Nobody needs a
"due in 2 hours" alert from 2024.

Fix: **delete alerts older than 60 days** (decision D2). With that limit the same query takes
**3.7 ms** (owner) and **11-16 ms** (busy helper, 800 alerts). It also keeps the second-biggest table
small: alerts were 222 MB of the 581 MB here, and Supabase's free plan caps database size (I didn't
re-check the number today; slice 1 checks it on Supabase's pricing page and writes it into
`docs/hosting.md`).

Where the clean-up runs: **not** in the AI worker (that only starts when AI is on). It goes in
`run_scan`: at most once an hour (an in-memory "last cleaned" time), one
`DELETE ... WHERE created_at < now() - 60 days`, in batches of a few thousand. No SQL for Niket to
run, no new cron job.

### 2.4 Foreign keys without an index: measured, and the answer is "not now"

Postgres checks every referencing table when a parent row is deleted. Without an index that's a
full scan:

| Column | Delete one user today | With an index |
|---|---:|---:|
| `activity_log.actor_id` (840k rows) | 170 ms | ~0 |
| `comments.author_id` (70k rows) | 11 ms | ~0 |
| whole delete | 428 ms | 12 ms |
| `jobs.team_id` | jobs are deleted after 30 days, so the table stays tiny | — |

But **nothing in the product deletes users** (only the dev seed's `--reset`), and deleting a team
already cascades through far bigger work. An index on `activity_log.actor_id` would cost space and
a little time on every history write (the most-written table), to speed up something that never
happens. Recommendation: **don't add them now**; add them in the same commit as a future "delete my
account" feature. That's decision D5. Putting this in the doc is the point: "we measured it, and
decided not to" is a better answer than adding indexes by habit.

### 2.5 What slice 1 keeps

The seeding SQL and the measuring script are `backend/scripts/bench/` (`seed.sql`, `measure.py`;
both refuse any database whose name doesn't end in `_bench`), so the numbers can be re-run after
any change. They are not run in CI (too slow, and timings on CI machines are noise).

### 2.6 After slice 1 (same data, `scripts/bench/measure.py`, 2026-12-19)

| Query | Before | After slice 1 | After the 60-day clean-up |
|---|---:|---:|---:|
| Unread count, owner | 441 ms | **1.5 ms** | 0.4 ms |
| Unread count, busy helper | 100 ms | **7.4 ms** | 3.3 ms |
| Alerts list, first page, owner | 464 ms | **34 ms** | 4.7 ms |
| Alerts list, first page, busy helper (15,715 alerts) | — | 99 ms | **16.7 ms** |
| `/tasks/mine`, typical member | 54 ms | **3.9 ms** | |
| `/tasks/mine`, busy helper (still all 8,000 rows; slice 2 splits it) | 85 ms | 39 ms | |
| Scan: `overdue` insert | 1,547-2,489 ms | **48 ms** | |
| Scan: clean-up, one batch of 5,000 (at most hourly) | — | 152 ms | |
| Dashboard, all statements | 17.6 ms | 20.9 ms (no change; noise) | |
| Comments, 300 on a task | 2.4 ms | 2.8 ms (no change) | |

The overdue scan still checks the tasks that went overdue *in the last week* (here: every open
task of the 10 current weddings, times 10 planners), which is the work it should do.

What was built, beyond the design: the clean-up runs **before** the scan's inserts, so it can
never touch rows the same scan just added. The scan also announces a `notification` change to
the people whose alerts were cleared (an unread count can drop).

---

## 3. Paging `/tasks/mine` and comments

Same style as the existing paged lists: `limit` (1-200, default 50) + `before` (a timestamp,
"give me entries older than this"), newest first.

### 3.1 `/tasks/mine`

Split by what the screen needs:

- `GET /tasks/mine` (default `done=false`): **all open tasks** (not done), not paged. These are the
  work in flight. The My tasks screen groups them into Late / Today / Coming up / No due time, and
  that grouping needs all of them; the busy helper in the measurement has 147. Unchanged shape
  (`MyTaskOut`), unchanged sort.
- `GET /tasks/mine?done=true&limit=50&before=<completed_at>`: **done tasks, newest finished
  first**, one page at a time. `completed_at` is set from the app clock with microseconds, so two
  tasks of one person finishing at the same microsecond is not a real risk; the same holds for the
  existing `before` lists.

Web (`components/tasks/my-tasks.tsx`, `src/lib/my-tasks.ts`, `src/lib/queries/tasks.ts`):

- `useMyTasks()` loads open tasks as today. A new `useMyDoneTasks()` (`useInfiniteQuery`) loads
  done tasks 50 at a time, with a big **Show more done tasks** button at the bottom of the folded
  **Done** group. The heading counts what's loaded, with a "+" while there are more ("Done · 50+").
  - *Changed while building:* the first done page loads **with the screen**, not when Done is
    opened. Otherwise a task marked Done leaves every loaded list at the next refetch (~250 ms
    later, through the live update), and Undo could no longer show its change at once. One more
    request of at most 50 rows (0.45 ms for the busy helper) is the price.
- Status changes stay optimistic with Undo. `mergeMyTasks` (`src/lib/my-tasks.ts`) joins the open
  list and the loaded done pages by id, so a task marked Done moves into the Done group at once
  and Undo moves it back. `patchTask` updates both caches (`taskKeys.mineOpen`,
  `taskKeys.mineDone`); `taskKeys.mine` is their common prefix, so every existing
  `invalidateQueries(taskKeys.mine)` and the live-update rules (`staleKeys()`) refresh both
  without changes.
- During the ~3 minutes between Vercel and Render deploying, an old web page talking to the new
  API would show no done tasks; nothing breaks. (Mobile isn't built, so there's no old app to keep
  compatible.)

### 3.2 Comments

- `GET /tasks/{id}/comments?limit=50&before=<created_at>` returns the **newest 50 comments older
  than `before`**, still **oldest first inside the page**, so a page reads like a conversation and
  the current web keeps working during a deploy.
- Web (task drawer, shared `TaskSheet`): `useInfiniteQuery`; a **Show earlier comments** button
  at the top of the list when the last page was full (`nextBefore` / `olderPagesFirst` in
  `src/lib/paging.ts`). Adding, editing and deleting a comment
  invalidate the query as today (TanStack refetches the loaded pages).
- Honest note: comments are fast today (2.4 ms for 300). This is about not sending a long thread
  to a phone and about having a limit at all, so it's cheap insurance, not a fix.

### 3.3 Tests

Backend: paging boundaries (exactly `limit`, `before` excludes the boundary row, empty last page),
open vs done split, a task that is reopened moves back, visibility unchanged (a removed member sees
nothing; the existing permission tests must pass untouched), demo `ALLOWED` unchanged (reads only).
Web: unit tests for the merge/grouping in `my-tasks.ts`, the drawer's "Show earlier" state.

### 3.4 After slice 2 (built 2026-12-19)

Measured on the same bench data (`scripts/bench/measure.py`):

| `/tasks/mine` | Before (all tasks, slice 1) | Open tasks | Done, first 50 |
|---|---:|---:|---:|
| Busy helper (8,000 tasks, 147 open) | 39 ms, 8,000 rows | **1.1 ms**, 147 rows | **0.45 ms** |
| Typical member (491 tasks, 25 open) | 3.9 ms, 491 rows | **0.5 ms**, 25 rows | **2.2 ms** |

Comments: 2.7 ms for the newest 50 of 300 (was 2.4 ms for all 300; the gain is the payload).

Tested: backend (open/done split, reopen moves back, done paging boundaries, comment pages in
reading order, `limit=0` refused; 422 passed), web (paging helpers, merge, Show more, Show earlier
comments; 177 passed), and in the browser as the demo helper: Done moves a task into "Done · 12"
at once, Undo moves it back at once, the drawer loads comments with `?limit=50`.

---

## 4. Structured logs with a request id

### 4.1 Request id

- A small **pure ASGI middleware** (not Starlette's `BaseHTTPMiddleware`, which buffers
  responses and doesn't cover WebSockets well) gives every request an id: it accepts an incoming
  `X-Request-ID` only if it matches `^[A-Za-z0-9-]{8,64}$` (so nobody can inject text into our
  logs), otherwise makes a new one (uuid4 hex).
- The id goes into a `contextvar`, so **every** log line written during that request carries it,
  including the AI call line and anything a service logs, without passing it around.
- It is returned as the `X-Request-ID` response header, and in the body of 500 errors:
  `{"detail": "Something went wrong", "request_id": "…"}`.
- The web shows the first 8 characters on error screens ("Something went wrong. Code: 3f9a1c2e"),
  so a helper can read it out over the phone and we can find the exact log lines and Sentry event.
- Background work (the job worker) logs `job_id` instead; the scan logs the request id of the
  pg_cron call.

### 4.2 Format and fields

One JSON object per line on stderr (Render's log viewer and any log tool can filter on fields),
made with a ~30-line `logging.Formatter` subclass: **no new dependency**. Local development keeps
the readable text format (`LOG_FORMAT=text|json`; prod defaults to json).

One access line per HTTP request, written when the response finishes:

| Field | Example | Why |
|---|---|---|
| `ts` | `2026-12-19T11:50:13.079Z` | UTC, like everything else |
| `level`, `logger` | `info`, `app.access` | |
| `msg` | `request` | |
| `request_id` | `3f9a1c2e…` | ties lines, the error page and Sentry together |
| `method` | `PATCH` | |
| `route` | `/tasks/{task_id}` | the **route template**, not the real path: groups well and never contains ids, codes or query strings |
| `status` | `200` | |
| `ms` | `12.4` | time taken |
| `user_id` | uuid | set by the auth dependency when there is a signed-in user; a uuid alone isn't personal data we expose |
| `demo` | `true` | only on demo accounts, so demo traffic can be filtered out |

Plus one line per WebSocket when it closes (`route=/ws`, `close_code`, `seconds_open`, `user_id`),
not per message. Existing lines (`ai.call …`, listener, worker) keep their words and gain the
common fields.

**Never logged**, enforced in one place (the formatter only writes fields from an allow-list, so a
careless `logger.info(f"... {user}")` still can't add headers or bodies):

- `Authorization` headers, access tokens, refresh tokens, cookies, `X-Internal-Secret`,
  `WEB_PROXY_SECRET`, passwords or password hashes.
- Emails, names, phone numbers, IP addresses. (The rate limiter keeps addresses in memory only,
  as now.)
- Query strings and request/response bodies: task titles, comments, event names, join codes.
- AI prompt text and model answers. The `ai.call` line keeps what it has today: prompt version,
  model, tokens, latency, outcome.

Uvicorn's own access log is switched off (`--no-access-log` in `render.yaml`): it prints the
client address and the full path with query string, and ours replaces it.

Volume: Render's limit is 6,000 log lines per minute per instance (render.com/docs/logging); we
write one per request. Render keeps logs **7 days on the Hobby plan** (same page), which is enough
to find a request someone reports this week.

### 4.3 Tests

The middleware (incoming id accepted / bad one replaced / header returned / 500 body), the
formatter (a record with extra fields like `email` or `authorization` comes out without them), and
one test that captures the access line for a real request.

### 4.4 After slice 3 (built 2026-12-19)

Built as above: `app/logs.py` (log context, `JsonFormatter`, `TextFormatter`, `configure()`) and
`app/request_ids.py` (`RequestIdMiddleware`, added in `main.py`). The auth dependency and the
WebSocket login call `logs.set_user()`; the worker sets `job_id`, `user_id` and `demo` for each job,
so the `ai.call` line carries them. `render.yaml` and `.claude/launch.json` pass `--no-access-log`.

Four things the design didn't spell out, decided while building:

- **Exception messages are never written in JSON.** An error line has `error` (the type) and
  `stack` (`file:line in function`, last 30 frames). Database errors quote the values they failed
  on (`Key (email)=(...) already exists`, SQL parameters), so the message is a body in disguise.
  Text lines keep the full traceback, and production refuses `LOG_FORMAT=text`.
- **Uvicorn's own WebSocket line is dropped** by a filter: it writes
  `<client address> - "WebSocket /ws?..." [accepted]` for every socket even with
  `--no-access-log`. Uvicorn's other lines (`uvicorn.error`: start-up, "connection open") go
  through our formatter, so they are JSON in production and carry the request id too.
- **The WebSocket line has `closed_by`** (`server` or `client`) next to `close_code`: "the token
  expired" (4401 by us) and "the phone went away" (1001 by the client) need different fixes.
  A socket refused before `accept` writes no line (nothing was opened).
- **Unhandled errors are logged on `app.errors`**, and the access line of a 500 is at `error`
  level, so "level=error" finds every failure. If a response had already begun (none of ours
  stream), it is cut short and the access line still says 500.

The log context is a mutable object in one contextvar, set by the middleware: a contextvar *set*
in a dependency is not guaranteed to reach the middleware's code after the endpoint returns, a
field changed on the shared object is.

Checked on the dev server (2026-12-19), text and `LOG_FORMAT=json`: a signed-in demo helper's
`GET /tasks/mine?done=true&limit=5` with `X-Request-ID: phone-call-0042` wrote

```
{"ts": "2026-12-19T14:44:26.559Z", "level": "info", "logger": "app.access", "msg": "request", "request_id": "phone-call-0042", "user_id": "219f65ab-...", "demo": true, "method": "GET", "route": "/tasks/mine", "status": 200, "ms": 60.8}
```

an id with a space was replaced by a new one, a 404 has no `route` (so no path), and a socket
wrote `"msg": "websocket closed", ..., "close_code": 1000, "closed_by": "client", "seconds_open":
1.2` with no address anywhere. Tests: `tests/test_logs.py`, `tests/test_request_ids.py`, one in
`tests/test_jobs.py` and two in `tests/test_config.py`.

---

## 5. Error tracking, web error pages, database health

### 5.1 Which service

**Sentry, Developer (free) plan.** What its own site says today (2026-12-19):

- 1 user, unlimited projects, **5,000 errors a month**, 5M spans, 50 replays, 5 GB logs, 1 GB
  attachments, **30-day lookback**, 1 uptime monitor and 1 cron monitor
  ([sentry.io/pricing](https://sentry.io/pricing/), [docs.sentry.io/pricing](https://docs.sentry.io/pricing/)).
  New accounts get a 14-day Business trial and then fall back to Developer automatically
  (same docs page). The free plan has no pay-as-you-go budget and no spending settings, so it
  can't bill us. What happens when the free quota runs out isn't stated; for paid plans extra data
  is dropped. We treat it as "errors after 5,000 in a month may be lost"; our logs still have them.
- **Data region:** US (Iowa) or **EU (Frankfurt)**, picked when the organization is created, and it
  **can't be changed later** (only by making a new organization). Account data, settings, DSN keys
  and project metadata are always stored in the US whatever you pick
  ([docs.sentry.io/organization/data-storage-location](https://docs.sentry.io/organization/data-storage-location/)).
  There is no Singapore region, so this is the only part of Crewcall outside Singapore (decision D3).
- Whether signing up needs a card isn't stated on the pricing pages. I'll confirm when Niket
  signs up; if it asks for one, we stop (rule: never add a payment card).

Why Sentry and not a home-made "last errors" table: grouping identical errors, stack traces with
source lines, a "new issue" email, and an uptime monitor for free, with SDKs for both FastAPI and
Next.js. A table would be ~a day of work and would still lack grouping and alerts. Why not a log
service (Better Stack and similar, via Render log streams): it covers logs, not grouped errors with
stack traces, and that's what we're missing.

### 5.2 Backend

- `sentry-sdk` with the FastAPI integration, which turns itself on when FastAPI is installed and
  reports every exception that ends in a 500 (docs.sentry.io/platforms/python/integrations/fastapi).
  **Only initialised when `SENTRY_DSN` is set**: off locally, in tests and in CI.
- Our `AppError`s (404/403/409/422) are normal answers, not errors; they never reach Sentry.
  Errors logged by the job worker (`logger.exception`) are sent too, through the logging
  integration, so a crashing background job shows up.
- Privacy. The SDK's defaults collect more than we want (v3 collects user identity and request
  bodies by default; local variables are sent unscrubbed; docs.sentry.io/platforms/python/configuration/options
  and .../data-management/sensitive-data). So:
  - user info collection off (`data_collection` user info off in SDK 3.x; `send_default_pii=False`
    in 2.x; we pin the version and use the matching option);
  - **local variables off** (an AI call's locals hold the prompt text);
  - a `before_send` hook that removes request headers except `user-agent`, all cookies, the query
    string and any request body, and sets only `request_id`, `route` and the user's uuid as tags;
  - no tracing (`traces_sample_rate=0`): we don't need performance data, and spans could carry SQL;
  - a test that feeds `before_send` an event with cookies, auth headers, an email and a body and
    checks what's left.
- Environment tag = `APP_ENV`; release = the git commit Render deploys (`RENDER_GIT_COMMIT`).

### 5.3 Web

- New pages (plain words, big buttons, as the rest of the app):
  - `app/not-found.tsx`: "We couldn't find that page" + **Go to my tasks**.
  - `app/error.tsx`: "Something went wrong" + **Try again** (`reset()`) + **Go to my tasks**, and
    the short code. Covers one route failing while the header still works.
  - `app/global-error.tsx`: same message, with its own `<html>`, for when the root layout itself
    fails.
- Sentry in the browser (`@sentry/nextjs`), errors only: no tracing, **no session replay**, user
  info off (its docs say it sends IP, bodies and query parameters by default; we turn that off).
  Per its current docs this means `instrumentation-client.ts`, `instrumentation.ts`
  (`onRequestError`), `sentry.server.config.ts` and wrapping `next.config.ts`; I'll read
  `web/node_modules/next/dist/docs/` first, as CLAUDE.md says, because Cache Components is on.
  Only active when `NEXT_PUBLIC_SENTRY_DSN` is set at build time.
- No tunnel route: Sentry's docs say it adds server load (here: Vercel function calls on the
  Hobby plan); some ad blockers will drop browser reports, which is acceptable.
- Source maps: readable browser stack traces need a Sentry auth token in the Vercel build. That's a
  second secret for Niket; I suggest skipping it at first (decision D4) and adding it if browser
  errors turn out to matter.

### 5.4 Database health

- `/health` stays as it is: Render uses it to decide whether the server is alive, and a database
  blip must not make Render restart a healthy server.
- New `GET /health/db`: runs `SELECT 1` with a 2-second timeout and answers
  `200 {"db": "ok", "ms": 3.1}` or `503 {"db": "down"}`; no error text (it could contain the host).
  It takes a pool connection only for that one query. No sign-in needed, no demo restriction
  (it reads nothing). Sentry's free uptime monitor can call it every few minutes, so we hear about
  a dead database without anyone opening the site. Added to `tests/test_demo.py` as a public
  endpoint.

### 5.5 Niket's steps (only when we reach slice 4)

1. sentry.io → sign up → create organization, **Data Storage Location: EU** → stop if it asks for
   a card.
2. Create two projects (Python/FastAPI, Next.js) and copy each DSN.
3. Render → crewcall-api → Environment: `SENTRY_DSN`; Vercel → Production: `NEXT_PUBLIC_SENTRY_DSN`;
   redeploy.

(A DSN only lets someone *send* events to the project; it's normal for the browser one to be
public. I still never print it.)

### 5.6 After slice 4 (built 2026-12-19)

Backend: `app/error_reports.py` (`init`, `DATA_COLLECTION`, `scrub`), `GET /health/db` and a
dev-only `GET /dev/error` in `main.py`, `sentry-sdk==3.1.0`. Web: `src/lib/error-reports.ts`
(options, `scrubUrl`, `scrubEvent`, `keepBreadcrumb`, `shortCode`), `src/instrumentation*.ts`,
`withSentryConfig` in `next.config.ts`, `components/error-screen.tsx`, `app/error.tsx`,
`app/global-error.tsx`, `app/not-found.tsx`, a dev-only `/dev/error` page (a "Break this page"
button; 404 in a production build), `@sentry/nextjs@11.28.0`.

What reading the installed SDKs changed against the plan:

- **sentry-sdk 3 options.** `data_collection` (not `send_default_pii`) turns off user info,
  cookies, bodies, query strings, local variables (`stack_frame_variables`), SQL values and AI
  inputs/outputs; each was on by default (read in `sentry_sdk/data_collection.py`). In the logging
  integration `level` now means "send log lines to Sentry's log store", so it is `None` (Render
  has the logs) and `event_level=ERROR` makes error lines events; `ignore_logger_for_events`
  (renamed in 3.x) keeps the 500's access line from becoming a second event. A test with a real
  client and a capturing transport caught both the renamed option and the double event.
- **Database error messages are hidden** in Sentry, as in the JSON logs (section 4.4): an exception
  from `sqlalchemy`/`psycopg` keeps its type and stack, its text becomes "(hidden: ...)". Our own
  errors keep their text, which Sentry needs for titles and grouping.
- **No URL on backend events**: the transaction is already the route template (`/tasks/mine`).
  Tags: `request_id`, `job_id`, `demo`; user = the uuid only. Breadcrumbs lose their `data`;
  SQL breadcrumbs keep the statement with placeholders, never values.
- **The code on the web error page is our own event id.** `captureException(error,
  {event_id})` with an id made while rendering, so the code is on screen at once and is exactly
  what to search in Sentry. Without Sentry it falls back to Next's `digest` (server errors only).
- **Every API failure on our side shows a code too**, not only the crash page: `unwrap` reads
  `request_id` from a 5xx body (or the `X-Request-ID` header, which Next's `/api` proxy passes on),
  and `errorText` adds "Code: 3f9a1c2e". That covers the 32 places that already show `errorText`.
- **Browser breadcrumbs:** console and click breadcrumbs are dropped (a click names the element's
  text, e.g. a task title); URLs lose query string and hash, and `/join/<code>` becomes
  `/join/[code]`.
- **No edge config:** there is no proxy/middleware, so Next's server needs only the Node.js init.
  `withSentryConfig`: `sourcemaps.upload: false`, `release.create: false`, `telemetry: false`,
  `silent`.
- `/health/db` needs no line in `tests/test_demo.py`: that test walks write endpoints only.
- **Checked against the real Sentry (org `crewcall-gy`, EU, projects `crewcall-api` and
  `crewcall-web`).** Both `/dev/error` reports arrived; the web report's id starts with the code the
  page showed. API report: method + User-Agent, tag `request_id`, no URL, query, cookies or local
  variables. Web report: URL without its query string, no headers or cookies. Two things found:
  the browser's timezone and language (`contexts.culture`), now dropped in `scrubEvent`; and a
  city (`user.geo`) that **Sentry's server** looks up from the sender's IP address. Neither
  "Prevent Storing of IP Addresses" nor `sdk.settings.infer_ip = "never"` stopped it; an
  organization-level **Advanced Data Scrubbing rule, `[Remove] [Anything] from [$user.geo.**]`**,
  does (checked: the next reports from both projects arrived with an empty `geo`). Sentry settings
  of organization `crewcall-gy` now: data region EU, Prevent Storing of IP Addresses on, that one
  scrubbing rule. They live in Sentry, not in this repo: a new organization needs them again.

Checked locally: `/health/db` 200; `/dev/error` answers `{"detail": "Something went wrong",
"request_id": ...}` directly and through Next's `/api` proxy; the not-found page; the error page
after "Break this page", and "Try again" recovering. Tests: backend 455 (+7, incl. a real Sentry
client), web 187 (+10).

---

## 6. Playwright smoke test in CI

Goal: catch "the build works but a main screen is broken" before Render and Vercel ship it.

- A third CI job, `e2e`, on GitHub's free runners (free for public repos):
  1. Postgres 17 service (same as the backend job), `alembic upgrade head`, then
     `python scripts/seed_dev.py` (refuses prod; needs `SEED_PASSWORD`, set as a plain CI env value
     since it's a throwaway database).
  2. Start the API (`uvicorn`, Linux, so no event-loop issue) on :8000, wait for `/health/db`.
  3. `npm run build` then `npm start` with `API_URL=http://localhost:8000` and
     `NEXT_PUBLIC_WS_URL=ws://localhost:8000/ws`.
  4. `npx playwright test` with Chromium only, at **phone size** (the helpers' screen) and one
     desktop project.
- **Never the live site:** `playwright.config.ts` refuses any `baseURL` that isn't
  `localhost`/`127.0.0.1`, and no CI secret or Render/Vercel address is available to the job. The
  live demo is shared, and a test writing to it would spoil it for visitors.
- The tests (few on purpose; each one walks a path a real person uses):
  1. Helper signs in → My tasks shows their tasks → **Start** → the card says Doing → **Undo**.
  2. Planner signs in → event → Plan tab → adds a task, gives it to a helper → it's on the board.
  3. Alerts: CI calls `POST /internal/scan` with the dev secret → the red count appears → tapping an
     alert opens the task drawer.
  4. Live update: two browser contexts (planner, helper); the planner changes the helper's task;
     the helper's screen changes **without a reload** (proves WebSocket + refresh hints).
  5. A wrong address shows the new not-found page.
- On failure the job uploads Playwright's trace (screens, network, console) as a CI artifact.
- Expected time: ~4-5 minutes, running alongside the other two jobs. Because Render deploys after
  CI passes, this test **gates deploys** (decision D6). To keep it from being flaky: role/label
  selectors (which our labelled buttons make easy), no fixed sleeps, one retry in CI.

### 6.1 After slice 5 (built 2026-12-20)

- **Vercel waits for CI too (Niket's decision, 2026-12-20).** Vercel builds every push at once and
  never waited for GitHub Actions, so gating only Render would have let a broken screen (what this
  test catches most) go live on the web while the API waited. Vercel's **Deployment Checks**
  (project Settings) keep a new build off the production domain until the named GitHub checks
  pass: `backend`, `web` and `e2e`. Side effect: web and API now both go live after CI, which
  shortens the time a new web app talks to an old API. "Force Promote" on a deployment skips the
  wait in an emergency. Rejected: deploying to Vercel from GitHub Actions with a Vercel token (a
  live secret in CI, which this job is designed never to have). This is a dashboard setting, so
  it lives in Vercel, not in this repo (docs/deploy.md, "Afterwards").
- **Files.** `web/playwright.config.ts` (refuses any `E2E_BASE_URL` that isn't `localhost` /
  `127.0.0.1`; projects `phone` = Pixel 7, `desktop` = 1280 x 800, both Chromium), `web/e2e/
  smoke.spec.ts` (the five tests), `web/e2e/support.ts` (seed people, `signIn` through the real
  login page, `taskCard`, set-up through `/api`), `npm run e2e`, CI job `e2e` in
  `.github/workflows/ci.yml`.
- **Each test makes its own task** (unique title, through the API as Arjun) instead of relying on
  a seed task's state, so tests don't depend on each other, on their order or on the clock, and
  a retry starts clean. The seed only supplies people and the wedding.
- **What each test proves** (both screen sizes):
  1. Helper: Start -> card says Doing -> Undo -> To do, and still To do after a reload (saved, not
     only shown).
  2. Planner: home -> Wedding Crew -> the event's card -> **Tasks** tab -> Add task -> "Who does
     it?" = Mohan -> the card shows "Mohan Lal". (The design said "Plan tab"; "Add task" lives on
     the Tasks tab, so the test uses that.)
  3. A task due within 2 hours + `POST /internal/scan` with the dev secret -> "Alerts, N new" ->
     tapping the alert opens that task's drawer.
  4. Live update: the helper's page waits for its WebSocket to open; the planner marks the task
     Stuck in another browser context; the helper's card says Stuck within 10 s with no page load.
     Polling (60 s) can't pass that, so only the WebSocket hint can.
  5. `/no-such-page-here` -> status 404 + "We couldn't find that page" -> "Go to my tasks" works.
- **Choices.** `workers: 1` (one API process; the live-update timing stays honest; a run takes
  under a minute). `retries: 1` only in CI: a slow runner gets a second chance, a real break fails
  twice. `trace: retain-on-failure` + screenshots; CI uploads `test-results/` and the HTML report
  as the `playwright-traces` artifact (14 days) and prints both server logs. `forbidOnly` in CI.
  The API runs with its development defaults (dev secrets, AI off, no Sentry DSN); the web build's
  defaults match, so the job needs no secret at all. `SEED_PASSWORD` is a plain value: the
  database lives for one job.
- **The login limit.** Every request in the job is the same "direct" visitor, and the API allows
  100 logins per visitor per 15 minutes (Phase 7). A run logs in 12 times (UI log-ins, plus one API
  log-in cached per worker), at most ~24 with every retry. Locally, many runs in a row hit it
  (429 on `/auth/login`): restart the API to reset it.
- **Proved it catches a bug** (locally, 2026-12-20): Start's `onClick` changed to send the
  current status (a silent no-op). The helper test failed at both sizes, and again on its retry
  ("Doing" never appeared); the other eight passed. Reverted, rebuilt: 10 of 10. Earlier, 30 of
  30 in `--repeat-each 3`. The same check on GitHub (a throwaway branch, watch the job fail,
  delete the branch) happens once the job is pushed.
- **Time.** Locally the tests take ~50 s; on GitHub the job is expected at 4-5 minutes, mostly
  installs and the build, running alongside the other two jobs.

---

## 7. Board drag-and-drop (last, brief)

- Only on the wide board (4 status columns, >= 1024 px). Phones keep the buttons, which are easier
  for helpers anyway.
- Dropping a card on a column = the **same** status change as the buttons
  (`use-change-status.ts`): optimistic, Undo toast, same permissions (members can drag only their
  own tasks; Stuck allowed). No backend change, no new endpoint.
- No ordering inside a column (there's no position field and nobody has asked for one).
- Library: **dnd-kit** (keyboard and screen-reader support built in, pointer + touch). Native
  HTML5 drag-and-drop has no touch support and poor accessibility. The buttons stay, so dragging
  is never the only way.
- Tests: unit test for "drop target -> status", one Playwright test at desktop size.

### 7.1 After slice 6 (built 2026-12-20)

- **Library: `@dnd-kit/core` 6.3** (stable, widely used, React 19 in its peer range). Its successor
  `@dnd-kit/react` is still 0.x (0.5.4), so its API may change under us.
- **Where:** `web/src/components/tasks/board-columns.tsx` (`BoardColumns`), used by the board only
  at >= 1024 px; the phone list is unchanged. Columns are drop targets with the status as id;
  cards are draggable only when `canChangeStatus` allows (members: their own). On drop,
  `dropStatus(task, overId)` (`src/lib/task-board.ts`) gives the new status or null (dropped
  outside, or back on its own column), then the same `useChangeStatus().change()` as the buttons:
  optimistic, Undo toast, no new endpoint. Escape cancels a drag.
- **Mouse and touch only, no keyboard dragging.** The section above chose dnd-kit partly for its
  keyboard support, but on a board where every card already has a next-step button and the drawer
  has all four statuses, keyboard dragging would only add a tab stop per card (and make every card
  a "button" to a screen reader) for a move that's already one keypress away. WCAG 2.5.7 (dragging
  movements) asks for a single-pointer alternative: the buttons are it. Screen-reader
  announcements are in plain words ("Picked up “Book the DJ”", "... dropped on Doing").
- **Mouse starts after 8 px, touch after holding 250 ms (5 px tolerance)**, so clicking a card's
  title or button still clicks, and a swipe on a tablet still scrolls.
- **Auto-scroll is off.** Columns stretch to the board's full height, so the target column is
  always beside the card. With it on, a tall card near the bottom of the screen made dnd-kit
  scroll the page by itself, and the dragged copy drifted ~340 px below the pointer (found in a
  mid-drag screenshot, not by the tests).
- **The dragged copy has a solid background**: the card's own hover style is 40% see-through,
  and the pointer is always over the copy.
- **Tests:** `dropStatus` unit tests (other columns incl. Stuck and Done; own column, outside,
  a task id or the phone's "open" filter = nothing); e2e "a planner drags a card to another
  column on the wide board" (desktop project only): a real mouse drag To do -> Doing, the toast,
  and still Doing after a reload. Checked by hand (headless Chromium, 1280 px): a click on a
  card's title still opens the drawer, Start still works, Escape mid-drag changes nothing.
  Web unit tests 189 (+2), e2e 11 + 1 skipped (the drag test at phone size).

---

## 8. Slices

Same flow as every phase: one slice at a time, tests green, docs and CLAUDE.md in the same commit,
commit/push only when Niket asks.

| # | Slice | What it proves | How it's tested |
|---|---|---|---|
| 1 | **Faster queries**: overdue catch-up window, "my teams first" helper for `/tasks/mine`, unread count and alerts list, 3 partial indexes (one migration), 60-day alert clean-up in the scan, bench scripts | The slow paths from section 2 are fixed, measured again on the same data | Existing permission and scan tests unchanged and green; new tests for the window edge (6 d 23 h vs 7 d), clean-up (old gone, recent kept, once an hour); bench re-run, numbers added here |
| 2 | **Paging**: `/tasks/mine?done=`, comments `limit/before`; My tasks "Show more", drawer "Show earlier comments" | Lists stay small however old an account is | Backend paging tests (3.3), web unit tests, manual check in the in-app browser as a seed helper |
| 3 | **Request ids + JSON logs** | Any request can be followed from the error code a person reads out to every log line | Middleware/formatter tests incl. "never logged" fields; a real request on the dev server, logs read back |
| 4 | **Error tracking + error pages + `/health/db`** | A 500 or a broken screen reaches us with a request id, without personal data | `before_send` scrub test; a test-only route that raises (dev only) sends one event to Sentry from local; web error pages checked in the browser; `/health/db` up and down (DB stopped) |
| 5 | **Playwright smoke test in CI** | A broken main screen can't go live | The job itself; prove it catches a bug by breaking one button on a branch and watching it fail |
| 6 | **Board drag-and-drop** | Desktop planners can move cards | Unit + one Playwright test |

Slices 1-3 need nothing from Niket. Slice 4 needs his Sentry sign-up (section 5.5). Slices 3 and
4 change `render.yaml`/environment, so they go live with a quick live check like Phase 7's.

---

## 9. Decisions for Niket

Each with my pick and the reason in one or two lines. **Niket approved every pick on 2026-12-19.**

- **D1. Overdue alerts: add a 7-day catch-up window?**
  *Pick: yes, 7 days.* Without it the scan grows forever (1.5-2.5 s every minute in the test
  data, from forgotten tasks). 7 days covers any realistic outage; Late still shows on the board.
- **D2. Delete alerts older than 60 days?**
  *Pick: yes, 60 days, read or unread.* An alert is a nudge about a deadline, not a record; the
  history tab keeps the real record. Makes the alerts list 10x faster for long-time users and
  keeps the second-biggest table small on the free database.
- **D3. Sentry region: EU (Frankfurt) or US?**
  *Pick: EU.* Neither is Singapore; EU data-protection rules are the stricter story to tell, and
  speed doesn't matter (reports are sent in the background). It can't be changed later.
- **D4. Sentry in the browser too, and upload source maps?**
  *Pick: browser yes (errors only, no replay); source maps later.* Broken screens are what
  helpers would actually hit; source maps need one more secret for a nicer stack trace.
- **D5. Add indexes on `activity_log.actor_id` / `comments.author_id` now?**
  *Pick: no, add them with a future "delete my account".* Measured: they only speed up deleting a
  user, which the product never does, and they'd slow every history write.
- **D6. Should the Playwright test block deploys?**
  *Pick: yes.* That's its whole point; it stays reliable by being small (5 tests) with one retry.
- **D7. JSON logs only in production?**
  *Pick: yes (`LOG_FORMAT`, text locally).* JSON is for machines; in a dev terminal text is easier
  to read.
- **D8. Keep the activity log forever?**
  *Pick: yes, for now.* It's the biggest table (270 MB of 581 in the test data), but it's the
  team's history and the demo rebuild keeps production small. Revisit when the slice-1 size check
  shows real growth.
- **D9. Slice order as in section 8?**
  *Pick: yes.* Speed first (it gets worse with time), then paging (same code), then logs before
  error tracking (Sentry events carry the request id), then the browser test once the error pages
  it checks exist, drag-and-drop last.
