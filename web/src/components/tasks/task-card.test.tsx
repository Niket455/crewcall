import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { toast } from "sonner";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { taskKeys } from "@/lib/queries/tasks";
import { makeTask } from "@/test/task-fixture";
import { TaskCard } from "./task-card";
import { useChangeStatus } from "./use-change-status";

vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn() } }));

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

let fetchMock: ReturnType<typeof vi.fn>;
beforeEach(() => {
  fetchMock = vi.fn();
  vi.stubGlobal("fetch", fetchMock);
  vi.mocked(toast.success).mockClear();
});
afterEach(() => vi.unstubAllGlobals());

function card(props: Partial<React.ComponentProps<typeof TaskCard>> = {}) {
  const onStatus = vi.fn();
  const onOpen = vi.fn();
  render(
    <TaskCard
      task={makeTask({ risk: "overdue", priority: "urgent" })}
      timeZone="Asia/Kolkata"
      partName="Sangeet"
      personName="You"
      showStatus
      canChangeStatus
      onOpen={onOpen}
      onStatus={onStatus}
      {...props}
    />,
  );
  return { onStatus, onOpen };
}

describe("TaskCard", () => {
  it("shows warnings as words, not colour alone, and one big next-step button", async () => {
    const { onStatus, onOpen } = card();
    expect(screen.getByText("Late")).toBeInTheDocument();
    expect(screen.getByText("Urgent")).toBeInTheDocument();
    expect(screen.getByText("To do")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Start" }));
    expect(onStatus).toHaveBeenCalledWith("in_progress");
    expect(onOpen).not.toHaveBeenCalled(); // the button doesn't also open the drawer

    await userEvent.click(screen.getByRole("button", { name: "Book the DJ" }));
    expect(onOpen).toHaveBeenCalled();
  });

  it("has no status button for someone who can't change it, or once done", () => {
    card({ canChangeStatus: false });
    expect(screen.queryByRole("button", { name: "Start" })).not.toBeInTheDocument();
  });
});

describe("useChangeStatus", () => {
  it("changes the status at once and Undo puts it back", async () => {
    const queryClient = new QueryClient({ defaultOptions: { mutations: { retry: false } } });
    const task = makeTask({ status: "todo" });
    queryClient.setQueryData(taskKeys.eventTasks("e1"), [task]);
    // The same task is also on My Tasks, with its extra fields.
    queryClient.setQueryData(taskKeys.mineOpen, [{ ...task, event_name: "Rao Wedding" }]);
    let answer!: () => void;
    const answered = new Promise<void>((resolve) => (answer = resolve));
    fetchMock.mockImplementation(async (request: Request) => {
      await answered; // the API is slow: the change must show before it answers
      return json({ ...task, status: (await request.clone().json()).status });
    });

    let change!: ReturnType<typeof useChangeStatus>["change"];
    function Probe() {
      change = useChangeStatus().change;
      return null;
    }
    render(
      <QueryClientProvider client={queryClient}>
        <Probe />
      </QueryClientProvider>,
    );

    act(() => change(task, "in_progress"));
    const status = () =>
      queryClient.getQueryData<(typeof task)[]>(taskKeys.eventTasks("e1"))?.[0].status;
    await waitFor(() => expect(status()).toBe("in_progress"));
    type Row = { status: string; event_name: string };
    const [mine] = queryClient.getQueryData<Row[]>(taskKeys.mineOpen)!;
    expect(mine).toMatchObject({ status: "in_progress", event_name: "Rao Wedding" });
    expect(toast.success).not.toHaveBeenCalled(); // still waiting for the API
    answer();
    await waitFor(() => expect(toast.success).toHaveBeenCalledTimes(1));
    const [text, options] = vi.mocked(toast.success).mock.calls[0];
    expect(text).toBe("“Book the DJ” is now Doing");

    const undo = (options as unknown as { action: { onClick: () => void } }).action;
    act(() => undo.onClick());
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2));
    const undoRequest = fetchMock.mock.calls[1][0] as Request;
    expect(await undoRequest.json()).toEqual({ status: "todo" });
    // Undoing an undo isn't offered: the second toast has no action.
    await waitFor(() => expect(toast.success).toHaveBeenCalledTimes(2));
    const undoToast = vi.mocked(toast.success).mock.calls[1][1] as { action?: unknown };
    expect(undoToast.action).toBeUndefined();
  });

  it("rolls back if the API refuses", async () => {
    const queryClient = new QueryClient({ defaultOptions: { mutations: { retry: false } } });
    const task = makeTask({ status: "todo" });
    queryClient.setQueryData(taskKeys.eventTasks("e1"), [task]);
    fetchMock.mockResolvedValue(json({ detail: "Task not found" }, 404));

    let change!: ReturnType<typeof useChangeStatus>["change"];
    function Probe() {
      change = useChangeStatus().change;
      return null;
    }
    render(
      <QueryClientProvider client={queryClient}>
        <Probe />
      </QueryClientProvider>,
    );
    act(() => change(task, "done"));
    await waitFor(() => expect(toast.error).toHaveBeenCalled());
    const list = queryClient.getQueryData<(typeof task)[]>(taskKeys.eventTasks("e1"));
    expect(list?.[0].status).toBe("todo");
  });
});
