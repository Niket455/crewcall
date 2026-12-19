import { withSentryConfig } from "@sentry/nextjs/config";
import type { NextConfig } from "next";

// Where FastAPI runs. Server-side only (no NEXT_PUBLIC_ prefix): the browser never talks to it
// directly, it calls /api/* on this site and Next forwards the request.
const API_URL = process.env.API_URL ?? "http://localhost:8000";

// The address is baked in at build time. Without this check, a Vercel build that lacks it would
// succeed and then send every request to localhost.
if (process.env.VERCEL && !process.env.API_URL) {
  throw new Error("Set API_URL (https://<api host>, no slash at the end) in Vercel, then redeploy.");
}

// Without it the API can't tell visitors apart, and they would share one login limit.
if (process.env.VERCEL && !process.env.WEB_PROXY_SECRET) {
  throw new Error("Set WEB_PROXY_SECRET in Vercel to the same value as in Render, then redeploy.");
}

const nextConfig: NextConfig = {
  cacheComponents: true,
  partialPrefetching: true,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  // Same-origin proxy: /api/teams -> {API_URL}/teams. The app and the API look like one site to
  // the browser, so there is no CORS and our session cookie is first-party (cross-site cookies
  // between *.vercel.app and *.onrender.com are increasingly blocked by browsers).
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${API_URL}/:path*` }];
  },
};

// Sentry's build step. Its runtime setup is in src/instrumentation*.ts and only starts when
// NEXT_PUBLIC_SENTRY_DSN is set. Nothing is uploaded: no auth token, no source maps (decision D4),
// no release made from the build, no telemetry about our build sent to Sentry.
export default withSentryConfig(nextConfig, {
  silent: true,
  telemetry: false,
  sourcemaps: { upload: false },
  release: { create: false },
});
