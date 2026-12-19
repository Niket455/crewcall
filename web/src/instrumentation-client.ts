// Runs in the browser before the app becomes interactive (Next's instrumentation-client file).
import * as Sentry from "@sentry/nextjs";

import { SENTRY_DSN, sentryOptions } from "@/lib/error-reports";

// Sentry's docs: to turn it off, don't call init at all (enabled: false still loads its hooks).
if (SENTRY_DSN) Sentry.init(sentryOptions());
