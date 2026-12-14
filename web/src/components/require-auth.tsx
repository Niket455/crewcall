"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { FullPageLoading, Offline } from "@/components/page-states";
import { useAuth } from "@/lib/auth/auth-provider";

/** Shows the page only when signed in; otherwise sends the user to /login and back here after. */
export function RequireAuth({ children }: { children: React.ReactNode }) {
  const auth = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (auth.status !== "signed-out") return;
    const here = window.location.pathname + window.location.search;
    router.replace(`/login?next=${encodeURIComponent(here)}`);
  }, [auth.status, router]);

  if (auth.status === "signed-in") return children;
  if (auth.status === "offline") return <Offline onRetry={auth.retry} />;
  return <FullPageLoading />;
}
