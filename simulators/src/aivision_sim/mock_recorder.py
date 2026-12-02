"""Mock recorder (NVR simulator): one MediaMTX 1.21.4 instance that behaves like a Hikvision-style NVR on loopback.

- RTSP on 127.0.0.77:<port> (default 10654), TCP transport only, RTSP Digest (MD5) only, one read-only user with a random
  user name and password returned to the caller. Basic, UDP, RTMP, HLS, WebRTC, SRT, MoQ, metrics, pprof and playback
  are all switched off.
- Streaming/Channels/101 serves the 1280x720 main clip and Streaming/Channels/102 the 640x360 sub clip, both from
  'alwaysAvailable' file sources: an endless real-time loop with no publisher process.
- The MediaMTX control API listens on 127.0.0.1:<api-port> only, behind its own random Basic credentials.
- The generated MediaMTX config holds the reader password in clear (Digest needs it); it lives in the git-ignored run
  directory and is deleted when the recorder stops. Log files are kept for inspection.

CLI:  python -m aivision_sim.mock_recorder --port 10654 [--api-port 10697] [--log-level debug] [--duration 600]
It prints one JSON line with the address, user and password once the streams are ready, then runs until Ctrl+C, the
duration elapses or MediaMTX exits. The ports 10554 and 29997 are reserved for other components and are refused.
"""
from __future__ import annotations

import argparse
import base64
import ipaddress
import json
import re
import secrets
import socket
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

from aivision_sim import _paths
from aivision_sim._proc import ManagedProcess, wait_tcp
from aivision_sim.clips import CLIPS, ensure_clip

DEFAULT_HOST = "127.0.0.77"
DEFAULT_PORT = 10654
DEFAULT_API_PORT = 10697
RESERVED_PORTS = frozenset({10554, 29997})  # owned by the orchestrator's media stack
PATHS: dict[str, str] = {"Streaming/Channels/101": "main", "Streaming/Channels/102": "sub"}
VENDOR, MODEL, FIRMWARE = "Technobren Simulator", "MockNVR-MTX", "mediamtx-1.21.4"


class MockRecorderError(RuntimeError):
    pass


@dataclass
class MockRecorderInfo:
    host: str
    port: int
    api_port: int
    user: str
    password: str = field(repr=False)
    paths: dict
    run_dir: str
    log_file: str

    def as_dict(self, include_password: bool = True) -> dict:
        d = {"host": self.host, "port": self.port, "api": f"http://127.0.0.1:{self.api_port}", "user": self.user,
             "paths": self.paths, "run_dir": self.run_dir, "log_file": self.log_file,
             "vendor": VENDOR, "model": MODEL, "firmware": FIRMWARE}
        if include_password:
            d["password"] = self.password
        return d


def _check_loopback(host: str) -> str:
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        raise MockRecorderError(f"the mock recorder binds an IP literal only, not {host!r}")
    if not ip.is_loopback:
        raise MockRecorderError(f"the mock recorder binds loopback addresses only, not {host}")
    return str(ip)


def _check_port(port: int, what: str) -> int:
    if not (1024 <= int(port) <= 65535):
        raise MockRecorderError(f"{what} {port} is outside 1024-65535")
    if int(port) in RESERVED_PORTS:
        raise MockRecorderError(f"{what} {port} is reserved for another component (10554 and 29997 are not available)")
    return int(port)


def _port_in_use(host: str, port: int) -> bool:
    try:
        with socket.create_connection((host, port), timeout=0.5):
            return True
    except OSError:
        return False


