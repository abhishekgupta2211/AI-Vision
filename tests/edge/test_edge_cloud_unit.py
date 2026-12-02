"""Cloud client units against a small in-process HTTP server: error typing, token cache and refresh, revocation."""
from __future__ import annotations

import json
import secrets
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from aivision_edge.cloud import (ApiRefusal, CloudClient, DeviceRevoked, DeviceSession, TransportError, normalise_api_base)


class FakeCloud:
    def __init__(self) -> None:
        self.calls: list[tuple] = []
        self.revoked = False
        self.reject_tokens: set[str] = set()
        self.issued: list[str] = []
        self.redirect_to: str | None = None
        cloud = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _json(self, code: int, doc: dict, ctype="application/json", headers=None):
                body = json.dumps(doc).encode()
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                for k, v in (headers or {}).items():
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(body)

            def _problem(self, code: int, err: str, headers=None):
                self._json(code, {"type": "x", "title": err, "status": code, "code": err}, "application/problem+json", headers)

            def do_GET(self):
                cloud.calls.append(("GET", self.path, self.headers.get("Authorization", ""), None))
                if cloud.redirect_to:
                    self.send_response(302)
                    self.send_header("Location", cloud.redirect_to + self.path)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                return self._json(200, {"device_id": "dev", "recorders": []})

            def do_POST(self):
                n = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(n) or b"{}")
                auth = self.headers.get("Authorization", "")
                cloud.calls.append(("POST", self.path, auth, body))
                if self.path == "/edge/v1/oauth/token":
                    if cloud.revoked:
                        return self._problem(401, "device_revoked")
                    tok = secrets.token_urlsafe(16)
                    cloud.issued.append(tok)
                    return self._json(200, {"access_token": tok, "token_type": "Bearer", "expires_in": 600})
                if self.path == "/edge/v1/heartbeat":
                    if cloud.revoked:
                        return self._problem(401, "device_revoked")
                    if auth[7:] in cloud.reject_tokens:
                        return self._problem(401, "unauthenticated")
                    return self._json(200, {"ok": True})
                if self.path == "/edge/v1/busy":
                    return self._problem(429, "rate_limited", {"Retry-After": "30"})
                return self._problem(404, "not_found")

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


@pytest.fixture()
def cloud():
    c = FakeCloud()
    yield c
    c.close()


class Clock:
    t = 100.0

    def __call__(self):
        return self.t


def test_api_base_validation():
    assert normalise_api_base("http://127.0.0.1:8200/") == "http://127.0.0.1:8200"
    assert normalise_api_base("http://127.0.0.1:8200/edge/v1") == "http://127.0.0.1:8200"
    assert normalise_api_base("https://api.example.com") == "https://api.example.com"
    assert normalise_api_base("http://localhost:8200") == "http://localhost:8200"
    assert normalise_api_base("http://[::1]:8200") == "http://[::1]:8200"
    assert normalise_api_base("http://127.0.0.2:8200") == "http://127.0.0.2:8200"
    assert normalise_api_base("https://app.localhost:8443") == "https://app.localhost:8443"  # https: any name
    for bad in ("http://api.example.com", "ftp://127.0.0.1", "http://u:p@127.0.0.1", "https://x/?a=1", "127.0.0.1:8200",
                "http://app.localhost:8200", "http://evil.localhost", "http://localhost.example.com", "http://10.0.0.5:8200"):
        with pytest.raises(ValueError):
            normalise_api_base(bad)


def test_token_cached_and_refreshed_before_expiry(cloud):
    clock = Clock()
    s = DeviceSession(CloudClient(f"http://127.0.0.1:{cloud.port}"), "dev", lambda: "s" * 43, clock=clock)
    t1 = s.token()
    assert s.token() == t1 and s.tokens_fetched == 1
    clock.t += 470  # still before 80 % of 600 s
    assert s.token() == t1
    clock.t += 15  # 485 s: refresh before the 600 s expiry
    t2 = s.token()
    assert t2 != t1 and s.tokens_fetched == 2


def test_unauthenticated_call_retries_once_with_a_fresh_token(cloud):
    s = DeviceSession(CloudClient(f"http://127.0.0.1:{cloud.port}"), "dev", lambda: "s" * 43)
    cloud.reject_tokens.add(s.token())
    assert s.call(s.client.heartbeat, "0.1.0", {}) == {"ok": True}
    assert s.tokens_fetched == 2


def test_device_revoked_is_typed_and_never_retried(cloud):
    s = DeviceSession(CloudClient(f"http://127.0.0.1:{cloud.port}"), "dev", lambda: "s" * 43)
    s.token()
    cloud.revoked = True
    before = len(cloud.calls)
    with pytest.raises(DeviceRevoked) as e:
        s.call(s.client.heartbeat, "0.1.0", {})
    assert e.value.code == "device_revoked" and e.value.status == 401
    assert len(cloud.calls) == before + 1  # exactly one call, no retry loop
    with pytest.raises(DeviceRevoked):
        DeviceSession(s.client, "dev", lambda: "s" * 43).token()


def test_refusal_carries_code_and_retry_after(cloud):
    c = CloudClient(f"http://127.0.0.1:{cloud.port}")
    with pytest.raises(ApiRefusal) as e:
        c.request("POST", "/busy", {})
    assert e.value.status == 429 and e.value.code == "rate_limited" and e.value.retry_after == 30.0


def test_transport_error_when_nothing_listens():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    with pytest.raises(TransportError):
        CloudClient(f"http://127.0.0.1:{port}", timeout=2).heartbeat("t", "0.1.0", {})


def test_bearer_token_sent_and_secret_only_in_body(cloud):
    secret = secrets.token_urlsafe(32)
    s = DeviceSession(CloudClient(f"http://127.0.0.1:{cloud.port}"), "dev", lambda: secret)
    s.call(s.client.heartbeat, "0.1.0", {"recorders": {}})
    tok_call = next(c for c in cloud.calls if c[1] == "/edge/v1/oauth/token")
    hb_call = next(c for c in cloud.calls if c[1] == "/edge/v1/heartbeat")
    assert tok_call[3]["device_secret"] == secret and tok_call[2] == ""
    assert hb_call[2] == f"Bearer {cloud.issued[-1]}" and secret not in json.dumps(hb_call[3])


def test_redirects_are_refused_and_the_bearer_token_never_leaves(cloud):
    other = FakeCloud()  # another host the redirect points to
    try:
        cloud.redirect_to = f"http://127.0.0.1:{other.port}"
        c = CloudClient(f"http://127.0.0.1:{cloud.port}")
        with pytest.raises(ApiRefusal) as e:
            c.desired("TOKEN-" + secrets.token_hex(8))
        assert e.value.status == 302
        assert [x[1] for x in cloud.calls] == ["/edge/v1/desired"]
        assert other.calls == []  # nothing, and in particular no Authorization header, reached the other host
        cloud.redirect_to = None
        assert c.desired("t")["device_id"] == "dev"
    finally:
        other.close()
