"""YOLOX-Tiny 416 person detector on OpenVINO (f32, CPU), as measured in spike P0-4 (ADR 0007).

- The model file is checked against the pinned SHA-256 before loading (D-173); a mismatch refuses to start.
- Preprocessing follows YOLOX exactly: scale to fit, top-left on a 114 canvas, BGR, float32 0..255, NCHW.
- Postprocessing decodes the raw head (grids x strides), filters by objectness x class score and runs class-wise NMS.
"""
from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
MODEL_PATH = ROOT / ".tools" / "models" / "yolox_tiny-0.1.1rc0" / "yolox_tiny.onnx"
MODEL_SHA256 = "427cc366d34e27ff7a03e2899b5e3671425c262ea2291f88bb942bc1cc70b0f7"  # scripts/toolchain.lock.json
INPUT_SIZE = 416
STRIDES = (8, 16, 32)
PAD_VALUE = 114.0
PERSON = 0  # COCO class id


@dataclass(frozen=True)
class Detection:
    x1: float
    y1: float
    x2: float
    y2: float
    score: float
    cls: int

    @property
    def foot(self) -> tuple[float, float]:
        """Bottom-centre point: where a person stands, the point tested against zones."""
        return ((self.x1 + self.x2) / 2, self.y2)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def resize_bilinear_u8(img: np.ndarray, out_w: int, out_h: int) -> np.ndarray:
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
    h, w = img_bgr.shape[:2]
    r = min(size / h, size / w)
    nw, nh = int(w * r), int(h * r)
    canvas = np.full((size, size, 3), PAD_VALUE, dtype=np.float32)
    canvas[:nh, :nw] = resize_bilinear_u8(img_bgr, nw, nh)
    return np.ascontiguousarray(canvas.transpose(2, 0, 1)[None], dtype=np.float32), r


_GRIDS: dict[int, tuple[np.ndarray, np.ndarray]] = {}


def grids(size: int = INPUT_SIZE) -> tuple[np.ndarray, np.ndarray]:
    if size not in _GRIDS:
        g, m = [], []
        for s in STRIDES:
            n = size // s
            yv, xv = np.meshgrid(np.arange(n), np.arange(n), indexing="ij")
            g.append(np.stack((xv, yv), 2).reshape(-1, 2))
            m.append(np.full((n * n, 1), s))
        _GRIDS[size] = (np.concatenate(g).astype(np.float32), np.concatenate(m).astype(np.float32))
    return _GRIDS[size]


def nms(boxes: np.ndarray, scores: np.ndarray, iou: float) -> list[int]:
    order = np.argsort(-scores)
    keep: list[int] = []
    while order.size:
        i = int(order[0])
        keep.append(i)
        if order.size == 1:
            break
        rest = order[1:]
        xx1 = np.maximum(boxes[i, 0], boxes[rest, 0])
        yy1 = np.maximum(boxes[i, 1], boxes[rest, 1])
        xx2 = np.minimum(boxes[i, 2], boxes[rest, 2])
        yy2 = np.minimum(boxes[i, 3], boxes[rest, 3])
        inter = np.clip(xx2 - xx1, 0, None) * np.clip(yy2 - yy1, 0, None)
        area_i = (boxes[i, 2] - boxes[i, 0]) * (boxes[i, 3] - boxes[i, 1])
        area_r = (boxes[rest, 2] - boxes[rest, 0]) * (boxes[rest, 3] - boxes[rest, 1])
        overlap = inter / np.maximum(area_i + area_r - inter, 1e-9)
        order = rest[overlap <= iou]
    return keep


def postprocess(raw: np.ndarray, ratio: float, *, score_thr: float, iou_thr: float = 0.45, classes: tuple[int, ...] | None = (PERSON,),
                size: int = INPUT_SIZE) -> list[Detection]:
    out = raw[0].astype(np.float32)
    g, m = grids(size)
    xy = (out[:, :2] + g) * m
    wh = np.exp(np.clip(out[:, 2:4], -50, 50)) * m
    cls_scores = out[:, 5:]
    cls_id = cls_scores.argmax(axis=1)
    score = out[:, 4] * cls_scores.max(axis=1)
    mask = score >= score_thr
    if classes is not None:
        mask &= np.isin(cls_id, classes)
    if not mask.any():
        return []
    xy, wh, score, cls_id = xy[mask], wh[mask], score[mask], cls_id[mask]
    boxes = np.concatenate([xy - wh / 2, xy + wh / 2], axis=1) / ratio
    dets: list[Detection] = []
    for c in np.unique(cls_id):
        idx = np.where(cls_id == c)[0]
        for k in nms(boxes[idx], score[idx], iou_thr):
            b = boxes[idx[k]]
            dets.append(Detection(float(b[0]), float(b[1]), float(b[2]), float(b[3]), float(score[idx[k]]), int(c)))
    return sorted(dets, key=lambda d: -d.score)


class Detector:
    """Loads, verifies and warms up the model; detect() runs real inference on one BGR frame."""

    def __init__(self, model_path: Path = MODEL_PATH, *, threads: int = 2, expected_sha256: str = MODEL_SHA256) -> None:
        actual = sha256_file(model_path)
        if actual != expected_sha256:
            raise RuntimeError(f"model hash mismatch: {actual} != pinned {expected_sha256}; refusing to load")
        import openvino as ov

        core = ov.Core()
        compiled = core.compile_model(core.read_model(str(model_path)), "CPU",
                                      {"PERFORMANCE_HINT": "LATENCY", "INFERENCE_NUM_THREADS": threads, "INFERENCE_PRECISION_HINT": "f32"})
        self._req = compiled.create_infer_request()
        self._in = compiled.inputs[0].get_any_name()
        self._out = compiled.outputs[0]
        self.model_sha256 = actual
        self.runtime = f"openvino {ov.get_version()}"
        self.inferences = 0
        self.infer_ms: list[float] = []
        warm = np.full((360, 640, 3), 114, np.uint8)
        for _ in range(3):
            self.raw(letterbox(warm)[0])

    def raw(self, tensor: np.ndarray) -> np.ndarray:
        t0 = time.perf_counter()
        out = self._req.infer({self._in: tensor})[self._out]
        self.infer_ms = (self.infer_ms + [(time.perf_counter() - t0) * 1000])[-500:]
        self.inferences += 1
        return out

    def detect(self, frame_bgr: np.ndarray, *, score_thr: float = 0.5) -> list[Detection]:
        tensor, ratio = letterbox(frame_bgr)
        return postprocess(self.raw(tensor), ratio, score_thr=score_thr)

    def stats(self) -> dict:
        s = sorted(self.infer_ms)
        pct = (lambda q: round(s[min(len(s) - 1, int(q * len(s)))], 2)) if s else (lambda q: None)
        return {"inferences": self.inferences, "infer_ms_p50": pct(0.5), "infer_ms_p95": pct(0.95), "model_sha256": self.model_sha256,
                "runtime": self.runtime}
