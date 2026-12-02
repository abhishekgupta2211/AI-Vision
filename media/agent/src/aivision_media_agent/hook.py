"""Authorization decisions for the MediaMTX HTTP auth hook (pure logic, no I/O; D-136, D-149, D-232).

MediaMTX facts from P0-3a: any 2xx allows, whatever the body says, so only an explicit allow may return 2xx; the first
call often carries no credentials and must get 401 so MediaMTX sends a challenge; 'protocol' never says rtsps; 'token'
equals the password for RTSP Basic and the bearer token for WHEP; auth is checked only at session start, so revocation
also needs a kick.

Bindings checked here (security review AUTHZ-2/ACI-04/MAO-3/MAO-4):
- every ticket is bound to its path; a publish ticket must be the compact form bound to the edge device and publish
  epoch that the sync reports for the path, so tickets of a revoked or replaced edge, or from before a forwarding
  change, are refused;
- each purpose is bound to its protocol (D-149): publish and ai over RTSP(S) only (reported as 'rtsp'), view over
  WebRTC (WHEP) only;
- AI reads only from the AI worker addresses in AIV_AI_READER_IPS (comma-separated IPs or CIDRs; security review MAO-4).
  Empty allows every address, which is for development only: the RTSP listener that edges publish to is internet-facing,
  so in production the agent refuses to start with an empty value (app.py ai_reader_nets). '*' is the explicit allow-all.
Every field of the request must be a JSON string (or absent): anything else is refused as malformed, never raised on.
"""
from __future__ import annotations

import ipaddress
import time
from dataclasses import dataclass, field

from aivision_contracts.tokens import TokenError, verify, verify_compact

READ_ACTIONS = {"read", "playback"}
LOCAL_IPS = {"127.0.0.1", "::1"}
VIEW_SYNC_MAX_AGE_S = 120     # D-136: view/AI sessions refused (and existing readers kicked) after 120 s without sync
PUBLISH_SYNC_MAX_AGE_S = 900  # D-136: publish refused (and existing publishers kicked) after 900 s without sync
PROTOCOLS = {"publish": frozenset({"rtsp"}), "ai": frozenset({"rtsp"}), "view": frozenset({"webrtc"})}


@dataclass(frozen=True)
class Decision:
    status: int          # 200 allow, 401 ask for credentials, 403 deny
    reason: str
    claims: dict | None = None


@dataclass
class SyncState:
    active_paths: set[str] = field(default_factory=set)
    publishers: dict[str, tuple[str, int]] = field(default_factory=dict)  # path -> (assigned edge device id, publish epoch)
    ended_viewers: set[str] = field(default_factory=set)
    synced_at: float = 0.0

    def age(self, now: float | None = None) -> float:
        return (time.time() if now is None else now) - self.synced_at if self.synced_at else float("inf")


IpNets = tuple  # of ipaddress.IPv4Network / IPv6Network
REQUEST_FIELDS = ("action", "path", "protocol", "ip", "token", "password", "user")


ALL_NETS: IpNets = (ipaddress.ip_network("0.0.0.0/0"), ipaddress.ip_network("::/0"))


def parse_nets(spec: str | None) -> IpNets:
    """Comma-separated IPs or CIDRs (AIV_AI_READER_IPS) as networks; '*' alone is the explicit allow-all (ALL_NETS). An
    entry that does not parse raises ValueError, so a typo fails the agent's start instead of silently allowing every
    address."""
    parts = [p.strip() for p in (spec or "").split(",") if p.strip()]
    if "*" in parts:
        if len(parts) > 1:
            raise ValueError("AIV_AI_READER_IPS: '*' allows every address and cannot be combined with other entries")
        return ALL_NETS
    return tuple(ipaddress.ip_network(part, strict=False) for part in parts)


def ip_allowed(ip: str, nets: IpNets) -> bool:
    """True when nets is empty (no allow-list configured) or ip lies in one of them; an unparsable address is refused."""
    if not nets:
        return True
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    cands = [addr] + ([addr.ipv4_mapped] if getattr(addr, "ipv4_mapped", None) else [])
    return any(a.version == n.version and a in n for a in cands for n in nets)


def decide(req: dict, key: bytes, state: SyncState, now: float | None = None, *, ai_nets: IpNets = ()) -> Decision:
    if not isinstance(req, dict):
        return Decision(403, "malformed request")
    f = {k: ("" if req.get(k) is None else req.get(k)) for k in REQUEST_FIELDS}
    if not all(isinstance(v, str) for v in f.values()):  # a JSON number, list or object is never a field value (ACI-09)
        return Decision(403, "malformed request")
    action, ip, path, protocol = f["action"], f["ip"], f["path"], f["protocol"]
    if action in ("api", "metrics", "pprof"):
        return Decision(200, "local admin") if ip in LOCAL_IPS else Decision(403, "admin from non-local address")
    token = f["token"] or f["password"]
    if not token:
        return Decision(401, "no credentials")
    age = state.age(now)
    try:
        if token.startswith("c1.publish.") and action == "publish":
            # the MAC covers the device and epoch the cloud assigned to this path now; without them it cannot be checked
            if age > PUBLISH_SYNC_MAX_AGE_S:
                return Decision(403, "agent not synced")
            bind = state.publishers.get(path)
            if bind is None:
                return Decision(403, "camera is not forwarding")
            claims = verify_compact(token, key, path=path, device=bind[0], epoch=bind[1], now=now)
        elif token.startswith("c1."):  # compact ticket of an RTSP client (bound to the requested path by its MAC)
            claims = verify_compact(token, key, path=path, now=now)
        else:
            claims = verify(token, key, typ="mt+jwt", aud="media", now=now)
    except TokenError as exc:
        return Decision(403, f"ticket: {exc}")
    if claims.get("path") != path:
        return Decision(403, "ticket bound to another path")
    purpose = claims.get("pur")
    if action == "publish":
        if purpose != "publish":
            return Decision(403, "ticket purpose is not publish")
        if not claims.get("bind"):
            return Decision(403, "publish needs a ticket bound to the assigned edge and epoch")
        if protocol not in PROTOCOLS["publish"]:
            return Decision(403, "protocol not allowed for this ticket")
        if path not in state.active_paths:
            return Decision(403, "camera is not forwarding")
        return Decision(200, "publish allowed", claims)
    if action in READ_ACTIONS:
        if purpose not in ("view", "ai"):
            return Decision(403, "ticket purpose is not a read")
        if protocol not in PROTOCOLS[purpose]:
            return Decision(403, "protocol not allowed for this ticket")
        if purpose == "ai" and not ip_allowed(ip, ai_nets):
            return Decision(403, "address not allowed for AI reads")
        if age > VIEW_SYNC_MAX_AGE_S:
            return Decision(403, "agent not synced")
        if path not in state.active_paths:
            return Decision(403, "camera is not forwarding")
        if purpose == "view" and claims.get("sub") in state.ended_viewers:
            return Decision(403, "viewer session ended")
        return Decision(200, "read allowed", claims)
    return Decision(403, f"action {action!r} not allowed")
