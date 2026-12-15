import {
  accessTokenResponse,
  backendPost,
  isOwnRequest,
  passThrough,
  saveRefreshToken,
  type TokenPair,
} from "@/lib/server/session-cookie";

/** Log in: FastAPI checks the password; we keep its refresh token in an httpOnly cookie. */
export async function POST(request: Request) {
  if (!isOwnRequest(request)) return new Response(null, { status: 403 });
  const response = await backendPost(request, "/auth/login", await request.json());
  if (!response.ok) {
    // e.g. 401 "Invalid email or password": the form shows the reason.
    return passThrough(response);
  }
  const pair = (await response.json()) as TokenPair;
  await saveRefreshToken(pair.refresh_token);
  return accessTokenResponse(pair);
}
