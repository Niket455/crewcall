import { CircleCheckIcon } from "lucide-react";

import { ReasonBadge } from "@/components/dashboard/needs-attention";
import { doneLabel, partLabel, partsWithTasks, percentDone, problemCounts } from "@/lib/dashboard";
import type { EventSummary } from "@/lib/queries/dashboard";

/**
 * Under a planner's event card: what's wrong (Late 3 · Stuck 1 ...), done vs total, and
 * progress per function folded away. Members never get this (the API won't give it to them).
 */
export function EventProgress({ summary }: { summary: EventSummary }) {
  const problems = problemCounts(summary);
  const parts = partsWithTasks(summary);

  return (
    <div className="flex flex-col gap-3 border-t px-4 pt-3 pb-4">
      {summary.total > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {problems.length > 0 ? (
            problems.map(({ reason, count }) => (
              <ReasonBadge key={reason} reason={reason} count={count} />
            ))
          ) : (
            <span className="inline-flex h-7 items-center gap-1 rounded-full bg-emerald-100 px-2.5 text-sm font-medium text-emerald-900 dark:bg-emerald-950 dark:text-emerald-200">
              <CircleCheckIcon className="size-4" aria-hidden />
              All on track
            </span>
          )}
        </div>
      )}
      <ProgressLine label={doneLabel(summary)} percent={percentDone(summary)} big />
      {parts.length > 0 && (
        <details className="group">
          <summary className="flex h-11 cursor-pointer items-center font-medium">
            Progress by part
          </summary>
          <ul className="flex flex-col gap-3 pt-1">
            {parts.map((part) => (
              <li key={part.function_id ?? "event"}>
                <ProgressLine
                  label={`${partLabel(part)}: ${doneLabel(part)}`}
                  percent={percentDone(part)}
                />
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}

function ProgressLine({ label, percent, big }: { label: string; percent: number; big?: boolean }) {
  return (
    <div className="flex flex-col gap-1.5">
      <span className={big ? "text-lg font-medium" : undefined}>{label}</span>
      <div
        role="progressbar"
        aria-label={label}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={percent}
        className="h-2.5 w-full overflow-hidden rounded-full bg-muted"
      >
        <div className="h-full rounded-full bg-emerald-600" style={{ width: `${percent}%` }} />
      </div>
    </div>
  );
}
