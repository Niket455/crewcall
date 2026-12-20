"use client";

import { useId, useState } from "react";

import { FormError, FormField } from "@/components/form-field";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { dayLabel, durationLabel, localDate } from "@/lib/event-time";
import type { EventFunction } from "@/lib/queries/events";
import type { Task, TaskInput, TaskPriority } from "@/lib/queries/tasks";
import type { Member } from "@/lib/queries/teams";
import { localDueValue } from "@/lib/task-board";
import { PRIORITY_LABEL, PRIORITY_ORDER } from "@/lib/task-words";

/** Common answers to "how long will it take?". A task's own odd value is added to the list. */
const DURATIONS = [15, 30, 60, 120, 180, 240, 480, 1440];

type Props = {
  timeZone: string;
  functions: EventFunction[];
  /** Approved members only: the API refuses anyone else. */
  people: Member[];
  /** Editing an existing task. */
  task?: Task;
  /** A new task's part of the event (the board's filter), if one is picked. */
  defaultFunctionId?: string | null;
  /** A one-day event's day ("YYYY-MM-DD"): picking a due time fills it in (`onlyEventDay`). */
  onlyDay?: string | null;
  pending: boolean;
  error: string | null;
  onSubmit: (values: TaskInput) => void;
  onCancel: () => void;
};

/**
 * Add or edit a task. Only the name is required, so a planner can jot tasks down fast and fill
 * in the rest later. The due time is the venue's clock, sent without an offset like functions.
 */
export function TaskForm({
  timeZone,
  functions,
  people,
  task,
  defaultFunctionId,
  onlyDay,
  pending,
  error,
  onSubmit,
  onCancel,
}: Props) {
  const due = localDueValue(task?.due_at ?? null, timeZone);
  const [dueDate, setDueDate] = useState(due?.slice(0, 10) ?? "");
  const [dueTime, setDueTime] = useState(due?.slice(11) ?? "");
  const durations =
    task?.est_minutes && !DURATIONS.includes(task.est_minutes)
      ? [...DURATIONS, task.est_minutes].sort((a, b) => a - b)
      : DURATIONS;
  const sortedFunctions = [...functions].sort((a, b) => a.start_at.localeCompare(b.start_at));
  // A due date needs a time and the other way round: "Sat" alone isn't a deadline.
  const dueIncomplete = (dueDate === "") !== (dueTime === "");

  function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const text = (name: string) => String(form.get(name) ?? "").trim();
    const est = text("est_minutes");
    onSubmit({
      title: text("title"),
      description: text("description") || null,
      function_id: text("function_id") || null,
      assignee_id: text("assignee_id") || null,
      priority: text("priority") as TaskPriority,
      due_at: dueDate && dueTime ? `${dueDate}T${dueTime}` : null,
      est_minutes: est ? Number(est) : null,
    });
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-4">
      <FormField
        label="What needs doing?"
        name="title"
        defaultValue={task?.title}
        placeholder="e.g. Confirm the flower delivery"
        required
        maxLength={200}
        autoFocus={!task}
      />
      <Choice
        label="Part of"
        name="function_id"
        defaultValue={task ? (task.function_id ?? "") : (defaultFunctionId ?? "")}
        options={[
          { value: "", label: "Whole event" },
          ...sortedFunctions.map((f) => ({
            value: f.id,
            label: `${f.name} · ${dayLabel(localDate(f.start_at, timeZone))}`,
          })),
        ]}
      />
      <Choice
        label="Who does it?"
        name="assignee_id"
        defaultValue={task?.assignee_id ?? ""}
        options={[
          { value: "", label: "Nobody yet" },
          ...people.map((m) => ({ value: m.user_id, label: m.full_name })),
        ]}
      />
      <div className="grid grid-cols-2 gap-3">
        <FormField
          label="Due date (optional)"
          name="due_date"
          type="date"
          value={dueDate}
          onChange={(e) => setDueDate(e.target.value)}
        />
        <FormField
          label="Due time"
          name="due_time"
          type="time"
          value={dueTime}
          onChange={(e) => {
            setDueTime(e.target.value);
            if (onlyDay && e.target.value && !dueDate) setDueDate(onlyDay);
          }}
        />
      </div>
      {dueIncomplete && (
        <p className="rounded-lg bg-muted p-3">Pick both a date and a time, or leave both empty.</p>
      )}
      <div className="grid grid-cols-2 gap-3">
        <Choice
          label="How important?"
          name="priority"
          defaultValue={task?.priority ?? "medium"}
          options={PRIORITY_ORDER.map((p) => ({ value: p, label: PRIORITY_LABEL[p] }))}
        />
        <Choice
          label="Time needed"
          name="est_minutes"
          defaultValue={task?.est_minutes ? String(task.est_minutes) : ""}
          options={[
            { value: "", label: "Not sure" },
            ...durations.map((m) => ({ value: String(m), label: durationLabel(m) })),
          ]}
        />
      </div>
      <TextArea label="Notes (optional)" name="description" defaultValue={task?.description ?? ""} />
      <FormError message={error} />
      <div className="flex flex-col gap-2 sm:flex-row">
        <Button type="submit" size="lg" disabled={pending || dueIncomplete} className="sm:flex-1">
          {pending ? "Saving…" : task ? "Save changes" : "Add task"}
        </Button>
        <Button type="button" size="lg" variant="outline" onClick={onCancel} disabled={pending}>
          Cancel
        </Button>
      </div>
    </form>
  );
}

function Choice({
  label,
  name,
  defaultValue,
  options,
}: {
  label: string;
  name: string;
  defaultValue: string;
  options: { value: string; label: string }[];
}) {
  const id = useId();
  return (
    <div className="flex flex-col gap-2">
      <Label htmlFor={id}>{label}</Label>
      <select
        id={id}
        name={name}
        defaultValue={defaultValue}
        className="h-12 w-full rounded-lg border border-input bg-transparent px-3 text-base"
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

export function TextArea({
  label,
  ...props
}: { label: string } & React.ComponentProps<"textarea">) {
  const id = useId();
  return (
    <div className="flex flex-col gap-2">
      <Label htmlFor={id}>{label}</Label>
      <textarea
        id={id}
        rows={3}
        maxLength={5000}
        className="min-h-24 rounded-lg border border-input bg-transparent px-3 py-2 text-base"
        {...props}
      />
    </div>
  );
}
