import { notFound } from "next/navigation";

import { BreakThisPage } from "./break-this-page";

// Only in `npm run dev`: a button that makes this screen crash, to see the error page (and, with
// NEXT_PUBLIC_SENTRY_DSN set, the Sentry report). A production build answers 404.
export default function DevErrorPage() {
  if (process.env.NODE_ENV === "production") notFound();
  return <BreakThisPage />;
}
