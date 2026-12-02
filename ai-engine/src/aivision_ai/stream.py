"""RTSP frame reader: FFmpeg decodes the private RTSP path into raw BGR frames on a pipe; a reader thread keeps only the
newest frame (mailbox of one, older frames dropped) so analysis never falls behind the stream (P0-8 finding: decode
all frames, sample in Python; an FFmpeg fps filter added up to ~1 s of delay).

The credential-bearing URL never appears on FFmpeg's command line (D-149, MAO-4: a command line is readable by other
local users, /proc/<pid>/cmdline on Linux). FFmpeg reads it from its stdin as a one-entry ffconcat script
(-f concat -safe 0 -i pipe:0), and stdin is closed right after: no file holds the ticket and nothing else can read the
pipe. Probe 2026-12-02 (bundled FFmpeg n9.0.2, MediaMTX 1.21.4, 10 fps source): same first-frame time (5.24 s vs
5.25 s), same 10.0 fps, per-frame arrival difference to the argv form median 0.0 ms (p95 0.1 ms, 131 frames), a kick
ends FFmpeg within 0.05 s and a rebuilt reader gets frames again; '-/i <file>' is not accepted by this FFmpeg.

FFmpeg still prints the input URL, read ticket included, on every open failure ("Impossible to open 'rtsp://ai:<ticket>@...'",
even at -loglevel error). Its stderr therefore never goes straight to a file: a thread reads it through a pipe and writes
each line only after redact() has removed the URL credentials, every spelling of this reader's own secrets and any
ticket- or token-shaped value.
"""
from __future__ import annotations

import base64
import io
import re
import subprocess
import threading
import time
import urllib.parse
from collections.abc import Iterable
from pathlib import Path
from typing import BinaryIO

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
FFMPEG = ROOT / ".tools" / "ffmpeg-n9.0.2-39-lgpl-shared" / "bin" / "ffmpeg.exe"
REDACTED = "<redacted>"
LINE_MAX_BYTES = 16 * 1024        # a longer stderr line is dropped whole: cutting it could split a secret in two
LOG_MAX_BYTES = 2 * 1024 * 1024   # per reader log; FFmpeg runs at -loglevel error, so only a flood reaches it
_MIN_SECRET_LEN = 4

# user info in any URL. Greedy up to the last '@' before the path, so a password with a raw '@' is still covered.
_URL_USERINFO = re.compile(r"(?i)\b([a-z][a-z0-9+.\-]*://)([^\s/]*)@")
_AUTH_HEADER = re.compile(r"(?im)\b((?:proxy-)?authorization\s*:\s*)[^\r\n]*")
# compact media tickets (contracts.tokens.sign_compact: c1.ai.<exp>.<mac> and c1.publish.<epoch>.<exp>.<mac>, base36
# fields then a base64url HMAC; any number of base36 fields, so a future form is covered too) and JWS tokens (leases)
_COMPACT = re.compile(r"\b(c1\.[a-z_]+\.)(?:[0-9a-z]+\.)+[A-Za-z0-9_\-]{8,}")
_JWS = re.compile(r"\beyJ[A-Za-z0-9_\-]{4,}\.[A-Za-z0-9_\-]{4,}\.[A-Za-z0-9_\-]+")


def _userinfo(m: re.Match) -> str:
    user, sep, _ = m.group(2).partition(":")
    return f"{m.group(1)}{user}:{REDACTED}@" if sep else f"{m.group(1)}{REDACTED}@"


def secret_forms(*values: str | None) -> tuple[str, ...]:
    """Every spelling of each secret that can show up in a log: as given, percent-decoded and percent-encoded."""
    out: set[str] = set()
    for v in values:
        if not v:
            continue
        plain = urllib.parse.unquote(v)
        out.update({v, plain, urllib.parse.quote(plain, safe=""), urllib.parse.quote_plus(plain)})
    return tuple(sorted((s for s in out if len(s) >= _MIN_SECRET_LEN), key=len, reverse=True))


def url_secrets(url: str) -> tuple[str, ...]:
    """The secrets a credential-bearing URL carries: the password (or a bare token in the user part) and the Basic
    authorization value FFmpeg builds from user:password."""
    try:
        parts = urllib.parse.urlsplit(url)
        user, password = parts.username, parts.password
    except ValueError:
        return ()
    if password is None:
        return secret_forms(user)
    basic = base64.b64encode(f"{urllib.parse.unquote(user or '')}:{urllib.parse.unquote(password)}".encode()).decode("ascii")
    return secret_forms(password, basic)


def redact(text: str, secrets: Iterable[str] = ()) -> str:
    """Return text with the given secrets, URL credentials, authorization headers, compact tickets and JWS tokens
    replaced by <redacted>."""
    if not text:
        return text
    for s in sorted(set(secrets), key=len, reverse=True):
        if s and s in text:
            text = text.replace(s, REDACTED)
    text = _URL_USERINFO.sub(_userinfo, text)
    text = _AUTH_HEADER.sub(lambda m: m.group(1) + REDACTED, text)
    text = _COMPACT.sub(lambda m: m.group(1) + REDACTED, text)
    return _JWS.sub(REDACTED, text)


