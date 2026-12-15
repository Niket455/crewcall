import {
  accessTokenResponse,
  backendPost,
  isOwnRequest,
  passThrough,
  saveRefreshToken,
  type TokenPair,
} from "@/lib/server/session-cookie";

/** "Try as planner" / "Try as helper": a normal session, but without a password. */
export async function POST(request: Request) {
  if (!isOwnRequest(request)) return new Response(null, { status: 403 });
  const response = await backendPost(request, "/auth/demo", await request.json());
  if (!response.ok) return passThrough(response); // not ready yet, or too many tries
  const pair = (await response.json()) as TokenPair;
  await saveRefreshToken(pair.refresh_token);
  return accessTokenResponse(pair);
}
