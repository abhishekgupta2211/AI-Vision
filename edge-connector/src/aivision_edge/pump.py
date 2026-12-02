"""FFmpeg media pump: the Forwarder that actually moves video from the recorder to the cloud ingest (EDGE-B6-6, D-142).

One supervised FFmpeg per forwarding camera: RTSP over TCP from the recorder, video only (-an, D-142), stream copy
(no transcoding), RTSP over TCP to the cloud ingest with the compact publish ticket from desired state. The loopback
default pump (ADR 0004/0005; owner decision C-4 decides whether the native forward replaces it before WP 4.0).

- Credentials: the recorder URL comes from the DPAPI vault as a SecretUrl. It never appears on FFmpeg's command line
  (D-149, MAO-4): FFmpeg reads it from stdin as a one-entry ffconcat script (-f concat -safe 0 -i pipe:0) and stdin is
  closed right after (probe 2026-12-02: stream copy from a Digest recorder for 30 s at a steady 10 fps, a kick ends
  FFmpeg and a restart publishes again). The publish ticket from desired state is still on the command line: FFmpeg
  takes an output URL only as a positional argument (no file or stdin form; '-/i' is not even accepted for inputs), so
  that part of D-149 waits for a relay or a credential-free ingest. The ticket is short-lived, bound to the path, the
  edge and the publish epoch, and the media agent kicks a publisher whose ticket has expired. Every logged command line
  is redacted. FFmpeg prints its input URL, recorder password included, on every open failure, so its stderr never goes
  straight to the log file: a thread reads it through a pipe and writes each line only after the recorder credentials,
  the publish ticket (every spelling) and any credential-shaped value are redacted (MAO-4).
- Ticket renewal: the agent hands the newest publish ticket to the pump through refresh() on every desired-state poll.
  A running FFmpeg keeps the ticket it connected with, so shortly before that ticket expires (RENEW_BEFORE_EXP_S, at
  most a quarter of its lifetime) the pump reconnects with the fresher ticket on its own; the media agent would
  otherwise kick it at exp. This needs the edge clock within RENEW_BEFORE_EXP_S of the cloud's (Windows time sync).
  Cost of the reconnect (verified on the real plane, round-2 verification): the path is not ready for about 3 s and
  MediaMTX closes every reader of the path when its publisher goes. Live WHEP viewers are dropped and stay dropped
  until the viewer retries (the web player has no automatic reconnect yet: its peer connection reaches 'failed' after
  about 10 s and it shows a Retry button); AI readers are rebuilt at the worker's next poll. With the 24 h publish
  ticket this happens about once a day per forwarding camera, at a time set by when the camera started forwarding.
- Recovery: when FFmpeg exits (network loss, kick, cloud restart) it is restarted with full-jitter backoff capped at
  8 s (D-230); each restart uses the newest publish ticket handed over through refresh().
"""
from __future__ import annotations

import base64
import io
import logging
import random
import re
import subprocess
import threading
import time
import urllib.parse
from pathlib import Path
from typing import BinaryIO, Iterable

from aivision_edge.forwarder import ForwardSpec
from aivision_edge.logs import log_event
from aivision_edge.redact import REDACTED, redact

ROOT = Path(__file__).resolve().parents[3]
FFMPEG = ROOT / ".tools" / "ffmpeg-n9.0.2-39-lgpl-shared" / "bin" / "ffmpeg.exe"
BACKOFF_BASE_S, BACKOFF_CAP_S = 1.0, 8.0
HEALTHY_AFTER_S = 30.0  # a run this long resets the backoff
LINE_MAX_BYTES = 16 * 1024        # a longer stderr line is dropped whole: cutting it could split a secret in two
LOG_MAX_BYTES = 5 * 1024 * 1024   # per pump run; FFmpeg runs at -loglevel warning, so only a flood reaches it
_MIN_SECRET_LEN = 4
# contracts.tokens.sign_compact: c1.ai.<exp>.<mac> and c1.publish.<epoch>.<exp>.<mac> (any number of base36 fields)
_COMPACT_TICKET = re.compile(r"\b(c1\.[a-z_]+\.)(?:[0-9a-z]+\.)+[A-Za-z0-9_\-]{8,}")
INPUT_PROTOCOLS = "pipe,rtsp,rtsps,tcp,tls"  # the ffconcat script on stdin, then RTSP(S) over TCP to the recorder
RENEW_BEFORE_EXP_S = 3600.0  # reconnect with a fresher publish ticket this long before the running one expires...
RENEW_MIN_S = 1.0            # ...but never earlier than a quarter of its lifetime before exp, and at least 1 s before


def _forms(*values: str | None) -> set[str]:
    out: set[str] = set()
    for v in values:
        if not v:
            continue
        plain = urllib.parse.unquote(v)
        out.update({v, plain, urllib.parse.quote(plain, safe=""), urllib.parse.quote_plus(plain)})
    return {s for s in out if len(s) >= _MIN_SECRET_LEN}