# The input URL goes to FFmpeg as an ffconcat script on stdin, never in argv. Only these protocols may be opened: the
# script itself (pipe) and RTSP(S) over TCP (TLS for rtsps).
INPUT_PROTOCOLS = "pipe,rtsp,rtsps,tcp,tls"


def concat_script(url: str, options: Iterable[tuple[str, str]] = ()) -> bytes:
    """A one-entry ffconcat script for url plus per-input demuxer options. A URL with a line break or NUL is refused (it
    could add directives); a single quote is escaped the ffconcat way ('\\'')."""
    if any(c in url for c in "\r\n\0"):
        raise ValueError("input URL contains a line break or NUL")
    lines = ["ffconcat version 1.0", "file '" + url.replace("'", "'\\''") + "'"]
    for k, v in options:
        if not (k.replace("_", "").isalnum() and v.replace("+", "").replace("-", "").replace("_", "").isalnum()):
            raise ValueError("unsupported option")
        lines.append(f"option {k} {v}")
    return ("\n".join(lines) + "\n").encode("utf-8")


def copy_redacted(pipe: BinaryIO, out: BinaryIO, secrets: Iterable[str] = (), *, max_bytes: int = LOG_MAX_BYTES) -> None:
    """Copy a child's stderr into a log one redacted line at a time until EOF. A partial line is never written; past
    max_bytes the output is still read (FFmpeg must never block on a full pipe) but dropped."""
    secrets = tuple(secrets)
    reader = pipe if hasattr(pipe, "peek") else io.BufferedReader(pipe)
    written = 0
    try:
        while True:
            raw = reader.readline(LINE_MAX_BYTES + 1)
            if not raw:
                return
            if len(raw) > LINE_MAX_BYTES and not raw.endswith(b"\n"):
                while raw and not raw.endswith(b"\n"):
                    raw = reader.readline(LINE_MAX_BYTES + 1)
                line = "<over-long line dropped>"
            else:
                line = redact(raw.decode("utf-8", "replace").rstrip("\r\n"), secrets)
            if written >= max_bytes:
                continue
            data = (line + "\n").encode("utf-8")
            if written + len(data) > max_bytes:
                data = b"<log size limit reached; further output dropped>\n"
                written = max_bytes
            else:
                written += len(data)
            out.write(data)
            out.flush()
    except (OSError, ValueError):  # the log was closed by stop() or the pipe broke: nothing left to copy
        return


class FrameReader:
    def __init__(self, url: str, *, width: int = 640, height: int = 360, log_dir: Path | None = None, name: str = "reader") -> None:
        self.url, self.width, self.height = url, width, height
        self.frame_bytes = width * height * 3
        self._latest: tuple[float, np.ndarray] | None = None
        self._lock = threading.Lock()
        self.frames_in = 0
        self.started = time.time()
        log_dir = log_dir or (ROOT / ".local" / "ai")
        log_dir.mkdir(parents=True, exist_ok=True)
        self.log_path = log_dir / f"{name}.ffmpeg.log"
        self._err = open(self.log_path, "wb")
        script = concat_script(url, (("rtsp_transport", "tcp"), ("fflags", "nobuffer")))
        args = [str(FFMPEG), "-hide_banner", "-nostdin", "-loglevel", "error", "-flags", "low_delay", "-threads", "1",
                "-f", "concat", "-safe", "0", "-protocol_whitelist", INPUT_PROTOCOLS, "-i", "pipe:0",
                "-an", "-vf", f"scale={width}:{height}", "-pix_fmt", "bgr24", "-f", "rawvideo", "pipe:1"]
        self.proc = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0)
        self._err_thread = threading.Thread(target=copy_redacted, args=(self.proc.stderr, self._err, url_secrets(url)),
                                            name=f"{name}-stderr", daemon=True)
        self._err_thread.start()
        try:  # a few hundred bytes: fits the pipe buffer, so this never blocks; EOF tells FFmpeg the script is complete
            self.proc.stdin.write(script)
        except OSError:  # FFmpeg already exited (bad build or arguments): alive() is False and the worker rebuilds
            pass
        finally:
            try:
                self.proc.stdin.close()
            except OSError:
                pass
        self._thread = threading.Thread(target=self._run, name=f"{name}-read", daemon=True)
        self._thread.start()

    def _run(self) -> None:
        buf = bytearray()
        out = self.proc.stdout
        while True:
            chunk = out.read(self.frame_bytes - len(buf))
            if not chunk:
                return
            buf += chunk
            if len(buf) == self.frame_bytes:
                frame = np.frombuffer(bytes(buf), np.uint8).reshape(self.height, self.width, 3)
                with self._lock:
                    self._latest = (time.time(), frame)
                self.frames_in += 1
                buf.clear()

    def latest(self) -> tuple[float, np.ndarray] | None:
        with self._lock:
            return self._latest

    def alive(self) -> bool:
        return self.proc.poll() is None

    def stop(self) -> None:
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(5)
        self._err_thread.join(5)  # FFmpeg has exited, so its stderr reaches EOF and the last lines are written
        if not self._err_thread.is_alive():
            self.proc.stderr.close()
        self._err.close()
