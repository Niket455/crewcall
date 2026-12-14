"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";

import { ConfirmButton } from "@/components/confirm-button";
import { FormError } from "@/components/form-field";
import { Panel, Section } from "@/components/page-shell";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { errorText } from "@/lib/api/unwrap";
import { type Team, useDeleteTeam, useRenameTeam } from "@/lib/queries/teams";

/** Owner only: rename or delete the team. Deleting asks you to type the name first. */
export function TeamSettings({ team }: { team: Team }) {
  const router = useRouter();
  const rename = useRenameTeam(team.id);
  const remove = useDeleteTeam(team.id);
  const [name, setName] = useState(team.name);
  const [typed, setTyped] = useState("");

  return (
    <Section title="Team settings" description="Only you, the owner, can see this.">
      <Panel className="flex flex-col gap-6">
        <form
          className="flex flex-col gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            rename.mutate(name.trim(), { onSuccess: () => toast.success("Team renamed") });
          }}
        >
          <Label htmlFor="team-name">Team name</Label>
          <div className="flex gap-2">
            <Input
              id="team-name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              maxLength={120}
              required
            />
            <Button
              type="submit"
              className="h-12"
              disabled={rename.isPending || !name.trim() || name.trim() === team.name}
            >
              Save
            </Button>
          </div>
          <FormError message={rename.isError ? errorText(rename.error) : null} />
        </form>

        <ConfirmButton
          variant="destructive"
          className="self-start"
          title={`Delete ${team.name}?`}
          description="This deletes the team with all its events, tasks and comments, for everyone. It can't be undone."
          confirmLabel="Delete forever"
          canConfirm={typed.trim() === team.name}
          extra={
            <div className="flex flex-col gap-2">
              <Label htmlFor="confirm-name">Type the team name to confirm: {team.name}</Label>
              <Input
                id="confirm-name"
                value={typed}
                onChange={(e) => setTyped(e.target.value)}
                autoComplete="off"
              />
            </div>
          }
          onConfirm={async () => {
            await remove.mutateAsync();
            toast(`${team.name} was deleted`);
            router.replace("/");
          }}
        >
          Delete team
        </ConfirmButton>
      </Panel>
    </Section>
  );
}
