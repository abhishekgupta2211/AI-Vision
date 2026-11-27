"""Shared cloud/edge helpers for the Phase 0 spikes (P0-3a onwards; reused by P0-3b, P0-6 and P0-8).

Builds on media_helpers (processes, MediaMTX configs, the minimal RTSP client) and follows the same Phase 0 rules:
loopback listeners only, RTSP over TCP only, no trust-store or system changes, long-running tools through
media_helpers.Proc (log files, never pipes).

Contents:
- make_self_signed_cert / cert_sha256: a throwaway self-signed key and certificate made with Git's OpenSSL (never added to
  any trust store) and its SHA-256 fingerprint in the form MediaMTX's *Fingerprint options expect (lower-case hex of the
  DER bytes, no colons);
- cloud_config / edge_config / forward_path: loopback-only MediaMTX configs for the cloud node (RTSP 8554 private,
  RTSPS 8322, API 9997, metrics 9998, authMethod http) and the edge (RTSP 18554, API 19997, metrics 19998) whose paths
  pull a source and push it on with the native path-level `forward` setting;
- AuthHookStub: the MediaMTX authMethod=http endpoint stub on 127.0.0.1:8020; records every request and answers by mode;
- TlsRtspClient / tls_probe: media_helpers.RtspClient over TLS (RTSPS) with real certificate verification;
- StallingRtspsStub: a minimal RTSPS server that holds a UDP SETUP so that a client's UDP sockets can be observed;
- SocketSampler: samples the sockets of every process a spike started, to prove that RTSP uses TCP only;
- log_entries / rtsp_setups / summarise_setups: every SETUP request (Transport, User-Agent) in a MediaMTX debug log;
- api_items / api_post: MediaMTX control API helpers.

MediaMTX 1.21.4 facts found by spike P0-3a that these helpers encode (docs/adr/0004-media-server.md):
- the native forward's RTSPS client sends SRTP inside TLS (profile SAVP) and fails with 'short buffer' unless the edge's
  udpMaxPayloadSize is at least the source's largest RTP packet + 10 bytes (the SRTP auth tag); edge_config takes it;
- it always offers UDP first (binding UDP sockets on 0.0.0.0 and ::) and only then switches to TCP; no setting stops it;
- its debug log prints the publisher's user and password in clear text (MIKEY KeyMgmt header), so debug logging is for
  throwaway spike credentials only.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import socket
import ssl
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import psutil

import media_helpers as mh

ROOT = mh.ROOT
OPENSSL_EXE = Path(r"C:\Program Files\Git\usr\bin\openssl.exe")  # the OpenSSL bundled with Git (approved system tool)

CLOUD_RTSP = ("127.0.0.1", 8554)  # private, plain RTSP
CLOUD_RTSPS = ("127.0.0.1", 8322)
CLOUD_API = "127.0.0.1:9997"
CLOUD_METRICS = "127.0.0.1:9998"
EDGE_RTSP = ("127.0.0.1", 18554)
EDGE_API = "127.0.0.1:19997"
EDGE_METRICS = "127.0.0.1:19998"
HOOK_ADDR = ("127.0.0.1", 8020)
SPIKE_PORTS = [mh.MOCK_PORT, mh.MOCK_INNER_PORT, 29997, 8554, 8322, 9997, 9998, 18554, 19997, 19998, 8020]
LOCAL_ADMIN = {"user": "any", "pass": "", "ips": ["127.0.0.1", "::1"], "permissions": [{"action": "api"}, {"action": "metrics"}]}


def utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


# ---------------------------------------------------------------------------------------------------------------
# TLS


def openssl_version(log_dir: Path) -> str | None:
    rc, so, _ = mh.run_tool("openssl-version", [OPENSSL_EXE, "version"], log_dir, 30)
    return so.strip() or None


def cert_sha256(crt: Path) -> str:
    """SHA-256 of the certificate's DER bytes as lower-case hex without colons (the MediaMTX fingerprint format)."""
    return hashlib.sha256(ssl.PEM_cert_to_DER_cert(Path(crt).read_text(encoding="ascii"))).hexdigest()


