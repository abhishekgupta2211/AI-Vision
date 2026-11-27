"""Helpers for spike P0-8 (M1 footprint, Profile M); reusable by later footprint and M1-SIM runs.

Follows the Phase 0 rules (docs/phases/PHASE0_SPIKES.md section 1): loopback listeners only, long-running tools through
media_helpers.Proc (log files, stdin DEVNULL, never captured pipes), argument lists (the repository path has a space),
generated config files UTF-8 without BOM, no trust-store or system change.

Contents:
- AuReader: an RTSP/TCP reader thread (reconnecting) that records (time.monotonic(), 8-byte blake2b of the access unit's
  slice NAL units) for every frame; the same hashing as spike P0-6, so a frame can be followed from hop to hop;
- clip_au_index / clip_raw_md5_index: frame number (0..N-1) of every access unit (slice-NAL hash, from the clip's Annex B
  bitstream) and of every decoded raw frame (MD5 after a given FFmpeg filter chain, from framemd5) of a synthetic clip;
- match_frame_ages: per AI frame, the source emission time of the same picture (continuity rule across the clip loop);
- ComponentSampler: every 2 s, private bytes, working set and CPU of each named component's processes, plus system
  available memory, commit and CPU (one psutil process pass per sample);
- commit_info: system commit charge and limit (GetPerformanceInfo, read-only);
- SniHttpsConnection / tls_context: HTTPS to 127.0.0.1 with a chosen SNI/Host (e.g. app.localhost) without DNS;
- caddyfile: the loopback-only Caddy configuration (local CA, never installed in any trust store);
- descendants / pct / stats helpers.
"""
from __future__ import annotations

import bisect
import ctypes
import hashlib
import http.client
import json
import socket
import ssl
import struct
import threading
import time
from collections import Counter
from pathlib import Path

import psutil

import media_helpers as mh

ROOT = mh.ROOT
PG_BIN = ROOT / ".tools" / "postgresql-18.7.0" / "bin"
CADDY_EXE = ROOT / ".tools" / "caddy-2.11.9" / "caddy.exe"
MODEL = ROOT / ".tools" / "models" / "yolox_tiny-0.1.1rc0" / "yolox_tiny.onnx"
WEB = ROOT / ".local" / "spikes" / "web"
VENV_PY = ROOT / ".local" / ".venv" / "Scripts" / "python.exe"


# ---------------------------------------------------------------------------------------------------------------
# statistics


def pct(vals: list[float], q: float) -> float | None:
    """Nearest-rank percentile (same rule as the P0-6 spike)."""
    if not vals:
        return None
    v = sorted(vals)
    return v[min(len(v) - 1, int(q * (len(v) - 1) + 0.5))]


def r(x, n: int = 1):
    return None if x is None else round(x, n)


def summary(vals: list[float], scale: float = 1.0, n: int = 1) -> dict:
    if not vals:
        return {"n": 0}
    return {"n": len(vals), "p50": r(pct(vals, 0.5) * scale, n), "p95": r(pct(vals, 0.95) * scale, n),
            "p99": r(pct(vals, 0.99) * scale, n), "max": r(max(vals) * scale, n), "min": r(min(vals) * scale, n),
            "mean": r(sum(vals) / len(vals) * scale, n)}


# ---------------------------------------------------------------------------------------------------------------
# H.264 access-unit hashing


def au_hash(nals: list[bytes]) -> bytes | None:
    """8-byte blake2b over the concatenated slice NAL units (types 1 and 5, header byte included) of one access unit."""
    body = b"".join(n for n in nals if n and (n[0] & 0x1F) in (1, 5))
    return hashlib.blake2b(body, digest_size=8).digest() if body else None


