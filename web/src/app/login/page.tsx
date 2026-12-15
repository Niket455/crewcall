"use client";

import { ClipboardListIcon, HandHelpingIcon } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { AuthCard } from "@/components/auth-card";
import { FormError, FormField } from "@/components/form-field";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api/client";
import { useAuth } from "@/lib/auth/auth-provider";
import { ApiError, type DemoRole } from "@/lib/auth/session";
import { safeNextPath } from "@/lib/next-url";

export default function LoginPage() {
  const auth = useAuth();
  const router = useRouter();
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState<"login" | DemoRole | null>(null);

  // Next keeps this page alive, hidden, after we leave it, and shows the same one again after
  // logging out. Effects are cleaned up on hiding: make the buttons work again for then.
  useEffect(() => () => setPending(null), []);

  // Already logged in (e.g. opened /login in a new tab): go straight on.
  useEffect(() => {
    if (pending === "planner" || pending === "helper") return; // onTryDemo picks the page
    if (auth.status === "signed-in") router.replace(safeNextPath(window.location.search));
  }, [auth.status, pending, router]);

  async function onSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    setError(null);
    setPending("login");
    try {
      await auth.signIn(String(form.get("email")), String(form.get("password")));
      formElement.reset(); // don't leave the password in the hidden page
      router.replace(safeNextPath(window.location.search));
    } catch (err) {
      setError(errorMessage(err));
      setPending(null);
    }
  }

  async function onTryDemo(role: DemoRole) {
    setError(null);
    setPending(role);
    try {
      await auth.signInDemo(role);
      router.replace(role === "planner" ? await demoTeamPath() : "/");
    } catch (err) {
      setError(errorMessage(err));
      setPending(null);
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
        <Button type="submit" size="lg" disabled={pending !== null}>
          {pending === "login" ? "Logging in…" : "Log in"}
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
      <section aria-labelledby="demo" className="mt-6 flex flex-col gap-3 border-t pt-6">
        <div>
          <h2 id="demo" className="text-lg font-semibold">
            Just looking?
          </h2>
          <p className="text-muted-foreground">
            Try it with a made-up wedding. No account needed.
          </p>
        </div>
        <div className="grid gap-2 sm:grid-cols-2">
          <Button
            variant="outline"
            size="lg"
            disabled={pending !== null}
            onClick={() => onTryDemo("planner")}
          >
            <ClipboardListIcon aria-hidden />
            {pending === "planner" ? "Opening…" : "Try as planner"}
          </Button>
          <Button
            variant="outline"
            size="lg"
            disabled={pending !== null}
            onClick={() => onTryDemo("helper")}
          >
            <HandHelpingIcon aria-hidden />
            {pending === "helper" ? "Opening…" : "Try as helper"}
          </Button>
        </div>
      </section>
    </AuthCard>
  );
}

function errorMessage(err: unknown): string {
  return err instanceof ApiError
    ? err.message
    : "Can't connect right now. Check your internet and try again.";
}

/** The demo planner starts on the team's dashboard: the home page has only tasks given to you,
 * and planners give them to others. */
async function demoTeamPath(): Promise<string> {
  const { data } = await api.GET("/teams");
  return data?.[0] ? `/teams/${data[0].team_id}` : "/";
}
