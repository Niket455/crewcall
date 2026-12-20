"use client";

import {
  CheckIcon,
  CircleIcon,
  PauseIcon,
  PencilIcon,
  PlayIcon,
  Trash2Icon,
  XIcon,
} from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { ConfirmButton } from "@/components/confirm-button";
import type { BoardContext } from "@/components/tasks/task-board";
import { PriorityBadge, RiskBadge, StatusBadge } from "@/components/tasks/task-badges";
import { TaskComments } from "@/components/tasks/task-comments";
import { TaskForm } from "@/components/tasks/task-form";
import { TaskHistory } from "@/components/tasks/task-history";
import { useChangeStatus } from "@/components/tasks/use-change-status";
import { useGoneTask } from "@/components/tasks/use-gone-task";
import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetTitle } from "@/components/ui/sheet";
import { errorText } from "@/lib/api/unwrap";
import { useIsDemo } from "@/lib/auth/auth-provider";
import { durationLabel, whenLabel } from "@/lib/event-time";
import {
  type Task,
  type TaskStatus,
  useCreateTask,
  useDeleteTask,
  useUpdateTask,
} from "@/lib/queries/tasks";
import { changedFields, type FunctionFilter, onlyEventDay, sameDetails } from "@/lib/task-board";
import { assignableMembers, canChangeStatus, canManageTasks } from "@/lib/task-permissions";
import { PRIORITY_LABEL, STATUS_LABEL, STATUS_ORDER } from "@/lib/task-words";

type Props = {
  ctx: BoardContext;
  tasks: Task[];
  /** A task id, "new", or null (closed). */
  taskId: string | null;
  defaultFunctionId: FunctionFilter;
  onCreated: (id: string) => void;
  onClose: () => void;
};

/** One task, opened from the board: full screen on phones, a side panel on bigger screens. */
export function TaskDrawer({ ctx, tasks, taskId, defaultFunctionId, onCreated, onClose }: Props) {
  const task = taskId && taskId !== "new" ? tasks.find((t) => t.id === taskId) : undefined;
  const gone = useGoneTask(taskId, task);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const title = taskId === "new" ? "New task" : (task?.title ?? gone?.title ?? "Task");

  return (
    <TaskSheet open={taskId !== null} title={title} onClose={onClose}>
      {taskId === "new" ? (
        <NewTask
          ctx={ctx}
          defaultFunctionId={
            defaultFunctionId === "all" || defaultFunctionId === "event" ? null : defaultFunctionId
          }
          onCreated={onCreated}
          onCancel={onClose}
        />
      ) : task ? (
        <TaskView
          key={task.id}
          ctx={ctx}
          task={task}
          onDeleting={() => setDeletingId(task.id)}
          onDeleted={onClose}
        />
      ) : (
        taskId !== null &&
        taskId !== deletingId && ( // our own delete: the drawer is about to close
          <p role="status" className="text-lg">
            {!gone
              ? "This task was deleted, or it isn't given to you."
              : canManageTasks(ctx.team)
                ? "Someone just deleted this task."
                : "This task just left your list. A planner gave it to someone else or deleted it."}
          </p>
        )
      )}
    </TaskSheet>
  );
}

/** The drawer itself: full screen on phones, a side panel on bigger screens, a big Close. */
export function TaskSheet({
  open,
  title,
  onClose,
  children,
}: {
  open: boolean;
  title: string;
  onClose: () => void;
  children: React.ReactNode;
}) {
  return (
    <Sheet open={open} onOpenChange={(next) => !next && onClose()}>
      <SheetContent
        side="right"
        showCloseButton={false}
        className="gap-0 overflow-y-auto data-[side=right]:w-full data-[side=right]:sm:max-w-xl"
      >
        <div className="sticky top-0 z-10 flex items-start justify-between gap-3 border-b bg-popover p-4">
          <SheetTitle className="pt-2 text-xl leading-snug font-semibold">{title}</SheetTitle>
          <Button variant="outline" onClick={onClose}>
            <XIcon aria-hidden />
            Close
          </Button>
        </div>
        <div className="flex flex-col gap-6 p-4 pb-10 text-base">{children}</div>
      </SheetContent>
    </Sheet>
  );
}

function NewTask({
  ctx,
  defaultFunctionId,
  onCreated,
  onCancel,
}: {
  ctx: BoardContext;
  defaultFunctionId: string | null;
  onCreated: (id: string) => void;
  onCancel: () => void;
}) {
  const create = useCreateTask(ctx.event.id);
  return (
    <TaskForm
      timeZone={ctx.event.timezone}
      functions={ctx.functions}
      people={assignableMembers(ctx.members)}
      defaultFunctionId={defaultFunctionId}
      onlyDay={onlyEventDay(ctx.event)}
      pending={create.isPending}
      error={create.isError ? errorText(create.error) : null}
      onSubmit={(values) =>
        create.mutate(values, {
          onSuccess: (task) => {
            toast.success(`“${task.title}” added`);
            onCreated(task.id); // stay in the drawer, now showing the new task
          },
        })
      }
      onCancel={onCancel}
    />
  );
}