def annexb_nals(data: bytes) -> list[bytes]:
    """Split an Annex B byte stream into NAL units (start codes removed, trailing zero bytes stripped)."""
    starts = []
    j = data.find(b"\x00\x00\x01")
    while j >= 0:
        starts.append(j + 3)
        j = data.find(b"\x00\x00\x01", j + 3)
    out = []
    for k, s in enumerate(starts):
        e = starts[k + 1] - 3 if k + 1 < len(starts) else len(data)
        nal = data[s:e].rstrip(b"\x00")
        if nal:
            out.append(nal)
    return out


def annexb_au_hashes(data: bytes) -> list[bytes]:
    """Access units of an Annex B stream in decode order: a new AU starts at a slice with first_mb_in_slice == 0 (first bit
    of the slice header is 1) or at an AUD/SEI/SPS/PPS that follows a slice."""
    aus: list[list[bytes]] = []
    cur: list[bytes] = []
    for nal in annexb_nals(data):
        t = nal[0] & 0x1F
        if t in (1, 5):
            if len(nal) > 1 and nal[1] & 0x80 and any((x[0] & 0x1F) in (1, 5) for x in cur):
                aus.append(cur)
                cur = []
            cur.append(nal)
        elif t in (6, 7, 8, 9):
            if any((x[0] & 0x1F) in (1, 5) for x in cur):
                aus.append(cur)
                cur = []
            cur.append(nal)
    if cur:
        aus.append(cur)
    return [h for h in (au_hash(a) for a in aus) if h is not None]


def clip_au_index(clip: Path, work: Path) -> dict:
    """{au_hash: frame number} for a clip (FFmpeg -c copy to Annex B, then split); plus counts for the evidence."""
    out = work / (clip.stem + ".h264")
    rc, _, err = mh.run_tool("clip-annexb", [mh.FFMPEG_EXE, "-hide_banner", "-nostdin", "-loglevel", "error", "-y", "-i", clip,
                                             "-map", "0:v:0", "-c", "copy", "-bsf:v", "h264_mp4toannexb", "-f", "h264", out], work, 120)
    if rc != 0:
        raise RuntimeError(f"annexb extraction failed: {err[-400:]}")
    hashes = annexb_au_hashes(out.read_bytes())
    idx: dict[bytes, int] = {}
    dup = 0
    for i, h in enumerate(hashes):
        if h in idx:
            dup += 1
        idx.setdefault(h, i)
    return {"index": idx, "access_units": len(hashes), "unique": len(idx), "duplicates": dup}


def clip_raw_md5_index(clip: Path, work: Path, vf: str, pix_fmt: str) -> dict:
    """{md5 of the raw frame: frame number} after the given filter chain and pixel format (FFmpeg framemd5 of the clip)."""
    out = work / (clip.stem + ".raw.framemd5")
    rc, _, err = mh.run_tool("clip-framemd5", [mh.FFMPEG_EXE, "-hide_banner", "-nostdin", "-loglevel", "error", "-y", "-threads", "1",
                                               "-i", clip, "-map", "0:v:0", "-vf", vf, "-pix_fmt", pix_fmt, "-f", "framemd5", out], work, 180)
    if rc != 0:
        raise RuntimeError(f"framemd5 failed: {err[-400:]}")
    frames = mh.parse_framemd5(out)
    idx: dict[str, int] = {}
    dup = 0
    for i, (_, h) in enumerate(frames):
        if h in idx:
            dup += 1
        idx.setdefault(h, i)
    return {"index": idx, "frames": len(frames), "unique": len(idx), "duplicates": dup}