def make_self_signed_cert(out_dir: Path, name: str, log_dir: Path, cn: str = "localhost",
                          san: str = "DNS:localhost,IP:127.0.0.1", days: int = 30) -> dict:
    """RSA-2048 key and self-signed SHA-256 certificate from Git's OpenSSL; returns paths, fingerprints and the x509 fields."""
    out_dir.mkdir(parents=True, exist_ok=True)
    key, crt = out_dir / f"{name}.key", out_dir / f"{name}.crt"
    for p in (key, crt):
        p.unlink(missing_ok=True)
    rc, _, err = mh.run_tool(f"openssl-req-{name}", [OPENSSL_EXE, "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-sha256",
                                                     "-days", str(days), "-keyout", key.as_posix(), "-out", crt.as_posix(),
                                                     "-subj", f"/CN={cn}", "-addext", f"subjectAltName={san}"], log_dir, 120)
    if rc != 0 or not crt.is_file() or not key.is_file():
        raise RuntimeError(f"openssl req failed rc={rc}: {err[-600:]}")
    rc, so, err = mh.run_tool(f"openssl-x509-{name}", [OPENSSL_EXE, "x509", "-in", crt.as_posix(), "-noout", "-subject", "-enddate",
                                                       "-ext", "subjectAltName,basicConstraints", "-fingerprint", "-sha256"], log_dir, 60)
    m = re.search(r"sha256 Fingerprint=([0-9A-Fa-f:]+)", so)
    subj = re.search(r"^subject=\s*(.+)$", so, re.M)
    end = re.search(r"^notAfter=(.+)$", so, re.M)
    san_m = re.search(r"Subject Alternative Name:\s*\n\s*(.+)", so)
    return {"key": key, "crt": crt, "sha256": cert_sha256(crt), "openssl_sha256": m.group(1).replace(":", "").lower() if m else None,
            "subject": subj.group(1).strip() if subj else None, "san": san_m.group(1).strip() if san_m else None,
            "not_after": end.group(1).strip() if end else None, "openssl_x509_text": so.strip(), "key_type": "RSA 2048"}


def tls_probe(host: str, port: int, server_hostname: str, cafile: Path | None = None, verify: bool = True, timeout: float = 5.0) -> dict:
    """One TLS handshake. verify=False reads the served certificate without checking it; verify=True checks it against
    cafile (or, with no cafile, against the Windows system store, which this project never changes)."""
    if verify:
        ctx = ssl.create_default_context(cafile=str(cafile)) if cafile else ssl.create_default_context()
    else:
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
    out: dict = {"server_hostname": server_hostname, "verify": verify, "cafile": cafile.name if cafile else ("system store" if verify else None)}
    try:
        with socket.create_connection((host, port), timeout=timeout) as raw, ctx.wrap_socket(raw, server_hostname=server_hostname) as s:
            der = s.getpeercert(binary_form=True)
            out.update({"ok": True, "tls_version": s.version(), "cipher": s.cipher()[0], "sha256": hashlib.sha256(der).hexdigest()})
    except (ssl.SSLError, OSError) as e:
        out.update({"ok": False, "error": f"{type(e).__name__}: {e}"})
    return out


class TlsRtspClient(mh.RtspClient):
    """media_helpers.RtspClient over TLS (rtsps://), verifying the server certificate against cafile and server_hostname.
    Basic auth is sent pre-emptively by default (RTSPS protects it)."""

    def __init__(self, host: str, port: int, user: str | None = None, password: str | None = None, *, cafile: Path | None = None,
                 server_hostname: str = "localhost", timeout: float = 10.0, auth: str = "basic") -> None:
        self.ctx = ssl.create_default_context(cafile=str(cafile)) if cafile else ssl.create_default_context()
        self.server_hostname = server_hostname
        self.tls_version = self.cipher = self.peer_sha256 = None
        super().__init__(host, port, user, password, timeout, auth)

    def _connect(self) -> None:
        if self.sock is not None:
            try:
                self.sock.close()
            except OSError:
                pass
        raw = socket.create_connection((self.host, self.port), timeout=self.timeout)
        try:
            self.sock = self.ctx.wrap_socket(raw, server_hostname=self.server_hostname)
        except (ssl.SSLError, OSError):
            raw.close()
            raise
        self.local_addr = "%s:%d" % self.sock.getsockname()[:2]
        self.peer_addr = "%s:%d" % self.sock.getpeername()[:2]
        self.tls_version, self.cipher = self.sock.version(), self.sock.cipher()[0]
        self.peer_sha256 = hashlib.sha256(self.sock.getpeercert(binary_form=True)).hexdigest()
        self.buf = b""

    def url(self, path: str) -> str:
        return f"rtsps://{self.host}:{self.port}/{path.lstrip('/')}"


