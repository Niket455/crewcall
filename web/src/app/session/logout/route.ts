import {
  backendPost,
  clearRefreshToken,
  isOwnRequest,
  readRefreshToken,
} from "@/lib/server/session-cookie";

/** Log out on this device: revoke the refresh token at FastAPI and drop the cookie. */
export async function POST(request: Request) {
  if (!isOwnRequest(request)) return new Response(null, { status: 403 });
  const token = await readRefreshToken();
  if (token) {
    // Best effort: even if the API is unreachable, the cookie is gone from this browser.
    await backendPost(request, "/auth/logout", { refresh_token: token }).catch(() => undefined);
  }
  await clearRefreshToken();
  return new Response(null, { status: 204 });
}
