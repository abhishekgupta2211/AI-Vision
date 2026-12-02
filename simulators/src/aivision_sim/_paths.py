"""Repository-relative locations of the approved tools and of the git-ignored working directory (.local)."""
from __future__ import annotations

import os
from pathlib import Path


def repo_root() -> Path:
    env = os.environ.get("AIV_ROOT")
    if env and (Path(env) / ".tools").is_dir():
        return Path(env)
    return Path(__file__).resolve().parents[3]


ROOT = repo_root()
TOOLS = ROOT / ".tools"
LOCAL = ROOT / ".local"
MEDIA_DIR = LOCAL / "media"
SIM_DIR = LOCAL / "sim"


def _tool(env: str, default: Path) -> Path:
    v = os.environ.get(env)
    return Path(v) if v else default


MEDIAMTX_EXE = _tool("AIV_MEDIAMTX_EXE", TOOLS / "mediamtx-1.21.4" / "mediamtx.exe")
FFMPEG_EXE = _tool("AIV_FFMPEG_EXE", TOOLS / "ffmpeg-n9.0.2-39-lgpl-shared" / "bin" / "ffmpeg.exe")
FFPROBE_EXE = _tool("AIV_FFPROBE_EXE", TOOLS / "ffmpeg-n9.0.2-39-lgpl-shared" / "bin" / "ffprobe.exe")
