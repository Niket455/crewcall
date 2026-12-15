import { screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { TeamEvents } from "@/app/teams/[teamId]/team-events-screen";
import type { AttentionItem, EventSummary, TeamDashboard } from "@/lib/queries/dashboard";
import type { EventItem } from "@/lib/queries/events";
import type { Team } from "@/lib/queries/teams";
import { renderWithQuery } from "@/test/render";
import { makeTask } from "@/test/task-fixture";

vi.mock("@/lib/auth/auth-provider", () => ({
  useIsDemo: () => false,
  useAuth: () => ({
    status: "signed-in",
    user: { id: "u-me", full_name: "Tara Rao" },
  }),
}));

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });

const team = (my_role: Team["my_role"]) =>
  ({
    id: "team-1",
    name: "Decor",
    my_role,
    is_owner: false,
    join_code: null,
  }) as Team;

const wedding = {
  id: "e1",
  team_id: "team-1",
  name: "Rao Wedding",
  timezone: "Asia/Kolkata",
  starts_on: "2099-02-13",
  ends_on: "2099-02-15",
} as EventItem;

const summary: EventSummary = {
  event_id: "e1",
  total: 12,
  done: 8,
  late: 3,
  at_risk: 0,
  stuck: 1,
  not_given_out: 2,
  functions: [
    { function_id: "f-haldi", name: "Haldi", total: 0, done: 0 },
    { function_id: "f-sangeet", name: "Sangeet", total: 9, done: 6 },
    { function_id: null, name: null, total: 3, done: 2 },
  ],
};

function item(over: Partial<AttentionItem>): AttentionItem {
  return {
    ...makeTask({ event_id: "e1" }),
    reason: "late",
    event_name: "Rao Wedding",
    event_timezone: "Asia/Kolkata",
    function_name: "Sangeet",
    ...over,
  };
}

let fetchMock: ReturnType<typeof vi.fn>;
function serve(dashboard: TeamDashboard | null) {
  fetchMock.mockImplementation(async (input: Request) => {
    const path = new URL(input.url).pathname;
    if (path === "/api/teams/team-1/events") return json([wedding]);
    if (path === "/api/teams/team-1/members") {
      return json([{ user_id: "u-ravi", full_name: "Ravi Kumar" }]);
    }
    if (path === "/api/teams/team-1/dashboard" && dashboard) return json(dashboard);
    return json({ detail: "Only planners can do this" }, 403);
  });
}

beforeEach(() => {
  fetchMock = vi.fn();
  vi.stubGlobal("fetch", fetchMock);
});
afterEach(() => vi.unstubAllGlobals());

describe("planner dashboard on the team's Events tab", () => {
  it("lists what needs the planner, each opening on its event's board", async () => {
    serve({
      events: [summary],
      needs_attention: [
        item({
          id: "t-late",
          title: "Pay tent deposit",
          reason: "late",
          function_name: null,
        }),
        item({
          id: "t-stuck",
          title: "Flower van",
          reason: "stuck",
          assignee_id: "u-ravi",
        }),
      ],
      needs_attention_total: 16,
    });
    renderWithQuery(<TeamEvents team={team("planner")} />);

    const needs = await screen.findByRole("region", { name: "Needs you now" });
    const late = within(needs).getByRole("link", { name: /Pay tent deposit/ });
    expect(late).toHaveAttribute("href", "/events/e1?view=tasks&task=t-late");
    expect(within(late).getByText("Late")).toBeInTheDocument(); // a word, not colour alone
    expect(within(late).getByText("Rao Wedding · whole event")).toBeInTheDocument();
    expect(within(late).getByText("Not given out")).toBeInTheDocument();

    const stuck = within(needs).getByRole("link", { name: /Flower van/ });
    expect(within(stuck).getByText("Stuck")).toBeInTheDocument();
    expect(await within(stuck).findByText("Ravi Kumar")).toBeInTheDocument();

    expect(within(needs).getByText(/And 14 more/)).toBeInTheDocument();
  });

  it("puts counts and progress on the event card, hiding zero counts and empty parts", async () => {
    serve({ events: [summary], needs_attention: [], needs_attention_total: 0 });
    renderWithQuery(<TeamEvents team={team("planner")} />);

    const card = await screen.findByRole("article", { name: "Rao Wedding" });
    expect(await within(card).findByText("Late")).toBeInTheDocument();
    expect(within(card).getByText("Not given out")).toBeInTheDocument();
    expect(within(card).queryByText("At risk")).not.toBeInTheDocument();
    expect(within(card).getByText("8 of 12 done")).toBeInTheDocument();
    expect(within(card).getByText("Sangeet: 6 of 9 done")).toBeInTheDocument();
    expect(within(card).getByText("Whole event: 2 of 3 done")).toBeInTheDocument();
    expect(within(card).queryByText(/Haldi/)).not.toBeInTheDocument();
    expect(screen.getByText("Nothing needs you right now.")).toBeInTheDocument();
  });

  it("says All on track when nothing is wrong", async () => {
    serve({
      events: [{ ...summary, late: 0, stuck: 0, not_given_out: 0 }],
      needs_attention: [],
      needs_attention_total: 0,
    });
    renderWithQuery(<TeamEvents team={team("planner")} />);
    expect(await screen.findByText("All on track")).toBeInTheDocument();
  });

  it("members see the plain event list and never ask for the dashboard", async () => {
    serve(null);
    renderWithQuery(<TeamEvents team={team("member")} />);

    expect(await screen.findByText("Rao Wedding")).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Needs you now" })).not.toBeInTheDocument();
    expect(screen.queryByText(/of 12 done/)).not.toBeInTheDocument();
    const paths = fetchMock.mock.calls.map(([r]) => new URL((r as Request).url).pathname);
    expect(paths).not.toContain("/api/teams/team-1/dashboard");
  });
});
