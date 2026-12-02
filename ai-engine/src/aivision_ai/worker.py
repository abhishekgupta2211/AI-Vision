"""AI worker: pulls its work list from the internal API, reads each camera's private RTSP path, runs real YOLOX-Tiny
inference at the configured rate, applies the zone/episode rules and posts events with a snapshot (AI-B13.1, D-193).

Run: python -m aivision_ai.worker [--fps 3] [--stats-file PATH]
Env: AIV_INTERNAL_URL (default http://127.0.0.1:8001), AIV_INTERNAL_TOKEN (dev fallback: .local/secrets/keys.json key
     "svc_ai_worker", or the shared "internal_service" key while no per-component token exists; production needs the
     variable and refuses a token shorter than MIN_SERVICE_TOKEN_CHARS or with whitespace, because the internal API
     keeps only its SHA-256 and cannot check its strength; scripts/py/gen_service_token.py makes a token and its hash),
     AIV_AI_LOG_DIR (default .local/ai: the redacted FFmpeg logs, one per camera)

One worker per checkout: it holds an OS lock on .local/ai/worker.lock for its lifetime (MAO-6). The path is fixed on
purpose, so no setting lets a second worker (a duplicate of every event) run beside the one devstack started; devstack
checks the same file before it starts one.

Ticket lifetime: the media agent kicks an AI read session once the ticket it was admitted with has expired (MAO-4), so
a camera's reader is rebuilt with the newest ticket from /ai/assignments RENEW_BEFORE_EXP_S before that. A reader that
ends for any other reason (kick, publisher gone) is rebuilt at the next poll.

No ticket or lease ever reaches a log: FFmpeg's stderr is redacted line by line (stream.copy_redacted) and every record of
this process passes through RedactingFormatter, which removes the tickets and leases of the current assignments, URL
credentials and ticket- or token-shaped values (MAO-4).
"""
from __future__ import annotations

import argparse
import base64
import collections
import json
import logging
import os
import signal
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from aivision_ai.detector import Detector
from aivision_ai.imaging import draw_box, draw_polygon, encode_png
from aivision_ai.rules import EpisodeEngine, RuleConfig
from aivision_ai.stream import FrameReader, redact, secret_forms

log = logging.getLogger("aivision.ai")
ROOT = Path(__file__).resolve().parents[3]
KEYS_FILE = ROOT / ".local" / "secrets" / "keys.json"
LOCK_FILE = ROOT / ".local" / "ai" / "worker.lock"
TOKEN_KEY = "svc_ai_worker"            # this worker's own service token (per-component tokens)
LEGACY_TOKEN_KEY = "internal_service"  # shared token, used only while keys.json has no TOKEN_KEY
LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s %(message)s"
EXIT_ALREADY_RUNNING = 3
RENEW_BEFORE_EXP_S = 600  # rebuild a reader this long before its read ticket expires (polls every 10 s: many chances)
MIN_SERVICE_TOKEN_CHARS = 32  # same rule as backend core/config.py (tests/repo/test_service_tokens.py keeps them equal)


def ticket_exp(ticket) -> int | None:
    """exp of a compact media ticket (c1.<purpose>.[<epoch>.]<exp base36>.<mac>), or None when it is not one."""
    parts = ticket.split(".") if isinstance(ticket, str) else []
    if len(parts) < 4 or parts[0] != "c1":
        return None
    try:
        return int(parts[-2], 36)
    except ValueError:
        return None


def _service_token(environ=None, keys_file: Path | None = None) -> str:
    environ = os.environ if environ is None else environ
    tok = (environ.get("AIV_INTERNAL_TOKEN") or "").strip()
    if environ.get("AIV_ENV") == "production":
        if not tok:
            raise RuntimeError("production needs AIV_INTERNAL_TOKEN")
        if len(tok) < MIN_SERVICE_TOKEN_CHARS or any(c.isspace() for c in tok):
            raise RuntimeError(f"AIV_INTERNAL_TOKEN must have at least {MIN_SERVICE_TOKEN_CHARS} characters and no whitespace "
                               "(scripts/py/gen_service_token.py)")
        return tok
    if tok:
        return tok
    path = keys_file or KEYS_FILE
    data = json.loads(path.read_text(encoding="utf-8"))
    key = TOKEN_KEY if TOKEN_KEY in data else LEGACY_TOKEN_KEY
    tok = data.get(key)
    if not isinstance(tok, str) or not tok.strip():
        raise RuntimeError(f"no AI worker service token: set AIV_INTERNAL_TOKEN or put a non-empty '{TOKEN_KEY}' in {path}")
    return tok.strip()


class _KnownSecrets:
    """Bounded, thread-safe set of the secret spellings (tickets, leases) this process has been handed."""

    def __init__(self, limit: int = 1024) -> None:
        self._items: collections.OrderedDict[str, None] = collections.OrderedDict()
        self._limit = limit
        self._lock = threading.Lock()

    def add(self, *values: str | None) -> None:
        forms = secret_forms(*values)
        with self._lock:
            for f in forms:
                self._items[f] = None
                self._items.move_to_end(f)
            while len(self._items) > self._limit:
                self._items.popitem(last=False)

    def snapshot(self) -> tuple[str, ...]:
        with self._lock:
            return tuple(self._items)


