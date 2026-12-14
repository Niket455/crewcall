/**
 * Which buttons to show on the People screen. Mirrors the API's rules (app/services/teams.py),
 * so people never see a button that would only fail. The API still checks every action.
 */
import type { Member, Team } from "@/lib/queries/teams";

export type MemberActions = {
  isSelf: boolean;
  isOwnerRow: boolean;
  canChangeRole: boolean;
  canRemove: boolean;
  canLeave: boolean;
};

export function memberActions(
  team: Pick<Team, "is_owner" | "my_role">,
  member: Pick<Member, "user_id" | "role" | "status">,
  myUserId: string,
  ownerId: string | undefined,
): MemberActions {
  const isSelf = member.user_id === myUserId;
  const isOwnerRow = member.user_id === ownerId;
  const isPlanner = team.my_role === "planner";
  const approved = member.status === "approved";
  return {
    isSelf,
    isOwnerRow,
    // Only the owner changes roles, and the owner is always a planner.
    canChangeRole: team.is_owner && approved && !isOwnerRow,
    // Planners remove members; only the owner removes planners; nobody removes the owner.
    // Removing yourself is "leave" instead.
    canRemove:
      approved &&
      !isSelf &&
      !isOwnerRow &&
      (team.is_owner || (isPlanner && member.role === "member")),
    canLeave: isSelf && !isOwnerRow,
  };
}

export function canManageRequests(team: Pick<Team, "my_role">): boolean {
  return team.my_role === "planner";
}

/** Owner first, then planners, then members; by name within each group. */
export function sortRoster<T extends Pick<Member, "user_id" | "role" | "full_name">>(
  members: T[],
  ownerId: string | undefined,
): T[] {
  const rank = (m: T) => (m.user_id === ownerId ? 0 : m.role === "planner" ? 1 : 2);
  return [...members].sort(
    (a, b) => rank(a) - rank(b) || a.full_name.localeCompare(b.full_name),
  );
}
