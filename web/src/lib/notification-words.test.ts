import { describe, expect, it } from "vitest";

import { badgeText, bellLabel, dueText, KIND_LABEL, notificationHref } from "./notification-words";

const JAIPUR = "Asia/Kolkata";
// 10:00 am on 14 Feb 2027 in Jaipur.
const now = new Date("2027-02-14T04:30:00Z");

describe("notification words", () => {
  it("uses the app's words, not the server's", () => {
    expect(KIND_LABEL).toEqual({
      overdue: "Late",
      due_2h: "Due soon",
      due_24h: "Due within a day",
    });
  });

  it("says when, at the venue's clock", () => {
    const at3pm = "2027-02-14T09:30:00Z";
    expect(dueText({ kind: "due_2h", due_at: at3pm, event_timezone: JAIPUR }, now)).toBe(
      "Due Today, 3:00 pm",
    );
    expect(
      dueText({ kind: "overdue", due_at: "2027-02-13T13:00:00Z", event_timezone: JAIPUR }, now),
    ).toBe("Was due Yesterday, 6:30 pm");
  });

  it("opens the task on its event's board", () => {
    expect(notificationHref({ event_id: "e1", task_id: "t1" })).toBe(
      "/events/e1?view=tasks&task=t1",
    );
  });

  it("names the bell with its count and keeps the badge short", () => {
    expect(bellLabel(0)).toBe("Alerts");
    expect(bellLabel(undefined)).toBe("Alerts");
    expect(bellLabel(3)).toBe("Alerts, 3 new");
    expect(badgeText(3)).toBe("3");
    expect(badgeText(12)).toBe("9+");
  });
});
