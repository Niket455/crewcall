"use client";

import { useMemo, useState } from "react";

import { FormError, FormField } from "@/components/form-field";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { allTimezones, deviceTimezone, timezoneName } from "@/lib/event-time";
import type { EventInput, EventItem } from "@/lib/queries/events";

type Props = {
  /** Editing an existing event; omitted when creating one. */
  event?: EventItem;
  submitLabel: string;
  pendingLabel: string;
  pending: boolean;
  error: string | null;
  onSubmit: (values: EventInput) => void;
  onCancel?: () => void;
};

/**
 * Name, first and last day, and the venue's timezone. The timezone defaults to the planner's
 * own device; it only needs changing for an event in another country.
 */
export function EventForm({ event, submitLabel, pendingLabel, pending, error, onSubmit, onCancel }: Props) {
  const [startsOn, setStartsOn] = useState(event?.starts_on ?? "");
  const [timezone, setTimezone] = useState(event?.timezone ?? deviceTimezone());
  const zones = useMemo(() => {
    const list = allTimezones();
    return list.includes(timezone) ? list : [timezone, ...list];
  }, [timezone]);

  function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    onSubmit({
      name: String(form.get("name")),
      starts_on: String(form.get("starts_on")),
      ends_on: String(form.get("ends_on")),
      timezone,
    });
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-5">
      <FormField
        label="Event name"
        name="name"
        defaultValue={event?.name}
        placeholder="e.g. Rao–Mehta Wedding"
        required
        maxLength={120}
      />
      <div className="grid gap-5 sm:grid-cols-2">
        <FormField
          label="First day"
          name="starts_on"
          type="date"
          value={startsOn}
          onChange={(e) => setStartsOn(e.target.value)}
          required
        />
        <FormField
          label="Last day"
          name="ends_on"
          type="date"
          defaultValue={event?.ends_on}
          min={startsOn || undefined}
          hint="Same as the first day for a one-day event."
          required
        />
      </div>
      <div className="flex flex-col gap-2">
        <Label htmlFor="timezone">Where is it? (timezone)</Label>
        <select
          id="timezone"
          value={timezone}
          onChange={(e) => setTimezone(e.target.value)}
          className="h-12 rounded-lg border border-input bg-transparent px-3 text-base"
        >
          {zones.map((zone) => (
            <option key={zone} value={zone}>
              {zone.replaceAll("_", " ")}
            </option>
          ))}
        </select>
        <p className="text-sm text-muted-foreground">
          {timezoneName(timezone)}. Everyone sees times in the venue&apos;s time, wherever they are.
          {event && event.timezone !== timezone && (
            <strong className="block text-amber-700">
              Changing this shifts how all existing times are shown.
            </strong>
          )}
        </p>
      </div>
      <FormError message={error} />
      <div className="flex flex-col gap-2 sm:flex-row">
        <Button type="submit" size="lg" disabled={pending} className="sm:flex-1">
          {pending ? pendingLabel : submitLabel}
        </Button>
        {onCancel && (
          <Button type="button" size="lg" variant="outline" onClick={onCancel}>
            Cancel
          </Button>
        )}
      </div>
    </form>
  );
}
