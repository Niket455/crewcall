"use client";

import { ClockIcon, MapPinIcon, RotateCcwIcon } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";

import { DescribeEvent } from "@/components/ai/draft-request";
import { FormError } from "@/components/form-field";
import { Panel } from "@/components/page-shell";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { errorText } from "@/lib/api/unwrap";
import { dayLabel, durationLabel, formatTime, whenLabel } from "@/lib/event-time";
import {
  MAX_FUNCTION_NAME,
  MAX_TASK_TITLE,
  addButtonLabel,
  addedText,
  applyBody,
  endsNextDay,
  initialSelection,
  keptCounts,
  layoutDraft,
  planHref,
  rename,
  selectionProblem,
  setFunctionKept,
  setTaskKept,
  type DraftBlock,
  type Selection,
} from "@/lib/plan-draft";
import { type DraftTask, type PlanDraft, useApplyDraft } from "@/lib/queries/ai";
import type { EventFunction, EventItem } from "@/lib/queries/events";
import { PRIORITY_LABEL } from "@/lib/task-words";

type Props = { draft: PlanDraft; event: EventItem; functions: EventFunction[] };

/**
 * A finished draft, day by day like the timeline. Everything starts ticked; untick what you
 * don't want, tap a name to change it. Times and the rest are changed after adding, on the
 * usual screens: that keeps this one small enough for a phone.
 */
export function DraftReview({ draft, event, functions }: Props) {
  const router = useRouter();
  const apply = useApplyDraft(event.id, draft.job_id);
  const [selection, setSelection] = useState<Selection>(() => initialSelection(draft));
  const [retrying, setRetrying] = useState(false);
  const layout = layoutDraft(draft, event, functions);
  const counts = keptCounts(selection);
  const problem = selectionProblem(selection);
  // "Tick at least one" is already said by the button; a missing name needs saying.
  const nameProblem = counts.functions + counts.tasks > 0 ? problem : null;
  const days = layout.days.filter((d) => d.blocks.length > 0);
  const row = { draft, event, selection, setSelection };

  return (
    <div className="flex flex-col gap-8">
      <Panel className="flex flex-col gap-3">
        {retrying ? (
          <DescribeEvent
            eventId={event.id}
            initial={draft.description}
            replace
            onCancel={() => setRetrying(false)}
          />
        ) : (
          <>
            <p className="text-muted-foreground">Made from what you wrote:</p>
            <blockquote className="border-l-4 pl-3 italic">{draft.description}</blockquote>
            <Button variant="outline" className="self-start" onClick={() => setRetrying(true)}>
              <RotateCcwIcon aria-hidden />
              Try again
            </Button>
          </>
        )}
      </Panel>

      {draft.tasks.length === 0 && draft.functions.length === 0 && (
        <p className="text-lg">The AI found nothing missing from this plan.</p>
      )}

      {days.map(({ day, blocks }) => (
        <DaySection key={day} title={dayLabel(day)}>
          {blocks.map((block) => (
            <Block key={blockKey(block)} block={block} {...row} />
          ))}
        </DaySection>
      ))}
      {layout.other.length > 0 && (
        <DaySection title="Outside the event's days">
          <p className="text-muted-foreground">
            The event&apos;s dates changed since this draft. Make a new draft to add these.
          </p>
          {layout.other.map((block) => (
            <Block key={blockKey(block)} block={block} {...row} />
          ))}
        </DaySection>
      )}
      {layout.eventWide.length > 0 && (
        <DaySection title="For the whole event">
          <Panel className="flex flex-col gap-1">
            {layout.eventWide.map((task) => (
              <TaskRow key={task.index} task={task} {...row} />
            ))}
          </Panel>
        </DaySection>
      )}

      <div className="sticky bottom-0 -mx-4 flex flex-col gap-3 border-t bg-background/95 p-4 backdrop-blur">
        <FormError message={apply.isError ? errorText(apply.error) : nameProblem} />
        <div className="flex flex-wrap gap-2">
          <Button
            size="lg"
            className="h-auto min-h-14 w-full py-3 whitespace-normal sm:w-auto"
            disabled={problem !== null || apply.isPending}
            onClick={() =>
              apply.mutate(applyBody(draft, selection), {
                onSuccess: (result) => {
                  toast.success(addedText(result));
                  router.push(planHref(event.id));
                },
              })
            }
          >
            {apply.isPending ? "Adding…" : addButtonLabel(counts)}
          </Button>
          <Link href={planHref(event.id)} className={buttonVariants({ size: "lg", variant: "ghost" })}>
            Throw away
          </Link>
        </div>
      </div>
    </div>
  );
}

function blockKey(block: DraftBlock): string {
  return block.kind === "new" ? `new:${block.fn.ref}` : `old:${block.fn.id}`;
}

function DaySection({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="flex flex-col gap-3" aria-label={title}>
      <h2 className="border-b pb-2 text-xl font-semibold">{title}</h2>
      {children}
    </section>
  );
}

