"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";

import { useAuth } from "@/lib/auth/auth-provider";
import { getAccessToken, refreshSession } from "@/lib/auth/session";
import { LiveConnection } from "@/lib/live/connection";
import { EVERYTHING, Refresher, staleKeys } from "@/lib/live/refresh";
import { resetLive, setLive } from "@/lib/live/status";

/**
 * Where the browser opens the socket: FastAPI itself, not this site. Unlike /api/*, Next's
 * rewrites aren't a documented way to carry WebSockets on Vercel. That is safe without our
 * cookie, because the socket logs in with the access token. Not set in production = polling only.
 */
const WS_URL =
  process.env.NEXT_PUBLIC_WS_URL ||
  (process.env.NODE_ENV === "development" ? "ws://localhost:8000/ws" : undefined);

/** Renders nothing. Keeps one live connection per tab while someone is signed in. */
export function LiveUpdates() {
  const auth = useAuth();
  const userId = auth.status === "signed-in" ? auth.user.id : undefined;
  const queryClient = useQueryClient();

  useEffect(() => {
    if (!userId || !WS_URL) return;
    const refresher = new Refresher(queryClient);
    const connection = new LiveConnection({
      url: WS_URL,
      getToken: async (fresh) => (fresh ? null : getAccessToken()) ?? (await refreshSession()),
      onChange: (change) => refresher.add(staleKeys(change)),
      onLive: (live) => {
        setLive(live);
        // Catch up on whatever changed while we weren't listening.
        if (live) refresher.add([EVERYTHING]);
      },
    });
    connection.start();
    return () => {
      connection.stop();
      refresher.stop();
      resetLive();
    };
  }, [userId, queryClient]);

  return null;
}
