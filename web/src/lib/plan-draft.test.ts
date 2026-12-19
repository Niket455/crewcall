import { describe, expect, it } from "vitest";

import {
  addButtonLabel,
  addedText,
  applyBody,
  endsNextDay,
  failureText,
  initialSelection,
  keptCounts,
  layoutDraft,
  rename,
  selectionProblem,
  setFunctionKept,
  setTaskKept,
} from "./plan-draft";
import type { DraftTask, PlanDraft } from "./queries/ai";
import type { EventFunction } from "./queries/events";

const IST = "Asia/Kolkata";
const event = { starts_on: "2027-02-13", ends_on: "2027-02-15", timezone: IST };

const sangeet: EventFunction = {
  id: "fn-sangeet",
  event_id: "e1",
  name: "Sangeet",
  venue: null,
  start_at: "2027-02-14T12:30:00Z", // 6:00 pm in India
  end_at: "2027-02-14T17:30:00Z",
};

function task(index: number, title: string, link: Partial<DraftTask> = {}): DraftTask {
  return {
    index,
    title,
    function_ref: null,
    function_id: null,
    function_name: null,
    priority: "medium",
    est_minutes: null,
    due_at: null,
    note: null,
    ...link,
  };
}

const draft: PlanDraft = {
  job_id: "j1",
  event_id: "e1",
  description: "Punjabi wedding",
  status: "done",
  error_code: null,
  retry_at: null,
  used: false,
  created_at: "2027-01-10T00:00:00Z",
  functions: [
    {
      ref: "f2",
      name: "Wedding ceremony",
      venue: "Main lawn",
      start_at: "2027-02-15T13:30:00Z", // 7:00 pm
      end_at: "2027-02-15T19:30:00Z", // 1:00 am the next day
    },
    {
      ref: "f1",
      name: "Mehendi",
      venue: null,
      start_at: "2027-02-13T05:30:00Z", // 11:00 am
      end_at: "2027-02-13T09:30:00Z",
    },
  ],
  tasks: [
    task(0, "Book the mehendi artists", { function_ref: "f1", function_name: "Mehendi" }),
    task(1, "Confirm the rain-plan tent"),
    task(2, "Share the song list", { function_id: "fn-sangeet", function_name: "Sangeet" }),
    task(3, "Set up the mandap", { function_ref: "f2", function_name: "Wedding ceremony" }),
    task(4, "Brief the anchor", { function_id: "fn-deleted", function_name: "Cocktails" }),
  ],
};

describe("ticking and naming", () => {
  it("starts with everything ticked under the draft's names", () => {
    const s = initialSelection(draft);
    expect(keptCounts(s)).toEqual({ functions: 2, tasks: 5 });
    expect(applyBody(draft, s)).toEqual({
      functions: [
        { ref: "f2", name: "Wedding ceremony" },
        { ref: "f1", name: "Mehendi" },
      ],
      tasks: draft.tasks.map((t) => ({ index: t.index, title: t.title })),
    });
  });

  it("unticks a new function's tasks with it, and ticks them back", () => {
    let s = setFunctionKept(initialSelection(draft), draft, "f1", false);
    expect(s.tasks[0].kept).toBe(false);
    expect(s.tasks[1].kept).toBe(true); // other tasks stay
    s = setFunctionKept(s, draft, "f1", true);
    expect(s.tasks[0].kept).toBe(true);
  });

  it("ticks the function back when one of its tasks is ticked", () => {
    let s = setFunctionKept(initialSelection(draft), draft, "f1", false);
    s = setTaskKept(s, draft, 0, true);
    expect(s.functions.f1.kept).toBe(true);
    // a task of an existing function has no new function to tick
    s = setTaskKept(setTaskKept(s, draft, 2, false), draft, 2, true);
    expect(keptCounts(s)).toEqual({ functions: 2, tasks: 5 });
  });

  it("sends only the ticked items, with the new names trimmed", () => {
    let s = initialSelection(draft);
    s = setFunctionKept(s, draft, "f2", false);
    s = setTaskKept(s, draft, 1, false);
    s = setTaskKept(s, draft, 4, false);
    s = rename(s, "functions", "f1", "  Mehndi ");
    s = rename(s, "tasks", 0, "Book two mehndi artists");
    expect(applyBody(draft, s)).toEqual({
      functions: [{ ref: "f1", name: "Mehndi" }],
      tasks: [
        { index: 0, title: "Book two mehndi artists" },
        { index: 2, title: "Share the song list" },
      ],
    });
  });

  it("says what's missing before anything is sent", () => {
    const s = initialSelection(draft);
    expect(selectionProblem(s)).toBeNull();
    expect(selectionProblem(rename(s, "tasks", 3, "   "))).toBe("Every ticked item needs a name.");
    expect(selectionProblem(rename(s, "functions", "f1", "x".repeat(121)))).toMatch(/at most 120/);
    expect(selectionProblem(rename(s, "tasks", 1, "x".repeat(201)))).toMatch(/at most 200/);
    let none = s;
    for (const ref of ["f1", "f2"]) none = setFunctionKept(none, draft, ref, false);
    for (const i of [1, 2, 4]) none = setTaskKept(none, draft, i, false);
    expect(selectionProblem(none)).toBe("Tick at least one thing to add.");
    // an unticked item may be left without a name
    expect(selectionProblem(setTaskKept(rename(s, "tasks", 1, ""), draft, 1, false))).toBeNull();
  });
});