class StallingRtspsStub:
    """A minimal RTSPS server (loopback only) for observing a publishing client: OPTIONS and ANNOUNCE get 200, a SETUP
    that offers UDP (client_port) is held for stall_s seconds before 461 Unsupported Transport, a TCP SETUP and RECORD get
    200 and the media is discarded. While the UDP SETUP is held the client's UDP sockets exist and can be sampled."""

    def __init__(self, host: str, port: int, crt: Path, key: Path, stall_s: float = 4.0) -> None:
        self.ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.ctx.load_cert_chain(str(crt), str(key))
        self.stall_s = stall_s
        self.events: list[dict] = []
        self.t0 = time.monotonic()
        self._stop = threading.Event()
        self.ls = socket.create_server((host, port))
        self.ls.settimeout(0.5)
        self._t = threading.Thread(target=self._loop, daemon=True, name="stalling-rtsps")
        self._t.start()

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                c, _ = self.ls.accept()
            except (socket.timeout, OSError):
                continue
            threading.Thread(target=self._serve, args=(c,), daemon=True).start()

    def _serve(self, raw: socket.socket) -> None:
        try:
            c = self.ctx.wrap_socket(raw, server_side=True)
            c.settimeout(15)
            buf = b""
            while not self._stop.is_set():
                while b"\r\n\r\n" not in buf:
                    d = c.recv(65536)
                    if not d:
                        return
                    buf += d
                head, buf = buf.split(b"\r\n\r\n", 1)
                lines = head.decode(errors="replace").split("\r\n")
                hd = {k.strip().lower(): v.strip() for k, _, v in (ln.partition(":") for ln in lines[1:])}
                n = int(hd.get("content-length", "0") or 0)
                while len(buf) < n:
                    buf += c.recv(65536)
                buf = buf[n:]
                method, cseq, tr = lines[0].split(" ")[0], hd.get("cseq", "0"), hd.get("transport", "")
                self.events.append({"t": round(time.monotonic() - self.t0, 3), "method": method, "transport": tr})
                if method == "SETUP" and "client_port" in tr:
                    time.sleep(self.stall_s)
                    c.sendall(f"RTSP/1.0 461 Unsupported Transport\r\nCSeq: {cseq}\r\n\r\n".encode())
                elif method == "SETUP":
                    c.sendall(f"RTSP/1.0 200 OK\r\nCSeq: {cseq}\r\nSession: 12345678\r\nTransport: {tr}\r\n\r\n".encode())
                elif method == "OPTIONS":
                    c.sendall(f"RTSP/1.0 200 OK\r\nCSeq: {cseq}\r\nPublic: OPTIONS, ANNOUNCE, SETUP, RECORD, TEARDOWN\r\n\r\n".encode())
                else:
                    c.sendall(f"RTSP/1.0 200 OK\r\nCSeq: {cseq}\r\nSession: 12345678\r\n\r\n".encode())
                    if method == "RECORD":
                        while not self._stop.is_set() and c.recv(65536):
                            pass
                        return
        except (OSError, ssl.SSLError):
            return

    def close(self) -> None:
        self._stop.set()
        try:
            self.ls.close()
        except OSError:
            pass
        self._t.join(3)


# ---------------------------------------------------------------------------------------------------------------
# MediaMTX configs and API


