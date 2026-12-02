"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { EventsTable } from "@/components/events-table";
import {
  Alert,
  Button,
  Card,
  EmptyState,
  ErrorState,
  LinkButton,
  LoadingState,
  PageHeader,
  SelectField,
} from "@/components/ui";
import { type ApiError, api, timeoutSignal, toApiError } from "@/lib/api";
import { appendPage, isEventStatus, refetchFeed } from "@/lib/events";
import { useSession } from "@/lib/session";
import type { AiEvent, EventStatus } from "@/lib/types";
import { POLL_TIMEOUT_MS, useApiData } from "@/lib/use-api";

const PAGE_SIZE = 50;
const REFRESH_MS = 15000;
/** Rows kept current by the refresh; "Load more" stops here (the filters narrow the list further). */
const MAX_ROWS = 1000;
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

interface Feed {
  /** The filters these events belong to. */
  key: string;
  items: AiEvent[];
  loaded: boolean;
  loading: boolean;
  error: ApiError | undefined;
  /** Every older event matching the filters is shown. */
  endReached: boolean;
  loadingMore: boolean;
  moreError: ApiError | undefined;
}

function emptyFeed(key: string): Feed {
  return {
    key,
    items: [],
    loaded: false,
    loading: true,
    error: undefined,
    endReached: false,
    loadingMore: false,
    moreError: undefined,
  };
}

/**
 * The events for the filters: the newest page, plus older pages loaded on demand ("Load more", an exact cursor from the
 * last row). Every 15 s while the tab is visible, and at once when it becomes visible again, all rows shown are fetched
 * again from the newest event (lib/events.ts refetchFeed): the list never has a gap, however many events arrived in
 * the meantime, and rows loaded with "Load more" keep their status current too.
 *
 * One request chain runs at a time: a refresh is skipped while the previous one (or "Load more") is still running, and
 * "Load more" pressed during a refresh runs right after it, from the refreshed last row. Every request ends after
 * POLL_TIMEOUT_MS.
 */
function useEventFeed(status: EventStatus | "", cameraId: string) {
  const key = `${status}|${cameraId}`;
  const [state, setState] = useState<Feed>(() => emptyFeed(key));
  const [nonce, setNonce] = useState(0);
  const loadMoreRef = useRef<() => void>(() => {});
  // until the effect below has run for new filters, the previous filters' events must not show
  const feed = state.key === key ? state : emptyFeed(key);

  useEffect(() => {
    const ctrl = new AbortController();
    const filters = { status: status || undefined, cameraId: cameraId || undefined };
    // the feed's own copy of what is shown; React state follows it through publish()
    let items: AiEvent[] = [];
    let endReached = false;
    let extended = false;
    let busy: "refresh" | "more" | null = null;
    let moreQueued = false;
    let lastRefresh = 0;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const publish = (patch: Partial<Feed>) => setState((f) => ({ ...(f.key === key ? f : emptyFeed(key)), ...patch }));
    setState((f) => (f.key === key ? { ...f, loading: !f.loaded || f.error !== undefined } : emptyFeed(key)));

    const fetchPage = async (after: AiEvent | undefined, limit: number) => {
      const t = timeoutSignal(ctrl.signal, POLL_TIMEOUT_MS);
      try {
        const page = await api.listEvents(
          { ...filters, before: after?.occurred_at, beforeId: after?.id, limit },
          t.signal,
        );
        return page.items;
      } finally {
        t.dispose();
      }
    };

    const more = async () => {
      if (endReached || items.length === 0 || items.length >= MAX_ROWS) {
        publish({ loadingMore: false });
        return;
      }
      if (busy === "more") return;
      if (busy === "refresh") {
        moreQueued = true;
        publish({ loadingMore: true, moreError: undefined });
        return;
      }
      busy = "more";
      publish({ loadingMore: true, moreError: undefined });
      try {
        const page = await fetchPage(items[items.length - 1], PAGE_SIZE);
        if (ctrl.signal.aborted) return;
        items = appendPage(items, page);
        endReached = page.length < PAGE_SIZE;
        extended = true;
        publish({ items, endReached, loadingMore: false });
      } catch (err) {
        if (ctrl.signal.aborted) return;
        publish({ loadingMore: false, moreError: toApiError(err) });
      } finally {
        busy = null;
      }
    };

    const refresh = async () => {
      if (busy) return;
      busy = "refresh";
      lastRefresh = Date.now();
      try {
        const rows = await refetchFeed(fetchPage, items, { pageSize: PAGE_SIZE, maxItems: MAX_ROWS, extended });
        if (ctrl.signal.aborted) return;
        items = rows.items;
        endReached = rows.endReached;
        extended = extended && items.length > PAGE_SIZE;
        publish({ items, endReached, loaded: true, loading: false, error: undefined });
      } catch (err) {
        if (ctrl.signal.aborted) return;
        publish({ loading: false, error: toApiError(err) });
      } finally {
        busy = null;
        if (moreQueued && !ctrl.signal.aborted) {
          moreQueued = false;
          more();
        }
      }
    };

    loadMoreRef.current = () => {
      more();
    };
    // `nonce` makes "Try again" run this effect again
    if (nonce >= 0) refresh();
    const tick = () => {
      timer = setTimeout(() => {
        if (document.visibilityState === "visible") refresh();
        tick();
      }, REFRESH_MS);
    };
    tick();
    const onVisible = () => {
      if (document.visibilityState === "visible" && Date.now() - lastRefresh >= REFRESH_MS) refresh();
    };
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      ctrl.abort();
      if (timer) clearTimeout(timer);
      document.removeEventListener("visibilitychange", onVisible);
      loadMoreRef.current = () => {};
    };
  }, [key, status, cameraId, nonce]);

  return {
    ...feed,
    hasMore: feed.loaded && feed.items.length > 0 && !feed.endReached && feed.items.length < MAX_ROWS,
    capped: feed.loaded && !feed.endReached && feed.items.length >= MAX_ROWS,
    loadMore: () => loadMoreRef.current(),
    reload: () => setNonce((n) => n + 1),
  };
}