class MockRecorder:
    """Start with start() or a with-block; stop() always stops MediaMTX and removes the config that holds the password."""

    def __init__(self, port: int = DEFAULT_PORT, *, host: str = DEFAULT_HOST, api_port: int = DEFAULT_API_PORT,
                 user: str | None = None, password: str | None = None, run_dir: Path | None = None,
                 log_level: str = "info", media_dir: Path | None = None) -> None:
        self.host = _check_loopback(host)
        self.port = _check_port(port, "RTSP port")
        self.api_port = _check_port(api_port, "API port")
        if self.api_port == self.port:
            raise MockRecorderError("the RTSP and API ports must differ")
        if log_level not in ("error", "warn", "info", "debug"):
            raise MockRecorderError("log level must be error, warn, info or debug")
        self.user = user or f"aivmock{secrets.token_hex(3)}"
        self.password = password or secrets.token_urlsafe(18)
        if not re.fullmatch(r"[A-Za-z0-9._-]{1,64}", self.user):
            raise MockRecorderError("the user name may contain letters, digits, '.', '_' and '-' only")
        self._api_user, self._api_password = f"api{secrets.token_hex(3)}", secrets.token_urlsafe(18)
        self.log_level = log_level
        self.media_dir = media_dir
        self.run_dir = Path(run_dir) if run_dir else _paths.SIM_DIR / f"mock-recorder-{self.host}-{self.port}"
        self.log_file = self.run_dir / "mediamtx.log"
        self.config_file = self.run_dir / "mediamtx.json"
        self.proc: ManagedProcess | None = None
        self.clips: dict[str, dict] = {}

    # ------------------------------------------------------------------------------------------------ lifecycle
    def start(self, timeout: float = 30.0) -> "MockRecorder":
        if self.proc is not None and self.proc.alive():
            return self
        if not _paths.MEDIAMTX_EXE.is_file():
            raise MockRecorderError(f"MediaMTX not found at {_paths.MEDIAMTX_EXE}")
        for h, p in ((self.host, self.port), ("127.0.0.1", self.api_port)):
            if _port_in_use(h, p):
                raise MockRecorderError(f"{h}:{p} is already in use")
        self.clips = {kind: ensure_clip(kind, self.media_dir) for kind in sorted(set(PATHS.values()))}
        self.run_dir.mkdir(parents=True, exist_ok=True)
        self.log_file.unlink(missing_ok=True)
        self.config_file.write_bytes(json.dumps(self._config(), indent=2).encode("utf-8"))  # JSON is valid YAML
        self.proc = ManagedProcess("mediamtx", [_paths.MEDIAMTX_EXE, self.config_file], self.run_dir, cwd=self.run_dir)
        try:
            if not wait_tcp(self.host, self.port, timeout, proc=self.proc):
                raise MockRecorderError(f"MediaMTX did not listen on {self.host}:{self.port}: {self.log_tail(1200)}")
            if not self.wait_ready(timeout):
                raise MockRecorderError(f"the mock recorder paths did not become ready: {self.log_tail(1200)}")
        except BaseException:
            self.stop()
            raise
        return self

    def stop(self) -> int | None:
        rc = None
        if self.proc is not None:
            rc = self.proc.stop()
            self.proc = None
        try:
            self.config_file.unlink(missing_ok=True)  # it holds the reader password in clear
        except OSError:
            pass
        return rc

    def __enter__(self) -> "MockRecorder":
        return self.start()

    def __exit__(self, *exc) -> None:
        self.stop()

    def alive(self) -> bool:
        return self.proc is not None and self.proc.alive()

    # ------------------------------------------------------------------------------------------------ config
    def _config(self) -> dict:
        users = [{"user": self.user, "pass": self.password, "ips": ["127.0.0.0/8"], "permissions": [{"action": "read", "path": ""}]},
                 {"user": self._api_user, "pass": self._api_password, "ips": ["127.0.0.1"], "permissions": [{"action": "api"}]}]
        paths = {p: {"alwaysAvailable": True, "alwaysAvailableFile": Path(self.clips[k]["path"]).as_posix()} for p, k in PATHS.items()}
        return {
            "logLevel": self.log_level, "logDestinations": ["file"], "logFile": self.log_file.as_posix(),
            "readTimeout": "10s", "writeTimeout": "10s",
            "authMethod": "internal", "authInternalUsers": users,
            "api": True, "apiAddress": f"127.0.0.1:{self.api_port}",
            "metrics": False, "pprof": False, "playback": False,
            "rtsp": True, "rtspTransports": ["tcp"], "rtspEncryption": "no", "rtspAddress": f"{self.host}:{self.port}",
            "rtspAuthMethods": ["digest"],
            "rtmp": False, "hls": False, "webrtc": False, "srt": False, "moq": False,
            "pathDefaults": {"rtspTransport": "tcp"},
            "paths": paths,
        }

    # ------------------------------------------------------------------------------------------------ inspection
    def info(self) -> MockRecorderInfo:
        paths = {p: {"profile": k, "width": CLIPS[k].width, "height": CLIPS[k].height, "fps": CLIPS[k].fps,
                     "url": self.url(p)} for p, k in PATHS.items()}
        return MockRecorderInfo(self.host, self.port, self.api_port, self.user, self.password, paths, str(self.run_dir), str(self.log_file))

    def url(self, path: str) -> str:
        """The stream URL without credentials (credentials are never put in URLs that may be logged)."""
        return f"rtsp://{self.host}:{self.port}/{path.lstrip('/')}"

    def api_get(self, path: str, timeout: float = 5.0) -> dict:
        req = urllib.request.Request(f"http://127.0.0.1:{self.api_port}{path}")
        token = base64.b64encode(f"{self._api_user}:{self._api_password}".encode()).decode()
        req.add_header("Authorization", f"Basic {token}")
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))

    def api_paths(self) -> list[dict]:
        items, page = [], 0
        while True:
            d = self.api_get(f"/v3/paths/list?page={page}&itemsPerPage=100")
            items += d.get("items", [])
            page += 1
            if page >= int(d.get("pageCount", 1) or 1):
                return items

    def wait_ready(self, timeout: float = 30.0) -> bool:
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if self.proc is not None and not self.proc.alive():
                return False
            try:
                ready = {it.get("name") for it in self.api_paths() if it.get("ready")}
                if set(PATHS) <= ready:
                    return True
            except (urllib.error.URLError, OSError, ValueError):
                pass
            time.sleep(0.3)
        return False

    def log_text(self) -> str:
        return self.log_file.read_text(encoding="utf-8", errors="replace") if self.log_file.is_file() else ""

    def log_tail(self, n: int = 4000) -> str:
        return self.log_text()[-n:]

    def rtsp_requests(self) -> list[dict]:
        """RTSP requests MediaMTX logged at debug level: [{'method', 'url', 'authorization': bool, 'conn'}].
        MediaMTX writes each client request as a '[c->s]' block; only debug level logs them."""
        out: list[dict] = []
        cur: dict | None = None
        for line in self.log_text().splitlines():
            m = re.search(r"\[conn ([^\]]+)\] \[c->s\] (\w+) (\S+) RTSP/1\.0", line)
            if m:
                cur = {"conn": m.group(1), "method": m.group(2), "url": m.group(3), "authorization": False}
                out.append(cur)
                continue
            if re.match(r"^\d{4}/\d\d/\d\d \d\d:\d\d:\d\d ", line):
                cur = None  # a new log record ends the request block
            elif cur is not None and line.strip().lower().startswith("authorization:"):
                cur["authorization"] = True
        return out

    def count_requests(self, method: str, with_authorization: bool | None = None) -> int:
        return sum(1 for r in self.rtsp_requests() if r["method"] == method.upper()
                   and (with_authorization is None or r["authorization"] == with_authorization))

    def auth_failures(self) -> int:
        """Credentialed requests MediaMTX rejected (logged at warn level and above, so at every useful log level)."""
        return sum(1 for ln in self.log_text().splitlines() if "WAR" in ln and "failed to authenticate" in ln)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m aivision_sim.mock_recorder", description=__doc__.split("\n\n")[0])
    ap.add_argument("--port", type=int, default=DEFAULT_PORT, help=f"RTSP port on the host address (default {DEFAULT_PORT})")
    ap.add_argument("--host", default=DEFAULT_HOST, help=f"loopback address to bind (default {DEFAULT_HOST})")
    ap.add_argument("--api-port", type=int, default=DEFAULT_API_PORT, help=f"MediaMTX API port on 127.0.0.1 (default {DEFAULT_API_PORT})")
    ap.add_argument("--user", help="reader user name (default: random)")
    ap.add_argument("--password-stdin", action="store_true", help="read the reader password from the first line of stdin (default: random)")
    ap.add_argument("--log-level", default="info", choices=["error", "warn", "info", "debug"])
    ap.add_argument("--run-dir", type=Path, help="working directory for the config and logs (default .local\\sim\\mock-recorder-<host>-<port>)")
    ap.add_argument("--duration", type=float, default=0, help="stop after this many seconds (default: run until Ctrl+C)")
    a = ap.parse_args(argv)
    password = None
    if a.password_stdin:
        password = sys.stdin.readline().rstrip("\r\n")
        if not password:
            print("no password on stdin", file=sys.stderr)
            return 2
    try:
        rec = MockRecorder(a.port, host=a.host, api_port=a.api_port, user=a.user, password=password, run_dir=a.run_dir,
                           log_level=a.log_level)
        rec.start()
    except MockRecorderError as e:
        print(json.dumps({"event": "error", "error": str(e)}), flush=True)
        return 1
    try:
        print(json.dumps({"event": "ready", **rec.info().as_dict(include_password=True), "mediamtx_pid": rec.proc.pid}), flush=True)
        end = time.monotonic() + a.duration if a.duration > 0 else None
        while rec.alive() and (end is None or time.monotonic() < end):
            time.sleep(0.5)
        if not rec.alive():
            print(json.dumps({"event": "exited", "error": "MediaMTX exited", "log_tail": rec.log_tail(800)}), flush=True)
            return 1
    except KeyboardInterrupt:
        pass
    finally:
        rec.stop()
    print(json.dumps({"event": "stopped"}), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
