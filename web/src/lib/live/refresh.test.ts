import { MutationObserver, QueryClient, QueryObserver } from "@tanstack/react-query";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { dashboardKeys } from "@/lib/queries/dashboard";
import { eventKeys } from "@/lib/queries/events";
import { notificationKeys } from "@/lib/queries/notifications";
import { taskKeys } from "@/lib/queries/tasks";
import { keys } from "@/lib/queries/teams";
import type { Change } from "./connection";
import { EVERYTHING, GATHER_FOR, Refresher, staleKeys } from "./refresh";

const KEYS = {
  myTeams: keys.myTeams,
  workspaces: keys.workspaces,
  team: keys.team("T"),
  members: keys.members("T"),
  teamEvents: eventKeys.teamEvents("T"),
  otherTeam: keys.team("T2"),
  event: eventKeys.event("E"),
  functions: eventKeys.functions("E"),
  board: taskKeys.eventTasks("E"),
  otherBoard: taskKeys.eventTasks("E2"),
  mine: taskKeys.mine,
  comments: taskKeys.comments("K"),
  history: taskKeys.activity("K"),
  otherHistory: taskKeys.activity("K2"),
  dashboard: dashboardKeys.team("T"),
  otherDashboard: dashboardKeys.team("T2"),
  alerts: notificationKeys.list,
  unread: notificationKeys.unread,
};
type Name = keyof typeof KEYS;

let client: QueryClient;
let refresher: Refresher;

beforeEach(() => {
  vi.useFakeTimers();
  client = new QueryClient();
  for (const key of Object.values(KEYS)) client.setQueryData(key, {});
  refresher = new Refresher(client);
});

afterEach(() => {
  refresher.stop();
  client.clear();
  vi.useRealTimers();
});

const stale = () =>
  (Object.keys(KEYS) as Name[]).filter((name) => client.getQueryState(KEYS[name])?.isInvalidated);

async function refreshedBy(change: Change): Promise<Name[]> {
  refresher.add(staleKeys(change));
  await vi.advanceTimersByTimeAsync(GATHER_FOR);
  return stale();
}

const ids = { team_id: "T", event_id: "E", task_id: "K" };

describe("which lists a change refreshes", () => {
  it("task: its board, history, My Tasks, the dashboard and alerts; nothing else", async () => {
    expect(await refreshedBy({ topic: "task", ...ids })).toEqual([
      "board",
      "mine",
      "history",
      "dashboard",
      "alerts",
      "unread",
    ]);
  });

  it("task without ids (someone left): every board", async () => {
    const names = await refreshedBy({ topic: "task", team_id: "T" });
    expect(names).toEqual(expect.arrayContaining(["board", "otherBoard", "mine", "dashboard"]));
    expect(names).not.toContain("otherDashboard");
  });

  it("comment: only that task's comments and history", async () => {
    expect(await refreshedBy({ topic: "comment", ...ids })).toEqual(["comments", "history"]);
  });

  it("event: the event with its functions and tasks, and the team's list", async () => {
    expect(await refreshedBy({ topic: "event", team_id: "T", event_id: "E" })).toEqual([
      "teamEvents",
      "event",
      "functions",
      "board",
      "mine",
      "dashboard",
      "alerts",
      "unread",
    ]);
  });

  it("team: the team, its members, my teams and open event pages", async () => {
    const names = await refreshedBy({ topic: "team", team_id: "T" });
    expect(names).toEqual(
      expect.arrayContaining(["myTeams", "workspaces", "team", "members", "event", "board"]),
    );
    expect(names).not.toContain("otherTeam");
  });

  it("team without an id (workspace renamed or deleted): all teams", async () => {
    expect(await refreshedBy({ topic: "team" })).toEqual(
      expect.arrayContaining(["workspaces", "team", "otherTeam", "otherDashboard"]),
    );
  });

  it("notification: alerts, My Tasks and dashboards, since something just became late", async () => {
    expect(await refreshedBy({ topic: "notification" })).toEqual([
      "mine",
      "dashboard",
      "otherDashboard",
      "alerts",
      "unread",
    ]);
  });

  it("job: only that job", () => {
    expect(staleKeys({ topic: "job", job_id: "J" })).toEqual([["jobs", "J"]]);
  });

  it("a topic from a newer server: nothing", () => {
    expect(staleKeys({ topic: "weather" } as unknown as Change)).toEqual([]);
  });

  it("everything, after a reconnect", async () => {
    refresher.add([EVERYTHING]);
    await vi.advanceTimersByTimeAsync(GATHER_FOR);
    expect(stale()).toHaveLength(Object.keys(KEYS).length);
  });
});

describe("Refresher", () => {
  it("turns a burst of changes into one request per list", async () => {
    const fetchBoard = vi.fn().mockResolvedValue([]);
    const stop = new QueryObserver(client, {
      queryKey: KEYS.board,
      queryFn: fetchBoard,
      staleTime: Infinity,
    }).subscribe(() => {});
    for (let i = 0; i < 20; i++) refresher.add(staleKeys({ topic: "task", ...ids }));
    refresher.add(staleKeys({ topic: "event", team_id: "T", event_id: "E" }));
    await vi.advanceTimersByTimeAsync(GATHER_FOR * 4);
    expect(fetchBoard).toHaveBeenCalledTimes(1);
    stop();
  });

  it("waits for our own change to be saved, then refreshes", async () => {
    let saved = () => {};
    const saving = new MutationObserver(client, {
      mutationFn: () => new Promise<void>((resolve) => (saved = resolve)),
    });
    void saving.mutate();
    expect(await refreshedBy({ topic: "task", ...ids })).toEqual([]);
    await vi.advanceTimersByTimeAsync(GATHER_FOR * 3);
    expect(stale()).toEqual([]);
    saved();
    await vi.advanceTimersByTimeAsync(GATHER_FOR);
    expect(stale()).toContain("board");
  });

  it("does not wait forever for a save that hangs", async () => {
    void new MutationObserver(client, { mutationFn: () => new Promise(() => {}) }).mutate();
    refresher.add(staleKeys({ topic: "task", ...ids }));
    await vi.advanceTimersByTimeAsync(6_000);
    expect(stale()).toContain("board");
  });
});
