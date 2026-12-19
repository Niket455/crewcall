import { describe, expect, it } from "vitest";

import { groupMyTasks, mergeMyTasks, myTaskGroup } from "./my-tasks";

const JAIPUR = "Asia/Kolkata";
const NEW_YORK = "America/New_York";
// 10:00 pm on 14 Feb in Jaipur = 11:30 am on 14 Feb in New York.
const now = new Date("2027-02-14T16:30:00Z");

const task = (over: Partial<Parameters<typeof myTaskGroup>[0]> = {}) => ({
  status: "todo" as const,
  due_at: null,
  event_timezone: JAIPUR,
  completed_at: null,
  ...over,
});

describe("myTaskGroup", () => {
  it("puts open tasks in Late, Today, Coming up or No due time", () => {
    expect(myTaskGroup(task({ due_at: "2027-02-14T16:00:00Z" }), now)).toBe("late");
    expect(myTaskGroup(task({ due_at: "2027-02-14T17:30:00Z" }), now)).toBe("today"); // 11 pm
    expect(myTaskGroup(task({ due_at: "2027-02-14T19:00:00Z" }), now)).toBe("later"); // 12:30 am
    expect(myTaskGroup(task(), now)).toBe("no_due");
  });

  it("uses the event's day, not the viewer's", () => {
    // 2 pm on 14 Feb in New York is still today there, though it's 15 Feb in Jaipur.
    const ny = task({ event_timezone: NEW_YORK, due_at: "2027-02-14T19:00:00Z" });
    expect(myTaskGroup(ny, now)).toBe("today");
  });

  it("done is done, even if it was late", () => {
    expect(myTaskGroup(task({ status: "done", due_at: "2027-02-10T10:00:00Z" }), now)).toBe(
      "done",
    );
  });

  it("stuck and started tasks past their time are still late", () => {
    expect(myTaskGroup(task({ status: "blocked", due_at: "2027-02-14T10:00:00Z" }), now)).toBe(
      "late",
    );
  });
});

describe("groupMyTasks", () => {
  it("keeps the API's order, but shows the latest finished first", () => {
    const a = task({ status: "done", completed_at: "2027-02-14T10:00:00Z" });
    const b = task({ status: "done", completed_at: "2027-02-14T12:00:00Z" });
    const c = task({ due_at: "2027-02-14T17:00:00Z" });
    const d = task({ due_at: "2027-02-14T17:30:00Z" });
    const groups = groupMyTasks([a, c, b, d], now);
    expect(groups.today).toEqual([c, d]);
    expect(groups.done).toEqual([b, a]);
    expect(groups.late).toEqual([]);
  });
});

describe("mergeMyTasks", () => {
  it("shows each task once; the open list's copy wins while a change settles", () => {
    const open = [{ id: "a", status: "done" }, { id: "b", status: "todo" }]; // "a" just marked done
    const done = [{ id: "a", status: "done" }, { id: "c", status: "done" }];
    expect(mergeMyTasks(open, done)).toEqual([...open, { id: "c", status: "done" }]);
    expect(mergeMyTasks([], done)).toEqual(done);
  });
});
