/**
 * Where to go after logging in: the `next` query parameter, but only if it is a path on this
 * site. "//evil.com" or "https://evil.com" would turn our login page into an open redirect.
 */
export function safeNextPath(search: string, fallback = "/"): string {
  const next = new URLSearchParams(search).get("next");
  if (!next || !next.startsWith("/") || next.startsWith("//") || next.startsWith("/\\")) {
    return fallback;
  }
  return next;
}
