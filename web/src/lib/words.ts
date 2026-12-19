/**
 * The words the UI uses for API values. Helpers aren't tech people: no "member_status",
 * "in_progress" or "workspace" on screen. Keep every label here so the wording stays consistent.
 */
import type { Role } from "@/lib/queries/teams";

export function roleLabel(role: Role, isOwner = false): string {
  if (isOwner) return "Owner";
  return role === "planner" ? "Planner" : "Team member";
}

/** What a role may do, for the "who can do what" hint on the People screen. */
export const ROLE_HELP: Record<"owner" | Role, string> = {
  owner: "Runs the company. Can do everything, in every team.",
  planner: "Plans events, gives out tasks and lets new people in.",
  member: "Sees and updates the tasks given to them.",
};

/** The "company or group" a planner works under. The API calls it a workspace. */
export const WORKSPACE_WORD = "company";

/** The demo is rebuilt under whoever is using it, so its pages can vanish at any moment. */
export const DEMO_RESTARTED = "The demo just started over with a fresh wedding.";

/** The error and not-found pages (app/error.tsx, global-error.tsx, not-found.tsx). */
export const PAGE_TROUBLE = {
  errorTitle: "Something went wrong",
  errorHelp: "It's not something you did. Try again, or go back to your tasks.",
  codeHelp: "If it keeps happening, tell your planner this code:",
  notFoundTitle: "We couldn't find that page",
  notFoundHelp: "The link may be old, or the page was removed.",
  tryAgain: "Try again",
  home: "Go to my tasks",
};