def _url_secrets(url: str) -> set[str]:
    """Password (or a bare token in the user part) of a credential-bearing URL, plus the Basic value built from it."""
    try:
        parts = urllib.parse.urlsplit(url)
        user, password = parts.username, parts.password
    except ValueError:
        return set()
    if password is None:
        return _forms(user)
    basic = base64.b64encode(f"{urllib.parse.unquote(user or '')}:{urllib.parse.unquote(password)}".encode()).decode("ascii")
    return _forms(password, basic)


def pump_secrets(source_url: str, publish: dict) -> tuple[str, ...]:
    """Every secret one pump run hands to FFmpeg: recorder credentials and the publish ticket, in every spelling."""
    found = _url_secrets(source_url) | _forms(publish.get("ticket"))
    user, ticket = publish.get("user") or "", publish.get("ticket") or ""
    if ticket:
        found |= _forms(base64.b64encode(f"{user}:{ticket}".encode()).decode("ascii"))
    return tuple(sorted(found, key=len, reverse=True))


def redact_line(text: str, secrets: Iterable[str] = ()) -> str:
    for s in secrets:
        if s and s in text:
            text = text.replace(s, REDACTED)
    return _COMPACT_TICKET.sub(lambda m: m.group(1) + REDACTED, redact(text))


def copy_redacted(pipe: BinaryIO, out: BinaryIO, secrets: Iterable[str] = (), *, max_bytes: int = LOG_MAX_BYTES) -> None:
    """Copy FFmpeg's stderr into the pump log one redacted line at a time until EOF. A partial line is never written;
    past max_bytes the output is still read (FFmpeg must never block on a full pipe) but dropped."""
    secrets = tuple(sorted(set(secrets), key=len, reverse=True))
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
                line = redact_line(raw.decode("utf-8", "replace").rstrip("\r\n"), secrets)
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
    except (OSError, ValueError):  # the log was closed or the pipe broke: nothing left to copy
        return


def pump_input(source_url: str) -> bytes:
    """The recorder URL as a one-entry ffconcat script for FFmpeg's stdin. A URL with a line break or NUL is refused (it
    could add directives); a single quote is escaped the ffconcat way."""
    if any(c in source_url for c in "\r\n\0"):
        raise ValueError("recorder URL contains a line break or NUL")
    return ("ffconcat version 1.0\n" "file '" + source_url.replace("'", "'\\''") + "'\n" "option rtsp_transport tcp\n").encode("utf-8")


def pump_args(publish: dict, ffmpeg: Path = FFMPEG) -> list[str]:
    """FFmpeg's command line. The recorder URL is not on it (pump_input goes to stdin); the publish URL is."""
    host_path = publish["url"].split("://", 1)[1]
    dest = f"rtsp://{publish['user']}:{publish['ticket']}@{host_path}"
    return [str(ffmpeg), "-hide_banner", "-nostdin", "-loglevel", "warning", "-f", "concat", "-safe", "0",
            "-protocol_whitelist", INPUT_PROTOCOLS, "-i", "pipe:0",
            "-map", "0:v:0", "-an", "-c", "copy", "-f", "rtsp", "-rtsp_transport", "tcp", dest]


def publish_exp(publish: dict | None) -> int | None:
    """When the publish ticket expires (cloud clock): expires_at from desired state, else the ticket's own exp field."""
    if not publish:
        return None
    e = publish.get("expires_at")
    if isinstance(e, (int, float)) and not isinstance(e, bool):
        return int(e)
    parts = str(publish.get("ticket") or "").split(".")
    if len(parts) >= 4 and parts[0] == "c1":
        try:
            return int(parts[-2], 36)
        except ValueError:
            return None
    return None


def renew_at(publish: dict | None, started: float) -> float | None:
    """Wall-clock time at which a run that started at `started` with this publish ticket should reconnect."""
    exp = publish_exp(publish)
    if exp is None:
        return None
    return exp - min(RENEW_BEFORE_EXP_S, max(RENEW_MIN_S, (exp - started) / 4))


def is_fresher(running: dict | None, newest: dict | None) -> bool:
    """True when newest is a different ticket for the same ingest URL that expires later than the running one."""
    a, b = publish_exp(running), publish_exp(newest)
    return (a is not None and b is not None and b > a and bool(newest.get("ticket"))
            and newest.get("ticket") != running.get("ticket") and newest.get("url") == running.get("url"))


