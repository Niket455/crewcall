import { ApiError, friendlyMessage } from "@/lib/auth/session";
import { shortCode } from "@/lib/error-reports";

type Result<T> = { data?: T; error?: unknown; response: Response };

/**
 * openapi-fetch returns {data, error, response} instead of throwing. TanStack Query wants a
 * thrown error, with a message we can show as is. 204 responses have no data: that's success.
 */
export async function unwrap<T>(call: Promise<Result<T>>): Promise<T> {
  const { data, error, response } = await call;
  if (response.ok) return data as T;
  const body = error as { detail?: unknown; request_id?: unknown } | undefined;
  throw new ApiError(
    friendlyMessage(response.status, body?.detail),
    response.status,
    response.status >= 500 ? requestIdOf(body, response) : undefined,
  );
}

/** Our API's id for a failed request: in a 500's body, or the X-Request-ID header. A 502 from a
 * proxy in between has neither. */
function requestIdOf(body: { request_id?: unknown } | undefined, response: Response) {
  if (typeof body?.request_id === "string") return body.request_id;
  return response.headers.get("x-request-id") ?? undefined;
}

/**
 * The error that should replace a screen's content, or null if what is loaded can stay.
 *
 * Lists refetch in the background. When that fails because the connection dropped, a slightly old
 * list beats an error page, and replacing the screen would also throw away a half-typed comment.
 * "Not found" and "not allowed" are different: the person just lost access, so stop showing it.
 */
export function blockingError(query: { data: unknown; error: unknown }): unknown {
  const lostAccess =
    query.error instanceof ApiError && (query.error.status === 403 || query.error.status === 404);
  return query.data === undefined || lostAccess ? query.error : null;
}

/** The message to show for any error a query or mutation throws. */
export function errorText(error: unknown): string {
  if (error instanceof ApiError) {
    const code = shortCode(error.requestId);
    return code ? `${error.message} Code: ${code}` : error.message;
  }
  return "Can't connect right now. Check your internet and try again.";
}
