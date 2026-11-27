"""Shared media helpers for the Phase 0 spikes (P0-2 onwards; reused by P0-3, P0-6 and P0-8).

Everything here follows the Phase 0 rules (docs/phases/PHASE0_SPIKES.md section 1):
- long-running tools (MediaMTX, FFmpeg) are started with Popen, stdin=DEVNULL and stdout/stderr redirected to log
  files under .local, never with PIPE or capture_output, and are always stopped (terminate, wait 10 s, kill);
- argument lists only (the repository path contains a space);
- MediaMTX configs switch every unused server off, use RTSP over TCP only and bind loopback addresses only;
- configs are written as JSON (a subset of YAML, so MediaMTX reads it), UTF-8 without BOM.

Contents: Proc/stop_all/run_tool (processes), ensure_synthetic_clip (shared clips in .local\\media), ffprobe helpers,
mediamtx_config/mock_recorder_config/start_mediamtx/wait_path_ready (MediaMTX), FFmpeg publisher and decoder arguments,
RtspClient/rtsp_describe/rtp_frame_analysis (a minimal RTSP client with Digest that times RTP frames over TCP), and
socket, process and gap-statistics checks.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import socket
import struct
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parents[2]
TOOLS = ROOT / ".tools"
MEDIAMTX_EXE = TOOLS / "mediamtx-1.21.4" / "mediamtx.exe"
FFMPEG_BIN = TOOLS / "ffmpeg-n9.0.2-39-lgpl-shared" / "bin"
FFMPEG_EXE = FFMPEG_BIN / "ffmpeg.exe"
FFPROBE_EXE = FFMPEG_BIN / "ffprobe.exe"
MEDIA_DIR = ROOT / ".local" / "media"

# Shared synthetic clips (testsrc2, libopenh264, constrained baseline so no B-frames). Later spikes reuse them.
CLIPS: dict[str, dict] = {
    "main": {"file": "synthetic_main_640x360_10fps_gop20.mp4", "width": 640, "height": 360, "fps": 10, "gop": 20, "bitrate": "500k", "duration": 30},
    "sub": {"file": "synthetic_sub_320x180_10fps_gop20.mp4", "width": 320, "height": 180, "fps": 10, "gop": 20, "bitrate": "150k", "duration": 30},
}

_PROCS: list["Proc"] = []


# ---------------------------------------------------------------------------------------------------------------
# processes


class Proc:
    """A long-running child process with its output in log files (never pipes)."""

    def __init__(self, name: str, args: list, log_dir: Path, cwd: Path | None = None, env: dict | None = None) -> None:
        log_dir.mkdir(parents=True, exist_ok=True)
        self.name = name
        self.args = [str(a) for a in args]
        self.out_path = log_dir / f"{name}.out.log"
        self.err_path = log_dir / f"{name}.err.log"
        self._out = open(self.out_path, "wb")
        self._err = open(self.err_path, "wb")
        e = dict(os.environ)
        if env:
            e.update(env)
        self.started = time.monotonic()
        self.popen = subprocess.Popen(self.args, stdin=subprocess.DEVNULL, stdout=self._out, stderr=self._err,
                                      cwd=str(cwd) if cwd else None, env=e)
        self.pid = self.popen.pid
        _PROCS.append(self)

    def alive(self) -> bool:
        return self.popen.poll() is None

    def wait(self, timeout: float) -> int | None:
        try:
            return self.popen.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            return None

    def stop(self, grace_s: float = 10.0) -> int | None:
        """terminate, wait grace_s, kill (children first); always closes the log files."""
        try:
            if self.popen.poll() is None:
                try:
                    kids = psutil.Process(self.pid).children(recursive=True)
                except psutil.Error:
                    kids = []
                self.popen.terminate()
                try:
                    self.popen.wait(timeout=grace_s)
                except subprocess.TimeoutExpired:
                    self.popen.kill()
                    self.popen.wait(timeout=10)
                for k in kids:
                    try:
                        k.kill()
                    except psutil.Error:
                        pass
        finally:
            for f in (self._out, self._err):
                try:
                    f.close()
                except OSError:
                    pass
        return self.popen.returncode

    def stdout_text(self) -> str:
        if not self._out.closed:
            self._out.flush()
        return self.out_path.read_text(encoding="utf-8", errors="replace")

    def stderr_text(self) -> str:
        if not self._err.closed:
            self._err.flush()
        return self.err_path.read_text(encoding="utf-8", errors="replace")


def stop_all() -> list[str]:
    """Stop every process started through this module; returns the names of those that had to be stopped."""
    stopped = []
    for p in reversed(_PROCS):
        if p.alive():
            stopped.append(p.name)
        p.stop()
    _PROCS.clear()
    return stopped


def run_tool(name: str, args: list, log_dir: Path, timeout: float = 60.0) -> tuple[int | None, str, str]:
    """Run a short tool to completion with output in log files; returns (returncode or None on timeout, stdout, stderr)."""
    p = Proc(name, args, log_dir)
    rc = p.wait(timeout)
    p.stop()  # no-op when it already exited; kills it on timeout
    _PROCS.remove(p)
    return rc, p.out_path.read_text(encoding="utf-8", errors="replace"), p.err_path.read_text(encoding="utf-8", errors="replace")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def tool_versions(log_dir: Path) -> dict:
    out = {}
    rc, so, _ = run_tool("mediamtx-version", [MEDIAMTX_EXE, "--version"], log_dir, 30)
    out["mediamtx"] = so.strip().splitlines()[0] if so.strip() else None
    rc, so, _ = run_tool("ffmpeg-version", [FFMPEG_EXE, "-hide_banner", "-version"], log_dir, 30)
    out["ffmpeg"] = so.strip().splitlines()[0] if so.strip() else None
    return out


# ---------------------------------------------------------------------------------------------------------------
# synthetic media


def clip_path(kind: str) -> Path:
    return MEDIA_DIR / CLIPS[kind]["file"]


def ensure_synthetic_clip(kind: str, log_dir: Path, force: bool = False) -> dict:
    """Create the shared synthetic clip if missing (or force); return its ffprobe summary and sha256."""
    c = CLIPS[kind]
    out = clip_path(kind)
    created = False
    if force or not out.exists():
        MEDIA_DIR.mkdir(parents=True, exist_ok=True)
        tmp = out.with_suffix(".tmp.mp4")
        tmp.unlink(missing_ok=True)
        args = [FFMPEG_EXE, "-hide_banner", "-nostdin", "-y", "-f", "lavfi",
                "-i", f"testsrc2=size={c['width']}x{c['height']}:rate={c['fps']}:duration={c['duration']}",
                "-an", "-c:v", "libopenh264", "-profile:v", "constrained_baseline", "-rc_mode", "bitrate",
                "-b:v", c["bitrate"], "-g", str(c["gop"]), "-bf", "0", "-pix_fmt", "yuv420p",
                "-movflags", "+faststart", "-metadata", "comment=Technobren AI Vision synthetic testsrc2 clip (no camera footage)", tmp]
        rc, _, err = run_tool(f"make-clip-{kind}", args, log_dir, 300)
        if rc != 0 or not tmp.exists():
            raise RuntimeError(f"clip {kind} failed rc={rc}: {err[-800:]}")
        os.replace(tmp, out)
        created = True
    info = ffprobe_json(out, log_dir, name=f"probe-clip-{kind}", extra=["-count_packets"])
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    kf = probe_keyframe_interval(out, log_dir, kind)
    return {"path": str(out.relative_to(ROOT)), "created_now": created, "sha256": sha256(out), "bytes": out.stat().st_size,
            "codec": v.get("codec_name"), "profile": v.get("profile"), "width": v.get("width"), "height": v.get("height"),
            "avg_frame_rate": v.get("avg_frame_rate"), "has_b_frames": v.get("has_b_frames"), "packets": int(v.get("nb_read_packets", 0)),
            "duration_s": float(info["format"].get("duration", 0)), "bit_rate": int(info["format"].get("bit_rate", 0)), **kf}


def probe_keyframe_interval(path: Path, log_dir: Path, tag: str) -> dict:
    rc, so, _ = run_tool(f"probe-gop-{tag}", [FFPROBE_EXE, "-v", "error", "-select_streams", "v:0", "-show_entries",
                                              "packet=pts,dts,flags", "-of", "csv=p=0", path], log_dir, 120)
    rows = [r.split(",") for r in so.strip().splitlines() if r.strip()]
    keys = [i for i, r in enumerate(rows) if len(r) >= 3 and "K" in r[2]]
    gaps = sorted({b - a for a, b in zip(keys, keys[1:])})
    pts_eq_dts = all(r[0] == r[1] for r in rows if len(r) >= 2)
    return {"keyframe_intervals_frames": gaps, "keyframes": len(keys), "pts_equals_dts_all_packets": pts_eq_dts}


# ---------------------------------------------------------------------------------------------------------------
# ffprobe


def ffprobe_json(src, log_dir: Path, name: str = "ffprobe", extra: list | None = None, timeout: float = 60.0) -> dict:
    """ffprobe -show_streams -show_format as JSON; RTSP sources are read over TCP."""
    args = [FFPROBE_EXE, "-v", "error"]
    s = str(src)
    if s.startswith("rtsp://") or s.startswith("rtsps://"):
        args += ["-rtsp_transport", "tcp", "-timeout", "10000000"]
    args += list(extra or []) + ["-of", "json", "-show_streams", "-show_format", s]
    rc, so, se = run_tool(name, args, log_dir, timeout)
    if rc != 0:
        return {"error": (se or "").strip()[-500:], "returncode": rc, "streams": [], "format": {}}
    return json.loads(so)


def ffprobe_frame_types(url: str, log_dir: Path, seconds: float = 6.0, name: str = "ffprobe-frames") -> dict:
    """Decode a few seconds of an RTSP stream and count picture types (I/P/B)."""
    args = [FFPROBE_EXE, "-v", "error", "-rtsp_transport", "tcp", "-timeout", "10000000", "-read_intervals", f"%+{seconds}",
            "-select_streams", "v:0", "-show_entries", "frame=pict_type,key_frame,width,height", "-of", "csv=p=0", url]
    rc, so, se = run_tool(name, args, log_dir, seconds + 40)
    counts: dict[str, int] = {}
    sizes = set()
    for r in so.strip().splitlines():
        parts = r.split(",")
        if len(parts) < 4:
            continue
        counts[parts[3]] = counts.get(parts[3], 0) + 1
        sizes.add(f"{parts[1]}x{parts[2]}")
    return {"returncode": rc, "pict_types": counts, "decoded_sizes": sorted(sizes), "error": (se or "").strip()[-300:]}


# ---------------------------------------------------------------------------------------------------------------
# MediaMTX


def mediamtx_config(*, rtsp_address: str, log_file: Path, users: list[dict], api_address: str | None = None,
                    metrics_address: str | None = None, rtsp_auth_methods: list[str] | None = None,
                    paths: dict | None = None, path_defaults: dict | None = None, extra: dict | None = None) -> dict:
    """A loopback-only MediaMTX config: RTSP over TCP only, every unused server off, logs to a file."""
    cfg = {
        "logLevel": "info", "logDestinations": ["file"], "logFile": log_file.as_posix(),
        "readTimeout": "10s", "writeTimeout": "10s",
        "authMethod": "internal", "authInternalUsers": users,
        "api": bool(api_address), "metrics": bool(metrics_address),
        "pprof": False, "playback": False,
        "rtsp": True, "rtspTransports": ["tcp"], "rtspEncryption": "no", "rtspAddress": rtsp_address,
        "rtspAuthMethods": rtsp_auth_methods or ["basic"],
        "rtmp": False, "hls": False, "webrtc": False, "srt": False, "moq": False,
        "pathDefaults": {"rtspTransport": "tcp", **(path_defaults or {})},
        "paths": paths or {},
    }
    if api_address:
        cfg["apiAddress"] = api_address
    if metrics_address:
        cfg["metricsAddress"] = metrics_address
    cfg.update(extra or {})
    return cfg


MOCK_HOST, MOCK_PORT = "127.0.0.77", 10554  # mock recorder RTSP facade (manifest section 2)
MOCK_INNER_PORT = 10555  # inner MediaMTX RTSP on 127.0.0.1 (FFmpeg publisher variant)
MOCK_API = "127.0.0.1:29997"
MOCK_PATHS = {"Streaming/Channels/101": "main", "Streaming/Channels/102": "sub"}  # Hikvision-style main and sub stream


def mock_recorder_config(user: str, password: str, log_file: Path, api_address: str | None = MOCK_API,
                         ip_allow: tuple[str, ...] = ("127.0.0.0/8",)) -> dict:
    """The mock recorder proved in P0-2: one MediaMTX on 127.0.0.77:10554 that serves the shared synthetic clips on
    Hikvision-style paths from alwaysAvailableFile (an endless real-time loop with no publisher), RTSP Digest only,
    one read-only user. The API (if any) is on 127.0.0.1 for localhost only."""
    users = [{"user": user, "pass": password, "ips": list(ip_allow), "permissions": [{"action": "read", "path": ""}]}]
    if api_address:
        users.append({"user": "any", "pass": "", "ips": ["127.0.0.1", "::1"], "permissions": [{"action": "api"}]})
    paths = {p: {"alwaysAvailable": True, "alwaysAvailableFile": clip_path(k).as_posix()} for p, k in MOCK_PATHS.items()}
    return mediamtx_config(rtsp_address=f"{MOCK_HOST}:{MOCK_PORT}", log_file=log_file, users=users, api_address=api_address,
                           rtsp_auth_methods=["digest"], paths=paths)


def write_mediamtx_config(path: Path, cfg: dict) -> Path:
    """JSON is valid YAML; written as UTF-8 without BOM."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(json.dumps(cfg, indent=2).encode("utf-8"))
    return path


