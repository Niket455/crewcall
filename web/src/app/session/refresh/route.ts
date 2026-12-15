import {
  accessTokenResponse,
  backendPost,
  clearRefreshToken,
  isOwnRequest,
  passThrough,
  readRefreshToken,
  saveRefreshToken,
  type TokenPair,
} from "@/lib/server/session-cookie";

/**
 * Trade the cookie's refresh token for a new access token. FastAPI rotates the refresh token on
 * every use, so the cookie is replaced each time. Called on page load (to restore the session)
 * and whenever an API call gets a 401.
 */
export async function POST(request: Request) {
  if (!isOwnRequest(request)) return new Response(null, { status: 403 });
  const token = await readRefreshToken();
  if (!token) return Response.json({ detail: "Not signed in" }, { status: 401 });

  const response = await backendPost(request, "/auth/refresh", { refresh_token: token });
  if (!response.ok) {
    if (response.status === 401) await clearRefreshToken(); // expired, revoked or reused
    return passThrough(response);
  }
  const pair = (await response.json()) as TokenPair;
  await saveRefreshToken(pair.refresh_token);
  return accessTokenResponse(pair);
}
