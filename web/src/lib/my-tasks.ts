/** My Tasks grouping, with no React in it: Late / Today / Coming up / No due time / Done. */
import { localDate, todayIn } from "@/lib/event-time";
import type { MyTask } from "@/lib/queries/tasks";

export type MyTaskGroup = "late" | "today" | "later" | "no_due" | "done";

export const GROUP_ORDER: MyTaskGroup[] = ["late", "today", "later", "no_due", "done"];

export const GROUP_LABEL: Record<MyTaskGroup, string> = {
  late: "Late",
  today: "Today",
  later: "Coming up",
  no_due: "No due time",
  done: "Done",
};

type Groupable = Pick<MyTask, "status" | "due_at" | "event_timezone" | "completed_at">;

/**
 * Which group a task goes in. "Today" is the event's today, not the phone's: a helper in Dubai
 * working on a Jaipur wedding sees the Jaipur day, like every other time in the app.
 */
export function myTaskGroup(task: Groupable, now: Date = new Date()): MyTaskGroup {
  if (task.status === "done") return "done";
  if (!task.due_at) return "no_due";
  if (new Date(task.due_at) <= now) return "late";
  const tz = task.event_timezone;
  return localDate(task.due_at, tz) === todayIn(tz, now) ? "today" : "later";
}

/**
 * One list from the two halves of My Tasks (open tasks + loaded pages of done ones), each task
 * once. Right after a status change a task can sit in both until the next refetch moves it; the
 * open list's copy wins (that's where an optimistic change lands first).
 */
export function mergeMyTasks<T extends { id: string }>(open: T[], done: T[]): T[] {
  const seen = new Set(open.map((t) => t.id));
  return [...open, ...done.filter((t) => !seen.has(t.id))];
}

/**
 * Tasks per group. Open groups keep the API's order (soonest due first); Done shows the most
 * recently finished first, since that's what someone checking their work looks for.
 */
export function groupMyTasks<T extends Groupable>(
  tasks: T[],
  now: Date = new Date(),
): Record<MyTaskGroup, T[]> {
  const groups = Object.fromEntries(GROUP_ORDER.map((g) => [g, [] as T[]])) as Record<
    MyTaskGroup,
    T[]
  >;
  for (const task of tasks) groups[myTaskGroup(task, now)].push(task);
  groups.done.sort((a, b) => (b.completed_at ?? "").localeCompare(a.completed_at ?? ""));
  return groups;
}
