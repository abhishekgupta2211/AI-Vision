"""Zone geometry and the episode rule engine (AI-B12.6, AI-B13.7, D-174, D-200).

Zones are polygons in 0..1 of the coded frame (origin top-left). A person is inside when the bottom-centre of the box
is inside. An episode starts at the first qualifying frame, becomes an event once it has lasted min_duration (gaps up
to GAP_TOLERANCE_S are bridged), ends after END_AFTER_S without a hit, and a new event for the same camera and rule is
suppressed during the cooldown.
"""
from __future__ import annotations

from dataclasses import dataclass, field

GAP_TOLERANCE_S = 1.0
END_AFTER_S = 3.0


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
        hits = []
        for d in detections:
            if d.score < self.cfg.confidence:
                continue
            if self.cfg.module_key == "restricted_zone_intrusion":
                if not self.cfg.zone:
                    continue
                fx, fy = d.foot
                if not point_in_polygon(fx / width, fy / height, self.cfg.zone):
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
