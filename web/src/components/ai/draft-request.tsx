"use client";

import { SparklesIcon } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { FormError } from "@/components/form-field";
import { Panel } from "@/components/page-shell";
import { TextArea } from "@/components/tasks/task-form";
import { Button } from "@/components/ui/button";
import { errorText } from "@/lib/api/unwrap";
import { MAX_DESCRIPTION, MIN_DESCRIPTION, draftHref } from "@/lib/plan-draft";
import { useRequestDraft } from "@/lib/queries/ai";

const EXAMPLE =
  "Punjabi wedding in Udaipur, about 300 guests. Mehendi and sangeet on the first day, the " +
  "wedding on the second. Outdoor lawns, so we need a rain plan.";
const PRIVACY_NOTE =
  "This goes to Google's Gemini AI. Don't include phone numbers, addresses or anything private.";

/**
 * "Draft with AI" on the Plan tab: a button that opens a box for describing the event. Nothing is
 * added to the plan from here; the draft opens on its own review screen.
 */
export function DraftWithAI({ eventId }: { eventId: string }) {
  const [open, setOpen] = useState(false);
  if (!open) {
    return (
      <Button variant="outline" className="self-start" onClick={() => setOpen(true)}>
        <SparklesIcon aria-hidden />
        Draft with AI
      </Button>
    );
  }
  return (
    <Panel>
      {/* Closes once sent: Next keeps this page alive, and coming back should show the plan. */}
      <DescribeEvent
        eventId={eventId}
        onCancel={() => setOpen(false)}
        onSent={() => setOpen(false)}
      />
    </Panel>
  );
}

/** The description form. `replace` swaps the current draft's screen for the new one (Try again). */
export function DescribeEvent({
  eventId,
  initial = "",
  replace = false,
  onCancel,
  onSent,
}: {
  eventId: string;
  initial?: string;
  replace?: boolean;
  onCancel?: () => void;
  onSent?: () => void;
}) {
  const router = useRouter();
  const request = useRequestDraft(eventId);
  const [description, setDescription] = useState(initial);
  const length = description.trim().length;
  const tooShort = length < MIN_DESCRIPTION;

  return (
    <form
      className="flex flex-col gap-4"
      onSubmit={(e) => {
        e.preventDefault();
        if (tooShort) return;
        request.mutate(description.trim(), {
          onSuccess: (draft) => {
            const href = draftHref(eventId, draft.job_id);
            onSent?.();
            if (replace) router.replace(href);
            else router.push(href);
          },
        });
      }}
    >
      <div className="flex flex-col gap-1">
        <h2 className="flex items-center gap-2 text-xl font-semibold">
          <SparklesIcon className="size-5" aria-hidden />
          Draft the plan with AI
        </h2>
        <p className="text-muted-foreground">
          Describe the event in your own words. The AI suggests the functions and tasks that are
          missing; you choose what to keep.
        </p>
      </div>
      <TextArea
        label="About the event"
        rows={5}
        maxLength={MAX_DESCRIPTION}
        value={description}
        onChange={(e) => setDescription(e.target.value)}
        placeholder={EXAMPLE}
        required
        autoFocus
      />
      <p className="-mt-2 text-sm text-muted-foreground">
        {PRIVACY_NOTE}{" "}
        {tooShort && length > 0 ? "Write a little more." : `${length} of ${MAX_DESCRIPTION}.`}
      </p>
      <FormError message={request.isError ? errorText(request.error) : null} />
      <div className="flex flex-wrap gap-2">
        <Button type="submit" size="lg" disabled={tooShort || request.isPending}>
          {request.isPending ? "Sending…" : initial ? "Make a new draft" : "Make a draft"}
        </Button>
        {onCancel && (
          <Button type="button" size="lg" variant="ghost" onClick={onCancel}>
            Cancel
          </Button>
        )}
      </div>
    </form>
  );
}
