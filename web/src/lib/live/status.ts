/** Whether live updates are flowing, and how often to poll because of it. */
import { useSyncExternalStore } from "react";

/** How long to stay quiet about a lost connection. Most come back within a second or two. */
export const QUIET_FOR = 10_000;

let live = false;
let reconnecting = false;
let timer: ReturnType<typeof setTimeout> | undefined;
const listeners = new Set<() => void>();

function update(next: { live?: boolean; reconnecting?: boolean }): void {
  live = next.live ?? live;
  reconnecting = next.reconnecting ?? reconnecting;
  listeners.forEach((listener) => listener());
}

/**
 * "Reconnecting" only follows a connection that worked. Where a network blocks WebSockets
 * altogether, polling does the job and a note that never goes away would only worry people.
 */
export function setLive(next: boolean): void {
  if (next === live) return;
  clearTimeout(timer);
  if (next) {
    update({ live: true, reconnecting: false });
  } else {
    update({ live: false });
    timer = setTimeout(() => update({ reconnecting: true }), QUIET_FOR);
  }
}

/** Signed out: not live, and nothing to reconnect. */
export function resetLive(): void {
  clearTimeout(timer);
  update({ live: false, reconnecting: false });
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

const onServer = () => false;

export function useIsLive(): boolean {
  return useSyncExternalStore(subscribe, () => live, onServer);
}

export function useReconnecting(): boolean {
  return useSyncExternalStore(subscribe, () => reconnecting, onServer);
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
