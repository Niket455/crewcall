"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { FormError, FormField } from "@/components/form-field";
import { Button } from "@/components/ui/button";
import { errorText } from "@/lib/api/unwrap";
import { useCreateTeam, type Workspace } from "@/lib/queries/teams";

/**
 * "Set up a team". A planner with no company yet names it here too: we never show the word
 * "workspace". With several companies, they pick one.
 */
export function CreateTeamForm({ ownedWorkspaces }: { ownedWorkspaces: Workspace[] }) {
  const router = useRouter();
  const create = useCreateTeam();
  const [workspaceId, setWorkspaceId] = useState(ownedWorkspaces[0]?.id);

  function onSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    create.mutate(
      {
        workspaceId,
        workspaceName: String(form.get("workspace_name") ?? ""),
        teamName: String(form.get("team_name")),
      },
      // Next step for a new team is always inviting people.
      { onSuccess: (team) => router.push(`/teams/${team.id}/people`) },
    );
  }

  return (
    <form onSubmit={onSubmit} className="flex flex-col gap-5">
      {ownedWorkspaces.length === 0 && (
        <FormField
          label="Your company or group name"
          name="workspace_name"
          placeholder="e.g. Rao Weddings"
          hint="You only do this once. All your teams go under it."
          required
          maxLength={120}
        />
      )}
      {ownedWorkspaces.length > 1 && (
        <fieldset className="flex flex-col gap-2">
          <legend className="mb-2 font-medium">Which company is this team for?</legend>
          {ownedWorkspaces.map((ws) => (
            <label
              key={ws.id}
              className="flex h-12 cursor-pointer items-center gap-3 rounded-lg border px-3 has-checked:border-primary has-checked:bg-muted"
            >
              <input
                type="radio"
                name="workspace"
                className="size-5"
                checked={workspaceId === ws.id}
                onChange={() => setWorkspaceId(ws.id)}
              />
              {ws.name}
            </label>
          ))}
        </fieldset>
      )}
      <FormField
        label="Team name"
        name="team_name"
        placeholder="e.g. Decor"
        hint={
          ownedWorkspaces.length === 1
            ? `A group of people who work together, in ${ownedWorkspaces[0].name}.`
            : "A group of people who work together, e.g. Decor, Catering, Family."
        }
        required
        maxLength={120}
      />
      <FormError message={create.isError ? errorText(create.error) : null} />
      <Button type="submit" size="lg" disabled={create.isPending}>
        {create.isPending ? "Setting up…" : "Set up team"}
      </Button>
    </form>
  );
}
