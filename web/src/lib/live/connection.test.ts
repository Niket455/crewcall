import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { LiveConnection, MAX_SILENCE } from "./connection";

class FakeSocket {
  static all: FakeSocket[] = [];
  static get last() {
    return FakeSocket.all[FakeSocket.all.length - 1];
  }
  onopen: (() => void) | null = null;
  onmessage: ((event: { data: string }) => void) | null = null;
  onclose: ((event: { code: number }) => void) | null = null;
  sent: string[] = [];
  closedByUs = false;
  constructor(readonly url: string) {
    FakeSocket.all.push(this);
  }
  send(data: string) {
    this.sent.push(data);
  }
  close() {
    this.closedByUs = true;
  }
  receive(message: unknown) {
    this.onmessage?.({ data: JSON.stringify(message) });
  }
  serverCloses(code: number) {
    this.onclose?.({ code });
  }
}

const getToken = vi.fn<(fresh: boolean) => Promise<string | null>>();
const onChange = vi.fn();
const onLive = vi.fn();
let connection: LiveConnection;

/** Let the awaited getToken() finish, without moving the clock. */
const settle = () => vi.advanceTimersByTimeAsync(0);

async function goLive() {
  connection.start();
  await settle();
  FakeSocket.last.onopen?.();
  FakeSocket.last.receive({ type: "ready" });
}

beforeEach(() => {
  vi.useFakeTimers();
  vi.stubGlobal("WebSocket", FakeSocket);
  vi.spyOn(Math, "random").mockReturnValue(1); // no jitter: full delays
  FakeSocket.all = [];
  getToken.mockReset().mockResolvedValue("token-1");
  onChange.mockReset();
  onLive.mockReset();
  connection = new LiveConnection({ url: "ws://test/ws", getToken, onChange, onLive });
});

