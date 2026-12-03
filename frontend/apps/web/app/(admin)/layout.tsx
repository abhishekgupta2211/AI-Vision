"use client";

// SEPARATE shell for the Super Admin (platform) console. It never imports the customer SessionProvider, AppShell or nav:
// it reads its own GET /admin-api/auth/session, redirects a signed-out operator to /admin/login (never the customer
// /login), sends a not-yet-two-factor session to the enrol step, and only then renders the authenticated AdminShell.

import { usePathname, useRouter } from "next/navigation";
import { type ReactNode, useCallback, useEffect, useMemo, useState } from "react";
import { type AdminApiError, type AdminSession, adminApi, toAdminApiError } from "@/lib/admin-api";
import { AdminSessionContext, type AdminSessionValue } from "./admin-session";
import { AdminErrorScreen, AdminFullPage, AdminLoading, AdminShell } from "./admin-shell";

const PUBLIC_PATHS = new Set(["/admin/login", "/admin/activate"]);
const ENROLL_PATH = "/admin/enroll";
const HOME_PATH = "/admin";

type GateState =
  | { status: "loading" }
  | { status: "ready"; session: AdminSession }
  | { status: "error"; error: AdminApiError };

export default function AdminLayout({ children }: { children: ReactNode }) {
  const pathname = usePathname() ?? "";
  // Sign-in and activation are reachable without a session and supply their own AdminAuthShell.
  if (PUBLIC_PATHS.has(pathname)) return <>{children}</>;
  return <AdminGate pathname={pathname}>{children}</AdminGate>;
}

function AdminGate({ pathname, children }: { pathname: string; children: ReactNode }) {
  const router = useRouter();
  const [state, setState] = useState<GateState>({ status: "loading" });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const ctrl = new AbortController();
    // `attempt` makes a retry run this effect again.
    if (attempt >= 0) {
      adminApi.session({ signal: ctrl.signal }).then(
        (session) => {
          if (!ctrl.signal.aborted) setState({ status: "ready", session });
        },
        (err: unknown) => {
          if (ctrl.signal.aborted) return;
          const error = toAdminApiError(err);
          if (error.status === 401) return; // the client is already navigating to /admin/login
          setState({ status: "error", error });
        },
      );
    }
    return () => ctrl.abort();
  }, [attempt]);

  const session = state.status === "ready" ? state.session : null;
  const onEnroll = pathname === ENROLL_PATH;
  // Where this session belongs if not here: an enrolled (full) session off the enrol step, or a not-yet-full session
  // anywhere but the enrol step.
  const target: string | null = !session
    ? null
    : onEnroll
      ? session.stage === "full"
        ? HOME_PATH
        : null
      : session.stage !== "full"
        ? ENROLL_PATH
        : null;

  useEffect(() => {
    if (target) router.replace(target);
  }, [target, router]);

  const refresh = useCallback(async () => {
    const s = await adminApi.session();
    setState({ status: "ready", session: s });
  }, []);
  const signOut = useCallback(async () => {
    try {
      await adminApi.logout();
    } catch {
      // leave for the sign-in page even if the server call fails
    }
    window.location.assign("/admin/login");
  }, []);

  const value = useMemo<AdminSessionValue | null>(
    () => (session ? { session, refresh, signOut } : null),
    [session, refresh, signOut],
  );

  if (state.status === "error") {
    return (
      <AdminFullPage>
        <AdminErrorScreen
          error={state.error}
          onRetry={() => {
            setState({ status: "loading" });
            setAttempt((n) => n + 1);
          }}
        />
      </AdminFullPage>
    );
  }
  // loading, redirecting, or an unexpected missing value: a transient frame
  if (!value || target) {
    return (
      <AdminFullPage>
        <AdminLoading />
      </AdminFullPage>
    );
  }
  if (onEnroll) {
    return <AdminSessionContext.Provider value={value}>{children}</AdminSessionContext.Provider>;
  }
  return (
    <AdminSessionContext.Provider value={value}>
      <AdminShell>{children}</AdminShell>
    </AdminSessionContext.Provider>
  );
}
