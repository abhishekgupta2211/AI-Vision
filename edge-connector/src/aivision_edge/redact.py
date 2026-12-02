"""Credential redaction for every log line and every message the connector prints.

Two layers:
1. Pattern rules: user info in URLs (rtsp://user:pass@host -> rtsp://<redacted>@host), Authorization and
   Proxy-Authorization header values, Bearer tokens, Digest response/nonce/cnonce parameters, and JSON or key=value
   fields whose name says they hold a secret (password, secret, token, authorization, match_code, code, ...).
2. Known values: secrets registered at run time (device secret, recorder passwords, access tokens) are replaced wherever
   they appear, including in percent-encoded form.
"""
from __future__ import annotations

import re
import threading
import urllib.parse

REDACTED = "<redacted>"
_MIN_SECRET_LEN = 4

_known: set[str] = set()
_lock = threading.Lock()

SECRET_KEYS = ("password", "passwd", "pass", "pwd", "secret", "device_secret", "token", "access_token", "refresh_token",
               "authorization", "auth", "credentials", "credential", "api_key", "apikey", "cookie", "set-cookie",
               "match_code", "pairing_code", "session")  # not "code": problem+json error codes must stay readable
_SECRET_KEY_SET = frozenset(SECRET_KEYS)

_URL_USERINFO = re.compile(r"(?i)\b([a-z][a-z0-9+.\-]*://)([^/\s@?#]*)@")
_AUTH_HEADER = re.compile(r"(?im)\b((?:proxy-)?authorization)\s*:\s*[^\r\n]*")
_BEARER = re.compile(r"(?i)\b(bearer)\s+[A-Za-z0-9\-._~+/]+=*")
_BASIC = re.compile(r"(?i)\b(basic)\s+[A-Za-z0-9+/]{6,}=*")
_DIGEST_PARAMS = re.compile(r'(?i)\b(response|cnonce|nonce|username)\s*=\s*"[^"]*"')
_JSON_FIELD = re.compile(r'(?i)("(?:' + "|".join(re.escape(k) for k in SECRET_KEYS) + r')"\s*:\s*)("(?:[^"\\]|\\.)*"|[^,}\s]+)')
_KV_FIELD = re.compile(r"(?i)(?<![\w\"])((?:" + "|".join(re.escape(k) for k in SECRET_KEYS) + r")\s*=\s*)([^\s&,;]+)")
_QUERY_TOKEN = re.compile(r"(?i)([?&](?:token|access_token|code|password|secret)=)[^&\s#]+")


def register_secret(value: str | None) -> None:
    """Remember a secret value so that it is removed from every later log line and message."""
    if not value or len(value) < _MIN_SECRET_LEN:
        return
    variants = {value, urllib.parse.quote(value, safe=""), urllib.parse.quote_plus(value)}
    with _lock:
        _known.update(v for v in variants if len(v) >= _MIN_SECRET_LEN)


def forget_secret(value: str | None) -> None:
    if not value:
        return
    with _lock:
        for v in (value, urllib.parse.quote(value, safe=""), urllib.parse.quote_plus(value)):
            _known.discard(v)


def redact(text: str) -> str:
    """Return text with every known secret and every credential-shaped value replaced by <redacted>."""
    if not text:
        return text
    with _lock:
        known = sorted(_known, key=len, reverse=True)
    for k in known:
        if k in text:
            text = text.replace(k, REDACTED)
    text = _URL_USERINFO.sub(lambda m: f"{m.group(1)}{REDACTED}@", text)
    text = _AUTH_HEADER.sub(lambda m: f"{m.group(1)}: {REDACTED}", text)
    text = _BEARER.sub(lambda m: f"{m.group(1)} {REDACTED}", text)
    text = _BASIC.sub(lambda m: f"{m.group(1)} {REDACTED}", text)
    text = _DIGEST_PARAMS.sub(lambda m: f'{m.group(1)}="{REDACTED}"', text)
    text = _JSON_FIELD.sub(lambda m: f'{m.group(1)}"{REDACTED}"', text)
    text = _KV_FIELD.sub(lambda m: f"{m.group(1)}{REDACTED}", text)
    text = _QUERY_TOKEN.sub(lambda m: f"{m.group(1)}{REDACTED}", text)
    return text


def redact_obj(obj):
    """Redact a JSON-like structure: values under secret-named keys are dropped, strings are pattern-redacted."""
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if isinstance(k, str) and k.lower() in _SECRET_KEY_SET and v not in (None, "", False):
                out[k] = REDACTED
            else:
                out[k] = redact_obj(v)
        return out
    if isinstance(obj, (list, tuple)):
        return [redact_obj(v) for v in obj]
    if isinstance(obj, str):
        return redact(obj)
    return obj


def url_without_credentials(url: str) -> str:
    """rtsp://user:pass@host:port/path -> rtsp://host:port/path (for display and logs)."""
    return _URL_USERINFO.sub(lambda m: m.group(1), url)
