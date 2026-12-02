"""Cloud client for the edge API (/edge/v1) over urllib (no cookies, no CSRF header: devices use bearer tokens).

Errors are typed so callers can choose the right backoff:
  TransportError  the cloud could not be reached (DNS/TCP/TLS/timeout)        -> backoff 'transport' (cap 8 s)
  ApiRefusal      the cloud answered with a problem+json error                 -> backoff 'refusal' (cap 60 s)
  DeviceRevoked   code 'device_revoked': the agent must stop and never retry
DeviceSession caches the 600 s device token and refreshes it before expiry (at 80 % of its lifetime), and retries a
call once with a fresh token when the server says 'unauthenticated'.

Plain http:// is accepted only for a loopback IP literal (127.0.0.0/8, ::1) or the exact name 'localhost'
(development); anything else must be https:// with certificate verification (AIV_EDGE_CA_FILE may name an extra CA
bundle, e.g. the development CA). Sub-domains of localhost are not trusted for http: Windows may resolve them over DNS.
Redirects are never followed: the device API does not redirect, and following one would hand the bearer token (and
possibly a downgrade to http) to another host. A 3xx is an ApiRefusal.
"""
from __future__ import annotations

import ipaddress
import json
import os
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from typing import Callable

from aivision_edge import USER_AGENT
from aivision_edge.redact import register_secret

MAX_RESPONSE_BYTES = 2 * 1024 * 1024


class CloudError(RuntimeError):
    pass


class TransportError(CloudError):
    pass


class ApiRefusal(CloudError):
    def __init__(self, status: int, code: str | None, title: str | None = None, retry_after: float | None = None,
                 errors: list | None = None, reason: str | None = None) -> None:
        super().__init__(f"HTTP {status} {code or ''} {title or ''}".strip())
        self.status, self.code, self.title, self.retry_after, self.errors = status, code, title, retry_after, errors or []
        self.reason = reason  # optional machine-readable refinement of code (for example 'paired_before_unowned')


class DeviceRevoked(ApiRefusal):
    pass


def normalise_api_base(api: str) -> str:
    """'http://127.0.0.1:8200' or '.../edge/v1' -> 'http://127.0.0.1:8200' (validated)."""
    u = urllib.parse.urlsplit(api.strip())
    if u.scheme not in ("http", "https") or not u.hostname:
        raise ValueError("the API URL must be http(s)://host[:port]")
    if u.username or u.password or u.query or u.fragment:
        raise ValueError("the API URL must not contain credentials, a query or a fragment")
    if u.scheme == "http":
        host = u.hostname.lower()
        try:
            loop = ipaddress.ip_address(host).is_loopback
        except ValueError:
            loop = host == "localhost"
        if not loop:
            raise ValueError("plain http:// is allowed for a loopback API only (127.0.0.1, ::1 or localhost); use https://")
    path = u.path.rstrip("/")
    if path.endswith("/edge/v1"):
        path = path[: -len("/edge/v1")]
    return urllib.parse.urlunsplit((u.scheme, u.netloc, path, "", ""))


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Never follow a redirect: returning None makes urllib raise the 3xx as an HTTPError (-> ApiRefusal)."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D102
        return None


