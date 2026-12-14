import { Suspense } from "react";

import { FullPageLoading } from "@/components/page-states";
import { TeamEventsScreen } from "./team-events-screen";

export default function TeamPage() {
  return (
    <Suspense fallback={<FullPageLoading />}>
      <TeamEventsScreen />
    </Suspense>
  );
}
