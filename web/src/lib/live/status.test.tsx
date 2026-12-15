import { act, renderHook } from "@testing-library/react";
import { expect, it } from "vitest";

import { POLL_FALLBACK, POLL_WHILE_LIVE, setLive, usePollInterval } from "./status";

it("polls every minute without a live connection, and rarely with one", () => {
  const { result } = renderHook(() => usePollInterval());
  expect(result.current).toBe(POLL_FALLBACK);
  act(() => setLive(true));
  expect(result.current).toBe(POLL_WHILE_LIVE);
  act(() => setLive(false));
  expect(result.current).toBe(POLL_FALLBACK);
});
