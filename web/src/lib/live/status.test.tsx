import { act, render, renderHook, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { LiveStatus } from "@/components/live-status";
import {
  POLL_FALLBACK,
  POLL_WHILE_LIVE,
  QUIET_FOR,
  resetLive,
  setLive,
  usePollInterval,
} from "./status";

beforeEach(() => {
  vi.useFakeTimers();
});
afterEach(() => {
  act(() => resetLive());
  vi.useRealTimers();
});

const wait = (ms: number) => act(() => vi.advanceTimersByTime(ms));

it("polls every minute without a live connection, and rarely with one", () => {
  const { result } = renderHook(() => usePollInterval());
  expect(result.current).toBe(POLL_FALLBACK);
  act(() => setLive(true));
  expect(result.current).toBe(POLL_WHILE_LIVE);
  act(() => setLive(false));
  expect(result.current).toBe(POLL_FALLBACK);
});

describe("the Reconnecting note", () => {
  const note = () => screen.queryByText(/Reconnecting/);

  it("stays silent for short drops, and appears and goes by itself", () => {
    render(<LiveStatus />);
    act(() => setLive(true));
    act(() => setLive(false));
    wait(QUIET_FOR - 1);
    act(() => setLive(true)); // back in time
    wait(QUIET_FOR * 2);
    expect(note()).not.toBeInTheDocument();

    act(() => setLive(false));
    wait(QUIET_FOR);
    expect(note()).toBeInTheDocument();
    act(() => setLive(true));
    expect(note()).not.toBeInTheDocument();
  });

  it("never appears where live updates don't work at all, or after signing out", () => {
    render(<LiveStatus />);
    act(() => setLive(false));
    wait(QUIET_FOR * 2);
    expect(note()).not.toBeInTheDocument();

    act(() => setLive(true));
    act(() => setLive(false));
    act(() => resetLive());
    wait(QUIET_FOR * 2);
    expect(note()).not.toBeInTheDocument();
  });
});
