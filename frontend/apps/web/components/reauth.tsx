"use client";

import {
  createContext,
  type FormEvent,
  type ReactNode,
  useCallback,
  useContext,
  useMemo,
  useRef,
  useState,
} from "react";
import { ApiError, api, isApiError, toApiError } from "@/lib/api";
import { useSession } from "@/lib/session";
import { Button, Dialog, FormError, TextField } from "./ui";

/** Thrown when the person closes the password dialog; callers treat it as "nothing happened". */
export const REAUTH_CANCELLED = "reauth_cancelled";

interface ReauthValue {
  /**
   * Runs `action`. When the API answers 403 reauth_required, asks for the password (POST /auth/reauth) and runs the
   * action once more. Closing the dialog rejects with an ApiError whose code is REAUTH_CANCELLED.
   */
  withReauth: <T>(action: () => Promise<T>) => Promise<T>;
}

const ReauthContext = createContext<ReauthValue | null>(null);

export function ReauthProvider({ children }: { children: ReactNode }) {
  const { session } = useSession();
  const [open, setOpen] = useState(false);
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const pending = useRef<((ok: boolean) => void) | null>(null);

  const ask = useCallback(
    () =>
      new Promise<boolean>((resolve) => {
        pending.current = resolve;
        setPassword("");
        setError(null);
        setOpen(true);
      }),
    [],
  );

  const finish = useCallback((ok: boolean) => {
    setOpen(false);
    setBusy(false);
    setPassword("");
    const resolve = pending.current;
    pending.current = null;
    resolve?.(ok);
  }, []);

  const withReauth = useCallback(
    async <T,>(action: () => Promise<T>): Promise<T> => {
      try {
        return await action();
      } catch (err) {
        if (!isApiError(err, "reauth_required")) throw err;
        const ok = await ask();
        if (!ok) {
          throw new ApiError({ status: 0, code: REAUTH_CANCELLED, title: "Cancelled." });
        }
        return await action();
      }
    },
    [ask],
  );

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api.reauth(password);
      finish(true);
    } catch (err) {
      setError(toApiError(err));
      setBusy(false);
    }
  }

  const value = useMemo(() => ({ withReauth }), [withReauth]);
  const message =
    error?.code === "invalid_credentials"
      ? new ApiError({
          status: error.status,
          code: error.code,
          title: "The password is not correct.",
          requestId: error.requestId,
        })
      : error;

  return (
    <ReauthContext.Provider value={value}>
      {children}
      <Dialog
        open={open}
        onClose={() => finish(false)}
        busy={busy}
        title="Confirm your password"
        description="This action needs a recent password check. You will not be asked again for 10 minutes."
        footer={
          <>
            <Button variant="secondary" onClick={() => finish(false)} disabled={busy}>
              Cancel
            </Button>
            <Button type="submit" form="aiv-reauth-form" loading={busy} disabled={!password}>
              Confirm
            </Button>
          </>
        }
      >
        <form id="aiv-reauth-form" className="flex flex-col gap-4" onSubmit={onSubmit}>
          <input type="hidden" name="username" autoComplete="username" value={session.user.email} readOnly />
          <TextField
            label="Password"
            type="password"
            name="password"
            autoComplete="current-password"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
          <FormError error={message} />
        </form>
      </Dialog>
    </ReauthContext.Provider>
  );
}

export function useReauth(): ReauthValue {
  const value = useContext(ReauthContext);
  if (!value) throw new Error("useReauth must be used inside ReauthProvider");
  return value;
}

export function isCancelled(err: unknown): boolean {
  return isApiError(err, REAUTH_CANCELLED);
}
