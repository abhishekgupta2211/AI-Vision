// Display helpers for AI detection settings, events and notifications. Event details are data from the AI worker and
// are only ever shown as text.

import type { AiEvent, AiModuleKey, EventStatus } from "./types";

export const EVENT_STATUSES: readonly EventStatus[] = ["open", "acknowledged", "resolved"];

export function isEventStatus(value: string | null | undefined): value is EventStatus {
  return value === "open" || value === "acknowledged" || value === "resolved";
}

/** "zone_intrusion" -> "Zone intrusion". */
export function humanise(value: string): string {
  const text = value.replace(/[_-]+/g, " ").replace(/\s+/g, " ").trim();
  return text ? text.charAt(0).toUpperCase() + text.slice(1).toLowerCase() : "Event";
}

const EVENT_LABELS: Record<string, string> = {
  zone_intrusion: "Intrusion detected",
  person_detected: "Person detected",
};

export function eventLabel(type: string): string {
  return EVENT_LABELS[type] ?? humanise(type);
}

const STATUS_LABELS: Record<EventStatus, string> = {
  open: "Open",
  acknowledged: "Acknowledged",
  resolved: "Resolved",
};

export function statusLabel(status: string): string {
  return isEventStatus(status) ? STATUS_LABELS[status] : humanise(status);
}

export function severityLabel(severity: string): string {
  return humanise(severity);
}

/** 0..1 as a whole percentage; "—" when the event has no confidence. */
export function formatConfidence(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  return `${Math.round(value * 100)}%`;
}

/** The first 12 hex characters of a SHA-256, enough to tell model files apart. */
export function shortSha(sha: string | null | undefined): string {
  return sha ? sha.slice(0, 12) : "—";
}

export const MODULE_LABELS: Record<AiModuleKey, string> = {
  restricted_zone_intrusion: "Restricted zone intrusion",
  person_detection: "Person detection",
};

export function moduleLabel(key: string): string {
  return MODULE_LABELS[key as AiModuleKey] ?? humanise(key);
}

/**
 * An ISO timestamp as microseconds since the epoch. The API orders events by occurred_at with microsecond precision,
 * and Date.parse keeps only milliseconds, so the digits after the third are added back. NaN for an unreadable time.
 */
export function timeKey(iso: string): number {
  const ms = Date.parse(iso);
  if (!Number.isFinite(ms)) return Number.NaN;
  const fraction = /T[^.+\-Z]*\.(\d+)/.exec(iso)?.[1] ?? "";
  return ms * 1000 + Number(`${fraction}000000`.slice(3, 6));
}

/** Sort comparator for the API's order (occurred_at descending, then id descending): negative when `a` comes first. */
export function apiOrder(a: AiEvent, b: AiEvent): number {
  const ta = timeKey(a.occurred_at);
  const tb = timeKey(b.occurred_at);
  if (ta !== tb && Number.isFinite(ta) && Number.isFinite(tb)) return tb - ta;
  return a.id < b.id ? 1 : a.id > b.id ? -1 : 0;
}

/** Appends an older page, skipping events that are already shown. */
export function appendPage(shown: readonly AiEvent[], older: readonly AiEvent[]): AiEvent[] {
  const ids = new Set(shown.map((e) => e.id));
  return [...shown, ...older.filter((e) => !ids.has(e.id))];
}

/** The largest page the API returns (GET /events limit). */
export const MAX_PAGE = 200;

/** One page of events older than `after` (all events from the newest when undefined), at most `limit` of them. */
export type PageFetcher = (after: AiEvent | undefined, limit: number) => Promise<readonly AiEvent[]>;

export interface FeedRows {
  items: AiEvent[];
  /** Every older event matching the filters is in `items`. */
  endReached: boolean;
}

/**
 * Fetches the rows of an events list again, from the newest event, so that every row shown is current: new events
 * appear, a changed status shows, and an event that no longer matches the filters leaves.
 *
 * Without `extended` (only the first page is shown) that is one page of `pageSize`. With `extended` ("Load more" was
 * used) pages of MAX_PAGE are fetched until they reach the oldest row shown, so every row loaded before is checked
 * again; rows older than it are left out (the next "Load more" fetches them). Either way the result starts at the
 * newest event and has no gaps, however many events arrived since the last refresh, so "Load more" can continue from
 * its last row. At most `maxItems` rows are kept.
 */
export async function refetchFeed(
  fetchPage: PageFetcher,
  shown: readonly AiEvent[],
  options: { pageSize: number; maxItems: number; extended: boolean },
): Promise<FeedRows> {
  const floor = options.extended ? shown[shown.length - 1] : undefined;
  const limit = floor ? MAX_PAGE : options.pageSize;
  const maxRounds = Math.ceil(options.maxItems / limit) + 1;
  let items: AiEvent[] = [];
  let after: AiEvent | undefined;
  for (let round = 0; round < maxRounds; round++) {
    const page = await fetchPage(after, limit);
    const before = items.length;
    items = appendPage(items, page);
    if (page.length < limit) return capRows(items, true, options.maxItems);
    if (items.length === before) break; // a page with nothing new: never loop on it
    after = page[page.length - 1];
    if (!floor || apiOrder(after, floor) >= 0 || items.length >= options.maxItems) break;
  }
  if (floor) items = items.filter((e) => apiOrder(e, floor) <= 0);
  return capRows(items, false, options.maxItems);
}

function capRows(items: AiEvent[], endReached: boolean, maxItems: number): FeedRows {
  return items.length > maxItems ? { items: items.slice(0, maxItems), endReached: false } : { items, endReached };
}
