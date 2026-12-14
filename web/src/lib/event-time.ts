/**
 * Dates and times for events. One rule, same as the API: show every time in the EVENT's
 * timezone (the venue's), never the viewer's. A planner in Dubai and a helper in Jaipur must
 * both see "Sangeet 6:00 pm" for a Jaipur wedding.
 *
 * - The API sends instants as UTC ISO strings ("2027-02-14T12:30:00Z").
 * - Calendar dates (event starts_on / ends_on, timeline days) are plain "YYYY-MM-DD" strings,
 *   never Date objects: a Date is an instant, and converting it back to a day depends on the
 *   viewer's timezone (the classic off-by-one-day bug).
 * - Forms send local times without an offset ("2027-02-14T18:00"); the API reads them in the
 *   event's timezone.
 */

export type ISODate = string; // "2027-02-13"

const LOCALE = "en-IN";

/** Year/month/day/hour/minute of a UTC instant, as seen in `timeZone`. */
function partsIn(instant: string, timeZone: string) {
  const formatter = new Intl.DateTimeFormat("en-CA", {
    timeZone,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  });
  const p = Object.fromEntries(
    formatter.formatToParts(new Date(instant)).map((part) => [part.type, part.value]),
  );
  return { date: `${p.year}-${p.month}-${p.day}`, time: `${p.hour}:${p.minute}` };
}

/** The calendar day an instant falls on, at the venue. */
export function localDate(instant: string, timeZone: string): ISODate {
  return partsIn(instant, timeZone).date;
}

/** "16:00": the venue's clock time, in the format <input type="time"> uses. */
export function localTime(instant: string, timeZone: string): string {
  return partsIn(instant, timeZone).time;
}

/** Today's date at the venue. */
export function todayIn(timeZone: string, now: Date = new Date()): ISODate {
  return localDate(now.toISOString(), timeZone);
}

/** "4:00 pm" at the venue. */
export function formatTime(instant: string, timeZone: string): string {
  return new Intl.DateTimeFormat(LOCALE, {
    timeZone,
    hour: "numeric",
    minute: "2-digit",
    hour12: true,
  })
    .format(new Date(instant))
    .replace(/\s+/g, " ") // ICU may use a narrow no-break space before "pm"
    .toLowerCase();
}

// Calendar dates are handled as UTC noon: far from midnight, so no timezone can shift the day.
function dateAtNoon(date: ISODate): Date {
  return new Date(`${date}T12:00:00Z`);
}

function formatDate(date: ISODate, options: Intl.DateTimeFormatOptions): string {
  return new Intl.DateTimeFormat(LOCALE, { timeZone: "UTC", ...options }).format(dateAtNoon(date));
}

export function addDays(date: ISODate, days: number): ISODate {
  const d = dateAtNoon(date);
  d.setUTCDate(d.getUTCDate() + days);
  return d.toISOString().slice(0, 10);
}

/** Whole days from `a` to `b` (negative if b is earlier). */
export function daysBetween(a: ISODate, b: ISODate): number {
  return Math.round((dateAtNoon(b).getTime() - dateAtNoon(a).getTime()) / 86_400_000);
}

/** Every date from start to end, inclusive. */
export function eventDays(startsOn: ISODate, endsOn: ISODate): ISODate[] {
  const count = daysBetween(startsOn, endsOn) + 1;
  return Array.from({ length: Math.max(count, 0) }, (_, i) => addDays(startsOn, i));
}

/** "Sat, 13 Feb" */
export function dayLabel(date: ISODate): string {
  return formatDate(date, { weekday: "short", day: "numeric", month: "short" });
}

/** "13–15 Feb 2027", "30 Jan – 2 Feb 2027", "28 Dec 2026 – 2 Jan 2027" or "13 Feb 2027". */
export function dateRangeLabel(startsOn: ISODate, endsOn: ISODate): string {
  const [y1, m1] = startsOn.split("-");
  const [y2, m2] = endsOn.split("-");
  const day = (d: ISODate) => formatDate(d, { day: "numeric" });
  const dayMonth = (d: ISODate) => formatDate(d, { day: "numeric", month: "short" });
  const full = (d: ISODate) => formatDate(d, { day: "numeric", month: "short", year: "numeric" });

  if (startsOn === endsOn) return full(startsOn);
  if (y1 !== y2) return `${full(startsOn)} – ${full(endsOn)}`;
  if (m1 !== m2) return `${dayMonth(startsOn)} – ${full(endsOn)}`;
  return `${day(startsOn)}–${full(endsOn)}`;
}

