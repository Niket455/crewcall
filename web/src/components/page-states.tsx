import { Loader2Icon, WifiOffIcon } from "lucide-react";

import { Button } from "@/components/ui/button";

export function FullPageLoading({ label = "Loading…" }: { label?: string }) {
  return (
    <div className="flex flex-1 items-center justify-center gap-3 p-8 text-lg text-muted-foreground">
      <Loader2Icon className="size-6 animate-spin" aria-hidden />
      <span role="status">{label}</span>
    </div>
  );
}

export function Offline({ onRetry }: { onRetry: () => void }) {
  return (
    <div className="flex flex-1 flex-col items-center justify-center gap-4 p-8 text-center">
      <WifiOffIcon className="size-10 text-muted-foreground" aria-hidden />
      <p className="text-xl font-semibold">Can&apos;t connect right now</p>
      <p className="max-w-sm text-muted-foreground">
        Check your internet connection. If it&apos;s working, our server may be starting up; this
        can take up to a minute.
      </p>
      <Button size="lg" onClick={onRetry}>
        Try again
      </Button>
    </div>
  );
}
