import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { FunctionForm } from "./function-form";

const DAYS = ["2027-02-13", "2027-02-14", "2027-02-15"];

function setup(props: Partial<React.ComponentProps<typeof FunctionForm>> = {}) {
  const onSubmit = vi.fn();
  render(
    <FunctionForm
      days={DAYS}
      timeZone="Asia/Kolkata"
      day="2027-02-15"
      pending={false}
      error={null}
      onSubmit={onSubmit}
      onCancel={() => {}}
      {...props}
    />,
  );
  return onSubmit;
}

describe("FunctionForm", () => {
  it("sends venue-local times for the chosen day, past midnight included", async () => {
    const onSubmit = setup();
    await userEvent.type(screen.getByLabelText("What is it?"), "Wedding");
    // <input type="time"> takes "HH:MM"; set it directly as a browser picker would.
    fireEvent.change(screen.getByLabelText("Starts"), { target: { value: "19:00" } });
    fireEvent.change(screen.getByLabelText("Ends"), { target: { value: "01:00" } });

    expect(screen.getByText(/Ends after midnight, on Tue,? 16 Feb/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Add" }));

    expect(onSubmit).toHaveBeenCalledWith({
      name: "Wedding",
      venue: null, // left empty: no venue
      start_at: "2027-02-15T19:00",
      end_at: "2027-02-16T01:00",
    });
  });

  it("fills in an existing function in the venue's time, not the viewer's", () => {
    setup({
      fn: {
        id: "f1",
        event_id: "e1",
        name: "Sangeet",
        venue: "Palace lawns",
        start_at: "2027-02-14T12:30:00Z", // 6:00 pm in Jaipur
        end_at: "2027-02-14T17:30:00Z", // 11:00 pm
      },
    });
    expect(screen.getByLabelText("Day")).toHaveValue("2027-02-14");
    expect(screen.getByLabelText("Starts")).toHaveValue("18:00");
    expect(screen.getByLabelText("Ends")).toHaveValue("23:00");
    expect(screen.getByLabelText("Where? (optional)")).toHaveValue("Palace lawns");
    expect(screen.getByRole("button", { name: "Save changes" })).toBeInTheDocument();
  });
});
