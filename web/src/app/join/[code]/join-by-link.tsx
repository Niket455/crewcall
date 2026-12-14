"use client";

import { CheckCircle2Icon, UsersIcon } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";

import { FormError } from "@/components/form-field";
import { PageShell, Panel } from "@/components/page-shell";
import { Button, buttonVariants } from "@/components/ui/button";
import { ApiError } from "@/lib/auth/session";
import { errorText } from "@/lib/api/unwrap";
import { useJoinTeam } from "@/lib/queries/teams";

/** Opened from a link a planner shared (e.g. on WhatsApp). One button, nothing to type. */
export function JoinByLink() {
  const { code } = useParams<{ code: string }>();
  return (
    <PageShell signedOutTo="register">
      <JoinCard code={decodeURIComponent(code).toUpperCase()} />
    </PageShell>
  );
}

function JoinCard({ code }: { code: string }) {
  const join = useJoinTeam();
  const goHome = (
    <Link href="/" className={buttonVariants({ size: "lg" })}>
      Go to my teams
    </Link>
  );

  if (join.isSuccess) {
    return (
      <Panel className="flex flex-col items-center gap-4 p-8 text-center">
        <CheckCircle2Icon className="size-12 text-green-600" aria-hidden />
        <h1 className="text-2xl font-semibold">Request sent to {join.data.team_name}</h1>
        <p className="text-lg text-muted-foreground">
          A planner will let you in soon. You&apos;ll see the team on your home screen.
        </p>
        {goHome}
      </Panel>
    );
  }

  // Already asked or already in: not a problem, just say so and move on.
  const alreadyDone = join.error instanceof ApiError && join.error.status === 409;

  return (
    <Panel className="flex flex-col items-center gap-5 p-8 text-center">
      <UsersIcon className="size-12 text-muted-foreground" aria-hidden />
      <h1 className="text-2xl font-semibold">You&apos;re invited to join a team</h1>
      <p className="text-muted-foreground">
        Team code <span className="font-mono text-lg font-semibold tracking-widest">{code}</span>
      </p>
      <FormError message={join.isError ? errorText(join.error) : null} />
      {alreadyDone ? (
        goHome
      ) : (
        <Button
          size="lg"
          className="w-full max-w-xs"
          disabled={join.isPending}
          onClick={() => join.mutate(code)}
        >
          {join.isPending ? "Joining…" : "Join the team"}
        </Button>
      )}
    </Panel>
  );
}
