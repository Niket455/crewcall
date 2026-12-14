"use client";

import { ChevronRightIcon, ClockIcon } from "lucide-react";
import Link from "next/link";
import { toast } from "sonner";

import { Panel } from "@/components/page-shell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { errorText } from "@/lib/api/unwrap";
import { type MyTeam, useRemoveMember } from "@/lib/queries/teams";
import { roleLabel } from "@/lib/words";

export function TeamLink({ team, isOwner }: { team: MyTeam; isOwner: boolean }) {
  return (
    <Link
      href={`/teams/${team.team_id}`}
      className="flex min-h-20 items-center justify-between gap-3 rounded-2xl bg-card p-4 ring-1 ring-foreground/10 transition-colors hover:bg-muted focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none"
    >
      <div className="flex min-w-0 flex-col gap-1">
        <span className="truncate text-xl font-semibold">{team.team_name}</span>
        <span className="truncate text-muted-foreground">{team.workspace_name}</span>
      </div>
      <div className="flex shrink-0 items-center gap-2">
        <Badge variant="secondary" className="h-7 px-3 text-sm">
          {roleLabel(team.role, isOwner)}
        </Badge>
        <ChevronRightIcon className="size-6 text-muted-foreground" aria-hidden />
      </div>
    </Link>
  );
}

export function PendingRequest({ team }: { team: MyTeam }) {
  const cancel = useRemoveMember(team.team_id);
  return (
    <Panel className="flex flex-wrap items-center justify-between gap-3">
      <div className="flex items-center gap-3">
        <ClockIcon className="size-6 shrink-0 text-amber-600" aria-hidden />
        <div>
          <p className="text-lg font-semibold">{team.team_name}</p>
          <p className="text-muted-foreground">Waiting for a planner to let you in</p>
        </div>
      </div>
      <Button
        variant="ghost"
        disabled={cancel.isPending}
        onClick={() =>
          cancel.mutate(team.membership_id, {
            onSuccess: () => toast("Request cancelled"),
            onError: (err) => toast.error(errorText(err)),
          })
        }
      >
        Cancel request
      </Button>
    </Panel>
  );
}
