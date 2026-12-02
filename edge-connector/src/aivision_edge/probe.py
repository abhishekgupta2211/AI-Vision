"""Stream probe: codec, size, frame rate and B-frames of one recorder channel.

The connector reads a few seconds of the stream itself (RTSP with its own Digest handling, so the canary rule holds
and no credential is ever placed on a command line), writes the H.264/H.265 elementary stream from the first keyframe
to a temporary file in the data directory, and lets ffprobe decode it (stream parameters plus every picture type).
The frame rate comes from the RTP timestamps. The temporary file is deleted at once. Without ffprobe the size and
profile come from the SPS in the SDP and B-frames are reported as unknown.
"""
from __future__ import annotations

import json
import os
import secrets
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

from aivision_edge.config import repo_root
from aivision_edge.rtsp import RtspClient, VideoSample, parse_h264_sps

CREATE_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0


def ffprobe_path() -> Path | None:
    env = os.environ.get("AIV_FFPROBE_EXE")
    candidates = [Path(env)] if env else []
    candidates += [repo_root() / ".tools" / "ffmpeg-n9.0.2-39-lgpl-shared" / "bin" / "ffprobe.exe",
                   Path(sys.prefix) / "ffprobe.exe"]
    return next((c for c in candidates if c.is_file()), None)


@dataclass
class StreamInfo:
    codec: str | None
    profile: str | None
    width: int | None
    height: int | None
    fps: float | None
    b_frames: bool | None
    pix_fmt: str | None = None
    keyframe_interval_s: float | None = None
    frames_analysed: int = 0
    pict_types: dict | None = None
    method: str = "rtsp+ffprobe"

    def as_dict(self) -> dict:
        return asdict(self)


def analyse_elementary_stream(data: bytes, codec: str, tmp_dir: Path, ffprobe: Path, timeout: float = 30.0) -> dict:
    fmt = {"H264": "h264", "H265": "hevc"}[codec]
    tmp_dir.mkdir(parents=True, exist_ok=True)
    path = tmp_dir / f"probe-{secrets.token_hex(6)}.{fmt}"
    try:
        path.write_bytes(data)
        r = subprocess.run([str(ffprobe), "-v", "error", "-f", fmt, "-i", str(path), "-select_streams", "v:0",
                            "-show_entries", "stream=codec_name,profile,width,height,pix_fmt,has_b_frames:frame=pict_type",
                            "-of", "json"], stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout,
                           creationflags=CREATE_NO_WINDOW, check=False)
        if r.returncode != 0:
            raise RuntimeError(f"ffprobe failed: {r.stderr.decode('utf-8', errors='replace')[-300:]}")
        return json.loads(r.stdout.decode("utf-8", errors="replace"))
    finally:
        try:
            path.unlink(missing_ok=True)  # recorder video never stays on disk
        except OSError:
            pass


def stream_info_from_sample(sample: VideoSample, tmp_dir: Path, ffprobe: Path | None) -> StreamInfo:
    fps = sample.fps()
    kfi = sample.keyframe_interval_s()
    es = sample.annexb_from_first_keyframe() if sample.codec in ("H264", "H265") else b""
    if ffprobe is not None and es:
        d = analyse_elementary_stream(es, sample.codec, tmp_dir, ffprobe)
        st = (d.get("streams") or [{}])[0]
        pict: dict[str, int] = {}
        for f in d.get("frames") or []:
            t = f.get("pict_type", "?")
            pict[t] = pict.get(t, 0) + 1
        b = bool(pict.get("B")) or int(st.get("has_b_frames") or 0) > 0
        return StreamInfo(codec=sample.codec, profile=st.get("profile"), width=st.get("width"), height=st.get("height"),
                          fps=fps, b_frames=b, pix_fmt=st.get("pix_fmt"), keyframe_interval_s=kfi,
                          frames_analysed=sum(pict.values()), pict_types=pict, method="rtsp+ffprobe")
    width = height = profile = None
    if sample.codec == "H264":
        sps = next((ps for ps in sample.sdp_media.parameter_sets() if ps and (ps[0] & 0x1F) == 7), None)
        if sps:
            info = parse_h264_sps(sps)
            width, height = info["width"], info["height"]
            profile = "Constrained Baseline" if info["constrained_baseline"] else f"profile_idc {info['profile_idc']}"
    return StreamInfo(codec=sample.codec, profile=profile, width=width, height=height, fps=fps, b_frames=None,
                      keyframe_interval_s=kfi, frames_analysed=len(sample.access_units), method="rtsp+sps")


def probe_channel(client: RtspClient, path: str, tmp_dir: Path, *, max_seconds: float = 6.0) -> StreamInfo:
    """Read a short sample of `path` on an open client (credential already proven or guarded) and analyse it."""
    sample = client.read_video_sample(path, max_seconds=max_seconds)
    return stream_info_from_sample(sample, tmp_dir, ffprobe_path())
