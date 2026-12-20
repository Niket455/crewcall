import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { MY_DONE_PAGE, type MyTask } from "@/lib/queries/tasks";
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

/** Answers GET /tasks/mine (open) and GET /tasks/mine?done=true (pages of done tasks). */
function api(open: MyTask[], donePages: MyTask[][] = [[]]) {
  fetchMock.mockImplementation(async (request: Request) => {
    const url = new URL(request.url, "http://x");
    if (url.searchParams.get("done") !== "true") return json(open);
    const before = url.searchParams.get("before");
    const page = before
      ? donePages.findIndex((p, i) => i > 0 && donePages[i - 1].at(-1)?.completed_at === before)
      : 0;
    return json(donePages[page] ?? []);
  });
}

let fetchMock: ReturnType<typeof vi.fn>;
beforeEach(() => {
  fetchMock = vi.fn();
  vi.stubGlobal("fetch", fetchMock);
});
afterEach(() => vi.unstubAllGlobals());

describe("MyTasks", () => {
  it("groups my tasks across events: Late first, Done folded away", async () => {
    api(
      [
        myTask({ id: "late", title: "Collect the garlands", due_at: hours(-1), risk: "overdue" }),
        myTask({
          id: "later",
          title: "Pack the lights",
          due_at: hours(72),
          event_name: "Iyer Reception",
          function_name: null,
        }),
      ],
      [[myTask({ id: "done", title: "Book the van", status: "done" })]],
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

    const done = await screen.findByText("Done · 1"); // done tasks load on their own
    expect(screen.getByText("Book the van")).not.toBeVisible();
    await userEvent.click(done);
    expect(screen.getByText("Book the van")).toBeVisible();
  });

  it("says so plainly when there's nothing to do", async () => {
    api([]);
    renderWithQuery(<MyTasks userId="u-me" />);
    expect(await screen.findByText("Nothing given to you right now.")).toBeInTheDocument();
  });

  it("with only done tasks left, says there's nothing to do and keeps Done", async () => {
    api([], [[myTask({ id: "d1", title: "Book the van", status: "done" })]]);
    renderWithQuery(<MyTasks userId="u-me" />);
    expect(await screen.findByText("Nothing to do right now.")).toBeInTheDocument();
    expect(screen.getByText("Done · 1")).toBeInTheDocument();
  });

  it("loads older done tasks with Show more", async () => {
    const finished = (n: number) =>
      myTask({
        id: `d${n}`,
        title: `Done task ${n}`,
        status: "done",
        completed_at: new Date(Date.UTC(2026, 11, 1, 0, 0, 1000 - n)).toISOString(),
      });
    const first = Array.from({ length: MY_DONE_PAGE }, (_, i) => finished(i));
    api([], [first, [finished(MY_DONE_PAGE)]]);
    renderWithQuery(<MyTasks userId="u-me" />);

    await userEvent.click(await screen.findByText(`Done · ${MY_DONE_PAGE}+`));
    await userEvent.click(screen.getByRole("button", { name: "Show more done tasks" }));
    expect(await screen.findByText(`Done task ${MY_DONE_PAGE}`)).toBeVisible();
    expect(screen.getByText(`Done · ${MY_DONE_PAGE + 1}`)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Show more done tasks" })).not.toBeInTheDocument();
  });
});
