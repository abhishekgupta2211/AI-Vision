"""AI engine unit tests: geometry, episode rules, PNG, postprocessing, and real model loading and inference (AIM-02, AIM-08,
AIM-10 subset). Real inference uses synthetic frames only (no camera footage)."""
from __future__ import annotations

import struct
import sys
import zlib
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "ai-engine" / "src"))

from aivision_ai import detector as det  # noqa: E402
from aivision_ai.imaging import draw_box, encode_png  # noqa: E402
from aivision_ai.rules import EpisodeEngine, RuleConfig, point_in_polygon  # noqa: E402

ZONE = [[0.5, 0.0], [1.0, 0.0], [1.0, 1.0], [0.5, 1.0]]  # right half of the frame


def person(x1, y1, x2, y2, score=0.9):
    return det.Detection(x1, y1, x2, y2, score, det.PERSON)


@pytest.mark.parametrize("x,y,inside", [(0.75, 0.5, True), (0.25, 0.5, False), (0.5001, 0.99, True), (1.2, 0.5, False)])
def test_point_in_polygon(x, y, inside):
    assert point_in_polygon(x, y, ZONE) is inside


def test_intrusion_needs_min_duration_inside_zone_and_respects_cooldown():
    e = EpisodeEngine(RuleConfig("restricted_zone_intrusion", 0.5, 1000, 30, ZONE))
    inside, outside = person(400, 100, 500, 300), person(50, 100, 150, 300)
    assert e.step(0.0, [outside], 640, 360) is None          # foot outside the zone
    assert e.step(0.3, [inside], 640, 360) is None           # episode starts
    assert e.step(0.9, [inside], 640, 360) is None           # 0.6 s < 1 s
    em = e.step(1.4, [inside], 640, 360)                     # 1.1 s >= 1 s -> event
    assert em is not None and em.started_at == 0.3 and em.peak_confidence == pytest.approx(0.9)
    assert e.step(1.7, [inside], 640, 360) is None           # same episode: no second event
    assert e.step(6.0, [], 640, 360) is None                 # episode ends after 3 s without hits
    assert e.step(7.0, [inside], 640, 360) is None
    assert e.step(8.5, [inside], 640, 360) is None           # cooldown (30 s from 1.4) suppresses
    assert e.step(40.0, [inside], 640, 360) is None          # new episode starts after cooldown (frames every 0.6 s)...
    assert e.step(40.6, [inside], 640, 360) is None
    assert e.step(41.2, [inside], 640, 360) is not None      # ...and becomes an event after 1 s


def test_short_gaps_are_bridged_and_low_confidence_ignored():
    e = EpisodeEngine(RuleConfig("person_detection", 0.6, 1000, 60, None))
    assert e.step(0.0, [person(1, 1, 50, 100, 0.95)], 640, 360) is None
    assert e.step(0.5, [person(1, 1, 50, 100, 0.4)], 640, 360) is None    # below threshold: no hit
    assert e.step(0.9, [person(1, 1, 50, 100, 0.95)], 640, 360) is None   # 0.9 s gap bridged, 0.9 s < 1 s
    assert e.step(1.1, [person(1, 1, 50, 100, 0.95)], 640, 360) is not None  # same episode reaches 1 s
    e2 = EpisodeEngine(RuleConfig("person_detection", 0.6, 1000, 60, None))
    assert e2.step(0.0, [person(1, 1, 50, 100, 0.95)], 640, 360) is None
    assert e2.step(1.5, [person(1, 1, 50, 100, 0.95)], 640, 360) is None  # 1.5 s gap: a new episode starts at 1.5
    assert e2.step(2.0, [person(1, 1, 50, 100, 0.95)], 640, 360) is None  # 0.5 s into the new episode
    assert e2.step(2.6, [person(1, 1, 50, 100, 0.95)], 640, 360) is not None  # 1.1 s into the new episode


def test_png_encoder_produces_valid_png():
    img = np.zeros((20, 30, 3), np.uint8)
    draw_box(img, 2, 2, 25, 15)
    png = encode_png(img)
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    w, h = struct.unpack(">II", png[16:24])
    assert (w, h) == (30, 20)
    idat_len = struct.unpack(">I", png[33:37])[0]
    raw = zlib.decompress(png[41:41 + idat_len])
    assert len(raw) == h * (1 + w * 3)
    assert img[2, 10].tolist() == [174, 49, 53]


def test_postprocess_decodes_and_suppresses_duplicates():
    g, m = det.grids()
    raw = np.full((1, g.shape[0], 85), -10.0, np.float32)
    raw[0, :, 4] = 0.0
    a = 100  # one stride-8 anchor
    cx_cell, cy_cell = g[a]
    for k in (a, a + 1):  # two overlapping candidates of the same person
        raw[0, k, 0:2] = [0.5, 0.5]
        raw[0, k, 2:4] = np.log(40 / 8)
        raw[0, k, 4] = 0.95
        raw[0, k, 5] = 0.9
    dets = det.postprocess(raw, ratio=1.0, score_thr=0.5)
    assert len(dets) == 1 and dets[0].cls == det.PERSON and dets[0].score == pytest.approx(0.855, abs=1e-3)
    assert det.postprocess(raw, ratio=1.0, score_thr=0.9) == []


def test_model_hash_is_verified_before_loading():
    with pytest.raises(RuntimeError, match="hash mismatch"):
        det.Detector(expected_sha256="0" * 64)


def test_real_inference_on_synthetic_frames():
    d = det.Detector(threads=2)
    assert d.model_sha256 == det.MODEL_SHA256 and d.inferences == 3  # warm-up
    rng = np.random.default_rng(7)
    frame = rng.integers(0, 255, (360, 640, 3), dtype=np.uint8)
    raw = d.raw(det.letterbox(frame)[0])
    assert raw.shape == (1, 3549, 85) and np.isfinite(raw).all()
    out = d.detect(frame)
    assert isinstance(out, list) and all(x.cls == det.PERSON for x in out)
    assert d.inferences == 5 and d.stats()["infer_ms_p50"] is not None
