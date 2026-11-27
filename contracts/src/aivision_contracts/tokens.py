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
    try:
        h, p, s = token.split(".")
        header = json.loads(_unb64(h))
        claims = json.loads(_unb64(p))
        sig = _unb64(s)
    except (ValueError, json.JSONDecodeError) as exc:
        raise TokenError("malformed") from exc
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
# would be cut off. Format: c1.<purpose>.<exp base36>.<base64url HMAC-SHA256(key, "c1|purpose|path|exp")> (~60 chars).
# Same key and purposes as the JWS tickets; the path is not carried, it must match the one the client asks for.
COMPACT_PURPOSES = ("publish", "ai")


def _b36(n: int) -> str:
    digits = "0123456789abcdefghijklmnopqrstuvwxyz"
    out = ""
    while True:
        n, r = divmod(n, 36)
        out = digits[r] + out
        if n == 0:
            return out


def sign_compact(key: bytes, *, purpose: str, path: str, exp: int) -> str:
    if purpose not in COMPACT_PURPOSES:
        raise ValueError(f"compact tickets are only for {COMPACT_PURPOSES}")
    e = _b36(int(exp))
    sig = hmac.new(key, f"c1|{purpose}|{path}|{e}".encode(), hashlib.sha256).digest()
    return f"c1.{purpose}.{e}.{_b64(sig)}"


def verify_compact(token: str, key: bytes, *, path: str, now: float | None = None, leeway: int = 5) -> dict:
    try:
        version, purpose, e, sig = token.split(".")
        exp = int(e, 36)
        given = _unb64(sig)
    except ValueError as exc:
        raise TokenError("malformed") from exc
    if version != "c1" or purpose not in COMPACT_PURPOSES:
        raise TokenError("wrong type")
    expect = hmac.new(key, f"c1|{purpose}|{path}|{e}".encode(), hashlib.sha256).digest()
    if not hmac.compare_digest(given, expect):
        raise TokenError("bad signature")
    if exp < (time.time() if now is None else now) - leeway:
        raise TokenError("expired")
    return {"pur": purpose, "path": path, "exp": exp, "sub": None, "compact": True}
