"use client";

import { useState } from "react";

import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import { errorText } from "@/lib/api/unwrap";

type Props = {
  /** The button on the page, e.g. "Remove". */
  children: React.ReactNode;
  /** The question, e.g. "Remove Ravi from Decor?" */
  title: string;
  /** What will happen, in plain words. */
  description: React.ReactNode;
  /** The button inside the dialog, e.g. "Yes, remove". */
  confirmLabel: string;
  onConfirm: () => Promise<unknown>;
  variant?: React.ComponentProps<typeof Button>["variant"];
  size?: React.ComponentProps<typeof Button>["size"];
  className?: string;
  /** Extra content inside the dialog; return false from `canConfirm` to keep the button off. */
  extra?: React.ReactNode;
  canConfirm?: boolean;
};

/**
 * A button that asks first. For actions that can't be undone (remove, leave, delete, new code).
 * Status changes use an "Undo" toast instead: asking every time would slow helpers down.
 */
export function ConfirmButton({
  children,
  title,
  description,
  confirmLabel,
  onConfirm,
  variant = "outline",
  size,
  className,
  extra,
  canConfirm = true,
}: Props) {
  const [open, setOpen] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function confirm() {
    setPending(true);
    setError(null);
    try {
      await onConfirm();
      setOpen(false);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <>
      <Button variant={variant} size={size} className={className} onClick={() => setOpen(true)}>
        {children}
      </Button>
      <AlertDialog
        open={open}
        onOpenChange={(next) => {
          if (!pending) setOpen(next);
          if (!next) setError(null);
        }}
      >
        <AlertDialogContent className="data-[size=default]:max-w-md data-[size=default]:sm:max-w-md">
          <AlertDialogHeader>
            <AlertDialogTitle className="text-xl">{title}</AlertDialogTitle>
            <AlertDialogDescription className="text-base">{description}</AlertDialogDescription>
          </AlertDialogHeader>
          {extra}
          {error && (
            <p role="alert" className="rounded-lg bg-destructive/10 p-3 text-destructive">
              {error}
            </p>
          )}
          <AlertDialogFooter>
            <AlertDialogCancel disabled={pending}>Cancel</AlertDialogCancel>
            <Button
              variant={variant === "destructive" ? "destructive" : "default"}
              onClick={confirm}
              disabled={pending || !canConfirm}
            >
              {pending ? "Please wait…" : confirmLabel}
            </Button>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </>
  );
}
