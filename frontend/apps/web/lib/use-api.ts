"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { type ApiError, timeoutSignal, toApiError } from "./api";

/** A load of a polled hook that has not answered after this long ends with an error, so the next poll can run. */
export const POLL_TIMEOUT_MS = 20000;

export interface ApiData<T> {
  data: T | undefined;
  error: ApiError | undefined;
  /** True while the first load (or a reload after an error) runs; background refreshes keep it false. */
  loading: boolean;
  reload: () => void;
  /** Replace the cached value locally (optimistic updates). */
  mutate: (update: (current: T | undefined) => T | undefined) => void;
}

interface State<T> {
  data: T | undefined;
  error: ApiError | undefined;
  loading: boolean;
}

/**
 * Loads data for a page. `key` identifies what is loaded (change it to reload); null skips loading, for example when
 * the session lacks the permission. Cached data stays visible when a refresh fails. `refreshMs` refreshes in the
 * background while the tab is visible, and at once when the tab becomes visible again after at least `refreshMs`.
 * A refresh never overlaps the previous load (a slow answer is never overtaken by a newer one), and with `refreshMs`
 * every load ends after POLL_TIMEOUT_MS.
 */
export function useApiData<T>(
  key: string | null,
  loader: (signal: AbortSignal) => Promise<T>,
  options: { refreshMs?: number } = {},
): ApiData<T> {
  const loaderRef = useRef(loader);
  useEffect(() => {
    loaderRef.current = loader;
  });
  const [state, setState] = useState<State<T>>({ data: undefined, error: undefined, loading: key !== null });
  const [nonce, setNonce] = useState(0);
  const runKey = key === null ? null : `${key}#${nonce}`;
  const refreshMs = options.refreshMs ?? 0;
  const lastKey = useRef<string | null>(key);

  useEffect(() => {
    if (runKey === null) {
      lastKey.current = null;
      setState({ data: undefined, error: undefined, loading: false });
      return;
    }
    // A different object (not just a reload) must not show the previous object's data while it loads.
    const baseKey = runKey.slice(0, runKey.lastIndexOf("#"));
    if (lastKey.current !== baseKey) {
      lastKey.current = baseKey;
      setState({ data: undefined, error: undefined, loading: true });
    }
    const ctrl = new AbortController();
    let timer: ReturnType<typeof setTimeout> | undefined;
    let inFlight = false;
    let lastStart = 0;
    const load = (background: boolean) => {
      if (inFlight) return;
      inFlight = true;
      lastStart = Date.now();
      if (!background) setState((s) => ({ ...s, loading: s.data === undefined || s.error !== undefined }));
      const limit = refreshMs > 0 ? timeoutSignal(ctrl.signal, POLL_TIMEOUT_MS) : null;
      loaderRef
        .current(limit ? limit.signal : ctrl.signal)
        .then(
          (data) => {
            if (!ctrl.signal.aborted) setState({ data, error: undefined, loading: false });
          },
          (err: unknown) => {
            if (ctrl.signal.aborted) return;
            setState((s) => ({ data: s.data, error: toApiError(err), loading: false }));
          },
        )
        .finally(() => {
          inFlight = false;
          limit?.dispose();
        });
    };
    load(false);
    const onVisible = () => {
      if (document.visibilityState === "visible" && Date.now() - lastStart >= refreshMs) load(true);
    };
    if (refreshMs > 0) {
      const tick = () => {
        timer = setTimeout(() => {
          if (document.visibilityState === "visible") load(true);
          tick();
        }, refreshMs);
      };
      tick();
      document.addEventListener("visibilitychange", onVisible);
    }
    return () => {
      ctrl.abort();
      if (timer) clearTimeout(timer);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [runKey, refreshMs]);

  const reload = useCallback(() => setNonce((n) => n + 1), []);
  const mutate = useCallback((update: (current: T | undefined) => T | undefined) => {
    setState((s) => ({ ...s, data: update(s.data) }));
  }, []);

  return { data: state.data, error: state.error, loading: state.loading, reload, mutate };
}
