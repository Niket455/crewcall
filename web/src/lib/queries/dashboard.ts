/** The planner dashboard: counts per event and the "Needs you now" list. Planners only. */
import { useQuery } from "@tanstack/react-query";

import { api, type Schemas } from "@/lib/api/client";
import { unwrap } from "@/lib/api/unwrap";
import { usePollInterval } from "@/lib/live/status";

export type TeamDashboard = Schemas["TeamDashboardOut"];
export type EventSummary = Schemas["EventSummary"];
export type FunctionProgress = Schemas["FunctionProgress"];
export type AttentionItem = Schemas["AttentionItem"];
export type AttentionReason = Schemas["AttentionReason"];

export const dashboardKeys = {
  /** Everything dashboard: task, event and function changes invalidate this. */
  all: ["dashboard"] as const,
  team: (teamId: string) => ["dashboard", teamId] as const,
};

/** Also polls (like My Tasks), since "late" changes as the clock moves. */
export function useTeamDashboard(teamId: string, enabled = true) {
  return useQuery({
    queryKey: dashboardKeys.team(teamId),
    queryFn: () =>
      unwrap(
        api.GET("/teams/{team_id}/dashboard", {
          params: { path: { team_id: teamId } },
        }),
      ),
    refetchInterval: usePollInterval(),
    enabled,
  });
}
