"use client";

import { useQueryClient } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";

import { api, type Schemas } from "@/lib/api/client";
import {
  getAccessToken,
  logIn,
  logOut,
  onAccessTokenChange,
  refreshSession,
} from "@/lib/auth/session";

export type User = Schemas["UserOut"];

export type AuthState =
  | { status: "loading" }
  | { status: "signed-out" }
  | { status: "offline" } // server unreachable: show "try again", not the login page
  | { status: "signed-in"; user: User };

type AuthContextValue = AuthState & {
  signIn: (email: string, password: string) => Promise<void>;
  signOut: () => Promise<void>;
  retry: () => void;
};

const AuthContext = createContext<AuthContextValue | null>(null);

async function loadUser(): Promise<AuthState> {
  try {
    if (!getAccessToken() && !(await refreshSession())) return { status: "signed-out" };
    const { data, response } = await api.GET("/auth/me");
    if (data) return { status: "signed-in", user: data };
    return response.status === 401 ? { status: "signed-out" } : { status: "offline" };
  } catch {
    return { status: "offline" };
  }
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  // Starts as "loading" on the server and in the browser alike, so the first render matches.
  const [state, setState] = useState<AuthState>({ status: "loading" });
  const [attempt, setAttempt] = useState(0);
  const queryClient = useQueryClient();

  useEffect(() => {
    let cancelled = false;
    loadUser().then((next) => {
      if (!cancelled) setState(next);
    });
    return () => {
      cancelled = true;
    };
  }, [attempt]);

  // A refresh that fails later (session expired or revoked) clears the token: sign out here too.
  useEffect(
    () =>
      onAccessTokenChange(() => {
        if (getAccessToken() !== null) return;
        queryClient.clear(); // never show one person's data to the next
        setState((current) => (current.status === "signed-in" ? { status: "signed-out" } : current));
      }),
    [queryClient],
  );

  const signIn = useCallback(async (email: string, password: string) => {
    await logIn(email, password); // throws ApiError with a plain message on failure
    setState(await loadUser());
  }, []);

  const signOut = useCallback(async () => {
    await logOut();
    queryClient.clear();
    setState({ status: "signed-out" });
  }, [queryClient]);

  const retry = useCallback(() => {
    setState({ status: "loading" });
    setAttempt((n) => n + 1);
  }, []);

  const value = useMemo(
    () => ({ ...state, signIn, signOut, retry }),
    [state, signIn, signOut, retry],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const value = useContext(AuthContext);
  if (!value) throw new Error("useAuth must be used inside <AuthProvider>");
  return value;
}