class _Pump:
    def __init__(self, spec: ForwardSpec, log: logging.Logger, log_dir: Path) -> None:
        self.spec = spec
        self.log = log
        self.log_dir = log_dir
        self.stop_event = threading.Event()
        self.proc: subprocess.Popen | None = None
        self.restarts = 0
        self.renewals = 0
        self.started_at: float | None = None
        self.thread = threading.Thread(target=self._run, name=f"pump-{spec.camera_id[:8]}", daemon=True)
        self.thread.start()

    def _run(self) -> None:
        attempt = 0
        while not self.stop_event.is_set():
            spec = self.spec
            if not spec.publish or spec.source_url is None:
                self.stop_event.wait(2)
                continue
            source = spec.source_url.reveal()
            run_publish = spec.publish
            try:
                args, script = pump_args(run_publish), pump_input(source)
            except (KeyError, ValueError, AttributeError):  # unusable recorder URL or publish block: wait for a new spec
                log_event(self.log, "pump.refused", f"pump for camera {spec.camera_id} has no usable source or publish target",
                          logging.WARNING, camera_id=spec.camera_id)
                self.stop_event.wait(BACKOFF_CAP_S)
                continue
            secrets = pump_secrets(source, run_publish)
            err = open(self.log_dir / f"pump-{spec.camera_id[:8]}.log", "ab")
            copier: threading.Thread | None = None
            renewing = False
            t0 = time.monotonic()
            try:
                self.proc = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
                copier = threading.Thread(target=copy_redacted, args=(self.proc.stderr, err, secrets),
                                          name=f"pump-{spec.camera_id[:8]}-stderr", daemon=True)
                copier.start()
                try:  # a few hundred bytes: fits the pipe buffer; EOF tells FFmpeg the script is complete
                    self.proc.stdin.write(script)
                except OSError:  # FFmpeg already exited: handled as any other exit below
                    pass
                finally:
                    try:
                        self.proc.stdin.close()
                    except OSError:
                        pass
                self.started_at = time.time()
                due = renew_at(run_publish, self.started_at)
                log_event(self.log, "pump.started", f"pump running for camera {spec.camera_id}", camera_id=spec.camera_id,
                          command=redact_line(" ".join(args[1:]), secrets), restarts=self.restarts)
                while self.proc.poll() is None and not self.stop_event.is_set():
                    self.stop_event.wait(0.5)
                    if due is not None and time.time() >= due and is_fresher(run_publish, self.spec.publish):
                        renewing = True  # reconnect with the newer ticket before the media agent kicks this one at exp
                        break
            finally:
                if self.proc and self.proc.poll() is None:
                    self.proc.terminate()
                    try:
                        self.proc.wait(5)
                    except subprocess.TimeoutExpired:
                        self.proc.kill()
                        self.proc.wait(5)
                if copier is not None:
                    copier.join(5)  # FFmpeg has exited: its stderr reaches EOF and the last lines are written
                    if not copier.is_alive():
                        self.proc.stderr.close()
                err.close()
            if self.stop_event.is_set():
                return
            if renewing:
                self.renewals += 1
                attempt = 0
                log_event(self.log, "pump.renewed", f"pump for camera {spec.camera_id} reconnects with a fresh publish ticket "
                          "before the current one expires", camera_id=spec.camera_id, renewals=self.renewals)
                continue
            ran = time.monotonic() - t0
            attempt = 0 if ran >= HEALTHY_AFTER_S else attempt + 1
            delay = random.uniform(0, min(BACKOFF_CAP_S, BACKOFF_BASE_S * (2 ** attempt)))
            self.restarts += 1
            log_event(self.log, "pump.exited", f"pump for camera {spec.camera_id} exited after {ran:.1f}s; retry in {delay:.1f}s",
                      logging.WARNING, camera_id=spec.camera_id, exit_code=self.proc.returncode if self.proc else None, retry_s=round(delay, 1))
            self.stop_event.wait(delay)

    def alive(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def stop(self) -> None:
        self.stop_event.set()
        self.thread.join(10)


class FfmpegForwarder:
    """Implements aivision_edge.forwarder.Forwarder with one supervised FFmpeg pump per camera."""

    def __init__(self, logger: logging.Logger, log_dir: Path) -> None:
        if not FFMPEG.exists():
            raise FileNotFoundError(f"FFmpeg not found at {FFMPEG}")
        self.log = logger
        self.log_dir = log_dir
        log_dir.mkdir(parents=True, exist_ok=True)
        self._pumps: dict[str, _Pump] = {}
        self._lock = threading.Lock()

    def start(self, spec: ForwardSpec) -> None:
        with self._lock:
            old = self._pumps.pop(spec.camera_id, None)
        if old:
            old.stop()
        with self._lock:
            self._pumps[spec.camera_id] = _Pump(spec, self.log, self.log_dir)

    def refresh(self, spec: ForwardSpec) -> None:
        """Hand a newer publish ticket to a running pump; it is used at the next (re)start."""
        with self._lock:
            pump = self._pumps.get(spec.camera_id)
        if pump is not None:
            pump.spec = spec

    def stop(self, camera_id: str, reason: str = "") -> None:
        with self._lock:
            pump = self._pumps.pop(camera_id, None)
        if pump is not None:
            pump.stop()
            log_event(self.log, "pump.stopped", f"pump stopped for camera {camera_id} ({reason or 'desired'})", camera_id=camera_id,
                      reason=reason or "desired")

    def active(self) -> dict[str, ForwardSpec]:
        with self._lock:
            return {cid: p.spec for cid, p in self._pumps.items()}

    def status(self) -> dict[str, dict]:
        with self._lock:
            return {cid: {"running": p.alive(), "restarts": p.restarts, "renewals": p.renewals} for cid, p in self._pumps.items()}

    def stop_all(self, reason: str = "") -> None:
        for cid in list(self.active()):
            self.stop(cid, reason)
