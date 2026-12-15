import { backendPost, isOwnRequest, passThrough } from "@/lib/server/session-cookie";

/**
 * Create an account. It could go through /api like everything else, but sign-ups are limited per
 * visitor, and only code on this server can vouch for the visitor's address (see backendPost).
 */
export async function POST(request: Request) {
  if (!isOwnRequest(request)) return new Response(null, { status: 403 });
  return passThrough(await backendPost(request, "/auth/register", await request.json()));
}
