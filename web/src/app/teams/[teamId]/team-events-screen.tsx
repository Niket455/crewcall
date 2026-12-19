"use client";

import { CalendarDaysIcon, PlusIcon } from "lucide-react";
import Link from "next/link";

import { NeedsAttention } from "@/components/dashboard/needs-attention";
import { EventCard } from "@/components/events/event-card";
import { FullPageLoading } from "@/components/page-states";
import { Panel, Section } from "@/components/page-shell";
import { TeamFrame } from "@/components/teams/team-frame";
import { buttonVariants } from "@/components/ui/button";
import { blockingError, errorText } from "@/lib/api/unwrap";
import { useAuth, useIsDemo } from "@/lib/auth/auth-provider";
import { countdown, todayIn } from "@/lib/event-time";
import { type EventItem, useTeamEvents } from "@/lib/queries/events";
import { type TeamDashboard, useTeamDashboard } from "@/lib/queries/dashboard";
import { type Team, useMembers } from "@/lib/queries/teams";

export function TeamEventsScreen() {
  return <TeamFrame>{(team) => <TeamEvents team={team} />}</TeamFrame>;
}

/** The Events tab body. Exported for tests. */
export function TeamEvents({ team }: { team: Team }) {
  const events = useTeamEvents(team.id);
  const isPlanner = team.my_role === "planner";
  const isDemo = useIsDemo();
  const canAddEvents = isPlanner && !isDemo;
  // Planners only: members would get a 403, and the page stays as it was for them.
  const dashboard = useTeamDashboard(team.id, isPlanner);
  const dashboardError = blockingError(dashboard);
  const newEventLink = (
    <Link href={`/teams/${team.id}/events/new`} className={buttonVariants({ size: "lg" })}>
      <PlusIcon aria-hidden />
      New event
    </Link>
  );

  const error = blockingError(events);
  if (error) return <p role="alert">{errorText(error)}</p>;
  if (!events.data) return <FullPageLoading />;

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
        {canAddEvents && newEventLink}
      </Panel>
    );
  }

  // Upcoming and running events first (soonest first); finished ones after, most recent first.
  const isFinished = (e: EventItem) =>
    countdown(e.starts_on, e.ends_on, todayIn(e.timezone)) === "Finished";
  const current = events.data.filter((e) => !isFinished(e));
  const past = events.data.filter(isFinished).reverse();
  const summaries = new Map(dashboard.data?.events.map((s) => [s.event_id, s]));

  return (
    <>
      {canAddEvents && <div className="flex justify-end">{newEventLink}</div>}
      {isPlanner && current.length > 0 && (
        <>
          {dashboard.isPending && <p className="text-muted-foreground">Checking what needs you…</p>}
          {dashboardError !== null && <p role="alert">{errorText(dashboardError)}</p>}
          {dashboard.data && <PlannerNeeds team={team} dashboard={dashboard.data} />}
        </>
      )}
      {current.length > 0 && (
        <Section title="Coming up">
          <div className="flex flex-col gap-3">
            {current.map((event) => (
              <EventCard key={event.id} event={event} summary={summaries.get(event.id)} />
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

function PlannerNeeds({ team, dashboard }: { team: Team; dashboard: TeamDashboard }) {
  const auth = useAuth();
  const members = useMembers(team.id);
  const me = auth.status === "signed-in" ? auth.user.id : null;
  const names = new Map(members.data?.map((m) => [m.user_id, m.full_name]));
  const personName = (id: string | null) => {
    if (id === null) return "Not given out";
    if (id === me) return "You";
    // Until the member list arrives nobody is known yet, so don't say they left.
    if (!members.data) return "…";
    return names.get(id) ?? "Someone who left";
  };
  return <NeedsAttention dashboard={dashboard} personName={personName} />;
}
