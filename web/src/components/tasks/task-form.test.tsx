import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import type { Member } from "@/lib/queries/teams";
import { makeTask } from "@/test/task-fixture";
import { TaskForm } from "./task-form";

const FUNCTIONS = [
  {
    id: "f-sangeet",
    event_id: "e1",
    name: "Sangeet",
    venue: null,
    start_at: "2027-02-14T12:30:00Z",
    end_at: "2027-02-14T17:30:00Z",
  },
];
const PEOPLE = [{ user_id: "u-ravi", full_name: "Ravi", status: "approved" }] as Member[];

function setup(props: Partial<React.ComponentProps<typeof TaskForm>> = {}) {
  const onSubmit = vi.fn();
  render(
    <TaskForm
      timeZone="Asia/Kolkata"
      functions={FUNCTIONS}
      people={PEOPLE}
      pending={false}
      error={null}
      onSubmit={onSubmit}
      onCancel={() => {}}
      {...props}
    />,
  );
  return onSubmit;
}

describe("TaskForm", () => {
  it("adds a task with only a name: everything else is optional", async () => {
    const onSubmit = setup();
    await userEvent.type(screen.getByLabelText("What needs doing?"), "  Book the DJ ");
    await userEvent.click(screen.getByRole("button", { name: "Add task" }));
    expect(onSubmit).toHaveBeenCalledWith({
      title: "Book the DJ",
      description: null,
      function_id: null, // whole event
      assignee_id: null,
      priority: "medium",
      due_at: null,
      est_minutes: null,
    });
  });

  it("sends the due time as the venue's clock, without an offset", async () => {
    const onSubmit = setup({ defaultFunctionId: "f-sangeet" });
    await userEvent.type(screen.getByLabelText("What needs doing?"), "Lights check");
    await userEvent.selectOptions(screen.getByLabelText("Who does it?"), "u-ravi");
    fireEvent.change(screen.getByLabelText("Due date (optional)"), {
      target: { value: "2027-02-14" },
    });
    // A date without a time isn't a deadline: Add waits for the time.
    expect(screen.getByRole("button", { name: "Add task" })).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Due time"), { target: { value: "17:00" } });
    await userEvent.selectOptions(screen.getByLabelText("Time needed"), "60");
    await userEvent.click(screen.getByRole("button", { name: "Add task" }));

    expect(onSubmit).toHaveBeenCalledWith(
      expect.objectContaining({
        function_id: "f-sangeet",
        assignee_id: "u-ravi",
        due_at: "2027-02-14T17:00",
        est_minutes: 60,
      }),
    );
  });

  it("on a one-day event, picking a time fills in the day; a name alone still saves", async () => {
    const onSubmit = setup({ onlyDay: "2026-12-22" });
    const date = screen.getByLabelText("Due date (optional)");
    expect(date).toHaveValue(""); // nothing filled in up front
    await userEvent.type(screen.getByLabelText("What needs doing?"), "Confirm the flowers");
    fireEvent.change(screen.getByLabelText("Due time"), { target: { value: "15:00" } });
    expect(date).toHaveValue("2026-12-22");
    await userEvent.click(screen.getByRole("button", { name: "Add task" }));
    expect(onSubmit).toHaveBeenCalledWith(
      expect.objectContaining({ due_at: "2026-12-22T15:00" }),
    );
  });

  it("never overwrites a date already picked, and leaves longer events alone", () => {
    setup({ onlyDay: "2026-12-22" });
    const date = screen.getByLabelText("Due date (optional)");
    fireEvent.change(date, { target: { value: "2026-12-20" } }); // a prep task, two days before
    fireEvent.change(screen.getByLabelText("Due time"), { target: { value: "11:00" } });
    expect(date).toHaveValue("2026-12-20");
    cleanup();

    setup({ onlyDay: null });
    fireEvent.change(screen.getByLabelText("Due time"), { target: { value: "11:00" } });
    expect(screen.getByLabelText("Due date (optional)")).toHaveValue("");
  });

  it("fills in an existing task in the venue's time", () => {
    setup({
      task: makeTask({
        title: "Lights check",
        function_id: "f-sangeet",
        due_at: "2027-02-14T11:30:00Z", // 5:00 pm in Jaipur
        est_minutes: 75, // not a preset: still offered
        priority: "urgent",
      }),
    });
    expect(screen.getByLabelText("Part of")).toHaveValue("f-sangeet");
    expect(screen.getByLabelText("Due date (optional)")).toHaveValue("2027-02-14");
    expect(screen.getByLabelText("Due time")).toHaveValue("17:00");
    expect(screen.getByLabelText("Time needed")).toHaveValue("75");
    expect(screen.getByLabelText("How important?")).toHaveValue("urgent");
    expect(screen.getByRole("button", { name: "Save changes" })).toBeInTheDocument();
  });
});
