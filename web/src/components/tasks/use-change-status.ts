"use client";

import { toast } from "sonner";

import { errorText } from "@/lib/api/unwrap";
import { type Task, type TaskStatus, useSetTaskStatus } from "@/lib/queries/tasks";
import { statusChangedText } from "@/lib/task-words";

/**
 * Change a task's status with an "Undo" toast instead of an "Are you sure?" dialog: a wrong tap
 * is fixed in one more tap, and right taps (most of them) cost nothing.
 */
export function useChangeStatus() {
  const mutation = useSetTaskStatus();

  function change(
    task: Pick<Task, "id" | "event_id" | "title" | "status">,
    to: TaskStatus,
    canUndo = true,
  ) {
    const from = task.status;
    if (from === to) return;
    mutation.mutate(
      { id: task.id, eventId: task.event_id, status: to },
      {
        onSuccess: () => {
          toast.success(statusChangedText(task.title, to), {
            id: `status-${task.id}`, // a second tap replaces the toast instead of stacking
            duration: 6000,
            action: canUndo
              ? { label: "Undo", onClick: () => change({ ...task, status: to }, from, false) }
              : undefined,
          });
        },
        onError: (error) => toast.error(errorText(error), { id: `status-${task.id}` }),
      },
    );
  }

  return { change, pending: mutation.isPending };
}