def start_mediamtx(name: str, cfg: dict, run_dir: Path, wait_addr: tuple[str, int] | None = None, timeout: float = 20.0) -> Proc:
    """Write <run_dir>/<name>.yml and start MediaMTX on it; waits until wait_addr accepts TCP (if given)."""
    conf = write_mediamtx_config(run_dir / f"{name}.yml", cfg)
    p = Proc(name, [MEDIAMTX_EXE, conf], run_dir, cwd=run_dir)
    if wait_addr:
        if not wait_tcp(wait_addr[0], wait_addr[1], timeout, proc=p):
            log = Path(cfg.get("logFile", ""))
            tail = log.read_text(encoding="utf-8", errors="replace")[-1500:] if log.is_file() else p.stdout_text()[-1500:]
            p.stop()
            raise RuntimeError(f"{name} did not listen on {wait_addr}: {tail}")
    return p


def start_ffmpeg(name: str, args: list, log_dir: Path) -> Proc:
    return Proc(name, [FFMPEG_EXE, "-hide_banner", "-nostdin", *args], log_dir)


def ffmpeg_loop_publish_args(clip: Path, url: str) -> list:
    """Publish an MP4 on an endless real-time loop over RTSP/TCP without re-encoding (the alternative mock source)."""
    return ["-loglevel", "warning", "-re", "-stream_loop", "-1", "-i", clip, "-map", "0:v:0", "-c", "copy",
            "-f", "rtsp", "-rtsp_transport", "tcp", url]


