import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import type { PlanDraft } from "@/lib/queries/ai";
import type { EventFunction, EventItem } from "@/lib/queries/events";
import { DraftReview } from "./draft-review";

const mutate = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn(), replace: vi.fn() }) }));
vi.mock("@/lib/queries/ai", () => ({
  useApplyDraft: () => ({ mutate, isPending: false, isError: false }),
  useRequestDraft: () => ({ mutate: vi.fn(), isPending: false, isError: false }),
}));

const event = {
  id: "e1",
  team_id: "t1",
  name: "Wedding",
  timezone: "Asia/Kolkata",
  starts_on: "2027-02-14",
  ends_on: "2027-02-15",
} as EventItem;

const sangeet: EventFunction = {
  id: "fn-sangeet",
  event_id: "e1",
  name: "Sangeet",
  venue: null,
  start_at: "2027-02-14T13:30:00Z",
  end_at: "2027-02-14T18:00:00Z",
};

const task = (index: number, title: string, link: object = {}) => ({
  index,
  title,
  function_ref: null,
  function_id: null,
  function_name: null,
  priority: "medium" as const,
  est_minutes: null,
  due_at: null,
  note: null,
  ...link,
});

const draft: PlanDraft = {
  job_id: "j1",
  event_id: "e1",
  description: "Punjabi wedding, 300 guests",
  status: "done",
  error_code: null,
  retry_at: null,
  used: false,
  created_at: "2027-01-10T00:00:00Z",
  functions: [
    {
      ref: "f1",
      name: "Mehendi",
      venue: null,
      start_at: "2027-02-14T05:30:00Z",
      end_at: "2027-02-14T09:30:00Z",
    },
  ],
  tasks: [
    task(0, "Book the mehendi artists", { function_ref: "f1", function_name: "Mehendi" }),
    task(1, "Share the song list", { function_id: "fn-sangeet", function_name: "Sangeet" }),
    task(2, "Confirm the tent"),
  ],
};

function setup() {
  mutate.mockClear();
  render(<DraftReview draft={draft} event={event} functions={[sangeet]} />);
}

describe("DraftReview", () => {
  it("shows the draft by function, marking what's new and what's already planned", () => {
    setup();
    expect(screen.getByText("New")).toBeInTheDocument();
    expect(screen.getByText("Already in the plan")).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "For the whole event" })).toHaveTextContent(
      /No due time/,
    );
    const add = screen.getByRole("button", { name: "Add 1 function and 3 tasks to the plan" });
    expect(add).toBeEnabled();
  });

  it("unticks a function's tasks with it and sends only what's kept, renamed", async () => {
    setup();
    await userEvent.click(screen.getByRole("checkbox", { name: "Keep function Mehendi" }));
    const artists = screen.getByRole("checkbox", { name: "Keep task Book the mehendi artists" });
    expect(artists).not.toBeChecked();
    const title = screen.getByDisplayValue("Confirm the tent");
    await userEvent.clear(title);
    await userEvent.type(title, "Confirm the rain tent");
    await userEvent.click(screen.getByRole("button", { name: "Add 2 tasks to the plan" }));
    expect(mutate).toHaveBeenCalledWith(
      {
        functions: [],
        tasks: [
          { index: 1, title: "Share the song list" },
          { index: 2, title: "Confirm the rain tent" },
        ],
      },
      expect.anything(),
    );
  });

  it("won't add an item without a name", async () => {
    setup();
    await userEvent.clear(screen.getByDisplayValue("Confirm the tent"));
    expect(screen.getByRole("alert")).toHaveTextContent("Every ticked item needs a name.");
    expect(screen.getByRole("button", { name: /to the plan/ })).toBeDisabled();
  });
});
