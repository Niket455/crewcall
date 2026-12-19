"use client";

import { ErrorScreen } from "@/components/error-screen";

// One screen failed. The root layout (and so the header) still works.
export default function Error({ error, retry }: { error: unknown; retry: () => void }) {
  return <ErrorScreen error={error} retry={retry} />;
}
