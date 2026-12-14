/** Words and numbers for the planner dashboard. Same words as the board: Late, Stuck, At risk. */
import type {
  AttentionItem,
  AttentionReason,
  EventSummary,
  FunctionProgress,
} from "@/lib/queries/dashboard";
import { RISK_LABEL, STATUS_LABEL } from "@/lib/task-words";

export const REASON_ORDER: AttentionReason[] = ["late", "stuck", "at_risk", "not_given_out"];

export const REASON_LABEL: Record<AttentionReason, string> = {
  late: RISK_LABEL.overdue,
  stuck: STATUS_LABEL.blocked,
  at_risk: RISK_LABEL.at_risk,
  not_given_out: "Not given out",
};

/** "8 of 12 done", or "No tasks yet". */
export function doneLabel({ done, total }: { done: number; total: number }): string {
  return total === 0 ? "No tasks yet" : `${done} of ${total} done`;
}

/** Whole percent done, 0 when there are no tasks. */
export function percentDone({ done, total }: { done: number; total: number }): number {
  return total === 0 ? 0 : Math.round((done / total) * 100);
}

/** The problem counts worth showing on an event card, most urgent first; zeros left out. */
export function problemCounts(summary: EventSummary): { reason: AttentionReason; count: number }[] {
  return REASON_ORDER.map((reason) => ({
    reason,
    count: summary[reason],
  })).filter((c) => c.count > 0);
}

/** "Sangeet", or "Whole event" for tasks not under any function. */
export function partLabel(part: Pick<FunctionProgress, "name">): string {
  return part.name ?? "Whole event";
}

/** Parts worth listing under "Progress by part": the ones that have tasks. */
export function partsWithTasks(summary: EventSummary): FunctionProgress[] {
  return summary.functions.filter((f) => f.total > 0);
}

/** Opens the event's task board with this task's drawer open; Back returns here. */
export function attentionHref(item: Pick<AttentionItem, "id" | "event_id">): string {
  return `/events/${item.event_id}?view=tasks&task=${item.id}`;
}

/** Shown under a capped list: "And 14 more. …". Null when everything is listed. */
export function moreText(shown: number, total: number): string | null {
  const more = total - shown;
  if (more <= 0) return null;
  return `And ${more} more. Open an event's Tasks to see them all.`;
}