class CloudClient:
    def __init__(self, api_base: str, timeout: float = 10.0) -> None:
        self.api_base = normalise_api_base(api_base)
        self.timeout = timeout
        ctx = None
        if self.api_base.startswith("https://"):
            ctx = ssl.create_default_context(cafile=os.environ.get("AIV_EDGE_CA_FILE") or None)
        handlers = [urllib.request.HTTPSHandler(context=ctx)] if ctx else []
        # no cookie processor, no proxy from the environment (the edge talks to its cloud directly), no redirects
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect(), *handlers)

    def _url(self, path: str) -> str:
        return f"{self.api_base}/edge/v1{path}"

    def request(self, method: str, path: str, body: dict | None = None, token: str | None = None) -> dict | None:
        data = None
        headers = {"User-Agent": USER_AGENT, "Accept": "application/json", "X-Request-ID": uuid.uuid4().hex}
        if body is not None:
            data = json.dumps(body, default=str).encode("utf-8")
            headers["Content-Type"] = "application/json"
        if token:
            headers["Authorization"] = f"Bearer {token}"
        req = urllib.request.Request(self._url(path), data=data, method=method, headers=headers)
        try:
            with self._opener.open(req, timeout=self.timeout) as r:
                raw = r.read(MAX_RESPONSE_BYTES + 1)
        except urllib.error.HTTPError as e:
            try:
                raw = e.read(64 * 1024)
            except OSError:
                raw = b""
            finally:
                e.close()
            raise _refusal(e.code, raw, e.headers.get("Retry-After") if e.headers else None) from None
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
            reason = getattr(e, "reason", e)
            raise TransportError(f"{method} {path}: {type(reason).__name__}: {reason}") from None
        if len(raw) > MAX_RESPONSE_BYTES:
            raise CloudError(f"{method} {path}: response too large")
        if not raw:
            return None
        try:
            return json.loads(raw.decode("utf-8"))
        except ValueError:
            raise CloudError(f"{method} {path}: the response is not JSON") from None

    # ------------------------------------------------------------------------------------------------ pairing
    def pairing_start(self, code: str, device_name: str, hostname: str, version: str, secret_sha256: str) -> dict:
        return self.request("POST", "/pairing/start", {"code": code, "device_name": device_name, "hostname": hostname,
                                                       "version": version, "device_secret_sha256": secret_sha256})

    def pairing_poll(self, pairing_id: str, device_secret: str) -> dict:
        return self.request("POST", "/pairing/poll", {"pairing_id": pairing_id, "device_secret": device_secret})

    def token(self, device_id: str, device_secret: str) -> dict:
        return self.request("POST", "/oauth/token", {"device_id": device_id, "device_secret": device_secret})

    # ------------------------------------------------------------------------------------------------ device calls
    def heartbeat(self, token: str, version: str, reported: dict) -> dict:
        return self.request("POST", "/heartbeat", {"version": version, "reported": reported}, token)

    def desired(self, token: str) -> dict:
        return self.request("GET", "/desired", None, token)

    def register_recorder(self, token: str, body: dict) -> dict:
        return self.request("POST", "/recorders", body, token)

    def register_channels(self, token: str, recorder_id: str, channels: list[dict]) -> dict:
        return self.request("POST", f"/recorders/{recorder_id}/channels", {"channels": channels}, token)

    def recorder_status(self, token: str, recorder_id: str, status: str, channels: dict) -> dict:
        return self.request("POST", f"/recorders/{recorder_id}/status", {"status": status, "channels": channels}, token)


def _refusal(status: int, raw: bytes, retry_after: str | None) -> ApiRefusal:
    code = title = reason = None
    errors: list = []
    try:
        doc = json.loads(raw.decode("utf-8")) if raw else {}
        if isinstance(doc, dict):
            code, title, errors = doc.get("code"), doc.get("title"), doc.get("errors") or []
            reason = doc.get("reason") if isinstance(doc.get("reason"), str) else None
    except ValueError:
        pass
    ra = None
    if retry_after:
        try:
            ra = float(retry_after)
        except ValueError:
            ra = None
    cls = DeviceRevoked if code == "device_revoked" else ApiRefusal
    return cls(status, code, title, ra, errors, reason)


class DeviceSession:
    """Device token cache and authenticated calls."""

    def __init__(self, client: CloudClient, device_id: str, secret_provider: Callable[[], str],
                 clock: Callable[[], float] = time.monotonic) -> None:
        self.client = client
        self.device_id = device_id
        self._secret = secret_provider
        self._clock = clock
        self._token: str | None = None
        self._expires_at = 0.0
        self._refresh_at = 0.0
        self._lock = threading.Lock()
        self.tokens_fetched = 0

    def invalidate(self) -> None:
        with self._lock:
            self._token, self._expires_at, self._refresh_at = None, 0.0, 0.0

    def token(self) -> str:
        with self._lock:
            now = self._clock()
            if self._token and now < self._refresh_at:
                return self._token
            r = self.client.token(self.device_id, self._secret())  # DeviceRevoked propagates
            ttl = float(r.get("expires_in") or 600)
            self._token = r["access_token"]
            self._expires_at = now + ttl
            self._refresh_at = now + ttl * 0.8  # refresh well before expiry (480 s of 600 s)
            self.tokens_fetched += 1
            register_secret(self._token)
            return self._token

    def seconds_to_refresh(self) -> float:
        return max(0.0, self._refresh_at - self._clock())

    def call(self, fn: Callable, *args):
        """fn(token, *args); one retry with a fresh token when the server answers 'unauthenticated'."""
        try:
            return fn(self.token(), *args)
        except DeviceRevoked:
            raise
        except ApiRefusal as e:
            if e.status == 401 and e.code in ("unauthenticated", None):
                self.invalidate()
                return fn(self.token(), *args)
            raise
