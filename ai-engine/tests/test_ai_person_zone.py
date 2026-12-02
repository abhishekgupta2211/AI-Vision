"""Person detection honours an optional zone (rules.py EpisodeEngine.qualifying).

With a zone, only people whose reference point (Detection.foot, the bottom-centre of the box) is inside it qualify, for
person detection exactly as for restricted zone intrusion, decided by the same even-odd point_in_polygon. A person cut
off at the edge of the picture (boxes are not clipped to the frame) counts for a zone drawn to that edge, so a
full-frame zone selects the same people as no zone. Without a zone, person detection looks at the whole frame and
intrusion never fires. Synthetic boxes only (no model, no footage).
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "ai-engine" / "src"))

from aivision_ai import detector as det  # noqa: E402
from aivision_ai.rules import EpisodeEngine, RuleConfig, point_in_polygon  # noqa: E402

W, H = 640, 360
RIGHT_HALF = [[0.5, 0.0], [1.0, 0.0], [1.0, 1.0], [0.5, 1.0]]
TOP_HALF = [[0.0, 0.0], [1.0, 0.0], [1.0, 0.5], [0.0, 0.5]]
# an L: the whole left column and the bottom row; the top-right quarter is the notch (outside)
L_SHAPE = [[0.0, 0.0], [0.5, 0.0], [0.5, 0.5], [1.0, 0.5], [1.0, 1.0], [0.0, 1.0]]
MODULES = ("person_detection", "restricted_zone_intrusion")


def person(fx1, fy1, fx2, fy2, score=0.9):
    """A person box given in fractions of the frame."""
    return det.Detection(fx1 * W, fy1 * H, fx2 * W, fy2 * H, score, det.PERSON)


def engine(module, zone, confidence=0.5, min_duration_ms=1000, cooldown_s=30):
    return EpisodeEngine(RuleConfig(module, confidence, min_duration_ms, cooldown_s, zone))


def feed(e, dets, seconds, t0=0.0, step=0.4):
    """Feeds the same detections every `step` seconds for `seconds`; returns the emissions."""
    emissions = []
    t = t0
    while t <= t0 + seconds + 1e-9:
        em = e.step(t, dets, W, H)
        if em is not None:
            emissions.append(em)
        t += step
    return emissions


def test_person_detection_with_a_zone_ignores_people_outside_it():
    outside = person(0.1, 0.2, 0.3, 0.8)   # left half: foot at x 0.2
    inside = person(0.6, 0.2, 0.8, 0.8)    # right half: foot at x 0.7
    e = engine("person_detection", RIGHT_HALF)
    assert e.qualifying([outside], W, H) == []
    assert feed(e, [outside], seconds=10) == []  # seen for 10 s, never an event
    ems = feed(e, [inside], seconds=2, t0=20.0)
    assert len(ems) == 1 and ems[0].started_at == pytest.approx(20.0)
    # people outside the zone in the same frame are not part of the event (nor boxed on its snapshot)
    e2 = engine("person_detection", RIGHT_HALF)
    ems = feed(e2, [outside, inside], seconds=2)
    assert len(ems) == 1 and ems[0].detections == [inside]


@pytest.mark.parametrize("module", MODULES)
def test_the_zone_is_tested_at_the_foot_point_for_both_modules(module):
    e = engine(module, TOP_HALF)
    head_in_feet_out = person(0.4, 0.2, 0.6, 0.75)   # box centre y 0.475 inside, foot y 0.75 outside
    feet_in = person(0.4, 0.05, 0.6, 0.45)           # foot y 0.45 inside
    assert e.qualifying([head_in_feet_out], W, H) == []
    assert e.qualifying([feet_in], W, H) == [feet_in]


def test_both_modules_select_the_same_people_with_the_same_zone():
    grid = [person(x, y, x + 0.1, y + h) for x in (0.0, 0.2, 0.45, 0.5, 0.7, 0.9) for y in (0.0, 0.3, 0.55)
            for h in (0.1, 0.4)]
    for zone in (RIGHT_HALF, TOP_HALF, L_SHAPE):
        a = engine("person_detection", zone).qualifying(grid, W, H)
        b = engine("restricted_zone_intrusion", zone).qualifying(grid, W, H)
        assert a == b and 0 < len(a) < len(grid), (zone, len(a), len(b))
        for d in grid:
            fx, fy = d.foot
            assert (d in a) is point_in_polygon(fx / W, fy / H, zone)


@pytest.mark.parametrize("module", MODULES)
def test_a_concave_zone_uses_the_even_odd_rule(module):
    e = engine(module, L_SHAPE)
    in_notch = person(0.65, 0.1, 0.85, 0.4)   # foot (0.75, 0.4): the cut-out top-right quarter
    in_column = person(0.1, 0.1, 0.3, 0.4)    # foot (0.2, 0.4): the left column
    in_row = person(0.65, 0.5, 0.85, 0.9)     # foot (0.75, 0.9): the bottom row
    assert e.qualifying([in_notch], W, H) == []
    assert e.qualifying([in_column, in_row], W, H) == [in_column, in_row]


@pytest.mark.parametrize("zone", [None, []])
def test_person_detection_without_a_zone_looks_at_the_whole_frame(zone):
    corners = [person(0.0, 0.0, 0.05, 0.1), person(0.95, 0.9, 1.0, 1.0), person(0.45, 0.4, 0.55, 0.6)]
    e = engine("person_detection", zone)
    assert e.qualifying(corners, W, H) == corners
    assert len(feed(e, corners, seconds=2)) == 1


@pytest.mark.parametrize("zone", [None, []])
def test_intrusion_without_a_zone_never_fires(zone):
    e = engine("restricted_zone_intrusion", zone)
    everywhere = [person(x, 0.2, x + 0.1, 0.9) for x in (0.0, 0.3, 0.6, 0.9)]
    assert e.qualifying(everywhere, W, H) == []
    assert feed(e, everywhere, seconds=10) == []


# Zones can reach the frame edges (the editor clamps points to 0..1), and YOLOX boxes are not clipped to the frame
# (detector.postprocess): a person close to the camera is often cut off at the bottom of the picture, so the foot point
# lies on or below the bottom edge. Such a person stands in a zone drawn down to that edge.
FULL_FRAME = [[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0]]
BOTTOM_HALF = [[0.0, 0.5], [1.0, 0.5], [1.0, 1.0], [0.0, 1.0]]


@pytest.mark.parametrize("module", MODULES)
@pytest.mark.parametrize("y2", [0.99, 1.0, 1.05, 1.4])
def test_a_person_cut_off_at_the_frame_bottom_is_inside_a_zone_drawn_to_that_edge(module, y2):
    cut_off = person(0.4, 0.55, 0.6, y2)
    for zone in (FULL_FRAME, BOTTOM_HALF):
        assert engine(module, zone).qualifying([cut_off], W, H) == [cut_off], (zone, y2)
    # kept on the bottom edge, not moved into the picture: a zone that does not reach the bottom still misses them
    assert engine(module, TOP_HALF).qualifying([cut_off], W, H) == []


@pytest.mark.parametrize("module", MODULES)
def test_a_person_cut_off_at_a_side_is_inside_a_zone_drawn_to_that_side(module):
    beyond_right = person(0.9, 0.2, 1.3, 0.8)    # foot x 1.1
    on_right = person(0.9, 0.2, 1.1, 0.8)        # foot x exactly 1.0
    beyond_left = person(-0.4, 0.2, 0.2, 0.8)    # foot x -0.1
    picked = engine(module, RIGHT_HALF).qualifying([beyond_right, on_right, beyond_left], W, H)
    assert picked == [beyond_right, on_right]
    assert engine(module, L_SHAPE).qualifying([beyond_left], W, H) == [beyond_left]


def test_a_full_frame_zone_selects_the_same_people_as_no_zone():
    edge_people = [person(0.9, 0.6, 1.1, 1.0), person(-0.1, 0.5, 0.1, 1.08), person(0.4, 0.3, 0.6, 1.0),
                   person(0.0, 0.0, 0.05, 0.1), person(0.95, 0.9, 1.0, 1.0), person(0.3, 0.0, 0.5, 0.0)]
    whole = engine("person_detection", None).qualifying(edge_people, W, H)
    assert whole == edge_people
    assert engine("person_detection", FULL_FRAME).qualifying(edge_people, W, H) == whole
    assert engine("restricted_zone_intrusion", FULL_FRAME).qualifying(edge_people, W, H) == whole


def test_confidence_still_applies_inside_the_zone():
    e = engine("person_detection", RIGHT_HALF, confidence=0.6)
    weak = person(0.6, 0.2, 0.8, 0.8, score=0.55)
    strong = person(0.6, 0.2, 0.8, 0.8, score=0.65)
    assert e.qualifying([weak], W, H) == []
    assert e.qualifying([weak, strong], W, H) == [strong]