class AuReader(threading.Thread):
    """Reads one RTSP path over TCP (interleaved), reconnecting 0.5 s after any error, and records (arrival
    time.monotonic(), access-unit hash) for every frame (RTP marker bit). auth: 'digest' (answers the 401 challenge) or
    'basic' (pre-emptive)."""

    STALL_S = 10.0

    def __init__(self, label: str, host: str, port: int, path: str, user: str, password: str, auth: str = "digest") -> None:
        super().__init__(daemon=True, name=f"au-reader-{label}")
        self.label, self.host, self.port, self.path, self.user, self.password, self.auth = label, host, port, path, user, password, auth
        self.frames: list[tuple[float, bytes]] = []
        self.attempts: Counter = Counter()
        self.sessions: list[dict] = []
        self.rtp_lost = 0
        self.packets = 0
        self.stop_ev = threading.Event()

    def stop(self) -> None:
        self.stop_ev.set()

    def run(self) -> None:
        while not self.stop_ev.is_set():
            try:
                c = mh.RtspClient(self.host, self.port, self.user, self.password, timeout=5.0, auth=self.auth)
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
        rec = {"start": round(time.monotonic(), 3), "frames": 0, "end": None, "transport": st["headers"].get("transport")}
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
                h = au_hash(nals)
                if h is not None:
                    self.frames.append((time.monotonic(), h))
                    rec["frames"] += 1
                    last = time.monotonic()
                nals, fu = [], None

    def summary(self, t0: float | None = None, t1: float | None = None) -> dict:
        times = [t for t, _ in list(self.frames) if (t0 is None or t >= t0) and (t1 is None or t <= t1)]
        out = {"frames": len(times), "attempts": dict(self.attempts), "sessions": len(self.sessions), "rtp_seq_lost": self.rtp_lost,
               "packets": self.packets, "transport": sorted({s.get("transport") or "" for s in self.sessions})}
        out.update({f"gaps_{k}": v for k, v in mh.gap_stats(times).items() if k in ("max_gap_s", "p99_gap_s", "gaps_over_0_5s", "gaps_over_2s", "mean_fps")})
        return out


def arrivals_by_index(frames: list[tuple[float, bytes]], au_index: dict[bytes, int]) -> tuple[dict[int, list[float]], int]:
    """{frame number: sorted arrival times} for a reader's frames; returns (map, frames whose hash is not in the clip)."""
    out: dict[int, list[float]] = {}
    unknown = 0
    for t, h in frames:
        i = au_index.get(h)
        if i is None:
            unknown += 1
            continue
        out.setdefault(i, []).append(t)
    for v in out.values():
        v.sort()
    return out, unknown


def match_frame_ages(ai_frames: list[dict], src: dict[int, list[float]], mid: dict[int, list[float]] | None = None,
                     slack_s: float = 0.02) -> list[dict]:
    """For each AI frame (dicts with idx, t_read, t_inf0, t_done; sorted by t_read) find the source emission of the same
    picture: among the source arrivals of that frame number at or before t_read (+slack), the one that keeps the age
    continuous with the previous matched frame (the clip loops, so a frame number repeats every loop), or the most recent
    one for the first frame or after a pause of more than 5 s. mid (optional) gives the arrival at an intermediate hop;
    its instance is the first one at or after the source instance."""
    out = []
    prev_age = prev_t = None
    for f in ai_frames:
        rec = dict(f)
        lst = src.get(f["idx"]) if f.get("idx") is not None else None
        if not lst:
            rec["matched"] = False
            out.append(rec)
            continue
        i = bisect.bisect_right(lst, f["t_read"] + slack_s)
        cands = lst[max(0, i - 4):i]
        if not cands:
            rec["matched"] = False
            out.append(rec)
            continue
        if prev_age is not None and f["t_read"] - prev_t < 5.0:
            t_src = min(cands, key=lambda c: abs((f["t_done"] - c) - prev_age))
        else:
            t_src = cands[-1]
        rec.update({"matched": True, "t_src": t_src, "age_s": f["t_done"] - t_src, "upstream_s": f["t_read"] - t_src,
                    "decode_to_done_s": f["t_done"] - f["t_read"]})
        if mid is not None:
            ml = mid.get(f["idx"]) or []
            j = bisect.bisect_left(ml, t_src - slack_s)
            if j < len(ml) and ml[j] <= f["t_read"] + slack_s:
                rec["t_mid"] = ml[j]
                rec["transport_s"] = ml[j] - t_src
                rec["mid_to_read_s"] = f["t_read"] - ml[j]
        prev_age, prev_t = rec["age_s"], f["t_read"]
        out.append(rec)
    return out


