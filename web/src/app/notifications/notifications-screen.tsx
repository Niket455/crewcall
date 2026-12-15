"use client";

import { BellIcon, CalendarClockIcon, CheckCheckIcon, LayersIcon } from "lucide-react";
import Link from "next/link";

import { PageShell } from "@/components/page-shell";
import { FullPageLoading } from "@/components/page-states";
import { Meta } from "@/components/tasks/task-card";
import { Button } from "@/components/ui/button";
import { blockingError, errorText } from "@/lib/api/unwrap";
import { dueText, KIND_LABEL, notificationHref } from "@/lib/notification-words";
import {
  type AppNotification,
  type NotificationKind,
  useMarkAllRead,
  useMarkRead,
  useNotifications,
} from "@/lib/queries/notifications";

export function NotificationsScreen() {
  return (
    <PageShell>
      <Notifications />
    </PageShell>
  );
}

/** Same colours as the board's badges; always with a word. */
const KIND_STYLE: Record<NotificationKind, string> = {
  overdue: "bg-red-100 text-red-900 dark:bg-red-950 dark:text-red-200",
  due_2h: "bg-amber-100 text-amber-900 dark:bg-amber-950 dark:text-amber-200",
  due_24h: "bg-sky-100 text-sky-900 dark:bg-sky-950 dark:text-sky-200",
};

/** Newest first. Tapping one marks it read and opens the task. */
export function Notifications() {
  const list = useNotifications();
  const markAll = useMarkAllRead();

  const error = blockingError(list);
  if (error) return <p role="alert">{errorText(error)}</p>;
  if (!list.data) return <FullPageLoading />;

  const unread = list.data.filter((n) => n.read_at === null).length;

  return (
    <>
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-3xl font-semibold">Alerts</h1>
          <p className="text-muted-foreground">
            {unread === 0 ? "You're all caught up." : `${unread} new`}
          </p>
        </div>
        {unread > 0 && (
          <Button variant="outline" size="lg" onClick={() => markAll.mutate()}>
            <CheckCheckIcon aria-hidden />
            Mark all as read
          </Button>
        )}
      </div>

      {list.data.length === 0 ? (
        <div className="flex flex-col items-center gap-3 rounded-2xl bg-card p-8 text-center ring-1 ring-foreground/10">
          <BellIcon className="size-10 text-muted-foreground" aria-hidden />
          <p className="text-lg font-semibold">No alerts yet</p>
          <p className="text-muted-foreground">
            You&apos;ll get one a day before a task is due, 2 hours before, and if it&apos;s late.
          </p>
        </div>
      ) : (
        <ul className="flex flex-col gap-3">
          {list.data.map((n) => (
            <li key={n.id}>
              <NotificationRow notification={n} />
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

function NotificationRow({ notification: n }: { notification: AppNotification }) {
  const markRead = useMarkRead();
  const isNew = n.read_at === null;
  return (
    <Link
      href={notificationHref(n)}
      onClick={() => isNew && markRead.mutate(n.id)}
      className={`flex flex-col gap-2 rounded-2xl p-4 ring-1 transition-colors hover:bg-muted focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none ${
        isNew ? "bg-card ring-foreground/25" : "bg-muted/40 ring-foreground/10"
      }`}
    >
      <div className="flex flex-wrap items-center gap-2">
        <span
          className={`inline-flex h-7 shrink-0 items-center rounded-full px-2.5 text-sm font-medium ${KIND_STYLE[n.kind]}`}
        >
          {KIND_LABEL[n.kind]}
        </span>
        {isNew && (
          <span className="inline-flex h-7 items-center rounded-full bg-primary px-2.5 text-sm font-medium text-primary-foreground">
            New
          </span>
        )}
        <span className={`text-lg leading-snug ${isNew ? "font-semibold" : ""}`}>
          {n.task_title}
        </span>
      </div>
      <dl className="flex flex-col gap-1 text-muted-foreground">
        <Meta icon={LayersIcon} label="Event">
          {n.event_name}
        </Meta>
        <Meta icon={CalendarClockIcon} label="Due">
          {dueText(n)}
        </Meta>
      </dl>
    </Link>
  );
}
