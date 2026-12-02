"use client";

import { useEffect, useRef, useState } from "react";
import { ApiError, api, timeoutSignal, toApiError } from "@/lib/api";
import { msUntil } from "@/lib/clock";
import {
  DISCONNECTED_GRACE_MS,
  inboundVideoBytes,
  onCreateFailure,
  onRenewFailure,
  RetryBudget,
  retriesPaused,
  StallWatch,
  waitWithin,
} from "@/lib/reconnect";
import type { ViewerSession } from "@/lib/types";
import { whepResourceUrl } from "@/lib/whep";
import { Button, Spinner } from "./ui";

const ICE_GATHER_TIMEOUT_MS = 5000;
const JOIN_TIMEOUT_MS = 15000;
/**
 * An attempt waits this long for the viewer session create, and the WHEP offer ends after this long, so a hanging
 * request cannot hold the player. Only the wait for the create ends: the request itself goes on (see below).
 */
const REQUEST_TIMEOUT_MS = 15000;
/**
 * A viewer session create still running after the attempt stopped waiting for it ends after this long. Until then a
 * late answer is deleted at once: the API stores the session before it answers, so aborting the request would leave
 * that session open (until it expires) without anybody knowing its id.
 */
const CREATE_ANSWER_LIMIT_MS = 60000;
/** Renew the viewer session this long before it expires, so a long view is not cut. */
const RENEW_BEFORE_MS = 60000;
/** Never renew more often than this, whatever the expiry times say. */
const MIN_RENEW_GAP_MS = 30000;
/** setTimeout fires at once for delays above 2^31 - 1 ms. */
const MAX_TIMER_MS = 2 ** 31 - 1;
/** When a connection ends, its peer connection closes once the WHEP DELETE has answered, or after this long. */
const PEER_CLOSE_GRACE_MS = 2000;
/** How often a playing connection's received bytes are read (lib/reconnect.ts StallWatch). */
const STATS_INTERVAL_MS = 1000;

type PlayerState =
  | { kind: "starting" }
  | { kind: "connecting" }
  | { kind: "playing" }
  | { kind: "reconnecting" }
  | { kind: "unavailable" }
  | { kind: "forwarding_off"; message: string }
  | { kind: "ended" }
  | { kind: "error"; message: string; code?: string };

/** One attempt: a viewer session and its WebRTC connection, from creating the session until the connection ends. */
interface Connection {
  ctrl: AbortController;
  pc: RTCPeerConnection | null;
  session: ViewerSession | null;
  resourceUrl: string | null;
  timers: Set<ReturnType<typeof setTimeout>>;
  /** Set when the connection is released: its late callbacks then do nothing. */
  over: boolean;
  playing: boolean;
}

function isAbort(err: unknown): boolean {
  return err instanceof DOMException && err.name === "AbortError";
}

/** What a failed viewer session create means to the player: the end of the wait (waitWithin) reads as a timeout. */
function createError(err: unknown): ApiError {
  if (err instanceof DOMException && err.name === "TimeoutError") {
    return new ApiError({
      status: 0,
      code: "timeout",
      title: "The server took too long to answer. Try again in a moment.",
    });
  }
  return toApiError(err);
}

/** Resolves when ICE gathering is complete (the offer then carries every candidate), on timeout, or on abort. */
function waitForIceGathering(pc: RTCPeerConnection, timeoutMs: number, signal: AbortSignal): Promise<void> {
  if (pc.iceGatheringState === "complete") return Promise.resolve();
  return new Promise((resolve) => {
    const done = () => {
      clearTimeout(timer);
      pc.removeEventListener("icegatheringstatechange", check);
      signal.removeEventListener("abort", done);
      resolve();
    };
    const check = () => {
      if (pc.iceGatheringState === "complete") done();
    };
    const timer = setTimeout(done, timeoutMs);
    pc.addEventListener("icegatheringstatechange", check);
    signal.addEventListener("abort", done);
  });
}

