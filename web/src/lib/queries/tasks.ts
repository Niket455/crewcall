/**
 * Tasks, their comments and their history. The board loads an event's tasks once
 * (GET /events/{id}/tasks, ~120 for a big wedding) and filters in the browser, so switching
 * filters is instant and every screen shares one cached list.
 */
import {
  type InfiniteData,
  useInfiniteQuery,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";

import { api, type Schemas } from "@/lib/api/client";
import { unwrap } from "@/lib/api/unwrap";
import { usePollInterval } from "@/lib/live/status";
import { nextBefore } from "@/lib/paging";
import { dashboardKeys } from "@/lib/queries/dashboard";

export type Task = Schemas["TaskOut"];
/** A task in My Tasks: also says which event, team and function it belongs to. */
export type MyTask = Schemas["MyTaskOut"];
export type TaskInput = Schemas["TaskCreate"];
export type TaskChanges = Schemas["TaskUpdate"];
export type TaskStatus = Schemas["TaskStatus"];
export type TaskPriority = Schemas["TaskPriority"];
export type TaskComment = Schemas["CommentOut"];
export type ActivityEntry = Schemas["ActivityOut"];

export const taskKeys = {
  // Under ["events", id] on purpose: invalidating an event (e.g. a new timezone) refreshes its tasks.
  eventTasks: (eventId: string) => ["events", eventId, "tasks"] as const,
  /** Both halves of My Tasks: invalidate this to refresh them together. */
  mine: ["tasks", "mine"] as const,
  mineOpen: ["tasks", "mine", "open"] as const,
  mineDone: ["tasks", "mine", "done"] as const,
  comments: (taskId: string) => ["tasks", taskId, "comments"] as const,
  activity: (taskId: string) => ["tasks", taskId, "activity"] as const,
};

// --- reads --------------------------------------------------------------------------------------

export function useEventTasks(eventId: string) {
  return useQuery({
    queryKey: taskKeys.eventTasks(eventId),
    queryFn: () =>
      unwrap(api.GET("/events/{event_id}/tasks", { params: { path: { event_id: eventId } } })),
    refetchInterval: usePollInterval(),
  });
}

export const MY_DONE_PAGE = 50;
export const COMMENTS_PAGE = 50;

/** Everything given to me that isn't done yet, across teams (all of it: it's the work in hand). */
export function useMyTasks(enabled = true) {
  return useQuery({
    queryKey: taskKeys.mineOpen,
    queryFn: () => unwrap(api.GET("/tasks/mine")),
    refetchInterval: usePollInterval(),
    enabled,
  });
}

/**
 * My done tasks, most recently finished first, a page at a time ("Show more"). The first page
 * loads with the screen, not when Done is opened: a task marked Done then still sits in a loaded
 * list, so Undo can put it back at once.
 */
export function useMyDoneTasks(enabled = true) {
  return useInfiniteQuery({
    queryKey: taskKeys.mineDone,
    queryFn: ({ pageParam }) =>
      unwrap(
        api.GET("/tasks/mine", {
          params: {
            query: { done: true, limit: MY_DONE_PAGE, ...(pageParam && { before: pageParam }) },
          },
        }),
      ),
    initialPageParam: null as string | null,
    getNextPageParam: (last) => nextBefore(last, MY_DONE_PAGE, (t) => t.completed_at),
    refetchInterval: usePollInterval(),
    enabled,
  });
}

/**
 * A task's comments, the newest page first; "Show earlier comments" loads the page before.
 * Each page is oldest first, so `olderPagesFirst(data.pages)` reads as one conversation.
 */
export function useComments(taskId: string) {
  return useInfiniteQuery({
    queryKey: taskKeys.comments(taskId),
    queryFn: ({ pageParam }) =>
      unwrap(
        api.GET("/tasks/{task_id}/comments", {
          params: {
            path: { task_id: taskId },
            query: { limit: COMMENTS_PAGE, ...(pageParam && { before: pageParam }) },
          },
        }),
      ),
    initialPageParam: null as string | null,
    // A page is oldest first, so its first comment is the oldest one loaded.
    getNextPageParam: (page) => nextBefore(page, COMMENTS_PAGE, (c) => c.created_at, "first"),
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

type QueryClient = ReturnType<typeof useQueryClient>;

/**
 * Change one task in every cached list that holds it: its event's board and both halves of My
 * Tasks. My Tasks rows keep their extra fields (event name, team, ...); only the task's own
 * fields change. A task that becomes done stays in the open list (and vice versa) until the next
 * refetch moves it; `mergeMyTasks` shows each task once, in the group its status says.
 */
function patchTask(
  queryClient: QueryClient,
  eventId: string,
  id: string,
  change: (task: Task) => Partial<Task>,
) {
  queryClient.setQueryData<Task[]>(taskKeys.eventTasks(eventId), (list) =>
    list?.map((t) => (t.id === id ? { ...t, ...change(t) } : t)),
  );
  const update = (t: MyTask) => (t.id === id ? { ...t, ...change(t) } : t);
  queryClient.setQueryData<MyTask[]>(taskKeys.mineOpen, (list) => list?.map(update));
  queryClient.setQueryData<InfiniteData<MyTask[]>>(
    taskKeys.mineDone,
    (data) => data && { ...data, pages: data.pages.map((page) => page.map(update)) },
  );
}

/** Put a task the API returned into the cached lists (no refetch of all ~120 tasks). */
function useStoreTask(eventId: string) {
  const queryClient = useQueryClient();
  return (task: Task) => {
    const key = taskKeys.eventTasks(eventId);
    const known = queryClient.getQueryData<Task[]>(key)?.some((t) => t.id === task.id);
    if (known) patchTask(queryClient, eventId, task.id, () => task);
    else queryClient.setQueryData<Task[]>(key, (list) => (list ? [...list, task] : list));
    queryClient.invalidateQueries({ queryKey: taskKeys.activity(task.id) });
    // Who it's given to or which function it's in may have changed: My Tasks refetches.
    queryClient.invalidateQueries({ queryKey: taskKeys.mine });
    queryClient.invalidateQueries({ queryKey: dashboardKeys.all });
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
export function useSetTaskStatus() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, status }: { id: string; eventId: string; status: TaskStatus }) =>
      unwrap(api.PATCH("/tasks/{task_id}", { params: { path: { task_id: id } }, body: { status } })),
    onMutate: async ({ id, eventId, status }) => {
      const keys = [taskKeys.eventTasks(eventId), taskKeys.mineOpen, taskKeys.mineDone];
      await Promise.all(keys.map((queryKey) => queryClient.cancelQueries({ queryKey })));
      const before = keys.map((key) => [key, queryClient.getQueryData(key)] as const);
      // A done task is never late or at risk; other changes wait for the API's answer.
      patchTask(queryClient, eventId, id, (t) => ({
        status,
        risk: status === "done" ? null : t.risk,
      }));
      return { before };
    },
    onError: (_error, _vars, context) => {
      for (const [key, data] of context?.before ?? []) queryClient.setQueryData(key, data);
    },
    onSuccess: (task) => {
      // The API's copy has the fresh risk and completed_at.
      patchTask(queryClient, task.event_id, task.id, () => task);
      queryClient.invalidateQueries({ queryKey: taskKeys.activity(task.id) });
      queryClient.invalidateQueries({ queryKey: dashboardKeys.all });
    },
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
      queryClient.invalidateQueries({ queryKey: dashboardKeys.all });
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
