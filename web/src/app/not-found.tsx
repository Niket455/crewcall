import Link from "next/link";

import { buttonVariants } from "@/components/ui/button";
import { PAGE_TROUBLE } from "@/lib/words";

export default function NotFound() {
  return (
    <main className="mx-auto flex w-full max-w-md flex-1 flex-col items-start justify-center gap-4 p-6">
      <h1 className="text-2xl font-semibold">{PAGE_TROUBLE.notFoundTitle}</h1>
      <p className="text-lg text-muted-foreground">{PAGE_TROUBLE.notFoundHelp}</p>
      <Link href="/" className={buttonVariants({ size: "lg" })}>
        {PAGE_TROUBLE.home}
      </Link>
    </main>
  );
}
