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
  todayIn,
  type ISODate,
} from "@/lib/event-time";
import {
  type EventFunction,
  type EventItem,
  useCreateFunction,
  useDeleteFunction,
  useUpdateFunction,
} from "@/lib/queries/events";

type Props = { event: EventItem; functions: EventFunction[]; canEdit: boolean };

/** The event day by day. Only one form is open at a time: "new:<day>" or "edit:<id>". */
export function Timeline({ event, functions, canEdit }: Props) {
  const [open, setOpen] = useState<string | null>(null);
  const days = eventDays(event.starts_on, event.ends_on);
  const { byDay, other } = groupByDay(functions, days, event.timezone);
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
            showDate
          />
        </DaySection>
      )}
    </div>
  );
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
  emptyText?: string;
  showDate?: boolean;
};

function FunctionList({ event, days, items, canEdit, open, setOpen, emptyText, showDate }: ListProps) {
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
                onSubmit={(values) =>
                  update.mutate(
                    { id: fn.id, ...values },
                    {
                      onSuccess: () => {
                        setOpen(null);
                        toast.success(`${values.name} saved`);
                      },
                    },
                  )
                }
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
                      setOpen(`edit:${fn.id}`);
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