function whepFailure(status: number): string {
  if (status === 401 || status === 403) return "The live view ticket was refused. Try again.";
  if (status === 404)
    return "The camera stream is not available right now. Check that the edge device is online and forwarding is on.";
  if (status === 429) return "Too many live views are open. Close one and try again.";
  return `The live video server answered with an error (HTTP ${status}).`;
}

/**
 * Live view over WHEP: creates a viewer session (POST /cameras/{id}/viewer-sessions), negotiates a receive-only
 * WebRTC video connection with the media server using the session's bearer token, and tears everything down
 * (peer connection, WHEP resource, viewer session) when unmounted. The viewer session is renewed shortly before it
 * expires. A 404 or 403 for the viewer session means live view is not offered for this camera, which the page shows
 * without failing; 409 forwarding_off asks for forwarding to be switched on. A viewer session create that answers only
 * after the player stopped waiting for it (timeout, release, unmount) is deleted as soon as its answer arrives.
 *
 * Once the video has played, a lost connection reconnects by itself (lib/reconnect.ts): the peer connection failed or
 * stayed "disconnected" past a short grace, the media server ended the session (DTLS closed, track ended, no more video
 * bytes), or a renewal says the viewer session ended. Each attempt releases the previous connection completely and
 * starts a new viewer session, one attempt at a time, after a capped backoff with jitter, while "Reconnecting…" shows.
 * Retries stop when unmounted, pause while the tab has been hidden for long, stop for good when signed out or when live
 * view is no longer offered, and give up after about two minutes of failure (then the error with "Try again").
 */
export function WhepPlayer({
  cameraId,
  cameraName,
  variant = "card",
}: {
  cameraId: string;
  cameraName: string;
  /** "background": only the video, stretched over its positioned parent (the AI zone editor draws on top of it). */
  variant?: "card" | "background";
}) {
  const [attempt, setAttempt] = useState(0);
  // a new key mounts a fresh session: every retry starts from a clean peer connection and viewer session
  return (
    <PlayerSession
      key={`${cameraId}:${attempt}`}
      cameraId={cameraId}
      cameraName={cameraName}
      variant={variant}
      onRetry={() => setAttempt((n) => n + 1)}
    />
  );
}

/** The small status line of the background variant; reconnecting stays silent there (empty text: nothing shown). */
const BACKGROUND_STATUS: Record<PlayerState["kind"], string> = {
  starting: "Starting live video…",
  connecting: "Connecting to the camera…",
  playing: "",
  reconnecting: "",
  unavailable: "Live video is not available",
  forwarding_off: "Live video is off for this camera",
  ended: "The live video ended",
  error: "Live video failed",
};

