"""Synthetic H.264 clips for the mock recorder (generated once with FFmpeg; no camera footage).

testsrc2 encoded with libopenh264, Constrained Baseline (so no B-frames), 10 fps, an IDR every 2 s (GOP 20), 30 s long
so the loop point is exercised often. Main stream 1280x720, sub stream 640x360. Files live in the git-ignored
.local\\media directory and are re-validated with ffprobe before use; an invalid or partial file is regenerated.
"""
from __future__ import annotations

import json
import os
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from aivision_sim import _paths
from aivision_sim._proc import run_short


@dataclass(frozen=True)
class ClipSpec:
    kind: str
    width: int
    height: int
    fps: int = 10
    gop: int = 20
    bitrate: str = "1500k"
    duration_s: int = 30

    @property
    def file_name(self) -> str:
        return f"sim_{self.kind}_{self.width}x{self.height}_{self.fps}fps_gop{self.gop}.mp4"


CLIPS: dict[str, ClipSpec] = {
    "main": ClipSpec("main", 1280, 720, bitrate="1500k"),
    "sub": ClipSpec("sub", 640, 360, bitrate="400k"),
}


def clip_path(kind: str, media_dir: Path | None = None) -> Path:
    return (media_dir or _paths.MEDIA_DIR) / CLIPS[kind].file_name


def probe_clip(path: Path) -> dict | None:
    """ffprobe summary of a clip file, or None when it is missing or unreadable."""
    if not path.is_file():
        return None
    r = run_short([_paths.FFPROBE_EXE, "-v", "error", "-select_streams", "v:0", "-count_packets", "-show_entries",
                   "stream=codec_name,profile,width,height,avg_frame_rate,has_b_frames,nb_read_packets:format=duration",
                   "-of", "json", path], timeout=120)
    if r.returncode != 0:
        return None
    try:
        d = json.loads(r.stdout.decode("utf-8", errors="replace"))
        s = d["streams"][0]
        return {"codec": s.get("codec_name"), "profile": s.get("profile"), "width": s.get("width"), "height": s.get("height"),
                "avg_frame_rate": s.get("avg_frame_rate"), "has_b_frames": s.get("has_b_frames"),
                "packets": int(s.get("nb_read_packets") or 0), "duration_s": float(d.get("format", {}).get("duration") or 0)}
    except (ValueError, KeyError, IndexError):
        return None


def _valid(spec: ClipSpec, info: dict | None) -> bool:
    return bool(info and info["codec"] == "h264" and info["width"] == spec.width and info["height"] == spec.height
                and info["has_b_frames"] == 0 and info["avg_frame_rate"] == f"{spec.fps}/1"
                and info["packets"] == spec.fps * spec.duration_s)


class _FileLock:
    """Cross-process exclusive lock (so two simulators never encode the same clip at once)."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.fh = None

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.fh = open(self.path, "a+b")
        deadline = time.monotonic() + 600
        while True:
            try:
                if sys.platform == "win32":
                    import msvcrt
                    self.fh.seek(0)
                    msvcrt.locking(self.fh.fileno(), msvcrt.LK_NBLCK, 1)
                return self
            except OSError:
                if time.monotonic() > deadline:
                    raise TimeoutError(f"clip lock {self.path} busy")
                time.sleep(0.5)

    def __exit__(self, *exc):
        try:
            if sys.platform == "win32":
                import msvcrt
                self.fh.seek(0)
                msvcrt.locking(self.fh.fileno(), msvcrt.LK_UNLCK, 1)
        finally:
            self.fh.close()


def ensure_clip(kind: str, media_dir: Path | None = None, force: bool = False) -> dict:
    """Create the clip if it is missing or invalid (or force); return its ffprobe summary plus path and created flag."""
    spec = CLIPS[kind]
    out = clip_path(kind, media_dir)
    with _FileLock(out.with_suffix(".lock")):
        info = None if force else probe_clip(out)
        created = False
        if not _valid(spec, info):
            out.parent.mkdir(parents=True, exist_ok=True)
            tmp = out.with_name(out.stem + ".tmp.mp4")
            tmp.unlink(missing_ok=True)
            args = [_paths.FFMPEG_EXE, "-hide_banner", "-nostdin", "-loglevel", "error", "-y", "-f", "lavfi",
                    "-i", f"testsrc2=size={spec.width}x{spec.height}:rate={spec.fps}:duration={spec.duration_s}",
                    "-an", "-c:v", "libopenh264", "-profile:v", "constrained_baseline", "-rc_mode", "bitrate",
                    "-b:v", spec.bitrate, "-g", str(spec.gop), "-bf", "0", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                    "-metadata", "comment=Technobren AI Vision synthetic testsrc2 clip (no camera footage)", tmp]
            r = run_short(args, timeout=600)
            if r.returncode != 0 or not tmp.is_file():
                tmp.unlink(missing_ok=True)
                raise RuntimeError(f"FFmpeg could not create the {kind} clip (exit {r.returncode}): "
                                   f"{r.stderr.decode('utf-8', errors='replace')[-600:]}")
            os.replace(tmp, out)
            created = True
            info = probe_clip(out)
            if not _valid(spec, info):
                raise RuntimeError(f"the generated {kind} clip does not match its specification: {info}")
    return {"kind": kind, "path": str(out), "created_now": created, **(info or {})}
