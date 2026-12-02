"""Round-2 verification follow-ups for the auth and API-edge items (2026-12-02).

ACI-01(a) residual  uvicorn's trace logger no longer hides the connection (the app looks through its receive wrapper),
                    so a non-empty AIV_TRUSTED_PROXIES cannot make the app trust uvicorn's X-Forwarded-For rewrite; in
                    production a still-hidden connection with forwarding headers is an unknown address
internal gate       a known token on another account's route prefix is refused before the body is read
D-220               a body the JSON parser gives up on is 422 validation_failed problem+json, not FastAPI's bare 400
register:all DoS    per-address rate keys count an IPv6 client as its /64; a global ceiling refusal is logged
login               a successful login revokes the session behind the cookie the browser sent

Each test names what the code before this follow-up did. Client addresses come from 100.113.0.0/16 and 2001:db8::/32.
"""
from __future__ import annotations

import asyncio
import dataclasses
import itertools
import logging
import secrets

import pytest

from conftest import run
from helpers import PASSPHRASE, register_tenant
from test_live import internal_client  # noqa: F401  (fixture reuse)
from test_security_auth import _raw_http
from test_security_unit import _Cycle, _Transport

from aivision_backend.api import app as app_module
from aivision_backend.api import auth
from aivision_backend.api.deps import SESSION_COOKIE

REG, LOGIN, SESSION = "/api/v1/auth/register", "/api/v1/auth/login", "/api/v1/auth/session"
EVENTS, SYNC = "/internal/v1/ai/events", "/internal/v1/media/sync"
_N = itertools.count(1)


def fresh_ip() -> str:
    n = next(_N)
    return f"100.113.{n // 250}.{1 + n % 250}"


def new_email(prefix: str = "r2c") -> str:
    return f"{prefix}-{secrets.token_hex(4)}@example.com"


def reg_body(email: str) -> dict:
    return {"email": email, "company_name": "Acme", "country": "IN", "home_region": "in-mum"}


def _svc(app_ctx, account: str) -> dict:
    return {"authorization": f"Service {app_ctx['settings'].service_tokens[account]}"}


# =====================================================================================================================
# ACI-01(a) residual: hidden transport with a non-empty trusted list

SPOOF = {"x-forwarded-for": "198.18.26.1", "x-forwarded-proto": "https"}


def _run_stack(app, scope, receive):
    loop = asyncio.new_event_loop()
    try:
        loop.run_until_complete(app(scope, receive, None))
    finally:
        loop.close()


def _seen_through(stack_for, client, headers, receive):
    seen = {}

    async def inner(scope, receive, send):
        seen.update(client=scope["client"], scheme=scope["scheme"], headers={k.decode() for k, _ in scope["headers"]})

    scope = {"type": "http", "client": client, "scheme": "http", "headers": [(k.encode(), v.encode()) for k, v in headers.items()]}
    _run_stack(stack_for(inner), scope, receive)
    return seen


def test_the_trace_loggers_wrapper_no_longer_hides_the_connection():
    """uvicorn's own order: ProxyHeadersMiddleware (trusting 127.0.0.1) outside MessageLoggerMiddleware (log level trace)
    outside the app. Before, with AIV_TRUSTED_PROXIES=10.0.0.0/8 (not the loopback peer), the app fell back to
    scope["client"], which uvicorn had rewritten to the client's own X-Forwarded-For: ('198.18.26.1', 0)."""
    from uvicorn.middleware.message_logger import MessageLoggerMiddleware
    from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

    def stack(inner):
        mw = app_module.ClientAddressMiddleware(inner, app_module.parse_trusted_proxies("10.0.0.0/8"))
        return ProxyHeadersMiddleware(MessageLoggerMiddleware(mw), trusted_hosts="127.0.0.1")

    cycle = _Cycle(_Transport(("127.0.0.1", 50123)))
    seen = _seen_through(stack, ("127.0.0.1", 50123), SPOOF, cycle.receive)
    assert seen["client"] == ("127.0.0.1", 50123) and seen["scheme"] == "http"
    assert not seen["headers"] & {"x-forwarded-for", "x-forwarded-proto"}
    # through the wrapper, a trusted front proxy's header is still honoured, read from the right
    proxy = _Cycle(_Transport(("10.0.0.5", 4000)))
    seen = _seen_through(lambda inner: MessageLoggerMiddleware(
        app_module.ClientAddressMiddleware(inner, app_module.parse_trusted_proxies("10.0.0.0/8"))),
        ("10.0.0.5", 4000), {"x-forwarded-for": "6.6.6.6, 203.0.113.70"}, proxy.receive)
    assert seen["client"] == ("203.0.113.70", 0)