function PlayerSession({
  cameraId,
  cameraName,
  variant,
  onRetry,
}: {
  cameraId: string;
  cameraName: string;
  variant: "card" | "background";
  onRetry: () => void;
}) {
  const videoRef = useRef<HTMLVideoElement>(null);
  /** Called by the video element's "playing" event; set by the effect, which owns the connections. */
  const onPlayingRef = useRef<() => void>(() => undefined);
  const [state, setState] = useState<PlayerState>({ kind: "starting" });

  useEffect(() => {
    let disposed = false;
    /** The attempt in flight or the connection playing: never more than one. */
    let current: Connection | null = null;
    let retryTimer: ReturnType<typeof setTimeout> | null = null;
    /** A retry fell due while the tab had been hidden for long: it waits for the tab to be visible. */
    let parked = false;
    /** Set when a connection has played: from then on a lost connection reconnects by itself. */
    let armed = false;
    let hiddenSince: number | null = document.visibilityState === "hidden" ? Date.now() : null;
    const budget = new RetryBudget(() => Date.now());

    const set = (next: PlayerState) => {
      if (!disposed) setState(next);
    };

    /** A timer owned by the connection: cleared when it is released, and silent once it is over. */
    const later = (conn: Connection, fn: () => void, ms: number) => {
      const t = setTimeout(() => {
        conn.timers.delete(t);
        if (!conn.over && !disposed) fn();
      }, ms);
      conn.timers.add(t);
      return t;
    };

    // Ends one connection completely. The WHEP session is ended by its DELETE (as WHEP intends) before the peer
    // connection closes, at most PEER_CLOSE_GRACE_MS later: closing first would end it on the media server already and
    // the DELETE would find nothing. A page that is going away closes its peer connection at once; keepalive lets the
    // DELETE requests outlive the page. The viewer session is deleted in the API either way.
    const release = (conn: Connection, pageGoing: boolean) => {
      if (conn.over) return;
      conn.over = true;
      conn.ctrl.abort();
      for (const t of conn.timers) clearTimeout(t);
      conn.timers.clear();
      if (current === conn) current = null;
      const peer = conn.pc;
      conn.pc = null;
      if (peer) {
        peer.ontrack = null;
        peer.onconnectionstatechange = null;
        for (const receiver of peer.getReceivers()) {
          receiver.track.onended = null;
          if (receiver.transport) receiver.transport.onstatechange = null;
        }
      }
      const video = videoRef.current;
      if (video) video.srcObject = null;
      const s = conn.session;
      conn.session = null;
      const closePeer = () => peer?.close();
      const whepDeleted =
        s && conn.resourceUrl
          ? fetch(conn.resourceUrl, {
              method: "DELETE",
              headers: { Authorization: `Bearer ${s.token}` },
              credentials: "omit",
              keepalive: true,
            }).catch(() => undefined)
          : null;
      if (whepDeleted && !pageGoing) {
        const grace = setTimeout(closePeer, PEER_CLOSE_GRACE_MS);
        whepDeleted.finally(() => {
          clearTimeout(grace);
          closePeer();
        });
      } else {
        closePeer();
      }
      if (s) api.deleteViewerSession(s.viewer_session_id).catch(() => undefined);
    };

    /** Ends the connection and shows `next`; nothing is retried. */
    const stop = (conn: Connection, next: PlayerState) => {
      release(conn, false);
      set(next);
    };

    /** Waits for the next attempt, or gives up (the error with "Try again") after about two minutes of failure. */
    const scheduleRetry = (message: string, code?: string) => {
      const delay = budget.next();
      if (delay === null) {
        set({ kind: "error", message, code });
        return;
      }
      set({ kind: "reconnecting" });
      retryTimer = setTimeout(() => {
        retryTimer = null;
        startAttempt();
      }, delay);
    };

    /** The connection failed or was lost. Before the first picture that is the error, as always; after it, a retry. */
    const lost = (conn: Connection, message: string, code?: string) => {
      if (conn.over || disposed) return;
      release(conn, false);
      if (armed) scheduleRetry(message, code);
      else set({ kind: "error", message, code });
    };

    /** Reads the received video bytes every second while playing: none for STALL_MS means the session ended. */
    const watchStalls = (conn: Connection) => {
      const peer = conn.pc;
      if (!peer) return;
      const watch = new StallWatch(Date.now());
      const tick = () => {
        later(
          conn,
          () => {
            peer.getStats().then(
              (report) => {
                if (conn.over || disposed) return;
                if (watch.stalled(inboundVideoBytes(report), Date.now())) lost(conn, "The live video stopped.");
                else tick();
              },
              () => {
                if (!conn.over && !disposed) tick();
              },
            );
          },
          STATS_INTERVAL_MS,
        );
      };
      tick();
    };

    onPlayingRef.current = () => {
      const conn = current;
      if (!conn || conn.over || conn.playing || disposed) return;
      conn.playing = true;
      armed = true;
      budget.reset();
      watchStalls(conn);
      set({ kind: "playing" });
    };

    const connect = async (conn: Connection) => {
      const first = !armed;
      let session: ViewerSession;
      // The attempt waits at most REQUEST_TIMEOUT_MS (and not past its release) for the create, but the request is not
      // aborted then: a session that arrives after the attempt stopped waiting is deleted at once, so no attempt (timed
      // out, released, unmounted) leaves a viewer session open in the API.
      const answerLimit = timeoutSignal(undefined, CREATE_ANSWER_LIMIT_MS);
      const created = api.createViewerSession(cameraId, answerLimit.signal);
      created.then(answerLimit.dispose, answerLimit.dispose);
      try {
        session = await waitWithin(created, REQUEST_TIMEOUT_MS, conn.ctrl.signal, (late) => {
          api.deleteViewerSession(late.viewer_session_id).catch(() => undefined);
        });
      } catch (err) {
        if (conn.over || disposed || isAbort(err)) return;
        const e = createError(err);
        const outcome = onCreateFailure(e.status, e.code);
        if (outcome === "unavailable") stop(conn, { kind: "unavailable" });
        else if (outcome === "forwarding_off") stop(conn, { kind: "forwarding_off", message: e.userMessage });
        else if (outcome === "signed_out") stop(conn, { kind: "error", message: e.userMessage, code: e.code });
        else lost(conn, e.userMessage, e.code);
        return;
      }
      if (conn.over || disposed) {
        api.deleteViewerSession(session.viewer_session_id).catch(() => undefined);
        return;
      }
      conn.session = session;
      if (typeof RTCPeerConnection === "undefined") {
        stop(conn, { kind: "error", message: "This browser does not support live video (WebRTC)." });
        return;
      }

      const peer = new RTCPeerConnection({ bundlePolicy: "max-bundle" });
      conn.pc = peer;
      peer.addTransceiver("video", { direction: "recvonly" });
      peer.ontrack = (ev) => {
        if (conn.over) return;
        ev.track.onended = () => lost(conn, "The live video ended.");
        const video = videoRef.current;
        if (!video) return;
        video.srcObject = ev.streams[0] ?? new MediaStream([ev.track]);
        video.play().catch(() => undefined);
      };
      let grace: ReturnType<typeof setTimeout> | null = null;
      peer.onconnectionstatechange = () => {
        const s = peer.connectionState;
        if (s === "failed") {
          lost(conn, "The video connection failed. Check your network and try again.");
        } else if (s === "disconnected") {
          // "disconnected" can recover by itself: only a lasting one counts
          grace ??= later(
            conn,
            () => {
              grace = null;
              if (peer.connectionState === "disconnected") {
                lost(conn, "The video connection was lost. Check your network and try again.");
              }
            },
            DISCONNECTED_GRACE_MS,
          );
        } else if (grace !== null) {
          clearTimeout(grace);
          conn.timers.delete(grace);
          grace = null;
        }
      };
      if (first) set({ kind: "connecting" });

      const offer = await peer.createOffer();
      await peer.setLocalDescription(offer);
      await waitForIceGathering(peer, ICE_GATHER_TIMEOUT_MS, conn.ctrl.signal);
      if (conn.over || disposed) return;
      const sdp = peer.localDescription?.sdp;
      if (!sdp) throw new Error("The browser did not create a video offer.");

      let res: Response;
      let answer = "";
      const whepLimit = timeoutSignal(conn.ctrl.signal, REQUEST_TIMEOUT_MS);
      try {
        res = await fetch(session.whep_url, {
          method: "POST",
          headers: { "Content-Type": "application/sdp", Authorization: `Bearer ${session.token}` },
          body: sdp,
          credentials: "omit",
          cache: "no-store",
          referrerPolicy: "no-referrer",
          signal: whepLimit.signal,
        });
        if (res.status === 201 || res.status === 200) {
          // known before the body is read, so a release from here on ends the WHEP session too
          const location = res.headers.get("Location");
          if (location) conn.resourceUrl = whepResourceUrl(session.whep_url, location, window.location.href);
          answer = await res.text();
        }
      } catch {
        if (!conn.over && !disposed) lost(conn, "The live video server could not be reached.");
        return;
      } finally {
        whepLimit.dispose();
      }
      if (conn.over || disposed) return;
      if (res.status !== 201 && res.status !== 200) {
        lost(conn, whepFailure(res.status), `whep_${res.status}`);
        return;
      }
      await peer.setRemoteDescription({ type: "answer", sdp: answer });
      if (conn.over || disposed) return;
      // the media server ending the WHEP session closes DTLS at once (sooner than ICE notices the silence)
      const dtls = peer.getReceivers()[0]?.transport ?? null;
      if (dtls) {
        dtls.onstatechange = () => {
          if (dtls.state === "closed" || dtls.state === "failed") lost(conn, "The live video session ended.");
        };
      }

      later(
        conn,
        () => {
          if (!conn.playing) lost(conn, "No video arrived from the camera. Try again.");
        },
        JOIN_TIMEOUT_MS,
      );
      const scheduleRenewal = (renewing: ViewerSession) => {
        // server time (lib/clock), not the client clock: a client clock minutes ahead would otherwise renew at once,
        // again and again; the minimum gap bounds the renewals whatever the times say
        const remaining = msUntil(renewing.expires_at);
        const due = Number.isFinite(remaining)
          ? Math.min(MAX_TIMER_MS, Math.max(MIN_RENEW_GAP_MS, remaining - RENEW_BEFORE_MS))
          : MIN_RENEW_GAP_MS;
        later(
          conn,
          () => {
            api.renewViewerSession(renewing.viewer_session_id).then(
              (renewed) => {
                if (conn.over || disposed) return;
                conn.session = renewed;
                scheduleRenewal(renewed);
              },
              (err: unknown) => {
                if (conn.over || disposed) return;
                const e = toApiError(err);
                const outcome = onRenewFailure(e.status);
                if (outcome === "signed_out") stop(conn, { kind: "error", message: e.userMessage, code: e.code });
                else if (outcome === "reconnect") lost(conn, e.userMessage, e.code);
                else scheduleRenewal(renewing); // the session is still valid: try again after the minimum gap
              },
            );
          },
          due,
        );
      };
      scheduleRenewal(session);
    };

    /** Starts one attempt, unless one is in flight or due, or the tab has been hidden for long (then it waits). */
    const startAttempt = () => {
      if (disposed || current !== null || retryTimer !== null) return;
      if (retriesPaused(hiddenSince, Date.now())) {
        parked = true;
        return;
      }
      const conn: Connection = {
        ctrl: new AbortController(),
        pc: null,
        session: null,
        resourceUrl: null,
        timers: new Set(),
        over: false,
        playing: false,
      };
      current = conn;
      connect(conn).catch((err: unknown) => {
        if (conn.over || disposed || isAbort(err)) return;
        lost(conn, err instanceof Error && err.message ? err.message : "Live view failed.");
      });
    };

    const onVisibility = () => {
      if (document.visibilityState === "hidden") {
        hiddenSince ??= Date.now();
        return;
      }
      hiddenSince = null;
      if (parked && !disposed) {
        parked = false;
        budget.reset(); // the time hidden does not count towards giving up
        set({ kind: "reconnecting" });
        startAttempt();
      }
    };

    // Ends everything once: on unmount (client-side navigation) and on pagehide (reload, full navigation, tab close),
    // where React cleanups do not run.
    const shutDown = (pageGoing: boolean) => {
      disposed = true;
      parked = false;
      if (retryTimer !== null) clearTimeout(retryTimer);
      retryTimer = null;
      if (current) release(current, pageGoing);
    };
    const onPageHide = () => {
      if (disposed) return;
      shutDown(true);
      setState({ kind: "ended" }); // shown if the page comes back from the back/forward cache
    };
    window.addEventListener("pagehide", onPageHide);
    document.addEventListener("visibilitychange", onVisibility);

    startAttempt();

    return () => {
      window.removeEventListener("pagehide", onPageHide);
      document.removeEventListener("visibilitychange", onVisibility);
      onPlayingRef.current = () => undefined;
      shutDown(false);
    };
  }, [cameraId]);

  const onPlaying = () => onPlayingRef.current();

  if (variant === "background") {
    const status = BACKGROUND_STATUS[state.kind];
    return (
      <div className="absolute inset-0 bg-neutral-900" data-testid="zone-live-video" data-state={state.kind}>
        <video
          ref={videoRef}
          // stretched to the coded frame, so zone coordinates (fractions of the frame) line up with the picture
          className="h-full w-full object-fill"
          muted
          playsInline
          autoPlay
          aria-label={`Live video of ${cameraName}`}
          onPlaying={onPlaying}
        />
        {/* always mounted, so a status that appears is announced (a live region inserted with its text often is not);
            empty while playing and while reconnecting, which stays silent here */}
        <span
          className={status ? "absolute top-2 right-2 rounded bg-black/60 px-2 py-0.5 text-xs text-white" : "sr-only"}
          role="status"
        >
          {status}
        </span>
      </div>
    );
  }

  const overlay = (() => {
    switch (state.kind) {
      case "starting":
      case "connecting":
        return (
          <div className="flex flex-col items-center gap-3 text-white/90">
            <Spinner className="size-8" />
            <p className="text-sm">{state.kind === "starting" ? "Starting live view…" : "Connecting to the camera…"}</p>
          </div>
        );
      case "reconnecting":
        return (
          <div className="flex max-w-sm flex-col items-center gap-3 px-4 text-center text-white/90">
            <Spinner className="size-8" />
            <p className="text-sm font-medium">Reconnecting…</p>
            <p className="text-xs text-white/70">The live video was interrupted. It comes back by itself.</p>
          </div>
        );
      case "forwarding_off":
        return (
          <div className="max-w-sm px-4 text-center text-white/90">
            <p className="font-medium">Live view is off for this camera</p>
            <p className="mt-1 text-sm text-white/70">{state.message}</p>
          </div>
        );
      case "unavailable":
        return (
          <div className="max-w-sm px-4 text-center text-white/90">
            <p className="font-medium">Live view is not available</p>
            <p className="mt-1 text-sm text-white/70">
              Live view is not offered for this camera yet. Details and settings below still work.
            </p>
          </div>
        );
      case "ended":
        return (
          <div className="flex flex-col items-center gap-3 px-4 text-center text-white/90">
            <p className="font-medium">The live view session ended</p>
            <Button variant="secondary" size="sm" onClick={onRetry}>
              Watch again
            </Button>
          </div>
        );
      case "error":
        return (
          <div className="flex max-w-sm flex-col items-center gap-3 px-4 text-center text-white/90">
            <p className="font-medium">Live view failed</p>
            <p className="text-sm text-white/70">{state.message}</p>
            <Button variant="secondary" size="sm" onClick={onRetry}>
              Try again
            </Button>
          </div>
        );
      default:
        return null;
    }
  })();

  return (
    <figure className="flex flex-col gap-2" data-testid="whep-player" data-state={state.kind}>
      <div className="relative aspect-video w-full overflow-hidden rounded-lg bg-neutral-900">
        <video
          ref={videoRef}
          className="absolute inset-0 h-full w-full object-contain"
          muted
          playsInline
          autoPlay
          aria-label={`Live video of ${cameraName}`}
          onPlaying={onPlaying}
        />
        {/* The live region is always mounted and only its content changes: a region inserted together with its text
            (playing -> "Reconnecting…") is announced unreliably. While playing it is visually hidden and says so. */}
        <div
          className={overlay ? "absolute inset-0 flex items-center justify-center bg-neutral-900/80" : "sr-only"}
          role="status"
          aria-live="polite"
        >
          {overlay ?? (state.kind === "playing" ? "Live video is playing." : null)}
        </div>
        {state.kind === "playing" ? (
          <span className="absolute top-3 left-3 inline-flex items-center gap-1.5 rounded bg-black/60 px-2 py-0.5 text-xs font-semibold text-white">
            <span aria-hidden="true" className="size-2 rounded-full bg-red-500" />
            LIVE
          </span>
        ) : null}
      </div>
      <figcaption className="flex items-center justify-between gap-2 text-xs text-ink/60">
        <span>Live view uses the forwarded stream of this camera.</span>
        {state.kind === "playing" ? (
          <button
            type="button"
            className="font-medium text-brand-700 hover:underline"
            onClick={() => videoRef.current?.requestFullscreen?.().catch(() => undefined)}
          >
            Full screen
          </button>
        ) : null}
      </figcaption>
    </figure>
  );
}
