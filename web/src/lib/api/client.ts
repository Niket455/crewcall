import createClient from "openapi-fetch";

import { getAccessToken, refreshSession } from "@/lib/auth/session";
import type { components, paths } from "./schema";

/**
 * Every API call goes through here. `paths` is generated from FastAPI's OpenAPI schema
 * (npm run gen:api), so a wrong URL, a missing field or a renamed property is a type error.
 *
 * baseUrl "/api": Next.js forwards /api/* to FastAPI (see next.config.ts).
 */
export const api = createClient<paths>({ baseUrl: "/api", fetch: authFetch });

export type Schemas = components["schemas"];

/** Adds the access token; on a 401 refreshes it once and retries the request. */
export async function authFetch(request: Request): Promise<Response> {
  const retry = request.clone(); // the body can only be read once
  const response = await fetch(withToken(request));
  if (response.status !== 401) return response;

  const token = await refreshSession();
  if (!token) return response; // signed out: the AuthProvider sends the user to /login
  return fetch(withToken(retry));
}

function withToken(request: Request): Request {
  const token = getAccessToken();
  if (token) request.headers.set("Authorization", `Bearer ${token}`);
  return request;
}
