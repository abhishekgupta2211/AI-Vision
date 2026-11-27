"""P0-8 AI stand-in: FFmpeg decodes the cloud stream (RTSP over TCP) to raw BGR frames through a pipe; frames go through
a one-slot mailbox (latest frame wins; a frame replaced before the inference loop took it is a stale drop) and are
sampled at --fps (default 3) into OpenVINO YOLOX-Tiny 416 (CPU, f32, INFERENCE_NUM_THREADS = --threads, LATENCY hint).

Sampling (--sample-in):
  python (default)  FFmpeg pipes every decoded frame; the inference loop takes the first frame read at or after each
                    1/fps tick (t0 + k/fps) and skips the rest (the AI annex's decode_fps / sampled_fps / mailbox design);
  ffmpeg            FFmpeg's fps=N filter selects the frames before the pipe. Spike P0-8 measured that FFmpeg 9's fps
                    filter holds about 3 frames (~300 ms at 10 fps) before releasing one (output-side -r is worse), so
                    it is kept only as an option for comparison.

Timing (time.monotonic(), QueryPerformanceCounter on Windows, one clock for every process on the PC):
  t_read  the moment the last byte of the raw frame was read from FFmpeg's stdout pipe;
  t_inf0  start of preprocessing (letterbox to 416x416, pad 114, BGR, NCHW float32) after the mailbox handed it over;
  t_inf1  OpenVINO infer() returned;  t_done  YOLOX head decode (score = obj x best class >= 0.3 counted) finished.
Each frame's MD5 (of the raw bytes from the pipe) identifies which picture of the synthetic clip it is, so the spike can
look up when that picture left the mock recorder. One JSON line per inferred frame goes to --out.

FFmpeg: -fflags nobuffer -flags low_delay -threads 1 (FFmpeg's default frame threading added ~1.1 s on this PC)
-rtsp_transport tcp; -vf scale=WxH (bilinear; with --sample-in ffmpeg: fps=N,scale=WxH); -pix_fmt bgr24 -fps_mode
passthrough -f rawvideo -flush_packets 1 to stdout. FFmpeg stderr goes to a log file and stdin is DEVNULL; the stdout
pipe is read continuously by a reader thread. FFmpeg is restarted 1 s after it exits.

Health: GET http://127.0.0.1:8030/healthz (counters). Stops when --stop-file exists (then writes --stats).
OPENBLAS_NUM_THREADS defaults to 1 before numpy is imported (numpy's default 8-thread OpenBLAS commits ~225 MB of private
memory for nothing: spike P0-4 measurements.numpy_import_commit; OpenVINO has its own thread pool).
"""
from __future__ import annotations

import os

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

import argparse  # noqa: E402
import hashlib  # noqa: E402
import json  # noqa: E402
import subprocess  # noqa: E402
import sys  # noqa: E402
import threading  # noqa: E402
import time  # noqa: E402
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer  # noqa: E402
from pathlib import Path  # noqa: E402

import numpy as np  # noqa: E402
import psutil  # noqa: E402

INPUT = 416
PAD = 114.0


class Mailbox:
    """One slot: put() replaces an unconsumed item (counted as a drop); get() waits for an item."""

    def __init__(self) -> None:
        self.cv = threading.Condition()
        self.item = None
        self.puts = 0
        self.drops = 0

    def put(self, item) -> None:
        with self.cv:
            if self.item is not None:
                self.drops += 1
            self.item = item
            self.puts += 1
            self.cv.notify()

    def get(self, timeout: float):
        with self.cv:
            if self.item is None:
                self.cv.wait(timeout)
            it, self.item = self.item, None
            return it


