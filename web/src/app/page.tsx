"use client";

import { PlusIcon } from "lucide-react";
import { Suspense, useState } from "react";

import { FullPageLoading } from "@/components/page-states";
import { PageShell, Panel, Section } from "@/components/page-shell";
import { MyTasks } from "@/components/tasks/my-tasks";
import { CreateTeamForm } from "@/components/teams/create-team-form";
import { JoinTeamForm } from "@/components/teams/join-team-form";
import { PendingRequest, TeamLink } from "@/components/teams/team-list";
import { Button } from "@/components/ui/button";
import { blockingError, errorText } from "@/lib/api/unwrap";
import { useAuth, useIsDemo } from "@/lib/auth/auth-provider";
import { useMyTeams, useWorkspaces, type Workspace } from "@/lib/queries/teams";

export default function HomePage() {
  return (
    <PageShell>
      <Home />
    </PageShell>
  );
}

function Home() {
  const auth = useAuth();
  const isDemo = useIsDemo();
  const teams = useMyTeams();
  const workspaces = useWorkspaces();

  if (auth.status !== "signed-in") return null;
  const error = blockingError(teams);
  if (error) return <p role="alert">{errorText(error)}</p>;
  if (!teams.data || workspaces.isPending) return <FullPageLoading />;

  const me = auth.user;
  const owned = (workspaces.data ?? []).filter((ws) => ws.owner_id === me.id);
  const ownedIds = new Set(owned.map((ws) => ws.id));
  const approved = teams.data.filter((t) => t.status === "approved");
  const pending = teams.data.filter((t) => t.status === "pending");
  const isNew = approved.length === 0 && pending.length === 0;

  return (
    <>
      <h1 className="text-3xl font-semibold">Hi, {me.full_name.split(" ")[0]}</h1>

      {/* First thing on the page: helpers open the app to see what to do. */}
      {approved.length > 0 && (
        <Suspense fallback={null}>
          <MyTasks userId={me.id} />
        </Suspense>
      )}

      {approved.length > 0 && (
        <Section title="Your teams">
          <div className="flex flex-col gap-3">
            {approved.map((team) => (
              <TeamLink
                key={team.membership_id}
                team={team}
                isOwner={ownedIds.has(team.workspace_id)}
              />
            ))}
          </div>
        </Section>
      )}

      {pending.length > 0 && (
        <Section title="Waiting to join">
          <div className="flex flex-col gap-3">
            {pending.map((team) => (
              <PendingRequest key={team.membership_id} team={team} />
            ))}
          </div>
        </Section>
      )}

      {!isDemo && <JoinOrCreate isNew={isNew} owned={owned} />}
    </>
  );
}

/** Getting into a team, or starting one. */
function JoinOrCreate({ isNew, owned }: { isNew: boolean; owned: Workspace[] }) {
  const [showCreate, setShowCreate] = useState(false);
  const createSection = (
    <Section
      title="Set up a team"
      description="For planners: make a team, then invite your people."
    >
      <Panel>
        <CreateTeamForm ownedWorkspaces={owned} />
      </Panel>
    </Section>
  );
  return (
    <>
      <Section
        title="Join a team"
        description={isNew ? "Got a code from your planner? Type it here." : undefined}
      >
        <Panel>
          <JoinTeamForm />
        </Panel>
      </Section>

      {/* Planners set up teams; helpers rarely need this, so it stays folded away for them. */}
      {owned.length > 0 || showCreate ? (
        createSection
      ) : (
        <Button variant="ghost" className="self-start" onClick={() => setShowCreate(true)}>
          <PlusIcon aria-hidden />
          Planning events yourself? Set up a team
        </Button>
      )}
    </>
  );
}
