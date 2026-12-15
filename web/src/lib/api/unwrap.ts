import { ApiError, friendlyMessage } from "@/lib/auth/session";

type Result<T> = { data?: T; error?: unknown; response: Response };

/**
 * openapi-fetch returns {data, error, response} instead of throwing. TanStack Query wants a
 * thrown error, with a message we can show as is. 204 responses have no data: that's success.
 */
export async function unwrap<T>(call: Promise<Result<T>>): Promise<T> {
  const { data, error, response } = await call;
  if (response.ok) return data as T;
  const detail = (error as { detail?: unknown } | undefined)?.detail;
  throw new ApiError(friendlyMessage(response.status, detail), response.status);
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
  if (error instanceof ApiError) return error.message;
  return "Can't connect right now. Check your internet and try again.";
}
