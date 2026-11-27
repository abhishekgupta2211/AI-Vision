"""Spike P0-6: throttled uplink (docs/phases/PHASE0_SPIKES.md section 3). L1 only; no capacity claim.

Topology (one PC, loopback only; the P0-3a stack plus a shaper):
  mock recorder (P0-2: MediaMTX alwaysAvailableFile on 127.0.0.77:10554, Streaming/Channels/101 = main 640x360 ~500 kb/s,
  102 = sub 320x180 ~150 kb/s, both 10 fps GOP 20)
    -> edge MediaMTX (127.0.0.1:18554, API 19997, metrics 19998); each path pulls the mock over TCP and pushes it on with
       - the native path-level forward (dest rtsps://127.0.0.1:18322/<path>, destFingerprint = cloud certificate), or
       - the FFmpeg pump (runOnAvailable: ffmpeg -rtsp_transport tcp -i rtsp://127.0.0.1:18554/<path> -map 0:v:0 -an
         -c copy -f rtsp -rtsp_transport tcp -tls_verify 0 rtsps://127.0.0.1:18322/<path>, runOnAvailableRestart)
    -> TCP shaper 127.0.0.1:18322 (tcp_shaper.py; control 127.0.0.1:18900): token-bucket uplink limit, per-direction
       one-way delay + jitter (byte order kept), blackhole; TLS passes through untouched
    -> cloud MediaMTX: RTSPS 127.0.0.1:8322 (self-signed certificate from Git's OpenSSL), RTSP 8554 (readers), API 9997,
       metrics 9998, authMethod http -> auth hook stub 127.0.0.1:8020 (allow rules for the edge publisher and the reader).

Probes: a Python RTSP/TCP reader on the edge path (the reference) and one on every cloud path (8554) hash every H.264
access unit (slice NAL units only), so each frame that reaches the cloud is matched with the same frame at the edge. That
gives an end-to-end delay estimate (edge reader arrival -> cloud reader arrival; modulo the 30 s clip loop), cloud-side
continuity (gaps) and intact-frame counts. A monitor polls the cloud and edge APIs every 0.5 s (path ready, publisher
sessions, inbound bytes) and the shaper every 1 s; MediaMTX logs give teardown reasons.

Cases (separate heavy runs selected with -k; each run stores its result and merges the other case's stored result into
docs/evidence/spikes/P0-6.json):
  case_a: per pump (native forward, then FFmpeg pump), main stream 101: 30 s unshaped baseline (wire bitrate W through
          the shaper), throttle to 0.7 x W for 180 s, lift (recovery observed 60 s), 30 s link cut (blackhole), restore
          (recovery observed 60 s). G4 recovery criterion (docs/DECISIONS_LOG.md): live again <= 30 s after the restore.
  case_b: rtt250 = 125 ms one-way delay + U(-20, +20) ms jitter in each direction, uplink limited to 2 x the total wire
          bitrate; 1 and then 4 sub-streams (102) per pump with both pumps on the link at once, 10 min each.

Run (PowerShell): $env:PYTHONPATH='D:\\AI Vision\\tests\\spikes'
  scripts\\aiv.ps1 heavy -Label P0-6-A -- .local\\.venv\\Scripts\\python.exe -m pytest tests\\spikes\\test_p0_6_throttled_uplink.py -q -p no:cacheprovider -s -k case_a
  scripts\\aiv.ps1 heavy -Label P0-6-B -- ... -k case_b
P06_SCALE=0.1 shortens every phase for a smoke run (results go to .local\\spikes\\P0-6 only, never to docs).
Runtime files: .local\\spikes\\P0-6 (git-ignored): configs, logs, raw samples, stored case results.
"""
from __future__ import annotations

import bisect
import hashlib
import json
import os
import re
import secrets
import shutil
import socket
import struct
import sys
import threading
import time
from collections import Counter

import psutil
import pytest

import cloud_edge_helpers as ce
import media_helpers as mh
from evidence import ROOT, Evidence, cap, utc
from tcp_shaper import ShaperClient

SPIKE = ROOT / ".local" / "spikes" / "P0-6"
SCALE = float(os.environ.get("P06_SCALE", "1") or 1)
SMOKE = abs(SCALE - 1.0) > 1e-9
TLS = SPIKE / "tls"
RESULTS = SPIKE / ("results-smoke" if SMOKE else "results")
SECRETS = SPIKE / "secrets.json"
SHAPER_PY = ROOT / "tests" / "spikes" / "tcp_shaper.py"
CLOUD_API = "http://" + ce.CLOUD_API
EDGE_API = "http://" + ce.EDGE_API
HOOK_URL = f"http://{ce.HOOK_ADDR[0]}:{ce.HOOK_ADDR[1]}/mediamtx/auth"
SHAPER_MEDIA = ("127.0.0.1", 18322)
SHAPER_CTL = ("127.0.0.1", 18900)
PORTS = ce.SPIKE_PORTS + [SHAPER_MEDIA[1], SHAPER_CTL[1]]
MOCK_USER, EDGE_USER, READER_USER, PUMP_USER, PROBE_USER = "aivmock", "edge-node-1", "viewer", "pump", "probe"
EDGE_UDP_MAX_PAYLOAD = 1472  # P0-3a: >= source RTP packet + 10 (SRTP tag) for the native RTSPS forward
OWNER = {"native": "mediamtx.exe", "ffmpeg": "ffmpeg.exe"}
PUMP_NAME = {"native": "native MediaMTX forward", "ffmpeg": "FFmpeg pump"}
FPS = 10
LOOP_S = 30.0                # both synthetic clips loop every 30 s (300 frames)
LIVE_DELAY_S = 2.0           # a cloud frame is "live" when its end-to-end delay estimate is <= 2 s
G4_RECOVERY_S = 30.0         # docs/DECISIONS_LOG.md: kill-link recovery G4-core <= 30 s after restore
G4_TARGET_S = 20.0           # engineering target
THROTTLE_FACTOR = 0.7
RTT250 = {"delay_s": 0.125, "jitter_s": 0.020, "uplink_factor": 2.0}
BURST = 16384


def dur(s: float, floor: float) -> float:
    return max(floor, round(s * SCALE, 1))


A_READY_TIMEOUT = 40.0
A_SETTLE = 5.0
A_BASELINE = dur(30, 8)
A_THROTTLE = dur(180, 18)
A_OBSERVE = dur(60, 30)
A_CUT = dur(30, 15)          # must exceed the cloud readTimeout (10 s) to force a teardown
B_PRE = dur(25, 10)
B_DUR = dur(600, 60)
B_READY_TIMEOUT = 60.0

CRED: dict[str, str] = {}
STATE: dict = {}
MEAS: dict = {"A": {}, "B": {}}
READERS: list = []
ANCHOR: dict = {}
RUN = SPIKE / "run"
EV = Evidence("P0-6", "Through a throttled uplink (Python asyncio TCP shaper between edge and cloud RTSPS), how do the native "
                      "MediaMTX 1.21.4 forward and the FFmpeg pump behave: teardowns per minute under 0.7 x bitrate, recovery "
                      "after the throttle is lifted and after a 30 s link cut (G4: <= 30 s), and stability, continuity and "
                      "delay on an rtt250 link (125 ms one-way + 20 ms jitter, uplink 2 x bitrate) with 1 and 4 sub-streams?",
              simulated=["mock recorder: MediaMTX 1.21.4 alwaysAvailableFile on 127.0.0.77:10554 (P0-2) stands in for a real NVR/camera",
                         "synthetic video: FFmpeg testsrc2 encoded with libopenh264 (no camera footage)",
                         "loopback network: recorder, edge, shaper and cloud on one PC (127.0.0.77 / 127.0.0.1); no LAN, WAN, NAT or ISP",
                         "uplink: a Python asyncio TCP shaper (token bucket with TCP flow control, delay, jitter, blackhole) stands in "
                         "for a real constrained or lossy uplink; it never drops or reorders packets",
                         "auth hook: a Python stdlib stub on 127.0.0.1:8020 stands in for the media-agent authorisation endpoint",
                         "TLS: a throwaway self-signed certificate from Git's OpenSSL, pinned by fingerprint (native) or not verified "
                         "(FFmpeg -tls_verify 0), stands in for the node certificate"])


# ---------------------------------------------------------------------------------------------------------------
# small helpers


def secrets_list() -> list[str]:
    import base64
    out = [v for v in CRED.values() if v]
    for user, key in ((MOCK_USER, "mock"), (EDGE_USER, "edge"), (READER_USER, "reader"), (PUMP_USER, "pump"), (PROBE_USER, "probe")):
        if CRED.get(key):
            out.append(base64.b64encode(f"{user}:{CRED[key]}".encode()).decode())
    return out


def s(obj) -> str:
    return mh.scrub(obj if isinstance(obj, str) else json.dumps(obj, default=str), *secrets_list())


def sj(obj):
    return json.loads(s(json.dumps(obj, default=str)))


def r1(x, n: int = 1):
    return None if x is None else round(x, n)


