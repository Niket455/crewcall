import { defineConfig, devices } from "@playwright/test";

/**
 * Smoke tests in a real browser (Phase 6 slice 5; docs/phase-6-hardening.md section 6).
 * They run against a production build of this app and a local API on a throwaway, seeded
 * database: in CI's `e2e` job, or on your machine (docs/development.md, "Browser tests").
 *
 * Never the live site: the demo is shared, and these tests write to the database (they add tasks,
 * change statuses and create alerts). So the address must be this computer, whatever is set.
 */
const baseURL = process.env.E2E_BASE_URL ?? "http://localhost:3000";
const LOCAL_HOSTS = new Set(["localhost", "127.0.0.1"]);
if (!LOCAL_HOSTS.has(new URL(baseURL).hostname)) {
  throw new Error(`E2E_BASE_URL must be localhost or 127.0.0.1, not ${baseURL}.`);
}

const CI = Boolean(process.env.CI);

export default defineConfig({
  testDir: "./e2e",
  // One at a time: the API runs one process, and the live-update test measures how fast a change
  // arrives. Ten short tests take about a minute serially.
  workers: 1,
  fullyParallel: false,
  forbidOnly: CI, // a stray test.only must not quietly skip the rest
  retries: CI ? 1 : 0, // one retry absorbs a slow runner; a real break fails twice
  timeout: 60_000,
  expect: { timeout: 10_000 },
  reporter: CI ? [["github"], ["list"], ["html", { open: "never" }]] : "list",
  use: {
    baseURL,
    trace: "retain-on-failure", // screens, network and console of a failed test (CI uploads it)
    screenshot: "only-on-failure",
  },
  projects: [
    // Helpers use phones: their screen comes first. Chromium only, to keep CI quick.
    { name: "phone", use: { ...devices["Pixel 7"] } },
    // Planners plan at a desk: the board's four status columns appear from 1024 px.
    { name: "desktop", use: { ...devices["Desktop Chrome"], viewport: { width: 1280, height: 800 } } },
  ],
});
