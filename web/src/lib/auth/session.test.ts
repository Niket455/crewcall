import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { authFetch } from "@/lib/api/client";
import { friendlyMessage, getAccessToken, refreshSession, setAccessToken } from "./session";

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

let fetchMock: ReturnType<typeof vi.fn>;

beforeEach(() => {
  fetchMock = vi.fn();
  vi.stubGlobal("fetch", fetchMock);
  setAccessToken(null);
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("refreshSession", () => {
  it("stores the new access token", async () => {
    fetchMock.mockResolvedValueOnce(json({ access_token: "new", expires_in: 900 }));
    expect(await refreshSession()).toBe("new");
    expect(getAccessToken()).toBe("new");
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("/session/refresh");
    expect(init.headers["x-crewcall"]).toBe("1");
  });

  it("runs only once when called many times at once", async () => {
    // Refresh tokens rotate: two parallel refreshes with one cookie would look like token theft.
    fetchMock.mockResolvedValue(json({ access_token: "new", expires_in: 900 }));
    const results = await Promise.all([refreshSession(), refreshSession(), refreshSession()]);
    expect(results).toEqual(["new", "new", "new"]);
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("returns null and clears the token when signed out", async () => {
    setAccessToken("old");
    fetchMock.mockResolvedValueOnce(json({ detail: "Not signed in" }, 401));
    expect(await refreshSession()).toBeNull();
    expect(getAccessToken()).toBeNull();
  });

  it("throws (not 'signed out') when the server is down", async () => {
    fetchMock.mockResolvedValueOnce(json({ detail: "Bad gateway" }, 502));
    await expect(refreshSession()).rejects.toThrow();
    fetchMock.mockRejectedValueOnce(new TypeError("Failed to fetch"));
    await expect(refreshSession()).rejects.toThrow();
  });
});

describe("authFetch", () => {
  it("sends the access token", async () => {
    setAccessToken("abc");
    fetchMock.mockResolvedValueOnce(json({ ok: true }));
    await authFetch(new Request("http://localhost:3000/api/teams"));
    const sent = fetchMock.mock.calls[0][0] as Request;
    expect(sent.headers.get("Authorization")).toBe("Bearer abc");
  });

  it("refreshes once on 401 and retries with the new token", async () => {
    setAccessToken("expired");
    fetchMock
      .mockResolvedValueOnce(json({ detail: "Not authenticated" }, 401)) // the API call
      .mockResolvedValueOnce(json({ access_token: "fresh", expires_in: 900 })) // /session/refresh
      .mockResolvedValueOnce(json({ id: 1 })); // the retry
    const response = await authFetch(
      new Request("http://localhost:3000/api/teams/join", {
        method: "POST",
        body: JSON.stringify({ join_code: "ABCD1234" }),
      }),
    );
    expect(response.status).toBe(200);
    const retried = fetchMock.mock.calls[2][0] as Request;
    expect(retried.headers.get("Authorization")).toBe("Bearer fresh");
    expect(await retried.text()).toBe('{"join_code":"ABCD1234"}'); // the body survived
  });

  it("gives up after one retry when the session is gone", async () => {
    setAccessToken("expired");
    fetchMock
      .mockResolvedValueOnce(json({ detail: "Not authenticated" }, 401))
      .mockResolvedValueOnce(json({ detail: "Not signed in" }, 401));
    const response = await authFetch(new Request("http://localhost:3000/api/teams"));
    expect(response.status).toBe(401);
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });
});

describe("friendlyMessage", () => {
  it("rewords known API messages", () => {
    expect(friendlyMessage(401, "Invalid email or password")).toBe(
      "That email or password is not right. Please try again.",
    );
  });

  it("explains validation errors by field", () => {
    const detail = [{ loc: ["body", "password"], msg: "String should have at least 8 characters" }];
    expect(friendlyMessage(422, detail)).toBe("Password must be at least 8 characters.");
  });

  it("never shows a raw server error", () => {
    expect(friendlyMessage(500, undefined)).toMatch(/on our side/);
  });
});
