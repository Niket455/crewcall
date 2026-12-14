"use client";

import { PlusIcon } from "lucide-react";
import { useId, useState } from "react";

import { FullPageLoading } from "@/components/page-states";
import { Panel } from "@/components/page-shell";
import { TaskCard } from "@/components/tasks/task-card";
import { TaskDrawer } from "@/components/tasks/task-drawer";
import { useChangeStatus } from "@/components/tasks/use-change-status";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { errorText } from "@/lib/api/unwrap";
import { dayLabel, localDate } from "@/lib/event-time";
import type { EventFunction, EventItem } from "@/lib/queries/events";
import { type Task, useEventTasks } from "@/lib/queries/tasks";
import { type Member, type Team, useMembers } from "@/lib/queries/teams";
import {
  type BoardFilters,
  filterTasks,
  groupByStatus,
  matchesStatus,
  type StatusFilter,
} from "@/lib/task-board";
import { assignableMembers, canChangeStatus, canManageTasks } from "@/lib/task-permissions";
import { STATUS_LABEL, STATUS_ORDER } from "@/lib/task-words";
import { useMediaQuery } from "@/lib/use-media-query";
import { useUrlParam } from "@/lib/use-url-param";

type Props = { event: EventItem; team: Team; functions: EventFunction[]; userId: string };

/** Names and labels the cards and the drawer need, worked out once per render. */
export type BoardContext = {
  event: EventItem;
  team: Team;
  functions: EventFunction[];
  members: Member[];
  userId: string;
  partName: (task: Pick<Task, "function_id">) => string;
  personName: (userId: string | null) => string;
  nameOf: (userId: string) => string | undefined;
};

/**
 * The event's tasks. Desktop: four status columns. Phone: one list with big status chips.
 * Members only ever get their own tasks from the API, so they see "my tasks for this event".
 */
export function TaskBoard({ event, team, functions, userId }: Props) {
  const tasks = useEventTasks(event.id);
  const members = useMembers(team.id);

  if (tasks.isPending || members.isPending) return <FullPageLoading />;
  if (tasks.isError) return <p role="alert">{errorText(tasks.error)}</p>;
  if (members.isError) return <p role="alert">{errorText(members.error)}</p>;

  const byId = new Map(members.data.map((m) => [m.user_id, m.full_name]));
  const fnById = new Map(functions.map((f) => [f.id, f.name]));
  const ctx: BoardContext = {
    event,
    team,
    functions,
    members: members.data,
    userId,
    nameOf: (id) => byId.get(id),
    partName: (t) => (t.function_id ? (fnById.get(t.function_id) ?? "Removed part") : "Whole event"),
    personName: (id) => {
      if (id === null) return "Not given out";
      if (id === userId) return "You";
      return byId.get(id) ?? "Someone who left";
    },
  };
  return <Board ctx={ctx} tasks={tasks.data} />;
}

