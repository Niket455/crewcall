"use client";

import { FullPageLoading } from "@/components/page-states";
import { InvitePanel } from "@/components/teams/invite-panel";
import { MemberList } from "@/components/teams/member-list";
import { TeamFrame } from "@/components/teams/team-frame";
import { TeamSettings } from "@/components/teams/team-settings";
import { WaitingList } from "@/components/teams/waiting-list";
import { blockingError, errorText } from "@/lib/api/unwrap";
import { useAuth, useIsDemo } from "@/lib/auth/auth-provider";
import { type Team, useMembers, useWorkspace } from "@/lib/queries/teams";
import { canManageRequests } from "@/lib/team-permissions";

export function PeopleScreen() {
  return <TeamFrame>{(team) => <People team={team} />}</TeamFrame>;
}

function People({ team }: { team: Team }) {
  const auth = useAuth();
  const isDemo = useIsDemo();
  const members = useMembers(team.id);
  const workspace = useWorkspace(team.workspace_id);

  const error = blockingError(members);
  if (error) return <p role="alert">{errorText(error)}</p>;
  if (!members.data) return <FullPageLoading />;
  if (auth.status !== "signed-in") return null;

  const pending = members.data.filter((m) => m.status === "pending");
  const approved = members.data.filter((m) => m.status === "approved");
  const planner = canManageRequests(team);

  return (
    <>
      {planner && pending.length > 0 && <WaitingList team={team} pending={pending} readOnly={isDemo} />}
      {planner && !isDemo && <InvitePanel team={team} />}
      <MemberList
        team={team}
        members={approved}
        myUserId={auth.user.id}
        ownerId={workspace.data?.owner_id}
        readOnly={isDemo}
      />
      {team.is_owner && <TeamSettings team={team} />}
    </>
  );
}
