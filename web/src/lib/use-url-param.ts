"use client";

import { useSearchParams } from "next/navigation";
import { useCallback, useEffect, useRef } from "react";

/**
 * One query-string value as state, e.g. ?view=tasks or ?task=<id>. Uses the browser's history
 * API, which Next.js keeps in sync with useSearchParams, so nothing reloads or refetches.
 *
 * - `push` adds a history entry: on a phone, Back closes the task drawer instead of leaving.
 * - `clear` goes back if we pushed (so Back doesn't reopen it), else just drops the value.
 * - `replace` changes the value without a new entry (tabs, filters).
 */
export function useUrlParam(name: string) {
  const value = useSearchParams().get(name);
  const pushed = useRef(false);

  // Back (or anything else) removed the value: there's nothing of ours left to go back over.
  useEffect(() => {
    if (value === null) pushed.current = false;
  }, [value]);

  const urlWith = useCallback(
    (next: string | null) => {
      const url = new URL(window.location.href);
      if (next === null) url.searchParams.delete(name);
      else url.searchParams.set(name, next);
      return url;
    },
    [name],
  );

  const push = useCallback(
    (next: string) => {
      window.history.pushState(null, "", urlWith(next));
      pushed.current = true;
    },
    [urlWith],
  );

  const replace = useCallback(
    (next: string | null) => window.history.replaceState(null, "", urlWith(next)),
    [urlWith],
  );

  const clear = useCallback(() => {
    if (pushed.current) {
      pushed.current = false;
      window.history.back();
    } else {
      replace(null);
    }
  }, [replace]);

  return { value, push, replace, clear };
}
