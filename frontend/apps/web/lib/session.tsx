"use client";

import { createContext, type ReactNode, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { type ApiError, api, toApiError } from "./api";
import type { Session } from "./types";

interface SessionValue {
  session: Session;
  can: (permission: string) => boolean;
  refresh: () => Promise<void>;
  /** Ends the session and goes to /login; rejects with an ApiError (and stays) when the session could not be ended. */
  signOut: () => Promise<void>;
}

const SessionContext = createContext<SessionValue | null>(null);

type LoadState = { status: "loading" } | { status: "ready"; session: Session } | { status: "error"; error: ApiError };

/**
 * Loads GET /auth/session once for the signed-in app. A 401 sends the browser to /login?next=... (in the API client);
 * any other failure shows `renderError` with a retry.
 */
export function SessionProvider({
  children,
  renderLoading,
  renderError,
}: {
  children: ReactNode;
  renderLoading: () => ReactNode;
  renderError: (error: ApiError, retry: () => void) => ReactNode;
}) {
  const [state, setState] = useState<LoadState>({ status: "loading" });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const ctrl = new AbortController();
    // `attempt` makes a retry run this effect again
    if (attempt >= 0) {
      api.session({ signal: ctrl.signal }).then(
        (session) => setState({ status: "ready", session }),
        (err: unknown) => {
          if (ctrl.signal.aborted) return;
          const error = toApiError(err);
          if (error.status === 401) return; // the client is already navigating to /login
          setState({ status: "error", error });
        },
      );
    }
    return () => ctrl.abort();
  }, [attempt]);

  const refresh = useCallback(async () => {
    const session = await api.session();
    setState({ status: "ready", session });
  }, []);

  // Leaves only when the server has ended the session (204) or it had already ended (401). On any other failure the
  // session cookie is still valid, so this throws and the person stays in the app to retry: going to /login would send
  // them straight back in and suggest they had signed out.
  const signOut = useCallback(async () => {
    try {
      await api.logout();
    } catch (err) {
      const error = toApiError(err);
      if (error.status !== 401) throw error;
    }
    // full navigation: nothing of the signed-out session stays in memory
    window.location.assign("/login");
  }, []);

  const value = useMemo<SessionValue | null>(() => {
    if (state.status !== "ready") return null;
    const perms = new Set(state.session.permissions);
    return { session: state.session, can: (p: string) => perms.has(p), refresh, signOut };
  }, [state, refresh, signOut]);

  if (state.status === "loading") return <>{renderLoading()}</>;
  if (state.status === "error") {
    return (
      <>
        {renderError(state.error, () => {
          setState({ status: "loading" });
          setAttempt((n) => n + 1);
        })}
      </>
    );
  }
  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}

export function useSession(): SessionValue {
  const value = useContext(SessionContext);
  if (!value) throw new Error("useSession must be used inside SessionProvider");
  return value;
}
