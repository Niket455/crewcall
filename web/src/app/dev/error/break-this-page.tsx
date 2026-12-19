"use client";

import { useState } from "react";

import { Button } from "@/components/ui/button";

export function BreakThisPage() {
  const [broken, setBroken] = useState(false);
  if (broken) throw new Error("A test error from /dev/error");
  return (
    <main className="p-6">
      <Button size="lg" onClick={() => setBroken(true)}>
        Break this page
      </Button>
    </main>
  );
}
