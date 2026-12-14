/** Events and their functions (Mehendi, Sangeet, ...). Planners write; everyone in the team reads. */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, type Schemas } from "@/lib/api/client";
import { unwrap } from "@/lib/api/unwrap";
import { dashboardKeys } from "@/lib/queries/dashboard";

export type EventItem = Schemas["EventOut"];
export type EventFunction = Schemas["FunctionOut"];
export type EventInput = Schemas["EventCreate"];
export type FunctionInput = Schemas["FunctionCreate"];

export const eventKeys = {
  teamEvents: (teamId: string) => ["teams", teamId, "events"] as const,
  event: (id: string) => ["events", id] as const,
  functions: (eventId: string) => ["events", eventId, "functions"] as const,
};

// --- reads --------------------------------------------------------------------------------------

export function useTeamEvents(teamId: string) {
  return useQuery({
    queryKey: eventKeys.teamEvents(teamId),
    queryFn: () =>
      unwrap(api.GET("/teams/{team_id}/events", { params: { path: { team_id: teamId } } })),
  });
}

export function useEvent(eventId: string) {
  return useQuery({
    queryKey: eventKeys.event(eventId),
    queryFn: () =>
      unwrap(api.GET("/events/{event_id}", { params: { path: { event_id: eventId } } })),
  });
}

export function useFunctions(eventId: string) {
  return useQuery({
    queryKey: eventKeys.functions(eventId),
    queryFn: () =>
      unwrap(api.GET("/events/{event_id}/functions", { params: { path: { event_id: eventId } } })),
  });
}

// --- writes -------------------------------------------------------------------------------------

export function useCreateEvent(teamId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: EventInput) =>
      unwrap(api.POST("/teams/{team_id}/events", { params: { path: { team_id: teamId } }, body })),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: eventKeys.teamEvents(teamId) });
      queryClient.invalidateQueries({ queryKey: dashboardKeys.all });
    },
  });
}

export function useUpdateEvent(event: EventItem) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: Partial<EventInput>) =>
      unwrap(api.PATCH("/events/{event_id}", { params: { path: { event_id: event.id } }, body })),
    onSuccess: () => {
      // The event (all its keys, incl. functions: a new timezone changes how they display)
      // and the team's list.
      queryClient.invalidateQueries({ queryKey: eventKeys.event(event.id) });
      queryClient.invalidateQueries({ queryKey: eventKeys.teamEvents(event.team_id) });
      queryClient.invalidateQueries({ queryKey: dashboardKeys.all });
    },
  });
}

export function useDeleteEvent(event: EventItem) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () =>
      unwrap(api.DELETE("/events/{event_id}", { params: { path: { event_id: event.id } } })),
    onSuccess: () => {
      queryClient.removeQueries({ queryKey: eventKeys.event(event.id) });
      queryClient.invalidateQueries({ queryKey: eventKeys.teamEvents(event.team_id) });
      queryClient.invalidateQueries({ queryKey: dashboardKeys.all });
    },
  });
}

export function useCreateFunction(eventId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: FunctionInput) =>
      unwrap(
        api.POST("/events/{event_id}/functions", {
          params: { path: { event_id: eventId } },
          body,
        }),
      ),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: eventKeys.functions(eventId) });
      queryClient.invalidateQueries({ queryKey: dashboardKeys.all });
    },
  });
}

export function useUpdateFunction(eventId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, ...body }: Partial<FunctionInput> & { id: string }) =>
      unwrap(
        api.PATCH("/functions/{function_id}", { params: { path: { function_id: id } }, body }),
      ),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: eventKeys.functions(eventId) });
      queryClient.invalidateQueries({ queryKey: dashboardKeys.all });
    },
  });
}

export function useDeleteFunction(eventId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) =>
      unwrap(api.DELETE("/functions/{function_id}", { params: { path: { function_id: id } } })),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: eventKeys.functions(eventId) });
      queryClient.invalidateQueries({ queryKey: dashboardKeys.all });
    },
  });
}
