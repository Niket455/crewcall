import { AlertTriangleIcon, ClockAlertIcon, FlagIcon } from "lucide-react";

import type { Task, TaskStatus } from "@/lib/queries/tasks";
import { PRIORITY_LABEL, RISK_LABEL, STATUS_LABEL } from "@/lib/task-words";

/** Colour always comes with a word (and for warnings an icon): never colour alone. */
const base = "inline-flex h-7 shrink-0 items-center gap-1 rounded-full px-2.5 text-sm font-medium";

const STATUS_STYLE: Record<TaskStatus, string> = {
  todo: "bg-muted text-foreground",
  in_progress: "bg-sky-100 text-sky-900 dark:bg-sky-950 dark:text-sky-200",
  blocked: "bg-orange-100 text-orange-900 dark:bg-orange-950 dark:text-orange-200",
  done: "bg-emerald-100 text-emerald-900 dark:bg-emerald-950 dark:text-emerald-200",
};

export function StatusBadge({ status }: { status: TaskStatus }) {
  return <span className={`${base} ${STATUS_STYLE[status]}`}>{STATUS_LABEL[status]}</span>;
}

export function RiskBadge({ risk }: { risk: Task["risk"] }) {
  if (!risk) return null;
  if (risk === "overdue") {
    return (
      <span className={`${base} bg-red-100 text-red-900 dark:bg-red-950 dark:text-red-200`}>
        <ClockAlertIcon className="size-4" aria-hidden />
        {RISK_LABEL.overdue}
      </span>
    );
  }
  return (
    <span className={`${base} bg-amber-100 text-amber-900 dark:bg-amber-950 dark:text-amber-200`}>
      <AlertTriangleIcon className="size-4" aria-hidden />
      {RISK_LABEL.at_risk}
    </span>
  );
}

/** Only High and Urgent get a badge: "Normal" on every card would just be noise. */
export function PriorityBadge({ priority }: { priority: Task["priority"] }) {
  if (priority !== "high" && priority !== "urgent") return null;
  const style =
    priority === "urgent"
      ? "bg-fuchsia-100 text-fuchsia-900 dark:bg-fuchsia-950 dark:text-fuchsia-200"
      : "ring-1 ring-foreground/15";
  return (
    <span className={`${base} ${style}`}>
      <FlagIcon className="size-4" aria-hidden />
      {PRIORITY_LABEL[priority]}
    </span>
  );
}