export function EventsList() {
  const { can } = useSession();
  const router = useRouter();
  const params = useSearchParams();
  const rawStatus = params.get("status");
  const status: EventStatus | "" = isEventStatus(rawStatus) ? rawStatus : "";
  const rawCamera = params.get("camera") ?? "";
  const cameraId = UUID.test(rawCamera) ? rawCamera.toLowerCase() : "";
  const feed = useEventFeed(status, cameraId);
  const cameras = useApiData(can("camera.read") ? "cameras" : null, (s) => api.listCameras(s));
  const cameraOptions = [...(cameras.data?.items ?? [])].sort((a, b) => a.name.localeCompare(b.name));
  const filtered = status !== "" || cameraId !== "";

  function setFilter(next: { status?: string; camera?: string }) {
    const qs = new URLSearchParams();
    const s = next.status ?? status;
    const c = next.camera ?? cameraId;
    if (s) qs.set("status", s);
    if (c) qs.set("camera", c);
    const text = qs.toString();
    router.replace(text ? `/events?${text}` : "/events", { scroll: false });
  }

  return (
    <>
      <PageHeader
        title="Events"
        description="What AI detection found on your cameras, newest first. The list refreshes every 15 seconds."
      />

      <div className="mb-4 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:max-w-2xl">
        <SelectField label="Status" value={status} onChange={(e) => setFilter({ status: e.target.value })}>
          <option value="">All</option>
          <option value="open">Open</option>
          <option value="acknowledged">Acknowledged</option>
          <option value="resolved">Resolved</option>
        </SelectField>
        <SelectField label="Camera" value={cameraId} onChange={(e) => setFilter({ camera: e.target.value })}>
          <option value="">All cameras</option>
          {cameraId && !cameraOptions.some((c) => c.id === cameraId) ? (
            <option value={cameraId}>Selected camera</option>
          ) : null}
          {cameraOptions.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </SelectField>
      </div>

      {feed.error && feed.loaded ? (
        <Alert tone="warning" className="mb-4">
          The list could not be refreshed: {feed.error.userMessage} It retries automatically.
        </Alert>
      ) : null}

      <Card padded={false}>
        {feed.loading && !feed.loaded ? (
          <LoadingState label="Loading events…" />
        ) : feed.error && !feed.loaded ? (
          <ErrorState error={feed.error} onRetry={feed.reload} />
        ) : feed.items.length === 0 ? (
          <EmptyState
            title="No events yet"
            description={
              filtered
                ? "No events match these filters. Events appear when AI detection is on for a camera and it detects something."
                : can("ai.manage")
                  ? "Events appear here when AI detection detects something. Turn on AI detection on a camera to start."
                  : "Events appear here when AI detection detects something. A site manager can turn on AI detection on a camera."
            }
            action={
              filtered ? (
                <Button variant="secondary" onClick={() => setFilter({ status: "", camera: "" })}>
                  Clear filters
                </Button>
              ) : can("camera.read") ? (
                <LinkButton href="/cameras">Go to cameras</LinkButton>
              ) : null
            }
          />
        ) : (
          <EventsTable items={feed.items} />
        )}
      </Card>

      {feed.moreError ? (
        <Alert tone="error" className="mt-4">
          More events could not be loaded: {feed.moreError.userMessage}
        </Alert>
      ) : null}
      {feed.hasMore ? (
        <div className="mt-4 flex justify-center">
          <Button variant="secondary" onClick={feed.loadMore} loading={feed.loadingMore}>
            Load more
          </Button>
        </div>
      ) : null}
      {feed.capped ? (
        <p className="mt-3 text-center text-xs text-ink/60">
          Showing the newest {MAX_ROWS} events. Use the filters to find older ones.
        </p>
      ) : null}
    </>
  );
}
