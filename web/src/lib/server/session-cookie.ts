import "server-only";

import { cookies } from "next/headers";

/**
 * The refresh token lives only in this cookie:
 * - httpOnly: page JavaScript (and so an XSS bug) can never read it;
 * - SameSite=Strict: other sites can't make the browser send it, which blocks CSRF on /session/*;
 * - path=/session: it is sent only to our three session handlers, not with every page or API call.
 * The short-lived access token is kept in browser memory instead (see lib/auth/session.ts).
 */
export const REFRESH_COOKIE = "cc_refresh";
const THIRTY_DAYS = 30 * 24 * 60 * 60; // matches REFRESH_TOKEN_DAYS on the backend

export const API_URL = process.env.API_URL ?? "http://localhost:8000";

export type TokenPair = {
  access_token: string;
  refresh_token: string;
  expires_in: number;
};

export async function readRefreshToken(): Promise<string | undefined> {
  return (await cookies()).get(REFRESH_COOKIE)?.value;
}

export async function saveRefreshToken(token: string): Promise<void> {
  (await cookies()).set(REFRESH_COOKIE, token, {
    httpOnly: true,
    secure: process.env.NODE_ENV === "production", // localhost is plain http in dev
    sameSite: "strict",
    path: "/session",
    maxAge: THIRTY_DAYS,
  });
}

export async function clearRefreshToken(): Promise<void> {
  (await cookies()).set(REFRESH_COOKIE, "", { path: "/session", maxAge: 0 });
}

// Same value as the API's setting of that name; this one is its development default.
const WEB_PROXY_SECRET =
  process.env.WEB_PROXY_SECRET || "dev-only-web-proxy-secret-change-me-0123456789";

/**
 * Tells FastAPI which visitor a request is for, so it can limit logins and sign-ups per visitor.
 * It believes the address only because of the secret. Vercel sets x-real-ip itself and drops
 * whatever the visitor sent under that name.
 */
function visitorHeaders(request: Request): Record<string, string> {
  const ip = request.headers.get("x-real-ip");
  return ip ? { "X-Web-Secret": WEB_PROXY_SECRET, "X-Visitor-IP": ip } : {};
}

/** POST JSON to FastAPI from the server, on behalf of the visitor who sent `request`. */
export async function backendPost(
  request: Request,
  path: string,
  body: unknown,
): Promise<Response> {
  return fetch(`${API_URL}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...visitorHeaders(request) },
    body: JSON.stringify(body),
    cache: "no-store",
  });
}

/** What the browser gets back: the access token only. The refresh token stays in the cookie. */
export function accessTokenResponse(pair: TokenPair): Response {
  return Response.json({ access_token: pair.access_token, expires_in: pair.expires_in });
}

/** Forward FastAPI's error (status + {"detail": ...}) to the browser as it is. Only the content
 * type is copied: fetch() has already decoded the body, so encoding/length headers would lie. */
export async function passThrough(response: Response): Promise<Response> {
  return new Response(await response.text(), {
    status: response.status,
    headers: { "Content-Type": response.headers.get("content-type") ?? "application/json" },
  });
}

/** Defence in depth on top of SameSite: only our own fetch() calls set this header. */
export function isOwnRequest(request: Request): boolean {
  return request.headers.get("x-crewcall") === "1";
}
