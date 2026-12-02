// Server time for comparing with the API's absolute timestamps (pairing code and viewer session expiry, last seen).
//
// The client's wall clock can be wrong by minutes. Every API response carries a Date header with the server's time;
// the client keeps the offset between that time and a monotonic clock (performance.now), so later readings do not use
// the client's wall clock at all. Date has whole-second resolution and is stamped before the response travels, so each
// response gives a lower bound of the true offset: the largest one seen is kept (it only moves forward, by less than
// a second), and a sample far from it (the server clock was corrected, or the computer slept and the monotonic clock
// paused) starts over.

const RESET_AFTER_MS = 2000;

let offset: number | null = null; // server time minus performance.now(), in ms

function monotonic(): number {
  return typeof performance !== "undefined" ? performance.now() : Date.now();
}

/** Records the Date header of an API response. */
export function noteServerDate(header: string | null): void {
  if (!header) return;
  const server = Date.parse(header);
  if (Number.isNaN(server)) return;
  const sample = server - monotonic();
  if (offset === null || Math.abs(sample - offset) > RESET_AFTER_MS || sample > offset) offset = sample;
}

/** The server's current time in ms since the epoch; the client clock until the first API response arrives. */
export function serverNow(): number {
  return offset === null ? Date.now() : offset + monotonic();
}

/** Milliseconds from now (server time) until an ISO timestamp from the API; negative when it is in the past. */
export function msUntil(iso: string): number {
  const t = new Date(iso).getTime();
  return Number.isNaN(t) ? Number.NaN : t - serverNow();
}
