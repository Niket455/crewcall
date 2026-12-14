import { useId, useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

type Props = Omit<React.ComponentProps<typeof Input>, "id"> & {
  label: string;
  hint?: string;
};

/** A labelled input with an optional hint underneath. Password fields get a Show/Hide button. */
export function FormField({ label, hint, type, ...props }: Props) {
  const id = useId();
  const hintId = `${id}-hint`;
  const [visible, setVisible] = useState(false);
  const isPassword = type === "password";

  return (
    <div className="flex flex-col gap-2">
      <Label htmlFor={id}>{label}</Label>
      <div className="flex gap-2">
        <Input
          id={id}
          type={isPassword && visible ? "text" : type}
          aria-describedby={hint ? hintId : undefined}
          {...props}
        />
        {isPassword && (
          <Button
            type="button"
            variant="outline"
            className="h-12 w-20"
            onClick={() => setVisible((v) => !v)}
            aria-pressed={visible}
          >
            {visible ? "Hide" : "Show"}
          </Button>
        )}
      </div>
      {hint && (
        <p id={hintId} className="text-sm text-muted-foreground">
          {hint}
        </p>
      )}
    </div>
  );
}

export function FormError({ message }: { message: string | null }) {
  if (!message) return null;
  return (
    <p role="alert" className="rounded-lg bg-destructive/10 p-3 text-base text-destructive">
      {message}
    </p>
  );
}
