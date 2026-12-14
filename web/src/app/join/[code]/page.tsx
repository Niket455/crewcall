import { Suspense } from "react";

import { FullPageLoading } from "@/components/page-states";
import { JoinByLink } from "./join-by-link";

// The code is only known at request time, so the part that reads it streams in behind Suspense
// (required with Cache Components); the rest of the page is a static shell.
export default function JoinPage() {
  return (
    <Suspense fallback={<FullPageLoading />}>
      <JoinByLink />
    </Suspense>
  );
}
