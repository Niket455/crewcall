"use client";

import * as Sentry from "@sentry/nextjs";
import Link from "next/link";
import { useEffect, useState } from "react";

import { buttonVariants } from "@/components/ui/button";
import { SENTRY_DSN, shortCode } from "@/lib/error-reports";
import { PAGE_TROUBLE } from "@/lib/words";

/** Next's id for an error thrown while rendering on the server (it matches the server's logs). */
function digestOf(error: unknown): string | undefined {
  const digest = (error as { digest?: unknown } | null)?.digest;
  return typeof digest === "string" ? digest : undefined;
}

/**
 * What a screen shows when it crashes: plain words, two big buttons, and a short code that a
 * helper can read out over the phone. The code is the Sentry report's id when reports are on (we
 * look it up there), else Next's digest.
 */
export function ErrorScreen({ error, retry }: { error: unknown; retry: () => void }) {
  // Our own id for the report, so the code is known while rendering, before the report is sent.
  const [eventId] = useState(() => crypto.randomUUID().replaceAll("-", ""));
  const code = SENTRY_DSN ? shortCode(eventId) : shortCode(digestOf(error));

  useEffect(() => {
    if (SENTRY_DSN) Sentry.captureException(error, { event_id: eventId });
  }, [error, eventId]);

  return (
    <main className="mx-auto flex w-full max-w-md flex-1 flex-col items-start justify-center gap-4 p-6">
      <h1 className="text-2xl font-semibold">{PAGE_TROUBLE.errorTitle}</h1>
      <p className="text-lg text-muted-foreground">{PAGE_TROUBLE.errorHelp}</p>
      {code && (
        <p>
          {PAGE_TROUBLE.codeHelp}{" "}
          <span className="font-mono text-lg font-semibold" data-testid="error-code">
            {code}
          </span>
        </p>
      )}
      <div className="flex flex-wrap gap-3">
        <button type="button" className={buttonVariants({ size: "lg" })} onClick={() => retry()}>
          {PAGE_TROUBLE.tryAgain}
        </button>
        <Link href="/" className={buttonVariants({ size: "lg", variant: "outline" })}>
          {PAGE_TROUBLE.home}
        </Link>
      </div>
    </main>
  );
}
