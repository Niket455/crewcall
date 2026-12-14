"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { AuthCard } from "@/components/auth-card";
import { FormError, FormField } from "@/components/form-field";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api/client";
import { useAuth } from "@/lib/auth/auth-provider";
import { apiError, ApiError } from "@/lib/auth/session";
import { safeNextPath } from "@/lib/next-url";

export default function RegisterPage() {
  const auth = useAuth();
  const router = useRouter();
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  useEffect(() => {
    if (auth.status === "signed-in") router.replace(safeNextPath(window.location.search));
  }, [auth.status, router]);

  async function onSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const email = String(form.get("email"));
    const password = String(form.get("password"));
    setError(null);
    setPending(true);
    try {
      const { response } = await api.POST("/auth/register", {
        body: { full_name: String(form.get("full_name")), email, password },
      });
      if (!response.ok) throw await apiError(response);
      await auth.signIn(email, password); // straight in: no second form to fill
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

  return (
    <AuthCard title="Create your account">
      <form onSubmit={onSubmit} className="flex flex-col gap-5">
        <FormField label="Your name" name="full_name" autoComplete="name" required maxLength={120} />
        <FormField label="Email" name="email" type="email" autoComplete="email" required />
        <FormField
          label="Password"
          name="password"
          type="password"
          autoComplete="new-password"
          hint="At least 8 characters."
          required
          minLength={8}
          maxLength={128}
        />
        <FormError message={error} />
        <Button type="submit" size="lg" disabled={pending}>
          {pending ? "Creating account…" : "Create account"}
        </Button>
      </form>
      <p className="mt-6 text-center">
        Already have an account?{" "}
        <Link
          href="/login"
          onClick={(e) => {
            e.preventDefault();
            router.push(`/login${window.location.search}`);
          }}
          className="font-semibold text-primary underline underline-offset-4"
        >
          Log in
        </Link>
      </p>
    </AuthCard>
  );
}