def mem(proc: psutil.Process) -> dict:
    mi = proc.memory_info()
    return {"private_mb": round(mi.private / 1048576, 1), "peak_private_mb": round(mi.peak_pagefile / 1048576, 1),
            "working_set_mb": round(mi.wset / 1048576, 1), "peak_working_set_mb": round(mi.peak_wset / 1048576, 1)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--ffmpeg", required=True)
    ap.add_argument("--threads", type=int, default=2)
    ap.add_argument("--fps", type=float, default=3.0)
    ap.add_argument("--width", type=int, default=416)
    ap.add_argument("--height", type=int, default=234)
    ap.add_argument("--hash-table", required=True, help="JSON {md5: frame number}")
    ap.add_argument("--out", required=True)
    ap.add_argument("--stats", required=True)
    ap.add_argument("--stop-file", required=True)
    ap.add_argument("--decoder-log", required=True)
    ap.add_argument("--health", default="127.0.0.1:8030")
    ap.add_argument("--sample-in", choices=["python", "ffmpeg"], default="python")
    a = ap.parse_args()
    proc = psutil.Process()
    stop = threading.Event()
    stop_file = Path(a.stop_file)
    table: dict[str, int] = json.loads(Path(a.hash_table).read_text(encoding="utf-8"))
    W, H = a.width, a.height
    FRAME = W * H * 3
    vf = (f"fps={a.fps:g}," if a.sample_in == "ffmpeg" else "") + f"scale={W}:{H}:flags=bilinear"
    cmd = [a.ffmpeg, "-hide_banner", "-nostdin", "-loglevel", "warning", "-fflags", "nobuffer", "-flags", "low_delay", "-threads", "1",
           "-rtsp_transport", "tcp", "-timeout", "10000000", "-i", a.url, "-map", "0:v:0", "-an", "-vf", vf, "-pix_fmt", "bgr24",
           "-fps_mode", "passthrough", "-f", "rawvideo", "-flush_packets", "1", "pipe:1"]
    st = {"pid": os.getpid(), "started_mono": time.monotonic(), "ffmpeg_starts": 0, "ffmpeg_exits": [], "ffmpeg_pids": [],
          "frames_read": 0, "frames_inferred": 0, "not_sampled": 0, "ticks_skipped": 0, "md5_unknown": 0, "last_t_done": None,
          "errors": [], "sample_in": a.sample_in, "sample_fps": a.fps,
          "ffmpeg_args": [x if not x.startswith("rtsp://") else "rtsp://***@" + x.split("@", 1)[-1] for x in cmd[1:]]}
    mb = Mailbox()

    def reader() -> None:
        errlog = open(a.decoder_log, "ab")
        try:
            while not stop.is_set():
                p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=errlog, bufsize=0)
                st["ffmpeg_starts"] += 1
                st["ffmpeg_pids"].append(p.pid)
                st["ffmpeg_pid"] = p.pid
                buf = bytearray(FRAME)
                view = memoryview(buf)
                seq = 0
                try:
                    while not stop.is_set():
                        got = 0
                        while got < FRAME:
                            n = p.stdout.readinto(view[got:])
                            if not n:
                                raise EOFError
                            got += n
                        t = time.monotonic()
                        data = bytes(buf)
                        seq += 1
                        st["frames_read"] += 1
                        mb.put((st["ffmpeg_starts"], seq, t, hashlib.md5(data).hexdigest(), data))
                except EOFError:
                    pass
                except (OSError, ValueError) as e:
                    st["errors"].append(f"reader {type(e).__name__}: {e}"[:200])
                finally:
                    if p.poll() is None:
                        p.terminate()
                        try:
                            p.wait(5)
                        except subprocess.TimeoutExpired:
                            p.kill()
                            p.wait(5)
                    st["ffmpeg_exits"].append({"rc": p.returncode, "t": round(time.monotonic() - st["started_mono"], 2), "frames": seq})
                    try:
                        p.stdout.close()
                    except OSError:
                        pass
                if not stop.is_set():
                    stop.wait(1.0)
        finally:
            errlog.close()

    class Health(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args) -> None:
            pass

        def do_GET(self) -> None:
            body = json.dumps({"ok": not stop.is_set(), "frames_read": st["frames_read"], "frames_inferred": st["frames_inferred"],
                               "not_sampled": st["not_sampled"], "ticks_skipped": st["ticks_skipped"],
                               "mailbox_stale_drops": mb.drops, "ffmpeg_starts": st["ffmpeg_starts"], "md5_unknown": st["md5_unknown"],
                               "last_age_hint_s": None if st["last_t_done"] is None else round(time.monotonic() - st["last_t_done"], 3)}).encode()
            self.send_response(200 if self.path == "/healthz" else 404)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    import openvino as ov
    core = ov.Core()
    t0 = time.perf_counter()
    model = core.read_model(a.model)
    cfg = {"PERFORMANCE_HINT": "LATENCY", "INFERENCE_NUM_THREADS": a.threads, "INFERENCE_PRECISION_HINT": "f32"}
    compiled = core.compile_model(model, "CPU", cfg)
    st["model_load_ms"] = round((time.perf_counter() - t0) * 1000, 1)
    eff = {}
    for k in ("PERFORMANCE_HINT", "INFERENCE_NUM_THREADS", "INFERENCE_PRECISION_HINT", "NUM_STREAMS", "EXECUTION_DEVICES"):
        try:
            eff[k] = str(compiled.get_property(k))
        except Exception as e:  # noqa: BLE001 - record what the runtime says
            eff[k] = f"unavailable: {type(e).__name__}"
    st["openvino"] = {"version": ov.get_version(), "requested": {k: str(v) for k, v in cfg.items()}, "effective": eff}
    req = compiled.create_infer_request()
    in_name = compiled.inputs[0].get_any_name()
    out_port = compiled.outputs[0]
    canvas = np.full((INPUT, INPUT, 3), PAD, dtype=np.float32)
    x = np.empty((1, 3, INPUT, INPUT), dtype=np.float32)
    x[0] = canvas.transpose(2, 0, 1)
    req.infer({in_name: x})  # warm-up on a blank canvas
    st["mem_after_load"] = mem(proc)

    host, port = a.health.rsplit(":", 1)
    health = ThreadingHTTPServer((host, int(port)), Health)
    health.daemon_threads = True
    threading.Thread(target=health.serve_forever, kwargs={"poll_interval": 0.5}, daemon=True, name="health").start()
    rt = threading.Thread(target=reader, daemon=True, name="pipe-reader")
    rt.start()

    out = open(a.out, "a", encoding="utf-8")
    n = 0
    last_stop_check = 0.0
    period = 1.0 / a.fps
    next_tick = None
    try:
        while True:
            now = time.monotonic()
            if now - last_stop_check > 0.5:
                last_stop_check = now
                if stop_file.exists():
                    break
            it = mb.get(0.5)
            if it is None:
                continue
            gen, seq, t_read, md5, data = it
            if a.sample_in == "python":
                if next_tick is None:
                    next_tick = t_read
                if t_read < next_tick:
                    st["not_sampled"] += 1
                    continue
                next_tick += period
                while next_tick <= t_read:  # inference ran long: skip the ticks that already passed
                    next_tick += period
                    st["ticks_skipped"] += 1
            t_inf0 = time.monotonic()
            frame = np.frombuffer(data, dtype=np.uint8).reshape(H, W, 3)
            canvas[:H, :W] = frame
            x[0] = canvas.transpose(2, 0, 1)
            t_pre = time.monotonic()
            raw = req.infer({in_name: x})[out_port]
            t_inf1 = time.monotonic()
            o = raw[0]
            score = o[:, 4] * o[:, 5:].max(axis=1)
            cands = int((score >= 0.3).sum())
            t_done = time.monotonic()
            idx = table.get(md5)
            if idx is None:
                st["md5_unknown"] += 1
            n += 1
            st["frames_inferred"] = n
            st["last_t_done"] = t_done
            out.write(json.dumps({"n": n, "gen": gen, "seq": seq, "idx": idx, "md5": md5[:12], "t_read": round(t_read, 6),
                                  "t_inf0": round(t_inf0, 6), "t_pre": round(t_pre, 6), "t_inf1": round(t_inf1, 6), "t_done": round(t_done, 6),
                                  "cands": cands, "drops": mb.drops, "read": st["frames_read"], "skipped_ticks": st["ticks_skipped"]},
                                 separators=(",", ":")) + "\n")
            out.flush()
    finally:
        stop.set()
        rt.join(15)
        health.shutdown()
        health.server_close()
        out.close()
        st["mailbox"] = {"puts": mb.puts, "stale_drops": mb.drops}
        st["mem_final"] = mem(proc)
        st["ended_mono"] = time.monotonic()
        st["modules"] = sorted(m for m in ("openvino", "onnxruntime", "numpy") if m in sys.modules)
        st["openblas_num_threads"] = os.environ.get("OPENBLAS_NUM_THREADS")
        Path(a.stats).write_text(json.dumps(st, indent=1, default=str), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
