import { type APIRequestContext, expect, type Page } from "@playwright/test";

/**
 * Shared steps for the smoke tests. People come from the dev seed (backend/app/dev_seed.py):
 * Arjun plans the "Wedding Crew" wedding, Mohan is a helper on it. Their password is the seed's
 * SEED_PASSWORD, which the e2e job sets to a throwaway value.
 */
export const ARJUN = { email: "arjun@seed.example.com", name: "Arjun Mehta" };
export const MOHAN = { email: "mohan@seed.example.com", name: "Mohan Lal" };
const TEAM = "Wedding Crew";

/** The dev secret: the e2e API runs with no INTERNAL_SECRET set, so this is the one it expects. */
export const DEV_INTERNAL_SECRET = "dev-only-internal-secret-change-me-0123456789";

function password(): string {
  const value = process.env.SEED_PASSWORD;
  if (!value) throw new Error("Set SEED_PASSWORD to the password the seed was made with.");
  return value;
}

/** A title no earlier run used, so tests never trip over each other's tasks. */
export function uniqueTitle(what: string): string {
  return `${what} ${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`;
}

/** Log in through the real login page, as a person would. Lands on the home page. */
export async function signIn(page: Page, who: { email: string }): Promise<void> {
  await page.goto("/login");
  await page.getByLabel("Email").fill(who.email);
  await page.getByLabel("Password").fill(password());
  await page.getByRole("button", { name: "Log in" }).click();
  await expect(page).toHaveURL(/\/$/);
}

/** The card on My tasks or the board whose title button is `title`. */
export function taskCard(page: Page, title: string) {
  return page
    .getByRole("article")
    .filter({ has: page.getByRole("button", { name: title, exact: true }) });
}

type Wedding = { eventId: string; eventName: string; mohanId: string; token: string };

let cached: Promise<Wedding> | undefined;

/**
 * Set-up through the API (through this site's /api proxy, so the only address is baseURL), as
 * Arjun: the wedding's ids, and a way to add a task for Mohan without clicking through forms.
 * Looked up once per run: the API allows 100 logins per visitor in 15 minutes, and every test
 * here is the same visitor. (The token lasts 15 minutes; a run takes about one.)
 */
export function wedding(request: APIRequestContext): Promise<Wedding> {
  cached ??= lookUpWedding(request).catch((error) => {
    cached = undefined; // let a retry try again
    throw error;
  });
  return cached;
}

async function lookUpWedding(request: APIRequestContext): Promise<Wedding> {
  const login = await request.post("/api/auth/login", {
    data: { email: ARJUN.email, password: password() },
  });
  expect(login.ok(), "Arjun can log in through the API").toBeTruthy();
  const token: string = (await login.json()).access_token;
  const headers = { Authorization: `Bearer ${token}` };

  const teams: { team_id: string; team_name: string }[] = await (
    await request.get("/api/teams", { headers })
  ).json();
  const team = teams.find((t) => t.team_name === TEAM);
  if (!team) throw new Error(`Arjun is not in "${TEAM}": was the database seeded?`);

  const [events, members] = await Promise.all([
    request.get(`/api/teams/${team.team_id}/events`, { headers }).then((r) => r.json()),
    request.get(`/api/teams/${team.team_id}/members`, { headers }).then((r) => r.json()),
  ]);
  const mohan = (members as { user_id: string; email: string }[]).find(
    (m) => m.email === MOHAN.email,
  );
  if (!events[0] || !mohan) throw new Error("The seed's wedding or Mohan is missing.");
  return { eventId: events[0].id, eventName: events[0].name, mohanId: mohan.user_id, token };
}

/** Add a task on the wedding for Mohan, due `hoursFromNow` hours from now. Returns its id. */
export async function addTaskForMohan(
  request: APIRequestContext,
  w: Wedding,
  title: string,
  hoursFromNow: number,
): Promise<string> {
  const due = new Date(Date.now() + hoursFromNow * 3600_000).toISOString();
  const response = await request.post(`/api/events/${w.eventId}/tasks`, {
    headers: { Authorization: `Bearer ${w.token}` },
    data: { title, assignee_id: w.mohanId, due_at: due },
  });
  expect(response.status(), "task created").toBe(201);
  return (await response.json()).id;
}
