import { Suspense } from "react";

import { FullPageLoading } from "@/components/page-states";
import { PeopleScreen } from "./people-screen";

export default function TeamPeoplePage() {
  return (
    <Suspense fallback={<FullPageLoading />}>
      <PeopleScreen />
    </Suspense>
  );
}
