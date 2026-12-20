import { describe, expect, it } from "vitest";

import { makeTask } from "@/test/task-fixture";
import {
  changedFields,
  dropStatus,
  filterTasks,
  groupByStatus,
  localDueValue,
  matchesStatus,
  onlyEventDay,
} from "./task-board";

const tasks = [
  makeTask({ id: "a", function_id: "f-sangeet", assignee_id: "u-ravi", status: "todo" }),
  makeTask({ id: "b", function_id: null, assignee_id: null, status: "in_progress" }),
  makeTask({ id: "c", function_id: "f-mehendi", assignee_id: "u-ravi", status: "done" }),
];
const ids = (list: { id: string }[]) => list.map((t) => t.id);

describe("filterTasks", () => {
  it("filters by part of the event, whole-event tasks included", () => {
    const all = { functionId: "all", assigneeId: "all" };
    expect(ids(filterTasks(tasks, all))).toEqual(["a", "b", "c"]);
    expect(ids(filterTasks(tasks, { ...all, functionId: "f-sangeet" }))).toEqual(["a"]);
    expect(ids(filterTasks(tasks, { ...all, functionId: "event" }))).toEqual(["b"]);
  });

  it("filters by person, and 'none' finds tasks not given out", () => {
    const all = { functionId: "all", assigneeId: "all" };
    expect(ids(filterTasks(tasks, { ...all, assigneeId: "u-ravi" }))).toEqual(["a", "c"]);
    expect(ids(filterTasks(tasks, { ...all, assigneeId: "none" }))).toEqual(["b"]);
  });
});

describe("status grouping", () => {
  it("'open' means everything not done", () => {
    expect(ids(tasks.filter((t) => matchesStatus(t, "open")))).toEqual(["a", "b"]);
    expect(ids(tasks.filter((t) => matchesStatus(t, "done")))).toEqual(["c"]);
  });

  it("puts every task in its status column, keeping order", () => {
    const groups = groupByStatus(tasks);
    expect(ids(groups.todo)).toEqual(["a"]);
    expect(ids(groups.in_progress)).toEqual(["b"]);
    expect(groups.blocked).toEqual([]);
    expect(ids(groups.done)).toEqual(["c"]);
  });
});

describe("onlyEventDay", () => {
  it("is the day of a one-day event, and nothing for a longer one", () => {
    expect(onlyEventDay({ starts_on: "2026-12-22", ends_on: "2026-12-22" })).toBe("2026-12-22");
    expect(onlyEventDay({ starts_on: "2026-12-22", ends_on: "2026-12-23" })).toBeNull();
  });
});

describe("dropStatus (dragging a card on the wide board)", () => {
  const todo = makeTask({ status: "todo" });

  it("a drop on another column is a change to that status, Stuck and Done included", () => {
    expect(dropStatus(todo, "in_progress")).toBe("in_progress");
    expect(dropStatus(todo, "blocked")).toBe("blocked");
    expect(dropStatus(todo, "done")).toBe("done");
    expect(dropStatus(makeTask({ status: "done" }), "todo")).toBe("todo");
  });

  it("a drop back on its own column, outside the columns or on anything else does nothing", () => {
    expect(dropStatus(todo, "todo")).toBeNull();
    expect(dropStatus(todo, null)).toBeNull();
    expect(dropStatus(todo, undefined)).toBeNull();
    expect(dropStatus(todo, "some-task-id")).toBeNull();
    expect(dropStatus(todo, "open")).toBeNull(); // the phone list's filter, not a status
  });
});

describe("changedFields", () => {
  const TZ = "Asia/Kolkata";
  // Due 6:00 pm on 14 Feb in Jaipur.
  const task = makeTask({ due_at: "2027-02-14T12:30:00Z", est_minutes: 60, assignee_id: "u-ravi" });
  const same = {
    title: task.title,
    description: null,
    function_id: null,
    assignee_id: "u-ravi",
    priority: task.priority,
    due_at: "2027-02-14T18:00",
    est_minutes: 60,
  };

  it("shows a stored due time in the venue's clock", () => {
    expect(localDueValue(task.due_at, TZ)).toBe("2027-02-14T18:00");
    expect(localDueValue(null, TZ)).toBeNull();
  });

  it("sends nothing when nothing changed (no noise in the history)", () => {
    expect(changedFields(task, same, TZ)).toEqual({});
  });

  it("sends only what changed, with null to clear", () => {
    expect(
      changedFields(task, { ...same, due_at: "2027-02-14T19:00", assignee_id: null }, TZ),
    ).toEqual({ due_at: "2027-02-14T19:00", assignee_id: null });
  });
});
