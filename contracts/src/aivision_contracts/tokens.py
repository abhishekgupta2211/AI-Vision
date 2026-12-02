"""Typed, audience-bound short-lived tokens shared by every component (D-225).

Compact JWS with HS256 and one key per purpose: device tokens (typ dt+jwt, aud edge) and media tickets (typ mt+jwt,
aud media, claim pur = publish | view | ai). ES256 replaces HS256 once an approved crypto library exists; claims stay.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
import uuid


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode("ascii")


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


class TokenError(Exception):
    pass


def sign(claims: dict, key: bytes, *, typ: str) -> str:
    header = {"alg": "HS256", "typ": typ}
    h = _b64(json.dumps(header, separators=(",", ":")).encode())
    p = _b64(json.dumps(claims, separators=(",", ":"), default=str).encode())
    sig = hmac.new(key, f"{h}.{p}".encode("ascii"), hashlib.sha256).digest()
    return f"{h}.{p}.{_b64(sig)}"


def verify(token: str, key: bytes, *, typ: str, aud: str, now: float | None = None, leeway: int = 5) -> dict:
    """Every malformed input raises TokenError, never another exception: callers see unauthenticated input here first
    (security review ACI-09: a JSON header that is not an object used to raise AttributeError, answered with a 500)."""
    if not isinstance(token, str):
        raise TokenError("malformed")
    try:
        h, p, s = token.split(".")
        header = json.loads(_unb64(h))
        claims = json.loads(_unb64(p))
        sig = _unb64(s)
    except (ValueError, TypeError, RecursionError) as exc:  # JSONDecodeError and UnicodeDecodeError are ValueErrors
        raise TokenError("malformed") from exc
    if not isinstance(header, dict) or not isinstance(claims, dict):
        raise TokenError("malformed")
    if header.get("alg") != "HS256" or header.get("typ") != typ:
        raise TokenError("wrong type")
    expect = hmac.new(key, f"{h}.{p}".encode("ascii"), hashlib.sha256).digest()
    if not hmac.compare_digest(sig, expect):
        raise TokenError("bad signature")
    t = time.time() if now is None else now
    if claims.get("aud") != aud:
        raise TokenError("wrong audience")
    if not isinstance(claims.get("exp"), (int, float)) or claims["exp"] < t - leeway:
        raise TokenError("expired")
    if isinstance(claims.get("nbf"), (int, float)) and claims["nbf"] > t + leeway:
        raise TokenError("not yet valid")
    return claims


# ---------------------------------------------------------------------------------------------------------------
# Compact media tickets for RTSP clients. FFmpeg keeps 'user:password' of an RTSP URL in a 128-byte buffer, so a JWS
# would be cut off. Same key and purposes as the JWS tickets. Formats ('pub:' + ticket stays near 75 bytes):
#   ai       c1.ai.<exp b36>.<b64url HMAC-SHA256(key, "c1|ai|path|exp")>
#   publish  c1.publish.<epoch b36>.<exp b36>.<b64url HMAC-SHA256(key, "c1|publish|path|device|epoch|exp")>
# Neither the path nor the edge device id is carried: the verifier supplies the values it expects (the requested path;
# for publish, the edge device and publish epoch the media node got from sync). A ticket for another camera, another
# edge or an older assignment epoch (revoke, recorder moved, forwarding toggled) therefore fails (D-019, D-149).
COMPACT_PURPOSES = ("publish", "ai")


def _b36(n: int) -> str:
    if n < 0:
        raise ValueError("base36 fields are non-negative")
    digits = "0123456789abcdefghijklmnopqrstuvwxyz"
    out = ""
    while True:
        n, r = divmod(n, 36)
        out = digits[r] + out
        if n == 0:
            return out


def _device(device) -> str:
    """Canonical text of an edge device id (a UUID), so signer and verifier MAC the same bytes."""
    return str(uuid.UUID(str(device)))


def _compact_mac(key: bytes, purpose: str, path: str, e: str, device: str | None = None, ep: str | None = None) -> bytes:
    msg = f"c1|publish|{path}|{device}|{ep}|{e}" if purpose == "publish" else f"c1|{purpose}|{path}|{e}"
    return hmac.new(key, msg.encode(), hashlib.sha256).digest()


def sign_compact(key: bytes, *, purpose: str, path: str, exp: int, device=None, epoch: int | None = None) -> str:
    if purpose not in COMPACT_PURPOSES:
        raise ValueError(f"compact tickets are only for {COMPACT_PURPOSES}")
    e = _b36(int(exp))
    if purpose == "publish":
        if device is None or epoch is None or int(epoch) < 0:
            raise ValueError("a publish ticket is bound to an edge device and a publish epoch")
        ep = _b36(int(epoch))
        return f"c1.publish.{ep}.{e}.{_b64(_compact_mac(key, purpose, path, e, _device(device), ep))}"
    return f"c1.{purpose}.{e}.{_b64(_compact_mac(key, purpose, path, e))}"


def verify_compact(token: str, key: bytes, *, path: str, device=None, epoch: int | None = None, now: float | None = None,
                   leeway: int = 5) -> dict:
    """Verify a compact ticket for `path`. A publish ticket also needs the expected `device` and `epoch` (from sync)."""
    parts = token.split(".")
    if len(parts) < 2 or parts[0] != "c1" or parts[1] not in COMPACT_PURPOSES:
        raise TokenError("wrong type")
    purpose = parts[1]
    try:
        if purpose == "publish":
            _, _, ep, e, sig = parts
        else:
            _, _, e, sig = parts
            ep = None
        exp = int(e, 36)
        given = _unb64(sig)
    except ValueError as exc:  # wrong number of parts, bad base36 or base64
        raise TokenError("malformed") from exc
    dev = want = None
    if purpose == "publish":
        if device is None or epoch is None:
            raise TokenError("publish ticket needs the expected device and epoch")
        try:
            dev, want = _device(device), _b36(int(epoch))
        except (TypeError, ValueError) as exc:
            raise TokenError("bad binding") from exc
    if not hmac.compare_digest(given, _compact_mac(key, purpose, path, e, dev, ep)):
        raise TokenError("bad signature")  # forged, another path or another edge device
    if purpose == "publish" and ep != want:
        raise TokenError("stale epoch")    # genuine, but issued before the camera's current assignment epoch
    if exp < (time.time() if now is None else now) - leeway:
        raise TokenError("expired")
    out = {"pur": purpose, "path": path, "exp": exp, "sub": None, "compact": True}
    if purpose == "publish":
        out["bind"] = (dev, int(epoch))
    return out
