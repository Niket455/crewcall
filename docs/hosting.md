# Hosting on free plans

Supabase (Postgres + pg_cron), Render (API) and Vercel (web), all on free plans. The steps are in
[deploy.md](deploy.md). What the free plans shaped:

- **Few database connections.** Supabase's free pooler allows 15, and two API servers overlap
  during a deploy. Each opens at most 6 (`DB_POOL_SIZE` 5, plus the live-updates listener).
- **Two password checks at a time.** Argon2 takes 64 MB per check and the server has 512 MB, so a
  burst of logins waits its turn, without holding a database connection meanwhile.
- **Limits are counted in memory**, because there is one server process. See below.
- **AI runs inside the API.** A separate worker service would cost money; background jobs run in
  the API process and never hold a database connection while the model thinks
  ([ai.md](ai.md)). Gemini's free quota is small, so every AI limit is a setting.
- **Migrations run in the build**, so a broken one cancels the deploy.
- **Bad settings stop the deploy.** In production the API refuses dev secrets, the dev database and
  the pooler port that breaks live updates, and always encrypts its database connection.

## The public demo

One wedding, shared by everyone who taps "Try as planner" or "Try as helper".

- **Closed by default.** A demo account gets 403 for every change, except at endpoints marked
  `@demo_allowed`: add and edit tasks (status included), add and edit comments, mark alerts read. A
  test walks the API's own endpoint list, so a new endpoint can't open up unnoticed.
- **No password exists.** `POST /auth/demo` opens a session directly, and nobody can sign up with an
  `@demo.example.com` address.
- **Rebuilt every 6 hours** (`POST /internal/demo/rebuild`, called by pg_cron). Its dates are relative
  to the moment it is built; a once-a-day rebuild would leave a third of its tasks late by midnight.
- **One transaction.** Visitors see the old wedding until the new one is complete, and a failure
  keeps the old one. The people are kept, so nobody is signed out.
- **Strangers stay out.** The demo team's join code works for nobody, so no stranger's name shows up
  in front of every visitor.

## Limits on logins and sign-ups

| What | Limit | Counted per |
|---|---|---|
| Wrong passwords | 10 in 15 minutes | Visitor **and** account |
| All logins | 100 in 15 minutes | Visitor |
| New accounts | 30 in an hour | Visitor |
| Demo sign-ins | 20 in an hour | Visitor |
| Changes in the demo | 300 in an hour | All demo visitors together |

Over a limit, the API answers 429 with a `Retry-After` header and says how long to wait.

- **Nobody can lock you out.** Counting wrong passwords per account alone would let anyone block its
  owner by guessing badly. The price: someone with many addresses gets ten tries from each.
- **A visitor is an address, and addresses can be faked.** Render passes on any `X-Forwarded-For` a
  caller invents. So the API believes only the website's server, which sends the address Vercel saw
  together with a shared secret (`WEB_PROXY_SECRET`). All direct callers share one count.
- **The per-visitor limits are generous** because a crew on the venue's Wi-Fi is one address.
