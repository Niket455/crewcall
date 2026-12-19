/**
 * Error reports to Sentry, in the browser and in Next's own server (docs/phase-6-hardening.md,
 * section 5.3). Off unless NEXT_PUBLIC_SENTRY_DSN was set when the app was built.
 *
 * Errors only: no tracing, no session replay, no logs. What may leave the browser is decided twice,
 * like on the backend (app/error_reports.py): `dataCollection` turns the SDK's collection off at
 * the source, and `scrubEvent` / `keepBreadcrumb` keep only what we chose, whatever an
 * integration added. URLs lose their query string and hash, and a join link loses its code.
 */
import type { Breadcrumb, BrowserOptions, ErrorEvent } from "@sentry/nextjs";

export const SENTRY_DSN = process.env.NEXT_PUBLIC_SENTRY_DSN ?? "";

/** For the browser and for Next's server: both take these common options. */
export function sentryOptions(): BrowserOptions {
  return {
    dsn: SENTRY_DSN,
    environment: process.env.NEXT_PUBLIC_VERCEL_ENV ?? "development",
    // No performance data: spans would carry every URL the app calls.
    tracesSampleRate: 0,
    dataCollection: {
      userInfo: false, // the visitor's IP address and browser
      cookies: false,
      httpHeaders: false,
      httpBodies: [],
      urlQueryParams: false,
      genAI: { inputs: false, outputs: false },
      databaseQueryData: false,
      stackFrameVariables: false,
    },
    beforeSend: scrubEvent,
    beforeBreadcrumb: keepBreadcrumb,
  };
}

/** A URL without its query string or hash, and with a join code replaced. */
export function scrubUrl(url: string): string {
  const [path] = url.split(/[?#]/, 1);
  return path.replace(/\/join\/[^/]+/, "/join/[code]");
}

export function scrubEvent(event: ErrorEvent): ErrorEvent {
  const url = event.request?.url;
  event.request = url ? { url: scrubUrl(url) } : undefined;
  event.user = undefined;
  event.extra = undefined;
  // The browser's timezone and language: together with the time, enough to narrow a person down.
  if (event.contexts) delete event.contexts.culture;
  return event;
}

const URL_FIELDS = ["url", "from", "to"] as const;

export function keepBreadcrumb(breadcrumb: Breadcrumb): Breadcrumb | null {
  // Console lines can print anything the app had in hand, and clicks name the element's text.
  if (breadcrumb.category === "console" || breadcrumb.category?.startsWith("ui.")) return null;
  const data = breadcrumb.data;
  if (data) {
    for (const field of URL_FIELDS) {
      if (typeof data[field] === "string") data[field] = scrubUrl(data[field]);
    }
  }
  return breadcrumb;
}

/** The part of an id a person reads out over the phone; searching the logs for it finds the id. */
export function shortCode(id: string | undefined): string | undefined {
  return id ? id.slice(0, 8) : undefined;
}
