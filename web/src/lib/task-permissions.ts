/**
 * Which task buttons to show. These mirror the API's rules (the API still checks every call):
 * planners (incl. the owner) do everything; members see only their own tasks and may change only
 * their status; comment authors edit their own; authors or planners delete.
 */
import type { Task, TaskComment } from "@/lib/queries/tasks";
import type { Member, Team } from "@/lib/queries/teams";

type TeamRole = Pick<Team, "my_role">;

/** Add, edit, give out and delete tasks. */
export function canManageTasks(team: TeamRole): boolean {
  return team.my_role === "planner";
}

export function canChangeStatus(team: TeamRole, task: Pick<Task, "assignee_id">, userId: string) {
  return canManageTasks(team) || task.assignee_id === userId;
}

export function canEditComment(comment: Pick<TaskComment, "author_id">, userId: string): boolean {
  return comment.author_id === userId;
}

export function canDeleteComment(
  team: TeamRole,
  comment: Pick<TaskComment, "author_id">,
  userId: string,
): boolean {
  return canManageTasks(team) || comment.author_id === userId;
}

/** Who a task can be given to: approved members only (the API refuses anyone else), by name. */
export function assignableMembers(members: Member[]): Member[] {
  return members
    .filter((m) => m.status === "approved")
    .sort((a, b) => a.full_name.localeCompare(b.full_name));
}
