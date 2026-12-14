import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { renderWithQuery } from "@/test/render";
import { JoinTeamForm } from "./join-team-form";

vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn() } }));

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

let fetchMock: ReturnType<typeof vi.fn>;
beforeEach(() => {
  fetchMock = vi.fn();
  vi.stubGlobal("fetch", fetchMock);
});
afterEach(() => vi.unstubAllGlobals());

describe("JoinTeamForm", () => {
  it("sends the code in capitals and clears the box on success", async () => {
    fetchMock.mockResolvedValueOnce(json({ team_name: "Decor", status: "pending" }, 201));
    renderWithQuery(<JoinTeamForm />);
    const box = screen.getByLabelText("Team code");
    await userEvent.type(box, "k7m2qx9p");
    expect(box).toHaveValue("K7M2QX9P");
    await userEvent.click(screen.getByRole("button", { name: "Join" }));

    await waitFor(() => expect(box).toHaveValue(""));
    const request = fetchMock.mock.calls[0][0] as Request;
    expect(new URL(request.url).pathname).toBe("/api/teams/join");
    expect(await request.json()).toEqual({ join_code: "K7M2QX9P" });
  });

  it("explains a wrong code in plain words", async () => {
    fetchMock.mockResolvedValueOnce(json({ detail: "No team with this join code" }, 404));
    renderWithQuery(<JoinTeamForm />);
    await userEvent.type(screen.getByLabelText("Team code"), "WRONG123");
    await userEvent.click(screen.getByRole("button", { name: "Join" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "We couldn't find a team with that code. Check the code with your planner.",
    );
  });

  it("can't be sent empty", () => {
    renderWithQuery(<JoinTeamForm />);
    expect(screen.getByRole("button", { name: "Join" })).toBeDisabled();
  });
});
