/**
 * Team and workspace data. Every call the screens make lives here, with one query key per
 * resource, so a mutation can refresh exactly the lists it affects.
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, type Schemas } from "@/lib/api/client";
import { unwrap } from "@/lib/api/unwrap";

export type MyTeam = Schemas["MyTeamOut"];
export type Team = Schemas["TeamOut"];
export type Member = Schemas["MemberOut"];
export type Workspace = Schemas["WorkspaceOut"];
export type Role = Schemas["TeamRole"];

export const keys = {
  myTeams: ["teams", "mine"] as const,
  workspaces: ["workspaces"] as const,
  workspace: (id: string) => ["workspaces", id] as const,
  team: (id: string) => ["teams", id] as const,
  members: (id: string) => ["teams", id, "members"] as const,
};

// --- reads --------------------------------------------------------------------------------------

export function useMyTeams() {
  return useQuery({ queryKey: keys.myTeams, queryFn: () => unwrap(api.GET("/teams")) });
}

export function useWorkspaces() {
  return useQuery({ queryKey: keys.workspaces, queryFn: () => unwrap(api.GET("/workspaces")) });
}

export function useWorkspace(id: string | undefined) {
  return useQuery({
    queryKey: keys.workspace(id ?? ""),
    queryFn: () =>
      unwrap(api.GET("/workspaces/{workspace_id}", { params: { path: { workspace_id: id! } } })),
    enabled: !!id,
  });
}

export function useTeam(id: string) {
  return useQuery({
    queryKey: keys.team(id),
    queryFn: () => unwrap(api.GET("/teams/{team_id}", { params: { path: { team_id: id } } })),
    enabled: id !== "", // e.g. the event page, before it knows the event's team
  });
}

export function useMembers(teamId: string) {
  return useQuery({
    queryKey: keys.members(teamId),
    queryFn: () =>
      unwrap(api.GET("/teams/{team_id}/members", { params: { path: { team_id: teamId } } })),
  });
}

// --- writes -------------------------------------------------------------------------------------

export function useJoinTeam() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (joinCode: string) =>
      unwrap(api.POST("/teams/join", { body: { join_code: joinCode } })),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: keys.myTeams }),
  });
}

/** "Set up my team": creates the workspace first when the planner has none yet. */
export function useCreateTeam() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (input: { workspaceId?: string; workspaceName?: string; teamName: string }) => {
      let workspaceId = input.workspaceId;
      if (!workspaceId) {
        const workspace = await unwrap(
          api.POST("/workspaces", { body: { name: input.workspaceName ?? "" } }),
        );
        workspaceId = workspace.id;
      }
      return unwrap(
        api.POST("/workspaces/{workspace_id}/teams", {
          params: { path: { workspace_id: workspaceId } },
          body: { name: input.teamName },
        }),
      );
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: keys.myTeams });
      queryClient.invalidateQueries({ queryKey: keys.workspaces });
    },
  });
}

function useTeamMutation<TInput, TOutput>(
  teamId: string,
  mutationFn: (input: TInput) => Promise<TOutput>,
) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: keys.team(teamId) }); // also members (prefix)
      queryClient.invalidateQueries({ queryKey: keys.myTeams });
    },
  });
}

export function useApproveMember(teamId: string) {
  return useTeamMutation(teamId, (membershipId: string) =>
    unwrap(
      api.POST("/teams/{team_id}/members/{membership_id}/approve", {
        params: { path: { team_id: teamId, membership_id: membershipId } },
      }),
    ),
  );
}

/** Decline a request, remove someone, cancel your own request, or leave. */
export function useRemoveMember(teamId: string) {
  return useTeamMutation(teamId, (membershipId: string) =>
    unwrap(
      api.DELETE("/teams/{team_id}/members/{membership_id}", {
        params: { path: { team_id: teamId, membership_id: membershipId } },
      }),
    ),
  );
}

export function useChangeRole(teamId: string) {
  return useTeamMutation(teamId, (input: { membershipId: string; role: Role }) =>
    unwrap(
      api.PATCH("/teams/{team_id}/members/{membership_id}", {
        params: { path: { team_id: teamId, membership_id: input.membershipId } },
        body: { role: input.role },
      }),
    ),
  );
}

export function useRotateJoinCode(teamId: string) {
  return useTeamMutation(teamId, () =>
    unwrap(api.POST("/teams/{team_id}/join-code", { params: { path: { team_id: teamId } } })),
  );
}

export function useRenameTeam(teamId: string) {
  return useTeamMutation(teamId, (name: string) =>
    unwrap(
      api.PATCH("/teams/{team_id}", { params: { path: { team_id: teamId } }, body: { name } }),
    ),
  );
}

export function useDeleteTeam(teamId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () =>
      unwrap(api.DELETE("/teams/{team_id}", { params: { path: { team_id: teamId } } })),
    onSuccess: () => {
      queryClient.removeQueries({ queryKey: keys.team(teamId) });
      queryClient.invalidateQueries({ queryKey: keys.myTeams });
    },
  });
}
