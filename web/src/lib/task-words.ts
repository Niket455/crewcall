/**
 * The words tasks use on screen. Helpers see "To do / Doing / Stuck / Done" and "Late", never
 * "in_progress", "blocked" or "overdue". Keep every task label here so the wording stays the same
 * on the board, the drawer, My Tasks and notifications.
 */
import type { ActivityEntry, TaskPriority, TaskStatus } from "@/lib/queries/tasks";

export const STATUS_ORDER: TaskStatus[] = ["todo", "in_progress", "blocked", "done"];

export const STATUS_LABEL: Record<TaskStatus, string> = {
  todo: "To do",
  in_progress: "Doing",
  blocked: "Stuck",
  done: "Done",
};

export const PRIORITY_ORDER: TaskPriority[] = ["low", "medium", "high", "urgent"];

export const PRIORITY_LABEL: Record<TaskPriority, string> = {
  low: "Low",
  medium: "Normal",
  high: "High",
  urgent: "Urgent",
};

export const RISK_LABEL = { overdue: "Late", at_risk: "At risk" } as const;

/** The one big button on a task card: the obvious next step. Done tasks have none. */
export function nextStep(status: TaskStatus): { label: string; to: TaskStatus } | null {
  switch (status) {
    case "todo":
      return { label: "Start", to: "in_progress" };
    case "in_progress":
      return { label: "Done", to: "done" };
    case "blocked":
      return { label: "Start again", to: "in_progress" };
    case "done":
      return null;
  }
}

/** The toast after a status change: "“Book the DJ” is now Doing". */
export function statusChangedText(title: string, status: TaskStatus): string {
  return `“${title}” is now ${STATUS_LABEL[status]}`;
}

/** Field names in "Ravi changed the due time and notes". */
const FIELD_WORDS: Record<string, string> = {
  title: "the name",
  description: "the notes",
  function_id: "which part of the event",
  priority: "how important it is",
  due_at: "the due time",
  est_minutes: "the time needed",
};

function joinWords(words: string[]): string {
  if (words.length <= 1) return words.join("");
  return `${words.slice(0, -1).join(", ")} and ${words.at(-1)}`;
}

type To<T> = { from?: T | null; to?: T | null };

/**
 * One history line in plain words: "Asha gave it to Ravi", "Ravi marked it Done".
 * `nameOf` turns a user id into a name (from the team's member list).
 */
export function activitySentence(
  entry: Pick<ActivityEntry, "action" | "actor_name" | "details">,
  nameOf: (userId: string) => string | undefined,
): string {
  const who = entry.actor_name ?? "Someone";
  const details = entry.details as Record<string, unknown>;

  switch (entry.action) {
    case "task.created":
      return `${who} added this task`;
    case "task.status_changed": {
      const to = (details as To<TaskStatus>).to;
      if (to === "done") return `${who} marked it Done`;
      if (to === "blocked") return `${who} marked it Stuck`;
      if (to === "in_progress") return `${who} moved it to Doing`;
      return `${who} moved it back to To do`;
    }
    case "task.assigned": {
      const { from, to } = details as To<string>;
      const person = (id: string) => nameOf(id) ?? "someone who has left";
      if (to) return `${who} gave it to ${person(to)}`;
      return from ? `${who} took it off ${person(from)}` : `${who} took it off everyone`;
    }
    case "task.updated": {
      const changes = Object.keys((details.changes as Record<string, unknown>) ?? {});
      const words = changes.map((field) => FIELD_WORDS[field]).filter(Boolean);
      return words.length ? `${who} changed ${joinWords(words)}` : `${who} made a change`;
    }
    case "comment.added":
      return `${who} wrote a comment`;
    case "task.deleted":
      return `${who} deleted it`;
    default:
      return `${who} made a change`;
  }
}
