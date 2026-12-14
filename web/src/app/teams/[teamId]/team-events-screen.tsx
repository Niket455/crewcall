"use client";

import { CalendarDaysIcon } from "lucide-react";

import { Panel } from "@/components/page-shell";
import { TeamFrame } from "@/components/teams/team-frame";

export function TeamEventsScreen() {
  return (
    <TeamFrame>
      {/* Slice 3 (events + timeline) replaces this. */}
      {() => (
        <Panel className="flex flex-col items-center gap-3 p-8 text-center">
          <CalendarDaysIcon className="size-10 text-muted-foreground" aria-hidden />
          <p className="text-lg">No events yet.</p>
          <p className="text-muted-foreground">Events and their timelines come in the next update.</p>
        </Panel>
      )}
    </TeamFrame>
  );
}
