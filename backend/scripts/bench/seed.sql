-- Phase 6 measuring data: a deliberately big data set for EXPLAIN ANALYZE (scripts/bench/measure.py).
-- One big company (team 1: 150 people, 400 events over ~3 years, 200 tasks each) plus 500 small
-- companies (8 people, 4 events, 100 tasks each), so the tables are big overall. ~280k tasks,
-- ~420k alerts, 840k history rows, ~600 MB. Takes ~6 minutes.
--
-- Only for a scratch database whose name ends in _bench, never the dev, test or live one:
--   docker exec crewcall-db-1 psql -U crewcall -d postgres -c "create database crewcall_bench"
--   (backend/) DATABASE_URL=postgresql://crewcall:crewcall@localhost:5432/crewcall_bench alembic upgrade head
--   docker exec -i crewcall-db-1 psql -U crewcall -d crewcall_bench -v ON_ERROR_STOP=1 -q < scripts/bench/seed.sql
-- Drop it afterwards: ... -d postgres -c "drop database crewcall_bench"
\set ON_ERROR_STOP on
do $$ begin
  if current_database() not like '%\_bench' then
    raise exception 'seed.sql only runs on a database named *_bench, not %', current_database();
  end if;
end $$;
\timing on
set synchronous_commit = off;

insert into users (id, email, password_hash, full_name)
select gen_random_uuid(), 'bench' || g || '@bench.example.com', 'x', 'Bench User ' || g
from generate_series(1, 5000) g;
create temp table u as
select id, substring(email from 'bench(\d+)@')::int n from users where email like 'bench%';
create index on u (n);

create temp table w as select gen_random_uuid() id, g n from generate_series(1, 501) g;
insert into workspaces (id, name, owner_id)
select w.id, 'Bench Co ' || w.n, u.id from w join u on u.n = w.n;
create temp table t as select gen_random_uuid() id, n from w;
insert into teams (id, workspace_id, name, join_code)
select t.id, w.id, 'Bench Team ' || t.n, 'B' || lpad(t.n::text, 7, '0') from t join w using (n);

-- Team 1: users 1-10 planners (1 = owner), 11-150 members, 151-155 pending.
-- Small team n: owner n + users 502+(n-2)*7 .. +6.
create temp table m (team_n int, user_n int, role text, status text);
insert into m select 1, g, case when g <= 10 then 'planner' else 'member' end,
  case when g <= 150 then 'approved' else 'pending' end from generate_series(1, 155) g;
insert into m select n, n, 'planner', 'approved' from generate_series(2, 501) n;
insert into m select n, 502 + (n - 2) * 7 + k, 'member', 'approved'
from generate_series(2, 501) n, generate_series(0, 6) k;
insert into team_members (id, team_id, user_id, role, status, approved_at)
select gen_random_uuid(), t.id, u.id, m.role, m.status,
  case when m.status = 'approved' then now() end
from m join t on t.n = m.team_n join u on u.n = m.user_n;

-- Team 1: event 392 starts today, every 3 days one more; 391-400 not finished (10 current).
-- Small teams: 3 past events + 1 starting in 20 days.
create temp table e as
select gen_random_uuid() id, 1 team_n, g n, current_date + (g - 392) * 3 starts_on
from generate_series(1, 400) g
union all
select gen_random_uuid(), tn, g, current_date + (g - 4) * 60 + 20
from generate_series(2, 501) tn, generate_series(1, 4) g;
insert into events (id, team_id, name, timezone, starts_on, ends_on)
select e.id, t.id, 'Bench Event ' || e.team_n || '-' || e.n, 'Asia/Kolkata', starts_on,
  starts_on + 3
from e join t on t.n = e.team_n;

create temp table f as
select gen_random_uuid() id, e.id event_id, k, e.starts_on from e, generate_series(1, 8) k;
create index on f (event_id, k);
insert into functions (id, event_id, name, venue, start_at, end_at)
select id, event_id, 'Function ' || k, 'Hall',
  (starts_on + (k - 1) / 3)::timestamp at time zone 'Asia/Kolkata' + interval '10 hours',
  (starts_on + (k - 1) / 3)::timestamp at time zone 'Asia/Kolkata' + interval '13 hours'
from f;

-- Tasks. Due times spread from 7 days before an event to 3 days in; 10% without a due time.
-- Finished events: 98% done, 2% forgotten open. Current events: a realistic mix.
-- User 11 is the "busy helper": 10% of team 1's tasks (~8,000). Other members ~490 each.
create temp table tk as
select gen_random_uuid() id, e.id event_id, e.team_n, e.n event_n, i, f.id function_id, d.due,
  case
    when e.starts_on + 3 < current_date then
      case i % 50 when 0 then 'todo' when 1 then 'in_progress' else 'done' end
    when d.due < now() then
      case i % 10 when 0 then 'todo' when 1 then 'blocked' when 2 then 'in_progress' else 'done' end
    else
      case when i % 10 < 5 then 'todo' when i % 10 < 7 then 'in_progress'
           when i % 10 = 7 then 'blocked' else 'done' end
  end status,
  case
    when i % 20 = 0 then null
    when e.team_n = 1 and i % 10 = 3 then 11
    when e.team_n = 1 then 12 + (i * 31 + e.n) % 139
    else 502 + (e.team_n - 2) * 7 + i % 7
  end assignee_n,
  (e.starts_on - 30)::timestamptz + i * interval '1 minute' created
