"use client";

import { toast } from "sonner";

import { ConfirmButton } from "@/components/confirm-button";
import { Panel, Section } from "@/components/page-shell";
import { Button } from "@/components/ui/button";
import { errorText } from "@/lib/api/unwrap";
import { type Member, type Team, useApproveMember, useRemoveMember } from "@/lib/queries/teams";

/** Join requests, for planners. "Let in" is the main action, so it's the big, filled button. */
export function WaitingList({
  team,
  pending,
  readOnly = false,
}: {
  team: Team;
  pending: Member[];
  /** Show who is waiting, without the buttons (the demo). */
  readOnly?: boolean;
}) {
  const approve = useApproveMember(team.id);
  const decline = useRemoveMember(team.id);

  return (
    <Section
      title={`Waiting to join (${pending.length})`}
      description={
        readOnly
          ? "With your own account, you let people in here."
          : "Only let in people you know."
      }
    >
      <div className="flex flex-col gap-3">
        {pending.map((member) => (
          <Panel key={member.id} className="flex flex-wrap items-center justify-between gap-3">
            <div className="min-w-0">
              <p className="truncate text-lg font-semibold">{member.full_name}</p>
              <p className="truncate text-muted-foreground">{member.email}</p>
            </div>
            {!readOnly && (
              <div className="flex gap-2">
                <ConfirmButton
                  variant="ghost"
                  title={`Decline ${member.full_name}?`}
                  description="They won't join the team. They can ask again with the code."
                  confirmLabel="Yes, decline"
                  onConfirm={() => decline.mutateAsync(member.id)}
                >
                  Decline
                </ConfirmButton>
                <Button
                  disabled={approve.isPending}
                  onClick={() =>
                    approve.mutate(member.id, {
                      onSuccess: () => toast.success(`${member.full_name} is in the team`),
                      onError: (err) => toast.error(errorText(err)),
                    })
                  }
                >
                  Let in
                </Button>
              </div>
            )}
          </Panel>
        ))}
      </div>
    </Section>
  );
}
