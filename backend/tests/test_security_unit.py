"""Unit tests for passwords, tokens and codes (no database)."""
from __future__ import annotations

import time

import pytest

from aivision_backend.core import security as s


def test_password_hash_roundtrip_and_salt():
    h1, h2 = s.hash_password("a long enough secret 1"), s.hash_password("a long enough secret 1")
    assert h1 != h2 and h1.startswith("scrypt$32768$8$1$")
    assert s.verify_password("a long enough secret 1", h1)
    assert not s.verify_password("a long enough secret 2", h1)
    assert not s.verify_password("x", "garbage") and not s.verify_password("x", "md5$1$2$3$4$5")


@pytest.mark.parametrize("pw,ok", [("short", False), ("aaaaaaaaaaaaaaaa", False), ("correct horse battery", True),
                                   ("x" * 257, False)])
def test_password_policy(pw, ok):
    assert (s.password_problem(pw) is None) == ok


def test_password_may_not_contain_email_name():
    assert s.password_problem("rajesh-strong-pass-1", "rajesh@example.com") is not None


@pytest.mark.parametrize("email,norm", [(" User@Example.COM ", "user@example.com"), ("bad", None), ("a@b", None), ("x@y.co", "x@y.co")])
def test_email_normalization(email, norm):
    assert s.normalize_email(email) == norm


def test_signed_tokens_are_typed_audience_bound_and_expire():
    key = b"k" * 32
    t = s.sign({"sub": "1", "aud": "edge", "exp": time.time() + 60}, key, typ="dt+jwt")
    assert s.verify(t, key, typ="dt+jwt", aud="edge")["sub"] == "1"
    for kwargs in ({"typ": "mt+jwt", "aud": "edge"}, {"typ": "dt+jwt", "aud": "media"}):
        with pytest.raises(s.TokenError):
            s.verify(t, key, **kwargs)
    with pytest.raises(s.TokenError):
        s.verify(t, b"x" * 32, typ="dt+jwt", aud="edge")
    with pytest.raises(s.TokenError):
        s.verify(t, key, typ="dt+jwt", aud="edge", now=time.time() + 3600)
    h, p, sig = t.split(".")
    with pytest.raises(s.TokenError):
        s.verify(f"{h}.{p}x.{sig}", key, typ="dt+jwt", aud="edge")
    with pytest.raises(s.TokenError):
        s.verify("not-a-token", key, typ="dt+jwt", aud="edge")


def test_pairing_code_format_and_normalization():
    code = s.new_pairing_code()
    assert len(code) == 9 and code[4] == "-"
    assert s.normalize_pairing_code(code.lower()) == code.replace("-", "")
    assert s.normalize_pairing_code("abcd-efol") == "ABCDEF01"
    assert len(s.new_match_code()) == 6


# --- security review 2026-11-27 (ACI-09, ACI-06, ACI-01): unit level, no database ------------------------------------

import asyncio  # noqa: E402
import base64  # noqa: E402
import hashlib  # noqa: E402
import hmac  # noqa: E402
import json  # noqa: E402
import threading  # noqa: E402

from aivision_contracts import tokens as ct  # noqa: E402

KEY = b"k" * 32


def _b64t(text: str) -> str:
    return base64.urlsafe_b64encode(text.encode()).rstrip(b"=").decode()


def _b64j(obj) -> str:
    return _b64t(json.dumps(obj))


def _signed(header_obj, claims_obj, key: bytes = KEY) -> str:
    h, p = _b64j(header_obj), _b64j(claims_obj)
    sig = base64.urlsafe_b64encode(hmac.new(key, f"{h}.{p}".encode(), hashlib.sha256).digest()).rstrip(b"=").decode()
    return f"{h}.{p}.{sig}"


@pytest.mark.parametrize("header", [["x"], "s", 1, None, True, 1.5])
def test_verify_refuses_a_header_that_is_not_an_object(header):
    """ACI-09: header.get() on a list/str/number used to raise AttributeError (answered 500), before the signature."""
    with pytest.raises(ct.TokenError):
        ct.verify(f"{_b64j(header)}.{_b64j({})}.AAAA", KEY, typ="dt+jwt", aud="edge")


@pytest.mark.parametrize("claims", [["x"], "s", 7, None])
def test_verify_refuses_signed_claims_that_are_not_an_object(claims):
    with pytest.raises(ct.TokenError):
        ct.verify(_signed({"alg": "HS256", "typ": "dt+jwt"}, claims), KEY, typ="dt+jwt", aud="edge")


@pytest.mark.parametrize("token", [None, 123, b"a.b.c", ["a", "b", "c"], "a.b", "a.b.c.d", "é.b.c", "W10.e30.***",
                                   "deep"])
