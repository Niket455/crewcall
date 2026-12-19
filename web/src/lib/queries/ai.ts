/**
 * AI help: whether it's on, and "Draft with AI" for an event's plan (docs/ai-plan-draft.md).
 *
 * A draft is a background job. Its query lives under the job's key, so the live `job` message
 * refreshes it; while it is being made it is also polled every 3 s (the live connection may be
 * down, and a draft takes only 10-30 s).
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, type Schemas } from "@/lib/api/client";
import { unwrap } from "@/lib/api/unwrap";
import { dashboardKeys } from "@/lib/queries/dashboard";
import { eventKeys } from "@/lib/queries/events";
import { jobKeys } from "@/lib/queries/jobs";
import { taskKeys } from "@/lib/queries/tasks";

export type PlanDraft = Schemas["PlanDraftOut"];
export type DraftFunction = Schemas["DraftFunctionOut"];
export type DraftTask = Schemas["DraftTaskOut"];
export type ApplyDraft = Schemas["ApplyDraft"];

export const aiKeys = {
  status: ["ai"] as const,
  draft: (jobId: string) => [...jobKeys.job(jobId), "plan-draft"] as const,
};

const WAITING_POLL = 3_000;

/** False while loading too, so AI buttons never flash up and vanish. */
export function useAIEnabled(): boolean {
  const query = useQuery({
    queryKey: aiKeys.status,
    queryFn: () => unwrap(api.GET("/ai")),
    staleTime: 5 * 60_000,
  });
  return query.data?.enabled ?? false;
}

export function useRequestDraft(eventId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (description: string) =>
      unwrap(
        api.POST("/events/{event_id}/plan-drafts", {
          params: { path: { event_id: eventId } },
          body: { description },
        }),
      ),
    onSuccess: (draft) => queryClient.setQueryData(aiKeys.draft(draft.job_id), draft),
  });
}

export function isWaiting(draft: PlanDraft | undefined): boolean {
  return draft?.status === "queued" || draft?.status === "running";
}

export function usePlanDraft(eventId: string, jobId: string) {
  return useQuery({
    queryKey: aiKeys.draft(jobId),
    queryFn: () =>
      unwrap(
        api.GET("/events/{event_id}/plan-drafts/{job_id}", {
          params: { path: { event_id: eventId, job_id: jobId } },
        }),
      ),
    enabled: jobId !== "",
    refetchInterval: (query) => (isWaiting(query.state.data) ? WAITING_POLL : false),
  });
}

export function useApplyDraft(eventId: string, jobId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: ApplyDraft) =>
      unwrap(
        api.POST("/events/{event_id}/plan-drafts/{job_id}/apply", {
          params: { path: { event_id: eventId, job_id: jobId } },
          body,
        }),
      ),
    onSuccess: () => {
      // The event's key covers its functions and tasks.
      queryClient.invalidateQueries({ queryKey: eventKeys.event(eventId) });
      queryClient.invalidateQueries({ queryKey: taskKeys.mine });
      queryClient.invalidateQueries({ queryKey: dashboardKeys.all });
      queryClient.invalidateQueries({ queryKey: aiKeys.draft(jobId) });
    },
  });
}