afterEach(() => {
  connection.stop();
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("LiveConnection", () => {
  it("logs in with the first message, never in the URL, and is live only once ready", async () => {
    connection.start();
    await settle();
    const socket = FakeSocket.last;
    expect(socket.url).toBe("ws://test/ws");
    socket.onopen?.();
    expect(socket.sent.map((s) => JSON.parse(s))).toEqual([{ type: "auth", token: "token-1" }]);
    expect(onLive).not.toHaveBeenCalled();
    socket.receive({ type: "ready" });
    expect(onLive.mock.calls).toEqual([[true]]);
  });

  it("passes changes on and ignores pings", async () => {
    await goLive();
    FakeSocket.last.receive({ type: "ping" });
    FakeSocket.last.receive({ type: "change", topic: "task", task_id: "t1" });
    expect(onChange).toHaveBeenCalledTimes(1);
    expect(onChange.mock.calls[0][0]).toMatchObject({ topic: "task", task_id: "t1" });
  });

  it("retries more and more slowly, and starts over after a success", async () => {
    await goLive();
    FakeSocket.last.serverCloses(1012);
    expect(onLive).toHaveBeenLastCalledWith(false);
    for (const delay of [1000, 2000, 4000, 8000, 16000, 30000, 30000]) {
      const before = FakeSocket.all.length;
      await vi.advanceTimersByTimeAsync(delay - 1);
      expect(FakeSocket.all.length).toBe(before);
      await vi.advanceTimersByTimeAsync(1);
      expect(FakeSocket.all.length).toBe(before + 1);
      FakeSocket.last.serverCloses(1006);
    }
    await vi.advanceTimersByTimeAsync(30000);
    FakeSocket.last.receive({ type: "ready" });
    FakeSocket.last.serverCloses(1012);
    const before = FakeSocket.all.length;
    await vi.advanceTimersByTimeAsync(1000);
    expect(FakeSocket.all.length).toBe(before + 1);
  });

  it("comes straight back with a new token when the old one expires", async () => {
    await goLive();
    getToken.mockResolvedValue("token-2");
    FakeSocket.last.serverCloses(4401);
    await settle();
    expect(getToken).toHaveBeenLastCalledWith(true);
    expect(FakeSocket.all).toHaveLength(2);
    FakeSocket.last.onopen?.();
    expect(JSON.parse(FakeSocket.last.sent[0]).token).toBe("token-2");
  });

  it("acts on the server's goodbye without waiting for the close, and only once", async () => {
    await goLive();
    const old = FakeSocket.last;
    old.receive({ type: "bye", code: 4401 });
    await settle();
    expect(onLive).toHaveBeenLastCalledWith(false);
    expect(getToken).toHaveBeenLastCalledWith(true);
    expect(old.closedByUs).toBe(true);
    expect(FakeSocket.all).toHaveLength(2);
    old.serverCloses(1006); // the proxy finally drops the old one
    await vi.advanceTimersByTimeAsync(5000);
    expect(FakeSocket.all).toHaveLength(2);
  });

  it("does not hammer the server when a new token is refused too", async () => {
    await goLive();
    FakeSocket.last.serverCloses(4401);
    await settle();
    FakeSocket.last.serverCloses(4401);
    await settle();
    expect(FakeSocket.all).toHaveLength(2);
    await vi.advanceTimersByTimeAsync(2000);
    expect(FakeSocket.all).toHaveLength(3);
  });

  it("leaves the server alone for a while when there are too many tabs", async () => {
    connection.start();
    await settle();
    FakeSocket.last.serverCloses(4429);
    await vi.advanceTimersByTimeAsync(4 * 60_000);
    expect(FakeSocket.all).toHaveLength(1);
    await vi.advanceTimersByTimeAsync(60_000);
    expect(FakeSocket.all).toHaveLength(2);
  });

  it("does not connect when signed out, and keeps trying when offline", async () => {
    getToken.mockResolvedValueOnce(null);
    connection.start();
    await vi.advanceTimersByTimeAsync(60_000);
    expect(FakeSocket.all).toHaveLength(0);
    connection.stop();

    getToken.mockRejectedValueOnce(new Error("offline"));
    connection.start();
    await settle();
    expect(FakeSocket.all).toHaveLength(0);
    await vi.advanceTimersByTimeAsync(1000);
    expect(FakeSocket.all).toHaveLength(1);
  });

  it("gives up on a connection that went silent", async () => {
    await goLive();
    await vi.advanceTimersByTimeAsync(MAX_SILENCE - 1);
    FakeSocket.last.receive({ type: "ping" }); // still there
    await vi.advanceTimersByTimeAsync(MAX_SILENCE - 1);
    expect(onLive).toHaveBeenLastCalledWith(true);
    await vi.advanceTimersByTimeAsync(1);
    expect(onLive).toHaveBeenLastCalledWith(false);
    expect(FakeSocket.all[0].closedByUs).toBe(true);
    await vi.advanceTimersByTimeAsync(1000);
    expect(FakeSocket.all).toHaveLength(2);
  });

  it("reconnects at once when the network is back or the phone wakes up", async () => {
    await goLive();
    window.dispatchEvent(new Event("online")); // healthy: nothing to do
    expect(FakeSocket.all).toHaveLength(1);

    FakeSocket.last.serverCloses(1006);
    window.dispatchEvent(new Event("online"));
    await settle();
    expect(FakeSocket.all).toHaveLength(2);
    FakeSocket.last.receive({ type: "ready" });

    vi.setSystemTime(Date.now() + 10 * 60_000); // asleep: the clock moved, timers didn't run
    document.dispatchEvent(new Event("visibilitychange"));
    await settle();
    expect(FakeSocket.all).toHaveLength(3);
  });

  it("stops for good, even in the middle of connecting", async () => {
    connection.start();
    connection.stop();
    await vi.advanceTimersByTimeAsync(60_000);
    expect(FakeSocket.all).toHaveLength(0);

    await goLive();
    connection.stop();
    expect(FakeSocket.last.closedByUs).toBe(true);
    expect(onLive).toHaveBeenLastCalledWith(false);
    await vi.advanceTimersByTimeAsync(10 * 60_000);
    expect(FakeSocket.all).toHaveLength(1);
  });
});
