"use client";

import { CalendarDaysIcon, PlusIcon } from "lucide-react";
import Link from "next/link";

import { EventCard } from "@/components/events/event-card";
import { FullPageLoading } from "@/components/page-states";
import { Panel, Section } from "@/components/page-shell";
import { TeamFrame } from "@/components/teams/team-frame";
import { buttonVariants } from "@/components/ui/button";
import { errorText } from "@/lib/api/unwrap";
import { countdown, todayIn } from "@/lib/event-time";
import { type EventItem, useTeamEvents } from "@/lib/queries/events";
import type { Team } from "@/lib/queries/teams";

export function TeamEventsScreen() {
  return <TeamFrame>{(team) => <Events team={team} />}</TeamFrame>;
}

function Events({ team }: { team: Team }) {
  const events = useTeamEvents(team.id);
  const isPlanner = team.my_role === "planner";
  const newEventLink = (
    <Link href={`/teams/${team.id}/events/new`} className={buttonVariants({ size: "lg" })}>
      <PlusIcon aria-hidden />
      New event
    </Link>
  );

  if (events.isPending) return <FullPageLoading />;
  if (events.isError) return <p role="alert">{errorText(events.error)}</p>;

  if (events.data.length === 0) {
    return (
      <Panel className="flex flex-col items-center gap-3 p-8 text-center">
        <CalendarDaysIcon className="size-10 text-muted-foreground" aria-hidden />
        <p className="text-lg font-semibold">No events yet</p>
        <p className="text-muted-foreground">
          {isPlanner
            ? "Add your first event, like a wedding, then plan its functions day by day."
            : "Your planner will add events here."}
        </p>
        {isPlanner && newEventLink}
      </Panel>
    );
  }

  // Upcoming and running events first (soonest first); finished ones after, most recent first.
  const isFinished = (e: EventItem) =>
    countdown(e.starts_on, e.ends_on, todayIn(e.timezone)) === "Finished";
  const current = events.data.filter((e) => !isFinished(e));
  const past = events.data.filter(isFinished).reverse();

  return (
    <>
      {isPlanner && <div className="flex justify-end">{newEventLink}</div>}
      {current.length > 0 && (
        <Section title="Coming up">
          <div className="flex flex-col gap-3">
            {current.map((event) => (
              <EventCard key={event.id} event={event} />
            ))}
          </div>
        </Section>
      )}
      {past.length > 0 && (
        <Section title="Finished">
          <div className="flex flex-col gap-3">
            {past.map((event) => (
              <EventCard key={event.id} event={event} />
            ))}
          </div>
        </Section>
      )}
    </>
  );
}
