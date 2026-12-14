import { Suspense } from "react";

import { FullPageLoading } from "@/components/page-states";
import { EventScreen } from "./event-screen";

export default function EventPage() {
  return (
    <Suspense fallback={<FullPageLoading />}>
      <EventScreen />
    </Suspense>
  );
}
