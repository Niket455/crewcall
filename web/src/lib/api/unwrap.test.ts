import { expect, it } from "vitest";

import { ApiError, OfflineError } from "@/lib/auth/session";
import { blockingError } from "./unwrap";

const offline = new OfflineError("No connection");
const serverError = new ApiError("Something went wrong", 500);
const notFound = new ApiError("Not found", 404);
const forbidden = new ApiError("Only planners", 403);

it("keeps a loaded list on screen when refreshing it fails", () => {
  expect(blockingError({ data: [], error: offline })).toBeNull();
  expect(blockingError({ data: [], error: serverError })).toBeNull();
});

it("shows the error when there is nothing to show instead", () => {
  expect(blockingError({ data: undefined, error: offline })).toBe(offline);
  expect(blockingError({ data: undefined, error: null })).toBeNull(); // still loading
});

it("stops showing data the person lost access to", () => {
  expect(blockingError({ data: [], error: notFound })).toBe(notFound);
  expect(blockingError({ data: [], error: forbidden })).toBe(forbidden);
});
