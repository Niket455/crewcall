"use client";

import {
  CalendarClockIcon,
  CircleCheckIcon,
  ClockAlertIcon,
  LayersIcon,
  OctagonAlertIcon,
  TriangleAlertIcon,
  UserIcon,
  UserXIcon,
} from "lucide-react";
import Link from "next/link";

import { Section } from "@/components/page-shell";
import { myTaskPart } from "@/components/tasks/my-tasks";
import { Meta } from "@/components/tasks/task-card";
import { attentionHref, moreText, REASON_LABEL } from "@/lib/dashboard";
import { whenLabel } from "@/lib/event-time";
import type { AttentionItem, AttentionReason, TeamDashboard } from "@/lib/queries/dashboard";

/** Colour always comes with a word and an icon. Same colours as the board's badges. */
const REASON_STYLE: Record<AttentionReason, string> = {
  late: "bg-red-100 text-red-900 dark:bg-red-950 dark:text-red-200",
  stuck: "bg-orange-100 text-orange-900 dark:bg-orange-950 dark:text-orange-200",
  at_risk: "bg-amber-100 text-amber-900 dark:bg-amber-950 dark:text-amber-200",
  not_given_out: "bg-muted text-foreground ring-1 ring-foreground/15",
};

const REASON_ICON: Record<AttentionReason, typeof ClockAlertIcon> = {
  late: ClockAlertIcon,
  stuck: OctagonAlertIcon,
  at_risk: TriangleAlertIcon,
  not_given_out: UserXIcon,
};

/** "Late", "Stuck 2", ...: a reason, optionally with a count. */
export function ReasonBadge({ reason, count }: { reason: AttentionReason; count?: number }) {
  const Icon = REASON_ICON[reason];
  return (
    <span
      className={`inline-flex h-7 shrink-0 items-center gap-1 rounded-full px-2.5 text-sm font-medium ${REASON_STYLE[reason]}`}
    >
      <Icon className="size-4" aria-hidden />
      {REASON_LABEL[reason]}
      {count !== undefined && <span className="font-semibold">{count}</span>}
    </span>
  );
}

/**
 * The planner's "what needs me now?" list across the team's events: late first, then stuck,
 * at risk, and tasks nobody has yet that are due within two days. Each opens on its event's
 * board, where the planner can reassign it or move its due time.
 */
export function NeedsAttention({
  dashboard,
  personName,
}: {
  dashboard: TeamDashboard;
  personName: (userId: string | null) => string;
}) {
  const items = dashboard.needs_attention;
  const more = moreText(items.length, dashboard.needs_attention_total);

  return (
    <Section title="Needs you now">
      {items.length === 0 ? (
        <div className="flex items-center gap-3 rounded-2xl bg-card p-4 text-lg ring-1 ring-foreground/10">
          <CircleCheckIcon className="size-7 shrink-0 text-emerald-600" aria-hidden />
          Nothing needs you right now.
        </div>
      ) : (
        <ul className="flex flex-col gap-3">
          {items.map((item) => (
            <li key={item.id}>
              <AttentionRow item={item} personName={personName} />
            </li>
          ))}
        </ul>
      )}
      {more && <p className="text-muted-foreground">{more}</p>}
    </Section>
  );
}

function AttentionRow({
  item,
  personName,
}: {
  item: AttentionItem;
  personName: (userId: string | null) => string;
}) {
  return (
    <Link
      href={attentionHref(item)}
      className="flex flex-col gap-2 rounded-2xl bg-card p-4 ring-1 ring-foreground/10 transition-colors hover:bg-muted focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none"
    >
      <div className="flex flex-wrap items-center gap-2">
        <ReasonBadge reason={item.reason} />
        <span className="text-lg leading-snug font-medium">{item.title}</span>
      </div>
      <dl className="flex flex-col gap-1 text-muted-foreground">
        <Meta icon={LayersIcon} label="Part of">
          {myTaskPart(item)}
        </Meta>
        <Meta icon={UserIcon} label="Who">
          {personName(item.assignee_id)}
        </Meta>
        {item.due_at && (
          <Meta icon={CalendarClockIcon} label="Due">
            {whenLabel(item.due_at, item.event_timezone)}
          </Meta>
        )}
      </dl>
    </Link>
  );
}
