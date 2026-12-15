/** The bell: my reminders (due in a day, due soon, late). Made by the scan every minute. */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, type Schemas } from "@/lib/api/client";
import { unwrap } from "@/lib/api/unwrap";
import { usePollInterval } from "@/lib/live/status";

export type AppNotification = Schemas["NotificationOut"];
export type NotificationKind = Schemas["NotificationKind"];

export const notificationKeys = {
  all: ["notifications"] as const,
  list: ["notifications", "list"] as const,
  unread: ["notifications", "unread"] as const,
};

/** The number on the bell. */
export function useUnreadCount(enabled = true) {
  return useQuery({
    queryKey: notificationKeys.unread,
    queryFn: () => unwrap(api.GET("/notifications/unread-count")),
    select: (data) => data.unread,
    refetchInterval: usePollInterval(),
    enabled,
  });
}

export function useNotifications() {
  return useQuery({
    queryKey: notificationKeys.list,
    queryFn: () => unwrap(api.GET("/notifications")),
    refetchInterval: usePollInterval(),
  });
}

/** Mark one read. Shows at once; the bell's number drops by one. */
export function useMarkRead() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) =>
      unwrap(
        api.POST("/notifications/{notification_id}/read", {
          params: { path: { notification_id: id } },
        }),
      ),
    onMutate: (id) => {
      const list = queryClient.getQueryData<AppNotification[]>(notificationKeys.list);
      const wasUnread = list?.some((n) => n.id === id && n.read_at === null) ?? true;
      const now = new Date().toISOString();
      queryClient.setQueryData<AppNotification[]>(notificationKeys.list, (old) =>
        old?.map((n) => (n.id === id ? { ...n, read_at: n.read_at ?? now } : n)),
      );
      if (wasUnread) {
        queryClient.setQueryData<{ unread: number }>(notificationKeys.unread, (old) =>
          old ? { unread: Math.max(0, old.unread - 1) } : old,
        );
      }
    },
    onSettled: () => queryClient.invalidateQueries({ queryKey: notificationKeys.all }),
  });
}

export function useMarkAllRead() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => unwrap(api.POST("/notifications/read-all")),
    onMutate: () => {
      const now = new Date().toISOString();
      queryClient.setQueryData<AppNotification[]>(notificationKeys.list, (old) =>
        old?.map((n) => ({ ...n, read_at: n.read_at ?? now })),
      );
      queryClient.setQueryData(notificationKeys.unread, { unread: 0 });
    },
    onSettled: () => queryClient.invalidateQueries({ queryKey: notificationKeys.all }),
  });
}
