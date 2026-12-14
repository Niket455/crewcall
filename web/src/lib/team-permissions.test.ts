import { describe, expect, it } from "vitest";

import { canManageRequests, memberActions, sortRoster } from "./team-permissions";

const OWNER = "u-owner";
const ME = "u-me";

const asOwner = { is_owner: true, my_role: "planner" as const };
const asPlanner = { is_owner: false, my_role: "planner" as const };
const asMember = { is_owner: false, my_role: "member" as const };

const row = (user_id: string, role: "planner" | "member", status = "approved" as const) => ({
  user_id,
  role,
  status,
});

describe("memberActions", () => {
  it("owner can change roles and remove anyone but themselves", () => {
    const planner = memberActions(asOwner, row("u-p", "planner"), OWNER, OWNER);
    expect(planner).toMatchObject({ canChangeRole: true, canRemove: true, canLeave: false });
    const self = memberActions(asOwner, row(OWNER, "planner"), OWNER, OWNER);
    expect(self).toMatchObject({ isOwnerRow: true, canChangeRole: false, canRemove: false });
    expect(self.canLeave).toBe(false); // the owner can't leave their own team
  });

  it("planner removes members but not other planners or the owner, and can't change roles", () => {
    expect(memberActions(asPlanner, row("u-m", "member"), ME, OWNER)).toMatchObject({
      canRemove: true,
      canChangeRole: false,
    });
    expect(memberActions(asPlanner, row("u-p2", "planner"), ME, OWNER).canRemove).toBe(false);
    expect(memberActions(asPlanner, row(OWNER, "planner"), ME, OWNER).canRemove).toBe(false);
  });

  it("member can only leave", () => {
    expect(memberActions(asMember, row("u-m2", "member"), ME, OWNER)).toMatchObject({
      canRemove: false,
      canChangeRole: false,
      canLeave: false,
    });
    expect(memberActions(asMember, row(ME, "member"), ME, OWNER)).toMatchObject({
      isSelf: true,
      canLeave: true,
      canRemove: false,
    });
  });

  it("pending requests get no role or remove buttons (they're declined in the waiting list)", () => {
    const pending = memberActions(asOwner, row("u-x", "member", "pending" as never), OWNER, OWNER);
    expect(pending).toMatchObject({ canChangeRole: false, canRemove: false });
  });
});

describe("canManageRequests", () => {
  it("is for planners (the owner is one)", () => {
    expect(canManageRequests(asOwner)).toBe(true);
    expect(canManageRequests(asPlanner)).toBe(true);
    expect(canManageRequests(asMember)).toBe(false);
  });
});

describe("sortRoster", () => {
  it("puts the owner first, then planners, then members, by name", () => {
    const people = [
      { user_id: "1", role: "member" as const, full_name: "Zoya" },
      { user_id: "2", role: "planner" as const, full_name: "Ravi" },
      { user_id: OWNER, role: "planner" as const, full_name: "Meera" },
      { user_id: "3", role: "member" as const, full_name: "Arjun" },
      { user_id: "4", role: "planner" as const, full_name: "Anil" },
    ];
    expect(sortRoster(people, OWNER).map((p) => p.full_name)).toEqual([
      "Meera",
      "Anil",
      "Ravi",
      "Arjun",
      "Zoya",
    ]);
  });
});
