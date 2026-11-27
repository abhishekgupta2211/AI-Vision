"""Spike P0-4 worker: benchmark ONE detector backend in THIS process (docs/phases/PHASE0_SPIKES.md, P0-4).

Usage (started by tests/spikes/test_p0_4_detector_benchmark.py, one process per backend and thread count):
  python detector_bench_worker.py --backend openvino|onnxruntime --threads N --model <onnx> --out <json> --npy <frame0.npy>

Only the chosen runtime is imported (the other one must never appear in sys.modules). Frames are synthetic: seeded random
noise plus drawn rectangles in a 640x360 BGR uint8 image, letterboxed to 416x416 the YOLOX way (top-left placement,
pad value 114, BGR order kept, float32 0..255, no mean/std, NCHW). No video clip or camera footage is used.

The module also holds the numpy-only helpers (synthetic frames, letterbox, YOLOX grid decode) that the parent test
imports; importing this module never imports OpenVINO or ONNX Runtime.
"""
from __future__ import annotations

import argparse
import gc
import hashlib
import json
import os
import platform
import sys
import time
from pathlib import Path

import numpy as np
import psutil

INPUT_SIZE = 416
PAD_VALUE = 114.0
STRIDES = (8, 16, 32)
NUM_CLASSES = 80
SOURCE_W, SOURCE_H = 640, 360  # the synthetic main-stream size used elsewhere in Phase 0
N_FRAMES = 8
FRAME_SEED = 20261127
BLUE_MARK = (40, 40, 120, 100)   # x0, y0, x1, y1 in the source frame, BGR (255, 0, 0)
RED_MARK = (520, 260, 600, 330)  # BGR (0, 0, 255)