function TaskView({
  ctx,
  task,
  onDeleting,
  onDeleted,
}: {
  ctx: BoardContext;
  task: Task;
  onDeleting: () => void;
  onDeleted: () => void;
}) {
  const { event, team, userId } = ctx;
  const planner = canManageTasks(team);
  const isDemo = useIsDemo();
  const update = useUpdateTask(event.id);
  const remove = useDeleteTask(event.id);
  // The task as it was when Edit was tapped, or null when not editing. The form keeps showing and
  // comparing with this copy: `task` itself changes whenever someone else saves.
  const [editing, setEditing] = useState<Task | null>(null);

  if (editing) {
    return (
      <>
        {!sameDetails(editing, task) && !update.isPending && !update.isSuccess && (
          <p
            role="status"
            className="rounded-lg bg-amber-100 p-3 text-amber-900 dark:bg-amber-950 dark:text-amber-200"
          >
            Someone else just changed this task. Saving only updates what you change here.
          </p>
        )}
        <TaskForm
          timeZone={event.timezone}
          functions={ctx.functions}
          people={assignableMembers(ctx.members)}
          task={editing}
          onlyDay={onlyEventDay(event)}
          pending={update.isPending}
          error={update.isError ? errorText(update.error) : null}
          onSubmit={(values) => {
            const changes = changedFields(editing, values, event.timezone);
            if (Object.keys(changes).length === 0) return setEditing(null);
            update.mutate(
              { id: task.id, ...changes },
              {
                onSuccess: () => {
                  toast.success("Task saved");
                  setEditing(null);
                },
              },
            );
          }}
          onCancel={() => {
            update.reset();
            setEditing(null);
          }}
        />
        {!isDemo && (
          <ConfirmButton
            variant="destructive"
            title={`Delete “${task.title}”?`}
            description="The task and its comments will be gone for everyone. This can't be undone."
            confirmLabel="Yes, delete"
            onConfirm={async () => {
              onDeleting();
              await remove.mutateAsync(task.id);
              toast(`“${task.title}” was deleted`);
              onDeleted();
            }}
          >
            <Trash2Icon aria-hidden />
            Delete task
          </ConfirmButton>
        )}
      </>
    );
  }

  return (
    <>
      <div className="flex flex-wrap gap-1.5">
        <StatusBadge status={task.status} />
        <RiskBadge risk={task.risk} />
        <PriorityBadge priority={task.priority} />
      </div>

      {canChangeStatus(team, task, userId) && <StatusPicker task={task} />}

      <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-2">
        <Detail label="Part of">{ctx.partName(task)}</Detail>
        <Detail label="Who">{ctx.personName(task.assignee_id)}</Detail>
        <Detail label="Due">
          {task.due_at ? whenLabel(task.due_at, event.timezone) : "No due time"}
        </Detail>
        <Detail label="Time needed">
          {task.est_minutes ? durationLabel(task.est_minutes) : "Not sure"}
        </Detail>
        <Detail label="How important">{PRIORITY_LABEL[task.priority]}</Detail>
      </dl>

      {task.description && (
        <div className="flex flex-col gap-1">
          <h3 className="text-lg font-semibold">Notes</h3>
          <p className="whitespace-pre-wrap">{task.description}</p>
        </div>
      )}

      {planner && (
        <Button
          variant="outline"
          size="lg"
          onClick={() => {
            update.reset();
            setEditing(task);
          }}
        >
          <PencilIcon aria-hidden />
          Edit task
        </Button>
      )}

      <TaskComments taskId={task.id} team={team} userId={userId} timeZone={event.timezone} />
      <TaskHistory taskId={task.id} timeZone={event.timezone} nameOf={ctx.nameOf} />
    </>
  );
}

const STATUS_ICON: Record<TaskStatus, typeof CircleIcon> = {
  todo: CircleIcon,
  in_progress: PlayIcon,
  blocked: PauseIcon,
  done: CheckIcon,
};

/** Four big buttons, the current one filled in. Stuck lives here, not on the card. */
export function StatusPicker({
  task,
}: {
  task: Pick<Task, "id" | "event_id" | "title" | "status">;
}) {
  const { change } = useChangeStatus();
  return (
    <div role="group" aria-labelledby={`status-${task.id}`} className="flex flex-col gap-2">
      <h3 id={`status-${task.id}`} className="text-lg font-semibold">
        Where is it now?
      </h3>
      <div className="grid grid-cols-2 gap-2">
        {STATUS_ORDER.map((s) => {
          const Icon = STATUS_ICON[s];
          const current = task.status === s;
          return (
            <Button
              key={s}
              size="lg"
              variant={current ? "default" : "outline"}
              aria-pressed={current}
              onClick={() => change(task, s)}
            >
              <Icon aria-hidden />
              {STATUS_LABEL[s]}
            </Button>
          );
        })}
      </div>
    </div>
  );
}

export function Detail({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <>
      <dt className="text-muted-foreground">{label}</dt>
      <dd>{children}</dd>
    </>
  );
}
