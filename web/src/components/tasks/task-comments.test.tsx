import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { COMMENTS_PAGE, type TaskComment } from "@/lib/queries/tasks";
import { renderWithQuery } from "@/test/render";
import { TaskComments } from "./task-comments";

vi.mock("@/lib/auth/auth-provider", () => ({ useIsDemo: () => false }));

const json = (body: unknown) =>
  new Response(JSON.stringify(body), { headers: { "Content-Type": "application/json" } });

/** Comment n was written n minutes after the first one. */
const comment = (n: number): TaskComment => ({
  id: `c${n}`,
  task_id: "t1",
  author_id: "u-other",
  author_name: "Priya",
  body: `Message ${n}`,
  created_at: new Date(Date.UTC(2026, 11, 1, 10, n)).toISOString(),
  edited_at: null,
});

let fetchMock: ReturnType<typeof vi.fn>;
beforeEach(() => {
  fetchMock = vi.fn();
  vi.stubGlobal("fetch", fetchMock);
});
afterEach(() => vi.unstubAllGlobals());

describe("TaskComments", () => {
  it("shows the latest comments, and earlier ones on request, in reading order", async () => {
    const all = Array.from({ length: COMMENTS_PAGE + 1 }, (_, i) => comment(i));
    fetchMock.mockImplementation(async (request: Request) => {
      const before = new URL(request.url, "http://x").searchParams.get("before");
      const older = before ? all.filter((c) => c.created_at < before) : all;
      return json(older.slice(-COMMENTS_PAGE)); // the newest page of what's older, oldest first
    });
    renderWithQuery(
      <TaskComments taskId="t1" team={{ my_role: "member" }} userId="u-me" timeZone="UTC" />,
    );

    expect(await screen.findByText(`Message ${COMMENTS_PAGE}`)).toBeInTheDocument();
    expect(screen.queryByText("Message 0")).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Show earlier comments" }));

    expect(await screen.findByText("Message 0")).toBeInTheDocument();
    const bodies = screen.getAllByText(/^Message \d+$/).map((el) => el.textContent);
    expect(bodies).toEqual(all.map((c) => c.body)); // one conversation, oldest first
    expect(screen.queryByRole("button", { name: "Show earlier comments" })).not.toBeInTheDocument();
  });

  it("shows no button for a short conversation", async () => {
    fetchMock.mockImplementation(async () => json([comment(1), comment(2)]));
    renderWithQuery(
      <TaskComments taskId="t1" team={{ my_role: "member" }} userId="u-me" timeZone="UTC" />,
    );
    expect(await screen.findByText("Message 2")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Show earlier comments" })).not.toBeInTheDocument();
  });
});
