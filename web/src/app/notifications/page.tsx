import { Suspense } from "react";

import { FullPageLoading } from "@/components/page-states";
import { NotificationsScreen } from "./notifications-screen";

export default function NotificationsPage() {
  return (
    <Suspense fallback={<FullPageLoading />}>
      <NotificationsScreen />
    </Suspense>
  );
}