function Board({ ctx, tasks }: { ctx: BoardContext; tasks: Task[] }) {
  const { event, team, functions, members, userId } = ctx;
  const planner = canManageTasks(team);
  const wide = useMediaQuery("(min-width: 1024px)");
  const drawer = useUrlParam("task");
  const { change } = useChangeStatus(event.id);
  const [filters, setFilters] = useState<BoardFilters>({ functionId: "all", assigneeId: "all" });
  const [status, setStatus] = useState<StatusFilter>("open");

  const shown = filterTasks(tasks, filters);
  const groups = groupByStatus(shown);
  const sortedFunctions = [...functions].sort((a, b) => a.start_at.localeCompare(b.start_at));

  const card = (task: Task, showStatus: boolean) => (
    <TaskCard
      key={task.id}
      task={task}
      timeZone={event.timezone}
      partName={ctx.partName(task)}
      personName={ctx.personName(task.assignee_id)}
      showStatus={showStatus}
      canChangeStatus={canChangeStatus(team, task, userId)}
      onOpen={() => drawer.push(task.id)}
      onStatus={(to) => change(task, to)}
    />
  );

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-col gap-3 sm:flex-row sm:flex-wrap sm:items-end">
        <FilterSelect
          label="Part of the event"
          value={filters.functionId}
          onChange={(functionId) => setFilters((f) => ({ ...f, functionId }))}
          options={[
            { value: "all", label: "All parts" },
            { value: "event", label: "Whole event" },
            ...sortedFunctions.map((f) => ({
              value: f.id,
              label: `${f.name} · ${dayLabel(localDate(f.start_at, event.timezone))}`,
            })),
          ]}
        />
        {planner && (
          <FilterSelect
            label="Person"
            value={filters.assigneeId}
            onChange={(assigneeId) => setFilters((f) => ({ ...f, assigneeId }))}
            options={[
              { value: "all", label: "Everyone" },
              { value: "none", label: "Not given out" },
              ...assignableMembers(members).map((m) => ({
                value: m.user_id,
                label: m.user_id === userId ? `${m.full_name} (you)` : m.full_name,
              })),
            ]}
          />
        )}
        {planner && (
          <Button size="lg" className="sm:ml-auto" onClick={() => drawer.push("new")}>
            <PlusIcon aria-hidden />
            Add task
          </Button>
        )}
      </div>

      {tasks.length === 0 ? (
        <Panel className="text-lg">
          {planner
            ? "No tasks yet. Add the first one: what needs doing, who does it, by when."
            : "Nothing has been given to you in this event yet."}
        </Panel>
      ) : wide ? (
        <div className="grid grid-cols-4 items-start gap-3">
          {STATUS_ORDER.map((s) => (
            <section key={s} aria-label={STATUS_LABEL[s]} className="flex flex-col gap-3">
              <h2 className="flex items-center justify-between rounded-xl bg-muted px-3 py-2 text-lg font-semibold">
                {STATUS_LABEL[s]}
                <span className="text-base font-normal text-muted-foreground">
                  {groups[s].length}
                </span>
              </h2>
              {groups[s].map((t) => card(t, false))}
            </section>
          ))}
        </div>
      ) : (
        <>
          <div role="group" aria-label="Show" className="flex flex-wrap gap-2">
            {(["open", ...STATUS_ORDER] as StatusFilter[]).map((s) => {
              const count = shown.filter((t) => matchesStatus(t, s)).length;
              const active = status === s;
              return (
                <button
                  key={s}
                  type="button"
                  aria-pressed={active}
                  onClick={() => setStatus(s)}
                  className={`h-11 rounded-full px-4 text-base font-medium ring-1 ring-foreground/15 ${
                    active ? "bg-primary text-primary-foreground" : "bg-card hover:bg-muted"
                  }`}
                >
                  {s === "open" ? "Not done" : STATUS_LABEL[s]} · {count}
                </button>
              );
            })}
          </div>
          <div className="flex flex-col gap-3">
            {shown.filter((t) => matchesStatus(t, status)).map((t) => card(t, status === "open"))}
            {shown.every((t) => !matchesStatus(t, status)) && (
              <p className="py-6 text-center text-lg text-muted-foreground">Nothing here.</p>
            )}
          </div>
        </>
      )}

      <TaskDrawer
        ctx={ctx}
        tasks={tasks}
        taskId={drawer.value}
        defaultFunctionId={filters.functionId}
        onCreated={(id) => drawer.replace(id)}
        onClose={drawer.clear}
      />
    </div>
  );
}

function FilterSelect({
  label,
  value,
  onChange,
  options,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  options: { value: string; label: string }[];
}) {
  const id = useId();
  return (
    <div className="flex flex-col gap-1.5 sm:w-64">
      <Label htmlFor={id}>{label}</Label>
      <select
        id={id}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="h-12 rounded-lg border border-input bg-card px-3 text-base"
      >
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
    </div>
  );
}
