"use client";

import { LogOutIcon } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";

import { Button } from "@/components/ui/button";
import { useAuth } from "@/lib/auth/auth-provider";
import { APP_NAME } from "@/lib/brand";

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
          <Button variant="ghost" onClick={onLogOut}>
            <LogOutIcon aria-hidden />
            Log out
          </Button>
        )}
      </div>
    </header>
  );
}
