"use client";

import { AppHeader } from "@/components/app-header";
import { RequireAuth } from "@/components/require-auth";
import { useAuth } from "@/lib/auth/auth-provider";

export default function HomePage() {
  return (
    <>
      <AppHeader />
      <RequireAuth>
        <Home />
      </RequireAuth>
    </>
  );
}

function Home() {
  const auth = useAuth();
  const firstName = auth.status === "signed-in" ? auth.user.full_name.split(" ")[0] : "";
  return (
    <main className="mx-auto w-full max-w-5xl flex-1 p-4">
      <h1 className="text-3xl font-semibold">Hi, {firstName}</h1>
      {/* Slice 2 replaces this with the teams list and "Join a team". */}
      <p className="mt-2 text-lg text-muted-foreground">Your teams will show here.</p>
    </main>
  );
}
