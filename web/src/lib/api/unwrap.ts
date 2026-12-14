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

/** The message to show for any error a query or mutation throws. */
export function errorText(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  return "Can't connect right now. Check your internet and try again.";
}
