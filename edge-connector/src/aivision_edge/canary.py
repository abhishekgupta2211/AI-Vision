"""Canary rule: a wrong password can never lock a recorder.

Recorders lock an account (or the client address) after a few failed logins, and most reset their counter only on a
successful login or when the lock ends. The connector therefore keeps the number of failed credentialed requests per
recorder (one circuit per address:port, persisted in canary.json under a cross-process lock) as low as it can:

- per add: 'recorder add' makes ONE credentialed request; if it is refused, nothing is retried.
- after a failure: no credentialed request of any kind (add, health check, probe) is made to the recorder until the
  hold has passed. The hold escalates with consecutive failures: 5 min, 30 min, 2 h, then 12 h for every further one.
- a stored credential that was refused is sticky: once the agent's own check of the credential held in the vault is
  refused, the agent makes no further credentialed request with it at all (not after the hold, not after a restart)
  until 'recorder add' succeeds again with a working credential. A credential that changed on the recorder therefore
  costs exactly one failed login, not one every few minutes.
- a credentialed request that was sent but never answered (timeout, connection dropped) counts as a failure: a
  recorder that drops the connection on a bad login, or answers too slowly, must not get unlimited attempts.
- an attempt that ended before the credential left the connector (connect or send failure) records nothing.
A successful credentialed request closes the circuit and resets the escalation.
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from pathlib import Path

from aivision_edge.config import FileMutex, atomic_write_json, read_json

AUTH_FAILURE_HOLD_S = 300.0
HOLD_SCHEDULE_S = (300.0, 1800.0, 7200.0, 43200.0)  # 5 min, 30 min, 2 h, 12 h (the last one repeats)
IN_FLIGHT_S = 45.0  # an unproven attempt reserves the recorder this long (longer than connect + credentialed timeout)

REFUSED, NO_ANSWER = "refused", "no_answer"


class CanaryBlocked(RuntimeError):
    sticky = False

    def __init__(self, key: str, retry_at: float, now: float, last_failure: float | None = None,
                 reason: str = "refused a credential recently") -> None:
        wait = max(0, int(retry_at - now + 0.999))
        super().__init__(f"recorder {key} {reason}; no credentialed attempt for another {wait} s "
                         "(protects the recorder from locking the account)")
        self.key, self.retry_at, self.wait_s, self.last_failure = key, retry_at, wait, last_failure


class StoredCredentialRefused(CanaryBlocked):
    """The stored credential was refused by the recorder: no more attempts with it until 'recorder add' succeeds."""

    sticky = True

    def __init__(self, key: str) -> None:  # noqa: D107 - deliberately not calling CanaryBlocked.__init__
        RuntimeError.__init__(self, f"recorder {key} refused the stored credential; no further credentialed attempt is "
                                    "made with it until 'recorder add' is run again with the correct password")
        self.key, self.retry_at, self.wait_s, self.last_failure = key, None, None, None


@dataclass
class CanaryState:
    last_failure: float | None = None
    last_success: float | None = None
    attempts: int = 0
    failures: int = 0
    consecutive_failures: int = 0
    last_verdict: str | None = None
    stored_refused: bool = False


def _consecutive(r: dict) -> int:
    """Consecutive failures not yet superseded by a success (older canary.json files lack the counter)."""
    lf, ls = r.get("last_failure"), r.get("last_success")
    if lf is None or (ls or 0) > lf:
        return 0
    n = r.get("consecutive_failures")
    return int(n) if n else 1


class CanaryGuard:
    def __init__(self, path: Path | None, hold_s: float = AUTH_FAILURE_HOLD_S, clock=time.time,
                 schedule: tuple[float, ...] | None = None) -> None:
        self.path = Path(path) if path else None
        if schedule is None:  # the default schedule scaled to the first hold (5 min -> 30 min -> 2 h -> 12 h)
            schedule = tuple(h * hold_s / HOLD_SCHEDULE_S[0] for h in HOLD_SCHEDULE_S)
        if not schedule or any(h <= 0 for h in schedule):
            raise ValueError("the hold schedule needs at least one positive hold")
        self.schedule = tuple(float(h) for h in schedule)
        self.clock = clock
        self._mem: dict[str, dict] = {}
        self._lock = threading.Lock()

    @property
    def hold_s(self) -> float:
        """The first (shortest) hold after a failure."""
        return self.schedule[0]

    def hold_for(self, consecutive_failures: int) -> float:
        if consecutive_failures <= 0:
            return 0.0
        return self.schedule[min(consecutive_failures, len(self.schedule)) - 1]

    # ------------------------------------------------------------------------------------------------ storage
    def _read(self) -> dict:
        if self.path is None:
            return self._mem
        return read_json(self.path, {}) or {}

    def _write(self, d: dict) -> None:
        if self.path is None:
            self._mem = d
        else:
            atomic_write_json(self.path, d)

    def _update(self, key: str, fn) -> dict:
        with self._lock, FileMutex(self.path.with_suffix(".lock") if self.path else None):
            d = self._read()
            rec = d.get(key, {})
            fn(rec)
            d[key] = rec
            self._write(d)
            return rec

    def _blocked_until(self, r: dict, now: float) -> float | None:
        n = _consecutive(r)
        if n == 0:
            return None
        until = r["last_failure"] + self.hold_for(n)
        return until if until > now else None

    # ------------------------------------------------------------------------------------------------ rule
    def state(self, key: str) -> CanaryState:
        rec = self._read().get(key, {})
        return CanaryState(rec.get("last_failure"), rec.get("last_success"), rec.get("attempts", 0), rec.get("failures", 0),
                           _consecutive(rec), rec.get("last_verdict"), bool(rec.get("stored_refused_at")))

    def blocked_until(self, key: str) -> float | None:
        return self._blocked_until(self._read().get(key, {}), self.clock())

    def stored_credential_refused(self, key: str) -> bool:
        return bool(self._read().get(key, {}).get("stored_refused_at"))

    def check(self, key: str, *, stored: bool = False) -> None:
        rec = self._read().get(key, {})
        if stored and rec.get("stored_refused_at"):
            raise StoredCredentialRefused(key)
        now = self.clock()
        until = self._blocked_until(rec, now)
        if until is not None:
            raise CanaryBlocked(key, until, now, rec.get("last_failure"), _reason(rec))

    def begin_attempt(self, key: str, *, stored: bool = False) -> None:
        """Call immediately before a credentialed request that has not been proven on this connection. Check and
        reservation are one critical section, so two processes can never both make an unproven attempt.
        stored=True: the credential comes from the vault (agent checks); a sticky refusal blocks it."""
        now = self.clock()

        def fn(r):
            if stored and r.get("stored_refused_at"):
                raise StoredCredentialRefused(key)
            until = self._blocked_until(r, now)
            if until is not None:
                raise CanaryBlocked(key, until, now, r.get("last_failure"), _reason(r))
            busy = r.get("in_flight_until")
            if busy is not None and busy > now:
                raise CanaryBlocked(key, busy, now, reason="has a credentialed check in progress")
            r["attempts"] = r.get("attempts", 0) + 1
            r["last_attempt"] = now
            r["in_flight_until"] = now + IN_FLIGHT_S
        self._update(key, fn)

    def record_failure(self, key: str, kind: str = REFUSED, *, stored: bool = False) -> None:
        """The credential was sent and refused (kind 'refused') or never answered (kind 'no_answer').
        stored=True with 'refused': the vault's credential is refused; sticky until the next success."""
        if kind not in (REFUSED, NO_ANSWER):
            raise ValueError(f"unknown failure kind {kind!r}")
        now = self.clock()

        def fn(r):
            n = _consecutive(r) + 1
            r["last_failure"] = now
            r["failures"] = r.get("failures", 0) + 1
            r["consecutive_failures"] = n
            r["last_verdict"] = kind
            if stored and kind == REFUSED:
                r["stored_refused_at"] = now
            r.pop("in_flight_until", None)
        self._update(key, fn)

    def record_success(self, key: str) -> None:
        now = self.clock()

        def fn(r):
            r["last_success"] = now
            r["consecutive_failures"] = 0
            r["last_verdict"] = "ok"
            r.pop("stored_refused_at", None)
            r.pop("in_flight_until", None)
        self._update(key, fn)

    def abandon_attempt(self, key: str) -> None:
        """The credential never left the connector (connect or send failed): release the reservation, record nothing."""
        self._update(key, lambda r: r.pop("in_flight_until", None))


def _reason(r: dict) -> str:
    return "did not answer a credentialed request recently" if r.get("last_verdict") == NO_ANSWER else "refused a credential recently"
