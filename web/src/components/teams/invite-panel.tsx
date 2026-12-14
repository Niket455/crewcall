"use client";

import { CopyIcon, MessageCircleIcon, RefreshCwIcon } from "lucide-react";
import { useSyncExternalStore } from "react";
import { toast } from "sonner";

import { ConfirmButton } from "@/components/confirm-button";
import { Panel, Section } from "@/components/page-shell";
import { Button, buttonVariants } from "@/components/ui/button";
import { APP_NAME } from "@/lib/brand";
import { type Team, useRotateJoinCode } from "@/lib/queries/teams";

const noSubscribe = () => () => {};

/** The site's address, read in the browser only (the server doesn't know which host was used). */
function useOrigin(): string {
  return useSyncExternalStore(
    noSubscribe,
    () => window.location.origin,
    () => "",
  );
}

export function InvitePanel({ team }: { team: Team }) {
  const rotate = useRotateJoinCode(team.id);
  const origin = useOrigin();
  const code = team.join_code ?? "";
  const link = `${origin}/join/${code}`;
  const message = `Join our team "${team.name}" on ${APP_NAME}: ${link}`;

  async function copy() {
    try {
      await navigator.clipboard.writeText(link);
      toast.success("Link copied", { description: "Paste it in WhatsApp, SMS or email." });
    } catch {
      toast.error("Couldn't copy. Press and hold the link to copy it.");
    }
  }

  return (
    <Section
      title="Invite people"
      description="Send this link. People who open it can ask to join; you let them in below."
    >
      <Panel className="flex flex-col gap-4">
        <p className="rounded-lg bg-muted p-3 font-mono text-base break-all select-all">{link}</p>
        <div className="grid gap-2 sm:grid-cols-2">
          <a
            href={`https://wa.me/?text=${encodeURIComponent(message)}`}
            target="_blank"
            rel="noopener noreferrer"
            className={buttonVariants({ size: "lg" })}
          >
            <MessageCircleIcon aria-hidden />
            Share on WhatsApp
          </a>
          <Button size="lg" variant="outline" onClick={copy}>
            <CopyIcon aria-hidden />
            Copy link
          </Button>
        </div>
        <p className="text-muted-foreground">
          Or tell them the code:{" "}
          <span className="font-mono text-lg font-semibold tracking-widest text-foreground">
            {code}
          </span>
        </p>
        <ConfirmButton
          variant="ghost"
          className="self-start"
          title="Make a new link?"
          description="The old link and code will stop working. People already in the team stay in."
          confirmLabel="Yes, make a new link"
          onConfirm={() =>
            rotate.mutateAsync().then(() => toast.success("New link ready. Share it again."))
          }
        >
          <RefreshCwIcon aria-hidden />
          Make a new link
        </ConfirmButton>
      </Panel>
    </Section>
  );
}
