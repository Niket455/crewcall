import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AppHeader } from "@/components/app-header";
import type { AppNotification } from "@/lib/queries/notifications";
import { renderWithQuery } from "@/test/render";
import { Notifications } from "./notifications-screen";

vi.mock("next/link", () => ({
  default: ({ href, children, ...rest }: { href: string; children: React.ReactNode }) => (
    <a
      href={href}
      {...rest}
      onClick={(e) => {
        e.preventDefault(); // jsdom can't navigate
        (rest as { onClick?: (e: unknown) => void }).onClick?.(e);
      }}
    >
      {children}
    </a>
  ),
}));
vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
  usePathname: () => "/",
}));
vi.mock("@/lib/auth/auth-provider", () => ({
  useAuth: () => ({ status: "signed-in", user: { id: "u-me" }, signOut: vi.fn() }),
  useIsDemo: () => false,
}));

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

const hours = (h: number) => new Date(Date.now() + h * 3_600_000).toISOString();

function note(over: Partial<AppNotification>): AppNotification {
  return {
    id: "n1",
    kind: "overdue",
    message: "server words",
    task_id: "t1",
    task_title: "Pay the tent deposit",
    event_id: "e1",
    event_name: "Sharma–Kapoor Wedding",
    event_timezone: "Asia/Kolkata",
    due_at: hours(-2),
    read_at: null,
    created_at: hours(-1),
    ...over,
  };
}

/** A tiny fake API that remembers what was marked read, like the real one. */
function serveAlerts(alerts: AppNotification[]) {
  const read = new Set(alerts.filter((n) => n.read_at).map((n) => n.id));
  const current = () => alerts.map((n) => (read.has(n.id) ? { ...n, read_at: n.read_at ?? hours(0) } : n));
  fetchMock.mockImplementation(async (r: Request) => {
    const path = new URL(r.url).pathname;
    if (path === "/api/notifications/read-all") {
      alerts.forEach((n) => read.add(n.id));
      return json({ marked_read: alerts.length });
    }
    const one = path.match(/^\/api\/notifications\/(.+)\/read$/);
    if (one) {
      read.add(one[1]);
      return json(current().find((n) => n.id === one[1]));
    }
    return json(current());
  });
}

let fetchMock: ReturnType<typeof vi.fn>;
const calls = () =>
  fetchMock.mock.calls.map(([r]) => `${(r as Request).method} ${new URL((r as Request).url).pathname}`);

beforeEach(() => {
  fetchMock = vi.fn();
  vi.stubGlobal("fetch", fetchMock);
});
afterEach(() => vi.unstubAllGlobals());

describe("the bell", () => {
  it("shows how many alerts are new, as a word and a number", async () => {
    fetchMock.mockResolvedValue(json({ unread: 3 }));
    renderWithQuery(<AppHeader />);
    const bell = await screen.findByRole("link", { name: "Alerts, 3 new" });
    expect(bell).toHaveAttribute("href", "/notifications");
    expect(within(bell).getByText("3")).toBeInTheDocument();
  });

  it("is just 'Alerts' when nothing is new", async () => {
    fetchMock.mockResolvedValue(json({ unread: 0 }));
    renderWithQuery(<AppHeader />);
    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
    expect(screen.getByRole("link", { name: "Alerts" })).toBeInTheDocument();
  });
});

describe("the Alerts page", () => {
  it("words each alert like the rest of the app and marks it read when tapped", async () => {
    serveAlerts([
      note({ id: "n-late" }),
      note({ id: "n-soon", kind: "due_2h", task_title: "Collect the DJ playlist", due_at: hours(1) }),
      note({ id: "n-old", kind: "due_24h", task_title: "Book the band", read_at: hours(-5) }),
    ]);
    renderWithQuery(<Notifications />);

    const late = await screen.findByRole("link", { name: /Pay the tent deposit/ });
    expect(late).toHaveAttribute("href", "/events/e1?view=tasks&task=t1");
    expect(within(late).getByText("Late")).toBeInTheDocument();
    expect(within(late).getByText("New")).toBeInTheDocument();
    expect(within(late).getByText(/^Was due /)).toBeInTheDocument();
    expect(within(late).queryByText("server words")).not.toBeInTheDocument();

    const soon = screen.getByRole("link", { name: /Collect the DJ playlist/ });
    expect(within(soon).getByText("Due soon")).toBeInTheDocument();
    const old = screen.getByRole("link", { name: /Book the band/ });
    expect(within(old).queryByText("New")).not.toBeInTheDocument();
    expect(screen.getByText("2 new")).toBeInTheDocument();

    await userEvent.click(late);
    await waitFor(() => expect(calls()).toContain("POST /api/notifications/n-late/read"));
    expect(within(late).queryByText("New")).not.toBeInTheDocument(); // at once, not after a refetch
  });

  it("marks everything read in one tap", async () => {
    serveAlerts([note({ id: "a" }), note({ id: "b", task_title: "Book the band" })]);
    renderWithQuery(<Notifications />);

    await userEvent.click(await screen.findByRole("button", { name: "Mark all as read" }));
    await waitFor(() => expect(calls()).toContain("POST /api/notifications/read-all"));
    expect(screen.queryByText("New")).not.toBeInTheDocument();
    expect(screen.getByText("You're all caught up.")).toBeInTheDocument();
  });

  it("explains what alerts are when there are none", async () => {
    fetchMock.mockResolvedValue(json([]));
    renderWithQuery(<Notifications />);
    expect(await screen.findByText("No alerts yet")).toBeInTheDocument();
  });
});
