import { CalendarDaysIcon, ChevronRightIcon } from "lucide-react";
import Link from "next/link";

import { EventProgress } from "@/components/dashboard/event-progress";
import { Badge } from "@/components/ui/badge";
import { countdown, dateRangeLabel, todayIn } from "@/lib/event-time";
import type { EventSummary } from "@/lib/queries/dashboard";
import type { EventItem } from "@/lib/queries/events";

/**
 * One event in the team's list. Planners also get `summary` (from the dashboard): the counts
 * and progress go underneath, outside the link, so "Progress by part" can open on its own.
 */
export function EventCard({ event, summary }: { event: EventItem; summary?: EventSummary }) {
  const when = countdown(event.starts_on, event.ends_on, todayIn(event.timezone));
  const finished = when === "Finished";
  const link = (
    <Link
      href={`/events/${event.id}`}
      className={`flex min-h-20 items-center justify-between gap-3 rounded-2xl p-4 transition-colors hover:bg-muted focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none ${summary ? "" : "bg-card ring-1 ring-foreground/10"} ${finished ? "opacity-70" : ""}`}
    >
      <div className="flex min-w-0 items-center gap-3">
        <CalendarDaysIcon className="size-7 shrink-0 text-muted-foreground" aria-hidden />
        {/* Stacked, not side by side: on a narrow phone the name gets the full width. */}
        <div className="flex min-w-0 flex-col gap-1">
          <p className="text-xl font-semibold break-words">{event.name}</p>
          <p className="text-muted-foreground">{dateRangeLabel(event.starts_on, event.ends_on)}</p>
          <Badge variant={finished ? "outline" : "secondary"} className="h-7 px-3 text-sm">
            {when}
          </Badge>
        </div>
      </div>
      <ChevronRightIcon className="size-6 shrink-0 text-muted-foreground" aria-hidden />
    </Link>
  );

  if (!summary) return link;
  return (
    <article
      aria-label={event.name}
      className="flex flex-col rounded-2xl bg-card ring-1 ring-foreground/10"
    >
      {link}
      <EventProgress summary={summary} />
    </article>
  );
}
