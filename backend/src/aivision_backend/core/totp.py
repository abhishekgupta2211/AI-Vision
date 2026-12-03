"""Time-based one-time passwords (RFC 6238 / RFC 4226), standard library only.

The Super Admin second factor. Defaults match every common authenticator app (Google Authenticator, Authy, 1Password,
FreeOTP): HMAC-SHA1, 6 digits, a 30-second step, verified across a +-1 step window to tolerate clock skew. No third-party
package is used (the project forbids new dependencies): only hmac, hashlib, base64, struct and time.

A secret is raw random bytes. It is shown to the operator as unpadded upper-case base32 (what the apps expect) and stored
as the raw bytes. Verification compares every candidate with hmac.compare_digest, so a wrong code leaks nothing by timing.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote, urlencode

DIGITS = 6
PERIOD_S = 30
SECRET_BYTES = 20  # 160 bits, the RFC 4226 recommendation and the authenticator-app default


def generate_secret(nbytes: int = SECRET_BYTES) -> bytes:
    return secrets.token_bytes(nbytes)


def b32encode(secret: bytes) -> str:
    """Upper-case base32 with no '=' padding (authenticator apps accept and prefer this form)."""
    return base64.b32encode(secret).decode("ascii").rstrip("=")


def b32decode(value: str) -> bytes:
    """Decode a base32 secret, tolerating missing padding, lower case and spaces."""
    cleaned = value.strip().replace(" ", "").replace("-", "").upper()
    cleaned += "=" * (-len(cleaned) % 8)
    return base64.b32decode(cleaned, casefold=True)


def hotp(secret: bytes, counter: int, digits: int = DIGITS) -> str:
    """RFC 4226 counter-based one-time password."""
    mac = hmac.new(secret, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = mac[-1] & 0x0F
    truncated = struct.unpack(">I", mac[offset:offset + 4])[0] & 0x7FFFFFFF
    return str(truncated % (10 ** digits)).zfill(digits)


def totp(secret: bytes, *, at: float | None = None, period_s: int = PERIOD_S, digits: int = DIGITS) -> str:
    """The code for the step containing `at` (default: now)."""
    moment = time.time() if at is None else at
    return hotp(secret, int(moment // period_s), digits)


def verify(secret: bytes, code: str, *, at: float | None = None, period_s: int = PERIOD_S, digits: int = DIGITS,
           window: int = 1) -> bool:
    """True when `code` matches the current step or one within +-`window` steps. Constant-time per candidate."""
    if not isinstance(code, str):
        return False
    candidate = code.strip()
    if len(candidate) != digits or not candidate.isdigit():
        return False
    moment = time.time() if at is None else at
    counter = int(moment // period_s)
    ok = False
    for drift in range(-window, window + 1):
        if counter + drift < 0:
            continue
        # compute every candidate (do not short-circuit) so a match early or late costs the same
        ok = hmac.compare_digest(hotp(secret, counter + drift, digits), candidate) or ok
    return ok


def otpauth_uri(secret: bytes, *, account: str, issuer: str, period_s: int = PERIOD_S, digits: int = DIGITS) -> str:
    """otpauth:// URI for a QR code or manual entry (key-uri-format)."""
    label = quote(f"{issuer}:{account}")
    params = urlencode({"secret": b32encode(secret), "issuer": issuer, "algorithm": "SHA1",
                        "digits": digits, "period": period_s})
    return f"otpauth://totp/{label}?{params}"
