/**
 * Paging helpers for lists the API pages with `limit` + `before` (a timestamp: "older than
 * this"). No React in here.
 */

/**
 * The `before` for the next (older) page, or undefined when this page was the last one. A page
 * shorter than the limit means the API had no more. `edge` says where the oldest entry of a page
 * sits: "last" for newest-first pages, "first" for oldest-first ones (comments).
 */
export function nextBefore<T>(
  page: T[],
  limit: number,
  time: (entry: T) => string | null | undefined,
  edge: "first" | "last" = "last",
): string | undefined {
  if (page.length < limit) return undefined;
  return time(edge === "first" ? page[0] : page[page.length - 1]) ?? undefined;
}

/** Pages loaded newest first, each oldest first inside, as one list from oldest to newest. */
export function olderPagesFirst<T>(pages: T[][]): T[] {
  return [...pages].reverse().flat();
}
