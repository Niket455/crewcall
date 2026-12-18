/** Turns "this changed" hints into refetches of exactly the cached lists they affect. */
import type { QueryClient, QueryKey } from "@tanstack/react-query";

import type { Change } from "@/lib/live/connection";
import { dashboardKeys } from "@/lib/queries/dashboard";
import { eventKeys } from "@/lib/queries/events";
import { jobKeys } from "@/lib/queries/jobs";
import { notificationKeys } from "@/lib/queries/notifications";
import { taskKeys } from "@/lib/queries/tasks";
import { keys } from "@/lib/queries/teams";

const ALL_EVENTS: QueryKey = ["events"];
const ALL_TEAMS: QueryKey = ["teams"];
/** The empty prefix: everything. */
export const EVERYTHING: QueryKey = [];

/**
 * The query keys a change makes stale; each also covers the keys below it. A missing id means
 * "several" (e.g. a task change with only a team: someone left and all their tasks were freed).
 *
 * Task, event and team changes refresh the alerts too: reassigning or deleting a task, or leaving
 * a team, hides its old alerts without a notification of its own.
 */
export function staleKeys({ topic, team_id, event_id, task_id, job_id }: Change): QueryKey[] {
  const dashboard = team_id ? dashboardKeys.team(team_id) : dashboardKeys.all;
  switch (topic) {
    case "task":
      return [
        event_id ? taskKeys.eventTasks(event_id) : ALL_EVENTS,
        ...(task_id ? [taskKeys.activity(task_id)] : []),
        taskKeys.mine,
        dashboard,
        notificationKeys.all,
      ];
    case "comment":
      return task_id ? [taskKeys.comments(task_id), taskKeys.activity(task_id)] : [];
    case "event":
      return [
        event_id ? eventKeys.event(event_id) : ALL_EVENTS,
        team_id ? eventKeys.teamEvents(team_id) : ALL_TEAMS,
        taskKeys.mine,
        dashboard,
        notificationKeys.all,
      ];
    case "team":
      return [
        team_id ? keys.team(team_id) : ALL_TEAMS,
        keys.myTeams,
        keys.workspaces,
        ALL_EVENTS, // a new role changes which tasks an open event page may show
        taskKeys.mine,
        dashboard,
        notificationKeys.all,
      ];
    case "notification":
      return [notificationKeys.all, taskKeys.mine, dashboardKeys.all];
    case "job": // only ever sent to the person who asked
      return [job_id ? jobKeys.job(job_id) : jobKeys.all];
    default:
      return []; // a topic added by a newer server
  }
}

const startsWith = (key: QueryKey, prefix: QueryKey) =>
  prefix.every((part, i) => key[i] === part);

export const GATHER_FOR = 250;
const MAX_HOLD = 5_000;

/**
 * Collects stale keys and refetches them together, so a burst of changes is one refetch per list.
 *
 * It waits while a change of our own is being saved. Otherwise someone tapping Start and then
 * Done quickly could see the list jump back to Doing: the refetch caused by the first tap would
 * overwrite the second one, which is shown before it is saved. (Not forever: a save that hangs
 * must not stop everyone else's changes from showing.)
 */
export class Refresher {
  private stale: QueryKey[] = [];
  private timer: ReturnType<typeof setTimeout> | undefined;
  private since = 0;

  constructor(private readonly queryClient: QueryClient) {}

  add(staleKeys: QueryKey[]): void {
    if (staleKeys.length === 0) return;
    if (this.stale.length === 0) this.since = Date.now();
    this.stale.push(...staleKeys);
    this.timer ??= setTimeout(this.flush, GATHER_FOR);
  }

  stop(): void {
    clearTimeout(this.timer);
    this.timer = undefined;
    this.stale = [];
  }

  private readonly flush = () => {
    if (this.queryClient.isMutating() > 0 && Date.now() - this.since < MAX_HOLD) {
      this.timer = setTimeout(this.flush, GATHER_FOR);
      return;
    }
    const stale = this.stale;
    this.stale = [];
    this.timer = undefined;
    // One call, not one per key: overlapping keys would cancel and repeat each other's requests.
    // Lists on screen refetch now; the others when they are next shown.
    void this.queryClient.invalidateQueries({
      predicate: (query) => stale.some((prefix) => startsWith(query.queryKey, prefix)),
    });
  };
}
