"use client";

import { InfoIcon } from "lucide-react";

import { useIsDemo } from "@/lib/auth/auth-provider";

/** On every page of the demo: its text boxes are read by strangers. */
export function DemoBar() {
  if (!useIsDemo()) return null;
  return (
    <p className="border-t bg-amber-100 text-sm text-amber-900 dark:bg-amber-950 dark:text-amber-200">
      <span className="mx-auto flex max-w-5xl items-start gap-2 px-4 py-2">
        <InfoIcon className="mt-0.5 size-4 shrink-0" aria-hidden />
        This is a demo. Everyone trying it sees the same wedding, and it starts over every few
        hours. Please don&apos;t type anything private.
      </span>
    </p>
  );
}
