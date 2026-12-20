/** Board logic with no React in it: filters, grouping and what a task form changed. */
import { localDate, localTime } from "@/lib/event-time";
import type { Task, TaskChanges, TaskInput, TaskStatus } from "@/lib/queries/tasks";
import { STATUS_ORDER } from "@/lib/task-words";

/** "open" = everything not done: what a helper still has to do. */
export type StatusFilter = "open" | TaskStatus;
/** A function's id, "event" (whole-event tasks) or "all". */
export type FunctionFilter = "all" | "event" | string;
/** A member's user id, "none" (not given out) or "all". */
export type PersonFilter = "all" | "none" | string;

export type BoardFilters = { functionId: FunctionFilter; assigneeId: PersonFilter };

export function filterTasks(tasks: Task[], { functionId, assigneeId }: BoardFilters): Task[] {
  return tasks.filter((t) => {
    if (functionId === "event" && t.function_id !== null) return false;
    if (functionId !== "all" && functionId !== "event" && t.function_id !== functionId) return false;
    if (assigneeId === "none" && t.assignee_id !== null) return false;
    if (assigneeId !== "all" && assigneeId !== "none" && t.assignee_id !== assigneeId) return false;
    return true;
  });
}

export function matchesStatus(task: Pick<Task, "status">, filter: StatusFilter): boolean {
  return filter === "open" ? task.status !== "done" : task.status === filter;
}

/** Tasks per status column, keeping the API's order (soonest due first). */
export function groupByStatus(tasks: Task[]): Record<TaskStatus, Task[]> {
  const groups = Object.fromEntries(STATUS_ORDER.map((s) => [s, [] as Task[]])) as Record<
    TaskStatus,
    Task[]
  >;
  for (const task of tasks) groups[task.status].push(task);
  return groups;
}

/**
 * Dragging on the wide board: the status a card dropped on column `overId` moves to, or null when
 * nothing should happen (dropped outside a column, or back on its own column). The change itself
 * is the same as the buttons' (`useChangeStatus`): same permissions, same Undo.
 */
export function dropStatus(
  task: Pick<Task, "status">,
  overId: string | number | null | undefined,
): TaskStatus | null {
  const to = STATUS_ORDER.find((s) => s === overId);
  return to && to !== task.status ? to : null;
}

/**
 * The day of a one-day event ("YYYY-MM-DD"), else null. The task form fills it in when a due
 * time is picked with no date: on such an event there's only one day it can be. Not filled in
 * up front, because a date needs a time (a name alone must still save) and prep tasks are due
 * on earlier days.
 */
export function onlyEventDay(event: { starts_on: string; ends_on: string }): string | null {
  return event.starts_on === event.ends_on ? event.starts_on : null;
}

/** The venue-local "YYYY-MM-DDTHH:MM" a form shows for a stored UTC due time. */
export function localDueValue(dueAt: string | null, timeZone: string): string | null {
  return dueAt ? `${localDate(dueAt, timeZone)}T${localTime(dueAt, timeZone)}` : null;
}

const DETAILS = [
  "title",
  "description",
  "function_id",
  "assignee_id",
  "priority",
  "due_at",
  "est_minutes",
] as const satisfies (keyof Task)[];

/** Whether everything the edit form shows is the same. Status isn't in the form. */
export function sameDetails(a: Task, b: Task): boolean {
  return DETAILS.every((field) => a[field] === b[field]);
}

/**
 * Only the fields the planner actually changed, for PATCH. `task` is the task as the form first
 * showed it: compared with a newer copy, a field someone else changed would look like ours and
 * their change would be undone. Sending unchanged fields would be
 * harmless for the data but would put noise like "changed the due time" in the task's history.
 */
export function changedFields(task: Task, values: TaskInput, timeZone: string): TaskChanges {
  const changes: TaskChanges = {};
  if (values.title !== task.title) changes.title = values.title;
  if ((values.description ?? null) !== task.description) {
    changes.description = values.description ?? null;
  }
  if ((values.function_id ?? null) !== task.function_id) {
    changes.function_id = values.function_id ?? null;
  }
  if ((values.assignee_id ?? null) !== task.assignee_id) {
    changes.assignee_id = values.assignee_id ?? null;
  }
  if (values.priority && values.priority !== task.priority) changes.priority = values.priority;
  if ((values.due_at ?? null) !== localDueValue(task.due_at, timeZone)) {
    changes.due_at = values.due_at ?? null;
  }
  if ((values.est_minutes ?? null) !== task.est_minutes) {
    changes.est_minutes = values.est_minutes ?? null;
  }
  return changes;
}
