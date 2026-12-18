/**
 * Background jobs (AI work) are read with GET /jobs/{id}. The live `job` message refreshes them;
 * the screens that start and follow a job come with the first AI feature.
 */
export const jobKeys = {
  all: ["jobs"] as const,
  job: (jobId: string) => ["jobs", jobId] as const,
};
