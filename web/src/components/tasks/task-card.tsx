"use client";

import { CalendarClockIcon, CheckIcon, LayersIcon, PlayIcon, UserIcon } from "lucide-react";

import { PriorityBadge, RiskBadge, StatusBadge } from "@/components/tasks/task-badges";
import { Button } from "@/components/ui/button";
import { whenLabel } from "@/lib/event-time";
import type { Task, TaskStatus } from "@/lib/queries/tasks";
import { nextStep } from "@/lib/task-words";

type Props = {
  task: Task;
  timeZone: string;
  /** "Sangeet" or "Whole event" (My Tasks adds the event: "Sangeet · Rao Wedding"). */
  partName: string;
  /** "Ravi", "You" or "Not given out". Left out on My Tasks, where it's always you. */
  personName?: string;
  /** Show the status word (hidden inside a status column, where it would repeat the heading). */
  showStatus: boolean;
  canChangeStatus: boolean;
  onOpen: () => void;
  onStatus: (to: TaskStatus) => void;
};

/**
 * One task on the board. Tapping the card opens the drawer; the big button underneath does the
 * obvious next step (Start, Done, Start again). Two separate buttons, never one inside another.
 */
export function TaskCard({
  task,
  timeZone,
  partName,
  personName,
  showStatus,
  canChangeStatus,
  onOpen,
  onStatus,
}: Props) {
  const step = canChangeStatus ? nextStep(task.status) : null;
  const StepIcon = step?.to === "done" ? CheckIcon : PlayIcon;

  return (
    <article className="relative flex flex-col gap-2 rounded-2xl bg-card p-4 ring-1 ring-foreground/10 has-[h3_button:hover]:bg-muted/40 has-[h3_button:focus-visible]:ring-3 has-[h3_button:focus-visible]:ring-ring/50">
      <h3
        className={`text-lg leading-snug font-medium ${task.status === "done" ? "text-muted-foreground line-through" : ""}`}
      >
        {/* The whole card is the tap target (the ::after covers it); the title names it. */}
        <button
          type="button"
          onClick={onOpen}
          className="text-left outline-none after:absolute after:inset-0 after:rounded-2xl"
        >
          {task.title}
        </button>
      </h3>
      <div className="flex flex-wrap gap-1.5 empty:hidden">
        {showStatus && <StatusBadge status={task.status} />}
        <RiskBadge risk={task.risk} />
        <PriorityBadge priority={task.priority} />
      </div>
      <dl className="flex flex-col gap-1 text-muted-foreground">
        <Meta icon={LayersIcon} label="Part of">
          {partName}
        </Meta>
        {personName && (
          <Meta icon={UserIcon} label="Who">
            {personName}
          </Meta>
        )}
        {task.due_at && (
          <Meta icon={CalendarClockIcon} label="Due">
            {whenLabel(task.due_at, timeZone)}
          </Meta>
        )}
      </dl>
      {step && (
        <Button
          size="lg"
          variant={step.to === "done" ? "default" : "outline"}
          className="relative z-10 mt-1 w-full"
          onClick={() => onStatus(task.status)}
        >
          <StepIcon aria-hidden />
          {step.label}
        </Button>
      )}
    </article>
  );
}

/** One "icon + text" line on a task card (Part of, Who, Due). */
export function Meta({
  icon: Icon,
  label,
  children,
}: {
  icon: React.ComponentType<{ className?: string; "aria-hidden"?: boolean }>;
  label: string;
  children: React.ReactNode;
}) {
  return (
    <div className="flex items-center gap-2">
      <dt className="sr-only">{label}</dt>
      <Icon className="size-4 shrink-0" aria-hidden />
      <dd className="truncate">{children}</dd>
    </div>
  );
}
