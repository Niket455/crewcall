# Web app

**Simple by design.** Many users are event helpers, not tech people, often on a phone at the
venue. So: big buttons and text (44px+ tap targets), plain words ("To do / Doing / Stuck /
Done", "Today, 3:00 pm"), a word next to every colour, and helpers land straight on their tasks.

**Screens**

| Screen | Who | What |
|---|---|---|
| `/login`, `/register` | everyone | Big fields, "Show" for passwords, errors in plain words |
| `/` | everyone | **My tasks** first (below), then your teams, requests waiting for approval, "Join a team" with a code, and "Set up a team" for planners |
| `/join/CODE` | everyone | The link planners share (e.g. on WhatsApp). Signed out: create an account first, then one tap to join |
| `/teams/[id]/people` | team | Invite link and code, let people in, roles, remove, leave; owner can rename or delete the team |
| `/teams/[id]` | team | The team's events; planners add new ones (`/teams/[id]/events/new`). Planners also get the dashboard (below) |
| `/events/[id]` | team | **Plan:** the event day by day, with its functions. **Tasks:** the task board (below) |
| `/notifications` | everyone | **Alerts**: "Late", "Due soon", "Due within a day", newest first, new ones marked "New". Tapping one marks it read and opens the task. The header's "Alerts 3" link shows the unread count |

**Planner dashboard** (on `/teams/[id]`, planners only)

- "Needs you now": late first, then stuck, at risk, and tasks nobody has yet that are due within
  two days. Each row opens the task on its event's board, drawer open, so the planner can
  reassign it or move its due time; Back returns to the list.
- Under each upcoming event: "Late 3 · Stuck 1 · Not given out 5" (zeros left out, colour plus a
  word), "42 of 60 done" with a bar, and "Progress by part" ("Sangeet: 8 of 12 done").
- One request per team (`GET /teams/{id}/dashboard`, a fixed five SQL queries after the access check) rather than one
  task list per event; "late" and "at risk" reuse the same SQL rule as the board's badges.

**Task board** (`/events/[id]?view=tasks`)

- Planners land on Plan, members on Tasks ("My tasks": the API only sends members their own).
- Desktop: four columns, To do / Doing / Stuck / Done. Phone: one list with big status chips
  ("Not done · 4"). Filters for part of the event and (planners) person; filtering happens in the
  browser on one cached list, so it's instant.
- Desktop only: cards can be **dragged** to another column (dnd-kit, `components/tasks/
  board-columns.tsx`). A drop is the same change as the buttons (same permissions, Undo toast);
  dropping back on its own column or outside does nothing; Escape cancels. Mouse drags start
  after 8 px (so clicks still click), touch after holding 250 ms (so swipes still scroll). No
  keyboard dragging: the buttons and the drawer already do every move from the keyboard. No
  order inside a column. Phones keep the buttons.
- Each card has one big next-step button (Start / Done / Start again) and shows "Late" or
  "At risk" as a word plus colour. Status changes show at once and come with an **Undo** toast,
  not an "Are you sure?" dialog.
- The task form needs only a name. A due date and a due time go together (both or neither). On a
  one-day event, picking a time with no date fills in the event's day (`onlyEventDay`); the date
  isn't filled in up front, so a name alone still saves and prep tasks can be due earlier.
- Tap a card for the task drawer (`?task=<id>`, so Back closes it): status buttons incl. Stuck,
  details, planner editing (only changed fields are sent, so the history stays clean),
  comments, and a plain-words history ("Asha gave it to Ravi").

**My tasks** (top of `/`)

- Everything given to me across teams and events, grouped **Late / Today / Coming up / No due
  time**, with **Done** folded away. "Today" is the event's day, in the event's timezone.
- Same cards as the board (event name added, "Who" left out), same Undo, and a drawer with
  status, details, comments and history. Planners get a link to edit the task in its event.
- `/tasks/mine` returns the event, team and function names with each task. The screen asks twice:
  all open tasks, and the latest 50 done ones (**Show more done tasks** loads older pages; the
  heading says "Done · 50+" while there are more). A status change updates My Tasks and the event
  board together; Undo is instant because the first done page is always loaded.
- In the task drawer, a long conversation shows its latest 50 comments, with **Show earlier
  comments** above them.

**How sign-in works**

- The browser only talks to the web app's own origin. Next.js forwards `/api/*` to FastAPI, so
  there is no CORS and no third-party cookie (the app and API live on different domains in
  production, and browsers block cross-site cookies more and more).
- The **refresh token** (30 days) is kept in an `httpOnly`, `SameSite=Strict` cookie that only
  the `/session/*` route handlers see. Page JavaScript can't read it, so an XSS bug can't steal it.
- The **access token** (15 min) lives only in memory. On page load, and on any 401, the app calls
  `/session/refresh` once and retries. Refreshes are serialised across tabs (Web Locks API):
  refresh tokens rotate, and two tabs refreshing with the same token at once would look like theft.
- The backend's JSON token API is unchanged, so a mobile app can use it directly.

**API types.** `web/openapi.json` is exported from FastAPI (`python scripts/export_openapi.py` in
`backend/`) and turned into TypeScript with `npm run gen:api`. Both files are committed; CI fails
if either is stale, so an API change can't silently break the front end.

Run from `web/`:

```powershell
npm run dev          # dev server on :3000
npm run lint         # ESLint
npm run typecheck    # next typegen (route types), then tsc
npm test             # Vitest
npm run build        # production build
npm run gen:api      # regenerate src/lib/api/schema.d.ts after exporting openapi.json
```