def test_production_treats_a_still_hidden_connection_as_unknown_even_with_trusted_proxies(app_ctx):
    """Before: with any AIV_TRUSTED_PROXIES set, a hidden transport always fell back to scope["client"]."""
    async def hidden_receive():  # no transport anywhere, not even behind a wrapper
        return {"type": "http.request", "body": b"", "more_body": False}

    def stack(strict):
        return lambda inner: app_module.ClientAddressMiddleware(inner, app_module.parse_trusted_proxies("10.0.0.0/8"),
                                                                strict_hidden=strict)

    strict = _seen_through(stack(True), ("10.0.0.5", 4000), {"x-forwarded-for": "198.18.26.2"}, hidden_receive)
    assert strict["client"] is None and "x-forwarded-for" not in strict["headers"]
    assert _seen_through(stack(True), ("10.0.0.5", 4000), {}, hidden_receive)["client"] == ("10.0.0.5", 4000)  # no headers
    lenient = _seen_through(stack(False), ("10.0.0.5", 4000), {"x-forwarded-for": "198.18.26.2"}, hidden_receive)
    assert lenient["client"] == ("198.18.26.2", 0)   # outside production (in-process test clients have no transport)
    prod = dataclasses.replace(app_ctx["settings"], env="production")
    app = app_module.create_app(prod, database=app_ctx["db"], mailer=app_ctx["mailer"], trusted_proxies="10.0.0.0/8")
    outer = app.build_middleware_stack()
    assert isinstance(outer, app_module.ClientAddressMiddleware) and outer.strict_hidden is True
    dev = app_module.create_app(app_ctx["settings"], database=app_ctx["db"], mailer=app_ctx["mailer"], trusted_proxies="10.0.0.0/8")
    assert dev.build_middleware_stack().strict_hidden is False


def test_real_uvicorn_at_trace_level_with_a_trusted_list_ignores_forged_forwarding(app_ctx, admin_conn):
    """The verifier's probe: real uvicorn, log_level trace, proxy headers on (forwarded_allow_ips 127.0.0.1) and
    AIV_TRUSTED_PROXIES=10.0.0.0/8. Before: three forged X-Forwarded-For values made three register:ip counters."""
    import uvicorn

    app = app_module.create_app(app_ctx["settings"], database=app_ctx["db"], mailer=app_ctx["mailer"], trusted_proxies="10.0.0.0/8")
    loggers = {n: logging.getLogger(n).level for n in ("uvicorn", "uvicorn.error", "uvicorn.access", "uvicorn.asgi")}
    forged = [f"198.18.26.{10 + i}" for i in range(3)]
    peer_key = "register:ip:127.0.0.1"
    before = run(admin_conn.fetchval("SELECT coalesce(max(hits), 0) FROM platform.rate_limits WHERE key = $1", peer_key))

    async def scenario():
        cfg = uvicorn.Config(app, host="127.0.0.1", port=0, lifespan="off", log_config=None, log_level="trace",
                             proxy_headers=True, forwarded_allow_ips="127.0.0.1,::1")
        server = uvicorn.Server(cfg)
        task = asyncio.create_task(server.serve())
        try:
            for _ in range(1000):
                if server.started or task.done():
                    break
                await asyncio.sleep(0.01)
            assert server.started, "uvicorn did not start"
            assert type(cfg.loaded_app.app).__name__ == "MessageLoggerMiddleware"
            port = server.servers[0].sockets[0].getsockname()[1]
            return [(await _raw_http(port, REG, reg_body(new_email("trace10")), {"X-Forwarded-For": ip}))[0] for ip in forged]
        finally:
            server.should_exit = True
            await task

    try:
        codes = run(scenario())
    finally:
        for name, level in loggers.items():
            logging.getLogger(name).setLevel(level)
    assert set(codes) <= {202, 429}
    rows = run(admin_conn.fetch("SELECT key FROM platform.rate_limits WHERE key = ANY($1::text[])",
                                [f"register:ip:{ip}" for ip in forged]))
    assert rows == [], "a client-chosen address got its own rate counter"
    after = run(admin_conn.fetchval("SELECT hits FROM platform.rate_limits WHERE key = $1", peer_key))
    assert after - before == 3, (before, after)


