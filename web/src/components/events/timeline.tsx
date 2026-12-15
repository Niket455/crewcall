"use client";

import { ClockIcon, MapPinIcon, PencilIcon, PlusIcon, Trash2Icon } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { ConfirmButton } from "@/components/confirm-button";
import { FunctionForm } from "@/components/events/function-form";
import { Panel } from "@/components/page-shell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { errorText } from "@/lib/api/unwrap";
import {
  dayLabel,
  eventDays,
  formatTime,
  groupByDay,
  localDate,
  localTime,
  todayIn,
  type ISODate,
} from "@/lib/event-time";
import {
  type EventFunction,
  type EventItem,
  type FunctionInput,
  useCreateFunction,
  useDeleteFunction,
  useUpdateFunction,
} from "@/lib/queries/events";
import { onlyChanged } from "@/lib/only-changed";

type Props = { event: EventItem; functions: EventFunction[]; canEdit: boolean };

/** The event day by day. Only one form is open at a time: "new:<day>" or "edit:<id>". */
export function Timeline({ event, functions, canEdit }: Props) {
  const [open, setOpen] = useState<string | null>(null);
  const days = eventDays(event.starts_on, event.ends_on);
  // While someone edits a function, the list keeps the copy they opened. If another planner moves
  // it to a different day or deletes it, the form stays put with everything typed in it.
  const [original, setOriginal] = useState<EventFunction | null>(null);
  const editing = original && open === `edit:${original.id}` ? original : null;
  const { byDay, other } = groupByDay(keepEditing(functions, editing), days, event.timezone);
  const onEdit = (fn: EventFunction) => {
    setOriginal(fn);
    setOpen(`edit:${fn.id}`);
  };
  const today = todayIn(event.timezone);

  return (
    <div className="flex flex-col gap-8">
      {days.map((day, i) => (
        <DaySection
          key={day}
          title={dayLabel(day)}
          subtitle={`Day ${i + 1}`}
          isToday={day === today}
        >
          <FunctionList
            event={event}
            days={days}
            items={byDay.get(day) ?? []}
            canEdit={canEdit}
            open={open}
            setOpen={setOpen}
            onEdit={onEdit}
            emptyText={canEdit ? "Nothing planned yet." : "Nothing planned on this day."}
          />
          {canEdit && (
            <AddFunction event={event} days={days} day={day} open={open} setOpen={setOpen} />
          )}
        </DaySection>
      ))}
      {other.length > 0 && (
        <DaySection title="Other dates" subtitle="Outside the event's days">
          <FunctionList
            event={event}
            days={days}
            items={other}
            canEdit={canEdit}
            open={open}
            setOpen={setOpen}
            onEdit={onEdit}
            showDate
          />
        </DaySection>
      )}
    </div>
  );
}

function keepEditing(functions: EventFunction[], editing: EventFunction | null): EventFunction[] {
  if (!editing) return functions;
  return functions.some((fn) => fn.id === editing.id)
    ? functions.map((fn) => (fn.id === editing.id ? editing : fn))
    : [...functions, editing];
}

/** What the form shows for a function, in the shape it submits. */
function formValues(fn: EventFunction, timeZone: string): FunctionInput {
  return {
    name: fn.name,
    venue: fn.venue,
    start_at: `${localDate(fn.start_at, timeZone)}T${localTime(fn.start_at, timeZone)}`,
    end_at: `${localDate(fn.end_at, timeZone)}T${localTime(fn.end_at, timeZone)}`,
  };
}

function DaySection({
  title,
  subtitle,
  isToday = false,
  children,
}: {
  title: string;
  subtitle: string;
  isToday?: boolean;
  children: React.ReactNode;
}) {
  return (
    <section className="flex flex-col gap-3" aria-label={title}>
      <div className="flex items-baseline gap-3 border-b pb-2">
        <h2 className="text-xl font-semibold">{title}</h2>
        <span className="text-muted-foreground">{subtitle}</span>
        {isToday && <Badge className="h-7 px-3 text-sm">Today</Badge>}
      </div>
      {children}
    </section>
  );
}

type ListProps = {
  event: EventItem;
  days: ISODate[];
  items: EventFunction[];
  canEdit: boolean;
  open: string | null;
  setOpen: (key: string | null) => void;
  onEdit: (fn: EventFunction) => void;
  emptyText?: string;
  showDate?: boolean;
};

