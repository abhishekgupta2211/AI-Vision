"""Passwords, opaque tokens and signed short-lived tokens (standard library only).

- Passwords: scrypt (N=2^15, r=8, p=1, 32 MiB), salted, constant-time compare, versioned string format.
- Opaque tokens (sessions, registration links, pairing codes): random, only their SHA-256 is stored.
- Signed tokens (device tokens, media tickets): compact JWS with HS256, typed (typ) and audience-bound (aud), with
  one key per purpose (D-225). ES256 replaces HS256 once an approved crypto library exists; the claims stay the same.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import secrets
import time

SCRYPT_N, SCRYPT_R, SCRYPT_P = 2**15, 8, 1
_MAXMEM = 64 * 1024 * 1024
PASSWORD_MIN, PASSWORD_MAX = 12, 256
EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+$")
CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode("ascii")


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P, maxmem=_MAXMEM, dklen=32)
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${_b64(salt)}${_b64(dk)}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, n, r, p, salt, dk = stored.split("$")
        if scheme != "scrypt":
            return False
        calc = hashlib.scrypt(password.encode("utf-8"), salt=_unb64(salt), n=int(n), r=int(r), p=int(p), maxmem=_MAXMEM, dklen=32)
        return hmac.compare_digest(calc, _unb64(dk))
    except (ValueError, TypeError):
        return False


_DUMMY = None


def dummy_verify(password: str) -> None:
    """Spend the same time as a real check, so unknown emails cannot be told apart by timing."""
    global _DUMMY
    if _DUMMY is None:
        _DUMMY = hash_password(secrets.token_urlsafe(16))
    verify_password(password, _DUMMY)


def password_problem(password: str, email: str | None = None) -> str | None:
    if not (PASSWORD_MIN <= len(password) <= PASSWORD_MAX):
        return f"Use {PASSWORD_MIN} to {PASSWORD_MAX} characters."
    if len(set(password)) < 4:
        return "Use more different characters."
    if email and email.split("@")[0].lower() in password.lower() and len(email.split("@")[0]) >= 4:
        return "Do not use your email address in the password."
    return None


def normalize_email(email: str) -> str | None:
    e = email.strip()
    if not EMAIL_RE.match(e):
        return None
    return e.lower()


def new_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def token_hash(token: str) -> bytes:
    return hashlib.sha256(token.encode("utf-8")).digest()


def new_pairing_code() -> str:
    raw = "".join(secrets.choice(CROCKFORD) for _ in range(8))
    return f"{raw[:4]}-{raw[4:]}"


def normalize_pairing_code(code: str) -> str:
    c = code.strip().upper().replace("-", "").replace(" ", "")
    c = c.replace("O", "0").replace("I", "1").replace("L", "1")
    return c


def new_match_code() -> str:
    return f"{secrets.randbelow(10**6):06d}"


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
