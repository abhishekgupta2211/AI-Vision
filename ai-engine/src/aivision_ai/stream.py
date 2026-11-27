"""RTSP frame reader: FFmpeg decodes the private RTSP path into raw BGR frames on a pipe; a reader thread keeps only the
newest frame (mailbox of one, older frames dropped) so analysis never falls behind the stream (P0-8 finding: decode
all frames, sample in Python; an FFmpeg fps filter added up to ~1 s of delay)."""
from __future__ import annotations

import re
import subprocess
import threading
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
FFMPEG = ROOT / ".tools" / "ffmpeg-n9.0.2-39-lgpl-shared" / "bin" / "ffmpeg.exe"
CRED_URL = re.compile(r"(rtsps?://[^:/@\s]+:)[^@\s]+@")


def redact(text: str) -> str:
    return CRED_URL.sub(r"\1<redacted>@", text)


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
        self._err = open(log_dir / f"{name}.ffmpeg.log", "wb")
        args = [str(FFMPEG), "-hide_banner", "-nostdin", "-loglevel", "error", "-rtsp_transport", "tcp", "-fflags", "nobuffer",
                "-flags", "low_delay", "-threads", "1", "-i", url, "-an", "-vf", f"scale={width}:{height}", "-pix_fmt", "bgr24",
                "-f", "rawvideo", "pipe:1"]
        self.proc = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=self._err, bufsize=0)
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
        self._err.close()