# ---------------------------------------------------------------------------------------------------------------
# processes, memory and CPU


class _PerfInfo(ctypes.Structure):
    _fields_ = [("cb", ctypes.c_uint32), ("CommitTotal", ctypes.c_size_t), ("CommitLimit", ctypes.c_size_t),
                ("CommitPeak", ctypes.c_size_t), ("PhysicalTotal", ctypes.c_size_t), ("PhysicalAvailable", ctypes.c_size_t),
                ("SystemCache", ctypes.c_size_t), ("KernelTotal", ctypes.c_size_t), ("KernelPaged", ctypes.c_size_t),
                ("KernelNonpaged", ctypes.c_size_t), ("PageSize", ctypes.c_size_t), ("HandleCount", ctypes.c_uint32),
                ("ProcessCount", ctypes.c_uint32), ("ThreadCount", ctypes.c_uint32)]


def commit_info() -> dict:
    """System commit charge (the '% Committed Bytes In Use' counter) from psapi GetPerformanceInfo; read-only."""
    pi = _PerfInfo()
    pi.cb = ctypes.sizeof(pi)
    try:
        if not ctypes.windll.psapi.GetPerformanceInfo(ctypes.byref(pi), pi.cb):
            return {}
    except (AttributeError, OSError):
        return {}
    page = pi.PageSize
    return {"commit_mb": round(pi.CommitTotal * page / 1048576), "commit_limit_mb": round(pi.CommitLimit * page / 1048576),
            "commit_pct": round(100.0 * pi.CommitTotal / pi.CommitLimit, 1) if pi.CommitLimit else None}


def pid_map() -> dict[int, tuple[int, str]]:
    out = {}
    for p in psutil.process_iter(["pid", "ppid", "name"]):
        try:
            out[p.info["pid"]] = (p.info["ppid"], (p.info["name"] or "").lower())
        except psutil.Error:
            pass
    return out


def children_map(pm: dict[int, tuple[int, str]]) -> dict[int, list[int]]:
    kids: dict[int, list[int]] = {}
    for pid, (ppid, _) in pm.items():
        if ppid != pid:
            kids.setdefault(ppid, []).append(pid)
    return kids


def descendants(root: int | None, pm: dict[int, tuple[int, str]], kids: dict[int, list[int]]) -> list[int]:
    """root (if alive) plus every descendant."""
    if root is None or root not in pm:
        return []
    out, stack, seen = [], [root], set()
    while stack:
        p = stack.pop()
        if p in seen or p not in pm:
            continue
        seen.add(p)
        out.append(p)
        stack.extend(kids.get(p, []))
    return out


