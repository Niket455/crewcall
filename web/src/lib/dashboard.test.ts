import { describe, expect, it } from "vitest";

import {
  attentionHref,
  doneLabel,
  moreText,
  partLabel,
  partsWithTasks,
  percentDone,
  problemCounts,
} from "./dashboard";
import type { EventSummary } from "./queries/dashboard";

const summary: EventSummary = {
  event_id: "e1",
  total: 12,
  done: 8,
  late: 3,
  at_risk: 0,
  stuck: 1,
  not_given_out: 2,
  functions: [
    { function_id: "f1", name: "Haldi", total: 0, done: 0 },
    { function_id: "f2", name: "Sangeet", total: 9, done: 6 },
    { function_id: null, name: null, total: 3, done: 2 },
  ],
};

describe("dashboard words", () => {
  it("says done of total, or that there are no tasks yet", () => {
    expect(doneLabel({ done: 8, total: 12 })).toBe("8 of 12 done");
    expect(doneLabel({ done: 0, total: 0 })).toBe("No tasks yet");
  });

  it("rounds the percentage and never divides by zero", () => {
    expect(percentDone({ done: 1, total: 3 })).toBe(33);
    expect(percentDone({ done: 0, total: 0 })).toBe(0);
  });

  it("lists problems most urgent first and leaves out zeros", () => {
    expect(problemCounts(summary)).toEqual([
      { reason: "late", count: 3 },
      { reason: "stuck", count: 1 },
      { reason: "not_given_out", count: 2 },
    ]);
  });

  it("names event-wide tasks 'Whole event' and hides parts with no tasks", () => {
    expect(partsWithTasks(summary).map(partLabel)).toEqual(["Sangeet", "Whole event"]);
  });

  it("opens a task on its event's board", () => {
    expect(attentionHref({ id: "t1", event_id: "e1" })).toBe("/events/e1?view=tasks&task=t1");
  });

  it("says how many more there are only when the list is cut short", () => {
    expect(moreText(20, 34)).toBe("And 14 more. Open an event's Tasks to see them all.");
    expect(moreText(4, 4)).toBeNull();
  });
});
