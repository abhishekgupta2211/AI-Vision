"use client";

import { useEffect, useRef, useState } from "react";
import { api, toApiError } from "@/lib/api";
import { msUntil } from "@/lib/clock";
import type { ViewerSession } from "@/lib/types";
import { whepResourceUrl } from "@/lib/whep";
import { Button, Spinner } from "./ui";

const ICE_GATHER_TIMEOUT_MS = 5000;
const JOIN_TIMEOUT_MS = 15000;
/** Renew the viewer session this long before it expires, so a long view is not cut. */
const RENEW_BEFORE_MS = 60000;
/** Never renew more often than this, whatever the expiry times say. */
const MIN_RENEW_GAP_MS = 30000;
/** setTimeout fires at once for delays above 2^31 - 1 ms. */
const MAX_TIMER_MS = 2 ** 31 - 1;
/** On unmount the peer connection closes when the WHEP DELETE has answered, or after this long. */
const PEER_CLOSE_GRACE_MS = 2000;

type PlayerState =
  | { kind: "starting" }
  | { kind: "connecting" }
  | { kind: "playing" }
  | { kind: "unavailable" }
  | { kind: "forwarding_off"; message: string }
  | { kind: "ended" }
  | { kind: "error"; message: string; code?: string };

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
 * without failing; 409 forwarding_off asks for forwarding to be switched on.
 */
export function WhepPlayer({ cameraId, cameraName }: { cameraId: string; cameraName: string }) {
  const [attempt, setAttempt] = useState(0);
  // a new key mounts a fresh session: every retry starts from a clean peer connection and viewer session
  return (
    <PlayerSession
      key={`${cameraId}:${attempt}`}
      cameraId={cameraId}
      cameraName={cameraName}
      onRetry={() => setAttempt((n) => n + 1)}
    />
  );
}

