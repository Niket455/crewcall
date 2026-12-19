"use client";

import {
  ArrowLeftIcon,
  CalendarDaysIcon,
  GlobeIcon,
  ListChecksIcon,
  PencilIcon,
} from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";

import { DraftWithAI } from "@/components/ai/draft-request";
import { EventSettings } from "@/components/events/event-settings";
import { Timeline } from "@/components/events/timeline";
import { FullPageLoading } from "@/components/page-states";
import { Narrow, PageShell, Panel } from "@/components/page-shell";
import { TaskBoard } from "@/components/tasks/task-board";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import { blockingError, errorText } from "@/lib/api/unwrap";
import { useAuth, useIsDemo } from "@/lib/auth/auth-provider";
import { ApiError } from "@/lib/auth/session";
import { countdown, dateRangeLabel, timezoneName, todayIn } from "@/lib/event-time";
import { useAIEnabled } from "@/lib/queries/ai";
import { useEvent, useFunctions } from "@/lib/queries/events";
import { useTeam } from "@/lib/queries/teams";
import { canManageTasks } from "@/lib/task-permissions";
import { useUrlParam } from "@/lib/use-url-param";
import { DEMO_RESTARTED } from "@/lib/words";

type View = "plan" | "tasks";

export function EventScreen() {
  const { eventId } = useParams<{ eventId: string }>();
  return (
    <PageShell wide>
      <EventView eventId={eventId} />
    </PageShell>
  );
}

function EventView({ eventId }: { eventId: string }) {
  const event = useEvent(eventId);
  const functions = useFunctions(eventId);
  const team = useTeam(event.data?.team_id ?? "");
  const auth = useAuth();
  const isDemo = useIsDemo();
  const viewParam = useUrlParam("view");
  const [editing, setEditing] = useState(false);
  const aiEnabled = useAIEnabled();

  const eventError = blockingError(event);
  if (eventError) {
    const missing = eventError instanceof ApiError && eventError.status === 404;
    return (
      <Narrow>
        <Panel className="flex flex-col items-start gap-4">
          <p className="text-lg">
            {!missing
              ? errorText(eventError)
              : isDemo
                ? DEMO_RESTARTED
                : "This event doesn't exist, or you're not in its team."}
          </p>
          <Link href="/" className={buttonVariants()}>
            Go to my teams
          </Link>
        </Panel>
      </Narrow>
    );
  }
  const error = blockingError(functions) ?? blockingError(team);
  if (error) return <p role="alert">{errorText(error)}</p>;
  if (!event.data || !functions.data || !team.data) return <FullPageLoading />;

  const e = event.data;
  const isPlanner = canManageTasks(team.data);
  const canEdit = isPlanner && !isDemo; // the event and its functions; tasks have their own rules
  const userId = auth.status === "signed-in" ? auth.user.id : "";
  // Members come to do their tasks; planners usually come to plan.
  const view: View =
    viewParam.value === "plan" || viewParam.value === "tasks"
      ? viewParam.value
      : isPlanner
        ? "plan"
        : "tasks";
  const tabs = [
    { view: "plan", label: "Plan", icon: CalendarDaysIcon },
    { view: "tasks", label: isPlanner ? "Tasks" : "My tasks", icon: ListChecksIcon },
  ] as const;

  return (
    <>
      <Narrow>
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
              <Button
                variant="outline"
                onClick={() => {
                  setEditing(true);
                  viewParam.replace("plan");
                }}
              >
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
          <nav aria-label="Event sections" className="grid grid-cols-2 gap-2">
            {tabs.map(({ view: v, label, icon: Icon }) => (
              <button
                key={v}
                type="button"
                aria-current={view === v ? "page" : undefined}
                onClick={() => {
                  setEditing(false);
                  viewParam.replace(v);
                }}
                className={`flex h-12 items-center justify-center gap-2 rounded-xl text-lg font-medium ring-1 ring-foreground/10 ${
                  view === v ? "bg-primary text-primary-foreground" : "bg-card hover:bg-muted"
                }`}
              >
                <Icon className="size-5" aria-hidden />
                {label}
              </button>
            ))}
          </nav>
        </div>
      </Narrow>

      {view === "tasks" ? (
        <TaskBoard event={e} team={team.data} functions={functions.data} userId={userId} />
      ) : (
        <Narrow>
          {editing ? (
            <EventSettings event={e} onDone={() => setEditing(false)} />
          ) : (
            <>
              {/* Demo planners may draft too: the demo shares 30 AI calls a day. */}
              {isPlanner && aiEnabled && <DraftWithAI eventId={e.id} />}
              <Timeline event={e} functions={functions.data} canEdit={canEdit} />
            </>
          )}
        </Narrow>
      )}
    </>
  );
}