def pct(vals: list[float], q: float) -> float | None:
    if not vals:
        return None
    v = sorted(vals)
    return v[min(len(v) - 1, int(q * (len(v) - 1) + 0.5))]


def inb(x: dict | None):
    if not x:
        return None
    return x.get("inboundBytes", x.get("bytesReceived"))


def proof(case: str, name: str, passed: bool, detail) -> bool:
    EV.proof(f"case {case}: {name}", passed, s(detail))
    EV.doc["proofs"][-1]["case"] = case
    return passed


def mono_now() -> float:
    return time.monotonic()


# ---------------------------------------------------------------------------------------------------------------
# frame reader: RTSP/TCP, reconnecting, one hash per H.264 access unit


class FrameReader(threading.Thread):
    """Reads one RTSP path over TCP (interleaved), reconnecting every 0.5 s after an error, and records
    (arrival time.monotonic(), 8-byte blake2b of the access unit's slice NAL units) for every frame (RTP marker bit)."""

    STALL_S = 10.0

    def __init__(self, label: str, host: str, port: int, path: str, user: str, password: str) -> None:
        super().__init__(daemon=True, name=f"reader-{label}")
        self.label, self.host, self.port, self.path, self.user, self.password = label, host, port, path, user, password
        self.frames: list[tuple[float, bytes]] = []
        self.attempts = Counter()
        self.sessions: list[dict] = []
        self.rtp_lost = 0
        self.packets = 0
        self.stop_ev = threading.Event()
        READERS.append(self)

    def stop(self) -> None:
        self.stop_ev.set()

    def run(self) -> None:
        while not self.stop_ev.is_set():
            try:
                c = mh.RtspClient(self.host, self.port, self.user, self.password, timeout=5.0, auth="basic")
            except OSError as e:
                self.attempts[f"connect {type(e).__name__}"] += 1
                self.stop_ev.wait(0.5)
                continue
            try:
                self._session(c)
            except (ConnectionError, OSError, ValueError, IndexError, struct.error) as e:
                if self.sessions and self.sessions[-1].get("end") is None:
                    self.sessions[-1]["error"] = f"{type(e).__name__}: {e}"[:120]
                self.attempts[f"error {type(e).__name__}"] += 1
            finally:
                if self.sessions and self.sessions[-1].get("end") is None:
                    self.sessions[-1]["end"] = round(time.monotonic(), 3)
                c.close()
            self.stop_ev.wait(0.5)

    def _session(self, c: mh.RtspClient) -> None:
        url = c.url(self.path)
        d = c.request("DESCRIBE", url, {"Accept": "application/sdp"})
        if d["status"] != 200:
            self.attempts[f"DESCRIBE {d['status']}"] += 1
            return
        base = d["headers"].get("content-base") or (url + "/")
        v = mh.parse_sdp_video(d["body"])
        ctrl = v["control"] or "*"
        track = base if ctrl == "*" else (ctrl if ctrl.startswith("rtsp://") else base.rstrip("/") + "/" + ctrl)
        st = c.request("SETUP", track, {"Transport": "RTP/AVP/TCP;unicast;interleaved=0-1"})
        if st["status"] != 200:
            self.attempts[f"SETUP {st['status']}"] += 1
            return
        c.session = st["headers"].get("session", "").split(";")[0].strip() or None
        p = c.request("PLAY", base, {"Range": "npt=0.000-"})
        if p["status"] != 200:
            self.attempts[f"PLAY {p['status']}"] += 1
            return
        self.attempts["PLAY 200"] += 1
        rec = {"start": round(time.monotonic(), 3), "frames": 0, "end": None}
        self.sessions.append(rec)
        c.sock.settimeout(0.5)
        nals: list[bytes] = []
        fu: bytearray | None = None
        seq_prev = None
        last = time.monotonic()
        next_ka = last + 10.0
        while not self.stop_ev.is_set():
            now = time.monotonic()
            if now >= next_ka:
                c.send_request("OPTIONS", base)
                next_ka += 10.0
            try:
                msg = c.next_message()
            except socket.timeout:
                if time.monotonic() - last > self.STALL_S:
                    raise TimeoutError(f"no frame for {self.STALL_S} s")
                continue
            if msg[0] != "rtp" or msg[1] % 2:
                continue
            data = msg[2]
            if len(data) < 12 or data[0] >> 6 != 2:
                continue
            self.packets += 1
            seq = struct.unpack(">H", data[2:4])[0]
            if seq_prev is not None:
                dseq = (seq - seq_prev) & 0xFFFF
                if 1 < dseq < 0x8000:
                    self.rtp_lost += dseq - 1
            seq_prev = seq
            hdr = 12 + 4 * (data[0] & 0x0F)
            if data[0] & 0x10 and len(data) >= hdr + 4:
                hdr += 4 + 4 * struct.unpack(">H", data[hdr + 2:hdr + 4])[0]
            end = len(data) - (data[-1] if data[0] & 0x20 else 0)
            pl = data[hdr:end]
            if pl:
                t = pl[0] & 0x1F
                if 1 <= t <= 23:
                    nals.append(bytes(pl))
                elif t == 24:
                    i = 1
                    while i + 2 <= len(pl):
                        n = struct.unpack(">H", pl[i:i + 2])[0]
                        nals.append(bytes(pl[i + 2:i + 2 + n]))
                        i += 2 + n
                elif t == 28 and len(pl) >= 2:
                    if pl[1] & 0x80:
                        fu = bytearray([(pl[0] & 0xE0) | (pl[1] & 0x1F)]) + pl[2:]
                    elif fu is not None:
                        fu += pl[2:]
                    if pl[1] & 0x40 and fu is not None:
                        nals.append(bytes(fu))
                        fu = None
            if data[1] & 0x80:
                body = b"".join(nal for nal in nals if nal and (nal[0] & 0x1F) in (1, 5))
                if body:
                    self.frames.append((time.monotonic(), hashlib.blake2b(body, digest_size=8).digest()))
                    rec["frames"] += 1
                    last = time.monotonic()
                nals, fu = [], None


def ref_index(reader: FrameReader) -> dict[bytes, list[float]]:
    idx: dict[bytes, list[float]] = {}
    for t, h in list(reader.frames):
        idx.setdefault(h, []).append(t)
    return idx


def seq_delays(frames: list[tuple[float, bytes]], idx: dict) -> list[tuple[float, float | None]]:
    """End-to-end delay of each frame: arrival minus the arrival of the same access unit at the edge reference. The clip
    loops every 30 s, so a hash has one edge instance per loop; the instance is chosen to keep the delay continuous with the
    previous matched frame (a backlog can exceed 30 s), or the most recent instance after a pause of > 5 s. None = no
    matching edge frame (damaged or never seen at the edge)."""
    out: list[tuple[float, float | None]] = []
    prev = prev_t = None
    for t, h in frames:
        lst = idx.get(h)
        i = bisect.bisect_right(lst, t + 0.05) if lst else 0
        cands = [t - x for x in lst[max(0, i - 6):i]] if lst else []
        if not cands:
            out.append((t, None))
            continue
        d = min(cands, key=lambda c: abs(c - prev)) if prev is not None and t - prev_t < 5.0 else min(cands)
        out.append((t, d))
        prev, prev_t = d, t
    return out


def frame_window(td: list[tuple[float, float | None]], t0: float, t1: float) -> dict:
    fr = [(t, d) for t, d in td if t0 <= t <= t1]
    delays = [d for _, d in fr if d is not None]
    times = [t0] + [t for t, _ in fr] + [t1]
    gaps = [b - a for a, b in zip(times, times[1:])]
    big = [(round(a - t0, 1), round(b - a, 2)) for a, b in zip(times, times[1:]) if b - a > 2.0]
    return {"window_s": round(t1 - t0, 1), "frames": len(fr), "fps": r1(len(fr) / (t1 - t0), 2) if t1 > t0 else None,
            "intact_matched": len(delays), "intact_pct": r1(100 * len(delays) / len(fr), 1) if fr else None,
            "live_le_2s": sum(d <= LIVE_DELAY_S for d in delays),
            "e2e_delay_ms": {"p50": r1(1000 * pct(delays, 0.5)) if delays else None, "p95": r1(1000 * pct(delays, 0.95)) if delays else None,
                             "max": r1(1000 * max(delays)) if delays else None, "min": r1(1000 * min(delays)) if delays else None},
            "max_gap_s": r1(max(gaps), 2) if gaps else None, "gaps_over_2s": len(big), "gaps_over_2s_list": big[:12],
            "gaps_over_0_5s": sum(g > 0.5 for g in gaps)}


