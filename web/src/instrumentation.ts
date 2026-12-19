// Next's server-side instrumentation: errors in route handlers (the /session/* cookie handlers)
// and server rendering go to Sentry. Next runs no edge code here (no proxy), so Node.js only.
import * as Sentry from "@sentry/nextjs";

import { SENTRY_DSN, sentryOptions } from "@/lib/error-reports";

export function register() {
  if (SENTRY_DSN && process.env.NEXT_RUNTIME === "nodejs") Sentry.init(sentryOptions());
}

export const onRequestError = Sentry.captureRequestError;