class ComponentSampler(threading.Thread):
    """Every `interval` s: classify(pid_map) -> {component: [pids]}; per component the summed private bytes (Windows
    PrivateUsage), working set and CPU (% of one logical core, from per-process CPU-time deltas); plus system available
    memory (psutil), commit (GetPerformanceInfo) and system CPU. Each sample goes to `jsonl` and to self.samples."""

    def __init__(self, classify, jsonl: Path, interval: float = 2.0) -> None:
        super().__init__(daemon=True, name="component-sampler")
        self.classify, self.jsonl, self.interval = classify, jsonl, interval
        self.samples: list[dict] = []
        self.errors: Counter = Counter()
        self.cost_ms: list[float] = []
        self._stop = threading.Event()
        self._procs: dict[int, psutil.Process] = {}
        self._cpu: dict[int, float] = {}
        self.t0 = time.monotonic()
        self._lock = threading.Lock()

    def stop(self) -> None:
        self._stop.set()
        self.join(15)

    def _proc(self, pid: int) -> psutil.Process | None:
        p = self._procs.get(pid)
        if p is None:
            try:
                p = psutil.Process(pid)
            except psutil.Error:
                return None
            self._procs[pid] = p
        return p

    def sample_once(self, dt: float | None) -> dict:
        t = time.monotonic()
        pm = pid_map()
        comps = self.classify(pm)
        vm = psutil.virtual_memory()
        s = {"t": round(t - self.t0, 2), "mono": round(t, 3), "avail_mb": round(vm.available / 1048576), "cpu_sys_pct": psutil.cpu_percent(None),
             **commit_info(), "comp": {}}
        seen = set()
        tot_p = tot_w = 0.0
        for label, pids in comps.items():
            priv = ws = cpu = 0.0
            n = 0
            for pid in pids:
                p = self._proc(pid)
                if p is None:
                    continue
                try:
                    with p.oneshot():
                        mi = p.memory_info()
                        ct = p.cpu_times()
                except psutil.Error:
                    self._procs.pop(pid, None)
                    continue
                n += 1
                seen.add(pid)
                priv += getattr(mi, "private", 0)
                ws += mi.rss
                c = ct.user + ct.system
                if dt and pid in self._cpu:
                    cpu += max(0.0, c - self._cpu[pid])
                self._cpu[pid] = c
            s["comp"][label] = {"n": n, "priv": round(priv / 1048576, 1), "ws": round(ws / 1048576, 1),
                                "cpu": round(100.0 * cpu / dt, 1) if dt else None}
            tot_p += priv
            tot_w += ws
        for pid in list(self._cpu):
            if pid not in seen:
                self._cpu.pop(pid, None)
                self._procs.pop(pid, None)
        s["total_priv"] = round(tot_p / 1048576, 1)
        s["total_ws"] = round(tot_w / 1048576, 1)
        self.cost_ms.append((time.monotonic() - t) * 1000)
        return s

    def run(self) -> None:
        psutil.cpu_percent(None)
        last = None
        with open(self.jsonl, "a", encoding="utf-8") as f:
            while not self._stop.is_set():
                t = time.monotonic()
                try:
                    s = self.sample_once(None if last is None else t - last)
                    with self._lock:
                        self.samples.append(s)
                    f.write(json.dumps(s, separators=(",", ":")) + "\n")
                    f.flush()
                except Exception as e:  # noqa: BLE001 - keep sampling; counted
                    self.errors[f"{type(e).__name__}: {str(e)[:80]}"] += 1
                last = t
                self._stop.wait(max(0.0, self.interval - (time.monotonic() - t)))

    def window(self, m0: float, m1: float) -> list[dict]:
        with self._lock:
            return [s for s in self.samples if m0 <= s["mono"] <= m1]


def component_table(samples: list[dict]) -> dict:
    """Per component: peak and mean private MB, peak working set, mean and max CPU %, process count range; plus totals
    (peak of the simultaneous sum, which is the footprint, and the sum of per-component peaks, an upper bound)."""
    labels: list[str] = []
    for s in samples:
        for k in s["comp"]:
            if k not in labels:
                labels.append(k)
    comps = {}
    for k in labels:
        rows = [s["comp"][k] for s in samples if k in s["comp"] and s["comp"][k]["n"] > 0]
        if not rows:
            comps[k] = {"samples": 0}
            continue
        cpus = [x["cpu"] for x in rows if x["cpu"] is not None]
        comps[k] = {"samples": len(rows), "processes": sorted({x["n"] for x in rows}),
                    "peak_private_mb": max(x["priv"] for x in rows), "mean_private_mb": r(sum(x["priv"] for x in rows) / len(rows)),
                    "peak_working_set_mb": max(x["ws"] for x in rows), "mean_working_set_mb": r(sum(x["ws"] for x in rows) / len(rows)),
                    "cpu_mean_pct_of_core": r(sum(cpus) / len(cpus)) if cpus else None, "cpu_max_pct_of_core": max(cpus) if cpus else None}
    tp = [s["total_priv"] for s in samples]
    tw = [s["total_ws"] for s in samples]
    av = [s["avail_mb"] for s in samples]
    cp = [s["cpu_sys_pct"] for s in samples]
    cm = [s["commit_pct"] for s in samples if s.get("commit_pct") is not None]
    return {"components": comps,
            "total": {"peak_private_mb": max(tp) if tp else None, "mean_private_mb": r(sum(tp) / len(tp)) if tp else None,
                      "sum_of_component_peaks_mb": r(sum(c.get("peak_private_mb", 0) for c in comps.values())),
                      "peak_working_set_mb": max(tw) if tw else None, "mean_working_set_mb": r(sum(tw) / len(tw)) if tw else None},
            "system": {"samples": len(samples), "available_min_mb": min(av) if av else None, "available_mean_mb": r(sum(av) / len(av)) if av else None,
                       "available_max_mb": max(av) if av else None, "cpu_mean_pct": r(sum(cp) / len(cp)) if cp else None,
                       "cpu_max_pct": max(cp) if cp else None, "commit_max_pct": max(cm) if cm else None,
                       "commit_mean_pct": r(sum(cm) / len(cm)) if cm else None}}