def recovery(td: list[tuple[float, float | None]], tr: float, te: float) -> dict:
    """Earliest t >= tr from which the cloud reader gets >= 40 frames in 5 s, >= 95 % of them intact with an end-to-end
    delay <= 2 s, and no gap > 1 s. recovery_s = t - tr (None if not within [tr, te - 5])."""
    fr = [(t, d) for t, d in td if tr <= t <= te]
    marks = [(t, d is not None and d <= LIVE_DELAY_S, d) for t, d in fr]
    need = int(0.8 * FPS * 5)
    first_live = next((t - tr for t, ok, _ in marks if ok), None)
    j = 0
    rec = None
    for i in range(len(marks)):
        ti = marks[i][0]
        if ti + 5.0 > te:
            break
        j = max(j, i)
        while j < len(marks) and marks[j][0] <= ti + 5.0:
            j += 1
        win = marks[i:j]
        gaps = [b[0] - a[0] for a, b in zip(win, win[1:])]
        if len(win) >= need and sum(ok for _, ok, _ in win) >= 0.95 * len(win) and (not gaps or max(gaps) <= 1.0):
            rec = ti - tr
            break
    before = [t for t, _ in td if t < tr]
    stale = [d for t, d in fr if d is not None and d > LIVE_DELAY_S]
    return {"recovery_s": r1(rec, 2), "first_live_frame_s": r1(first_live, 2), "frames_after": len(fr),
            "stale_frames_after": len(stale), "max_delay_after_s": r1(max(stale), 2) if stale else None,
            "last_frame_before_restore_s": r1(tr - before[-1], 2) if before else None,
            "meets_g4_30s": rec is not None and rec <= G4_RECOVERY_S, "meets_target_20s": rec is not None and rec <= G4_TARGET_S}


# ---------------------------------------------------------------------------------------------------------------
# monitor: cloud and edge API every 0.5 s, shaper every 1 s


class Monitor(threading.Thread):
    def __init__(self, shaper: ShaperClient, interval: float = 0.5) -> None:
        super().__init__(daemon=True, name="monitor")
        self.sh, self.interval = shaper, interval
        self.samples: list[dict] = []
        self.shaper_samples: list[tuple[float, dict]] = []
        self.errors = Counter()
        self.stop_ev = threading.Event()

    def stop(self) -> None:
        self.stop_ev.set()

    def run(self) -> None:
        k = 0
        while not self.stop_ev.is_set():
            t = time.monotonic()
            smp: dict = {"t": t}
            try:
                smp["cloud"] = {it["name"]: [bool(it.get("ready")), inb(it)] for it in mh.api_paths(CLOUD_API)}
            except Exception:
                self.errors["cloud_paths"] += 1
            try:
                smp["pubs"] = {x["id"]: [x.get("path"), inb(x)] for x in ce.api_items(CLOUD_API, "/v3/rtspssessions/list")
                               if x.get("state") == "publish"}
            except Exception:
                self.errors["cloud_sessions"] += 1
            try:
                smp["edge"] = {it["name"]: [bool(it.get("ready")), inb(it)] for it in mh.api_paths(EDGE_API)}
            except Exception:
                self.errors["edge_paths (edge down between sub-cases)"] += 1
            self.samples.append(smp)
            if k % 2 == 0:
                try:
                    self.shaper_samples.append((time.monotonic(), self.sh.cmd("stats")))
                except Exception:
                    self.errors["shaper"] += 1
            k += 1
            self.stop_ev.wait(max(0.0, self.interval - (time.monotonic() - t)))

    # ---- queries
    def at(self, t: float, key: str = "cloud") -> dict | None:
        best = None
        for smp in self.samples:
            if smp["t"] > t:
                break
            if key in smp:
                best = smp
        return best

    def ready_at(self, path: str, t: float) -> bool:
        smp = self.at(t)
        return bool(smp and smp["cloud"].get(path, [False])[0])

    def first_ready(self, path: str, t0: float, t1: float) -> float | None:
        for smp in self.samples:
            if t0 <= smp["t"] <= t1 and smp.get("cloud", {}).get(path, [False])[0]:
                return smp["t"]
        return None

    def api_window(self, path: str, t0: float, t1: float) -> dict:
        ss = [x for x in self.samples if t0 <= x["t"] <= t1 and "cloud" in x]
        ready = [(x["t"], bool(x["cloud"].get(path, [False])[0])) for x in ss]
        drops = sum(1 for a, b in zip(ready, ready[1:]) if a[1] and not b[1])
        not_ready = longest = cur = 0.0
        for a, b in zip(ready, ready[1:]):
            if not a[1]:
                not_ready += b[0] - a[0]
                cur += b[0] - a[0]
                longest = max(longest, cur)
            else:
                cur = 0.0
        first_seen: dict[str, float] = {}
        last_val: dict[str, tuple[float, int]] = {}
        for x in self.samples:
            for sid, (p, b) in x.get("pubs", {}).items():
                if p == path:
                    first_seen.setdefault(sid, x["t"])
        start = self.at(t0, "pubs")
        at_start = {sid: (b or 0) for sid, (p, b) in (start or {}).get("pubs", {}).items() if p == path}
        for x in self.samples:
            if x["t"] > t1:
                break
            for sid, (p, b) in x.get("pubs", {}).items():
                if p == path and b is not None:
                    last_val[sid] = (x["t"], b)
        delivered = sum(max(0, b - at_start.get(sid, 0)) for sid, (t, b) in last_val.items() if t >= t0 or sid in at_start)
        new = sorted(t for sid, t in first_seen.items() if t0 < t <= t1)
        return {"samples": len(ss), "ready_fraction": r1(sum(r for _, r in ready) / len(ready), 3) if ready else None,
                "ready_drops": drops, "not_ready_s": r1(not_ready), "longest_not_ready_s": r1(longest),
                "new_publisher_sessions": len(new), "new_publisher_session_at_s": [r1(t - t0) for t in new][:20],
                "publisher_sessions_at_start": len(at_start), "delivered_media_bytes": delivered}

    def edge_offered(self, path: str, t0: float, t1: float) -> int | None:
        a, b = self.at(t0, "edge"), self.at(t1, "edge")
        va = (a or {}).get("edge", {}).get(path, [None, None])[1]
        vb = (b or {}).get("edge", {}).get(path, [None, None])[1]
        return vb - va if va is not None and vb is not None else None

    def shaper_at(self, t: float) -> dict | None:
        best = None
        for ts, st in self.shaper_samples:
            if ts > t:
                break
            best = st
        return best or (self.shaper_samples[0][1] if self.shaper_samples else None)

    def shaper_window(self, t0: float, t1: float, owner: str | None = None) -> dict:
        a, b = self.shaper_at(t0), self.shaper_at(t1)
        if not a or not b:
            return {}
        dt = b["t"] - a["t"]
        tot = {k: b["totals"][k] - a["totals"][k] for k in ("up_in", "up_out", "down_in", "down_out", "accepted", "upstream_connects")}
        out = {"dt_s": r1(dt), "total": tot, "up_out_kbps": r1(tot["up_out"] * 8 / 1000 / dt) if dt > 0 else None}
        if owner:
            oa, ob = a["by_owner"].get(owner, {}), b["by_owner"].get(owner, {})
            od = {k: ob.get(k, 0) - oa.get(k, 0) for k in ("accepted", "up_in", "up_out", "down_out")}
            out["owner"] = owner
            out["owner_delta"] = od
            out["owner_up_out_kbps"] = r1(od["up_out"] * 8 / 1000 / dt) if dt > 0 else None
        ws = [(ts, st["totals"]["up_out"]) for ts, st in self.shaper_samples if t0 <= ts <= t1]
        rates = []
        for i in range(len(ws)):
            for jj in range(i + 1, len(ws)):
                if ws[jj][0] - ws[i][0] >= 10.0:
                    rates.append((ws[jj][1] - ws[i][1]) / (ws[jj][0] - ws[i][0]))
                    break
        out["max_10s_up_out_Bps"] = r1(max(rates)) if rates else None
        out["min_10s_up_out_Bps"] = r1(min(rates)) if rates else None
        return out


# ---------------------------------------------------------------------------------------------------------------
# logs


LOG_RE = re.compile(r"^(\d{4}/\d\d/\d\d \d\d:\d\d:\d\d)(?:\.\d+)? (\w{3}) (.*)$")


def log_events(path) -> list[tuple[float, str, str]]:
    out = []
    for ln in ce.log_lines(path):
        m = LOG_RE.match(ln)
        if m:
            wall = time.mktime(time.strptime(m.group(1), "%Y/%m/%d %H:%M:%S")) + 0.5
            out.append((wall - ANCHOR["wall"] + ANCHOR["mono"], m.group(2), m.group(3)))
    return out


def norm(msg: str) -> str:
    msg = re.sub(r"127\.0\.0\.\d+:\d+", "ADDR", msg)
    msg = re.sub(r"\b[0-9a-f]{8}\b", "ID", msg)
    return re.sub(r"\d+", "N", msg)