# =====================================================================================================================
# internal API: another account's token is refused before the body is read

def test_another_accounts_token_is_refused_before_the_body_is_read(app_ctx, internal_client):  # noqa: F811
    """Before: only unknown tokens were refused early; the media agent's token on POST /internal/v1/ai/events had its
    5 MiB body read and parsed before the route dependency answered 403 (verifier: 5,242,889 bytes consumed)."""
    piece = b"x" * (64 * 1024)
    r = run(internal_client.post(EVENTS, headers=_svc(app_ctx, "media_agent"), chunks=[piece] * 80))
    assert r.status_code == 403 and r.json()["code"] == "forbidden" and r.consumed == 0
    assert r.headers["content-type"] == "application/problem+json" and r.headers.get("x-request-id")
    r = run(internal_client.get(SYNC, headers=_svc(app_ctx, "ai_worker")))
    assert r.status_code == 403 and r.consumed == 0
    r = run(internal_client.get("/internal/v1/ai/assignments", headers=_svc(app_ctx, "media_agent")))
    assert r.status_code == 403
    # each account still reaches its own routes
    assert run(internal_client.get(SYNC, headers=_svc(app_ctx, "media_agent"))).status_code == 200
    assert run(internal_client.get("/internal/v1/ai/assignments", headers=_svc(app_ctx, "ai_worker"))).status_code == 200
    own = run(internal_client.post(EVENTS, headers=_svc(app_ctx, "ai_worker"), json={"lease": "x"}))
    assert own.status_code == 422 and own.consumed > 0


# =====================================================================================================================
# D-220: bodies the JSON parser gives up on

def _problem(r) -> None:
    assert r.status_code == 422, (r.status_code, r.text[:200])
    assert r.headers["content-type"] == "application/problem+json" and r.json()["code"] == "validation_failed"


def test_unparsable_bodies_are_validation_problems_on_both_apps(client, app_ctx, internal_client, caplog):  # noqa: F811
    """Before: 400 application/json {"detail": "There was an error parsing the body"} for nesting deeper than the
    parser's recursion limit and for integers over 4300 digits."""
    caplog.set_level(logging.WARNING)
    anon = client(client_ip=fresh_ip())
    _problem(run(anon.post(LOGIN, content=b"[" * 30000)))
    _problem(run(anon.post(LOGIN, content=b'{"email": "a@b.co", "password": ' + b"9" * 5000 + b"}")))
    _problem(run(internal_client.post(EVENTS, headers=_svc(app_ctx, "ai_worker"), content=b"[" * 200000)))
    assert not [r for r in caplog.records if r.levelno >= logging.ERROR]
    # malformed JSON was already a validation problem, and stays one
    _problem(run(anon.post(LOGIN, content=b'{"email": ')))


# =====================================================================================================================
# register:all exhaustion: IPv6 /64 grouping and a logged refusal