# ----------------------------------------------------------------------------------------------- shared numpy helpers
def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def synthetic_frame(seed: int, w: int = SOURCE_W, h: int = SOURCE_H) -> np.ndarray:
    """BGR uint8 HxWx3: uniform random noise, 6-12 filled random rectangles, then a pure blue and a pure red marker."""
    rng = np.random.default_rng(seed)
    img = rng.integers(0, 256, size=(h, w, 3), dtype=np.uint8)
    for _ in range(int(rng.integers(6, 13))):
        x0, y0 = int(rng.integers(0, w - 40)), int(rng.integers(0, h - 40))
        x1, y1 = int(min(w, x0 + rng.integers(30, w // 2))), int(min(h, y0 + rng.integers(30, h // 2)))
        img[y0:y1, x0:x1] = rng.integers(0, 256, size=3, dtype=np.uint8)
    bx0, by0, bx1, by1 = BLUE_MARK
    img[by0:by1, bx0:bx1] = (255, 0, 0)
    rx0, ry0, rx1, ry1 = RED_MARK
    img[ry0:ry1, rx0:rx1] = (0, 0, 255)
    return img


def resize_bilinear_u8(img: np.ndarray, out_w: int, out_h: int) -> np.ndarray:
    """Bilinear resize with half-pixel centres (the cv2.INTER_LINEAR convention), rounded back to uint8 as YOLOX does."""
    h, w = img.shape[:2]
    ys = np.clip((np.arange(out_h) + 0.5) * (h / out_h) - 0.5, 0, h - 1)
    xs = np.clip((np.arange(out_w) + 0.5) * (w / out_w) - 0.5, 0, w - 1)
    y0 = np.floor(ys).astype(np.int64)
    x0 = np.floor(xs).astype(np.int64)
    y1 = np.minimum(y0 + 1, h - 1)
    x1 = np.minimum(x0 + 1, w - 1)
    wy = (ys - y0).astype(np.float32)[:, None, None]
    wx = (xs - x0).astype(np.float32)[None, :, None]
    f = img.astype(np.float32)
    top = f[y0][:, x0] * (1 - wx) + f[y0][:, x1] * wx
    bot = f[y1][:, x0] * (1 - wx) + f[y1][:, x1] * wx
    return np.clip(np.rint(top * (1 - wy) + bot * wy), 0, 255).astype(np.uint8)


def letterbox(img_bgr: np.ndarray, size: int = INPUT_SIZE) -> tuple[np.ndarray, float]:
    """YOLOX preproc: scale to fit, place top-left on a 114 canvas, keep BGR, float32 0..255, HWC -> NCHW, contiguous."""
    h, w = img_bgr.shape[:2]
    r = min(size / h, size / w)
    nw, nh = int(w * r), int(h * r)
    canvas = np.full((size, size, 3), PAD_VALUE, dtype=np.float32)
    canvas[:nh, :nw] = resize_bilinear_u8(img_bgr, nw, nh)
    return np.ascontiguousarray(canvas.transpose(2, 0, 1)[None], dtype=np.float32), r


def synthetic_batch() -> list[np.ndarray]:
    return [letterbox(synthetic_frame(FRAME_SEED + i))[0] for i in range(N_FRAMES)]


def tensors_sha256(frames: list[np.ndarray]) -> str:
    h = hashlib.sha256()
    for f in frames:
        h.update(f.tobytes())
    return h.hexdigest()


def yolox_grids(size: int = INPUT_SIZE, strides=STRIDES) -> tuple[np.ndarray, np.ndarray]:
    grids, mult = [], []
    for s in strides:
        n = size // s
        yv, xv = np.meshgrid(np.arange(n), np.arange(n), indexing="ij")
        grids.append(np.stack((xv, yv), 2).reshape(-1, 2))
        mult.append(np.full((n * n, 1), s))
    return np.concatenate(grids).astype(np.float32), np.concatenate(mult).astype(np.float32)


def decode(raw: np.ndarray, size: int = INPUT_SIZE) -> dict:
    """Decode a raw YOLOX head output [1, A, 5 + C] (the demo_postprocess step) and describe the layout."""
    out = raw[0].astype(np.float64)
    grids, mult = yolox_grids(size)
    xy = (out[:, :2] + grids) * mult
    wh = np.exp(np.clip(out[:, 2:4], -50, 50)) * mult
    obj = out[:, 4]
    cls = out[:, 5:]
    score = obj * cls.max(axis=1)
    cls_id = cls.argmax(axis=1)
    margin = mult[:, 0]
    inside = (xy[:, 0] >= -margin) & (xy[:, 0] <= size + margin) & (xy[:, 1] >= -margin) & (xy[:, 1] <= size + margin)
    order = np.argsort(-score)[:5]
    top = [{"anchor": int(i), "stride": int(mult[i, 0]), "class_id": int(cls_id[i]), "score": round(float(score[i]), 4),
            "box_cxcywh": [round(float(v), 1) for v in (*xy[i], *wh[i])]} for i in order]
    per_stride = {}
    start = 0
    for s in STRIDES:
        n = (size // s) ** 2
        per_stride[str(s)] = {"grid": f"{size // s}x{size // s}", "anchors": n, "first_anchor": start}
        start += n
    return {"anchors": int(out.shape[0]), "channels": int(out.shape[1]), "expected_anchors": int(sum((size // s) ** 2 for s in STRIDES)),
            "per_stride": per_stride, "all_finite": bool(np.isfinite(out).all()),
            "raw_xy_abs_median": round(float(np.median(np.abs(out[:, :2]))), 4), "raw_xy_min_max": [round(float(out[:, :2].min()), 3), round(float(out[:, :2].max()), 3)],
            "raw_wh_min_max": [round(float(out[:, 2:4].min()), 3), round(float(out[:, 2:4].max()), 3)],
            "obj_min_max": [round(float(obj.min()), 6), round(float(obj.max()), 6)],
            "cls_min_max": [round(float(cls.min()), 6), round(float(cls.max()), 6)],
            "decoded_centres_inside_canvas_frac": round(float(inside.mean()), 5),
            "decoded_wh_positive_finite": bool(np.isfinite(wh).all() and (wh > 0).all()),
            "candidates_score_ge_0_3": int((score >= 0.3).sum()), "max_score": round(float(score.max()), 4), "top5_by_score": top}


def stats_ms(samples_ns: list[int]) -> dict:
    a = np.asarray(samples_ns, dtype=np.float64) / 1e6
    return {"n": int(a.size), "p50": round(float(np.percentile(a, 50)), 3), "p95": round(float(np.percentile(a, 95)), 3),
            "p99": round(float(np.percentile(a, 99)), 3), "mean": round(float(a.mean()), 3), "std": round(float(a.std()), 3),
            "min": round(float(a.min()), 3), "max": round(float(a.max()), 3)}


# ------------------------------------------------------------------------------------------------------ worker part
def mem(proc: psutil.Process) -> dict:
    mi = proc.memory_info()
    return {"private_mb": round(mi.private / 1048576, 1), "peak_private_mb": round(mi.peak_pagefile / 1048576, 1),
            "working_set_mb": round(mi.wset / 1048576, 1), "peak_working_set_mb": round(mi.peak_wset / 1048576, 1),
            "threads": proc.num_threads()}


def tensor_desc(name: str, names: list[str], shape, dtype: str) -> dict:
    return {"name": name, "names": names, "shape": list(shape), "dtype": dtype}


def load_openvino(model: Path, threads: int) -> tuple:
    import openvino as ov
    core = ov.Core()
    t0 = time.perf_counter()
    m = core.read_model(str(model))
    t1 = time.perf_counter()
    cfg = {"PERFORMANCE_HINT": "LATENCY", "INFERENCE_NUM_THREADS": threads, "INFERENCE_PRECISION_HINT": "f32"}
    compiled = core.compile_model(m, "CPU", cfg)
    t2 = time.perf_counter()

    def desc(p) -> dict:
        ps = p.get_partial_shape()
        shape = [d.get_length() if d.is_static else str(d) for d in ps]
        return tensor_desc(p.get_any_name(), sorted(p.get_names()), shape, p.get_element_type().get_type_name())

    io = {"inputs": [desc(p) for p in m.inputs], "outputs": [desc(p) for p in m.outputs],
          "compiled_inputs": [desc(p) for p in compiled.inputs], "compiled_outputs": [desc(p) for p in compiled.outputs]}
    props = {}
    for k in ("PERFORMANCE_HINT", "INFERENCE_NUM_THREADS", "INFERENCE_PRECISION_HINT", "NUM_STREAMS", "OPTIMAL_NUMBER_OF_INFER_REQUESTS",
              "ENABLE_HYPER_THREADING", "ENABLE_CPU_PINNING", "SCHEDULING_CORE_TYPE", "EXECUTION_DEVICES", "EXECUTION_MODE_HINT"):
        try:
            props[k] = str(compiled.get_property(k))
        except Exception as e:  # noqa: BLE001 - record what the runtime says
            props[k] = f"unavailable: {type(e).__name__}"
    device = {}
    for k in ("FULL_DEVICE_NAME", "OPTIMIZATION_CAPABILITIES"):
        try:
            device[k] = str(core.get_property("CPU", k))
        except Exception as e:  # noqa: BLE001
            device[k] = f"unavailable: {type(e).__name__}"
    req = compiled.create_infer_request()
    in_name = compiled.inputs[0].get_any_name()
    out_port = compiled.outputs[0]

    def infer(x: np.ndarray) -> np.ndarray:
        return req.infer({in_name: x})[out_port]

    info = {"runtime": "openvino", "version": ov.get_version(), "device": "CPU", "requested_config": {k: str(v) for k, v in cfg.items()},
            "effective_config": props, "device_info": device, "available_devices": list(core.available_devices),
            "read_model_ms": round((t1 - t0) * 1e3, 1), "compile_ms": round((t2 - t1) * 1e3, 1), "load_total_ms": round((t2 - t0) * 1e3, 1),
            "io": io, "call": "InferRequest.infer({input: tensor})[output] (one reused request, outputs copied by the API)"}
    return infer, info


def load_onnxruntime(model: Path, threads: int) -> tuple:
    import onnxruntime as ort
    telemetry = "not available"
    if hasattr(ort, "disable_telemetry_events"):
        ort.disable_telemetry_events()
        telemetry = "disable_telemetry_events() called"
    so = ort.SessionOptions()
    so.intra_op_num_threads = threads
    so.inter_op_num_threads = 1
    so.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    so.log_severity_level = 3
    t0 = time.perf_counter()
    sess = ort.InferenceSession(str(model), sess_options=so, providers=["CPUExecutionProvider"])
    t1 = time.perf_counter()
    dt = {"tensor(float)": "f32", "tensor(float16)": "f16", "tensor(double)": "f64", "tensor(uint8)": "u8", "tensor(int64)": "i64"}

    def desc(a) -> dict:
        return tensor_desc(a.name, [a.name], [d if isinstance(d, int) else str(d) for d in a.shape], dt.get(a.type, a.type))

    io = {"inputs": [desc(a) for a in sess.get_inputs()], "outputs": [desc(a) for a in sess.get_outputs()]}
    eff = sess.get_session_options()
    in_name = sess.get_inputs()[0].name
    out_name = sess.get_outputs()[0].name

    def infer(x: np.ndarray) -> np.ndarray:
        return sess.run([out_name], {in_name: x})[0]

    info = {"runtime": "onnxruntime", "version": ort.__version__, "device": "CPU", "providers_used": sess.get_providers(),
            "providers_available": ort.get_available_providers(), "telemetry": telemetry,
            "requested_config": {"intra_op_num_threads": threads, "inter_op_num_threads": 1, "execution_mode": "ORT_SEQUENTIAL",
                                 "graph_optimization_level": "ORT_ENABLE_ALL", "providers": ["CPUExecutionProvider"]},
            "effective_config": {"intra_op_num_threads": eff.intra_op_num_threads, "inter_op_num_threads": eff.inter_op_num_threads,
                                 "execution_mode": str(eff.execution_mode), "graph_optimization_level": str(eff.graph_optimization_level)},
            "session_create_ms": round((t1 - t0) * 1e3, 1), "load_total_ms": round((t1 - t0) * 1e3, 1), "io": io,
            "call": "InferenceSession.run([output], {input: tensor})[0]"}
    return infer, info


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend", required=True, choices=["openvino", "onnxruntime"])
    ap.add_argument("--threads", required=True, type=int)
    ap.add_argument("--model", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--npy", required=True)
    ap.add_argument("--warmup", type=int, default=20)
    ap.add_argument("--iters", type=int, default=200)
    a = ap.parse_args()
    proc = psutil.Process()
    started = time.time()
    res: dict = {"backend": a.backend, "threads": a.threads, "pid": os.getpid(), "create_time": proc.create_time(), "python": platform.python_version(),
                 "numpy": np.__version__, "started_epoch": started, "env": {k: os.environ.get(k) for k in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS")},
                 "mem": {"after_imports": mem(proc)}}
    model = Path(a.model)
    t = time.perf_counter()
    res["model_sha256"] = sha256_file(model)
    res["model_bytes"] = model.stat().st_size
    res["hash_ms"] = round((time.perf_counter() - t) * 1e3, 1)

    frames = synthetic_batch()
    res["frames"] = {"count": len(frames), "shape": list(frames[0].shape), "dtype": str(frames[0].dtype), "tensors_sha256": tensors_sha256(frames),
                     "seed": FRAME_SEED, "source": f"{SOURCE_W}x{SOURCE_H} BGR noise + rectangles"}
    res["mem"]["after_frames"] = mem(proc)

    infer, info = (load_openvino if a.backend == "openvino" else load_onnxruntime)(model, a.threads)
    res["runtime"] = info
    res["mem"]["after_load"] = mem(proc)

    out0 = infer(frames[0])
    res["first_output"] = {"shape": list(out0.shape), "dtype": str(out0.dtype)}
    for i in range(a.warmup):
        infer(frames[i % len(frames)])
    res["mem"]["after_warmup"] = mem(proc)

    gc.collect()
    samples: list[int] = []
    cpu0 = proc.cpu_times()
    w0 = time.perf_counter_ns()
    for i in range(a.iters):
        x = frames[i % len(frames)]
        t0 = time.perf_counter_ns()
        infer(x)
        samples.append(time.perf_counter_ns() - t0)
    wall_ns = time.perf_counter_ns() - w0
    cpu1 = proc.cpu_times()
    cpu_s = (cpu1.user - cpu0.user) + (cpu1.system - cpu0.system)
    res["warmup_iterations"] = a.warmup + 1  # +1: the first call that captured the output layout
    res["latency_ms"] = stats_ms(samples)
    res["latency_raw_ms"] = " ".join(f"{s / 1e6:.3f}" for s in samples)
    res["timed_wall_s"] = round(wall_ns / 1e9, 3)
    res["throughput_fps_single_request"] = round(a.iters / (wall_ns / 1e9), 2)
    res["cpu_ms_per_inference"] = round(cpu_s * 1e3 / a.iters, 2)
    res["cpu_cores_busy_avg"] = round(cpu_s / (wall_ns / 1e9), 2)
    res["mem"]["after_timed"] = mem(proc)

    out_check = infer(frames[0])
    np.save(a.npy, out_check)
    res["frame0_repeatable_max_abs_diff"] = float(np.max(np.abs(out_check.astype(np.float64) - out0.astype(np.float64))))
    res["decode_frame0"] = decode(out_check)
    res["modules_loaded"] = sorted(m for m in ("openvino", "onnxruntime") if m in sys.modules)
    res["inet_sockets"] = len(proc.net_connections(kind="inet"))
    res["mem"]["final"] = mem(proc)
    res["peak_private_mb"] = res["mem"]["final"]["peak_private_mb"]
    res["peak_working_set_mb"] = res["mem"]["final"]["peak_working_set_mb"]
    res["ended_epoch"] = time.time()
    Path(a.out).write_text(json.dumps(res, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