KNOWN_SECRETS = _KnownSecrets()


class RedactingFormatter(logging.Formatter):
    """Formats a record as usual (message, arguments, traceback), then redacts the whole text."""

    def format(self, record: logging.LogRecord) -> str:
        return redact(super().format(record), KNOWN_SECRETS.snapshot())


def setup_logging(level: int = logging.INFO) -> None:
    logging.basicConfig(level=level, format=LOG_FORMAT)
    for h in logging.getLogger().handlers:
        h.setFormatter(RedactingFormatter(LOG_FORMAT))


def acquire_single_instance(path: Path):
    """Hold an exclusive OS lock on path for the life of the process, so two workers never analyse the same cameras
    (duplicate events, doubled CPU and RAM). The OS drops the lock when the process ends, so a crash leaves nothing
    stale. Returns the open lock file, or None when another worker holds it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    f = open(path, "a+b")
    try:
        if os.name == "nt":
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        return None
    return f


class Camera:
    def __init__(self, item: dict, log_dir: Path) -> None:
        self.id = str(item["camera_id"])
        self.item = item
        self.log_dir = log_dir
        self.renewals = 0
        self.reader = self._open(item)
        self.engine = EpisodeEngine(RuleConfig(item["module_key"], item["confidence"], item["min_duration_ms"], item["cooldown_s"], item["zone"]))
        self.cfgv = item["config_version"]
        self.last_analysed = 0.0
        self.analysed = 0
        self.events = 0

    def _open(self, item: dict) -> FrameReader:
        host = item["rtsp_url"].split("://", 1)[1]
        self.reader_exp = ticket_exp(item.get("ticket"))  # exp of the ticket the open reader was admitted with
        return FrameReader(f"rtsp://{item['user']}:{item['ticket']}@{host}", log_dir=self.log_dir, name=f"cam-{self.id[:8]}")

    def renew_due(self, item: dict, now: float) -> bool:
        """True when the open reader's ticket expires within RENEW_BEFORE_EXP_S and item carries a later one."""
        new = ticket_exp(item.get("ticket"))
        return self.reader_exp is not None and new is not None and new > self.reader_exp and self.reader_exp - now <= RENEW_BEFORE_EXP_S

    def renew_reader(self, item: dict) -> None:
        """Reconnect with item's fresh ticket before the agent kicks the old session at its exp. The rules engine (open
        episodes, cooldowns) is kept; only the RTSP reader is replaced."""
        self.reader.stop()
        self.reader = self._open(item)
        self.renewals += 1

    def update(self, item: dict) -> None:
        self.item = item  # fresh lease and ticket; the rules restart only when the configuration version changes
        if item["config_version"] != self.cfgv:
            self.engine = EpisodeEngine(RuleConfig(item["module_key"], item["confidence"], item["min_duration_ms"], item["cooldown_s"], item["zone"]))
            self.cfgv = item["config_version"]


