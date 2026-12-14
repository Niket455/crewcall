import type { Task } from "@/lib/queries/tasks";

/** A task with sensible defaults; override what the test is about. */
export function makeTask(overrides: Partial<Task> = {}): Task {
  return {
    id: "t1",
    event_id: "e1",
    function_id: null,
    title: "Book the DJ",
    description: null,
    priority: "medium",
    status: "todo",
    assignee_id: null,
    due_at: null,
    est_minutes: null,
    completed_at: null,
    created_at: "2027-01-01T00:00:00Z",
    updated_at: "2027-01-01T00:00:00Z",
    risk: null,
    ...overrides,
  };
}
