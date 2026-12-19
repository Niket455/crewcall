/**
 * Background jobs (AI work). The live `job` message refreshes everything under a job's key, so a
 * feature keeps its own query there (e.g. `aiKeys.draft` in queries/ai.ts).
 */
export const jobKeys = {
  all: ["jobs"] as const,
  job: (jobId: string) => ["jobs", jobId] as const,
};
