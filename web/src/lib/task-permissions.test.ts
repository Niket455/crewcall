import { describe, expect, it } from "vitest";

import {
  assignableMembers,
  canChangeStatus,
  canDeleteComment,
  canEditComment,
  canManageTasks,
} from "./task-permissions";

const ME = "u-me";
const asPlanner = { my_role: "planner" as const };
const asMember = { my_role: "member" as const };

describe("task permissions", () => {
  it("only planners (incl. the owner) manage tasks", () => {
    expect(canManageTasks(asPlanner)).toBe(true);
    expect(canManageTasks(asMember)).toBe(false);
  });

  it("members change the status of their own tasks only; planners of any", () => {
    expect(canChangeStatus(asMember, { assignee_id: ME }, ME)).toBe(true);
    expect(canChangeStatus(asMember, { assignee_id: "u-other" }, ME)).toBe(false);
    expect(canChangeStatus(asPlanner, { assignee_id: null }, ME)).toBe(true);
  });

  it("authors edit their comments; authors or planners delete them", () => {
    expect(canEditComment({ author_id: ME }, ME)).toBe(true);
    expect(canEditComment({ author_id: "u-other" }, ME)).toBe(false);
    expect(canDeleteComment(asMember, { author_id: ME }, ME)).toBe(true);
    expect(canDeleteComment(asMember, { author_id: "u-other" }, ME)).toBe(false);
    expect(canDeleteComment(asPlanner, { author_id: "u-other" }, ME)).toBe(true);
    // A planner can't edit someone else's words, only remove them.
    expect(canEditComment({ author_id: "u-other" }, ME)).toBe(false);
  });

  it("tasks go to approved members only, sorted by name", () => {
    const m = (user_id: string, full_name: string, status: "approved" | "pending") =>
      ({ user_id, full_name, status }) as Parameters<typeof assignableMembers>[0][number];
    const list = [m("1", "Ravi", "approved"), m("2", "Zoya", "pending"), m("3", "Asha", "approved")];
    expect(assignableMembers(list).map((x) => x.full_name)).toEqual(["Asha", "Ravi"]);
  });
});