def cloud_config(*, log_file: Path, key: Path, crt: Path, hook_url: str, paths: dict | None = None, log_level: str = "info",
                 hook_exclude: tuple[dict, ...] = ({"action": "api"}, {"action": "metrics"})) -> dict:
    """Cloud node: plain RTSP on 127.0.0.1:8554 (private) and RTSPS on 127.0.0.1:8322 (rtspEncryption optional), TCP only,
    Basic only (the only RTSP scheme an HTTP hook can check), API 9997 and metrics 9998 (excluded from the hook, loopback
    only), authMethod http to hook_url. Every other server is off (media_helpers.mediamtx_config)."""
    return mh.mediamtx_config(
        rtsp_address=f"{CLOUD_RTSP[0]}:{CLOUD_RTSP[1]}", log_file=log_file, users=[], api_address=CLOUD_API,
        metrics_address=CLOUD_METRICS, rtsp_auth_methods=["basic"], paths=paths if paths is not None else {"all_others": {}},
        extra={"logLevel": log_level, "rtspEncryption": "optional", "rtspsAddress": f"{CLOUD_RTSPS[0]}:{CLOUD_RTSPS[1]}",
               "rtspServerKey": Path(key).as_posix(), "rtspServerCert": Path(crt).as_posix(),
               "authMethod": "http", "authHTTPAddress": hook_url, "authHTTPExclude": [dict(x) for x in hook_exclude]})


def forward_path(source_url: str, dest_url: str, fingerprint: str | None = None) -> dict:
    """An edge path that always pulls source_url (over TCP, from pathDefaults) and pushes it on with the native
    path-level `forward` list (MediaMTX 1.21.4 reference config: forward[].dest, forward[].destFingerprint)."""
    fw: dict = {"dest": dest_url}
    if fingerprint:
        fw["destFingerprint"] = fingerprint
    return {"source": source_url, "sourceOnDemand": False, "forward": [fw]}


def edge_config(*, log_file: Path, paths: dict, log_level: str = "info", udp_max_payload_size: int | None = None,
                extra_users: list[dict] | None = None) -> dict:
    """Edge node: RTSP 127.0.0.1:18554 (only extra_users may read or publish there), API 19997 and metrics 19998 for
    localhost only. udp_max_payload_size (MediaMTX default 1452) must be >= the source's largest RTP packet + 10 for an
    RTSPS forward (see the module docstring)."""
    extra: dict = {"logLevel": log_level}
    if udp_max_payload_size:
        extra["udpMaxPayloadSize"] = udp_max_payload_size
    return mh.mediamtx_config(rtsp_address=f"{EDGE_RTSP[0]}:{EDGE_RTSP[1]}", log_file=log_file,
                              users=[dict(LOCAL_ADMIN)] + list(extra_users or []), api_address=EDGE_API,
                              metrics_address=EDGE_METRICS, paths=paths, extra=extra)


def ffmpeg_pump_command(run_dir: Path, src_url: str, dest_url: str, extra_out: list[str] | None = None) -> str:
    """The FFmpeg pump as a MediaMTX runOnAvailable command (-rtsp_transport tcp -an -c copy to an RTSPS target).
    MediaMTX splits the command itself and treats backslashes as escapes, so the executable is given as a forward-slash
    path relative to MediaMTX's working directory (run_dir), which also avoids the space in the project path."""
    rel = os.path.relpath(mh.FFMPEG_EXE, run_dir).replace("\\", "/")
    if " " in rel:
        raise ValueError(f"relative FFmpeg path contains a space: {rel}")
    args = [rel, "-hide_banner", "-nostdin", "-loglevel", "warning", "-rtsp_transport", "tcp", "-i", src_url,
            "-map", "0:v:0", "-an", "-c", "copy", "-f", "rtsp", "-rtsp_transport", "tcp", *(extra_out or []), dest_url]
    return " ".join(args)


def api_items(api_base: str, endpoint: str) -> list[dict]:
    """All items of a paginated MediaMTX v3 list endpoint, e.g. /v3/rtspssessions/list."""
    items, page = [], 0
    while True:
        d = mh.api_get(api_base, f"{endpoint}?page={page}&itemsPerPage=100")
        items += d.get("items", [])
        page += 1
        if page >= int(d.get("pageCount", 1) or 1):
            return items


