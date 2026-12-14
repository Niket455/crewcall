"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { FullPageLoading, Offline } from "@/components/page-states";
import { useAuth } from "@/lib/auth/auth-provider";

/**
 * Shows the page only when signed in; otherwise sends the user to /login (or /register) and back
 * here after. Join links use "register": whoever opens one usually has no account yet.
 */
export function RequireAuth({
  children,
  signedOutTo = "login",
}: {
  children: React.ReactNode;
  signedOutTo?: "login" | "register";
}) {
  const auth = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (auth.status !== "signed-out") return;
    const here = window.location.pathname + window.location.search;
    router.replace(`/${signedOutTo}?next=${encodeURIComponent(here)}`);
  }, [auth.status, router, signedOutTo]);

  if (auth.status === "signed-in") return children;
  if (auth.status === "offline") return <Offline onRetry={auth.retry} />;
  return <FullPageLoading />;
}