def test_ipv6_clients_share_one_rate_budget_per_64(client, admin_conn):
    """Before: rate keys used the full /128, so one host with a /64 had unlimited per-address budgets
    (register:ip:{each address}) and could use up register:all on its own."""
    a, b = secrets.randbelow(0xFFFF), secrets.randbelow(0xFFFF)
    net = f"2001:db8:{a:x}:{b:x}"
    for host in ("1", "dead:beef:1:2", "ffff:ffff:ffff:ffff"):
        assert run(client(client_ip=f"{net}:{host}" if host.count(":") == 3 else f"{net}::{host}").post(
            REG, json=reg_body(new_email("v6")))).status_code == 202
    other = f"2001:db8:{a:x}:{(b + 1) % 0xFFFF:x}::1"
    assert run(client(client_ip=other).post(REG, json=reg_body(new_email("v6")))).status_code == 202
    want = {f"register:ip:{net}::/64": 3, f"register:ip:2001:db8:{a:x}:{(b + 1) % 0xFFFF:x}::/64": 1}
    per_host = [f"register:ip:{net}::1", f"register:ip:{net}:dead:beef:1:2", f"register:ip:{other}"]
    rows = {r["key"]: r["hits"] for r in run(admin_conn.fetch(
        "SELECT key, hits FROM platform.rate_limits WHERE key = ANY($1::text[])", [*want, *per_host]))}
    assert rows == want, rows                                           # one key per /64, none per address
    # login counters group the same way
    run(client(client_ip=f"{net}::77").post(LOGIN, json={"email": new_email("v6l"), "password": "x" * 14}))
    assert run(admin_conn.fetchval("SELECT hits FROM platform.rate_limits WHERE key = $1", f"login:ip:{net}::/64")) == 1


def test_a_global_ceiling_refusal_is_logged_for_alerting(client, monkeypatch, caplog):
    """Before: nothing was logged when register:all or mail:all refused every address."""
    monkeypatch.setattr(auth, "REGISTER_ALL_KEY", f"register:all:test-{secrets.token_hex(4)}")
    monkeypatch.setattr(auth, "REGISTER_ALL", (3600, 1))
    monkeypatch.setattr(auth, "_global_warned", {})
    caplog.set_level(logging.WARNING, logger="aivision.api.auth")
    assert run(client(client_ip=fresh_ip()).post(REG, json=reg_body(new_email("gl")))).status_code == 202
    for _ in range(3):
        assert run(client(client_ip=fresh_ip()).post(REG, json=reg_body(new_email("gl")))).status_code == 429
    warnings = [r.getMessage() for r in caplog.records if "global rate ceiling" in r.getMessage()]
    assert len(warnings) == 1 and auth.REGISTER_ALL_KEY in warnings[0]   # once a minute per ceiling, not per request


# =====================================================================================================================
# login revokes the session behind the browser's previous cookie

def test_login_revokes_the_session_behind_the_previous_cookie(client, app_ctx):
    """Before: login created a new session and left the old one valid, so the replaced cookie still worked (and its
    viewer sessions lived on until expiry)."""
    c, s = register_tenant(client, app_ctx["mailer"])
    old = c.cookies[SESSION_COOKIE]
    keeper = client(client_ip=fresh_ip())
    keeper.cookies[SESSION_COOKIE] = old
    assert run(keeper.get(SESSION)).status_code == 200
    assert run(c.post(LOGIN, json={"email": s["email"], "password": PASSPHRASE})).status_code == 200
    assert c.cookies[SESSION_COOKIE] != old
    assert run(c.get(SESSION)).status_code == 200                      # the new session works
    assert run(keeper.get(SESSION)).status_code == 401                 # the replaced one is revoked
    # a failed login revokes nothing
    other = client(client_ip=fresh_ip())
    assert run(other.post(LOGIN, json={"email": s["email"], "password": PASSPHRASE})).status_code == 200
    held = other.cookies[SESSION_COOKIE]
    assert run(other.post(LOGIN, json={"email": s["email"], "password": "wrong-password-1"})).status_code == 401
    assert other.cookies[SESSION_COOKIE] == held and run(other.get(SESSION)).status_code == 200


@pytest.mark.parametrize("value", ["", "not-a-session-token"])
def test_login_with_a_junk_cookie_still_works(client, app_ctx, value):
    _, s = register_tenant(client, app_ctx["mailer"])
    c = client(client_ip=fresh_ip())
    if value:
        c.cookies[SESSION_COOKIE] = value
    assert run(c.post(LOGIN, json={"email": s["email"], "password": PASSPHRASE})).status_code == 200
    assert run(c.get(SESSION)).status_code == 200
