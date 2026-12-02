"""Recorder health checks.

Every check starts with an unauthenticated OPTIONS (reachability and RTSP identity; never a credential). A credentialed
DESCRIBE of each channel follows at most once per 60 s per recorder, with the credential held in the vault, and only
while the canary rule allows it (aivision_edge.canary):
- never while the circuit is open after a failure (escalating hold: 5 min, 30 min, 2 h, 12 h);
- never again once the recorder has refused the stored credential: the recorder stays 'auth_failed' (sticky, also
  across agent restarts) until 'recorder add' succeeds with the correct password. A password changed on the recorder
  therefore costs one failed login, not one every few minutes (which would lock Hikvision/Dahua accounts in ~25 min).
Results:
  recorder: online | offline | auth_failed | unknown
  channel:  online | offline | stream_unavailable | unknown
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Callable

from aivision_edge.adapters import get_adapter
from aivision_edge.adapters.base import RecorderTarget
from aivision_edge.canary import CanaryBlocked, CanaryGuard, StoredCredentialRefused
from aivision_edge.config import RecorderRecord
from aivision_edge.rtsp import (Credentials, RtspAuthFailed, RtspClient, RtspConnectError, RtspError, RtspNoAnswer,
                                RtspUnsupportedAuth)
from aivision_edge.target_policy import TargetPolicy, TargetRefused

OPTIONS_INTERVAL_S = 15.0
DESCRIBE_INTERVAL_S = 60.0
STORED_REFUSED = ("the recorder refused the stored credential; no further credentialed check is made until "
                  "'recorder add' is run again with the correct password")


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class HealthState:
    status: str = "unknown"
    channels: dict = field(default_factory=dict)
    reachable: bool | None = None
    last_check_at: str | None = None
    last_describe_at: str | None = None
    error: str | None = None
    canary_blocked_s: int | None = None

    def key(self) -> tuple:
        return (self.status, tuple(sorted(self.channels.items())))

    def snapshot(self) -> dict:
        return {"status": self.status, "channels": dict(self.channels), "reachable": self.reachable,
                "checked_at": self.last_check_at, "described_at": self.last_describe_at, "error": self.error,
                "canary_blocked_s": self.canary_blocked_s}


class HealthChecker:
    def __init__(self, recorder: RecorderRecord, credentials: Callable[[], Credentials | None], *, policy: TargetPolicy,
                 canary: CanaryGuard, timeout: float = 4.0, options_interval: float = OPTIONS_INTERVAL_S,
                 describe_interval: float = DESCRIBE_INTERVAL_S, clock: Callable[[], float] = time.monotonic) -> None:
        self.recorder = recorder
        self._credentials = credentials
        self.policy = policy
        self.canary = canary
        self.timeout = timeout
        self.options_interval = options_interval
        self.describe_interval = describe_interval
        self.clock = clock
        self.state = HealthState(channels={c.channel_key: "unknown" for c in recorder.channels})
        self._next_check = 0.0
        self._last_describe: float | None = None
        self.checks = 0
        self.credentialed_checks = 0

    def due(self) -> bool:
        return self.clock() >= self._next_check

    def _describe_due(self, now: float) -> bool:
        return self._last_describe is None or now - self._last_describe >= self.describe_interval

    def check(self) -> HealthState:
        now = self.clock()
        self._next_check = now + self.options_interval
        self.checks += 1
        st = HealthState(status=self.state.status, channels=dict(self.state.channels), last_describe_at=self.state.last_describe_at)
        st.last_check_at = _now_iso()
        creds = self._credentials()
        try:
            with RtspClient(self.recorder.host, self.recorder.port, policy=self.policy, credentials=creds,
                            timeout=self.timeout, allow_basic=self.recorder.allow_basic, canary=self.canary,
                            canary_key=self.recorder.key, stored_credential=True) as c:
                c.options()  # unauthenticated reachability and identity check
                st.reachable = True
                if st.status in ("offline", "unknown"):
                    st.status = "online"
                if creds is not None and self._describe_due(now):
                    self._describe_all(c, st, now)
                elif creds is None:
                    st.error = "no stored credentials"
                    st.status = "auth_failed"
        except TargetRefused as e:
            st.status, st.reachable, st.error = "offline", False, f"target refused: {e.code}"
            st.channels = {k: "offline" for k in st.channels}
        except RtspConnectError as e:
            st.status, st.reachable, st.error = "offline", False, str(e)
            st.channels = {k: "offline" for k in st.channels}
        except RtspError as e:
            st.status, st.error = "unknown", f"{type(e).__name__}: {e}"
        self.state = st
        return st

    def _describe_all(self, c: RtspClient, st: HealthState, now: float) -> None:
        key = self.recorder.key
        try:
            if self.canary.stored_credential_refused(key):
                st.status, st.canary_blocked_s, st.error = "auth_failed", None, STORED_REFUSED
                return
            until = self.canary.blocked_until(key)
            if until is not None:
                st.status, st.canary_blocked_s = "auth_failed", int(until - self.canary.clock())
                st.error = "a credentialed request failed recently; credentialed checks paused (canary)"
                return
            self._last_describe = now
            self.credentialed_checks += 1
            st.canary_blocked_s = None
            for ch in self.recorder.channels:
                r = c.describe(ch.source_path)
                st.channels[ch.channel_key] = "online" if r.status == 200 else "stream_unavailable"
            st.status, st.error = "online", None
            st.last_describe_at = _now_iso()
        except StoredCredentialRefused:
            st.status, st.canary_blocked_s, st.error = "auth_failed", None, STORED_REFUSED
        except CanaryBlocked as e:
            st.status, st.canary_blocked_s, st.error = "auth_failed", e.wait_s, "credentialed checks paused (canary)"
        except RtspAuthFailed:
            st.status, st.canary_blocked_s, st.error = "auth_failed", None, STORED_REFUSED
            st.last_describe_at = _now_iso()
        except RtspNoAnswer as e:
            until = self.canary.blocked_until(key)  # set when the unanswered request was an unproven attempt
            st.status = "unknown"
            st.error = f"{e}; counted as a failed attempt, credentialed checks paused (canary)" if until is not None else str(e)
            st.canary_blocked_s = int(until - self.canary.clock()) if until is not None else None
            st.last_describe_at = _now_iso()
        except RtspUnsupportedAuth as e:
            st.status, st.error = "auth_failed", str(e)


def build_checker(recorder: RecorderRecord, credentials: Callable[[], Credentials | None], policy: TargetPolicy,
                  canary: CanaryGuard, **kw) -> HealthChecker:
    return HealthChecker(recorder, credentials, policy=policy, canary=canary, **kw)


def adapter_for(recorder: RecorderRecord, creds: Credentials | None):
    """The adapter for a stored recorder (used to build stream URLs for the forwarder)."""
    opts = {"name": recorder.name}
    if recorder.adapter == "generic_rtsp":
        opts["paths"] = [f"{c.channel_key}={c.source_path}" for c in recorder.channels]
    return get_adapter(recorder.adapter, RecorderTarget(recorder.host, recorder.port, creds), **opts)