def cloud_publisher_log(path: str, t0: float, t1: float) -> dict:
    ev = log_events(RUN / "cloud.log")
    sid_path: dict[str, str] = {}
    for _, _, msg in ev:
        m = re.search(r"\[session (\w+)\] is publishing to path '([^']+)'", msg)
        if m:
            sid_path[m.group(1)] = m.group(2)
    pub = destroyed = 0
    reasons = Counter()
    for t, _, msg in ev:
        if not (t0 - 0.5 <= t <= t1 + 0.5):
            continue
        m = re.search(r"\[session (\w+)\] is publishing to path '([^']+)'", msg)
        if m and m.group(2) == path:
            pub += 1
        m = re.search(r"\[RTSPS\] \[session (\w+)\] destroyed: (.*)$", msg)
        if m and sid_path.get(m.group(1)) == path:
            destroyed += 1
            reasons[norm(m.group(2))[:140]] += 1
    return {"publishing_lines": pub, "publisher_destroyed": destroyed, "destroy_reasons": dict(reasons.most_common(6))}


def edge_log(name: str, path: str | None, t0: float, t1: float) -> dict:
    ev = log_events(RUN / f"{name}.log")
    msgs = Counter()
    attempts = cmd_start = cmd_exit = 0
    for t, lvl, msg in ev:
        if not (t0 - 0.5 <= t <= t1 + 0.5):
            continue
        if path and f"[path {path}]" not in msg:
            continue
        if "forwarding to" in msg:
            attempts += 1
        if "runOnAvailable command started" in msg:
            cmd_start += 1
        if re.search(r"runOnAvailable command (exited|stopped|terminated)", msg):
            cmd_exit += 1
        if lvl in ("WAR", "ERR") or "runOnAvailable" in msg:
            msgs[f"{lvl} {norm(msg)}"[:160]] += 1
    return {"forward_connect_attempts": attempts, "pump_command_starts": cmd_start, "pump_command_exits": cmd_exit,
            "warn_error_lines": sum(v for k, v in msgs.items() if k[:3] in ("WAR", "ERR")), "top": dict(msgs.most_common(6))}


def child_output_summary(name: str) -> dict:
    """FFmpeg pump stderr/stdout lands in the edge MediaMTX process's own stdout/stderr logs (no timestamps)."""
    lines = []
    for suffix in ("out", "err"):
        p = RUN / f"{name}.{suffix}.log"
        if p.is_file():
            lines += [ln for ln in p.read_text(encoding="utf-8", errors="replace").splitlines() if ln.strip()]
    c = Counter(norm(ln)[:140] for ln in lines)
    return {"lines": len(lines), "top": dict(c.most_common(6))}


# ---------------------------------------------------------------------------------------------------------------
# stack


def path_cfg(kind: str, path: str, channel: str) -> dict:
    src = f"rtsp://{MOCK_USER}:{CRED['mock']}@{mh.MOCK_HOST}:{mh.MOCK_PORT}/Streaming/Channels/{channel}"
    dest = f"rtsps://{EDGE_USER}:{CRED['edge']}@{SHAPER_MEDIA[0]}:{SHAPER_MEDIA[1]}/{path}"
    if kind == "native":
        return ce.forward_path(src, dest, STATE["cert"]["sha256"])
    pump_src = f"rtsp://{PUMP_USER}:{CRED['pump']}@{ce.EDGE_RTSP[0]}:{ce.EDGE_RTSP[1]}/{path}"
    return {"source": src, "sourceOnDemand": False, "runOnAvailableRestart": True,
            "runOnAvailable": ce.ffmpeg_pump_command(RUN, pump_src, dest, extra_out=["-tls_verify", "0"])}


def start_edge(name: str, paths: dict) -> mh.Proc:
    users = [{"user": u, "pass": CRED[k], "ips": ["127.0.0.1"], "permissions": [{"action": "read"}]}
             for u, k in ((PUMP_USER, "pump"), (PROBE_USER, "probe"))]
    e = mh.start_mediamtx(name, ce.edge_config(log_file=RUN / f"{name}.log", paths=paths, log_level="info",
                                               udp_max_payload_size=EDGE_UDP_MAX_PAYLOAD, extra_users=users), RUN, wait_addr=ce.EDGE_RTSP)
    socks = mh.process_sockets(e.pid)
    STATE.setdefault("edge_listeners", {})[name] = socks["tcp_listen"]
    return e


def edge_reader(label: str, path: str) -> FrameReader:
    return FrameReader(label, ce.EDGE_RTSP[0], ce.EDGE_RTSP[1], path, PROBE_USER, CRED["probe"])


def cloud_reader(label: str, path: str) -> FrameReader:
    return FrameReader(label, ce.CLOUD_RTSP[0], ce.CLOUD_RTSP[1], path, READER_USER, CRED["reader"])


def stop_readers(rs: list[FrameReader]) -> None:
    for r in rs:
        r.stop()
    for r in rs:
        r.join(5)


def reader_summary(r: FrameReader) -> dict:
    return {"label": r.label, "path": r.path, "frames": len(r.frames), "play_sessions": len(r.sessions),
            "attempts": dict(r.attempts.most_common(6)), "rtp_seq_lost": r.rtp_lost, "packets": r.packets}


def save_raw(tag: str, readers: list[FrameReader]) -> None:
    raw = {"anchor": ANCHOR, "readers": {r.label: {"path": r.path, "frames": [[round(t, 4), h.hex()] for t, h in r.frames],
                                                   "sessions": r.sessions, "attempts": dict(r.attempts)} for r in readers}}
    (RUN / f"raw_frames_{tag}.json").write_text(json.dumps(raw), encoding="utf-8")


def wait_cloud_ready(paths: list[str], timeout: float) -> dict[str, float | None]:
    t0 = time.monotonic()
    got: dict[str, float | None] = {p: None for p in paths}
    while time.monotonic() - t0 < timeout and any(v is None for v in got.values()):
        try:
            items = {it["name"]: it for it in mh.api_paths(CLOUD_API)}
        except Exception:
            items = {}
        for p in paths:
            if got[p] is None and items.get(p, {}).get("ready"):
                got[p] = time.monotonic()
        time.sleep(0.25)
    return got


@pytest.fixture(scope="session", autouse=True)
def stack(request):
    global RUN
    cases = sorted({"A" if "case_a" in it.name else "B" for it in request.session.items if "case_" in it.name})
    STATE["cases"] = cases
    RUN = SPIKE / ("run-" + "".join(cases or ["none"]) + ("-smoke" if SMOKE else ""))
    if RUN.exists():
        shutil.rmtree(RUN)
    RUN.mkdir(parents=True)
    TLS.mkdir(parents=True, exist_ok=True)
    RESULTS.mkdir(parents=True, exist_ok=True)
    ANCHOR.update({"wall": time.time(), "mono": time.monotonic()})
    busy = mh.listeners_on_ports(PORTS)
    CRED.update({k: secrets.token_urlsafe(24) for k in ("mock", "edge", "reader", "pump", "probe")})
    SECRETS.write_text(json.dumps({k: v for k, v in CRED.items()}), encoding="utf-8")  # .local is git-ignored
    EV.doc["env"]["tools"] = {**mh.tool_versions(RUN), "openssl": ce.openssl_version(RUN), "psutil": psutil.__version__}
    EV.doc["env"]["ram_total_mb"] = round(psutil.virtual_memory().total / 1048576)
    common = {"ports_busy_before_start": busy, "scale": SCALE, "durations_s": {
        "A_baseline": A_BASELINE, "A_throttle": A_THROTTLE, "A_observe_after_restore": A_OBSERVE, "A_cut": A_CUT,
        "B_pre": B_PRE, "B_each": B_DUR}}
    for kind in ("main", "sub"):
        clip = mh.ensure_synthetic_clip(kind, RUN)
        common[f"clip_{kind}"] = {k: clip[k] for k in ("path", "sha256", "codec", "profile", "width", "height", "avg_frame_rate",
                                                       "has_b_frames", "bit_rate", "keyframe_intervals_frames")}
    STATE["common"] = common
    cert = ce.make_self_signed_cert(TLS, "cloud-rtsps", RUN)
    STATE["cert"] = cert
    hook = ce.AuthHookStub(allow=[{"user": EDGE_USER, "password": CRED["edge"], "actions": ["publish"], "path": r"cam.*"},
                                  {"user": READER_USER, "password": CRED["reader"], "actions": ["read"], "path": r".*"}],
                           log_path=RUN / "hook.log")
    STATE["hook"] = hook
    sh = ShaperClient(*SHAPER_CTL)
    STATE["sh"] = sh
    mon = None
    try:
        hook.start()
        mock = mh.start_mediamtx("mock", mh.mock_recorder_config(MOCK_USER, CRED["mock"], RUN / "mock.log"), RUN,
                                 wait_addr=(mh.MOCK_HOST, mh.MOCK_PORT))
        mock_ready = all(mh.wait_path_ready("http://" + mh.MOCK_API, p, 15) for p in mh.MOCK_PATHS)
        cloud = mh.start_mediamtx("cloud", ce.cloud_config(log_file=RUN / "cloud.log", key=cert["key"], crt=cert["crt"],
                                                           hook_url=HOOK_URL, log_level="info"), RUN, wait_addr=ce.CLOUD_RTSPS)
        shaper = mh.Proc("shaper", [sys.executable, SHAPER_PY, "--listen", f"{SHAPER_MEDIA[0]}:{SHAPER_MEDIA[1]}",
                                    "--target", f"{ce.CLOUD_RTSPS[0]}:{ce.CLOUD_RTSPS[1]}", "--control", f"{SHAPER_CTL[0]}:{SHAPER_CTL[1]}"], RUN)
        shaper_up = mh.wait_tcp(*SHAPER_CTL, 15, proc=shaper) and mh.wait_tcp(*SHAPER_MEDIA, 5, proc=shaper)
        STATE.update({"mock": mock, "cloud": cloud, "shaper": shaper})
        t_a = time.monotonic()
        ping = sh.cmd("ping")
        t_b = time.monotonic()
        clock_off = ping["t"] - (t_a + t_b) / 2
        socks = {n: mh.process_sockets(p.pid) for n, p in (("mock", mock), ("cloud", cloud), ("shaper", shaper))}
        hook_listen = mh.listeners_on_ports([ce.HOOK_ADDR[1]])
        common["startup"] = {"sockets": socks, "hook_listener": hook_listen, "mock_paths_ready": mock_ready,
                             "shaper_clock_offset_ms": r1(clock_off * 1000, 2), "shaper_ping_rtt_ms": r1((t_b - t_a) * 1000, 2),
                             "shaper_config": ping.get("config")}
        want = {"cloud": {"127.0.0.1:8322", "127.0.0.1:8554", "127.0.0.1:9997", "127.0.0.1:9998"},
                "mock": {"127.0.0.1:29997", "127.0.0.77:10554"}, "shaper": {"127.0.0.1:18322", "127.0.0.1:18900"}}
        ok = (all(set(socks[n]["tcp_listen"]) == want[n] and socks[n]["udp"] == [] for n in want) and bool(shaper_up)
              and hook_listen == [f"tcp 127.0.0.1:8020 pid={os.getpid()}"] and mock_ready)
        for c in cases:
            proof(c, "stack on allowed loopback ports only: cloud 8554+8322+9997+9998, mock 127.0.0.77:10554+29997, hook 8020, "
                     "shaper 18322 (media) + 18900 (control), no UDP socket in any of them", ok,
                  {"sockets": socks, "hook": hook_listen, "mock_paths_ready": mock_ready})
        mon = Monitor(sh)
        mon.start()
        STATE["mon"] = mon
        yield
    finally:
        finish(mon)


