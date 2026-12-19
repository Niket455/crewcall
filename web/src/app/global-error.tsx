"use client";

import { ErrorScreen } from "@/components/error-screen";
import { APP_NAME } from "@/lib/brand";
import "./globals.css";

// The root layout itself failed: this replaces the whole document, so it brings its own
// <html>, <body> and styles (Next gives it none of the layout's).
export default function GlobalError({ error, retry }: { error: unknown; retry: () => void }) {
  return (
    <html lang="en" className="h-full antialiased">
      <body className="flex min-h-full flex-col text-[17px]">
        <title>{APP_NAME}</title>
        <ErrorScreen error={error} retry={retry} />
      </body>
    </html>
  );
}
