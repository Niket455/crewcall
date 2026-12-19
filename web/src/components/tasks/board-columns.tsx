"use client";

import {
  type Announcements,
  DndContext,
  type DragEndEvent,
  DragOverlay,
  type DragStartEvent,
  MouseSensor,
  TouchSensor,
  useDraggable,
  useDroppable,
  useSensor,
  useSensors,
} from "@dnd-kit/core";
import { useState } from "react";

import type { Task, TaskStatus } from "@/lib/queries/tasks";
import { dropStatus } from "@/lib/task-board";
import { STATUS_LABEL, STATUS_ORDER } from "@/lib/task-words";

type Props = {
  groups: Record<TaskStatus, Task[]>;
  /** The card for a task (the same TaskCard the phone list uses). */
  card: (task: Task) => React.ReactNode;
  /** Whether this person may move this task (planners: any; members: their own). */
  canMove: (task: Task) => boolean;
  /** Same as the card buttons: optimistic, with an Undo toast. */
  onMove: (task: Task, to: TaskStatus) => void;
};

/**
 * The wide board (>= 1024 px): four status columns, and cards can be dragged between them.
 * Dragging is a shortcut, never the only way: every card keeps its next-step button and the
 * drawer has all four statuses, which also serve keyboard and screen-reader users. So only the
 * mouse (move 8 px to start, so clicks still click) and touch (hold 250 ms, so a swipe still
 * scrolls) can drag; there is no keyboard dragging to add tab stops to every card.
 */
export function BoardColumns({ groups, card, canMove, onMove }: Props) {
  const sensors = useSensors(
    useSensor(MouseSensor, { activationConstraint: { distance: 8 } }),
    useSensor(TouchSensor, { activationConstraint: { delay: 250, tolerance: 5 } }),
  );
  const [dragging, setDragging] = useState<Task | null>(null);
  const byId = (id: string | number) =>
    STATUS_ORDER.flatMap((s) => groups[s]).find((t) => t.id === id);

  function onDragStart({ active }: DragStartEvent) {
    setDragging(byId(active.id) ?? null);
  }

  function onDragEnd({ active, over }: DragEndEvent) {
    setDragging(null);
    const task = byId(active.id);
    const to = task && dropStatus(task, over?.id);
    if (task && to) onMove(task, to);
  }

  return (
    <DndContext
      sensors={sensors}
      onDragStart={onDragStart}
      onDragEnd={onDragEnd}
      onDragCancel={() => setDragging(null)}
      accessibility={{ announcements: announcements(byId) }}
      // Columns run the board's full height, so the target is always beside the card and
      // nothing needs scrolling. With auto-scroll on, a tall card near the bottom of the screen
      // scrolled the page by itself and the dragged copy drifted below the pointer.
      autoScroll={false}
    >
      <div className="grid grid-cols-4 items-stretch gap-3">
        {STATUS_ORDER.map((s) => (
          <Column key={s} status={s} count={groups[s].length}>
            {groups[s].map((t) =>
              canMove(t) ? (
                <Draggable key={t.id} task={t}>
                  {card(t)}
                </Draggable>
              ) : (
                <div key={t.id}>{card(t)}</div>
              ),
            )}
          </Column>
        ))}
      </div>
      {/* The card under the pointer while dragging; the original stays faded in its column.
          bg-card: the card's own hover style is see-through, and the pointer is always on it. */}
      <DragOverlay dropAnimation={null}>
        {dragging && (
          <div className="rotate-1 cursor-grabbing rounded-2xl bg-card shadow-xl">
            {card(dragging)}
          </div>
        )}
      </DragOverlay>
    </DndContext>
  );
}

function Column({
  status,
  count,
  children,
}: {
  status: TaskStatus;
  count: number;
  children: React.ReactNode;
}) {
  const { setNodeRef, isOver } = useDroppable({ id: status });
  return (
    <section
      ref={setNodeRef}
      aria-label={STATUS_LABEL[status]}
      className={`flex min-h-40 flex-col gap-3 rounded-2xl p-1 transition-colors ${
        isOver ? "bg-primary/10 ring-2 ring-primary/40" : ""
      }`}
    >
      <h2 className="flex items-center justify-between rounded-xl bg-muted px-3 py-2 text-lg font-semibold">
        {STATUS_LABEL[status]}
        <span className="text-base font-normal text-muted-foreground">{count}</span>
      </h2>
      {children}
    </section>
  );
}

function Draggable({ task, children }: { task: Task; children: React.ReactNode }) {
  // `attributes` (role="button", tabIndex) are left off on purpose: the card is not a keyboard
  // drag handle (see BoardColumns). `listeners` holds only the mouse and touch starters.
  const { setNodeRef, listeners, isDragging } = useDraggable({ id: task.id });
  return (
    <div
      ref={setNodeRef}
      {...listeners}
      className={`cursor-grab touch-manipulation ${isDragging ? "opacity-40" : ""}`}
    >
      {children}
    </div>
  );
}

/** What a screen reader hears while someone drags (plain words, not ids). */
function announcements(byId: (id: string | number) => Task | undefined): Announcements {
  const title = (id: string | number) => `“${byId(id)?.title ?? "Task"}”`;
  const column = (id: string | number | undefined) =>
    STATUS_ORDER.find((s) => s === id) ? STATUS_LABEL[id as TaskStatus] : undefined;
  return {
    onDragStart: ({ active }) => `Picked up ${title(active.id)}.`,
    onDragOver: ({ active, over }) =>
      column(over?.id) ? `${title(active.id)} is over ${column(over?.id)}.` : undefined,
    onDragEnd: ({ active, over }) =>
      column(over?.id) ? `${title(active.id)} dropped on ${column(over?.id)}.` : "Not moved.",
    onDragCancel: ({ active }) => `${title(active.id)} not moved.`,
  };
}