def finish(mon: Monitor | None) -> None:
    sh: ShaperClient = STATE["sh"]
    stop_readers(list(READERS))
    if mon is not None:
        mon.stop()
        mon.join(5)
    conns = None
    try:
        conns = sh.cmd("conns")
        sh.cmd("quit")
        time.sleep(0.5)
    except Exception:
        pass
    hook = STATE["hook"]
    hook.stop()
    left = mh.stop_all()
    time.sleep(1.0)
    procs = mh.tool_processes()
    shaper_left = []
    for p in psutil.process_iter(["pid", "name", "cmdline"]):
        try:
            if "tcp_shaper.py" in " ".join(p.info["cmdline"] or []):
                shaper_left.append(p.info["pid"])
        except psutil.Error:
            pass
    ports = mh.listeners_on_ports(PORTS)
    common = STATE.get("common", {})
    common["cleanup"] = {"stopped_at_teardown": left, "tool_processes_left": procs, "shaper_processes_left": shaper_left,
                         "listeners_left": ports, "hook_stopped": not hook.running, "clean": not procs and not ports and not shaper_left}
    if mon is not None:
        common["monitor"] = {"api_samples": len(mon.samples), "shaper_samples": len(mon.shaper_samples), "errors": dict(mon.errors)}
        (RUN / "raw_monitor.json").write_text(json.dumps({"anchor": ANCHOR, "samples": mon.samples,
                                                          "shaper": mon.shaper_samples}, default=str), encoding="utf-8")
    if conns:
        (RUN / "raw_shaper_conns.json").write_text(json.dumps(conns), encoding="utf-8")
        rows = conns.get("conns", [])
        common["shaper_connections"] = {"accepted": len(rows), "by_owner": dict(Counter(r.get("owner") or "unknown" for r in rows)),
                                        "close_reasons": dict(Counter(re.sub(r"\d+", "N", str(r.get("reason"))) for r in rows).most_common(8)),
                                        "held_during_blackhole": sum(1 for r in rows if (r.get("held_s") or 0) > 0)}
    hook.dump(RUN / "hook_requests.json")
    common["hook_requests_total"] = len(hook.records)
    common["edge_listeners"] = STATE.get("edge_listeners", {})
    write_results(common)


# ---------------------------------------------------------------------------------------------------------------
# evidence merge


def write_results(common: dict) -> None:
    cases = STATE.get("cases", [])
    for c in cases:
        res = {"case": c, "commit": EV.doc["commit"], "started": EV.doc["started"], "ended": utc(), "run_dir": str(RUN.relative_to(ROOT)),
               "scale": SCALE, "proofs": [p for p in EV.doc["proofs"] if p.get("case") == c], "measurements": MEAS[c], "common": common}
        (RESULTS / f"case_{c}.json").write_bytes(json.dumps(sj(res), indent=1).encode("utf-8"))
    stored = {}
    for c in ("A", "B"):
        f = RESULTS / f"case_{c}.json"
        if f.is_file():
            stored[c] = json.loads(f.read_text(encoding="utf-8"))
    EV.doc["proofs"] = [p for c in stored for p in stored[c]["proofs"]]
    EV.doc["started"] = min([stored[c]["started"] for c in stored] or [EV.doc["started"]])
    EV.doc["measurements"] = {
        "runs": {c: {k: stored[c].get(k) for k in ("started", "ended", "commit", "run_dir", "scale")} for c in stored},
        "case_A_throttle_cut": stored.get("A", {}).get("measurements"), "case_B_rtt250": stored.get("B", {}).get("measurements"),
        "common_by_run": {c: stored[c].get("common") for c in stored}}
    missing = [c for c in ("A", "B") if c not in stored]
    EV.doc["adr"] = "docs/adr/0005-edge-pump.md"
    EV.doc["notes"] = notes_text(missing)
    doc = sj(EV.doc)
    EV.doc.clear()
    EV.doc.update(doc)
    verdict = verdict_text(stored, missing)
    if SMOKE:
        all_pass = bool(EV.doc["proofs"]) and all(p["pass"] for p in EV.doc["proofs"])
        EV.doc["status"] = cap("PASS-SIMULATED" if all_pass else "FAIL", level="L1", simulated=EV.doc["simulated"])
        EV.doc["verdict"], EV.doc["ended"] = "SMOKE RUN (scaled durations; not evidence): " + verdict, utc()
        out = SPIKE / "P0-6-smoke.json"
        out.write_bytes(json.dumps(EV.doc, indent=2).encode("utf-8"))
    else:
        out = EV.write("PASS-SIMULATED" if not missing else "PARTIAL", verdict)
    print(f"evidence -> {out}")


def notes_text(missing: list[str]) -> str:
    return ("Shaper: tests/spikes/tcp_shaper.py, one asyncio process (Proactor loop, timeBeginPeriod(1) for 1 ms timers) on "
            "127.0.0.1:18322 relaying TCP to the cloud RTSPS listener 127.0.0.1:8322 without decrypting (TLS end to end, so the "
            "native forward's destFingerprint pins the real cloud certificate through it). Uplink limit = one token bucket "
            "(16 KiB burst, 1460-byte pieces) shared by every connection; the shaper reads from the edge only as fast as the "
            "bucket allows, so throttling acts through TCP flow control and socket-buffer queueing, never through packet loss "
            "(a real uplink also drops). Delay and jitter: each piece is released at max(departure + delay + U(-jitter, +jitter), "
            "previous release), so bytes stay in order. Link cut = blackhole: nothing moves either way and nothing is closed; "
            "new connections are accepted by the kernel but held until the restore; a side that closed meanwhile is closed on "
            "the other side when read after the restore (like a reset). Each client connection is attributed to its owning "
            "process with psutil (mediamtx.exe = native forward, ffmpeg.exe = pump). End-to-end delay = cloud reader arrival "
            "minus edge reader arrival of the same access unit (blake2b of its slice NAL units), both read by Python RTSP/TCP "
            "clients in the test process; it is modulo the 30 s clip loop and includes up to a few ms of reader scheduling. "
            "'Live' = intact frame with delay <= 2 s; recovery_s = first moment after the restore from which 5 s of cloud frames "
            "are >= 40 frames, >= 95 % live and gap-free (> 1 s); the reader reconnects every 0.5 s while the path is down, so "
            "recovery includes up to ~0.6 s of reader reconnect time. Teardowns are counted three ways: new cloud publisher "
            "sessions (API, 0.5 s polls) and cloud path ready->not-ready drops, cloud log 'destroyed' lines, and shaper client "
            "connections per owner. The native forward still offers UDP before TCP on every connection and binds UDP on all "
            "interfaces (P0-3a finding; not re-measured here). Credentials are random per run, kept in git-ignored "
            ".local\\spikes\\P0-6 and scrubbed from this file; MediaMTX ran at logLevel info. "
            + (f"Case(s) {', '.join(missing)} not run yet, so the status is PARTIAL." if missing else "Cases A and B ran as separate heavy runs."))


