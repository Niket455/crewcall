"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { AuthCard } from "@/components/auth-card";
import { FormError, FormField } from "@/components/form-field";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/lib/auth/auth-provider";
import { ApiError } from "@/lib/auth/session";
import { safeNextPath } from "@/lib/next-url";

export default function LoginPage() {
  const auth = useAuth();
  const router = useRouter();
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  // Already logged in (e.g. opened /login in a new tab): go straight on.
  useEffect(() => {
    if (auth.status === "signed-in") router.replace(safeNextPath(window.location.search));
  }, [auth.status, router]);

  async function onSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setError(null);
    setPending(true);
    try {
      await auth.signIn(String(form.get("email")), String(form.get("password")));
      router.replace(safeNextPath(window.location.search));
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "Can't connect right now. Check your internet and try again.",
      );
      setPending(false);
    }
  }

  function signUpHref() {
    // Keep `next` so a helper who opened a join link comes back to it after signing up.
    return typeof window === "undefined" ? "/register" : `/register${window.location.search}`;
  }

  return (
    <AuthCard title="Log in">
      <form onSubmit={onSubmit} className="flex flex-col gap-5">
        <FormField label="Email" name="email" type="email" autoComplete="email" required />
        <FormField
          label="Password"
          name="password"
          type="password"
          autoComplete="current-password"
          required
        />
        <FormError message={error} />
        <Button type="submit" size="lg" disabled={pending}>
          {pending ? "Logging in…" : "Log in"}
        </Button>
      </form>
      <p className="mt-6 text-center">
        New here?{" "}
        <Link
          href="/register"
          onClick={(e) => {
            e.preventDefault();
            router.push(signUpHref());
          }}
          className="font-semibold text-primary underline underline-offset-4"
        >
          Create an account
        </Link>
      </p>
    </AuthCard>
  );
}
