import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import LoginPage from "@/app/login/page";
import { MemberList } from "@/components/teams/member-list";
import { WaitingList } from "@/components/teams/waiting-list";
import { AuthProvider } from "@/lib/auth/auth-provider";
import { setAccessToken } from "@/lib/auth/session";
import type { Member, Team } from "@/lib/queries/teams";
import { renderWithQuery } from "@/test/render";

const router = { replace: vi.fn(), push: vi.fn() };
vi.mock("next/navigation", () => ({ useRouter: () => router }));

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

let demoAnswer: () => Response;
const sent: { url: string; body: unknown }[] = [];

beforeEach(() => {
  sent.length = 0;
  router.replace.mockReset();
  demoAnswer = () => json({ access_token: "t", expires_in: 900 });
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: Request | string, init?: RequestInit) => {
      const url = typeof input === "string" ? input : new URL(input.url).pathname;
      if (url === "/session/refresh") return json({}, 401);
      if (url === "/session/demo") {
        sent.push({ url, body: JSON.parse(String(init?.body)) });
        return demoAnswer();
      }
      if (url === "/session/login") return json({ access_token: "t", expires_in: 900 });
      if (url.endsWith("/auth/me")) return json({ id: "u1", full_name: "Arjun", is_demo: true });
      if (url.endsWith("/teams")) return json([{ team_id: "team-1" }]);
      throw new Error(`unexpected request: ${url}`);
    }),
  );
});
afterEach(() => {
  setAccessToken(null);
  vi.unstubAllGlobals();
});

const showLogin = () =>
  renderWithQuery(
    <AuthProvider>
      <LoginPage />
    </AuthProvider>,
  );

describe("the demo buttons on the login page", () => {
  it.each([
    ["Try as planner", "planner", "/teams/team-1"],
    ["Try as helper", "helper", "/"],
  ])("%s signs in and opens the right page, once", async (name, role, page) => {
    showLogin();
    await userEvent.click(screen.getByRole("button", { name }));
    await waitFor(() => expect(router.replace).toHaveBeenCalled());
    expect(sent).toEqual([{ url: "/session/demo", body: { role } }]);
    expect(router.replace.mock.calls).toEqual([[page]]);
  });

  it("says why it didn't work, and can be tried again", async () => {
    const detail = "Too many tries. Please wait 5 minutes and try again.";
    demoAnswer = () => json({ detail }, 429);
    showLogin();
    const button = screen.getByRole("button", { name: "Try as helper" });
    await userEvent.click(button);
    expect(await screen.findByText(detail)).toBeInTheDocument();
    expect(button).toBeEnabled();
    expect(router.replace).not.toHaveBeenCalled();
  });
});

it("doesn't leave the password in the login page, which Next keeps alive", async () => {
  showLogin();
  const password = screen.getByLabelText("Password");
  await userEvent.type(screen.getByLabelText("Email"), "asha@example.com");
  await userEvent.type(password, "long enough");
  await userEvent.click(screen.getByRole("button", { name: "Log in" }));
  await waitFor(() => expect(router.replace).toHaveBeenCalledWith("/"));
  expect(password).toHaveValue("");
});

describe("the People page in the demo", () => {
  const team = { id: "t1", name: "Crew", my_role: "planner", is_owner: false } as Team;
  const person = (id: string, status: string) =>
    ({ id, user_id: id, full_name: id, email: `${id}@x.com`, role: "member", status }) as Member;

  it("shows who is there without buttons that would only fail", () => {
    renderWithQuery(
      <>
        <WaitingList team={team} pending={[person("neha", "pending")]} readOnly />
        <MemberList
          team={team}
          members={[person("me", "approved"), person("raju", "approved")]}
          myUserId="me"
          ownerId="priya"
          readOnly
        />
      </>,
    );
    expect(screen.getByText("neha")).toBeInTheDocument();
    expect(screen.getByText("raju")).toBeInTheDocument();
    expect(screen.queryAllByRole("button")).toEqual([]);
  });
});
