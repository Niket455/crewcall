"use client";

import { Loader2Icon } from "lucide-react";

import { useReconnecting } from "@/lib/live/status";

/**
 * Says that updates may be late, once the live connection has been gone for a while. Short drops
 * are normal on a phone and stay silent. It floats under the header: pushing the page down would
 * move a button just as someone taps it.
 */
export function LiveStatus() {
  const reconnecting = useReconnecting();
  return (
    <div
      role="status"
      className="pointer-events-none absolute inset-x-0 top-full flex justify-center p-2"
    >
      {reconnecting && (
        <p className="flex items-center gap-2 rounded-full bg-amber-100 px-4 py-2 text-base font-medium text-amber-900 shadow-md dark:bg-amber-950 dark:text-amber-200">
          <Loader2Icon className="size-5 animate-spin" aria-hidden />
          Reconnecting… Updates may be late.
        </p>
      )}
    </div>
  );
}
