"use client";

import { ExternalLinkIcon } from "lucide-react";
import Link from "next/link";

import { Section } from "@/components/page-shell";
import { PriorityBadge, RiskBadge, StatusBadge } from "@/components/tasks/task-badges";
import { TaskCard } from "@/components/tasks/task-card";
import { TaskComments } from "@/components/tasks/task-comments";
import { Detail, StatusPicker, TaskSheet } from "@/components/tasks/task-drawer";
import { TaskHistory } from "@/components/tasks/task-history";
import { useChangeStatus } from "@/components/tasks/use-change-status";
import { useGoneTask } from "@/components/tasks/use-gone-task";
import { Button, buttonVariants } from "@/components/ui/button";
import { blockingError, errorText } from "@/lib/api/unwrap";
import { durationLabel, whenLabel } from "@/lib/event-time";
import {
  GROUP_LABEL,
  GROUP_ORDER,
  groupMyTasks,
  mergeMyTasks,
  type MyTaskGroup,
} from "@/lib/my-tasks";
import { type MyTask, useMyDoneTasks, useMyTasks } from "@/lib/queries/tasks";
import { useMembers } from "@/lib/queries/teams";
import { PRIORITY_LABEL } from "@/lib/task-words";
import { useUrlParam } from "@/lib/use-url-param";

/** "Sangeet · Rao Wedding" or "Rao Wedding · whole event". */
export function myTaskPart(task: Pick<MyTask, "function_name" | "event_name">): string {
  return task.function_name
    ? `${task.function_name} · ${task.event_name}`
    : `${task.event_name} · whole event`;
}

/**
 * Everything given to me, across all my teams and events: the first thing on the home page,
 * so a helper opens the app and sees what to do. Late first, then today, then the rest.
 */
export function MyTasks({ userId }: { userId: string }) {
  const tasks = useMyTasks();
  const done = useMyDoneTasks();
  const all = tasks.data ? mergeMyTasks(tasks.data, done.data?.pages.flat() ?? []) : undefined;
  const drawer = useUrlParam("task");
  const { change } = useChangeStatus();

  const card = (task: MyTask) => (
    <TaskCard
      key={task.id}
      task={task}
      timeZone={task.event_timezone}
      partName={myTaskPart(task)}
      showStatus
      canChangeStatus // they're all mine
      onOpen={() => drawer.push(task.id)}
      onStatus={(to) => change(task, to)}
    />
  );

  const error = blockingError(tasks);
  let body: React.ReactNode;
  if (error) body = <p role="alert">{errorText(error)}</p>;
  else if (!all) body = <p className="text-muted-foreground">Loading your tasks…</p>;
  else if (all.length === 0 && !done.hasNextPage) {
    body = <p className="text-lg text-muted-foreground">Nothing given to you right now.</p>;
  } else {
    const groups = groupMyTasks(all);
    const openGroups = GROUP_ORDER.filter((g) => g !== "done" && groups[g].length > 0);
    // "50+" while older done tasks are still on the server.
    const doneCount = `${groups.done.length}${done.hasNextPage ? "+" : ""}`;
    body = (
      <div className="flex flex-col gap-6">
        {openGroups.length === 0 && (
          <p className="text-lg text-muted-foreground">Nothing to do right now.</p>
        )}
        {openGroups.map((g) => (
          <TaskGroup key={g} group={g} count={groups[g].length}>
            {groups[g].map(card)}
          </TaskGroup>
        ))}
        {groups.done.length > 0 && (
          <details className="rounded-xl ring-1 ring-foreground/10">
            <summary className="flex h-12 cursor-pointer items-center px-3 text-lg font-semibold">
              {GROUP_LABEL.done} · {doneCount}
            </summary>
            <div className="flex flex-col gap-3 p-3 pt-0">
              {groups.done.map(card)}
              {done.hasNextPage && (
                <Button
                  variant="outline"
                  size="lg"
                  disabled={done.isFetchingNextPage}
                  onClick={() => done.fetchNextPage()}
                >
                  {done.isFetchingNextPage ? "Loading…" : "Show more done tasks"}
                </Button>
              )}
            </div>
          </details>
        )}
      </div>
    );
  }

  const open = drawer.value ? all?.find((t) => t.id === drawer.value) : undefined;
  const gone = useGoneTask(drawer.value, open);

  return (
    <Section title="My tasks">
      {body}
      <TaskSheet
        open={drawer.value !== null}
        title={open?.title ?? gone?.title ?? "Task"}
        onClose={drawer.clear}
      >
        {open ? (
          <MyTaskView key={open.id} task={open} userId={userId} />
        ) : (
          !tasks.isPending &&
          !done.isPending && (
            <p role="status" className="text-lg">
              {gone
                ? "This task just left your list. A planner gave it to someone else or deleted it."
                : "This task isn't given to you any more, or it was deleted."}
            </p>
          )
        )}
      </TaskSheet>
    </Section>
  );
}

function TaskGroup({
  group,
  count,
  children,
}: {
  group: MyTaskGroup;
  count: number;
  children: React.ReactNode;
}) {
  const late = group === "late";
  return (
    <section aria-label={GROUP_LABEL[group]} className="flex flex-col gap-3">
      <h3
        className={`flex items-center justify-between rounded-xl px-3 py-2 text-lg font-semibold ${
          late ? "bg-red-100 text-red-900 dark:bg-red-950 dark:text-red-200" : "bg-muted"
        }`}
      >
        {GROUP_LABEL[group]}
        <span className="text-base font-normal">{count}</span>
      </h3>
      {children}
    </section>
  );
}

/**
 * The task drawer on My Tasks: what a helper needs (status, details, comments, history).
 * Editing stays on the event's board; planners get a link there.
 */
function MyTaskView({ task, userId }: { task: MyTask; userId: string }) {
  const members = useMembers(task.team_id);
  const names = new Map(members.data?.map((m) => [m.user_id, m.full_name]));
  const tz = task.event_timezone;

  return (
    <>
      <div className="flex flex-wrap gap-1.5">
        <StatusBadge status={task.status} />
        <RiskBadge risk={task.risk} />
        <PriorityBadge priority={task.priority} />
      </div>

      <StatusPicker task={task} />

      <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-2">
        <Detail label="Event">{task.event_name}</Detail>
        <Detail label="Part of">{task.function_name ?? "Whole event"}</Detail>
        <Detail label="Team">{task.team_name}</Detail>
        <Detail label="Due">{task.due_at ? whenLabel(task.due_at, tz) : "No due time"}</Detail>
        <Detail label="Time needed">
          {task.est_minutes ? durationLabel(task.est_minutes) : "Not sure"}
        </Detail>
        <Detail label="How important">{PRIORITY_LABEL[task.priority]}</Detail>
      </dl>

      {task.description && (
        <div className="flex flex-col gap-1">
          <h3 className="text-lg font-semibold">Notes</h3>
          <p className="whitespace-pre-wrap">{task.description}</p>
        </div>
      )}

      {task.my_role === "planner" && (
        <Link
          href={`/events/${task.event_id}?view=tasks&task=${task.id}`}
          className={buttonVariants({ variant: "outline", size: "lg" })}
        >
          <ExternalLinkIcon aria-hidden />
          Open in the event to edit
        </Link>
      )}

      <TaskComments taskId={task.id} team={task} userId={userId} timeZone={tz} />
      <TaskHistory taskId={task.id} timeZone={tz} nameOf={(id) => names.get(id)} />
    </>
  );
}
