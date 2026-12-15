"use client";

import { useRouter } from "next/navigation";

import { EventForm } from "@/components/events/event-form";
import { Panel, Section } from "@/components/page-shell";
import { TeamFrame } from "@/components/teams/team-frame";
import { errorText } from "@/lib/api/unwrap";
import { useIsDemo } from "@/lib/auth/auth-provider";
import { useCreateEvent } from "@/lib/queries/events";
import type { Team } from "@/lib/queries/teams";

export function NewEventScreen() {
  return <TeamFrame>{(team) => <NewEvent team={team} />}</TeamFrame>;
}

function NewEvent({ team }: { team: Team }) {
  const router = useRouter();
  const create = useCreateEvent(team.id);
  const isDemo = useIsDemo();

  if (isDemo) {
    return <Panel>The demo can&apos;t add events. Create your own account to try it.</Panel>;
  }
  if (team.my_role !== "planner") {
    return <Panel>Only planners can add events. Ask a planner in {team.name}.</Panel>;
  }

  return (
    <Section title="New event" description="Next you'll add its functions, day by day.">
      <Panel>
        <EventForm
          submitLabel="Create event"
          pendingLabel="Creating…"
          pending={create.isPending}
          error={create.isError ? errorText(create.error) : null}
          onSubmit={(values) =>
            create.mutate(values, { onSuccess: (event) => router.push(`/events/${event.id}`) })
          }
          onCancel={() => router.back()}
        />
      </Panel>
    </Section>
  );
}
