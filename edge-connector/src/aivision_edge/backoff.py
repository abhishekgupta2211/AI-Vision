"""Full-jitter exponential backoff (AWS architecture blog 'Exponential Backoff And Jitter').

delay = uniform(0, min(cap, base * 2**attempt)). Two kinds with separate counters:
  transport: the cloud could not be reached (DNS, TCP, TLS, timeout)      base 0.5 s, cap 8 s
  refusal:   the cloud answered with an error (429, 5xx, unexpected 4xx)  base 2 s,   cap 60 s
A Retry-After value is honoured but never beyond the cap of its kind. Any success resets both counters.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field

TRANSPORT, REFUSAL = "transport", "refusal"


@dataclass
class Backoff:
    transport_base: float = 0.5
    transport_cap: float = 8.0
    refusal_base: float = 2.0
    refusal_cap: float = 60.0
    rng: random.Random = field(default_factory=random.SystemRandom, repr=False)
    attempts: dict = field(default_factory=lambda: {TRANSPORT: 0, REFUSAL: 0})

    def cap(self, kind: str) -> float:
        return self.transport_cap if kind == TRANSPORT else self.refusal_cap

    def ceiling(self, kind: str) -> float:
        """Upper bound of the next delay of this kind (before jitter)."""
        base = self.transport_base if kind == TRANSPORT else self.refusal_base
        n = min(self.attempts[kind], 30)  # 2**30 * base is far above any cap
        return min(self.cap(kind), base * (2 ** n))

    def next_delay(self, kind: str, retry_after: float | None = None) -> float:
        if kind not in (TRANSPORT, REFUSAL):
            raise ValueError(f"unknown backoff kind {kind!r}")
        delay = self.rng.uniform(0.0, self.ceiling(kind))
        self.attempts[kind] += 1
        if retry_after is not None and retry_after > 0:
            delay = max(delay, min(float(retry_after), self.cap(kind)))
        return min(delay, self.cap(kind))

    def reset(self) -> None:
        self.attempts = {TRANSPORT: 0, REFUSAL: 0}
