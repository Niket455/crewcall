import { describe, expect, it } from "vitest";

import {
  addDays,
  countdown,
  dateRangeLabel,
  dayLabel,
  eventDays,
  formatTime,
  functionTimes,
  groupByDay,
  localDate,
  localTime,
  timezoneName,
  todayIn,
} from "./event-time";

const JAIPUR = "Asia/Kolkata"; // UTC+5:30, no daylight saving
const NEW_YORK = "America/New_York"; // has daylight saving

describe("times are shown at the venue, whoever is looking", () => {
  // Sangeet 6 pm in Jaipur = 12:30 UTC.
  const sangeet = "2027-02-14T12:30:00Z";

  it("formats the venue's clock", () => {
    expect(formatTime(sangeet, JAIPUR)).toBe("6:00 pm");
    expect(localTime(sangeet, JAIPUR)).toBe("18:00");
  });

  it("puts a late-night UTC time on the right local day", () => {
    // 20:00 UTC on the 13th is 1:30 am on the 14th in Jaipur.
    expect(localDate("2027-02-13T20:00:00Z", JAIPUR)).toBe("2027-02-14");
    expect(localDate("2027-02-13T20:00:00Z", "UTC")).toBe("2027-02-13");
  });

  it("follows daylight saving", () => {
    expect(formatTime("2027-01-15T23:00:00Z", NEW_YORK)).toBe("6:00 pm"); // EST, UTC-5
    expect(formatTime("2027-07-15T22:00:00Z", NEW_YORK)).toBe("6:00 pm"); // EDT, UTC-4
  });

  it("knows today's date at the venue", () => {
    const now = new Date("2027-02-13T20:00:00Z");
    expect(todayIn(JAIPUR, now)).toBe("2027-02-14");
    expect(todayIn(NEW_YORK, now)).toBe("2027-02-13");
  });
});

describe("calendar dates", () => {
  it("adds days across months and years", () => {
    expect(addDays("2027-02-28", 1)).toBe("2027-03-01");
    expect(addDays("2026-12-31", 1)).toBe("2027-01-01");
    expect(addDays("2028-02-28", 1)).toBe("2028-02-29"); // leap year
  });

  it("lists every day of the event", () => {
    expect(eventDays("2027-02-13", "2027-02-15")).toEqual([
      "2027-02-13",
      "2027-02-14",
      "2027-02-15",
    ]);
    expect(eventDays("2027-02-13", "2027-02-13")).toEqual(["2027-02-13"]);
  });

  it("labels days and ranges the short way", () => {
    expect(dayLabel("2027-02-13")).toMatch(/^Sat,? 13 Feb$/);
    expect(dateRangeLabel("2027-02-13", "2027-02-15")).toBe("13–15 Feb 2027");
    expect(dateRangeLabel("2027-01-30", "2027-02-02")).toBe("30 Jan – 2 Feb 2027");
    expect(dateRangeLabel("2026-12-28", "2027-01-02")).toBe("28 Dec 2026 – 2 Jan 2027");
    expect(dateRangeLabel("2027-02-13", "2027-02-13")).toBe("13 Feb 2027");
  });
});

describe("countdown", () => {
  const starts = "2027-02-13";
  const ends = "2027-02-15";
  it.each([
    ["2026-12-14", "In 61 days"],
    ["2027-02-11", "In 2 days"],
    ["2027-02-12", "Tomorrow"],
    ["2027-02-13", "Day 1 of 3"],
    ["2027-02-15", "Day 3 of 3"],
    ["2027-02-16", "Finished"],
  ])("on %s says %s", (today, expected) => {
    expect(countdown(starts, ends, today)).toBe(expected);
  });

  it("says Today for a one-day event", () => {
    expect(countdown("2027-02-13", "2027-02-13", "2027-02-13")).toBe("Today");
  });
});

describe("functionTimes", () => {
  it("keeps a same-day function on its day", () => {
    expect(functionTimes("2027-02-13", "16:00", "21:00")).toEqual({
      start_at: "2027-02-13T16:00",
      end_at: "2027-02-13T21:00",
      endsNextDay: false,
    });
  });

  it("moves the end to the next day when it runs past midnight", () => {
    expect(functionTimes("2027-02-15", "19:00", "01:00")).toEqual({
      start_at: "2027-02-15T19:00",
      end_at: "2027-02-16T01:00",
      endsNextDay: true,
    });
  });
});

describe("groupByDay", () => {
  it("files each function under its local start day, sorted, with strays apart", () => {
    const fns = [
      { id: "sangeet", start_at: "2027-02-14T12:30:00Z" },
      { id: "haldi", start_at: "2027-02-14T04:30:00Z" },
      { id: "mehendi", start_at: "2027-02-13T10:30:00Z" },
      { id: "after-party", start_at: "2027-02-15T19:00:00Z" }, // 00:30 on the 16th in Jaipur
    ];
    const days = eventDays("2027-02-13", "2027-02-15");
    const { byDay, other } = groupByDay(fns, days, JAIPUR);
    expect(byDay.get("2027-02-13")!.map((f) => f.id)).toEqual(["mehendi"]);
    expect(byDay.get("2027-02-14")!.map((f) => f.id)).toEqual(["haldi", "sangeet"]);
    expect(byDay.get("2027-02-15")).toEqual([]);
    expect(other.map((f) => f.id)).toEqual(["after-party"]);
  });
});

it("names timezones in everyday words", () => {
  expect(timezoneName(JAIPUR)).toBe("India Standard Time");
  expect(timezoneName("Not/AZone")).toBe("Not/AZone");
});
