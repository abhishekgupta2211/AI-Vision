"""Authorization decisions for the MediaMTX HTTP auth hook (pure logic, no I/O; D-136, D-149, D-232).

MediaMTX facts from P0-3a: any 2xx allows, whatever the body says, so only an explicit allow may return 2xx; the first
call often carries no credentials and must get 401 so MediaMTX sends a challenge; 'protocol' never says rtsps; 'token'
equals the password for RTSP Basic and the bearer token for WHEP; auth is checked only at session start, so revocation
also needs a kick.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

from aivision_contracts.tokens import TokenError, verify, verify_compact

READ_ACTIONS = {"read", "playback"}
LOCAL_IPS = {"127.0.0.1", "::1"}
VIEW_SYNC_MAX_AGE_S = 120     # D-136: new view/AI sessions refused when the agent has not synced for 120 s
PUBLISH_SYNC_MAX_AGE_S = 900  # D-136: new publish refused after 900 s without sync


@dataclass(frozen=True)
class Decision:
    status: int          # 200 allow, 401 ask for credentials, 403 deny
    reason: str
    claims: dict | None = None


@dataclass
class SyncState:
    active_paths: set[str] = field(default_factory=set)
    ended_viewers: set[str] = field(default_factory=set)
    synced_at: float = 0.0

    def age(self, now: float | None = None) -> float:
        return (time.time() if now is None else now) - self.synced_at if self.synced_at else float("inf")


def decide(req: dict, key: bytes, state: SyncState, now: float | None = None) -> Decision:
    action = req.get("action", "")
    ip = req.get("ip", "")
    if action in ("api", "metrics", "pprof"):
        return Decision(200, "local admin") if ip in LOCAL_IPS else Decision(403, "admin from non-local address")
    token = req.get("token") or req.get("password") or ""
    if not token:
        return Decision(401, "no credentials")
    path = req.get("path", "")
    try:
        if token.startswith("c1."):  # compact ticket of an RTSP client (bound to the requested path by its MAC)
            claims = verify_compact(token, key, path=path, now=now)
        else:
            claims = verify(token, key, typ="mt+jwt", aud="media", now=now)
    except TokenError as exc:
        return Decision(403, f"ticket: {exc}")
    if claims.get("path") != path:
        return Decision(403, "ticket bound to another path")
    purpose = claims.get("pur")
    age = state.age(now)
    if action == "publish":
        if purpose != "publish":
            return Decision(403, "ticket purpose is not publish")
        if age > PUBLISH_SYNC_MAX_AGE_S:
            return Decision(403, "agent not synced")
        if path not in state.active_paths:
            return Decision(403, "camera is not forwarding")
        return Decision(200, "publish allowed", claims)
    if action in READ_ACTIONS:
        if purpose not in ("view", "ai"):
            return Decision(403, "ticket purpose is not a read")
        if age > VIEW_SYNC_MAX_AGE_S:
            return Decision(403, "agent not synced")
        if path not in state.active_paths:
            return Decision(403, "camera is not forwarding")
        if purpose == "view" and claims.get("sub") in state.ended_viewers:
            return Decision(403, "viewer session ended")
        return Decision(200, "read allowed", claims)
    return Decision(403, f"action {action!r} not allowed")
