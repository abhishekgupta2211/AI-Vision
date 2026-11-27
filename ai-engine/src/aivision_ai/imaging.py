"""Minimal PNG encoding and box drawing with numpy and zlib (no imaging library in the approved set)."""
from __future__ import annotations

import struct
import zlib

import numpy as np


def _chunk(tag: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)


def encode_png(rgb: np.ndarray, level: int = 6) -> bytes:
    if rgb.dtype != np.uint8 or rgb.ndim != 3 or rgb.shape[2] != 3:
        raise ValueError("expected an HxWx3 uint8 RGB image")
    h, w, _ = rgb.shape
    raw = b"".join(b"\x00" + rgb[y].tobytes() for y in range(h))  # filter type 0 per row
    return (b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + _chunk(b"IDAT", zlib.compress(raw, level)) + _chunk(b"IEND", b""))


def draw_box(img: np.ndarray, x1: float, y1: float, x2: float, y2: float, color=(174, 49, 53), thickness: int = 2) -> None:
    h, w = img.shape[:2]
    a, b = max(0, int(x1)), max(0, int(y1))
    c, d = min(w - 1, int(x2)), min(h - 1, int(y2))
    if c <= a or d <= b:
        return
    t = thickness
    img[b:b + t, a:c] = color
    img[d - t + 1:d + 1, a:c] = color
    img[b:d, a:a + t] = color
    img[b:d, c - t + 1:c + 1] = color


def draw_polygon(img: np.ndarray, poly: list[list[float]], color=(255, 200, 0)) -> None:
    """Outline a normalised polygon (simple line rasterisation)."""
    h, w = img.shape[:2]
    pts = [(p[0] * (w - 1), p[1] * (h - 1)) for p in poly]
    for i in range(len(pts)):
        (x0, y0), (x1, y1) = pts[i], pts[(i + 1) % len(pts)]
        n = int(max(abs(x1 - x0), abs(y1 - y0))) + 1
        xs = np.linspace(x0, x1, n).astype(int)
        ys = np.linspace(y0, y1, n).astype(int)
        img[np.clip(ys, 0, h - 1), np.clip(xs, 0, w - 1)] = color
