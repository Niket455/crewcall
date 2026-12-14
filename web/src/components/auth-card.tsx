import { APP_NAME } from "@/lib/brand";

/** The frame around the login and sign-up forms: name on top, one card, nothing else. */
export function AuthCard({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <main className="flex flex-1 flex-col items-center justify-center gap-6 p-4">
      <p className="text-2xl font-bold tracking-tight">{APP_NAME}</p>
      <section className="w-full max-w-md rounded-2xl bg-card p-6 ring-1 ring-foreground/10 sm:p-8">
        <h1 className="mb-6 text-2xl font-semibold">{title}</h1>
        {children}
      </section>
    </main>
  );
}
