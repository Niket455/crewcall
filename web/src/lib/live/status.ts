/** Whether live updates are flowing, and how often to poll because of it. */
import { useSyncExternalStore } from "react";

let live = false;
const listeners = new Set<() => void>();

export function setLive(next: boolean): void {
  if (next === live) return;
  live = next;
  listeners.forEach((listener) => listener());
}

export function useIsLive(): boolean {
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    () => live,
    () => false, // on the server
  );
}

export const POLL_FALLBACK = 60_000;
export const POLL_WHILE_LIVE = 5 * 60_000;

/**
 * The refetchInterval of every list that changes on its own. While live, changes arrive by
 * themselves and polling only catches what no one wrote: a task becomes "at risk" because the
 * clock moved. Without a live connection it is how updates arrive at all.
 */
export function usePollInterval(): number {
  return useIsLive() ? POLL_WHILE_LIVE : POLL_FALLBACK;
}