def test_verify_raises_only_token_error_on_garbage(token):
    if token == "deep":  # a deeply nested JSON header makes json.loads raise RecursionError
        token = _b64t("[" * 100000) + ".e30.AAAA"
    with pytest.raises(ct.TokenError):
        ct.verify(token, KEY, typ="dt+jwt", aud="edge")


def test_verify_still_accepts_a_good_token():
    t = ct.sign({"sub": "1", "aud": "edge", "exp": time.time() + 60}, KEY, typ="dt+jwt")
    assert ct.verify(t, KEY, typ="dt+jwt", aud="edge")["sub"] == "1"


def test_dummy_verify_costs_exactly_one_scrypt(monkeypatch):
    """ACI-06 item 4: the first unknown-email login used to cost two scrypts (the dummy hash was built lazily). A fresh
    copy of the module is loaded, so the result does not depend on which test called dummy_verify first."""
    import importlib.util

    calls = []
    real = hashlib.scrypt
    monkeypatch.setattr(hashlib, "scrypt", lambda *a, **kw: calls.append(1) or real(*a, **kw))
    spec = importlib.util.spec_from_file_location("security_fresh_copy", s.__file__)
    fresh = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fresh)
    assert calls == []  # importing costs nothing
    fresh.dummy_verify("whatever password 1")
    fresh.dummy_verify("whatever password 2")
    assert len(calls) == 2


def _fresh_loop_run(coro_fn):
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro_fn())
    finally:
        loop.close()


def test_password_work_runs_in_a_worker_thread_and_keeps_the_loop_free():
    """ACI-06: scrypt used to run on the event loop thread, stalling every other request for its whole duration."""
    t0 = time.perf_counter()
    stored = s.hash_password("a long enough secret 1")
    one = time.perf_counter() - t0

    async def scenario():
        gaps, stop = [], False

        async def ticker():
            last = time.perf_counter()
            while not stop:
                await asyncio.sleep(0.005)
                now = time.perf_counter()
                gaps.append(now - last)
                last = now

        tick = asyncio.create_task(ticker())
        await asyncio.sleep(0.02)
        ok = await asyncio.gather(*(s.verify_password_async("a long enough secret 1", stored) for _ in range(4)),
                                  s.dummy_verify_async("x"), s.hash_password_async("another long secret"))
        thread = await s._off_loop(threading.get_ident)
        stop = True
        await tick
        return ok, max(gaps), thread

    ok, worst, thread = _fresh_loop_run(scenario)
    assert ok[:4] == [True] * 4 and ok[5].startswith("scrypt$")
    assert thread != threading.get_ident()
    assert worst < one / 2, f"event loop blocked for {worst:.3f}s; one scrypt takes {one:.3f}s"


def test_password_work_is_capped_and_an_overfull_queue_fails_fast(monkeypatch):
    """At most SCRYPT_SLOTS scrypts run at once (32 MiB each); beyond SCRYPT_MAX_QUEUED waiting callers the next one gets
    PasswordWorkBusy at once instead of queueing without bound. Slots are returned when work ends or is cancelled."""
    monkeypatch.setattr(s, "SCRYPT_MAX_QUEUED", 2)
    release = threading.Event()
    running, peak, lock = [0], [0], threading.Lock()

    def work():
        with lock:
            running[0] += 1
            peak[0] = max(peak[0], running[0])
        release.wait(10)
        with lock:
            running[0] -= 1
        return "done"

    async def scenario():
        jobs = [asyncio.create_task(s._off_loop(work)) for _ in range(s.SCRYPT_SLOTS + 2)]
        await asyncio.sleep(0.2)
        with pytest.raises(s.PasswordWorkBusy):
            await s._off_loop(work)
        waiting = jobs[-1]
        waiting.cancel()  # a queued caller that goes away gives its place back
        await asyncio.sleep(0.01)
        extra = asyncio.create_task(s._off_loop(work))
        await asyncio.sleep(0.05)
        release.set()
        results = await asyncio.gather(*jobs[:-1], extra)
        gate = s._GATES[asyncio.get_running_loop()]
        return results, gate.inside, waiting.cancelled()

    results, inside, cancelled = _fresh_loop_run(scenario)
    assert results == ["done"] * (s.SCRYPT_SLOTS + 2) and cancelled
    assert peak[0] == s.SCRYPT_SLOTS and inside == 0


# --- ACI-01: the client address comes from the connection; forwarding headers only count from a trusted proxy ------

def _app_module():
    from aivision_backend.api import app

    return app


