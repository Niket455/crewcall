import { Suspense } from "react";

import { FullPageLoading } from "@/components/page-states";
import { DraftScreen } from "./draft-screen";

export default function DraftPage() {
  return (
    <Suspense fallback={<FullPageLoading />}>
      <DraftScreen />
    </Suspense>
  );
}
