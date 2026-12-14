"use client";

import { useState } from "react";
import { toast } from "sonner";

import { FormError } from "@/components/form-field";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { errorText } from "@/lib/api/unwrap";
import { useJoinTeam } from "@/lib/queries/teams";

/** Type the code your planner gave you. Sends a join request that a planner approves. */
export function JoinTeamForm() {
  const join = useJoinTeam();
  const [code, setCode] = useState("");

  async function onSubmit(event: React.FormEvent) {
    event.preventDefault();
    join.mutate(code.trim(), {
      onSuccess: (membership) => {
        setCode("");
        toast.success(`Request sent to ${membership.team_name}`, {
          description: "A planner will let you in soon.",
        });
      },
    });
  }

  return (
    <form onSubmit={onSubmit} className="flex flex-col gap-3">
      <Label htmlFor="join-code">Team code</Label>
      <div className="flex gap-2">
        <Input
          id="join-code"
          value={code}
          onChange={(e) => setCode(e.target.value.toUpperCase())}
          placeholder="e.g. K7M2QX9P"
          autoCapitalize="characters"
          autoComplete="off"
          spellCheck={false}
          maxLength={20}
          required
          className="font-mono text-lg tracking-widest uppercase placeholder:font-sans placeholder:tracking-normal placeholder:normal-case"
        />
        <Button type="submit" className="h-12 px-6" disabled={join.isPending || !code.trim()}>
          {join.isPending ? "Joining…" : "Join"}
        </Button>
      </div>
      <p className="text-sm text-muted-foreground">Ask your planner for the code or the link.</p>
      <FormError message={join.isError ? errorText(join.error) : null} />
    </form>
  );
}
