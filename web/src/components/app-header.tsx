"use client";

import { BellIcon, LogOutIcon } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";

import { DemoBar } from "@/components/demo-bar";
import { LiveStatus } from "@/components/live-status";
import { Button, buttonVariants } from "@/components/ui/button";
import { useAuth } from "@/lib/auth/auth-provider";
import { APP_NAME } from "@/lib/brand";
import { badgeText, bellLabel } from "@/lib/notification-words";
import { useUnreadCount } from "@/lib/queries/notifications";

export function AppHeader() {
  const auth = useAuth();
  const router = useRouter();

  async function onLogOut() {
    await auth.signOut();
    router.replace("/login");
  }

  return (
    <header className="sticky top-0 z-10 border-b bg-background/95 backdrop-blur">
      <div className="mx-auto flex h-16 max-w-5xl items-center justify-between gap-3 px-4">
        <Link href="/" className="text-xl font-bold tracking-tight">
          {APP_NAME}
        </Link>
        {auth.status === "signed-in" && (
          <div className="flex items-center gap-1">
            <Bell />
            <Button variant="ghost" onClick={onLogOut}>
              <LogOutIcon aria-hidden />
              Log out
            </Button>
          </div>
        )}
      </div>
      <LiveStatus />
      <DemoBar />
    </header>
  );
}

/** "Alerts" with a red count of new ones: a word and a number, never a lone red dot. */
function Bell() {
  const unread = useUnreadCount();
  const here = usePathname() === "/notifications";
  const count = unread.data ?? 0;
  return (
    <Link
      href="/notifications"
      aria-label={bellLabel(count)}
      aria-current={here ? "page" : undefined}
      className={buttonVariants({ variant: here ? "secondary" : "ghost" })}
    >
      <BellIcon aria-hidden />
      Alerts
      {count > 0 && (
        <span
          aria-hidden
          className="ml-0.5 inline-flex h-6 min-w-6 items-center justify-center rounded-full bg-red-600 px-1.5 text-sm font-semibold text-white"
        >
          {badgeText(count)}
        </span>
      )}
    </Link>
  );
}