/** Where the event is in time, in words: "In 61 days", "Tomorrow", "Day 2 of 3", "Finished". */
export function countdown(startsOn: ISODate, endsOn: ISODate, today: ISODate): string {
  const untilStart = daysBetween(today, startsOn);
  if (untilStart > 1) return `In ${untilStart} days`;
  if (untilStart === 1) return "Tomorrow";
  if (daysBetween(today, endsOn) < 0) return "Finished";
  const total = daysBetween(startsOn, endsOn) + 1;
  if (total === 1) return "Today";
  return `Day ${daysBetween(startsOn, today) + 1} of ${total}`;
}

/**
 * The local times a function form sends. An end time at or before the start time means the
 * function runs past midnight ("7:00 pm – 1:00 am" ends the next day), which is common for
 * weddings and parties.
 */
export function functionTimes(
  date: ISODate,
  start: string,
  end: string,
): { start_at: string; end_at: string; endsNextDay: boolean } {
  const endsNextDay = end <= start;
  return {
    start_at: `${date}T${start}`,
    end_at: `${endsNextDay ? addDays(date, 1) : date}T${end}`,
    endsNextDay,
  };
}

/**
 * When something happens, the way people say it: "Today, 3:00 pm", "Tomorrow, 9:00 am",
 * "Yesterday, 6:30 pm", "Sat, 13 Feb, 4:00 pm". At the venue's clock, like every time here.
 */
export function whenLabel(instant: string, timeZone: string, now: Date = new Date()): string {
  const day = localDate(instant, timeZone);
  const time = formatTime(instant, timeZone);
  const offset = daysBetween(todayIn(timeZone, now), day);
  if (offset === 0) return `Today, ${time}`;
  if (offset === 1) return `Tomorrow, ${time}`;
  if (offset === -1) return `Yesterday, ${time}`;
  return `${dayLabel(day)}, ${time}`;
}

/** "45 min", "2 hr", "1 hr 30 min", "2 days". */
export function durationLabel(minutes: number): string {
  if (minutes % (24 * 60) === 0) {
    const days = minutes / (24 * 60);
    return `${days} ${days === 1 ? "day" : "days"}`;
  }
  const h = Math.floor(minutes / 60);
  const m = minutes % 60;
  if (h === 0) return `${m} min`;
  return m === 0 ? `${h} hr` : `${h} hr ${m} min`;
}

/** "India Standard Time": the timezone's everyday name. */
export function timezoneName(timeZone: string): string {
  try {
    const part = new Intl.DateTimeFormat(LOCALE, { timeZone, timeZoneName: "long" })
      .formatToParts(new Date())
      .find((p) => p.type === "timeZoneName");
    return part?.value ?? timeZone;
  } catch {
    return timeZone;
  }
}

/** The viewer's own timezone: the default for a new event (most planners plan locally). */
export function deviceTimezone(): string {
  return Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
}

/** Every timezone the browser knows, for the event form's picker. */
export function allTimezones(): string[] {
  return typeof Intl.supportedValuesOf === "function" ? Intl.supportedValuesOf("timeZone") : [];
}

/** Functions grouped by the day they start at the venue; ones outside the event go to `other`. */
export function groupByDay<T extends { start_at: string }>(
  items: T[],
  days: ISODate[],
  timeZone: string,
): { byDay: Map<ISODate, T[]>; other: T[] } {
  const byDay = new Map<ISODate, T[]>(days.map((d) => [d, []]));
  const other: T[] = [];
  const sorted = [...items].sort((a, b) => a.start_at.localeCompare(b.start_at));
  for (const item of sorted) {
    const bucket = byDay.get(localDate(item.start_at, timeZone));
    if (bucket) bucket.push(item);
    else other.push(item);
  }
  return { byDay, other };
}