class _Transport:
    def __init__(self, peer, tls=False):
        self.peer, self.tls = peer, tls

    def get_extra_info(self, name, default=None):
        return {"peername": self.peer, "sslcontext": object() if self.tls else None}.get(name, default)


class _Cycle:
    """Stands in for uvicorn's RequestResponseCycle: the server passes its bound `receive`, and it holds the transport."""

    def __init__(self, transport):
        self.transport = transport

    async def receive(self):
        return {"type": "http.request", "body": b"", "more_body": False}


def _through(trusted: str, client, headers: dict, *, receive=None, outer=None, scheme="http"):
    seen = {}

    async def inner(scope, receive, send):
        seen.update(client=scope["client"], scheme=scope["scheme"],
                    headers={k.decode(): v.decode() for k, v in scope["headers"]})

    m = _app_module()
    app = m.ClientAddressMiddleware(inner, m.parse_trusted_proxies(trusted))
    if outer is not None:
        app = outer(app)
    scope = {"type": "http", "client": client, "scheme": scheme,
             "headers": [(k.encode(), v.encode()) for k, v in headers.items()]}

    async def plain_receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    _fresh_loop_run(lambda: app(scope, receive or plain_receive, None))
    return seen


SPOOF = {"x-forwarded-for": "203.0.113.9", "x-real-ip": "203.0.113.9", "forwarded": "for=203.0.113.9",
         "x-forwarded-proto": "https"}


def test_forwarding_headers_are_ignored_and_removed_without_a_trusted_proxy():
    # the peer comes from the connection, as under uvicorn (round 2: with the transport hidden and no trusted proxy the
    # address is unknown instead; test_security_round2_auth.py covers that case)
    seen = _through("", ("127.0.0.1", 50000), SPOOF, receive=_Cycle(_Transport(("127.0.0.1", 50000))).receive)
    assert seen["client"] == ("127.0.0.1", 50000) and seen["scheme"] == "http"
    assert not set(seen["headers"]) & set(SPOOF)


def test_a_trusted_proxy_supplies_the_client_address():
    seen = _through("10.0.0.0/8", ("10.0.0.5", 4000), {"x-forwarded-for": "198.51.100.1, 203.0.113.9, 10.0.0.7",
                                                        "x-forwarded-proto": "https"})
    assert seen["client"] == ("203.0.113.9", 0) and seen["scheme"] == "https"  # rightmost entry that is not our proxy


def test_a_trusted_proxy_with_unusable_forwarding_falls_back_to_the_peer():
    assert _through("10.0.0.5", ("10.0.0.5", 4000), {"x-forwarded-for": "203.0.113.9, junk"})["client"] == ("10.0.0.5", 4000)
    assert _through("10.0.0.5", ("10.0.0.5", 4000), {})["client"] == ("10.0.0.5", 4000)


def test_an_untrusted_peer_cannot_use_forwarding_even_when_a_proxy_is_configured():
    seen = _through("10.0.0.0/8", ("198.51.100.20", 4000), SPOOF)
    assert seen["client"] == ("198.51.100.20", 4000) and "x-forwarded-for" not in seen["headers"]


def test_an_ipv4_mapped_peer_is_normalised():
    assert _through("", ("::ffff:127.0.0.1", 1), {})["client"] == ("127.0.0.1", 1)


def test_uvicorns_own_proxy_header_rewrite_is_undone():
    """Uvicorn (default --proxy-headers, trusting 127.0.0.1) rewrites scope["client"] from X-Forwarded-For before the app
    runs. The app takes the peer from the connection's transport again, so a launcher that forgot --no-proxy-headers
    does not reopen the spoofing hole."""
    from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

    cycle = _Cycle(_Transport(("127.0.0.1", 50123)))
    seen = _through("", ("127.0.0.1", 50123), SPOOF, receive=cycle.receive,
                    outer=lambda app: ProxyHeadersMiddleware(app, trusted_hosts="127.0.0.1,::1"))
    assert seen["client"] == ("127.0.0.1", 50123) and seen["scheme"] == "http" and "x-forwarded-for" not in seen["headers"]
    tls = _Cycle(_Transport(("127.0.0.1", 50124), tls=True))
    assert _through("", ("203.0.113.9", 0), {}, receive=tls.receive)["scheme"] == "https"


def test_trusted_proxies_setting_is_validated():
    parse_trusted_proxies = _app_module().parse_trusted_proxies
    assert parse_trusted_proxies("") == () and parse_trusted_proxies(" , ") == ()
    assert [str(n) for n in parse_trusted_proxies("127.0.0.1, 10.0.0.0/8 ,::1")] == ["127.0.0.1/32", "10.0.0.0/8", "::1/128"]
    with pytest.raises(RuntimeError):
        parse_trusted_proxies("next-dev-server")