from e
cross join lateral generate_series(1, case when e.team_n = 1 then 200 else 100 end) i
left join f on f.event_id = e.id and f.k = i % 9 + 1
cross join lateral (
  select case when i % 10 = 9 then null
    else (e.starts_on::timestamp at time zone 'Asia/Kolkata') + ((i * 7 % 240) - 168) * interval '1 hour'
  end due
) d;

insert into tasks (id, event_id, function_id, title, priority, status, assignee_id, due_at,
  est_minutes, completed_at, created_at, updated_at)
select tk.id, event_id, function_id, 'Task ' || i, (array['low', 'medium', 'high', 'urgent'])[1 + i % 4],
  status, u.id, due, 30 + (i % 4) * 30,
  case when status = 'done' then coalesce(due, created + interval '1 day') end, created, created
from tk left join u on u.n = tk.assignee_n;

-- Reminders already sent (steady state): 24h + 2h for every assigned task due in the past,
-- overdue for the open ones (assignee + team 1's planners). 95% read.
insert into notifications (id, user_id, task_id, kind, due_at, dedupe_key, read_at, created_at, updated_at)
select gen_random_uuid(), t.assignee_id, t.id, k.kind, t.due_at,
  k.kind || ':' || t.id || ':' || t.assignee_id || ':'
    || to_char(t.due_at at time zone 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US"Z"'),
  case when random() < 0.95 then t.due_at end, t.due_at - k.before, t.due_at - k.before
from tasks t
cross join (values ('due_24h', interval '24 hours'), ('due_2h', interval '2 hours')) k(kind, before)
where t.assignee_id is not null and t.due_at < now() and t.id in (select id from tk);

insert into notifications (id, user_id, task_id, kind, due_at, dedupe_key, read_at, created_at, updated_at)
select gen_random_uuid(), r.user_id, r.task_id, 'overdue', r.due_at,
  'overdue:' || r.task_id || ':' || r.user_id || ':'
    || to_char(r.due_at at time zone 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US"Z"'),
  case when random() < 0.95 then r.due_at end, r.due_at, r.due_at
from (
  select t.id task_id, t.assignee_id user_id, t.due_at from tasks t join tk on tk.id = t.id
  where t.assignee_id is not null and t.due_at <= now() and t.status <> 'done'
  union
  select t.id, tm.user_id, t.due_at from tasks t join tk on tk.id = t.id
  join events ev on ev.id = t.event_id
  join team_members tm on tm.team_id = ev.team_id and tm.role = 'planner' and tm.status = 'approved'
  where t.assignee_id is not null and t.due_at <= now() and t.status <> 'done'
) r;

-- History: 3 entries per task (created, assigned, status changed).
insert into activity_log (id, team_id, event_id, task_id, actor_id, action, details, created_at)
select gen_random_uuid(), t.id, tk.event_id, tk.id, owner.id, a.action, '{}'::jsonb,
  tk.created + a.n * interval '1 hour'
from tk join t on t.n = tk.team_n join u owner on owner.n = tk.team_n
cross join (values (0, 'task.created'), (1, 'task.assigned'), (2, 'task.status_changed')) a(n, action);

-- Comments: one on every 4th task, and 300 on one current task of team 1.
insert into comments (id, task_id, author_id, body, created_at, updated_at)
select gen_random_uuid(), tk.id, u.id, 'A comment on task ' || tk.i, tk.created + interval '2 hours',
  tk.created + interval '2 hours'
from tk join u on u.n = coalesce(tk.assignee_n, tk.team_n) where tk.i % 4 = 0;

create table bench_marks as
select (select id from tasks t join tk using (id) where tk.team_n = 1 and tk.event_n = 393 and tk.i = 1) busy_task;
insert into comments (id, task_id, author_id, body, created_at, updated_at)
select gen_random_uuid(), b.busy_task, u.id, 'Reply ' || g, now() - (300 - g) * interval '10 minutes',
  now() - (300 - g) * interval '10 minutes'
from bench_marks b, generate_series(1, 300) g join u on u.n = 11 + g % 20;

vacuum analyze;
select 'users' t, count(*) from users union all select 'teams', count(*) from teams
union all select 'events', count(*) from events union all select 'tasks', count(*) from tasks
union all select 'tasks open+due', count(*) from tasks where status <> 'done' and due_at is not null
union all select 'notifications', count(*) from notifications
union all select 'activity_log', count(*) from activity_log
union all select 'comments', count(*) from comments;
