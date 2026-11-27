"""AI worker: pulls its work list from the internal API, reads each camera's private RTSP path, runs real YOLOX-Tiny
inference at the configured rate, applies the zone/episode rules and posts events with a snapshot (AI-B13.1, D-193).

Run: python -m aivision_ai.worker [--fps 3] [--stats-file PATH]
Env: AIV_INTERNAL_URL (default http://127.0.0.1:8001), AIV_INTERNAL_TOKEN (dev: from .local/secrets/keys.json)
"""
from __future__ import annotations

import argparse
import base64
import json
import logging
import os
import signal
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from aivision_ai.detector import Detector
from aivision_ai.imaging import draw_box, draw_polygon, encode_png
from aivision_ai.rules import EpisodeEngine, RuleConfig
from aivision_ai.stream import FrameReader, redact

log = logging.getLogger("aivision.ai")
ROOT = Path(__file__).resolve().parents[3]


def _service_token() -> str:
    tok = os.environ.get("AIV_INTERNAL_TOKEN")
    if tok:
        return tok
    if os.environ.get("AIV_ENV") == "production":
        raise RuntimeError("production needs AIV_INTERNAL_TOKEN")
    return json.loads((ROOT / ".local" / "secrets" / "keys.json").read_text(encoding="utf-8"))["internal_service"]


class Camera:
    def __init__(self, item: dict, log_dir: Path) -> None:
        self.id = str(item["camera_id"])
        self.item = item
        host = item["rtsp_url"].split("://", 1)[1]
        self.reader = FrameReader(f"rtsp://{item['user']}:{item['ticket']}@{host}", log_dir=log_dir, name=f"cam-{self.id[:8]}")
        self.engine = EpisodeEngine(RuleConfig(item["module_key"], item["confidence"], item["min_duration_ms"], item["cooldown_s"], item["zone"]))
        self.cfgv = item["config_version"]
        self.last_analysed = 0.0
        self.analysed = 0
        self.events = 0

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
        wanted = {str(i["camera_id"]): i for i in items}
        for cid in list(self.cameras):
            if cid not in wanted:
                self.cameras.pop(cid).reader.stop()
        for cid, item in wanted.items():
            cam = self.cameras.get(cid)
            if cam is None or not cam.reader.alive():
                if cam is not None:
                    cam.reader.stop()
                self.cameras[cid] = Camera(item, self.log_dir)
            else:
                cam.update(item)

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
                                                                      "events": c.events, "alive": c.reader.alive()}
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
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    w = Worker(os.environ.get("AIV_INTERNAL_URL", "http://127.0.0.1:8001"), _service_token(), Detector(threads=a.threads), fps=a.fps)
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
    finally:
        w.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
