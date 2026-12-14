import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { MyTask } from "@/lib/queries/tasks";
import { renderWithQuery } from "@/test/render";
import { makeTask } from "@/test/task-fixture";
import { MyTasks } from "./my-tasks";

vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn() } }));
vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams(window.location.search),
}));

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

const hours = (h: number) => new Date(Date.now() + h * 3_600_000).toISOString();

function myTask(over: Partial<MyTask>): MyTask {
  return {
    ...makeTask(),
    event_name: "Rao Wedding",
    event_timezone: "Asia/Kolkata",
    team_id: "team-1",
    team_name: "Decor",
    function_name: "Sangeet",
    my_role: "member",
    ...over,
  };
}

let fetchMock: ReturnType<typeof vi.fn>;
beforeEach(() => {
  fetchMock = vi.fn();
  vi.stubGlobal("fetch", fetchMock);
});
afterEach(() => vi.unstubAllGlobals());

describe("MyTasks", () => {
  it("groups my tasks across events: Late first, Done folded away", async () => {
    fetchMock.mockResolvedValue(
      json([
        myTask({ id: "late", title: "Collect the garlands", due_at: hours(-1), risk: "overdue" }),
        myTask({
          id: "later",
          title: "Pack the lights",
          due_at: hours(72),
          event_name: "Iyer Reception",
          function_name: null,
        }),
        myTask({ id: "done", title: "Book the van", status: "done" }),
      ]),
    );
    renderWithQuery(<MyTasks userId="u-me" />);

    const late = await screen.findByRole("region", { name: "Late" });
    expect(within(late).getByText("Collect the garlands")).toBeInTheDocument();
    expect(within(late).getByText("Sangeet · Rao Wedding")).toBeInTheDocument();
    expect(within(late).getByRole("button", { name: "Start" })).toBeInTheDocument();

    const later = screen.getByRole("region", { name: "Coming up" });
    expect(within(later).getByText("Iyer Reception · whole event")).toBeInTheDocument();

    // "Who" is left out: every task here is mine.
    expect(screen.queryByText("You")).not.toBeInTheDocument();

    const done = screen.getByText("Done · 1");
    expect(screen.getByText("Book the van")).not.toBeVisible();
    await userEvent.click(done);
    expect(screen.getByText("Book the van")).toBeVisible();
  });

  it("says so plainly when there's nothing to do", async () => {
    fetchMock.mockResolvedValue(json([]));
    renderWithQuery(<MyTasks userId="u-me" />);
    expect(await screen.findByText("Nothing given to you right now.")).toBeInTheDocument();
  });
});