def ffmpeg_decode_args(url: str, out_framemd5: Path, seconds: float) -> list:
    """Read an RTSP stream over TCP, decode every frame and write one MD5 per frame with wall-clock arrival timestamps."""
    return ["-loglevel", "warning", "-rtsp_transport", "tcp", "-timeout", "10000000", "-use_wallclock_as_timestamps", "1",
            "-i", url, "-map", "0:v:0", "-t", str(seconds), "-fps_mode", "passthrough", "-f", "framemd5", out_framemd5]


def scrub(text: str, *secrets_: str) -> str:
    """Remove secrets from text that goes into evidence or reports."""
    for s in secrets_:
        if s:
            text = text.replace(s, "***")
    return text


def log_tail(path: Path, n: int = 4000) -> str:
    return path.read_text(encoding="utf-8", errors="replace")[-n:] if path.is_file() else ""


def wait_tcp(host: str, port: int, timeout: float, proc: Proc | None = None) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if proc is not None and not proc.alive():
            return False
        try:
            with socket.create_connection((host, port), timeout=1.0):
                return True
        except OSError:
            time.sleep(0.2)
    return False


def api_get(api_base: str, path: str, timeout: float = 5.0) -> dict:
    with urllib.request.urlopen(api_base.rstrip("/") + path, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def api_paths(api_base: str) -> list[dict]:
    items, page = [], 0
    while True:
        d = api_get(api_base, f"/v3/paths/list?page={page}&itemsPerPage=100")
        items += d.get("items", [])
        page += 1
        if page >= int(d.get("pageCount", 1) or 1):
            return items


def wait_path_ready(api_base: str, name: str, timeout: float = 30.0) -> dict | None:
    """Poll the MediaMTX API until the named path reports ready; returns the path item or None."""
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        try:
            for it in api_paths(api_base):
                if it.get("name") == name and it.get("ready"):
                    return it
        except (urllib.error.URLError, OSError, ValueError):
            pass
        time.sleep(0.5)
    return None


# ---------------------------------------------------------------------------------------------------------------
# minimal RTSP/1.0 client over TCP. It shows the server's exact status codes and challenges, answers Digest (MD5) or
# Basic, and reads interleaved RTP so that frame arrival times and RTP timestamps are measured with no decoder or
# jitter buffer in between.


def _digest_params(challenge: str) -> dict:
    return {k.lower(): v for k, v in re.findall(r'(\w+)="?([^",]*)"?', challenge.split(" ", 1)[1] if " " in challenge else "")}


def digest_authorization(params: dict, user: str, password: str, method: str, uri: str, nc: int = 1) -> str:
    """RFC 2617 Digest (MD5) Authorization header value for one request."""
    realm, nonce = params.get("realm", ""), params.get("nonce", "")
    ha1 = hashlib.md5(f"{user}:{realm}:{password}".encode()).hexdigest()
    ha2 = hashlib.md5(f"{method}:{uri}".encode()).hexdigest()
    auth = f'Digest username="{user}", realm="{realm}", nonce="{nonce}", uri="{uri}"'
    if "auth" in [q.strip() for q in params.get("qop", "").split(",") if q.strip()]:
        cnonce, ncs = os.urandom(8).hex(), f"{nc:08x}"
        resp = hashlib.md5(f"{ha1}:{nonce}:{ncs}:{cnonce}:auth:{ha2}".encode()).hexdigest()
        auth += f', qop=auth, nc={ncs}, cnonce="{cnonce}"'
    else:
        resp = hashlib.md5(f"{ha1}:{nonce}:{ha2}".encode()).hexdigest()
    auth += f', response="{resp}"'
    if "opaque" in params:
        auth += f', opaque="{params["opaque"]}"'
    if "algorithm" in params:
        auth += ", algorithm=MD5"
    return auth


def parse_sdp_video(sdp: str) -> dict:
    """First video media of an SDP: payload type, codec, control attribute and whether SPS/PPS are announced."""
    out: dict = {"control": None, "codec": None, "payload_type": None, "sprop_parameter_sets": False}
    in_video = False
    for line in sdp.replace("\r\n", "\n").split("\n"):
        if line.startswith("m="):
            if in_video:
                break
            in_video = line.startswith("m=video")
            if in_video:
                f = line.split()
                out["payload_type"] = int(f[3]) if len(f) > 3 and f[3].isdigit() else None
        elif in_video and line.startswith("a=control:"):
            out["control"] = line[len("a=control:"):].strip()
        elif in_video and line.startswith("a=rtpmap:"):
            out["codec"] = line.split(" ", 1)[1].strip() if " " in line else None
        elif in_video and line.startswith("a=fmtp:") and "sprop-parameter-sets=" in line:
            out["sprop_parameter_sets"] = True
    return out


def _h264_is_idr(payload: bytes) -> bool:
    """True when an RTP H.264 payload (RFC 6184) carries, starts or aggregates an IDR slice."""
    if not payload:
        return False
    t = payload[0] & 0x1F
    if t == 5:
        return True
    if t == 28 and len(payload) > 1:  # FU-A
        return (payload[1] & 0x1F) == 5
    if t == 24:  # STAP-A
        i = 1
        while i + 2 < len(payload):
            n = struct.unpack(">H", payload[i:i + 2])[0]
            if i + 2 < len(payload) and (payload[i + 2] & 0x1F) == 5:
                return True
            i += 2 + n
    return False


class RtspClient:
    """A small RTSP/1.0 client on one TCP connection (RTP interleaved): answers a 401 Digest (MD5) challenge once
    (auth="digest") or sends Basic pre-emptively (auth="basic")."""

    def __init__(self, host: str, port: int, user: str | None = None, password: str | None = None,
                 timeout: float = 10.0, auth: str = "digest") -> None:
        self.host, self.port, self.user, self.password, self.timeout, self.auth_pref = host, port, user, password, timeout, auth
        self.sock: socket.socket | None = None
        self.cseq = 0
        self.nc = 0
        self.challenge: dict | None = None
        self.basic = auth == "basic" and user is not None  # Basic is sent pre-emptively, as many camera clients do
        self.session: str | None = None
        self.buf = b""
        self.steps: list[dict] = []
        self.reconnects = 0
        self._connect()

    def _connect(self) -> None:
        if self.sock is not None:
            try:
                self.sock.close()
            except OSError:
                pass
        self.sock = socket.create_connection((self.host, self.port), timeout=self.timeout)
        self.local_addr = "%s:%d" % self.sock.getsockname()[:2]
        self.peer_addr = "%s:%d" % self.sock.getpeername()[:2]
        self.buf = b""

    def close(self) -> None:
        if self.sock is not None:
            try:
                self.sock.close()
            except OSError:
                pass
            self.sock = None

    def __enter__(self) -> "RtspClient":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def url(self, path: str) -> str:
        return f"rtsp://{self.host}:{self.port}/{path.lstrip('/')}"

    def _authorization(self, method: str, uri: str) -> str | None:
        if self.user is None:
            return None
        if self.challenge is not None:
            self.nc += 1
            return digest_authorization(self.challenge, self.user, self.password or "", method, uri, self.nc)
        if self.basic:
            return "Basic " + base64.b64encode(f"{self.user}:{self.password or ''}".encode()).decode()
        return None

    def send_request(self, method: str, uri: str, headers: dict | None = None) -> int:
        """Send one request without waiting for the answer; returns its CSeq."""
        self.cseq += 1
        h = {"CSeq": str(self.cseq), "User-Agent": "aiv-spike"}
        if self.session:
            h["Session"] = self.session
        a = self._authorization(method, uri)
        if a:
            h["Authorization"] = a
        h.update(headers or {})
        msg = f"{method} {uri} RTSP/1.0\r\n" + "".join(f"{k}: {v}\r\n" for k, v in h.items()) + "\r\n"
        self.sock.sendall(msg.encode("utf-8"))
        return self.cseq

    def _recv(self) -> None:
        chunk = self.sock.recv(65536)
        if not chunk:
            raise ConnectionError("connection closed by server")
        self.buf += chunk

    def next_message(self) -> tuple:
        """Block for the next message: ("rtp", channel, payload) for an interleaved frame or ("rtsp", response)."""
        while True:
            if self.buf[:1] == b"$":
                if len(self.buf) >= 4:
                    n = struct.unpack(">H", self.buf[2:4])[0]
                    if len(self.buf) >= 4 + n:
                        ch, data = self.buf[1], self.buf[4:4 + n]
                        self.buf = self.buf[4 + n:]
                        return ("rtp", ch, data)
                self._recv()
                continue
            i = self.buf.find(b"\r\n\r\n")
            if i < 0:
                self._recv()
                continue
            lines = self.buf[:i].decode("utf-8", errors="replace").split("\r\n")
            hdrs: list[tuple[str, str]] = []
            for line in lines[1:]:
                k, _, v = line.partition(":")
                hdrs.append((k.strip().lower(), v.strip()))
            length = int(next((v for k, v in hdrs if k == "content-length"), "0") or 0)
            while len(self.buf) < i + 4 + length:
                self._recv()
            body = self.buf[i + 4:i + 4 + length].decode("utf-8", errors="replace")
            self.buf = self.buf[i + 4 + length:]
            m = re.match(r"RTSP/1\.0 (\d{3}) ?(.*)", lines[0])
            return ("rtsp", {"status": int(m.group(1)) if m else None, "reason": m.group(2) if m else lines[0],
                             "headers": {k: v for k, v in hdrs}, "www_authenticate": [v for k, v in hdrs if k == "www-authenticate"],
                             "body": body})

    def _exchange(self, method: str, uri: str, headers: dict | None) -> dict:
        self.send_request(method, uri, headers)
        while True:
            kind, *rest = self.next_message()
            if kind == "rtsp":
                r = rest[0]
                self.steps.append({"method": method, "status": r["status"], "reason": r["reason"], "www_authenticate": r["www_authenticate"]})
                return r

    def request(self, method: str, uri: str, headers: dict | None = None) -> dict:
        """Send a request; on the first 401 answer the challenge (Digest MD5 by default) once, as a camera client would."""
        r = self._exchange(method, uri, headers)
        if r["status"] == 401 and self.user is not None and self.challenge is None and not self.basic:
            chals = r["www_authenticate"]
            md5 = [c for c in chals if c.lower().startswith("digest") and _digest_params(c).get("algorithm", "MD5").upper() == "MD5"]
            if self.auth_pref == "digest" and md5:
                self.challenge = _digest_params(md5[0])
            else:
                return r
            try:
                r = self._exchange(method, uri, headers)
            except (ConnectionError, OSError):
                self.reconnects += 1  # some servers close after a challenge: retry once on a fresh connection
                self._connect()
                r = self._exchange(method, uri, headers)
        return r

    def read_video(self, path: str, duration_s: float, keepalive_s: float = 10.0, stop=None) -> dict:
        """DESCRIBE, SETUP (RTP/AVP/TCP interleaved) and PLAY the first video track, then time every frame for duration_s.

        A frame ends on the RTP marker bit; its arrival time is time.monotonic() relative to the first packet read
        after PLAY. stop() can end the read early. Returns per-frame arrival times, RTP timestamps and IDR flags.
        """
        out: dict = {"path": path, "ok": False, "error": None}
        url = self.url(path)
        d = self.request("DESCRIBE", url, {"Accept": "application/sdp"})
        out["describe_status"] = d["status"]
        if d["status"] != 200:
            out["error"] = f"DESCRIBE {d['status']} {d['reason']}"
            out["steps"] = self.steps
            return out
        base = d["headers"].get("content-base") or (url + "/")
        v = parse_sdp_video(d["body"])
        out["sdp_video"] = v
        ctrl = v["control"] or "*"
        track = base if ctrl == "*" else (ctrl if ctrl.startswith("rtsp://") else base.rstrip("/") + "/" + ctrl)
        s = self.request("SETUP", track, {"Transport": "RTP/AVP/TCP;unicast;interleaved=0-1"})
        out["setup_status"], out["setup_transport"] = s["status"], s["headers"].get("transport")
        if s["status"] != 200:
            out["error"] = f"SETUP {s['status']} {s['reason']}"
            out["steps"] = self.steps
            return out
        self.session = s["headers"].get("session", "").split(";")[0].strip() or None
        p = self.request("PLAY", base, {"Range": "npt=0.000-"})
        out["play_status"] = p["status"]
        if p["status"] != 200:
            out["error"] = f"PLAY {p['status']} {p['reason']}"
            out["steps"] = self.steps
            return out
        arrival: list[float] = []
        rtp_ts: list[int] = []
        idr: list[int] = []
        packets = nbytes = rtcp = bad = lost = max_pkt = 0
        seq_prev = None
        key_in_au = False
        ka_status: list = []
        self.sock.settimeout(0.5)
        t0 = None
        start = time.monotonic()
        end = start + duration_s
        next_ka = start + keepalive_s
        try:
            while time.monotonic() < end and not (stop and stop()):
                if time.monotonic() >= next_ka:
                    self.send_request("OPTIONS", base)
                    next_ka += keepalive_s
                try:
                    msg = self.next_message()
                except socket.timeout:
                    continue
                now = time.monotonic()
                if msg[0] == "rtsp":
                    ka_status.append(msg[1]["status"])
                    continue
                ch, data = msg[1], msg[2]
                if ch % 2 == 1:
                    rtcp += 1
                    continue
                if len(data) < 12 or data[0] >> 6 != 2:
                    bad += 1
                    continue
                if t0 is None:
                    t0 = now
                packets += 1
                nbytes += len(data)
                max_pkt = max(max_pkt, len(data))
                seq, ts = struct.unpack(">HI", data[2:8])
                if seq_prev is not None:
                    d_seq = (seq - seq_prev) & 0xFFFF
                    if 1 < d_seq < 0x8000:
                        lost += d_seq - 1
                seq_prev = seq
                hdr = 12 + 4 * (data[0] & 0x0F)
                if data[0] & 0x10 and len(data) >= hdr + 4:
                    hdr += 4 + 4 * struct.unpack(">H", data[hdr + 2:hdr + 4])[0]
                if _h264_is_idr(data[hdr:]):
                    key_in_au = True
                if data[1] & 0x80:
                    if key_in_au:
                        idr.append(len(arrival))
                    arrival.append(round(now - t0, 6))
                    rtp_ts.append(ts)
                    key_in_au = False
            out["ok"] = True
        except (ConnectionError, OSError) as e:
            out["error"] = f"{type(e).__name__}: {e}"
        finally:
            out["read_s"] = round(time.monotonic() - start, 3)
            try:
                self.sock.settimeout(2.0)
                self.send_request("TEARDOWN", base)
            except OSError:
                pass
        out.update({"frames": len(arrival), "arrival_s": arrival, "rtp_ts": rtp_ts, "idr_frame_index": idr, "packets": packets,
                    "max_rtp_packet_bytes": max_pkt,
                    "bytes": nbytes, "rtcp_packets": rtcp, "bad_packets": bad, "seq_lost": lost, "keepalive_statuses": sorted(set(ka_status)),
                    "steps": self.steps, "local": self.local_addr, "peer": self.peer_addr})
        return out


def rtsp_describe(host: str, port: int, path: str, user: str | None = None, password: str | None = None,
                  timeout: float = 10.0, auth: str = "digest") -> dict:
    """DESCRIBE rtsp://host:port/path; on 401 answer the challenge once. Returns the status of each step and the SDP."""
    out: dict = {"url_host": f"{host}:{port}", "path": path}
    t = time.monotonic()
    try:
        with RtspClient(host, port, user, password, timeout, auth) as c:
            r = c.request("DESCRIBE", c.url(path), {"Accept": "application/sdp"})
            out.update({"status": r["status"], "steps": c.steps, "sdp": r["body"] if r["status"] == 200 else "",
                        "auth_used": "digest" if c.challenge else ("basic" if c.basic else None), "reconnects": c.reconnects,
                        "local": c.local_addr, "peer": c.peer_addr})
    except (ConnectionError, OSError) as e:
        out.update({"status": None, "error": f"{type(e).__name__}: {e}"})
    out["elapsed_s"] = round(time.monotonic() - t, 3)
    return out


def rtp_frame_analysis(r: dict, clock_hz: int = 90000, nominal_fps: float | None = None) -> dict:
    """Arrival-gap and RTP-timestamp statistics for RtspClient.read_video() output."""
    arr = r.get("arrival_s") or []
    ts = r.get("rtp_ts") or []
    out = {"wall": gap_stats(arr)}
    if len(ts) >= 2:
        unwrapped = [0]
        for a, b in zip(ts, ts[1:]):
            d = (b - a) & 0xFFFFFFFF
            unwrapped.append(unwrapped[-1] + (d - (1 << 32) if d >= (1 << 31) else d))
        steps = [b - a for a, b in zip(unwrapped, unwrapped[1:])]
        hist: dict[str, int] = {}
        for s in steps:
            k = f"{s / clock_hz:.3f}"
            hist[k] = hist.get(k, 0) + 1
        media_span = unwrapped[-1] / clock_hz
        out["media"] = {"span_s": round(media_span, 3), "max_step_s": round(max(steps) / clock_hz, 4),
                        "min_step_s": round(min(steps) / clock_hz, 4), "backwards_or_zero": sum(s <= 0 for s in steps),
                        "steps_over_2s": sum(s > 2 * clock_hz for s in steps),
                        "step_histogram_s": dict(sorted(hist.items(), key=lambda kv: -kv[1])[:8])}
        if arr and arr[-1] > 0:
            out["media_over_wall"] = round(media_span / (arr[-1] - arr[0]), 4) if arr[-1] > arr[0] else None
        if nominal_fps:
            nominal = clock_hz / nominal_fps
            out["media"]["off_nominal_steps"] = sum(abs(s - nominal) > nominal * 0.1 for s in steps)
    idr = r.get("idr_frame_index") or []
    out["idr_count"] = len(idr)
    out["idr_intervals_frames"] = sorted({b - a for a, b in zip(idr, idr[1:])})
    return out


# ---------------------------------------------------------------------------------------------------------------
# sockets and gap analysis


def process_sockets(pid: int) -> dict:
    """TCP listeners and UDP sockets owned by pid (and its children)."""
    pids = [pid]
    try:
        pids += [c.pid for c in psutil.Process(pid).children(recursive=True)]
    except psutil.Error:
        pass
    tcp, udp = set(), set()
    for c in psutil.net_connections(kind="inet"):
        if c.pid not in pids or not c.laddr:
            continue
        if c.type == socket.SOCK_STREAM and c.status == psutil.CONN_LISTEN:
            tcp.add(f"{c.laddr.ip}:{c.laddr.port}")
        elif c.type == socket.SOCK_DGRAM:
            udp.add(f"{c.laddr.ip}:{c.laddr.port}")
    return {"tcp_listen": sorted(tcp), "udp": sorted(udp)}


def listeners_on_ports(ports: list[int]) -> list[str]:
    """Any TCP listener or UDP socket on the given local ports, system-wide (for the clean-up check)."""
    hits = []
    for c in psutil.net_connections(kind="inet"):
        if not c.laddr or c.laddr.port not in ports:
            continue
        if (c.type == socket.SOCK_STREAM and c.status == psutil.CONN_LISTEN) or c.type == socket.SOCK_DGRAM:
            hits.append(f"{'tcp' if c.type == socket.SOCK_STREAM else 'udp'} {c.laddr.ip}:{c.laddr.port} pid={c.pid}")
    return hits


def tool_processes(names: tuple[str, ...] = ("mediamtx.exe", "ffmpeg.exe", "ffprobe.exe")) -> list[str]:
    out = []
    for p in psutil.process_iter(["name", "pid", "exe"]):
        try:
            if (p.info["name"] or "").lower() in names and str(ROOT).lower() in (p.info["exe"] or "").lower():
                out.append(f"{p.info['name']} pid={p.info['pid']}")
        except psutil.Error:
            pass
    return out


def parse_framemd5(path: Path) -> list[tuple[float, str]]:
    """Parse an FFmpeg framemd5 file: returns [(pts_seconds, md5)] for stream 0."""
    tb = None
    frames = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith("#tb 0:"):
            num, den = line.split(":", 1)[1].strip().split("/")
            tb = int(num) / int(den)
        elif line and not line.startswith("#"):
            parts = [x.strip() for x in line.split(",")]
            if len(parts) >= 6 and parts[0] == "0" and tb is not None:
                frames.append((int(parts[2]) * tb, parts[5]))
    return frames


def loop_period_stats(md5s: list[str], period: int) -> dict:
    """For decoded frames of a looping clip: does the picture sequence repeat exactly every `period` frames?"""
    pairs = max(0, len(md5s) - period)
    mismatches = sum(md5s[i] != md5s[i + period] for i in range(pairs))
    first = md5s[0] if md5s else None
    return {"decoded": len(md5s), "unique_pictures": len(set(md5s)), "period_frames": period, "pairs_checked": pairs,
            "period_mismatches": mismatches, "first_picture_seen_at": [i for i, h in enumerate(md5s) if h == first][:10],
            "wraps_observed": max(0, (len(md5s) - 1) // period) if md5s else 0}


def gap_stats(times: list[float]) -> dict:
    """Inter-arrival statistics for a sorted list of times (seconds)."""
    if len(times) < 2:
        return {"frames": len(times), "span_s": 0.0, "max_gap_s": None, "gaps_over_2s": None}
    gaps = [b - a for a, b in zip(times, times[1:])]
    sg = sorted(gaps)

    def pct(q: float) -> float:
        return round(sg[min(len(sg) - 1, int(q * (len(sg) - 1) + 0.5))], 4)
    return {"frames": len(times), "span_s": round(times[-1] - times[0], 3), "max_gap_s": round(max(gaps), 4),
            "p50_gap_s": pct(0.5), "p99_gap_s": pct(0.99), "gaps_over_0_5s": sum(g > 0.5 for g in gaps),
            "gaps_over_2s": sum(g > 2.0 for g in gaps), "non_increasing": sum(g <= 0 for g in gaps),
            "mean_fps": round((len(times) - 1) / (times[-1] - times[0]), 3) if times[-1] > times[0] else None}
