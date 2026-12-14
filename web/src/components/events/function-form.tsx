"use client";

import { useState } from "react";

import { FormError, FormField } from "@/components/form-field";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { dayLabel, functionTimes, localDate, localTime, type ISODate } from "@/lib/event-time";
import type { EventFunction, FunctionInput } from "@/lib/queries/events";

type Props = {
  days: ISODate[];
  timeZone: string;
  /** The day to start on (for "Add to this day"). */
  day?: ISODate;
  /** Editing an existing function. */
  fn?: EventFunction;
  pending: boolean;
  error: string | null;
  onSubmit: (values: FunctionInput) => void;
  onCancel: () => void;
};

/**
 * One function (Mehendi, Sangeet, ...): what, which day, from when to when, where.
 * Times are the venue's clock. An end time before the start means it runs past midnight.
 */
export function FunctionForm({ days, timeZone, day, fn, pending, error, onSubmit, onCancel }: Props) {
  const fnDay = fn ? localDate(fn.start_at, timeZone) : undefined;
  const [date, setDate] = useState<ISODate>(fnDay ?? day ?? days[0]);
  const [start, setStart] = useState(fn ? localTime(fn.start_at, timeZone) : "");
  const [end, setEnd] = useState(fn ? localTime(fn.end_at, timeZone) : "");
  // A function that sits outside the event's dates can still be edited (and moved back in).
  const dayOptions = fnDay && !days.includes(fnDay) ? [...days, fnDay] : days;
  const crossesMidnight = start !== "" && end !== "" && end <= start;

  function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const venue = String(form.get("venue") ?? "").trim();
    const { start_at, end_at } = functionTimes(date, start, end);
    onSubmit({ name: String(form.get("name")), venue: venue || null, start_at, end_at });
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-4">
      <FormField
        label="What is it?"
        name="name"
        defaultValue={fn?.name}
        placeholder="e.g. Sangeet"
        required
        maxLength={120}
        autoFocus
      />
      <div className="flex flex-col gap-2">
        <Label htmlFor="fn-day">Day</Label>
        <select
          id="fn-day"
          value={date}
          onChange={(e) => setDate(e.target.value)}
          className="h-12 rounded-lg border border-input bg-transparent px-3 text-base"
        >
          {dayOptions.map((d) => (
            <option key={d} value={d}>
              {dayLabel(d)}
            </option>
          ))}
        </select>
      </div>
      <div className="grid grid-cols-2 gap-3">
        <FormField
          label="Starts"
          name="start"
          type="time"
          value={start}
          onChange={(e) => setStart(e.target.value)}
          required
        />
        <FormField
          label="Ends"
          name="end"
          type="time"
          value={end}
          onChange={(e) => setEnd(e.target.value)}
          required
        />
      </div>
      {crossesMidnight && (
        <p className="rounded-lg bg-muted p-3">Ends after midnight, on {dayLabel(functionTimes(date, start, end).end_at.slice(0, 10))}.</p>
      )}
      <FormField
        label="Where? (optional)"
        name="venue"
        defaultValue={fn?.venue ?? ""}
        placeholder="e.g. Palace lawns"
        maxLength={200}
      />
      <FormError message={error} />
      <div className="flex flex-col gap-2 sm:flex-row">
        <Button type="submit" disabled={pending || !start || !end} className="sm:flex-1">
          {pending ? "Saving…" : fn ? "Save changes" : "Add"}
        </Button>
        <Button type="button" variant="outline" onClick={onCancel} disabled={pending}>
          Cancel
        </Button>
      </div>
    </form>
  );
}
