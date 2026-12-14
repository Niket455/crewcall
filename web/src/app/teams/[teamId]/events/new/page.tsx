import { Suspense } from "react";

import { FullPageLoading } from "@/components/page-states";
import { NewEventScreen } from "./new-event-screen";

export default function NewEventPage() {
  return (
    <Suspense fallback={<FullPageLoading />}>
      <NewEventScreen />
    </Suspense>
  );
}