def verdict_text(stored: dict, missing: list[str]) -> str:
    failed = [p["name"] for p in EV.doc["proofs"] if not p["pass"]]
    parts = []
    a = stored.get("A", {}).get("measurements", {})
    for kind in ("native", "ffmpeg"):
        k = a.get(kind) or {}
        sm = k.get("summary") or {}
        if sm:
            parts.append(f"{PUMP_NAME[kind]}: under 0.7x {sm.get('throttle_new_publisher_sessions_per_min')} new publisher sessions/min, "
                         f"{sm.get('throttle_ready_drops_per_min')} ready drops/min, {sm.get('throttle_intact_frames_pct')} % intact frames, "
                         f"e2e p95 {sm.get('throttle_e2e_p95_ms')} ms; recovery after lift {sm.get('recovery_after_lift_s')} s, "
                         f"after 30 s cut {sm.get('recovery_after_cut_s')} s")
    b = stored.get("B", {}).get("measurements", {})
    for n in ("1", "4"):
        sub = (b.get(f"rtt250_{n}") or {}).get("summary_by_pump") or {}
        for kind in ("native", "ffmpeg"):
            x = sub.get(kind)
            if x:
                parts.append(f"rtt250 {n} sub-stream(s) {PUMP_NAME[kind]}: {x.get('teardowns_per_min')} teardowns/min, "
                             f"{x.get('gaps_over_2s')} cloud gaps > 2 s, e2e p50/p95 {x.get('e2e_p50_ms')}/{x.get('e2e_p95_ms')} ms")
    head = ("All recorded proofs passed. " if EV.doc["proofs"] and not failed else
            ("Failed proofs: " + "; ".join(failed) + ". ") if failed else "No proofs. ")
    tail = f" Case(s) {', '.join(missing)} not run yet." if missing else ""
    return head + " | ".join(parts) + tail


# ---------------------------------------------------------------------------------------------------------------
# case A: 0.7 x throttle, lift, 30 s cut


def run_case_a(kind: str) -> dict:
    sh: ShaperClient = STATE["sh"]
    mon: Monitor = STATE["mon"]
    path = f"camA-{kind}"
    ename = f"edge-A-{kind}"
    sh.cmd("set", rate_up=None, rate_down=None, delay_up=0, delay_down=0, jitter_up=0, jitter_down=0, blackhole=False, burst=BURST)
    out: dict = {"pump": PUMP_NAME[kind], "path": path, "stream": "Streaming/Channels/101 (main 640x360, 10 fps, GOP 20)"}
    t_start = time.monotonic()
    edge = start_edge(ename, {path: path_cfg(kind, path, "101")})
    ref = edge_reader(f"A-{kind}-edge", path)
    cr = cloud_reader(f"A-{kind}-cloud", path)
    ref.start()
    cr.start()
    readers = [ref, cr]
    marks: dict[str, float] = {"edge_start": t_start}
    try:
        got = wait_cloud_ready([path], A_READY_TIMEOUT)
        t_ready = got[path]
        out["cloud_ready_after_edge_start_s"] = r1(t_ready - t_start, 2) if t_ready else None
        if not t_ready:
            proof("A", f"{PUMP_NAME[kind]}: baseline through the unshaped shaper", False, {"cloud_ready": None,
                  "edge_log": edge_log(ename, path, t_start, time.monotonic())})
            return out
        time.sleep(A_SETTLE)
        sh.cmd("hist", reset=True)
        marks["baseline"] = time.monotonic()
        time.sleep(A_BASELINE)
        marks["throttle"] = time.monotonic()
        base_sh = mon.shaper_window(marks["baseline"], marks["throttle"] - 0.01, OWNER[kind])
        w_bps = (base_sh.get("total", {}).get("up_out", 0) / base_sh["dt_s"]) if base_sh.get("dt_s") else 0
        limit = THROTTLE_FACTOR * w_bps
        marks["throttle"] = time.monotonic()
        sh.cmd("set", rate_up=limit)
        out["wire_bitrate_W_kbps"] = r1(w_bps * 8 / 1000)
        out["throttle_limit_kbps"] = r1(limit * 8 / 1000)
        out["throttle_limit_Bps"] = r1(limit)
        time.sleep(A_THROTTLE)
        marks["lift"] = time.monotonic()  # marks are taken just before each command: the shaper acts within ~1 ms
        sh.cmd("set", rate_up=None)
        time.sleep(A_OBSERVE)
        marks["cut"] = time.monotonic()
        sh.cmd("set", blackhole=True)
        time.sleep(A_CUT)
        marks["restore"] = time.monotonic()
        sh.cmd("set", blackhole=False)
        time.sleep(A_OBSERVE)
        marks["end"] = time.monotonic()
        out["shaper_delay_hist"] = sh.cmd("hist", reset=True)
    finally:
        stop_readers(readers)
        edge.stop()
        _ = mh._PROCS.remove(edge) if edge in mh._PROCS else None
    idx = ref_index(ref)
    td = seq_delays(list(cr.frames), idx)
    phases = {"baseline": ("baseline", "throttle"), "throttle": ("throttle", "lift"), "after_lift": ("lift", "cut"),
              "cut": ("cut", "restore"), "after_restore": ("restore", "end")}
    out["phase_marks_s"] = {k: r1(v - t_start, 2) for k, v in marks.items()}
    ph_out = {}
    for name, (a, b) in phases.items():
        t0, t1 = marks[a], marks[b]
        api = mon.api_window(path, t0, t1)
        offered = mon.edge_offered(path, t0, t1)
        ph_out[name] = {"window_s": r1(t1 - t0), "api": api, "edge_offered_media_bytes": offered,
                        "delivered_over_offered_pct": r1(100 * api["delivered_media_bytes"] / offered, 1) if offered else None,
                        "shaper": mon.shaper_window(t0, t1, OWNER[kind]), "cloud_frames": frame_window(td, t0, t1),
                        "edge_frames": {"frames": sum(1 for t, _ in ref.frames if t0 <= t <= t1)},
                        "cloud_log": cloud_publisher_log(path, t0, t1), "edge_log": edge_log(ename, path, t0, t1)}
        ef = ph_out[name]["edge_frames"]["frames"]
        ph_out[name]["cloud_intact_over_edge_frames_pct"] = r1(100 * ph_out[name]["cloud_frames"]["intact_matched"] / ef, 1) if ef else None
    out["phases"] = ph_out
    out["recovery_after_lift"] = recovery(td, marks["lift"], marks["cut"])
    out["recovery_after_cut"] = recovery(td, marks["restore"], marks["end"])
    tl = [d for t, d in td if marks["lift"] - 3.0 <= t < marks["lift"] and d is not None]
    out["e2e_delay_s_last_3s_of_throttle"] = r1(max(tl), 2) if tl else None
    for key, tr, te in (("recovery_after_lift", marks["lift"], marks["cut"]), ("recovery_after_cut", marks["restore"], marks["end"])):
        fr = mon.first_ready(path, tr, te)
        out[key]["api_ready_after_s"] = r1(fr - tr, 2) if fr else None
        out[key]["api_ready_at_restore"] = mon.ready_at(path, tr)
    out["readers"] = {"edge": reader_summary(ref), "cloud": reader_summary(cr)}
    out["pump_output"] = child_output_summary(ename) if kind == "ffmpeg" else None
    save_raw(f"A-{kind}", readers)
    th = ph_out["throttle"]
    mins = th["window_s"] / 60
    out["summary"] = {
        "wire_bitrate_W_kbps": out["wire_bitrate_W_kbps"], "throttle_limit_kbps": out["throttle_limit_kbps"],
        "throttle_new_publisher_sessions_per_min": r1(th["api"]["new_publisher_sessions"] / mins, 2),
        "throttle_ready_drops_per_min": r1(th["api"]["ready_drops"] / mins, 2),
        "throttle_cloud_log_destroyed_per_min": r1(th["cloud_log"]["publisher_destroyed"] / mins, 2),
        "throttle_shaper_client_connections_per_min": r1(th["shaper"].get("owner_delta", {}).get("accepted", 0) / mins, 2),
        "throttle_not_ready_s": th["api"]["not_ready_s"], "throttle_delivered_over_offered_pct": th["delivered_over_offered_pct"],
        "throttle_intact_frames_pct": th["cloud_intact_over_edge_frames_pct"], "throttle_e2e_p95_ms": th["cloud_frames"]["e2e_delay_ms"]["p95"],
        "throttle_e2e_max_ms": th["cloud_frames"]["e2e_delay_ms"]["max"], "throttle_gaps_over_2s": th["cloud_frames"]["gaps_over_2s"],
        "recovery_after_lift_s": out["recovery_after_lift"]["recovery_s"], "recovery_after_cut_s": out["recovery_after_cut"]["recovery_s"],
        "cut_new_publisher_sessions": ph_out["after_restore"]["api"]["new_publisher_sessions"]}
    # proofs: baseline and throttle enforcement (the comparison and G4 proofs are in the verdict test)
    bl = ph_out["baseline"]
    ok_b = (bl["api"]["ready_fraction"] == 1.0 and (bl["cloud_intact_over_edge_frames_pct"] or 0) >= 95
            and (bl["cloud_frames"]["e2e_delay_ms"]["p95"] or 1e9) <= 1000 and w_bps > 0)
    proof("A", f"{PUMP_NAME[kind]}: baseline through the unshaped shaper: cloud path ready, >= 95 % of the edge frames arrive "
               "intact, end-to-end delay p95 <= 1 s, wire bitrate W measured", ok_b,
          {"ready_after_edge_start_s": out["cloud_ready_after_edge_start_s"], "W_kbps": out["wire_bitrate_W_kbps"],
           "intact_pct": bl["cloud_intact_over_edge_frames_pct"], "e2e_ms": bl["cloud_frames"]["e2e_delay_ms"],
           "media_kbps_cloud": r1(bl["api"]["delivered_media_bytes"] * 8 / 1000 / bl["window_s"])})
    mx = th["shaper"].get("max_10s_up_out_Bps")
    ok_t = mx is not None and limit > 0 and mx <= 1.05 * limit + BURST / 10
    proof("A", f"{PUMP_NAME[kind]}: shaper enforces the 0.7 x W throttle for {th['window_s']} s (no 10 s window above the limit "
               "+ 5 % + burst/10)", ok_t,
          {"limit_Bps": r1(limit), "max_10s_Bps": mx, "min_10s_Bps": th["shaper"].get("min_10s_up_out_Bps"),
           "mean_kbps": th["shaper"].get("up_out_kbps"), "limit_kbps": out["throttle_limit_kbps"]})
    out["proofs_ok"] = ok_b and ok_t
    return out


