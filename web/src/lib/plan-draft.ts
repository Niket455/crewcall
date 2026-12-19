/**
 * The review screen's rules for an AI draft (docs/ai-plan-draft.md): what is ticked, the names
 * typed, how the draft is laid out day by day, and the words for every state.
 *
 * Only the selection and the names go back to the API; times, priorities and links stay as the
 * draft has them, so nothing here can change those.
 */
import { eventDays, groupByDay, localDate, whenLabel, type ISODate } from "@/lib/event-time";
import type { ApplyDraft, DraftFunction, DraftTask, PlanDraft } from "@/lib/queries/ai";
import type { EventFunction } from "@/lib/queries/events";

export const MIN_DESCRIPTION = 10;
export const MAX_DESCRIPTION = 1500;
export const MAX_FUNCTION_NAME = 120;
export const MAX_TASK_TITLE = 200;

// --- ticks and names -----------------------------------------------------------------------------

type Pick = { kept: boolean; name: string };
export type Selection = { functions: Record<string, Pick>; tasks: Record<number, Pick> };

/** Everything starts ticked, with the names the draft gave. */
export function initialSelection(draft: PlanDraft): Selection {
  return {
    functions: Object.fromEntries(
      draft.functions.map((f) => [f.ref, { kept: true, name: f.name }]),
    ),
    tasks: Object.fromEntries(draft.tasks.map((t) => [t.index, { kept: true, name: t.title }])),
  };
}

/** A new function and its tasks go together: unticking it unticks them, ticking it ticks them. */
export function setFunctionKept(
  selection: Selection,
  draft: PlanDraft,
  ref: string,
  kept: boolean,
): Selection {
  const tasks = { ...selection.tasks };
  for (const t of draft.tasks) {
    if (t.function_ref === ref) tasks[t.index] = { ...tasks[t.index], kept };
  }
  return {
    functions: { ...selection.functions, [ref]: { ...selection.functions[ref], kept } },
    tasks,
  };
}

/** Ticking a task of an unticked new function ticks the function too (it needs somewhere to go). */
export function setTaskKept(
  selection: Selection,
  draft: PlanDraft,
  index: number,
  kept: boolean,
): Selection {
  const tasks = { ...selection.tasks, [index]: { ...selection.tasks[index], kept } };
  const next = { ...selection, tasks };
  const ref = draft.tasks.find((t) => t.index === index)?.function_ref;
  if (kept && ref && !selection.functions[ref]?.kept) {
    next.functions = { ...selection.functions, [ref]: { ...selection.functions[ref], kept: true } };
  }
  return next;
}

export function rename(
  selection: Selection,
  kind: "functions" | "tasks",
  key: string | number,
  name: string,
): Selection {
  const picks = selection[kind] as Record<string | number, Pick>;
  return { ...selection, [kind]: { ...picks, [key]: { ...picks[key], name } } };
}

export function keptCounts(selection: Selection): { functions: number; tasks: number } {
  const count = (picks: Record<string | number, Pick>) =>
    Object.values(picks).filter((p) => p.kept).length;
  return { functions: count(selection.functions), tasks: count(selection.tasks) };
}

/** What a kept item's name is missing, or null when everything can be sent. */
export function selectionProblem(selection: Selection): string | null {
  const kept = (picks: Record<string | number, Pick>) => Object.values(picks).filter((p) => p.kept);
  const functions = kept(selection.functions);
  const tasks = kept(selection.tasks);
  if (functions.length + tasks.length === 0) return "Tick at least one thing to add.";
  if ([...functions, ...tasks].some((p) => p.name.trim() === "")) {
    return "Every ticked item needs a name.";
  }
  if (functions.some((p) => p.name.trim().length > MAX_FUNCTION_NAME)) {
    return `Function names can be at most ${MAX_FUNCTION_NAME} characters.`;
  }
  if (tasks.some((p) => p.name.trim().length > MAX_TASK_TITLE)) {
    return `Task names can be at most ${MAX_TASK_TITLE} characters.`;
  }
  return null;
}

/** The "Add to plan" request: the ticked items and their (maybe new) names, nothing else. */
export function applyBody(draft: PlanDraft, selection: Selection): ApplyDraft {
  return {
    functions: draft.functions
      .filter((f) => selection.functions[f.ref]?.kept)
      .map((f) => ({ ref: f.ref, name: selection.functions[f.ref].name.trim() })),
    tasks: draft.tasks
      .filter((t) => selection.tasks[t.index]?.kept)
      .map((t) => ({ index: t.index, title: selection.tasks[t.index].name.trim() })),
  };
}

