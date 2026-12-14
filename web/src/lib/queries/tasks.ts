/**
 * Tasks, their comments and their history. The board loads an event's tasks once
 * (GET /events/{id}/tasks, ~120 for a big wedding) and filters in the browser, so switching
 * filters is instant and every screen shares one cached list.
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, type Schemas } from "@/lib/api/client";
import { unwrap } from "@/lib/api/unwrap";

export type Task = Schemas["TaskOut"];
export type TaskInput = Schemas["TaskCreate"];
export type TaskChanges = Schemas["TaskUpdate"];
export type TaskStatus = Schemas["TaskStatus"];
export type TaskPriority = Schemas["TaskPriority"];
export type TaskComment = Schemas["CommentOut"];
export type ActivityEntry = Schemas["ActivityOut"];

export const taskKeys = {
  // Under ["events", id] on purpose: invalidating an event (e.g. a new timezone) refreshes its tasks.
  eventTasks: (eventId: string) => ["events", eventId, "tasks"] as const,
  mine: ["tasks", "mine"] as const,
  comments: (taskId: string) => ["tasks", taskId, "comments"] as const,
  activity: (taskId: string) => ["tasks", taskId, "activity"] as const,
};

// --- reads --------------------------------------------------------------------------------------

export function useEventTasks(eventId: string) {
  return useQuery({
    queryKey: taskKeys.eventTasks(eventId),
    queryFn: () =>
      unwrap(api.GET("/events/{event_id}/tasks", { params: { path: { event_id: eventId } } })),
  });
}

export function useComments(taskId: string) {
  return useQuery({
    queryKey: taskKeys.comments(taskId),
    queryFn: () =>
      unwrap(api.GET("/tasks/{task_id}/comments", { params: { path: { task_id: taskId } } })),
  });
}

export function useTaskActivity(taskId: string, enabled = true) {
  return useQuery({
    queryKey: taskKeys.activity(taskId),
    queryFn: () =>
      unwrap(api.GET("/tasks/{task_id}/activity", { params: { path: { task_id: taskId } } })),
    enabled,
  });
}

// --- writes -------------------------------------------------------------------------------------

/** Put a task the API returned into the event's cached list (no refetch of all ~120 tasks). */
function useStoreTask(eventId: string) {
  const queryClient = useQueryClient();
  return (task: Task) => {
    queryClient.setQueryData<Task[]>(taskKeys.eventTasks(eventId), (list) =>
      list?.some((t) => t.id === task.id)
        ? list.map((t) => (t.id === task.id ? task : t))
        : [...(list ?? []), task],
    );
    queryClient.invalidateQueries({ queryKey: taskKeys.activity(task.id) });
    queryClient.invalidateQueries({ queryKey: taskKeys.mine });
  };
}

export function useCreateTask(eventId: string) {
  const store = useStoreTask(eventId);
  return useMutation({
    mutationFn: (body: TaskInput) =>
      unwrap(api.POST("/events/{event_id}/tasks", { params: { path: { event_id: eventId } }, body })),
    onSuccess: store,
  });
}

export function useUpdateTask(eventId: string) {
  const store = useStoreTask(eventId);
  return useMutation({
    mutationFn: ({ id, ...body }: TaskChanges & { id: string }) =>
      unwrap(api.PATCH("/tasks/{task_id}", { params: { path: { task_id: id } }, body })),
    onSuccess: store,
  });
}

/**
 * Status changes show at once (optimistic) and roll back if the API says no. Helpers tap
 * these on a phone at a busy venue: waiting for the network on every tap would feel broken.
 */
export function useSetTaskStatus(eventId: string) {
  const queryClient = useQueryClient();
  const store = useStoreTask(eventId);
  const key = taskKeys.eventTasks(eventId);
  return useMutation({
    mutationFn: ({ id, status }: { id: string; status: TaskStatus }) =>
      unwrap(api.PATCH("/tasks/{task_id}", { params: { path: { task_id: id } }, body: { status } })),
    onMutate: async ({ id, status }) => {
      await queryClient.cancelQueries({ queryKey: key });
      const before = queryClient.getQueryData<Task[]>(key);
      queryClient.setQueryData<Task[]>(key, (list) =>
        list?.map((t) =>
          // A done task is never late or at risk; other changes wait for the API's answer.
          t.id === id ? { ...t, status, risk: status === "done" ? null : t.risk } : t,
        ),
      );
      return { before };
    },
    onError: (_error, _vars, context) => {
      if (context?.before) queryClient.setQueryData(key, context.before);
    },
    onSuccess: store, // the API's copy has the fresh risk
  });
}

export function useDeleteTask(eventId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) =>
      unwrap(api.DELETE("/tasks/{task_id}", { params: { path: { task_id: id } } })),
    onSuccess: (_data, id) => {
      queryClient.setQueryData<Task[]>(taskKeys.eventTasks(eventId), (list) =>
        list?.filter((t) => t.id !== id),
      );
      queryClient.removeQueries({ queryKey: ["tasks", id] });
      queryClient.invalidateQueries({ queryKey: taskKeys.mine });
    },
  });
}

export function useAddComment(taskId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: string) =>
      unwrap(
        api.POST("/tasks/{task_id}/comments", {
          params: { path: { task_id: taskId } },
          body: { body },
        }),
      ),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: taskKeys.comments(taskId) });
      queryClient.invalidateQueries({ queryKey: taskKeys.activity(taskId) });
    },
  });
}

export function useEditComment(taskId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, body }: { id: string; body: string }) =>
      unwrap(
        api.PATCH("/comments/{comment_id}", {
          params: { path: { comment_id: id } },
          body: { body },
        }),
      ),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: taskKeys.comments(taskId) }),
  });
}

export function useDeleteComment(taskId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) =>
      unwrap(api.DELETE("/comments/{comment_id}", { params: { path: { comment_id: id } } })),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: taskKeys.comments(taskId) }),
  });
}
