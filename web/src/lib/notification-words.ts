/**
 * Words for the bell. The API also sends a ready-made `message`, but in server wording
 * ("Overdue: X (was due Sun 14 Feb, 15:00 IST)"); here they match the rest of the app:
 * "Late", "Today, 3:00 pm".
 */
import { whenLabel } from "@/lib/event-time";
import type { AppNotification, NotificationKind } from "@/lib/queries/notifications";
import { RISK_LABEL } from "@/lib/task-words";

export const KIND_LABEL: Record<NotificationKind, string> = {
  overdue: RISK_LABEL.overdue, // "Late"
  due_2h: "Due soon",
  due_24h: "Due within a day",
};

/** "Was due Today, 3:00 pm" for late ones, "Due Today, 3:00 pm" otherwise. */
export function dueText(
  n: Pick<AppNotification, "kind" | "due_at" | "event_timezone">,
  now: Date = new Date(),
): string {
  const when = whenLabel(n.due_at, n.event_timezone, now);
  return n.kind === "overdue" ? `Was due ${when}` : `Due ${when}`;
}

/** Opens the task on its event's board with the drawer open (members see their own tasks). */
export function notificationHref(n: Pick<AppNotification, "event_id" | "task_id">): string {
  return `/events/${n.event_id}?view=tasks&task=${n.task_id}`;
}

/** The bell's accessible name: "Alerts, 3 new". */
export function bellLabel(unread: number | undefined): string {
  return unread ? `Alerts, ${unread} new` : "Alerts";
}

/** "9+" keeps the badge small. */
export function badgeText(unread: number): string {
  return unread > 9 ? "9+" : String(unread);
}
