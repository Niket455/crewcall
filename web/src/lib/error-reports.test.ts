import type { ErrorEvent } from "@sentry/nextjs";
import { expect, it } from "vitest";

import { keepBreadcrumb, scrubEvent, scrubUrl, shortCode } from "./error-reports";

it("drops query strings, hashes and join codes from URLs", () => {
  expect(scrubUrl("https://app/tasks?task=abc&view=tasks#c1")).toBe("https://app/tasks");
  expect(scrubUrl("/join/K7Q2MX")).toBe("/join/[code]");
  expect(scrubUrl("https://app/join/K7Q2MX?ref=wa")).toBe("https://app/join/[code]");
  expect(scrubUrl("/events/1")).toBe("/events/1");
});

it("keeps only the scrubbed URL of a report's request, and no user", () => {
  const event = scrubEvent({
    type: undefined,
    request: {
      url: "https://app/join/K7Q2MX?email=asha@example.com",
      headers: { Cookie: "refresh=r-token", Authorization: "Bearer a-token" },
      cookies: { refresh: "r-token" },
      data: '{"password":"hunter2"}',
      query_string: "email=asha@example.com",
    },
    user: { email: "asha@example.com", ip_address: "203.0.113.9" },
    extra: { comment: "the band is late" },
    contexts: { culture: { timezone: "Asia/Calcutta", locale: "en-US" } },
  } as ErrorEvent);
  expect(event.request).toEqual({ url: "https://app/join/[code]" });
  expect(event.user).toBeUndefined();
  expect(event.extra).toBeUndefined();
  expect(event.contexts?.culture).toBeUndefined();
  const text = JSON.stringify(event);
  for (const secret of ["asha@example.com", "r-token", "a-token", "hunter2", "203.0.113.9", "band"]) {
    expect(text).not.toContain(secret);
  }
});

it("drops console and click breadcrumbs, and scrubs URLs in the rest", () => {
  expect(keepBreadcrumb({ category: "console", message: "task: Book the band" })).toBeNull();
  expect(keepBreadcrumb({ category: "ui.click", message: "button.Book the band" })).toBeNull();
  expect(
    keepBreadcrumb({ category: "navigation", data: { from: "/join/K7Q2MX", to: "/?task=1" } }),
  ).toEqual({ category: "navigation", data: { from: "/join/[code]", to: "/" } });
  expect(keepBreadcrumb({ category: "fetch", data: { url: "/api/tasks/mine?done=true" } })).toEqual(
    { category: "fetch", data: { url: "/api/tasks/mine" } },
  );
});

it("reads out the first 8 characters, dashes and all", () => {
  expect(shortCode("3f9a1c2e4b5d6e7f")).toBe("3f9a1c2e");
  expect(shortCode("phone-call-0042")).toBe("phone-ca");
  expect(shortCode(undefined)).toBeUndefined();
});