def low_memory_spans(samples: list[dict], below_mb: float) -> list[dict]:
    """Contiguous runs of samples with available memory below below_mb: start offset, duration and minimum."""
    out, cur = [], None
    for s in samples:
        if s["avail_mb"] < below_mb:
            if cur is None:
                cur = {"start_t": s["t"], "end_t": s["t"], "min_mb": s["avail_mb"], "samples": 1}
            else:
                cur.update(end_t=s["t"], min_mb=min(cur["min_mb"], s["avail_mb"]), samples=cur["samples"] + 1)
        elif cur is not None:
            out.append(cur)
            cur = None
    if cur is not None:
        out.append(cur)
    for c in out:
        c["duration_s"] = round(c["end_t"] - c["start_t"], 1)
    return out


# ---------------------------------------------------------------------------------------------------------------
# HTTPS through Caddy without DNS


def tls_context(cafile: Path | None) -> ssl.SSLContext:
    """Verify against cafile (Caddy's local root, never installed in a trust store); with None, no verification."""
    if cafile is not None:
        ctx = ssl.create_default_context(cafile=str(cafile))
    else:
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
    ctx.set_alpn_protocols(["http/1.1"])
    return ctx


class SniHttpsConnection(http.client.HTTPSConnection):
    """HTTPS to connect_ip:port with SNI and Host = the given name (e.g. app.localhost), so no DNS lookup is needed."""

    def __init__(self, host: str, port: int, context: ssl.SSLContext, connect_ip: str = "127.0.0.1", timeout: float = 10.0) -> None:
        super().__init__(host, port, context=context, timeout=timeout)
        self._connect_ip = connect_ip
        self.tls_version: str | None = None
        self.peer_sha256: str | None = None

    def connect(self) -> None:
        raw = socket.create_connection((self._connect_ip, self.port), self.timeout)
        try:
            self.sock = self._context.wrap_socket(raw, server_hostname=self.host)
        except (ssl.SSLError, OSError):
            raw.close()
            raise
        self.tls_version = self.sock.version()
        der = self.sock.getpeercert(binary_form=True)
        self.peer_sha256 = hashlib.sha256(der).hexdigest() if der else None


def https_get(host: str, path: str, ctx: ssl.SSLContext, port: int = 8443, headers: dict | None = None, timeout: float = 10.0) -> dict:
    t = time.monotonic()
    c = SniHttpsConnection(host, port, ctx, timeout=timeout)
    try:
        c.request("GET", path, headers=headers or {})
        resp = c.getresponse()
        body = resp.read()
        return {"status": resp.status, "bytes": len(body), "body": body, "headers": {k.lower(): v for k, v in resp.getheaders()},
                "tls": c.tls_version, "peer_sha256": c.peer_sha256, "elapsed_s": round(time.monotonic() - t, 3)}
    except (OSError, ssl.SSLError, http.client.HTTPException) as e:
        return {"status": None, "error": f"{type(e).__name__}: {str(e)[:200]}", "elapsed_s": round(time.monotonic() - t, 3)}
    finally:
        c.close()