def api_post(api_base: str, path: str, timeout: float = 5.0) -> int:
    req = urllib.request.Request(api_base.rstrip("/") + path, data=b"", method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code


def http_text(url: str, timeout: float = 5.0) -> tuple[int, str]:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return r.status, r.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        return e.code, ""


# ---------------------------------------------------------------------------------------------------------------
# HTTP auth hook stub


class AuthHookStub:
    """MediaMTX authMethod=http endpoint stub (stdlib ThreadingHTTPServer in a thread, 127.0.0.1:8020).

    MediaMTX POSTs a JSON body for every authentication. The stub records each request (raw body, parsed JSON, headers,
    arrival time, mode) and answers by mode:
      policy          200 when (user, password, action, path) matches an allow rule, else 401 (empty bodies)
      200-empty       200 with an empty body, whatever the request
      200-malformed   200 with a body that is not JSON
      200-json-deny   200 with {"allow": false} in the body
      204             204 No Content
      401, 403, 500   that status with an empty body, whatever the request
      drop            read the request, then close the connection with no response at all
      slow            wait slow_s, then answer as policy
    """

    MODES = ("policy", "200-empty", "200-malformed", "200-json-deny", "204", "401", "403", "500", "drop", "slow")

    def __init__(self, allow: list[dict], log_path: Path, host: str = HOOK_ADDR[0], port: int = HOOK_ADDR[1]) -> None:
        self.allow, self.log_path, self.host, self.port = allow, log_path, host, port
        self.mode = "policy"
        self.slow_s = 3.0
        self.records: list[dict] = []
        self.t0 = time.monotonic()
        self._lock = threading.Lock()
        self.server: ThreadingHTTPServer | None = None
        self.thread: threading.Thread | None = None
        self.starts = 0

    # lifecycle
    def start(self) -> None:
        stub = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            server_version = "aiv-hook-stub/1"
            sys_version = ""

            def log_message(self, fmt: str, *args) -> None:
                stub._log(f"{self.address_string()} {fmt % args}")

            def read_body(self) -> bytes:
                if "chunked" in (self.headers.get("Transfer-Encoding") or "").lower():
                    out = b""
                    while True:
                        size = int((self.rfile.readline().split(b";")[0].strip() or b"0"), 16)
                        if size == 0:
                            while self.rfile.readline() not in (b"\r\n", b"\n", b""):
                                pass
                            return out
                        out += self.rfile.read(size)
                        self.rfile.readline()
                n = int(self.headers.get("Content-Length") or 0)
                return self.rfile.read(n) if n > 0 else b""

            def do_POST(self) -> None:
                stub._handle(self)

            def do_GET(self) -> None:
                stub._handle(self)

        self.server = ThreadingHTTPServer((self.host, self.port), Handler)
        self.server.daemon_threads = True
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.2}, daemon=True, name="auth-hook")
        self.thread.start()
        self.starts += 1

    def stop(self) -> None:
        if self.server is not None:
            self.server.shutdown()
            self.server.server_close()
            if self.thread is not None:
                self.thread.join(5)
            self.server = None

    @property
    def running(self) -> bool:
        return self.server is not None

    def set_mode(self, mode: str) -> None:
        if mode not in self.MODES:
            raise ValueError(mode)
        with self._lock:
            self.mode = mode

    # behaviour
    def allowed(self, j) -> bool:
        if not isinstance(j, dict):
            return False
        for r in self.allow:
            if (j.get("user") == r["user"] and j.get("password") == r["password"] and j.get("action") in r["actions"]
                    and re.fullmatch(r.get("path", ".*"), j.get("path") or "")):
                return True
        return False

    def _log(self, line: str) -> None:
        with self._lock:
            with open(self.log_path, "a", encoding="utf-8") as f:
                f.write(f"{utc()} {line}\n")

    def _handle(self, h: BaseHTTPRequestHandler) -> None:
        t = time.monotonic()
        raw = h.read_body()
        try:
            j, jerr = json.loads(raw.decode("utf-8")), None
        except (ValueError, UnicodeDecodeError) as e:
            j, jerr = None, f"{type(e).__name__}: {e}"
        with self._lock:
            mode = self.mode
            rec = {"seq": len(self.records) + 1, "t": round(t - self.t0, 3), "utc": utc(), "method": h.command, "url_path": h.path,
                   "headers": {k: v for k, v in h.headers.items()}, "body_raw": raw.decode("utf-8", errors="replace"),
                   "json": j, "json_error": jerr, "mode": mode, "peer": f"{h.client_address[0]}:{h.client_address[1]}"}
            self.records.append(rec)
        if mode == "drop":
            rec["response"] = {"status": None, "note": "connection closed without any HTTP response"}
            h.close_connection = True
            try:
                h.connection.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            return
        if mode == "slow":
            time.sleep(self.slow_s)
        if h.command != "POST":
            status, body = 405, b""
        elif mode in ("policy", "slow"):
            status, body = (200 if self.allowed(j) else 401), b""
        elif mode == "200-empty":
            status, body = 200, b""
        elif mode == "200-malformed":
            status, body = 200, b"{not json"
        elif mode == "200-json-deny":
            status, body = 200, b'{"allow": false, "error": "denied by stub"}'
        elif mode == "204":
            status, body = 204, b""
        else:
            status, body = int(mode), b""
        rec["response"] = {"status": status, "body": body.decode(), "after_s": round(time.monotonic() - t, 3)}
        h.send_response(status)
        if status != 204:
            h.send_header("Content-Type", "application/json" if body.startswith(b"{") else "text/plain; charset=utf-8")
            h.send_header("Content-Length", str(len(body)))
        h.end_headers()
        if body:
            h.wfile.write(body)

    def dump(self, path: Path) -> None:
        """Full records (including passwords) for the git-ignored run folder only."""
        with self._lock:
            path.write_bytes(json.dumps(self.records, indent=1, default=str).encode("utf-8"))


