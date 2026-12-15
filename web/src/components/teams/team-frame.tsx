"use client";

import { ArrowLeftIcon, CalendarDaysIcon, UsersIcon } from "lucide-react";
import Link from "next/link";
import { useParams, usePathname } from "next/navigation";

import { FullPageLoading } from "@/components/page-states";
import { PageShell, Panel } from "@/components/page-shell";
import { buttonVariants } from "@/components/ui/button";
import { ApiError } from "@/lib/auth/session";
import { blockingError, errorText } from "@/lib/api/unwrap";
import { useIsDemo } from "@/lib/auth/auth-provider";
import { type Team, useTeam } from "@/lib/queries/teams";
import { DEMO_RESTARTED } from "@/lib/words";

/**
 * Everything under /teams/[teamId]: back link, team name, and two big tabs. Loads the team once
 * and hands it to the page, so each tab only fetches what it adds.
 */
export function TeamFrame({ children }: { children: (team: Team) => React.ReactNode }) {
  const { teamId } = useParams<{ teamId: string }>();
  return (
    <PageShell>
      <TeamFrameInner teamId={teamId}>{children}</TeamFrameInner>
    </PageShell>
  );
}

function TeamFrameInner({
  teamId,
  children,
}: {
  teamId: string;
  children: (team: Team) => React.ReactNode;
}) {
  const team = useTeam(teamId);
  const pathname = usePathname();
  const isDemo = useIsDemo();

  const error = blockingError(team);
  if (error) {
    const missing = error instanceof ApiError && error.status === 404;
    return (
      <Panel className="flex flex-col items-start gap-4">
        <p className="text-lg">
          {!missing
            ? errorText(error)
            : isDemo
              ? DEMO_RESTARTED
              : "This team doesn't exist, or you're not in it."}
        </p>
        <Link href="/" className={buttonVariants()}>
          Go to my teams
        </Link>
      </Panel>
    );
  }

  if (!team.data) return <FullPageLoading />;

  const tabs = [
    { href: `/teams/${teamId}`, label: "Events", icon: CalendarDaysIcon },
    { href: `/teams/${teamId}/people`, label: "People", icon: UsersIcon },
  ];

  return (
    <>
      <div className="flex flex-col gap-3">
        <Link
          href="/"
          className="-ml-2 flex h-11 w-fit items-center gap-2 rounded-lg px-2 text-muted-foreground hover:bg-muted"
        >
          <ArrowLeftIcon className="size-5" aria-hidden />
          All teams
        </Link>
        <h1 className="text-3xl font-semibold">{team.data.name}</h1>
        <nav aria-label="Team sections" className="grid grid-cols-2 gap-2">
          {tabs.map(({ href, label, icon: Icon }) => {
            // "Events" also covers its sub-pages, like /teams/[id]/events/new.
            const active =
              pathname === href || (label === "Events" && pathname.startsWith(`${href}/events`));
            return (
              <Link
                key={href}
                href={href}
                aria-current={active ? "page" : undefined}
                className={`flex h-12 items-center justify-center gap-2 rounded-xl text-lg font-medium ring-1 ring-foreground/10 ${
                  active ? "bg-primary text-primary-foreground" : "bg-card hover:bg-muted"
                }`}
              >
                <Icon className="size-5" aria-hidden />
                {label}
              </Link>
            );
          })}
        </nav>
      </div>
      {children(team.data)}
    </>
  );
}