def tls_probe_sni(host: str, port: int, sni: str, cafile: Path | None, verify: bool, timeout: float = 5.0) -> dict:
    if verify:
        ctx = ssl.create_default_context(cafile=str(cafile)) if cafile else ssl.create_default_context()
    else:
        ctx = tls_context(None)
    out: dict = {"sni": sni, "verify": verify, "cafile": (cafile.name if cafile else ("windows store" if verify else None))}
    try:
        with socket.create_connection((host, port), timeout=timeout) as raw, ctx.wrap_socket(raw, server_hostname=sni) as s:
            der = s.getpeercert(binary_form=True)
            out.update({"ok": True, "tls_version": s.version(), "cipher": s.cipher()[0], "sha256": hashlib.sha256(der).hexdigest(),
                        "alpn": s.selected_alpn_protocol()})
            if verify:
                pc = s.getpeercert()
                out["subject"] = dict(x[0] for x in pc.get("subject", ())) if pc else None
                out["issuer"] = dict(x[0] for x in pc.get("issuer", ())) if pc else None
                out["san"] = [v for k, v in pc.get("subjectAltName", ())] if pc else None
                out["not_after"] = pc.get("notAfter") if pc else None
    except (ssl.SSLError, OSError) as e:
        out.update({"ok": False, "error": f"{type(e).__name__}: {str(e)[:200]}"})
    return out


# ---------------------------------------------------------------------------------------------------------------
# Caddy


def caddyfile(app_upstream: str, api_upstream: str, https_port: int = 8443, admin: str = "127.0.0.1:2019") -> str:
    """Loopback-only Caddy: HTTPS on 127.0.0.1 and ::1 only (h1, h2; no HTTP/3, no port 80 redirect server), certificates
    from Caddy's local CA (local_certs), never installed into any trust store (skip_install_trust), config never persisted,
    admin API on 127.0.0.1:2019 only. Caddy keeps its CA under XDG_DATA_HOME (set inside .local by the caller)."""
    return (
        "{\n"
        f"\tadmin {admin}\n"
        "\tpersist_config off\n"
        "\tauto_https disable_redirects\n"
        "\tlocal_certs\n"
        "\tskip_install_trust\n"
        "\tdefault_bind 127.0.0.1 ::1\n"
        "\tgrace_period 3s\n"
        "\tservers {\n"
        "\t\tprotocols h1 h2\n"
        "\t}\n"
        "}\n\n"
        f"app.localhost:{https_port} {{\n\treverse_proxy {app_upstream}\n}}\n\n"
        f"api.localhost:{https_port} {{\n\treverse_proxy {api_upstream}\n}}\n"
    )


def http_post(url: str, timeout: float = 5.0) -> int | None:
    import urllib.error
    import urllib.request
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=b"", method="POST"), timeout=timeout) as resp:
            return resp.status
    except urllib.error.HTTPError as e:
        return e.code
    except (urllib.error.URLError, OSError):
        return None


def clock_check(py: Path = VENV_PY) -> dict:
    """Is time.monotonic() one clock across processes (QueryPerformanceCounter on Windows)? A child prints its own
    time.monotonic(); it must lie between the parent's readings before the start and after the exit."""
    import subprocess
    a = time.monotonic()
    p = subprocess.run([str(py), "-I", "-c", "import time; print(repr(time.monotonic()))"], stdin=subprocess.DEVNULL,
                       capture_output=True, text=True, timeout=60)
    b = time.monotonic()
    try:
        c = float(p.stdout.strip())
    except ValueError:
        return {"ok": False, "error": (p.stderr or p.stdout)[-200:]}
    import time as _t
    info = _t.get_clock_info("monotonic")
    return {"ok": a <= c <= b, "parent_before": round(a, 6), "child": round(c, 6), "parent_after": round(b, 6),
            "child_minus_before_s": round(c - a, 4), "clock": info.implementation, "resolution_s": info.resolution}
