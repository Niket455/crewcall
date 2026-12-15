import { act, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { Task } from "@/lib/queries/tasks";
import type { Member, Team } from "@/lib/queries/teams";
import { renderWithQuery } from "@/test/render";
import { makeTask } from "@/test/task-fixture";
import type { BoardContext } from "./task-board";
import { TaskDrawer } from "./task-drawer";

vi.mock("sonner", () => ({ toast: Object.assign(vi.fn(), { success: vi.fn(), error: vi.fn() }) }));

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

const PEOPLE = [
  { user_id: "u-ravi", full_name: "Ravi", status: "approved" },
  { user_id: "u-mina", full_name: "Mina", status: "approved" },
] as Member[];

const context = (role: "planner" | "member"): BoardContext => ({
  event: { id: "e1", timezone: "Asia/Kolkata" } as BoardContext["event"],
  team: { id: "team-1", my_role: role } as Team,
  functions: [],
  members: PEOPLE,
  userId: "u-me",
  partName: () => "Whole event",
  personName: (id) => PEOPLE.find((p) => p.user_id === id)?.full_name ?? "Not given out",
  nameOf: () => undefined,
});

let fetchMock: ReturnType<typeof vi.fn>;
let sent: { method: string; url: string; body: unknown }[];

beforeEach(() => {
  sent = [];
  fetchMock = vi.fn(async (request: Request) => {
    if (request.method === "GET") return json([]);
    sent.push({ method: request.method, url: request.url, body: await request.json() });
    return json(makeTask());
  });
  vi.stubGlobal("fetch", fetchMock);
});
afterEach(() => vi.unstubAllGlobals());

function setup(task: Task, role: "planner" | "member" = "planner") {
  const ctx = context(role);
  const ui = (tasks: Task[]) => (
    <TaskDrawer
      ctx={ctx}
      tasks={tasks}
      taskId="t1"
      defaultFunctionId="all"
      onCreated={() => {}}
      onClose={() => {}}
    />
  );
  const { rerender } = renderWithQuery(ui([task]));
  /** What a live update does: the same screen, with newer tasks. */
  return (tasks: Task[]) => act(async () => rerender(ui(tasks)));
}

describe("TaskDrawer while someone else changes the task", () => {
  const before = makeTask({ title: "Book the DJ", assignee_id: "u-ravi" });

  it("never undoes their change when saving ours", async () => {
    const update = setup(before);
    await userEvent.click(screen.getByRole("button", { name: "Edit task" }));
    const title = screen.getByLabelText("What needs doing?");
    await userEvent.type(title, " and lights");

    await update([{ ...before, assignee_id: "u-mina", priority: "urgent" }]);
    expect(title).toHaveValue("Book the DJ and lights");
    expect(screen.getByText(/Someone else just changed this task/)).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Save changes" }));
    await waitFor(() => expect(sent).toHaveLength(1));
    // Not assignee_id: "u-ravi" or priority: "medium", which the form still shows.
    expect(sent[0].body).toEqual({ title: "Book the DJ and lights" });
  });

  it("says nothing when only the status moved: it isn't in the form", async () => {
    const update = setup(before);
    await userEvent.click(screen.getByRole("button", { name: "Edit task" }));
    await update([{ ...before, status: "in_progress" }]);
    expect(screen.queryByText(/Someone else just changed/)).not.toBeInTheDocument();
  });

  it("keeps a half-typed comment", async () => {
    const update = setup(before);
    const box = await screen.findByLabelText("Write a comment");
    await userEvent.type(box, "Florist says");
    await update([{ ...before, title: "Book the DJ today", status: "in_progress" }]);
    expect(screen.getByRole("heading", { name: "Book the DJ today" })).toBeInTheDocument();
    expect(box).toHaveValue("Florist says");
    expect(box).toBeInTheDocument();
  });

  it("tells a planner it was deleted, under the task's name", async () => {
    const update = setup(before);
    await update([]);
    expect(screen.getByText("Someone just deleted this task.")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Book the DJ" })).toBeInTheDocument();
  });

  it("tells a helper it left their list", async () => {
    const update = setup(before, "member");
    await update([]);
    expect(screen.getByText(/This task just left your list/)).toBeInTheDocument();
  });
});
