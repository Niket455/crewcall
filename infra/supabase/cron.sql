-- Run the time engine every minute, and rebuild the public demo, from inside Supabase.
--
-- Apply once by hand in the Supabase SQL editor, after the API is live on Render (docs/deploy.md).
-- Not an Alembic migration on purpose: local Docker Postgres and CI have no pg_cron or pg_net, and
-- the URL and secret differ per environment. Locally and in tests, call /internal/scan directly.
--
-- pg_cron schedules the job; pg_net makes the HTTP call (asynchronous, so a slow Render cold
-- start never blocks the database). The call also keeps the free Render server awake, which sleeps
-- after 15 minutes without traffic. A failed or timed-out call is harmless: reminders work in
-- windows, so the next minute's scan catches up, and dedupe keys stop any double sends.

create extension if not exists pg_cron;
create extension if not exists pg_net;

-- 1. Store the shared secret in Supabase Vault (encrypted at rest), never in the job's SQL.
--    Use the same value as INTERNAL_SECRET on Render. Run this line once, with the real value:
-- select vault.create_secret('<INTERNAL_SECRET value>', 'internal_secret');

-- 2. Schedule the scan. Re-running cron.schedule with the same name replaces the job.
select cron.schedule(
  'crewcall-scan',
  '* * * * *',
  $$
  select net.http_post(
    url := 'https://<your-api>.onrender.com/internal/scan',
    headers := jsonb_build_object(
      'Content-Type', 'application/json',
      'X-Internal-Secret',
      (select decrypted_secret from vault.decrypted_secrets where name = 'internal_secret')
    ),
    body := '{}'::jsonb,
    timeout_milliseconds := 60000  -- Render free tier can take ~50 s to wake up
  );
  $$
);

-- 3. Tidy up. pg_cron never deletes its own history, and one row a minute is 40,000+ a month in a
--    500 MB database. Keeps 3 days. (pg_net deletes its responses by itself, after 6 hours.)
select cron.schedule(
  'crewcall-cron-cleanup',
  '17 20 * * *',  -- 20:17 UTC = 1:47 am in India
  $$ delete from cron.job_run_details where end_time < now() - interval '3 days' $$
);

-- 4. The public demo: a fresh wedding every 6 hours (3:40 and 9:40 am, 3:40 and 9:40 pm in India).
--    Its dates are relative to the moment it is built: after a whole day, a third of its tasks would
--    be late. To build it right away, run the select between the $$ once by hand.
select cron.schedule(
  'crewcall-demo',
  '10 4,10,16,22 * * *',
  $$
  select net.http_post(
    url := 'https://<your-api>.onrender.com/internal/demo/rebuild',
    headers := jsonb_build_object(
      'Content-Type', 'application/json',
      'X-Internal-Secret',
      (select decrypted_secret from vault.decrypted_secrets where name = 'internal_secret')
    ),
    body := '{}'::jsonb,
    timeout_milliseconds := 120000  -- about 2,000 small steps on a tenth of a CPU
  );
  $$
);

-- Check it:   select * from cron.job_run_details order by start_time desc limit 10;
--             select status_code, content from net._http_response order by created desc limit 10;
-- Stop it:    select cron.unschedule('crewcall-scan');