# ---------------------------------------------------------------------------------------------------------------
# socket sampling


class SocketSampler:
    """Samples psutil.net_connections every `interval` seconds for every live process started through media_helpers
    (MediaMTX, FFmpeg, ffprobe, openssl), any other mediamtx/ffmpeg/ffprobe under the project folder, and `extra` pids
    (the spike's own python). Records every UDP socket seen, TCP listeners and TCP connections to the spike's server ports.
    Sampling cannot see a socket that lives shorter than one interval; pair it with server-side transport evidence."""

    def __init__(self, interval: float = 0.1, extra: dict[int, str] | None = None) -> None:
        self.interval = interval
        self.extra = dict(extra or {})
        self.samples = 0
        self.errors = 0
        self.udp: dict[tuple[str, str], float] = {}
        self.listen: dict[str, set[str]] = {}
        self.remote: dict[str, set[str]] = {}
        self.names: set[str] = set()
        self.sample_ms: list[float] = []
        self._stop = threading.Event()
        self._t: threading.Thread | None = None
        self.t0 = 0.0

    def start(self) -> None:
        self.t0 = time.monotonic()
        self._t = threading.Thread(target=self._run, daemon=True, name="socket-sampler")
        self._t.start()

    def stop(self) -> None:
        self._stop.set()
        if self._t is not None:
            self._t.join(10)

    @staticmethod
    def _sweep() -> dict[int, str]:
        """Tool processes not started through media_helpers (e.g. an FFmpeg pump started by MediaMTX runOnAvailable),
        labelled with the tracked parent that started them."""
        out = {}
        root = str(ROOT).lower()
        tracked = {p.pid: p.name for p in list(mh._PROCS)}
        for p in psutil.process_iter(["name", "pid", "exe", "ppid"]):
            try:
                n = (p.info["name"] or "").lower()
                if n in ("mediamtx.exe", "ffmpeg.exe", "ffprobe.exe") and root in (p.info["exe"] or "").lower() and p.info["pid"] not in tracked:
                    parent = tracked.get(p.info["ppid"])
                    out[p.info["pid"]] = f"{n}(child of {parent})" if parent else f"{n}(untracked)"
            except psutil.Error:
                pass
        return out

    def _run(self) -> None:
        swept: dict[int, str] = {}
        last_sweep = 0.0
        while not self._stop.is_set():
            t = time.monotonic()
            if t - last_sweep > 2.0:
                swept, last_sweep = self._sweep(), t
            pids = dict(swept)
            pids.update({p.pid: p.name for p in list(mh._PROCS) if p.popen.poll() is None})
            pids.update(self.extra)
            try:
                conns = psutil.net_connections(kind="inet")
            except (psutil.Error, OSError):
                self.errors += 1
                self._stop.wait(self.interval)
                continue
            for c in conns:
                name = pids.get(c.pid)
                if name is None or not c.laddr:
                    continue
                self.names.add(name)
                la = f"{c.laddr.ip}:{c.laddr.port}"
                if c.type == socket.SOCK_DGRAM:
                    self.udp.setdefault((name, la), round(t - self.t0, 3))
                elif c.status == psutil.CONN_LISTEN:
                    self.listen.setdefault(name, set()).add(la)
                elif c.raddr and c.raddr.port in SPIKE_PORTS:
                    self.remote.setdefault(name, set()).add(f"{c.raddr.ip}:{c.raddr.port}")
            self.samples += 1
            self.sample_ms.append((time.monotonic() - t) * 1000)
            self._stop.wait(max(0.0, self.interval - (time.monotonic() - t)))

    def summary(self) -> dict:
        ms = sorted(self.sample_ms) or [0.0]
        span = time.monotonic() - self.t0 if self.t0 else 0.0
        return {"samples": self.samples, "errors": self.errors, "span_s": round(span, 1), "interval_s": self.interval,
                "sample_cost_ms_p50": round(ms[len(ms) // 2], 1), "sample_cost_ms_max": round(ms[-1], 1),
                "processes_seen": sorted(self.names),
                "udp_sockets": [{"process": n, "laddr": a, "first_seen_s": t} for (n, a), t in sorted(self.udp.items())],
                "tcp_listen": {k: sorted(v) for k, v in sorted(self.listen.items())},
                "tcp_to_spike_ports": {k: sorted(v) for k, v in sorted(self.remote.items())}}


# ---------------------------------------------------------------------------------------------------------------
# log helpers


_ENTRY = re.compile(r"^\d{4}/\d\d/\d\d \d\d:\d\d:\d\d(?:\.\d+)? ", re.M)


def log_entries(log_text: str) -> list[str]:
    """Split a MediaMTX log into entries; at logLevel debug an RTSP request or response is one entry whose header lines
    follow the timestamped first line."""
    starts = [m.start() for m in _ENTRY.finditer(log_text)] + [len(log_text)]
    return [log_text[a:b].rstrip() for a, b in zip(starts, starts[1:])]


def is_tcp_transport(value: str) -> bool:
    v = value.upper()
    return "/TCP" in v.split(";")[0] and "CLIENT_PORT" not in v and "MULTICAST" not in v


def rtsp_setups(log_text: str, head_filter: str = "") -> list[dict]:
    """Every SETUP request ([c->s] SETUP ...) in a MediaMTX debug log whose first line contains head_filter, with its
    Transport and User-Agent headers and the logging context (e.g. '[RTSPS] [conn 127.0.0.1:50570]' or
    '[path cam1] [RTSPS dest 1 0f66a203]')."""
    out = []
    for e in log_entries(log_text):
        first, _, rest = e.partition("\n")
        if "[c->s] SETUP " not in first or head_filter not in first:
            continue
        hdr = {k.strip().lower(): v.strip() for k, _, v in (ln.partition(":") for ln in rest.splitlines() if ":" in ln)}
        ctx = re.sub(r"^\S+ \S+ \w+ ", "", first.split("[c->s]")[0]).strip()
        url = first.split("[c->s] SETUP ", 1)[1].split(" ")[0]
        out.append({"context": ctx, "url": url, "transport": hdr.get("transport", ""), "user_agent": hdr.get("user-agent", ""),
                    "tcp": is_tcp_transport(hdr.get("transport", ""))})
    return out


def summarise_setups(setups: list[dict]) -> dict:
    norm = sorted({re.sub(r"\d+", "N", x["transport"]) for x in setups})
    return {"setup_requests": len(setups), "tcp": sum(x["tcp"] for x in setups), "not_tcp": sum(not x["tcp"] for x in setups),
            "user_agents": sorted({x["user_agent"] for x in setups}), "transports": norm[:8]}


def log_lines(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8", errors="replace").splitlines() if path.is_file() else []


def proc_resources(pid: int, sample_s: float = 1.0) -> dict:
    try:
        p = psutil.Process(pid)
        p.cpu_percent(None)
        time.sleep(sample_s)
        mi = p.memory_info()
        return {"cpu_pct": p.cpu_percent(None), "private_mb": round(getattr(mi, "private", 0) / 1048576, 1),
                "rss_mb": round(mi.rss / 1048576, 1), "threads": p.num_threads()}
    except psutil.Error as e:
        return {"error": f"{type(e).__name__}: {e}"}

