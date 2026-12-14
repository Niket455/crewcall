"use client";

import { useId } from "react";

import { AppHeader } from "@/components/app-header";
import { RequireAuth } from "@/components/require-auth";

/** Header + a signed-in-only, centred page. Every app screen uses it. */
export function PageShell({
  children,
  signedOutTo,
  wide = false,
}: {
  children: React.ReactNode;
  signedOutTo?: "login" | "register";
  /** Room for a board (the event's task columns). Narrow content inside uses <Narrow>. */
  wide?: boolean;
}) {
  return (
    <>
      <AppHeader />
      <RequireAuth signedOutTo={signedOutTo}>
        <main
          className={`mx-auto flex w-full ${wide ? "max-w-7xl" : "max-w-3xl"} flex-1 flex-col gap-8 p-4 pb-16`}
        >
          {children}
        </main>
      </RequireAuth>
    </>
  );
}

export function Section({
  title,
  description,
  action,
  children,
}: {
  title: string;
  description?: React.ReactNode;
  action?: React.ReactNode;
  children: React.ReactNode;
}) {
  // Named by its heading, so screen readers can jump between sections.
  const headingId = useId();
  return (
    <section aria-labelledby={headingId} className="flex flex-col gap-3">
      <div className="flex flex-wrap items-end justify-between gap-2">
        <div>
          <h2 id={headingId} className="text-xl font-semibold">
            {title}
          </h2>
          {description && <p className="text-muted-foreground">{description}</p>}
        </div>
        {action}
      </div>
      {children}
    </section>
  );
}

/** The usual reading width, inside a wide page. */
export function Narrow({ children }: { children: React.ReactNode }) {
  return <div className="mx-auto flex w-full max-w-3xl flex-col gap-8">{children}</div>;
}

/** A plain bordered box, used for list rows and small panels. */
export function Panel({ className = "", children }: { className?: string; children: React.ReactNode }) {
  return (
    <div className={`rounded-2xl bg-card p-4 ring-1 ring-foreground/10 ${className}`}>{children}</div>
  );
}
