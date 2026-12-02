"""Passwords, opaque tokens and signed short-lived tokens (standard library only).

- Passwords: scrypt (N=2^15, r=8, p=1, 32 MiB), salted, constant-time compare, versioned string format. Request
  handlers use the *_async variants: they run scrypt in a worker thread (hashlib.scrypt releases the GIL), at most
  SCRYPT_SLOTS at a time per event loop, so a burst of logins neither stalls the event loop nor uses unbounded memory
  (security review ACI-06). Callers queued beyond SCRYPT_MAX_QUEUED get PasswordWorkBusy instead of waiting.
- Opaque tokens (sessions, registration links, pairing codes): random, only their SHA-256 is stored.
- Signed tokens (device tokens, media tickets): compact JWS with HS256, typed (typ) and audience-bound (aud), with
  one key per purpose (D-225). ES256 replaces HS256 once an approved crypto library exists; the claims stay the same.
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import ipaddress
import json
import re
import secrets
import time
import weakref

SCRYPT_N, SCRYPT_R, SCRYPT_P = 2**15, 8, 1
_MAXMEM = 64 * 1024 * 1024
SCRYPT_SLOTS = 2          # concurrent scrypt computations per event loop (32 MiB each)
SCRYPT_MAX_QUEUED = 64    # callers waiting for a slot; one more gets PasswordWorkBusy (answered 429) instead of a long wait
PASSWORD_MIN, PASSWORD_MAX = 12, 256
EMAIL_RE = re.compile(r"^[^@\s\x00-\x1f\x7f\ud800-\udfff]{1,64}@[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+$")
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


# A stored-hash string with the current parameters and random salt and digest. Checking a password against it costs
# exactly one scrypt, like a real check, and never matches; building it costs nothing (no lazy first-call scrypt).
_DUMMY = f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${_b64(secrets.token_bytes(16))}${_b64(secrets.token_bytes(32))}"


def dummy_verify(password: str) -> None:
    """Spend the same time as a real check, so unknown emails cannot be told apart by timing."""
    verify_password(password, _DUMMY)


class PasswordWorkBusy(Exception):
    """Too many password checks are already queued in this process; the caller should answer 429."""


class _Gate:
    def __init__(self) -> None:
        self.slots = asyncio.Semaphore(SCRYPT_SLOTS)
        self.inside = 0  # callers holding or waiting for a slot


_GATES: weakref.WeakKeyDictionary = weakref.WeakKeyDictionary()  # event loop -> _Gate (asyncio primitives bind to one loop)


async def _off_loop(fn, *args):
    loop = asyncio.get_running_loop()
    gate = _GATES.get(loop)
    if gate is None:
        gate = _GATES[loop] = _Gate()
    if gate.inside >= SCRYPT_SLOTS + SCRYPT_MAX_QUEUED:
        raise PasswordWorkBusy()
    gate.inside += 1
    try:
        await gate.slots.acquire()
    except BaseException:
        gate.inside -= 1
        raise

    def done(_fut) -> None:  # the slot is freed when the thread finishes, even if the request was cancelled meanwhile
        gate.inside -= 1
        gate.slots.release()

    try:
        fut = loop.run_in_executor(None, fn, *args)
    except BaseException:
        done(None)
        raise
    fut.add_done_callback(done)
    return await asyncio.shield(fut)


async def hash_password_async(password: str) -> str:
    return await _off_loop(hash_password, password)


async def verify_password_async(password: str, stored: str) -> bool:
    return await _off_loop(verify_password, password, stored)


async def dummy_verify_async(password: str) -> None:
    await _off_loop(dummy_verify, password)


def password_problem(password: str, email: str | None = None) -> str | None:
    """Policy check. Pass the account's email wherever it is known: the email rule only runs with it (ACI-12)."""
    if not (PASSWORD_MIN <= len(password) <= PASSWORD_MAX):
        return f"Use {PASSWORD_MIN} to {PASSWORD_MAX} characters."
    if _has_surrogate(password):  # not encodable as UTF-8: hashing it used to fail with a 500
        return "Remove unsupported characters."
    if len(set(password)) < 4:
        return "Use more different characters."
    if email and email.split("@")[0].lower() in password.lower() and len(email.split("@")[0]) >= 4:
        return "Do not use your email address in the password."
    return None


def _has_surrogate(value: str) -> bool:
    return any(0xD800 <= ord(c) <= 0xDFFF for c in value)


def text_problem(value: str, *, newlines: bool = False) -> str | None:
    """Why `value` cannot be stored as plain text, or None. C0 control characters and DEL do not belong in names, emails
    or time zones (PostgreSQL also refuses NUL, 22021, which used to surface as a logged 500), and a lone surrogate (a
    JSON "\\ud800" escape) cannot be encoded as UTF-8 at all. newlines=True allows CR and LF (multi-line addresses)."""
    for c in value:
        o = ord(c)
        if (o < 32 and not (newlines and c in "\r\n")) or o == 127:
            return "Remove control characters."
        if 0xD800 <= o <= 0xDFFF:
            return "Remove unsupported characters."
    return None


def normalize_email(email: str) -> str | None:
    e = email.strip()
    if not EMAIL_RE.match(e):
        return None
    return e.lower()


RATE_IPV6_PREFIX = 64  # one IPv6 host or customer usually holds a whole /64


def rate_subject(ip: str | None) -> str:
    """The client part of a per-address rate key. An IPv4 address as it is; an IPv6 address as its /64, because a host
    with a /64 can use any of its 2^64 addresses, so a per-/128 key would hand it unlimited per-address budgets (and with
    them the global ceilings; round-2 verification); 'None' for an unknown address (ClientAddressMiddleware puts all such
    requests in one bucket). The result never contains '|' (login keys put the address before a free-text email)."""
    if not ip:
        return "None"
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return "invalid"  # the middleware only ever sets parsed addresses; anything else shares one bucket
    if a.version == 6:
        if a.ipv4_mapped is not None:
            return str(a.ipv4_mapped)
        return str(ipaddress.ip_network(f"{a}/{RATE_IPV6_PREFIX}", strict=False))
    return str(a)


def new_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def token_hash(token: str) -> bytes:
    # surrogatepass: a lone surrogate in a submitted token hashes to a value no real (ASCII) token has instead of raising
    return hashlib.sha256(token.encode("utf-8", "surrogatepass")).digest()


def new_pairing_code() -> str:
    raw = "".join(secrets.choice(CROCKFORD) for _ in range(8))
    return f"{raw[:4]}-{raw[4:]}"


def normalize_pairing_code(code: str) -> str:
    c = code.strip().upper().replace("-", "").replace(" ", "")
    c = c.replace("O", "0").replace("I", "1").replace("L", "1")
    return c


def new_match_code() -> str:
    return f"{secrets.randbelow(10**6):06d}"


from aivision_contracts.tokens import TokenError, sign, sign_compact, verify, verify_compact  # noqa: E402,F401  (shared with the media agent)