describe("the draft, day by day", () => {
  it("puts functions on their days in time order, with their tasks", () => {
    const layout = layoutDraft(draft, event, [sangeet]);
    expect(layout.days.map((d) => d.day)).toEqual(["2027-02-13", "2027-02-14", "2027-02-15"]);
    const [day1, day2, day3] = layout.days;
    expect(day1.blocks.map((b) => [b.kind, b.fn.name, b.tasks.map((t) => t.index)])).toEqual([
      ["new", "Mehendi", [0]],
    ]);
    expect(day2.blocks.map((b) => [b.kind, b.fn.name, b.tasks.map((t) => t.index)])).toEqual([
      ["existing", "Sangeet", [2]],
    ]);
    expect(day3.blocks.map((b) => b.fn.name)).toEqual(["Wedding ceremony"]);
    expect(layout.other).toEqual([]);
  });

  it("lists event-wide tasks, and tasks whose function was deleted, last", () => {
    expect(layoutDraft(draft, event, [sangeet]).eventWide.map((t) => t.index)).toEqual([1, 4]);
    // the Sangeet was deleted too
    expect(layoutDraft(draft, event, []).eventWide.map((t) => t.index)).toEqual([1, 2, 4]);
  });

  it("keeps new functions that no longer fit the event apart", () => {
    const moved = { ...event, starts_on: "2027-02-14" };
    expect(layoutDraft(draft, moved, [sangeet]).other.map((b) => b.fn.name)).toEqual(["Mehendi"]);
  });

  it("knows a function that ends after midnight", () => {
    expect(endsNextDay(draft.functions[0], IST)).toBe(true);
    expect(endsNextDay(draft.functions[1], IST)).toBe(false);
  });
});

describe("draft words", () => {
  it("counts what will be added", () => {
    expect(addButtonLabel({ functions: 2, tasks: 14 })).toBe(
      "Add 2 functions and 14 tasks to the plan",
    );
    expect(addButtonLabel({ functions: 0, tasks: 1 })).toBe("Add 1 task to the plan");
    expect(addButtonLabel({ functions: 1, tasks: 0 })).toBe("Add 1 function to the plan");
    expect(addButtonLabel({ functions: 0, tasks: 0 })).toBe("Nothing ticked");
    expect(addedText({ functions_created: 1, tasks_created: 3 })).toBe(
      "Added 1 function and 3 tasks to the plan.",
    );
  });

  it("explains every failure in plain words", () => {
    const now = new Date("2027-01-10T10:00:00Z");
    const failed = (error_code: PlanDraft["error_code"], retry_at: string | null = null) =>
      failureText({ ...draft, status: "failed", error_code, retry_at }, IST, now);
    expect(failed("limit_reached", "2027-01-11T08:00:00Z")).toBe(
      "AI help has done enough for today. Try again after Tomorrow, 1:30 pm.",
    );
    expect(failed("limit_reached")).toMatch(/Try again tomorrow/);
    expect(failed("invalid_output")).toMatch(/didn't come out right/);
    expect(failed("gone")).toBe("This event was deleted.");
    for (const code of ["busy", "unavailable", "refused", "internal", null] as const) {
      expect(failed(code)).toMatch(/\.$/);
    }
  });
});