type RowProps = {
  draft: PlanDraft;
  event: EventItem;
  selection: Selection;
  setSelection: (next: Selection) => void;
};

function Block({ block, ...row }: { block: DraftBlock } & RowProps) {
  const { draft, event, selection, setSelection } = row;
  const tz = event.timezone;
  const times = (
    <p className="flex items-center gap-2 text-muted-foreground">
      <ClockIcon className="size-5 shrink-0" aria-hidden />
      {formatTime(block.fn.start_at, tz)} – {formatTime(block.fn.end_at, tz)}
      {block.kind === "new" && endsNextDay(block.fn, tz) && <span>(next day)</span>}
      {block.fn.venue && (
        <>
          <MapPinIcon className="ml-2 size-5 shrink-0" aria-hidden />
          {block.fn.venue}
        </>
      )}
    </p>
  );

  return (
    <Panel className="flex flex-col gap-3">
      {block.kind === "new" ? (
        <div className="flex flex-col gap-2">
          <TickAndName
            kept={selection.functions[block.fn.ref].kept}
            name={selection.functions[block.fn.ref].name}
            what="function"
            maxLength={MAX_FUNCTION_NAME}
            big
            onKept={(kept) => setSelection(setFunctionKept(selection, draft, block.fn.ref, kept))}
            onName={(name) => setSelection(rename(selection, "functions", block.fn.ref, name))}
            badge={<Badge className="h-7 px-3 text-sm">New</Badge>}
          />
          <div className="pl-11">{times}</div>
        </div>
      ) : (
        <div className="flex flex-col gap-1">
          <p className="flex flex-wrap items-center gap-2 text-xl font-semibold">
            {block.fn.name}
            <Badge variant="secondary" className="h-7 px-3 text-sm font-normal">
              Already in the plan
            </Badge>
          </p>
          {times}
        </div>
      )}
      {block.tasks.length > 0 && (
        <div className="flex flex-col gap-1 border-t pt-2">
          {block.tasks.map((task) => (
            <TaskRow key={task.index} task={task} {...row} />
          ))}
        </div>
      )}
    </Panel>
  );
}

function TaskRow({ task, draft, event, selection, setSelection }: { task: DraftTask } & RowProps) {
  const pick = selection.tasks[task.index];
  const facts = [
    task.due_at ? `Due ${whenLabel(task.due_at, event.timezone)}` : "No due time",
    `${PRIORITY_LABEL[task.priority]} priority`,
    task.est_minutes ? `takes ${durationLabel(task.est_minutes)}` : null,
  ].filter(Boolean);
  return (
    <div className={`flex flex-col gap-1 py-2 ${pick.kept ? "" : "opacity-60"}`}>
      <TickAndName
        kept={pick.kept}
        name={pick.name}
        what="task"
        maxLength={MAX_TASK_TITLE}
        onKept={(kept) => setSelection(setTaskKept(selection, draft, task.index, kept))}
        onName={(name) => setSelection(rename(selection, "tasks", task.index, name))}
      />
      <p className="pl-11 text-sm text-muted-foreground">{facts.join(" · ")}</p>
      {task.note && <p className="pl-11 text-sm">{task.note}</p>}
    </div>
  );
}

/** A big tick box and the item's name, which can be changed while it's ticked. */
function TickAndName({
  kept,
  name,
  what,
  maxLength,
  big = false,
  badge,
  onKept,
  onName,
}: {
  kept: boolean;
  name: string;
  what: "function" | "task";
  maxLength: number;
  big?: boolean;
  badge?: React.ReactNode;
  onKept: (kept: boolean) => void;
  onName: (name: string) => void;
}) {
  return (
    <div className="flex items-center gap-3">
      <label className="flex size-11 shrink-0 cursor-pointer items-center justify-center">
        <input
          type="checkbox"
          className="size-6 accent-primary"
          checked={kept}
          onChange={(e) => onKept(e.target.checked)}
          aria-label={`Keep ${what} ${name || "(no name)"}`}
        />
      </label>
      {what === "function" ? (
        <Input
          value={name}
          maxLength={maxLength + 20}
          disabled={!kept}
          aria-label="Name of the function"
          aria-invalid={kept && name.trim() === "" ? true : undefined}
          onChange={(e) => onName(e.target.value)}
          className={big ? "text-lg font-semibold" : ""}
        />
      ) : (
        // Task names are long: a box that grows to fit, so nothing is cut off on a phone.
        <textarea
          value={name}
          maxLength={maxLength + 20}
          disabled={!kept}
          aria-label="Name of the task"
          aria-invalid={kept && name.trim() === "" ? true : undefined}
          onChange={(e) => onName(e.target.value.replace(/\s*\n\s*/g, " "))}
          className="field-sizing-content min-h-12 w-full resize-none rounded-lg border border-input bg-transparent px-3 py-2.5 text-base outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 disabled:opacity-50 aria-invalid:border-destructive"
        />
      )}
      {badge}
    </div>
  );
}
