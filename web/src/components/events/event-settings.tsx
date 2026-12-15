"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";

import { ConfirmButton } from "@/components/confirm-button";
import { EventForm } from "@/components/events/event-form";
import { Panel, Section } from "@/components/page-shell";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { errorText } from "@/lib/api/unwrap";
import { type EventInput, type EventItem, useDeleteEvent, useUpdateEvent } from "@/lib/queries/events";
import { onlyChanged } from "@/lib/only-changed";

/** Planners: change the event's name, dates or timezone, or delete it. */
export function EventSettings({ event, onDone }: { event: EventItem; onDone: () => void }) {
  const router = useRouter();
  const update = useUpdateEvent(event);
  const remove = useDeleteEvent(event);
  const [typed, setTyped] = useState("");
  // As it was when the form opened: someone else's save must not change the form under us.
  const [original] = useState(event);

  return (
    <Section title="Edit event">
      <Panel className="flex flex-col gap-8">
        <EventForm
          event={original}
          submitLabel="Save changes"
          pendingLabel="Saving…"
          pending={update.isPending}
          error={update.isError ? errorText(update.error) : null}
          onCancel={onDone}
          onSubmit={(values) => {
            const { name, starts_on, ends_on, timezone } = original;
            const changes = onlyChanged<EventInput>({ name, starts_on, ends_on, timezone }, values);
            if (Object.keys(changes).length === 0) return onDone();
            update.mutate(changes, {
              onSuccess: () => {
                toast.success("Event saved");
                onDone();
              },
            });
          }}
        />
        <ConfirmButton
          variant="destructive"
          className="self-start"
          title={`Delete ${event.name}?`}
          description="This deletes the event with all its functions, tasks and comments, for everyone. It can't be undone."
          confirmLabel="Delete forever"
          canConfirm={typed.trim() === event.name}
          extra={
            <div className="flex flex-col gap-2">
              <Label htmlFor="confirm-event-name">Type the event name to confirm: {event.name}</Label>
              <Input
                id="confirm-event-name"
                value={typed}
                onChange={(e) => setTyped(e.target.value)}
                autoComplete="off"
              />
            </div>
          }
          onConfirm={async () => {
            await remove.mutateAsync();
            toast(`${event.name} was deleted`);
            router.replace(`/teams/${event.team_id}`);
          }}
        >
          Delete event
        </ConfirmButton>
      </Panel>
    </Section>
  );
}