function FunctionList({
  event,
  days,
  items,
  canEdit,
  open,
  setOpen,
  onEdit,
  emptyText,
  showDate,
}: ListProps) {
  const update = useUpdateFunction(event.id);
  const remove = useDeleteFunction(event.id);

  if (items.length === 0 && emptyText) {
    return <p className="text-muted-foreground">{emptyText}</p>;
  }

  return (
    <div className="flex flex-col gap-3">
      {items.map((fn) => {
        if (open === `edit:${fn.id}`) {
          return (
            <Panel key={fn.id}>
              <FunctionForm
                days={days}
                timeZone={event.timezone}
                fn={fn}
                pending={update.isPending}
                error={update.isError ? errorText(update.error) : null}
                onCancel={() => setOpen(null)}
                onSubmit={(values) => {
                  const changes = onlyChanged(formValues(fn, event.timezone), values);
                  if (Object.keys(changes).length === 0) return setOpen(null);
                  update.mutate(
                    { id: fn.id, ...changes },
                    {
                      onSuccess: () => {
                        setOpen(null);
                        toast.success(`${values.name} saved`);
                      },
                    },
                  );
                }}
              />
            </Panel>
          );
        }
        return (
          <FunctionCard
            key={fn.id}
            fn={fn}
            timeZone={event.timezone}
            showDate={showDate}
            actions={
              canEdit && (
                <div className="flex flex-wrap gap-2">
                  <Button
                    variant="outline"
                    onClick={() => {
                      update.reset();
                      onEdit(fn);
                    }}
                  >
                    <PencilIcon aria-hidden />
                    Edit
                  </Button>
                  <ConfirmButton
                    variant="ghost"
                    title={`Delete ${fn.name}?`}
                    description="Its tasks stay in the event."
                    confirmLabel="Yes, delete"
                    onConfirm={() =>
                      remove.mutateAsync(fn.id).then(() => toast(`${fn.name} was deleted`))
                    }
                  >
                    <Trash2Icon aria-hidden />
                    Delete
                  </ConfirmButton>
                </div>
              )
            }
          />
        );
      })}
    </div>
  );
}

function FunctionCard({
  fn,
  timeZone,
  showDate,
  actions,
}: {
  fn: EventFunction;
  timeZone: string;
  showDate?: boolean;
  actions: React.ReactNode;
}) {
  const startDay = localDate(fn.start_at, timeZone);
  const endsNextDay = localDate(fn.end_at, timeZone) !== startDay;
  return (
    <Panel className="flex flex-col gap-3">
      <div className="flex flex-col gap-1">
        <p className="text-xl font-semibold">{fn.name}</p>
        <p className="flex items-center gap-2 text-lg">
          <ClockIcon className="size-5 shrink-0 text-muted-foreground" aria-hidden />
          {showDate && `${dayLabel(startDay)}, `}
          {formatTime(fn.start_at, timeZone)} – {formatTime(fn.end_at, timeZone)}
          {endsNextDay && <span className="text-muted-foreground">(next day)</span>}
        </p>
        {fn.venue && (
          <p className="flex items-center gap-2 text-muted-foreground">
            <MapPinIcon className="size-5 shrink-0" aria-hidden />
            {fn.venue}
          </p>
        )}
      </div>
      {actions}
    </Panel>
  );
}

function AddFunction({
  event,
  days,
  day,
  open,
  setOpen,
}: {
  event: EventItem;
  days: ISODate[];
  day: ISODate;
  open: string | null;
  setOpen: (key: string | null) => void;
}) {
  const create = useCreateFunction(event.id);
  if (open !== `new:${day}`) {
    return (
      <Button
        variant="outline"
        className="self-start"
        onClick={() => {
          create.reset();
          setOpen(`new:${day}`);
        }}
      >
        <PlusIcon aria-hidden />
        Add to {dayLabel(day)}
      </Button>
    );
  }
  return (
    <Panel>
      <FunctionForm
        days={days}
        timeZone={event.timezone}
        day={day}
        pending={create.isPending}
        error={create.isError ? errorText(create.error) : null}
        onCancel={() => setOpen(null)}
        onSubmit={(values) =>
          create.mutate(values, {
            onSuccess: () => {
              setOpen(null);
              toast.success(`${values.name} added`);
            },
          })
        }
      />
    </Panel>
  );
}