class Worker:
    def __init__(self, internal_url: str, token: str, detector: Detector, *, fps: float = 3.0, log_dir: Path | None = None) -> None:
        self.internal_url = internal_url.rstrip("/")
        self.token = token
        self.detector = detector
        self.period = 1.0 / fps
        self.log_dir = log_dir or (ROOT / ".local" / "ai")
        self.cameras: dict[str, Camera] = {}
        self.stats = {"polls": 0, "poll_errors": 0, "events_posted": 0, "event_errors": 0, "frames_analysed": 0}

    def _http(self, method: str, path: str, body: dict | None = None) -> dict:
        data = None if body is None else json.dumps(body).encode()
        req = urllib.request.Request(self.internal_url + path, data=data, method=method,
                                     headers={"Authorization": f"Service {self.token}", **({"Content-Type": "application/json"} if data else {})})
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.loads(r.read() or b"{}")

    def poll(self) -> None:
        try:
            items = self._http("GET", "/internal/v1/ai/assignments")["items"]
            self.stats["polls"] += 1
        except (OSError, ValueError) as exc:
            self.stats["poll_errors"] += 1
            log.warning("assignment poll failed: %s", type(exc).__name__)
            return
        for i in items:
            KNOWN_SECRETS.add(i.get("ticket"), i.get("lease"))
        wanted = {str(i["camera_id"]): i for i in items}
        for cid in list(self.cameras):
            if cid not in wanted:
                self.cameras.pop(cid).reader.stop()
        now = time.time()
        for cid, item in wanted.items():
            cam = self.cameras.get(cid)
            if cam is None or not cam.reader.alive():
                if cam is not None:
                    self.cameras.pop(cid).reader.stop()
                try:
                    self.cameras[cid] = Camera(item, self.log_dir)
                except (KeyError, ValueError) as exc:  # an unusable assignment (no URL, a line break in it): skip it
                    log.warning("camera %s skipped: unusable assignment (%s)", cid[:8], type(exc).__name__)
            else:
                cam.update(item)
                if cam.renew_due(item, now):
                    log.info("renewing the read ticket of camera %s before it expires", cid[:8])
                    try:
                        cam.renew_reader(item)
                    except (KeyError, ValueError) as exc:  # the old reader is stopped: the next poll rebuilds or skips it
                        log.warning("camera %s: renewal failed (%s)", cid[:8], type(exc).__name__)

    def analyse_once(self) -> int:
        n = 0
        now = time.time()
        for cam in self.cameras.values():
            latest = cam.reader.latest()
            if latest is None or now - cam.last_analysed < self.period:
                continue
            t_frame, frame = latest
            if t_frame <= cam.last_analysed:
                continue
            cam.last_analysed = t_frame
            dets = self.detector.detect(frame, score_thr=min(0.3, cam.engine.cfg.confidence))
            cam.analysed += 1
            self.stats["frames_analysed"] += 1
            n += 1
            emission = cam.engine.step(t_frame, dets, frame.shape[1], frame.shape[0])
            if emission:
                self.post_event(cam, frame, emission)
        return n

    def post_event(self, cam: Camera, frame: np.ndarray, emission) -> None:
        rgb = frame[:, :, ::-1].copy()
        if cam.engine.cfg.zone:
            draw_polygon(rgb, cam.engine.cfg.zone)
        for d in emission.detections:
            draw_box(rgb, d.x1, d.y1, d.x2, d.y2)
        body = {"lease": cam.item["lease"], "occurred_at": datetime.fromtimestamp(emission.occurred_at, timezone.utc).isoformat(),
                "peak_confidence": round(emission.peak_confidence, 3), "model_sha256": self.detector.model_sha256,
                "source_key": f"{cam.id}:{int(emission.started_at * 1000)}",
                "details": {"boxes": [[round(v, 1) for v in (d.x1, d.y1, d.x2, d.y2)] + [round(d.score, 3)] for d in emission.detections],
                            "frame_size": [frame.shape[1], frame.shape[0]], "runtime": self.detector.runtime,
                            "started_at": datetime.fromtimestamp(emission.started_at, timezone.utc).isoformat()},
                "snapshot_png_b64": base64.b64encode(encode_png(rgb)).decode("ascii")}
        try:
            self._http("POST", "/internal/v1/ai/events", body)
            cam.events += 1
            self.stats["events_posted"] += 1
        except (OSError, ValueError) as exc:
            self.stats["event_errors"] += 1
            log.warning("event post failed: %s", redact(str(exc)))

    def snapshot_stats(self) -> dict:
        return {**self.stats, **self.detector.stats(), "cameras": {cid: {"frames_in": c.reader.frames_in, "analysed": c.analysed,
                                                                      "events": c.events, "alive": c.reader.alive(),
                                                                      "renewals": c.renewals}
                                                                 for cid, c in self.cameras.items()}}

    def stop(self) -> None:
        for c in self.cameras.values():
            c.reader.stop()
        self.cameras.clear()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fps", type=float, default=float(os.environ.get("AIV_AI_FPS", "3")))
    ap.add_argument("--poll", type=float, default=10.0)
    ap.add_argument("--stats-file")
    ap.add_argument("--threads", type=int, default=2)
    a = ap.parse_args()
    setup_logging()
    lock = acquire_single_instance(LOCK_FILE)  # fixed path: no setting may point a second worker at another lock file
    if lock is None:
        log.error("another AI worker is already running (it holds %s); not starting a second one. Stop that worker first "
                  "(for the dev stack: python scripts/py/devstack.py down)", LOCK_FILE)
        return EXIT_ALREADY_RUNNING
    log_dir = Path(os.environ["AIV_AI_LOG_DIR"]) if os.environ.get("AIV_AI_LOG_DIR") else None
    w = Worker(os.environ.get("AIV_INTERNAL_URL", "http://127.0.0.1:8001"), _service_token(), Detector(threads=a.threads), fps=a.fps,
               log_dir=log_dir)
    running = True

    def _stop(*_):
        nonlocal running
        running = False
    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)
    log.info("AI worker started: model %s, %s", w.detector.model_sha256[:12], w.detector.runtime)
    next_poll = next_stats = 0.0
    try:
        while running:
            now = time.time()
            if now >= next_poll:
                w.poll()
                next_poll = now + a.poll
            if not w.analyse_once():
                time.sleep(0.02)
            if a.stats_file and now >= next_stats:
                Path(a.stats_file).write_text(json.dumps(w.snapshot_stats()), encoding="utf-8")
                next_stats = now + 2
    except Exception:  # noqa: BLE001 - logged through the redacting formatter instead of the raw default traceback
        log.exception("AI worker stopped on an unexpected error")
        return 1
    finally:
        w.stop()
        lock.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