def test_case_a_1_native_forward():
    MEAS["A"]["native"] = out = run_case_a("native")
    assert out.get("proofs_ok"), "see the case A native-forward proofs"


def test_case_a_2_ffmpeg_pump():
    MEAS["A"]["ffmpeg"] = out = run_case_a("ffmpeg")
    assert out.get("proofs_ok"), "see the case A FFmpeg-pump proofs"


def test_case_a_3_verdict():
    a = MEAS["A"]
    rec = {}
    for kind in ("native", "ffmpeg"):
        sm = (a.get(kind) or {}).get("summary") or {}
        rec[kind] = {"lift_s": sm.get("recovery_after_lift_s"), "cut_s": sm.get("recovery_after_cut_s")}
        rec[kind]["meets_g4"] = all(v is not None and v <= G4_RECOVERY_S for v in (rec[kind]["lift_s"], rec[kind]["cut_s"]))
        rec[kind]["meets_target_20s"] = all(v is not None and v <= G4_TARGET_S for v in (rec[kind]["lift_s"], rec[kind]["cut_s"]))
    cov = {k: ((a.get(k) or {}).get("phases") or {}).get("throttle", {}) for k in ("native", "ffmpeg")}
    ok_rec = all(c.get("window_s", 0) >= 0.95 * A_THROTTLE and c.get("api", {}).get("samples", 0) >= 0.8 * A_THROTTLE * 2
                 and c.get("cloud_frames") is not None for c in cov.values())
    proof("A", "teardowns/reconnects per minute under 0.7 x W recorded for both pumps (new cloud publisher sessions, ready drops, "
               "cloud log destroys, shaper client connections) with bytes and frames delivered vs offered", ok_rec,
          {k: (a.get(k) or {}).get("summary") for k in ("native", "ffmpeg")})
    edges = STATE.get("edge_listeners", {})
    ok_l = bool(edges) and all(set(v) == {"127.0.0.1:18554", "127.0.0.1:19997", "127.0.0.1:19998"} for v in edges.values())
    proof("A", "every edge MediaMTX listened only on 127.0.0.1:18554, 19997 and 19998 (TCP)", ok_l, edges)
    meets = [k for k in rec if rec[k]["meets_g4"]]
    MEAS["A"]["g4_recovery"] = {"criterion": f"live again <= {G4_RECOVERY_S} s after the restore (target {G4_TARGET_S} s)", "by_pump": rec,
                                "pumps_meeting": meets}
    ok_g4 = proof("A", f"G4 recovery criterion: at least one pump is live again <= {G4_RECOVERY_S:.0f} s after both the throttle lift "
                       f"and the {A_CUT:.0f} s link cut", bool(meets), rec)
    assert ok_rec and ok_l and ok_g4


# ---------------------------------------------------------------------------------------------------------------
# case B: rtt250


def test_case_b_1_bitrate_unshaped():
    sh: ShaperClient = STATE["sh"]
    mon: Monitor = STATE["mon"]
    sh.cmd("set", rate_up=None, rate_down=None, delay_up=0, delay_down=0, jitter_up=0, jitter_down=0, blackhole=False, burst=BURST)
    paths = {"camB0-native-1": ("native", "102"), "camB0-pump-1": ("ffmpeg", "102")}
    t0 = time.monotonic()
    edge = start_edge("edge-B0", {p: path_cfg(k, p, ch) for p, (k, ch) in paths.items()})
    ref = edge_reader("B0-edge", "camB0-native-1")
    crs = {p: cloud_reader(f"B0-cloud-{p}", p) for p in paths}
    rs = [ref, *crs.values()]
    for r in rs:
        r.start()
    try:
        got = wait_cloud_ready(list(paths), A_READY_TIMEOUT)
        time.sleep(A_SETTLE)
        ta = time.monotonic()
        time.sleep(B_PRE)
        tb = time.monotonic()
    finally:
        stop_readers(rs)
        edge.stop()
        _ = mh._PROCS.remove(edge) if edge in mh._PROCS else None
    idx = ref_index(ref)
    win = mon.shaper_window(ta, tb)
    owners = {k: mon.shaper_window(ta, tb, OWNER[k]) for k in ("native", "ffmpeg")}
    dt = win.get("dt_s") or 1
    w = {k: owners[k].get("owner_delta", {}).get("up_out", 0) / dt for k in owners}
    attributed = all(v > 0 for v in w.values())
    if not attributed:  # attribution failed: split the total equally
        w = {k: win.get("total", {}).get("up_out", 0) / dt / 2 for k in w}
    per_path = {}
    for p in paths:
        api = mon.api_window(p, ta, tb)
        per_path[p] = {"ready_after_edge_start_s": r1(got[p] - t0, 2) if got[p] else None,
                       "media_kbps_cloud": r1(api["delivered_media_bytes"] * 8 / 1000 / (tb - ta)),
                       "cloud_frames": frame_window(seq_delays(list(crs[p].frames), idx), ta, tb)}
    MEAS["B"]["pre_unshaped"] = {"window_s": r1(tb - ta), "wire_kbps_by_pump": {k: r1(v * 8 / 1000) for k, v in w.items()},
                                 "wire_attributed_by_owner": attributed, "shaper": win, "per_path": per_path,
                                 "readers": [reader_summary(r) for r in rs]}
    STATE["w_sub"] = w
    ok = attributed and all(v["ready_after_edge_start_s"] is not None for v in per_path.values()) and all(
        (v["cloud_frames"]["intact_pct"] or 0) >= 95 for v in per_path.values())
    assert proof("B", "unshaped pre-phase: one sub-stream per pump reaches the cloud intact (>= 95 % matched frames) and each pump's wire "
                      "bitrate is measured from its own shaper connections", ok,
          {"wire_kbps": MEAS["B"]["pre_unshaped"]["wire_kbps_by_pump"],
           "per_path": {p: {"ready_s": v["ready_after_edge_start_s"], "media_kbps": v["media_kbps_cloud"],
                            "intact_pct": v["cloud_frames"]["intact_pct"], "e2e_ms": v["cloud_frames"]["e2e_delay_ms"]} for p, v in per_path.items()}})


