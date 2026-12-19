/**
 * Browser-side session: the access token lives only in this module's memory.
 *
 * Why memory and not localStorage: anything in localStorage can be read by any script on the
 * page, so one XSS bug would leak a token. Memory is gone on reload, and that's fine: on load we
 * call /session/refresh, which uses the httpOnly cookie to get a fresh access token.
 */

import type { components } from "@/lib/api/schema";

let accessToken: string | null = null;
const listeners = new Set<() => void>();

export function getAccessToken(): string | null {
  return accessToken;
}

export function setAccessToken(token: string | null): void {
  accessToken = token;
  listeners.forEach((listener) => listener());
}

/** Called whenever the token changes (e.g. a refresh fails and we are signed out). */
export function onAccessTokenChange(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

/** The server could not be reached or failed (not "you are signed out"). */
export class OfflineError extends Error {}

/**
 * FastAPI said no; `message` is already plain language for the screen. `requestId` (only on
 * errors on our side) finds the request in our logs: the screen shows its first 8 characters.
 */
export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly requestId?: string,
  ) {
    super(message);
  }
}

type SessionAction = "login" | "demo" | "register" | "refresh" | "logout";

async function callSession(action: SessionAction, body?: unknown) {
  try {
    return await fetch(`/session/${action}`, {
      method: "POST",
      // x-crewcall: the handlers refuse requests without it (CSRF defence on top of SameSite).
      headers: { "x-crewcall": "1", ...(body ? { "Content-Type": "application/json" } : {}) },
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new OfflineError("No connection");
  }
}

let refreshing: Promise<string | null> | null = null;

/**
 * Get a new access token using the cookie. Returns null when signed out; throws OfflineError
 * when the server can't be reached (so we don't wrongly send the user to the login page).
 *
 * Only one refresh runs at a time, in this tab and across tabs. FastAPI rotates refresh tokens
 * and treats a reused one as theft (it revokes the whole session), so two tabs refreshing with
 * the same cookie at once would log the user out. The Web Locks API queues them: the second tab
 * waits, then refreshes with the cookie the first tab just received.
 */
export function refreshSession(): Promise<string | null> {
  refreshing ??= withCrossTabLock(async () => {
    const response = await callSession("refresh");
    if (response.status === 401 || response.status === 403) {
      setAccessToken(null);
      return null;
    }
    if (!response.ok) throw new OfflineError(`Refresh failed: ${response.status}`);
    const { access_token } = (await response.json()) as { access_token: string };
    setAccessToken(access_token);
    return access_token;
  }).finally(() => {
    refreshing = null;
  });
  return refreshing;
}

function withCrossTabLock<T>(work: () => Promise<T>): Promise<T> {
  if (typeof navigator !== "undefined" && navigator.locks) {
    return navigator.locks.request("crewcall-session-refresh", work) as Promise<T>;
  }
  return work();
}

/** Create an account. Doesn't log in. */
export async function register(body: components["schemas"]["RegisterIn"]): Promise<void> {
  const response = await callSession("register", body);
  if (!response.ok) throw await apiError(response);
}

export async function logIn(email: string, password: string): Promise<void> {
  await startSession("login", { email, password });
}

export type DemoRole = components["schemas"]["DemoIn"]["role"];

/** Sign in as one of the demo's two people. */
export async function logInDemo(role: DemoRole): Promise<void> {
  await startSession("demo", { role });
}

async function startSession(action: "login" | "demo", body: unknown): Promise<void> {
  const response = await callSession(action, body);
  if (!response.ok) throw await apiError(response);
  const { access_token } = (await response.json()) as { access_token: string };
  setAccessToken(access_token);
}

export async function logOut(): Promise<void> {
  try {
    await callSession("logout");
  } finally {
    setAccessToken(null);
  }
}

/** Turn a FastAPI error response into an ApiError with a message people can understand. */
export async function apiError(response: Response): Promise<ApiError> {
  let detail: unknown;
  try {
    detail = ((await response.json()) as { detail?: unknown }).detail;
  } catch {
    detail = undefined;
  }
  return new ApiError(friendlyMessage(response.status, detail), response.status);
}

const PLAIN_WORDS: Record<string, string> = {
  "Invalid email or password": "That email or password is not right. Please try again.",
  "Email already registered": "An account with this email already exists. Try logging in.",
  "No team with this join code":
    "We couldn't find a team with that code. Check the code with your planner.",
  "Your request to join this team is already pending":
    "You've already asked to join this team. A planner needs to approve you.",
  "You are already a member of this team": "You're already in this team.",
  "A team with this name already exists in this workspace":
    "You already have a team with this name. Pick another name.",
  "Task not found": "This task was deleted, or it isn't given to you any more.",
  "Comment not found": "This comment was deleted.",
  "Function not found": "Someone deleted this part of the event.",
  "Event not found": "This event was deleted, or you're not in its team any more.",
  "ends_on must be on or after starts_on": "The last day can't be before the first day.",
  "end_at must be after start_at": "The end time must be after the start time.",
  "Unknown timezone; use an IANA name like 'Asia/Kolkata'": "Please pick a timezone from the list.",
};

export function friendlyMessage(status: number, detail: unknown): string {
  if (typeof detail === "string") return PLAIN_WORDS[detail] ?? detail;
  if (Array.isArray(detail) && detail.length > 0) {
    // FastAPI validation errors: [{loc: ["body", "password"], msg: "..."}]
    const first = detail[0] as { loc?: unknown[]; msg?: string };
    const field = first.loc?.at(-1);
    if (field === "password") return "Password must be at least 8 characters.";
    if (field === "email") return "Please enter a valid email address.";
    if (first.msg) {
      const msg = first.msg.replace(/^Value error, /, "");
      return PLAIN_WORDS[msg] ?? msg;
    }
  }
  if (status >= 500) return "Something went wrong on our side. Please try again in a minute.";
  return "Something went wrong. Please try again.";
}
