"use client";

import { ArrowLeftIcon, GlobeIcon, PencilIcon } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";

import { EventSettings } from "@/components/events/event-settings";
import { Timeline } from "@/components/events/timeline";
import { FullPageLoading } from "@/components/page-states";
import { PageShell, Panel } from "@/components/page-shell";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import { errorText } from "@/lib/api/unwrap";
import { ApiError } from "@/lib/auth/session";
import { countdown, dateRangeLabel, timezoneName, todayIn } from "@/lib/event-time";
import { useEvent, useFunctions } from "@/lib/queries/events";
import { useTeam } from "@/lib/queries/teams";

export function EventScreen() {
  const { eventId } = useParams<{ eventId: string }>();
  return (
    <PageShell>
      <EventView eventId={eventId} />
    </PageShell>
  );
}

function EventView({ eventId }: { eventId: string }) {
  const event = useEvent(eventId);
  const functions = useFunctions(eventId);
  const team = useTeam(event.data?.team_id ?? "");
  const [editing, setEditing] = useState(false);

  if (event.isError) {
    const missing = event.error instanceof ApiError && event.error.status === 404;
    return (
      <Panel className="flex flex-col items-start gap-4">
        <p className="text-lg">
          {missing ? "This event doesn't exist, or you're not in its team." : errorText(event.error)}
        </p>
        <Link href="/" className={buttonVariants()}>
          Go to my teams
        </Link>
      </Panel>
    );
  }
  if (event.isPending || functions.isPending || team.isPending) return <FullPageLoading />;
  if (functions.isError) return <p role="alert">{errorText(functions.error)}</p>;
  if (team.isError) return <p role="alert">{errorText(team.error)}</p>;

  const e = event.data;
  const canEdit = team.data.my_role === "planner";

  return (
    <>
      <div className="flex flex-col gap-3">
        <Link
          href={`/teams/${e.team_id}`}
          className="-ml-2 flex h-11 w-fit items-center gap-2 rounded-lg px-2 text-muted-foreground hover:bg-muted"
        >
          <ArrowLeftIcon className="size-5" aria-hidden />
          {team.data.name}
        </Link>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <h1 className="text-3xl font-semibold">{e.name}</h1>
          {canEdit && !editing && (
            <Button variant="outline" onClick={() => setEditing(true)}>
              <PencilIcon aria-hidden />
              Edit event
            </Button>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-3 text-lg">
          <span>{dateRangeLabel(e.starts_on, e.ends_on)}</span>
          <Badge variant="secondary" className="h-7 px-3 text-sm">
            {countdown(e.starts_on, e.ends_on, todayIn(e.timezone))}
          </Badge>
        </div>
        <p className="flex items-center gap-2 text-muted-foreground">
          <GlobeIcon className="size-5 shrink-0" aria-hidden />
          All times are {timezoneName(e.timezone)}.
        </p>
      </div>

      {editing ? (
        <EventSettings event={e} onDone={() => setEditing(false)} />
      ) : (
        <Timeline event={e} functions={functions.data} canEdit={canEdit} />
      )}
    </>
  );
}
