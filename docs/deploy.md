# Deploying Crewcall for $0

Supabase (database and cron), Render (API), Vercel (web app), in that order: each step needs an
address from the one before. Button names change now and then; the goal of each step is what counts.

**Rules**

- **Never add a payment card.** Without one, Render suspends services at a limit instead of billing.
  If a sign-up insists on a card, stop.
- **Secrets go only into the three dashboards**: never into git, a chat or a screenshot.
- **Region is Singapore everywhere.** Supabase and Render can't change it later.

## 1. Supabase: the database

1. Create a project: free plan, region **Southeast Asia (Singapore)**, Postgres **17**. Use a long
   database password of **letters and digits only** (symbols would need escaping in the URL). Save it
   in your password manager.
2. **Before anything else, turn off the Data API** (Integrations > Data API > "Enable Data API").
   Crewcall doesn't use it, and it can expose every table, password hashes included, around our
   own permission checks.
3. Open **Connect** and copy the **Session pooler** string (port **5432**). It looks like
   `postgresql://postgres.<ref>:<password>@<something>.pooler.supabase.com:5432/postgres`. Put your
   password in it.
   - Not "Direct connection": it is IPv6-only on the free plan.
   - Not "Transaction pooler" (port 6543): live updates would hear nothing, so the API refuses it.

## 2. Render: the API

1. Sign in with GitHub and give Render access to this repository only.
2. **New > Blueprint**, choose the repository. Render reads `render.yaml`.
3. When asked for `DATABASE_URL`, paste the string from step 1. For `WEB_PROXY_SECRET`, make up a
   random string of 32+ characters and keep it for step 3 below. Render makes up the other secrets.
4. Wait for "Live", then open `https://<your service>.onrender.com/health`. It should say
   `{"status":"ok","env":"prod"}`. Note the host name: Render adds letters if the name was taken.

Keep this the **only** free service in the Render workspace. Staying awake takes up to 744 of the
750 free hours a month.

## 3. Vercel: the web app

1. Sign in with GitHub (Hobby plan) and import this repository. Set **Root Directory** to `web`.
2. Add all three variables **before the first build**:

   | Name | Value |
   |---|---|
   | `API_URL` | `https://<render host>` (no slash at the end) |
   | `NEXT_PUBLIC_WS_URL` | `wss://<render host>/ws` |
   | `WEB_PROXY_SECRET` | the same value as in Render |

3. Deploy. After changing any of them, redeploy: a restart isn't enough.
4. Settings -> Deployment Checks: add the GitHub checks `backend`, `web` and `e2e` (they appear
   after CI has run once). From then on a build reaches the production domain only when CI is
   green.

## 4. Supabase again: the clock

1. In Render, open the service's Environment page and copy `INTERNAL_SECRET`.
2. In Supabase's **Vault**, add a secret named exactly `internal_secret` with that value. (The SQL
   editor works too, but it can keep what you typed.)
3. Open `infra/supabase/cron.sql`, replace both `<your-api>` with your Render host name, and run it in
   the SQL editor. Don't commit the edited copy.
4. The demo behind "Try as planner" appears at the job's first run, up to 6 hours later. To build it
   now, run the `select net.http_post(...)` part of step 4 in that file once by itself.
5. After two minutes, run the "Check it" queries at the bottom of that file. Expect `200`.

## 5. Check it

From `backend/`, with the dev requirements installed:

```
python scripts/live_check.py --web https://<vercel host> --api https://<render host>
```

It takes about five minutes: two throwaway people sign up, share a task, and wait for one reminder.
It deletes their workspace and prints the SQL that removes the two accounts.

## Afterwards

- **API:** a push to `main` that changes `backend/` deploys once CI is green. Migrations run during
  the build; a failed one cancels the deploy.
- **Web app:** Vercel builds every push to `main` at once, but its **Deployment Checks** (project
  Settings -> Deployment Checks) keep the build off the production domain until the GitHub checks
  `backend`, `web` and `e2e` pass. Render and Vercel don't wait for each other, so an API change
  must still keep working with the previous web app, and the other way round. In an emergency,
  "Force Promote" on the deployment skips the wait.
- **Browser tests (`e2e`)** run the real app in Chromium against a throwaway database in CI,
  never against this site: see [development.md](development.md), "Browser tests".
- **Database connections:** 15 in total. Each API server uses up to 6, and two overlap during a
  deploy. Raise `DB_POOL_SIZE` only if the Supabase pool is larger.
- **No automatic backups** on the free plan. Make one with `pg_dump` before a risky migration.
- **Limits to watch:** Render 750 hours and 5 GB out, Supabase 500 MB database and 5 GB out.
- **Logs:** one JSON line per request in Render's Logs tab, with `request_id`, `route`, `status`,
  `ms` and `user_id`, never addresses, paths, bodies or tokens. Every response has an
  `X-Request-ID` header and a 500 says it in its body: search the logs for it to see that
  request's lines. Render keeps logs for 7 days.
- **Error reports** go to Sentry (EU) once `SENTRY_DSN` is set in Render and
  `NEXT_PUBLIC_SENTRY_DSN` in Vercel (Production; it is read at build time, so redeploy). Sentry's
  free uptime monitor can watch `https://<render host>/health/db`: 200 `{"db": "ok"}` or 503.
  In Sentry's organization settings (Security & Privacy): turn on "Prevent Storing of IP
  Addresses" and add the Advanced Data Scrubbing rule `[Remove] [Anything] from [$user.geo.**]`;
  without the rule Sentry stores the city it looks up from each sender's IP address.
- **AI** is off until you add `GEMINI_API_KEY` and `AI_PROVIDER=gemini` in Render: see
  [ai.md](ai.md), "Turning it on".

## If something is wrong

| You see | Likely cause |
|---|---|
| Render build fails at `alembic` | Wrong `DATABASE_URL`: password, port, or the IPv6-only direct address |
| "must contain exactly one @" | The database password has a symbol in it: reset it to letters and digits |
| "Set DATABASE_URL..." or "must use port 5432" | The API refuses a development or transaction-mode address |
| Web app loads, but every action fails | `API_URL` is wrong or ends with a slash; fix it and redeploy |
| Works, but changes take a minute to show | `NEXT_PUBLIC_WS_URL` was missing at build time |
| First visit takes about a minute | Render was asleep: check that the cron job is running |
| "Set WEB_PROXY_SECRET..." | It is missing in Render or Vercel |
| "Too many tries" for everyone at once | `WEB_PROXY_SECRET` differs between Render and Vercel |
| "The demo isn't ready yet" | The `crewcall-demo` job hasn't run, or its call failed |
| Cron answers 401 | The Vault secret differs from `INTERNAL_SECRET` |
| "Set GEMINI_API_KEY, or AI_PROVIDER=off." | `AI_PROVIDER=gemini` without the key |
| "LOG_FORMAT=text is for development" | Remove `LOG_FORMAT` in Render (production writes JSON) |
| No reports reach Sentry | A DSN is missing, or `NEXT_PUBLIC_SENTRY_DSN` was added after the last web build |
| AI requests answer 503 | `AI_PROVIDER` is not set (AI is off) |
| AI jobs fail with `unavailable` at once | A wrong `GEMINI_API_KEY` or `AI_MODEL`: run `scripts/ai_smoke.py` locally |
