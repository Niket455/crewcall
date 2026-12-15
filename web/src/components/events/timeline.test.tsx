import { act, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import type { EventFunction, EventItem } from "@/lib/queries/events";
import { renderWithQuery } from "@/test/render";
import { EventSettings } from "./event-settings";
import { Timeline } from "./timeline";

vi.mock("sonner", () => ({ toast: Object.assign(vi.fn(), { success: vi.fn(), error: vi.fn() }) }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ replace: vi.fn() }) }));

const EVENT = {
  id: "e1",
  team_id: "team-1",
  name: "Rao Wedding",
  timezone: "Asia/Kolkata",
  starts_on: "2027-02-13",
  ends_on: "2027-02-15",
} as EventItem;
const SANGEET: EventFunction = {
  id: "f1",
  event_id: "e1",
  name: "Sangeet",
  venue: "Lawns",
  start_at: "2027-02-14T12:30:00Z", // 6 pm at the venue
  end_at: "2027-02-14T17:30:00Z",
} as EventFunction;

let sent: unknown[];
beforeEach(() => {
  sent = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (request: Request) => {
      sent.push(await request.json());
      return new Response("{}", { headers: { "Content-Type": "application/json" } });
    }),
  );
});
afterEach(() => vi.unstubAllGlobals());

function setup() {
  const ui = (functions: EventFunction[]) => (
    <Timeline event={EVENT} functions={functions} canEdit />
  );
  const { rerender } = renderWithQuery(ui([SANGEET]));
  return (functions: EventFunction[]) => act(async () => rerender(ui(functions)));
}

it("keeps the form open and typed text when another planner moves the function", async () => {
  const update = setup();
  await userEvent.click(screen.getByRole("button", { name: "Edit" }));
  const name = screen.getByLabelText("What is it?");
  await userEvent.type(name, " night");
  // moved to the next day and to another venue
  await update([
    {
      ...SANGEET,
      venue: "Ballroom",
      start_at: "2027-02-15T12:30:00Z",
      end_at: "2027-02-15T17:30:00Z",
    },
  ]);
  expect(name).toBeInTheDocument();
  expect(name).toHaveValue("Sangeet night");
  await userEvent.click(screen.getByRole("button", { name: /save/i }));
  await waitFor(() => expect(sent).toEqual([{ name: "Sangeet night" }]));
});

it("keeps the form open when the function is deleted meanwhile", async () => {
  const update = setup();
  await userEvent.click(screen.getByRole("button", { name: "Edit" }));
  const name = screen.getByLabelText("What is it?");
  await update([]);
  expect(name).toBeInTheDocument();
});

it("saves only the event fields that were changed", async () => {
  const ui = (event: EventItem) => <EventSettings event={event} onDone={() => {}} />;
  const { rerender } = renderWithQuery(ui(EVENT));
  await userEvent.type(screen.getByLabelText("Event name"), " 2027");
  await act(async () => rerender(ui({ ...EVENT, ends_on: "2027-02-16" })));
  await userEvent.click(screen.getByRole("button", { name: "Save changes" }));
  await waitFor(() => expect(sent).toEqual([{ name: "Rao Wedding 2027" }]));
});