def run_rtt250(n: int) -> dict:
    sh: ShaperClient = STATE["sh"]
    mon: Monitor = STATE["mon"]
    w = STATE.get("w_sub") or {"native": 22000.0, "ffmpeg": 22000.0}
    total_wire = n * (w["native"] + w["ffmpeg"])
    limit = RTT250["uplink_factor"] * total_wire
    sh.cmd("set", rate_up=limit, rate_down=None, delay_up=RTT250["delay_s"], delay_down=RTT250["delay_s"],
           jitter_up=RTT250["jitter_s"], jitter_down=RTT250["jitter_s"], blackhole=False, burst=BURST)
    sh.cmd("hist", reset=True)
    kinds = {f"camB{n}-native-{i}": "native" for i in range(1, n + 1)}
    kinds.update({f"camB{n}-pump-{i}": "ffmpeg" for i in range(1, n + 1)})
    ename = f"edge-B{n}"
    out: dict = {"streams_per_pump": n, "streams_on_link": 2 * n, "uplink_limit_kbps": r1(limit * 8 / 1000),
                 "total_wire_kbps_estimate": r1(total_wire * 8 / 1000), "profile": RTT250}
    t_start = time.monotonic()
    edge = start_edge(ename, {p: path_cfg(k, p, "102") for p, k in kinds.items()})
    refs = {"native": edge_reader(f"B{n}-edge-native", f"camB{n}-native-1"), "ffmpeg": edge_reader(f"B{n}-edge-pump", f"camB{n}-pump-1")}
    crs = {p: cloud_reader(f"B{n}-cloud-{p}", p) for p in kinds}
    rs = [*refs.values(), *crs.values()]
    for r in rs:
        r.start()
    try:
        got = wait_cloud_ready(list(kinds), B_READY_TIMEOUT)
        t0 = time.monotonic()
        time.sleep(B_DUR)
        t1 = time.monotonic()
        out["shaper_delay_hist"] = sh.cmd("hist", reset=True)
    finally:
        stop_readers(rs)
        edge.stop()
        _ = mh._PROCS.remove(edge) if edge in mh._PROCS else None
        sh.cmd("set", rate_up=None, delay_up=0, delay_down=0, jitter_up=0, jitter_down=0)
    idx = ref_index(refs["native"])
    tds = {p: seq_delays(list(crs[p].frames), idx) for p in kinds}
    out["observe_window_s"] = r1(t1 - t0)
    out["ready_after_edge_start_s"] = {p: (r1(got[p] - t_start, 2) if got[p] else None) for p in kinds}
    per_path = {}
    for p, k in kinds.items():
        api = mon.api_window(p, t0, t1)
        fw = frame_window(tds[p], t0, t1)
        st = recovery(tds[p], got[p], t1) if got[p] else None  # from cloud ready: first-frame staleness and time to live
        per_path[p] = {"pump": k, "api": api, "cloud_frames": fw, "cloud_frames_steady_after_10s": frame_window(tds[p], t0 + 10.0, t1),
                       "startup_after_ready": {kk: st[kk] for kk in ("recovery_s", "first_live_frame_s", "stale_frames_after",
                                                                     "max_delay_after_s")} if st else None,
                       "edge_offered_media_bytes": mon.edge_offered(p, t0, t1),
                       "cloud_log": cloud_publisher_log(p, t0, t1), "edge_log": edge_log(ename, p, t0, t1),
                       "reader": reader_summary(crs[p])}
    # reference cross-check: the two edge references see each frame at about the same time
    xs = [d for t, d in seq_delays(list(refs["ffmpeg"].frames), idx) if t0 <= t <= t1 and d is not None]
    out["reference_cross_check_ms"] = {"n": len(xs), "p50": r1(1000 * pct(xs, 0.5), 2) if xs else None,
                                       "p95": r1(1000 * pct(xs, 0.95), 2) if xs else None}
    mins = (t1 - t0) / 60
    summ = {}
    for k in ("native", "ffmpeg"):
        ps = [v for v in per_path.values() if v["pump"] == k]
        delays = []
        for p, v in per_path.items():
            if v["pump"] == k:
                delays += [d for t, d in tds[p] if t0 <= t <= t1 and d is not None]
        steady = []
        for p, v in per_path.items():
            if v["pump"] == k:
                steady += [d for t, d in tds[p] if t0 + 10.0 <= t <= t1 and d is not None]
        new = sum(v["api"]["new_publisher_sessions"] for v in ps)
        drops = sum(v["api"]["ready_drops"] for v in ps)
        summ[k] = {"paths": len(ps), "teardowns_per_min": r1(max(new, drops) / mins, 3),
                   "new_publisher_sessions": new, "ready_drops": drops,
                   "cloud_log_destroyed": sum(v["cloud_log"]["publisher_destroyed"] for v in ps),
                   "gaps_over_2s": sum(v["cloud_frames"]["gaps_over_2s"] for v in ps),
                   "max_gap_s": max((v["cloud_frames"]["max_gap_s"] or 0) for v in ps) if ps else None,
                   "intact_pct_min": min((v["cloud_frames"]["intact_pct"] or 0) for v in ps) if ps else None,
                   "fps_min": min((v["cloud_frames"]["fps"] or 0) for v in ps) if ps else None,
                   "e2e_p50_ms": r1(1000 * pct(delays, 0.5)) if delays else None, "e2e_p95_ms": r1(1000 * pct(delays, 0.95)) if delays else None,
                   "e2e_max_ms": r1(1000 * max(delays)) if delays else None,
                   "e2e_steady_p50_ms": r1(1000 * pct(steady, 0.5)) if steady else None,
                   "e2e_steady_p95_ms": r1(1000 * pct(steady, 0.95)) if steady else None,
                   "e2e_steady_max_ms": r1(1000 * max(steady)) if steady else None,
                   "startup_stale_frames": sum(((v["startup_after_ready"] or {}).get("stale_frames_after") or 0) for v in ps),
                   "startup_first_frame_delay_max_s": max([((v["startup_after_ready"] or {}).get("max_delay_after_s") or 0) for v in ps] or [0]),
                   "startup_live_after_ready_s_max": max([((v["startup_after_ready"] or {}).get("recovery_s") or 0) for v in ps] or [0]),
                   "ready_after_edge_start_s_max": (None if any(out["ready_after_edge_start_s"][p] is None for p, kk in kinds.items() if kk == k)
                                                    else max(out["ready_after_edge_start_s"][p] for p, kk in kinds.items() if kk == k)),
                   "shaper": mon.shaper_window(t0, t1, OWNER[k])}
    out["summary_by_pump"] = summ
    out["shaper_total"] = mon.shaper_window(t0, t1)
    out["per_path"] = per_path
    out["readers_edge"] = {k: reader_summary(r) for k, r in refs.items()}
    out["pump_output"] = child_output_summary(ename)
    save_raw(f"B{n}", rs)
    return out


def rtt250_proof(n: int, out: dict) -> bool:
    pp = out.get("per_path", {})
    ok = (bool(pp) and len(pp) == 2 * n and out.get("observe_window_s", 0) >= 0.98 * B_DUR
          and all(v["api"]["samples"] >= 0.8 * B_DUR * 2 for v in pp.values())
          and all(v["reader"]["frames"] > 0 for v in pp.values())
          and all(out["ready_after_edge_start_s"].get(p) is not None for p in pp))
    return proof("B", f"rtt250 with {n} sub-stream(s) per pump ({2 * n} streams on the link, uplink {out.get('uplink_limit_kbps')} kb/s) for "
               f"{out.get('observe_window_s')} s: every cloud path became ready and teardowns/min, cloud continuity (gaps > 2 s) and "
               "end-to-end delay were recorded for both pumps", ok,
          {"summary_by_pump": {k: {kk: vv for kk, vv in v.items() if kk != "shaper"} for k, v in out.get("summary_by_pump", {}).items()},
           "ready_after_edge_start_s": out.get("ready_after_edge_start_s")})


def test_case_b_2_rtt250_one_substream():
    MEAS["B"]["rtt250_1"] = out = run_rtt250(1)
    assert rtt250_proof(1, out)


def test_case_b_3_rtt250_four_substreams():
    MEAS["B"]["rtt250_4"] = out = run_rtt250(4)
    assert rtt250_proof(4, out)


def test_case_b_4_verdict():
    res = {}
    ok = True
    for n in (1, 4):
        o = MEAS["B"].get(f"rtt250_{n}") or {}
        h = (o.get("shaper_delay_hist") or {}).get("applied") or {}
        tot = o.get("shaper_total") or {}
        lim = (o.get("uplink_limit_kbps") or 0) * 1000 / 8
        mx = tot.get("max_10s_up_out_Bps")
        res[n] = {"applied_up": h.get("up"), "applied_down": h.get("down"), "limit_Bps": r1(lim), "max_10s_up_Bps": mx}
        for d, n_min in (("up", 100), ("down", 50)):  # down carries only RTSP answers and RTCP reports
            x = h.get(d) or {}
            ok = ok and x.get("n", 0) >= n_min and abs((x.get("p50_ms") or 0) - 125) <= 10 and (x.get("p05_ms") or 0) >= 100 \
                and (x.get("p95_ms") or 1e9) <= 155
        ok = ok and mx is not None and lim > 0 and mx <= 1.05 * lim + BURST / 10
    ok_p = proof("B", "rtt250 profile realised by the shaper in both sub-cases: applied one-way delay p50 = 125 +- 10 ms and p5..p95 "
                      "within 100..155 ms (20 ms jitter + event-loop scheduling) in each direction; uplink never above 2 x the measured "
                      "wire bitrate (+5 % + burst/10 per 10 s)",
                 ok, res)
    edges = STATE.get("edge_listeners", {})
    ok_l = bool(edges) and all(set(v) == {"127.0.0.1:18554", "127.0.0.1:19997", "127.0.0.1:19998"} for v in edges.values())
    ok_l = proof("B", "every edge MediaMTX listened only on 127.0.0.1:18554, 19997 and 19998 (TCP)", ok_l, edges)
    assert ok_p and ok_l