// --- laying it out -------------------------------------------------------------------------------

/** A function on the review screen: a new one from the draft, or one already in the plan. */
export type DraftBlock =
  | { kind: "new"; start_at: string; fn: DraftFunction; tasks: DraftTask[] }
  | { kind: "existing"; start_at: string; fn: EventFunction; tasks: DraftTask[] };

export type DraftLayout = {
  days: { day: ISODate; blocks: DraftBlock[] }[];
  /** New functions outside the event's days (only if the event moved since). */
  other: DraftBlock[];
  /** Tasks for the whole event, and tasks whose function has been deleted since. */
  eventWide: DraftTask[];
};

/** The draft day by day, like the timeline: each function with the tasks the draft adds to it. */
export function layoutDraft(
  draft: PlanDraft,
  event: { starts_on: ISODate; ends_on: ISODate; timezone: string },
  functions: EventFunction[],
): DraftLayout {
  const existing = new Map(functions.map((f) => [f.id, f]));
  const blocks = new Map<string, DraftBlock>();
  for (const fn of draft.functions) {
    blocks.set(`new:${fn.ref}`, { kind: "new", start_at: fn.start_at, fn, tasks: [] });
  }
  const eventWide: DraftTask[] = [];
  for (const task of draft.tasks) {
    const block = task.function_ref
      ? blocks.get(`new:${task.function_ref}`)
      : task.function_id
        ? existingBlock(blocks, existing.get(task.function_id))
        : undefined;
    if (block) block.tasks.push(task);
    else eventWide.push(task);
  }
  const days = eventDays(event.starts_on, event.ends_on);
  const { byDay, other } = groupByDay([...blocks.values()], days, event.timezone);
  return {
    days: days.map((day) => ({ day, blocks: byDay.get(day) ?? [] })),
    other,
    eventWide,
  };
}

function existingBlock(
  blocks: Map<string, DraftBlock>,
  fn: EventFunction | undefined,
): DraftBlock | undefined {
  if (!fn) return undefined; // deleted since the draft: the task becomes event-wide
  const key = `old:${fn.id}`;
  if (!blocks.has(key)) blocks.set(key, { kind: "existing", start_at: fn.start_at, fn, tasks: [] });
  return blocks.get(key);
}

/** True if a new function ends on the next calendar day ("7:00 pm – 1:00 am"). */
export function endsNextDay(fn: DraftFunction, timeZone: string): boolean {
  return localDate(fn.end_at, timeZone) !== localDate(fn.start_at, timeZone);
}

// --- words ---------------------------------------------------------------------------------------

function plural(n: number, word: string): string {
  return `${n} ${word}${n === 1 ? "" : "s"}`;
}

function both(functions: number, tasks: number): string {
  if (functions === 0) return plural(tasks, "task");
  if (tasks === 0) return plural(functions, "function");
  return `${plural(functions, "function")} and ${plural(tasks, "task")}`;
}

/** The big button: "Add 2 functions and 14 tasks to the plan". */
export function addButtonLabel(counts: { functions: number; tasks: number }): string {
  if (counts.functions + counts.tasks === 0) return "Nothing ticked";
  return `Add ${both(counts.functions, counts.tasks)} to the plan`;
}

export function addedText(result: { functions_created: number; tasks_created: number }): string {
  return `Added ${both(result.functions_created, result.tasks_created)} to the plan.`;
}

export const WAITING_TEXT = "Drafting your plan… this usually takes 10 to 30 seconds.";

/** Why a draft failed, in plain words, with what to do next. */
export function failureText(draft: PlanDraft, timeZone: string, now: Date = new Date()): string {
  switch (draft.error_code) {
    case "limit_reached":
      return draft.retry_at
        ? "AI help has done enough for today. " +
          `Try again after ${whenLabel(draft.retry_at, timeZone, now)}.`
        : "AI help has done enough for today. Try again tomorrow.";
    case "busy":
      return "AI help is very busy right now. Try again in a few minutes.";
    case "unavailable":
      return "AI help isn't answering right now. Try again in a few minutes.";
    case "refused":
      return "The AI wouldn't draft this one. Try describing the event in other words.";
    case "invalid_output":
      return "The draft didn't come out right. Try again, or add a bit more detail.";
    case "gone":
      return "This event was deleted.";
    default:
      return "Something went wrong on our side. Please try again.";
  }
}

/** Where a draft's screen lives, and where its event's plan is. */
export function draftHref(eventId: string, jobId: string): string {
  return `/events/${eventId}/draft?job=${jobId}`;
}

export function planHref(eventId: string): string {
  return `/events/${eventId}?view=plan`;
}
