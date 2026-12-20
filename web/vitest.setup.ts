import "@testing-library/jest-dom/vitest";

import { cleanup, configure } from "@testing-library/react";
import { afterEach } from "vitest";

// `findBy...` and `waitFor` wait up to 5 s, not Testing Library's 1 s. The tests wait for mocked
// fetches and React renders only, but on a busy machine (dev servers or Playwright running,
// several suites at once) jsdom was sometimes still on "Loading..." after 1 s. A passing test
// is no slower; a real bug still fails, just later.
configure({ asyncUtilTimeout: 5000 });

// Unmount between tests (automatic only with Vitest `globals: true`, which we don't use).
afterEach(() => cleanup());

// Browsers resolve `new Request("/api/teams")` against the page's address; Node's Request (used
// under jsdom) throws "Failed to parse URL" instead. Do what the browser does, so the real API
// client (baseUrl "/api") runs unchanged in tests.
const NodeRequest = globalThis.Request;
globalThis.Request = class extends NodeRequest {
  constructor(input: RequestInfo | URL, init?: RequestInit) {
    const resolved =
      typeof input === "string" && input.startsWith("/")
        ? new URL(input, window.location.origin)
        : input;
    super(resolved, init);
  }
};
