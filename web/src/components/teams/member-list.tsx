"use client";

import { useRouter } from "next/navigation";
import { toast } from "sonner";

import { ConfirmButton } from "@/components/confirm-button";
import { Panel, Section } from "@/components/page-shell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { errorText } from "@/lib/api/unwrap";
import { type Member, type Team, useChangeRole, useRemoveMember } from "@/lib/queries/teams";
import { memberActions, sortRoster } from "@/lib/team-permissions";
import { ROLE_HELP, roleLabel } from "@/lib/words";

type Props = {
  team: Team;
  members: Member[];
  myUserId: string;
  ownerId: string | undefined;
  /** No buttons, whatever the role (the demo). */
  readOnly?: boolean;
};

export function MemberList({ team, members, myUserId, ownerId, readOnly = false }: Props) {
  const router = useRouter();
  const remove = useRemoveMember(team.id);
  const changeRole = useChangeRole(team.id);

  return (
    <Section
      title={`Team (${members.length})`}
      action={
        <details className="text-muted-foreground">
          <summary className="flex h-11 cursor-pointer items-center">Who can do what?</summary>
          <ul className="mt-2 flex max-w-sm flex-col gap-1 text-sm">
            <li>
              <b>Owner:</b> {ROLE_HELP.owner}
            </li>
            <li>
              <b>Planner:</b> {ROLE_HELP.planner}
            </li>
            <li>
              <b>Team member:</b> {ROLE_HELP.member}
            </li>
          </ul>
        </details>
      }
    >
      <div className="flex flex-col gap-3">
        {sortRoster(members, ownerId).map((member) => {
          const can = memberActions(team, member, myUserId, ownerId);
          const newRole = member.role === "planner" ? "member" : "planner";
          return (
            <Panel key={member.id} className="flex flex-col gap-3">
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <p className="truncate text-lg font-semibold">
                    {member.full_name}
                    {can.isSelf && <span className="font-normal text-muted-foreground"> (you)</span>}
                  </p>
                  <p className="truncate text-muted-foreground">{member.email}</p>
                </div>
                <Badge variant="secondary" className="h-7 shrink-0 px-3 text-sm">
                  {roleLabel(member.role, can.isOwnerRow)}
                </Badge>
              </div>

              {!readOnly && (can.canChangeRole || can.canRemove || can.canLeave) && (
                <div className="flex flex-wrap gap-2">
                  {can.canChangeRole && (
                    <Button
                      variant="outline"
                      disabled={changeRole.isPending}
                      onClick={() =>
                        changeRole.mutate(
                          { membershipId: member.id, role: newRole },
                          {
                            onSuccess: () =>
                              toast.success(
                                `${member.full_name} is now ${newRole === "planner" ? "a planner" : "a team member"}`,
                              ),
                            onError: (err) => toast.error(errorText(err)),
                          },
                        )
                      }
                    >
                      {newRole === "planner" ? "Make planner" : "Make team member"}
                    </Button>
                  )}
                  {can.canRemove && (
                    <ConfirmButton
                      variant="destructive"
                      title={`Remove ${member.full_name} from ${team.name}?`}
                      description="Their tasks in this team will have no one assigned. They can ask to join again with the code."
                      confirmLabel="Yes, remove"
                      onConfirm={() =>
                        remove
                          .mutateAsync(member.id)
                          .then(() => toast(`${member.full_name} was removed`))
                      }
                    >
                      Remove
                    </ConfirmButton>
                  )}
                  {can.canLeave && (
                    <ConfirmButton
                      variant="destructive"
                      title={`Leave ${team.name}?`}
                      description="You won't see this team's events or tasks any more. To come back, you'll need the code and a planner's OK."
                      confirmLabel="Yes, leave"
                      onConfirm={async () => {
                        await remove.mutateAsync(member.id);
                        toast(`You left ${team.name}`);
                        router.replace("/");
                      }}
                    >
                      Leave team
                    </ConfirmButton>
                  )}
                </div>
              )}
            </Panel>
          );
        })}
      </div>
    </Section>
  );
}
