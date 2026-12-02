// Auto-reconnect policy of the live player (components/whep-player.tsx), kept free of React so it can be unit-checked
// (tests/e2e/web_units/lib_checks.mjs).
//
// A running live view can drop for legitimate reasons: the Edge Connector publishes again with a fresh ticket about once
// a day (the media server then closes every reader of the path, and the stream is back within seconds), and a new login
// in the same browser revokes the previous login session together with its viewer sessions. The player then starts a
// NEW viewer session and WHEP connection after a capped exponential backoff with jitter, one attempt at a time, and gives
// up only after about two minutes of continuous failure.

export const RECONNECT_BASE_MS = 1000;
export const RECONNECT_MAX_MS = 30000;
/** Continuous failure for this long ends the retries: the player then shows its error with "Try again". */
export const RECONNECT_GIVE_UP_MS = 120000;
/** "disconnected" can recover by itself (a short network blip): only this long in it counts as a lost connection. */
export const DISCONNECTED_GRACE_MS = 4000;
/** No video bytes for this long while playing counts as a lost connection (the media server ended the session). */
export const STALL_MS = 6000;
/** Retries pause once the tab has been hidden this long, and start again as soon as it is visible. */
export const HIDDEN_PAUSE_MS = 30000;

/**
 * The delay before retry number `failures` (0 for the first): 1 s, 2 s, 4 s, ... capped at 30 s, each spread by ±20 %
 * (players that dropped together, as all readers of a path do, do not come back in step) and never above the cap.
 */
export function backoffDelay(failures: number, random: () => number = Math.random): number {
  const n = failures > 0 ? Math.min(Math.floor(failures), 30) : 0; // NaN and negatives count as none
  const base = Math.min(RECONNECT_MAX_MS, RECONNECT_BASE_MS * 2 ** n);
  const r = Math.min(1, Math.max(0, Number(random()) || 0));
  return Math.round(Math.min(RECONNECT_MAX_MS, base * (0.8 + 0.4 * r)));
}

/**
 * The retry budget of one player: next() gives the delay before the next attempt, or null once the failures have lasted
 * RECONNECT_GIVE_UP_MS without the video playing in between. No attempt is due later than RECONNECT_GIVE_UP_MS after
 * the first failure: a backoff that would end past it is cut to the time left, so the last attempt runs at the
 * two-minute mark and the give-up follows as soon as that attempt fails. reset() when the video plays (or when retrying
 * starts over after the tab was hidden), so the next drop starts again from the shortest delay.
 */
export class RetryBudget {
  #now: () => number;
  #failingSince: number | null = null;
  #failures = 0;

  constructor(now: () => number) {
    this.#now = now;
  }

  get failures(): number {
    return this.#failures;
  }

  reset(): void {
    this.#failingSince = null;
    this.#failures = 0;
  }

  next(random: () => number = Math.random): number | null {
    const now = this.#now();
    if (this.#failingSince === null) this.#failingSince = now;
    const left = RECONNECT_GIVE_UP_MS - (now - this.#failingSince);
    if (!(left > 0)) return null;
    const delay = Math.min(backoffDelay(this.#failures, random), left);
    this.#failures += 1;
    return delay;
  }
}

/**
 * Waits for `work` at most `ms`, and only while `signal` is not aborted, without cancelling the work itself. When the
 * wait ends first (a TimeoutError DOMException, or the signal's AbortError), a value that `work` still delivers goes to
 * `late`. The live player waits like this for a viewer-session create: the API stores the session before it answers,
 * so an answer that comes too slowly (or after the attempt was given up) still names a session, and `late` deletes it
 * instead of leaving it open until it expires. A failure of `work` after the wait ended is dropped.
 */
export function waitWithin<T>(work: Promise<T>, ms: number, signal: AbortSignal, late: (value: T) => void): Promise<T> {
  return new Promise<T>((resolve, reject) => {
    let waiting = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const onAbort = () => {
      if (stopWaiting()) reject(signal.reason ?? new DOMException("The wait was aborted.", "AbortError"));
    };
    const stopWaiting = (): boolean => {
      if (!waiting) return false;
      waiting = false;
      clearTimeout(timer);
      signal.removeEventListener("abort", onAbort);
      return true;
    };
    work.then(
      (value) => {
        if (stopWaiting()) resolve(value);
        else late(value);
      },
      (err: unknown) => {
        if (stopWaiting()) reject(err);
      },
    );
    if (signal.aborted) {
      onAbort();
      return;
    }
    signal.addEventListener("abort", onAbort, { once: true });
    timer = setTimeout(() => {
      if (stopWaiting()) reject(new DOMException("The request took too long.", "TimeoutError"));
    }, ms);
  });
}

/** What a refused viewer-session create means. Only "retry" tries again; the others stop all retries. */
export type CreateFailure = "signed_out" | "unavailable" | "forwarding_off" | "retry";

export function onCreateFailure(status: number, code: string): CreateFailure {
  if (status === 401) return "signed_out"; // the API client sends the browser to the login page
  if (status === 403 || status === 404) return "unavailable"; // live view is not offered for this camera (or user)
  if (code === "forwarding_off") return "forwarding_off";
  return "retry"; // no connection, a timeout, 429 or a server error: worth another try
}

/** What a refused renewal of a running viewer session means. */
export type RenewFailure = "signed_out" | "reconnect" | "renew_later";

export function onRenewFailure(status: number): RenewFailure {
  if (status === 401) return "signed_out";
  // 404/409: this viewer session has ended (its login was revoked, it expired, forwarding went off); 403: access
  // changed. A new viewer session settles it: its create answers 403/404/409 when live view is no longer offered.
  if (status === 403 || status === 404 || status === 409) return "reconnect";
  return "renew_later"; // no connection or a server hiccup: the session stays valid for a while, renew again later
}

/** Whether retries wait for the tab to be visible again: it has been hidden for HIDDEN_PAUSE_MS or longer. */
export function retriesPaused(hiddenSince: number | null, now: number): boolean {
  return hiddenSince !== null && now - hiddenSince >= HIDDEN_PAUSE_MS;
}

interface StatsLike {
  forEach(callback: (stat: unknown) => void): void;
}

/** Bytes of video received so far (the inbound-rtp video entries of RTCPeerConnection.getStats()), or null when unknown. */
export function inboundVideoBytes(stats: StatsLike): number | null {
  let total: number | null = null;
  stats.forEach((stat) => {
    if (!stat || typeof stat !== "object") return;
    const s = stat as { type?: unknown; kind?: unknown; mediaType?: unknown; bytesReceived?: unknown };
    if (s.type !== "inbound-rtp" || (s.kind !== "video" && s.mediaType !== "video")) return;
    if (typeof s.bytesReceived === "number" && Number.isFinite(s.bytesReceived)) total = (total ?? 0) + s.bytesReceived;
  });
  return total;
}

/**
 * Says when the received video bytes have not grown for STALL_MS. Unknown readings (null) never make a stall: they
 * restart the wait, so only STALL_MS of known, unchanged readings count.
 */
export class StallWatch {
  #bytes = -1;
  #since: number;

  constructor(now: number) {
    this.#since = now;
  }

  stalled(bytes: number | null, now: number): boolean {
    if (bytes === null) {
      this.#since = now;
      return false;
    }
    if (bytes > this.#bytes) {
      this.#bytes = bytes;
      this.#since = now;
      return false;
    }
    return now - this.#since >= STALL_MS;
  }
}
