// @vitest-environment node
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { POST as tryDemo } from "./demo/route";
import { POST as logIn } from "./login/route";
import { POST as register } from "./register/route";

vi.mock("server-only", () => ({}));
const cookieJar = { get: vi.fn(), set: vi.fn() };
vi.mock("next/headers", () => ({ cookies: async () => cookieJar }));

const fetchMock = vi.fn<typeof fetch>();

beforeEach(() => {
  fetchMock.mockReset();
  cookieJar.set.mockReset();
  vi.stubGlobal("fetch", fetchMock);
});
afterEach(() => vi.unstubAllGlobals());

const body = { email: "asha@example.com", password: "long enough" };
const post = (headers: Record<string, string>) =>
  new Request("http://localhost:3000/session/x", {
    method: "POST",
    headers,
    body: JSON.stringify(body),
  });
const sentHeaders = () => new Headers(fetchMock.mock.calls[0][1]?.headers);

describe.each([
  ["login", logIn],
  ["demo", tryDemo],
  ["register", register],
])("/session/%s", (path, handler) => {
  it("tells the API which visitor it is for, and proves it may", async () => {
    fetchMock.mockResolvedValue(Response.json({ detail: "no" }, { status: 401 }));
    await handler(post({ "x-crewcall": "1", "x-real-ip": "203.0.113.1" }));
    expect(fetchMock.mock.calls[0][0]).toBe(`http://localhost:8000/auth/${path}`);
    expect(sentHeaders().get("X-Visitor-IP")).toBe("203.0.113.1");
    expect(sentHeaders().get("X-Web-Secret")).toBeTruthy();
  });

  it("never passes on an address the visitor made up", async () => {
    fetchMock.mockResolvedValue(Response.json({ detail: "no" }, { status: 401 }));
    await handler(post({ "x-crewcall": "1", "x-visitor-ip": "6.6.6.6", "x-real-ip": "203.0.113.1" }));
    expect(sentHeaders().get("X-Visitor-IP")).toBe("203.0.113.1");
  });

  it("refuses requests that don't come from our own pages", async () => {
    expect((await handler(post({}))).status).toBe(403);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("passes on why the API said no, e.g. too many tries", async () => {
    const detail = "Too many tries. Please wait 15 minutes and try again.";
    fetchMock.mockResolvedValue(Response.json({ detail }, { status: 429 }));
    const response = await handler(post({ "x-crewcall": "1" }));
    expect(response.status).toBe(429);
    expect(await response.json()).toEqual({ detail });
    expect(cookieJar.set).not.toHaveBeenCalled();
  });
});