function PlayerSession({
  cameraId,
  cameraName,
  onRetry,
}: {
  cameraId: string;
  cameraName: string;
  onRetry: () => void;
}) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const playingRef = useRef(false);
  const [state, setState] = useState<PlayerState>({ kind: "starting" });

  useEffect(() => {
    let disposed = false;
    const ctrl = new AbortController();
    let pc: RTCPeerConnection | null = null;
    let session: ViewerSession | null = null;
    let resourceUrl: string | null = null;
    const timers: Array<ReturnType<typeof setTimeout>> = [];
    playingRef.current = false;

    const set = (next: PlayerState) => {
      if (!disposed) setState(next);
    };

    const run = async () => {
      try {
        session = await api.createViewerSession(cameraId, ctrl.signal);
      } catch (err) {
        if (disposed) return;
        const e = toApiError(err);
        if (e.status === 404 || e.status === 403) set({ kind: "unavailable" });
        else if (e.code === "forwarding_off") set({ kind: "forwarding_off", message: e.userMessage });
        else set({ kind: "error", message: e.userMessage, code: e.code });
        return;
      }
      if (disposed) {
        api.deleteViewerSession(session.viewer_session_id).catch(() => undefined);
        session = null;
        return;
      }
      if (typeof RTCPeerConnection === "undefined") {
        set({ kind: "error", message: "This browser does not support live video (WebRTC)." });
        return;
      }

      const peer = new RTCPeerConnection({ bundlePolicy: "max-bundle" });
      pc = peer;
      peer.addTransceiver("video", { direction: "recvonly" });
      peer.ontrack = (ev) => {
        const video = videoRef.current;
        if (!video) return;
        video.srcObject = ev.streams[0] ?? new MediaStream([ev.track]);
        video.play().catch(() => undefined);
      };
      peer.onconnectionstatechange = () => {
        if (peer.connectionState === "failed") {
          set({ kind: "error", message: "The video connection failed. Check your network and try again." });
        }
      };
      set({ kind: "connecting" });

      const offer = await peer.createOffer();
      await peer.setLocalDescription(offer);
      await waitForIceGathering(peer, ICE_GATHER_TIMEOUT_MS, ctrl.signal);
      if (disposed) return;
      const sdp = peer.localDescription?.sdp;
      if (!sdp) throw new Error("The browser did not create a video offer.");

      let res: Response;
      try {
        res = await fetch(session.whep_url, {
          method: "POST",
          headers: { "Content-Type": "application/sdp", Authorization: `Bearer ${session.token}` },
          body: sdp,
          credentials: "omit",
          cache: "no-store",
          referrerPolicy: "no-referrer",
          signal: ctrl.signal,
        });
      } catch (err) {
        if (disposed) return;
        if (err instanceof DOMException && err.name === "AbortError") return;
        set({ kind: "error", message: "The live video server could not be reached." });
        return;
      }
      if (res.status !== 201 && res.status !== 200) {
        set({ kind: "error", message: whepFailure(res.status), code: `whep_${res.status}` });
        return;
      }
      const location = res.headers.get("Location");
      if (location) resourceUrl = whepResourceUrl(session.whep_url, location, window.location.href);
      const answer = await res.text();
      if (disposed) return;
      await peer.setRemoteDescription({ type: "answer", sdp: answer });

      timers.push(
        setTimeout(() => {
          if (!playingRef.current) set({ kind: "error", message: "No video arrived from the camera. Try again." });
        }, JOIN_TIMEOUT_MS),
      );
      const scheduleRenewal = (current: ViewerSession) => {
        // server time (lib/clock), not the client clock: a client clock minutes ahead would otherwise renew at once,
        // again and again; the minimum gap bounds the renewals whatever the times say
        const remaining = msUntil(current.expires_at);
        const due = Number.isFinite(remaining)
          ? Math.min(MAX_TIMER_MS, Math.max(MIN_RENEW_GAP_MS, remaining - RENEW_BEFORE_MS))
          : MIN_RENEW_GAP_MS;
        timers.push(
          setTimeout(() => {
            if (disposed) return;
            api.renewViewerSession(current.viewer_session_id).then(
              (renewed) => {
                if (disposed) return;
                session = renewed;
                scheduleRenewal(renewed);
              },
              (err: unknown) => {
                if (disposed) return;
                const e = toApiError(err);
                peer.close();
                if (e.code === "forwarding_off") set({ kind: "forwarding_off", message: e.userMessage });
                else set({ kind: "ended" });
              },
            );
          }, due),
        );
      };
      scheduleRenewal(session);
    };

    run().catch((err: unknown) => {
      if (disposed || (err instanceof DOMException && err.name === "AbortError")) return;
      set({ kind: "error", message: err instanceof Error ? err.message : "Live view failed." });
    });

    // Ends everything once: on unmount (client-side navigation) and on pagehide (reload, full navigation, tab close),
    // where React cleanups do not run. keepalive lets the DELETE requests outlive the page. On unmount the WHEP session
    // is ended by its DELETE (as WHEP intends) before the peer connection closes, at most PEER_CLOSE_GRACE_MS later:
    // closing first would end it on the media server already and the DELETE would find nothing. A page that is going
    // away closes its peer connection at once.
    let tornDown = false;
    const teardown = (pageGoing: boolean) => {
      if (tornDown) return;
      tornDown = true;
      ctrl.abort();
      for (const t of timers) clearTimeout(t);
      const peer = pc;
      pc = null;
      if (peer) {
        peer.ontrack = null;
        peer.onconnectionstatechange = null;
      }
      const video = videoRef.current;
      if (video) video.srcObject = null;
      const s = session;
      session = null;
      const closePeer = () => peer?.close();
      const whepDeleted =
        s && resourceUrl
          ? fetch(resourceUrl, {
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
    const onPageHide = () => {
      teardown(true);
      if (!disposed) {
        disposed = true; // the unfinished start-up stops at its next check
        setState({ kind: "ended" }); // shown if the page comes back from the back/forward cache
      }
    };
    window.addEventListener("pagehide", onPageHide);

    return () => {
      window.removeEventListener("pagehide", onPageHide);
      disposed = true;
      teardown(false);
    };
  }, [cameraId]);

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
          onPlaying={() => {
            playingRef.current = true;
            setState((s) => (s.kind === "connecting" || s.kind === "starting" ? { kind: "playing" } : s));
          }}
        />
        {overlay ? (
          <div
            className="absolute inset-0 flex items-center justify-center bg-neutral-900/80"
            role="status"
            aria-live="polite"
          >
            {overlay}
          </div>
        ) : null}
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
