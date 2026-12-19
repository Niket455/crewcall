import { expect, it } from "vitest";

import { ApiError, OfflineError } from "@/lib/auth/session";
import { blockingError, errorText, unwrap } from "./unwrap";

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

it("gives errors on our side a short code to read out", () => {
  expect(errorText(new ApiError("Something went wrong on our side.", 500, "3f9a1c2e4b5d"))).toBe(
    "Something went wrong on our side. Code: 3f9a1c2e",
  );
  expect(errorText(new ApiError("Not found", 404))).toBe("Not found");
});

const json = (status: number, body: unknown, headers: Record<string, string> = {}) =>
  new Response(JSON.stringify(body), { status, headers });

it("takes the request id from a 500's body, or else its header", async () => {
  const fromBody = json(500, { detail: "Something went wrong", request_id: "body-id-123" });
  await expect(
    unwrap(Promise.resolve({ error: { detail: "x", request_id: "body-id-123" }, response: fromBody })),
  ).rejects.toMatchObject({ status: 500, requestId: "body-id-123" });

  const fromHeader = json(503, {}, { "X-Request-ID": "head-id-456" });
  await expect(unwrap(Promise.resolve({ error: {}, response: fromHeader }))).rejects.toMatchObject({
    requestId: "head-id-456",
  });
});

it("doesn't attach a code to answers like 404", async () => {
  const response = json(404, { detail: "Not found" }, { "X-Request-ID": "head-id-456" });
  const error = await unwrap(Promise.resolve({ error: { detail: "Not found" }, response })).catch(
    (e: unknown) => e,
  );
  expect(error).toBeInstanceOf(ApiError);
  expect((error as ApiError).requestId).toBeUndefined();
});
