"use client";

import { useQueryClient } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";

import { api, type Schemas } from "@/lib/api/client";
import {
  type DemoRole,
  getAccessToken,
  logIn,
  logInDemo,
  logOut,
  onAccessTokenChange,
  refreshSession,
} from "@/lib/auth/session";

export type User = Schemas["UserOut"];

export type AuthState =
  | { status: "loading" }
  | { status: "signed-out"; byChoice?: boolean } // byChoice: tapped "Log out", not timed out
  | { status: "offline" } // server unreachable: show "try again", not the login page
  | { status: "signed-in"; user: User };

type AuthContextValue = AuthState & {
  signIn: (email: string, password: string) => Promise<void>;
  signInDemo: (role: DemoRole) => Promise<void>;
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
  const loggingOut = useRef(false);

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
        const byChoice = loggingOut.current;
        setState((current) =>
          current.status === "signed-in" ? { status: "signed-out", byChoice } : current,
        );
      }),
    [queryClient],
  );

  const signIn = useCallback(async (email: string, password: string) => {
    await logIn(email, password); // throws ApiError with a plain message on failure
    setState(await loadUser());
  }, []);

  const signInDemo = useCallback(async (role: DemoRole) => {
    await logInDemo(role);
    setState(await loadUser());
  }, []);

  const signOut = useCallback(async () => {
    loggingOut.current = true;
    try {
      await logOut();
    } finally {
      loggingOut.current = false;
    }
    queryClient.clear();
    setState({ status: "signed-out", byChoice: true });
  }, [queryClient]);

  const retry = useCallback(() => {
    setState({ status: "loading" });
    setAttempt((n) => n + 1);
  }, []);

  const value = useMemo(
    () => ({ ...state, signIn, signInDemo, signOut, retry }),
    [state, signIn, signInDemo, signOut, retry],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const value = useContext(AuthContext);
  if (!value) throw new Error("useAuth must be used inside <AuthProvider>");
  return value;
}

/**
 * Signed in to the shared demo? The API refuses most changes there (backend/app/demo.py), so
 * screens hide the buttons that would only fail. False outside the provider, e.g. in tests.
 */
export function useIsDemo(): boolean {
  const auth = useContext(AuthContext);
  return auth?.status === "signed-in" && auth.user.is_demo;
}
