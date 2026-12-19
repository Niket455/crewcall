"use client";

import { ArrowLeftIcon, Loader2Icon, SparklesIcon } from "lucide-react";
import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";

import { DescribeEvent } from "@/components/ai/draft-request";
import { DraftReview } from "@/components/ai/draft-review";
import { FullPageLoading } from "@/components/page-states";
import { PageShell, Panel } from "@/components/page-shell";
import { buttonVariants } from "@/components/ui/button";
import { blockingError, errorText } from "@/lib/api/unwrap";
import { ApiError } from "@/lib/auth/session";
import { WAITING_TEXT, failureText, planHref } from "@/lib/plan-draft";
import { isWaiting, usePlanDraft } from "@/lib/queries/ai";
import { useEvent, useFunctions } from "@/lib/queries/events";

/** /events/[id]/draft?job=<id>: follow an AI draft, then pick what to add to the plan. */
export function DraftScreen() {
  const { eventId } = useParams<{ eventId: string }>();
  const jobId = useSearchParams().get("job") ?? "";
  return (
    <PageShell>
      <DraftView eventId={eventId} jobId={jobId} />
    </PageShell>
  );
}

function DraftView({ eventId, jobId }: { eventId: string; jobId: string }) {
  const event = useEvent(eventId);
  const functions = useFunctions(eventId);
  const draft = usePlanDraft(eventId, jobId);
  const back = (
    <Link
      href={planHref(eventId)}
      className="-ml-2 flex h-11 w-fit items-center gap-2 rounded-lg px-2 text-muted-foreground hover:bg-muted"
    >
      <ArrowLeftIcon className="size-5" aria-hidden />
      {event.data ? event.data.name : "Back to the plan"}
    </Link>
  );

  const error = jobId === "" ? null : (blockingError(event) ?? blockingError(draft));
  if (jobId === "" || error) {
    const missing = jobId === "" || (error instanceof ApiError && error.status === 404);
    return (
      <Notice back={back}>
        {missing ? "This draft isn't here. It may be someone else's." : errorText(error)}
      </Notice>
    );
  }
  const functionsError = blockingError(functions);
  if (functionsError) return <Notice back={back}>{errorText(functionsError)}</Notice>;
  if (!event.data || !functions.data || !draft.data) return <FullPageLoading />;

  const d = draft.data;
  const e = event.data;
  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-2">
        {back}
        <h1 className="flex items-center gap-2 text-3xl font-semibold">
          <SparklesIcon className="size-7 shrink-0" aria-hidden />
          Draft plan
        </h1>
        <p className="text-lg text-muted-foreground">
          Nothing is saved until you tap <strong>Add to the plan</strong>.
        </p>
      </div>

      {isWaiting(d) && (
        <Panel className="flex flex-col gap-3">
          <p className="flex items-center gap-3 text-lg" role="status">
            <Loader2Icon className="size-6 shrink-0 animate-spin" aria-hidden />
            {WAITING_TEXT}
          </p>
          <p className="text-muted-foreground">
            You can leave this page; the draft keeps going, and this link opens it again.
          </p>
          <Quote text={d.description} />
        </Panel>
      )}

      {d.status === "failed" && (
        <Panel className="flex flex-col gap-4">
          <p role="alert" className="text-lg">
            {failureText(d, e.timezone)}
          </p>
          {d.error_code !== "gone" && (
            <DescribeEvent eventId={eventId} initial={d.description} replace />
          )}
        </Panel>
      )}

      {d.status === "done" && d.used && (
        <Panel className="flex flex-col items-start gap-4">
          <p className="text-lg">This draft is already in the plan.</p>
          <Link href={planHref(eventId)} className={buttonVariants()}>
            Open the plan
          </Link>
        </Panel>
      )}

      {d.status === "done" && !d.used && (
        <DraftReview key={d.job_id} draft={d} event={e} functions={functions.data} />
      )}
    </div>
  );
}

function Quote({ text }: { text: string }) {
  return (
    <blockquote className="border-l-4 pl-3 text-muted-foreground italic">{text}</blockquote>
  );
}

function Notice({ back, children }: { back: React.ReactNode; children: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-3">
      {back}
      <Panel className="flex flex-col items-start gap-4">
        <p className="text-lg">{children}</p>
        <Link href="/" className={buttonVariants({ variant: "outline" })}>
          Go to my teams
        </Link>
      </Panel>
    </div>
  );
}
