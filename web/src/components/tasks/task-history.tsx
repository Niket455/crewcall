"use client";

import { HistoryIcon } from "lucide-react";
import { useState } from "react";

import { blockingError, errorText } from "@/lib/api/unwrap";
import { whenLabel } from "@/lib/event-time";
import { useTaskActivity } from "@/lib/queries/tasks";
import { activitySentence } from "@/lib/task-words";

type Props = {
  taskId: string;
  timeZone: string;
  nameOf: (userId: string) => string | undefined;
};

/** "Asha gave it to Ravi · Today, 2:14 pm". Closed by default; loads only when opened. */
export function TaskHistory({ taskId, timeZone, nameOf }: Props) {
  const [open, setOpen] = useState(false);
  const activity = useTaskActivity(taskId, open);
  const error = blockingError(activity);

  return (
    <details
      className="rounded-xl ring-1 ring-foreground/10"
      onToggle={(e) => setOpen(e.currentTarget.open)}
    >
      <summary className="flex h-12 cursor-pointer items-center gap-2 px-3 text-lg font-semibold">
        <HistoryIcon className="size-5" aria-hidden />
        History
      </summary>
      <div className="px-3 pb-3">
        {activity.isPending && open && <p className="text-muted-foreground">Loading…</p>}
        {error !== null && <p role="alert">{errorText(error)}</p>}
        {activity.data && (
          <ol className="flex flex-col gap-2">
            {/* The API sends newest first: "what happened last?" is the usual question. */}
            {activity.data.map((entry) => (
              <li key={entry.id} className="flex flex-col">
                <span>{activitySentence(entry, nameOf)}</span>
                <span className="text-sm text-muted-foreground">
                  {whenLabel(entry.created_at, timeZone)}
                </span>
              </li>
            ))}
          </ol>
        )}
      </div>
    </details>
  );
}
