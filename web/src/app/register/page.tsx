"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { AuthCard } from "@/components/auth-card";
import { FormError, FormField } from "@/components/form-field";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/lib/auth/auth-provider";
import { ApiError, register } from "@/lib/auth/session";
import { safeNextPath } from "@/lib/next-url";

export default function RegisterPage() {
  const auth = useAuth();
  const router = useRouter();
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  // Next keeps this page alive, hidden, after we leave it, and shows the same one again after
  // logging out. Effects are cleaned up on hiding: make the buttons work again for then.
  useEffect(() => () => setPending(false), []);

  useEffect(() => {
    if (auth.status === "signed-in") router.replace(safeNextPath(window.location.search));
  }, [auth.status, router]);

  async function onSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    const email = String(form.get("email"));
    const password = String(form.get("password"));
    setError(null);
    setPending(true);
    try {
      await register({ full_name: String(form.get("full_name")), email, password });
      await auth.signIn(email, password); // straight in: no second form to fill
      formElement.reset(); // don't leave the password in the hidden page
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
        <p className="rounded-lg bg-muted p-3 text-sm">
          This is a portfolio project. Please don&apos;t enter real client data.
        </p>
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
