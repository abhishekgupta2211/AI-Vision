"""Zone geometry and the episode rule engine (AI-B12.6, AI-B13.7, D-174, D-200).

Zones are polygons in 0..1 of the coded frame (origin top-left). A person is inside when the bottom-centre of the box
(Detection.foot) is inside, by the even-odd rule; that point is first kept inside the frame (foot_in_frame), so a person
cut off at the edge of the picture counts for a zone drawn to that edge. A zone limits both modules: with one, only
people inside it qualify. Restricted zone intrusion never runs without a zone (the API requires one when it is on);
person detection without a zone looks at the whole frame. An episode starts at the first qualifying frame, becomes an
event once it has lasted min_duration (gaps up to GAP_TOLERANCE_S are bridged), ends after END_AFTER_S without a hit,
and a new event for the same camera and rule is suppressed during the cooldown.
"""
from __future__ import annotations

from dataclasses import dataclass, field

GAP_TOLERANCE_S = 1.0
END_AFTER_S = 3.0
# just inside the bottom and right frame edges, which point_in_polygon counts as outside a zone drawn along them
_IN_FRAME_MAX = 1.0 - 1e-9


def point_in_polygon(x: float, y: float, poly: list[list[float]]) -> bool:
    inside = False
    n = len(poly)
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-12) + xi:
            inside = not inside
        j = i
    return inside


def foot_in_frame(d, width: int, height: int) -> tuple[float, float]:
    """The detection's foot point in 0..1 of the frame, kept inside the frame.

    Boxes are not clipped to the frame (detector.postprocess), so a person cut off at the bottom or a side of the
    picture, as people close to the camera often are, has a foot point on or beyond that edge. A zone can only reach the
    edge (the editor keeps its points in 0..1), and the even-odd test counts the bottom and right edges as outside, so
    without this such a person would never be inside a zone drawn down to the edge, not even a full-frame zone.
    """
    fx, fy = d.foot
    return min(max(fx / width, 0.0), _IN_FRAME_MAX), min(max(fy / height, 0.0), _IN_FRAME_MAX)


@dataclass
class RuleConfig:
    module_key: str
    confidence: float
    min_duration_ms: int
    cooldown_s: int
    zone: list[list[float]] | None


@dataclass
class Emission:
    started_at: float
    occurred_at: float
    peak_confidence: float
    detections: list = field(default_factory=list)


class EpisodeEngine:
    def __init__(self, cfg: RuleConfig) -> None:
        self.cfg = cfg
        self.start: float | None = None
        self.last_hit: float | None = None
        self.peak = 0.0
        self.emitted = False
        self.cooldown_until = 0.0

    def qualifying(self, detections, width: int, height: int) -> list:
        zone = self.cfg.zone or None  # an empty list is no zone
        if zone is None and self.cfg.module_key == "restricted_zone_intrusion":
            return []  # intrusion needs a zone: without one nothing qualifies
        hits = []
        for d in detections:
            if d.score < self.cfg.confidence:
                continue
            if zone is not None and not point_in_polygon(*foot_in_frame(d, width, height), zone):
                continue
            hits.append(d)
        return hits

    def step(self, t: float, detections, width: int, height: int) -> Emission | None:
        """Feed one analysed frame at time t (seconds). Returns an Emission when an event must be created."""
        hits = self.qualifying(detections, width, height)
        if hits:
            if self.start is None or (self.last_hit is not None and t - self.last_hit > GAP_TOLERANCE_S):
                self.start, self.peak, self.emitted = t, 0.0, False
            self.last_hit = t
            self.peak = max(self.peak, max(h.score for h in hits))
            if (not self.emitted and t >= self.cooldown_until
                    and (t - self.start) * 1000 >= self.cfg.min_duration_ms):
                self.emitted = True
                self.cooldown_until = t + self.cfg.cooldown_s
                return Emission(started_at=self.start, occurred_at=t, peak_confidence=self.peak, detections=hits)
        elif self.last_hit is not None and t - self.last_hit > END_AFTER_S:
            self.start = self.last_hit = None
            self.peak, self.emitted = 0.0, False
        return None
