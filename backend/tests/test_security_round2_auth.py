"""Round-2 regression tests for the auth and API-edge owner (security review follow-up, 2026-12-02).

ACI-08 / ACI-01(b)  trusted-proxy walk, production refuses an empty AIV_TRUSTED_PROXIES (unless AIV_DIRECT_CLIENTS=1),
                    global registration and mail ceilings that no single address controls
ACI-01(a)           no fallback to a possibly rewritten scope["client"]: unknown address, one shared bucket
MAO-2 / AUTHZ-1     each process loads only its own secrets; the internal API keeps only service token hashes
ACI-07 secondary    internal API body limits and pre-body authentication, bounded EventIn.details, payload_too_large
                    in the contract table, declared oversize bodies answered as problem+json with the usual headers
NUL / controls      NUL and lone surrogates are 422 field errors, never logged 500s

Each test names what the code before this round did. Client addresses come from 100.112.0.0/16 (fresh_ip), so the
per-address limits of other test files are not touched.
"""
from __future__ import annotations

import asyncio
import hashlib
import itertools
import logging
import secrets

import asyncpg
import pytest

from conftest import run
from helpers import PASSPHRASE, create_site, register_tenant
from test_events import ZONE, _assignment, _event_body
from test_live import _paired_camera, internal_client  # noqa: F401  (fixture reuse)
from test_security_auth import _raw_http

from aivision_backend.api import auth
from aivision_backend.core import config, errors

REG, COMPLETE, LOGIN = "/api/v1/auth/register", "/api/v1/auth/register/complete", "/api/v1/auth/login"
EVENTS = "/internal/v1/ai/events"
_N = itertools.count(1)
SVC_ENV = ("AIV_SVC_MEDIA_AGENT_TOKEN", "AIV_SVC_AI_WORKER_TOKEN", "AIV_SVC_MEDIA_AGENT_TOKEN_SHA256",
           "AIV_SVC_AI_WORKER_TOKEN_SHA256")


def fresh_ip() -> str:
    n = next(_N)
    return f"100.112.{n // 250}.{1 + n % 250}"


def new_email(prefix: str = "r2") -> str:
    return f"{prefix}-{secrets.token_hex(4)}@example.com"


def reg_body(email: str, **over) -> dict:
    return {"email": email, "company_name": "Acme", "country": "IN", "home_region": "in-mum", **over}


def _errors_logged(caplog) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.levelno >= logging.ERROR]


def _hexkey() -> str:
    return secrets.token_hex(32)


@pytest.fixture()
def clean_env(monkeypatch):
    for name in ("AIV_ENV", "AIV_KEYS_DIR", "AIV_DB_API_DSN", "AIV_DB_WORKER_DSN", "AIV_TRUSTED_PROXIES", "AIV_DIRECT_CLIENTS",
                 *SVC_ENV):
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


# =====================================================================================================================
# ACI-01(a): the address is unknown, not client-chosen, when the server hides the connection

def _through_uvicorn_proxy_headers(trusted: str, headers: dict) -> dict:
    """uvicorn's ProxyHeadersMiddleware (its default, trusting 127.0.0.1) in front of the app's middleware, with a
    `receive` that hides the transport, as uvicorn's trace-level MessageLoggerMiddleware does."""
    from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

    from aivision_backend.api import app as m

    seen = {}

    async def inner(scope, receive, send):
        seen.update(client=scope["client"], scheme=scope["scheme"], headers={k.decode() for k, _ in scope["headers"]})

    app = ProxyHeadersMiddleware(m.ClientAddressMiddleware(inner, m.parse_trusted_proxies(trusted)), trusted_hosts="127.0.0.1")
    scope = {"type": "http", "client": ("127.0.0.1", 50000), "scheme": "http",
             "headers": [(k.encode(), v.encode()) for k, v in headers.items()]}

    async def hidden_receive():  # a plain closure: no __self__.transport
        return {"type": "http.request", "body": b"", "more_body": False}

    loop = asyncio.new_event_loop()
    try:
        loop.run_until_complete(app(scope, hidden_receive, None))
    finally:
        loop.close()
    return seen


def test_rewritten_client_is_not_trusted_when_the_transport_is_hidden():
    """Before: the middleware fell back to scope["client"], which uvicorn had already set to the X-Forwarded-For value
    (203.0.113.9) and scheme 'https', so a launcher without --no-proxy-headers plus trace logging reopened the bypass."""
    spoof = {"x-forwarded-for": "203.0.113.9", "x-forwarded-proto": "https", "x-real-ip": "203.0.113.9"}
    seen = _through_uvicorn_proxy_headers("", spoof)
    assert seen["client"] is None and seen["scheme"] == "http"
    assert not seen["headers"] & {"x-forwarded-for", "x-forwarded-proto", "x-real-ip"}
    # without forwarding headers nothing was rewritten, so the scope's own peer still counts
    assert _through_uvicorn_proxy_headers("", {})["client"] == ("127.0.0.1", 50000)


def test_real_uvicorn_at_trace_level_puts_spoofed_requests_in_one_bucket(app_ctx, admin_conn):
    """Real uvicorn with its default proxy headers (trusting 127.0.0.1) and log_level trace, which wraps the app in
    MessageLoggerMiddleware. Before: every rotating X-Forwarded-For value got its own register:ip counter (verifier
    reproduction: client_ip '203.0.113.9', scheme 'https'). Since the round-2 follow-up the app finds the connection
    through the logger's wrapper, so all of them count on the real peer (127.0.0.1) instead of a client-chosen value."""
    import uvicorn

    loggers = {n: logging.getLogger(n).level for n in ("uvicorn", "uvicorn.error", "uvicorn.access", "uvicorn.asgi")}
    spoofed = [f"203.0.113.{200 + i}" for i in range(3)]

    async def scenario():
        cfg = uvicorn.Config(app_ctx["app"], host="127.0.0.1", port=0, lifespan="off", log_config=None, log_level="trace",
                             proxy_headers=True, forwarded_allow_ips="127.0.0.1,::1")
        server = uvicorn.Server(cfg)
        task = asyncio.create_task(server.serve())
        try:
            for _ in range(1000):
                if server.started or task.done():
                    break
                await asyncio.sleep(0.01)
            assert server.started, "uvicorn did not start"
            assert type(cfg.loaded_app.app).__name__ == "MessageLoggerMiddleware"  # the wrapper that hides the transport
            port = server.servers[0].sockets[0].getsockname()[1]
            return [(await _raw_http(port, REG, reg_body(new_email("trace")), {"X-Forwarded-For": ip,
                                                                              "X-Forwarded-Proto": "https"}))[0]
                    for ip in spoofed]
        finally:
            server.should_exit = True
            await task

    peer_key = "register:ip:127.0.0.1"
    before = run(admin_conn.fetchval("SELECT coalesce(max(hits), 0) FROM platform.rate_limits WHERE key = $1", peer_key))
    try:
        codes = run(scenario())
    finally:
        for name, level in loggers.items():
            logging.getLogger(name).setLevel(level)
    assert set(codes) <= {202, 429}  # 127.0.0.1's per-address budget is shared with other tests of this session
    forged = run(admin_conn.fetch("SELECT key FROM platform.rate_limits WHERE key = ANY($1::text[])",
                                  [f"register:ip:{ip}" for ip in spoofed]))
    assert forged == [], "a client-chosen address got its own rate counter"
    after = run(admin_conn.fetchval("SELECT hits FROM platform.rate_limits WHERE key = $1", peer_key))
    assert after - before == 3, (before, after)


# =====================================================================================================================
# ACI-08 / ACI-01(b): trusted proxies, production topology, global ceilings

def test_trusted_proxy_chain_takes_the_first_untrusted_address_from_the_right():
    """Caddy (overwrites X-Forwarded-For) -> Next (keeps it) -> API: both listed, the browser's address wins; an entry the
    client wrote on the left is never taken. Also: a network that trusts everyone is refused (new)."""
    from aivision_backend.api import app as m

    from test_security_unit import _Cycle, _Transport, _through  # noqa: F401  (shared helper)
    chain = "127.0.0.1, 10.0.0.0/8"
    via_next = _through(chain, ("127.0.0.1", 4000), {"x-forwarded-for": "198.51.100.23"},
                        receive=_Cycle(_Transport(("127.0.0.1", 4000))).receive)
    assert via_next["client"] == ("198.51.100.23", 0)
    forged_left = _through(chain, ("10.0.0.5", 4000), {"x-forwarded-for": "6.6.6.6, 198.51.100.23, 10.0.0.9"},
                           receive=_Cycle(_Transport(("10.0.0.5", 4000))).receive)
    assert forged_left["client"] == ("198.51.100.23", 0)
    for everyone in ("0.0.0.0/0", "::/0"):
        with pytest.raises(RuntimeError, match="trusts every address"):
            m.parse_trusted_proxies(everyone)


def _prod_api_keys(tmp_path):
    d = tmp_path / "api-keys"
    d.mkdir()
    for p in ("device_token", "media_ticket"):
        (d / f"{p}.key").write_text(_hexkey(), encoding="utf-8")
    return d


def test_production_start_needs_trusted_proxies_or_direct_clients(clean_env, tmp_path):
    """Before: production started with an empty AIV_TRUSTED_PROXIES, so behind the Next rewrite every browser had the
    address 127.0.0.1 and one login:ip budget, and the hard login lock worked like an email-only lock."""
    from aivision_backend.api.app import create_app
    from aivision_backend.core.db import Database
    from aivision_backend.core.mail import MemoryMailer

    settings = config.Settings(env="production", db_api_dsn="postgresql://u@127.0.0.1:1/x", public_app_origin="https://app.example",
                               mail_dir=tmp_path / "m", keys={"device_token": secrets.token_bytes(32),
                                                              "media_ticket": secrets.token_bytes(32)})
    make = lambda **kw: create_app(settings, database=Database(settings.db_api_dsn), mailer=MemoryMailer(), **kw)  # noqa: E731
    with pytest.raises(RuntimeError, match="AIV_TRUSTED_PROXIES"):
        make(trusted_proxies="")  # nothing in the environment either
    with pytest.raises(RuntimeError, match="AIV_TRUSTED_PROXIES"):
        make(trusted_proxies="", direct_clients="")
    with pytest.raises(RuntimeError, match="AIV_DIRECT_CLIENTS"):
        make(trusted_proxies="", direct_clients="yes")
    assert make(trusted_proxies="127.0.0.1", direct_clients="").state.trusted_proxies
    assert make(trusted_proxies="", direct_clients="1").state.trusted_proxies == ()
    clean_env.setenv("AIV_TRUSTED_PROXIES", "10.1.2.3")
    assert [str(n) for n in make().state.trusted_proxies] == ["10.1.2.3/32"]
    # development keeps working with nothing set
    dev = config.load_settings("api", env="dev", db_api_dsn="postgresql://u@127.0.0.1:1/x", mail_dir=tmp_path / "m")
    clean_env.delenv("AIV_TRUSTED_PROXIES")
    assert create_app(dev, database=Database(dev.db_api_dsn), mailer=MemoryMailer()).state.trusted_proxies == ()


def test_registration_has_a_ceiling_no_single_address_controls(client, app_ctx, monkeypatch):
    """Before: only per-address and per-email limits, so rotating addresses (or one shared proxy address) meant an
    unbounded number of registrations and mails. The global counter is taken last: a request already refused by its
    address or email rule does not use up everybody's budget."""
    monkeypatch.setattr(auth, "REGISTER_ALL_KEY", f"register:all:test-{secrets.token_hex(4)}", raising=False)
    monkeypatch.setattr(auth, "REGISTER_ALL", (3600, 2), raising=False)
    monkeypatch.setattr(auth, "REGISTER_EMAIL", (3600, 1))
    mailer = app_ctx["mailer"]
    first = new_email("ceil")
    assert run(client(client_ip=fresh_ip()).post(REG, json=reg_body(first))).status_code == 202
    again = run(client(client_ip=fresh_ip()).post(REG, json=reg_body(first)))  # refused by its email rule
    assert again.status_code == 429
    assert run(client(client_ip=fresh_ip()).post(REG, json=reg_body(new_email("ceil")))).status_code == 202
    sent = len(mailer.sent)
    over = run(client(client_ip=fresh_ip()).post(REG, json=reg_body(new_email("ceil"))))
    assert over.status_code == 429 and over.json()["code"] == "rate_limited" and over.headers["retry-after"] == "3600"
    assert len(mailer.sent) == sent, "a request over the ceiling must not send mail"


def test_account_mail_has_a_global_ceiling_that_answers_registered_and_new_emails_alike(client, app_ctx, monkeypatch):
    """Before: no address-independent bound on account mail. The ceiling is checked before the branch on whether the
    email has an account, so it reveals nothing about registered emails (ACI-05 stays closed)."""
    mailer = app_ctx["mailer"]
    _, owner = register_tenant(client, mailer)
    monkeypatch.setattr(auth, "MAIL_ALL_KEY", f"mail:all:test-{secrets.token_hex(4)}", raising=False)
    monkeypatch.setattr(auth, "MAIL_ALL", (3600, 1), raising=False)
    assert run(client(client_ip=fresh_ip()).post(REG, json=reg_body(new_email("mail")))).status_code == 202
    sent = len(mailer.sent)
    answers = [run(client(client_ip=fresh_ip()).post(REG, json=reg_body(e))) for e in (owner["email"], new_email("mail"))]
    assert [a.status_code for a in answers] == [429, 429] and answers[0].body == answers[1].body
    assert len(mailer.sent) == sent


# =====================================================================================================================
# MAO-2 / AUTHZ-1: each process holds only its own secrets

def test_public_api_holds_no_lease_key_and_no_service_tokens_in_production(clean_env, tmp_path):
    """Before: every backend process ran the same load_settings(); in production the public API refused to start without
    ai_lease.key and both service tokens, so a compromised public API could forge leases and call the internal API."""
    from aivision_backend.api.app import create_app

    keys = _prod_api_keys(tmp_path)
    for name, value in (("AIV_ENV", "production"), ("AIV_KEYS_DIR", str(keys)), ("AIV_DB_API_DSN", "postgresql://u@127.0.0.1:1/x"),
                        ("AIV_MAIL_DIR", str(tmp_path / "mail")), ("AIV_OBJECT_DIR", str(tmp_path / "obj")),
                        ("AIV_TRUSTED_PROXIES", "127.0.0.1")):
        clean_env.setenv(name, value)
    app = create_app()
    st = app.state.settings
    assert st.production and st.component == "api"
    assert set(st.keys) == {"device_token", "media_ticket"}
    assert st.service_tokens == {} and st.service_token_hashes == {}
    # a shared key directory or environment is refused, not silently loaded
    (keys / "ai_lease.key").write_text(_hexkey(), encoding="utf-8")
    with pytest.raises(RuntimeError, match="ai_lease.key"):
        create_app()
    (keys / "ai_lease.key").unlink()
    (keys / "svc_ai_worker.key").write_text("w" * 64, encoding="utf-8")
    with pytest.raises(RuntimeError, match="svc_ai_worker.key"):
        create_app()
    (keys / "svc_ai_worker.key").unlink()
    clean_env.setenv("AIV_SVC_MEDIA_AGENT_TOKEN", "m" * 64)
    with pytest.raises(RuntimeError, match="AIV_SVC_MEDIA_AGENT_TOKEN"):
        create_app()


def test_public_api_still_starts_in_development_with_its_own_keys_only(clean_env, tmp_path):
    """Development keeps one .local/secrets/keys.json; the public API takes only its two keys from it, and they are the
    same values the internal API (and the media agent) use, so tickets still verify across processes."""
    from asgi_client import Client

    from aivision_backend.api.app import create_app
    from aivision_backend.core.db import Database
    from aivision_backend.core.mail import MemoryMailer

    clean_env.setenv("AIV_ENV", "dev")
    clean_env.setenv("AIV_DB_API_DSN", "postgresql://u@127.0.0.1:1/x")
    clean_env.setenv("AIV_MAIL_DIR", str(tmp_path / "mail"))
    app = create_app(database=Database("postgresql://u@127.0.0.1:1/x"), mailer=MemoryMailer())
    st = app.state.settings
    assert set(st.keys) == {"device_token", "media_ticket"} and not getattr(st, "service_tokens", None)
    assert st.component == "api" and st.service_token_hashes == {}
    assert run(Client(app).get("/healthz")).status_code == 200
    internal = config.load_settings("internal")
    assert internal.keys["media_ticket"] == st.keys["media_ticket"] and set(internal.keys) == {"media_ticket", "ai_lease"}
    assert internal.service_tokens == {} and set(internal.service_token_hashes) == {"media_agent", "ai_worker"}


def _prod_internal_env(env, tmp_path):
    """Production environment for the internal API with a hash-only key directory; returns (directory, plain tokens)."""
    d, tokens = _prod_internal_dir(tmp_path)
    for name, value in (("AIV_ENV", "production"), ("AIV_KEYS_DIR", str(d)), ("AIV_DB_API_DSN", "postgresql://u@127.0.0.1:1/x"),
                        ("AIV_DB_WORKER_DSN", "postgresql://u@127.0.0.1:1/x"), ("AIV_MAIL_DIR", str(tmp_path / "mail")),
                        ("AIV_OBJECT_DIR", str(tmp_path / "obj"))):
        env.setenv(name, value)
    return d, tokens


def _prod_internal_dir(tmp_path):
    d = tmp_path / "internal-keys"
    d.mkdir()
    for p in ("media_ticket", "ai_lease"):
        (d / f"{p}.key").write_text(_hexkey(), encoding="utf-8")
    tokens = {"media_agent": secrets.token_urlsafe(32), "ai_worker": secrets.token_urlsafe(32)}
    for acc, tok in tokens.items():
        (d / f"{config.SERVICE_ACCOUNTS[acc]}.sha256").write_text(hashlib.sha256(tok.encode()).hexdigest(), encoding="utf-8")
    return d, tokens


def test_internal_api_keeps_only_service_token_hashes_in_production(clean_env, tmp_path):
    """Before: the internal API needed both plain bearer tokens (and the device-token key) in its key directory, so it
    did not start from this hash-only directory ('missing key file device_token.key')."""
    from aivision_backend.internal.app import create_app

    d, tokens = _prod_internal_env(clean_env, tmp_path)
    st = create_app().state.settings
    assert st.component == "internal"
    load = lambda: config.load_settings("internal", env="production", db_api_dsn="postgresql://x/y")  # noqa: E731
    assert set(st.keys) == {"media_ticket", "ai_lease"} and st.service_tokens == {}
    assert st.service_token_hashes == {acc: hashlib.sha256(t.encode()).digest() for acc, t in tokens.items()}
    assert tokens["ai_worker"] not in repr(st)
    for extra in ("svc_media_agent.key", "device_token.key"):  # a plain token or another component's key
        (d / extra).write_text(_hexkey(), encoding="utf-8")
        with pytest.raises(RuntimeError, match=extra.replace(".", r"\.")):
            load()
        (d / extra).unlink()
    clean_env.setenv("AIV_SVC_AI_WORKER_TOKEN", tokens["ai_worker"])
    with pytest.raises(RuntimeError, match="AIV_SVC_AI_WORKER_TOKEN"):
        load()
    clean_env.delenv("AIV_SVC_AI_WORKER_TOKEN")
    good = (d / "svc_ai_worker.sha256").read_text(encoding="utf-8")
    (d / "svc_ai_worker.sha256").write_text("not-a-hash", encoding="utf-8")
    with pytest.raises(RuntimeError, match="64 hex"):
        load()
    (d / "svc_ai_worker.sha256").write_text((d / "svc_media_agent.sha256").read_text(encoding="utf-8"), encoding="utf-8")
    with pytest.raises(RuntimeError, match="its own token"):
        load()
    derived = hashlib.sha256((d / "ai_lease.key").read_text(encoding="utf-8").strip().encode()).hexdigest()
    (d / "svc_ai_worker.sha256").write_text(derived, encoding="utf-8")  # the old derivation: token = hex of the lease key
    with pytest.raises(RuntimeError, match="equals a signing key"):
        load()
    (d / "svc_ai_worker.sha256").unlink()
    with pytest.raises(RuntimeError, match="missing service token hash"):
        load()
    (d / "svc_ai_worker.sha256").write_text(good, encoding="utf-8")
    assert load().service_token_hashes["ai_worker"] == hashlib.sha256(tokens["ai_worker"].encode()).digest()


def test_internal_api_authenticates_callers_against_the_stored_hashes(app_ctx, clean_env, tmp_path):
    from asgi_client import Client

    from aivision_backend.core.db import Database
    from aivision_backend.db import devdb
    from aivision_backend.internal.app import create_app

    d, tokens = _prod_internal_env(clean_env, tmp_path)
    db = Database(devdb.dsn("app_worker", app_ctx["db_name"]), max_size=2)
    run(db.open())
    try:
        c = Client(create_app(database=db), host="127.0.0.1:8001", scheme="http", default_headers={})
        svc = lambda tok: {"authorization": f"Service {tok}"}  # noqa: E731
        assert run(c.get("/internal/v1/media/sync", headers=svc(tokens["media_agent"]))).status_code == 200
        assert run(c.get("/internal/v1/media/sync", headers=svc(tokens["ai_worker"]))).status_code == 403
        for bad in (svc(hashlib.sha256(tokens["media_agent"].encode()).hexdigest()), svc("x" * 600), svc(""), {}):
            r = run(c.get("/internal/v1/media/sync", headers=bad))  # the stored hash itself is not a credential
            assert r.status_code == 401 and r.headers["content-type"] == "application/problem+json"
    finally:
        run(db.close())


# =====================================================================================================================
# ACI-07 secondary: internal API bodies and EventIn.details; declared oversize bodies on both apps

def _ai(app_ctx) -> dict:
    return {"authorization": f"Service {app_ctx['settings'].service_tokens['ai_worker']}"}


def test_internal_api_refuses_an_unauthenticated_body_before_reading_it(internal_client):  # noqa: F811
    """Before (verifier): 4.8 MB chunked to /internal/v1/ai/events without a token was read in full, parsed, then 422."""
    piece = b"x" * (64 * 1024)
    r = run(internal_client.post(EVENTS, chunks=[piece] * 75))
    assert r.status_code == 401 and r.consumed == 0 and r.json()["code"] == "unauthenticated"
    r = run(internal_client.post(EVENTS, headers={"authorization": "Service " + "0" * 64}, chunks=[piece] * 75))
    assert r.status_code == 401 and r.consumed == 0


def test_internal_api_body_limits(app_ctx, internal_client):  # noqa: F811
    """Before: no limit at all on the internal API. Now 16 KiB for every route, 6 MiB for event ingest; a declared
    oversize body is refused with nothing read, a streamed one is cut off at the limit."""
    from aivision_backend.internal import app as internal

    ai, piece = _ai(app_ctx), b"x" * (256 * 1024)
    streamed = run(internal_client.post(EVENTS, headers=ai, chunks=[piece] * 28))  # 7 MiB without Content-Length
    assert streamed.status_code == 413 and streamed.json()["code"] == "payload_too_large"
    assert streamed.consumed <= internal.EVENT_MAX_BODY + len(piece)
    declared = run(internal_client.post(EVENTS, headers={**ai, "content-length": str(7 * 1024 * 1024)}, chunks=[piece]))
    assert declared.status_code == 413 and declared.consumed == 0
    small_route = run(internal_client.get("/internal/v1/ai/assignments", headers={**ai, "content-length": "20000"},
                                          chunks=[b"x" * 20000]))
    assert small_route.status_code == 413 and small_route.consumed == 0
    under = run(internal_client.post(EVENTS, headers=ai, json={"lease": "x" * 40, "padding": "y" * (1024 * 1024)}))
    assert under.status_code == 422 and under.consumed > 1024 * 1024  # within the event limit: read, then validated
    assert (internal.INTERNAL_MAX_BODY, internal.EVENT_MAX_BODY) == (16 * 1024, 6 * 1024 * 1024)


def test_declared_oversize_body_is_a_problem_with_the_usual_headers_on_both_apps(client, internal_client, app_ctx):  # noqa: F811
    """Before: Starlette answered a declared Content-Length over the limit itself, outside the app: text/plain
    'Content Too Large' without x-request-id or security headers (the streamed case was already problem+json)."""
    anon = client(default_headers={})
    cases = [(anon, "/api/v1/auth/login", 1024 * 1024), (anon, "/edge/v1/heartbeat", 300 * 1024),
             (internal_client, EVENTS, 7 * 1024 * 1024)]
    for c, path, size in cases:
        r = run(c.post(path, headers={"content-length": str(size), "x-request-id": "trace-me-1", **(_ai(app_ctx) if c is internal_client else {})},
                       chunks=[b"{}"]))
        assert r.status_code == 413 and r.consumed == 0, (path, r.status_code)
        assert r.headers["content-type"] == "application/problem+json" and r.json()["code"] == "payload_too_large", path
        assert r.headers["x-request-id"] == "trace-me-1", path
        assert r.headers["x-content-type-options"] == "nosniff" and "frame-ancestors 'none'" in r.headers["content-security-policy"], path
        assert r.headers["cache-control"] == "no-store", path
    edge_ok = run(anon.post("/edge/v1/heartbeat", content=b" " * (200 * 1024)))  # under the edge limit: not refused early
    assert edge_ok.status_code != 413 and edge_ok.consumed == 200 * 1024
    from aivision_contracts.errors import ERRORS

    assert ERRORS["payload_too_large"].status == 413  # in the contract table now, not only in core/errors.py


def test_event_details_are_bounded(app_ctx, internal_client, client):  # noqa: F811
    """Before: details was an unbounded dict, stored as jsonb: 17 KiB, 9 levels or NaN were accepted, and a NUL in a
    details string failed in PostgreSQL with a logged 500 for a correctly leased event."""
    c, _ = register_tenant(client, app_ctx["mailer"])
    cam = _paired_camera(c, client)
    run(c.request("PUT", f"/api/v1/cameras/{cam['camera_id']}/ai", json={"enabled": True, "module_key": "restricted_zone_intrusion",
                                                                          "zone": ZONE}))
    item, auth_h = _assignment(internal_client, app_ctx["settings"], cam["camera_id"])
    deep: dict = {}
    node = deep
    for _ in range(9):
        node["n"] = {}
        node = node["n"]
    bad_cases = {"size": {"blob": "z" * (17 * 1024)}, "depth": deep, "nul": {"note": "a\u0000b"},
                 "nul_key": {"a\u0000b": 1}, "nan": {"score": float("nan")}}
    for name, details in bad_cases.items():
        body = _event_body(item, details=details)
        if name == "nan":  # json.dumps writes NaN, which FastAPI's parser accepts
            import json as _json
            r = run(internal_client.post(EVENTS, headers={**auth_h, "content-type": "application/json"},
                                         content=_json.dumps(body).encode()))
        else:
            r = run(internal_client.post(EVENTS, headers=auth_h, json=body))
        assert r.status_code == 422, (name, r.status_code, r.text[:200])
        assert any(e["field"] == "details" for e in r.json()["errors"]), name
    ok = run(internal_client.post(EVENTS, headers=auth_h, json=_event_body(item, details={"boxes": [[1, 2, 3, 4, 0.9]] * 50,
                                                                                         "frame_size": [640, 360]})))
    assert ok.status_code == 201, ok.text


# =====================================================================================================================
# NUL, control characters and lone surrogates: field errors, never 500

def test_login_with_a_nul_or_surrogate_email_is_a_field_error(client, caplog):
    """Before (verifier): POST /auth/login with a NUL in the email answered 500 and logged 'database error' with a
    CharacterNotInRepertoireError trace; the failure rolled back the login:ip hit, so these were never counted."""
    c = client(client_ip=fresh_ip())
    caplog.set_level(logging.ERROR)
    for email in ("a\u0000b@example.com", "\ud800user@example.com", "tab\tuser@example.com"):
        r = run(c.post(LOGIN, json={"email": email, "password": "whatever-password"}))
        assert r.status_code == 422 and r.json()["errors"][0]["field"] == "email", (repr(email), r.status_code)
    assert _errors_logged(caplog) == []


def test_lone_surrogates_are_refused_by_the_helpers_too(client):
    """Hardening, not a reproduced 500: pydantic's JSON parser already refuses a lone surrogate (JSON '\\ud800') in a
    body field with 422, before any handler runs (checked here). The helpers no longer depend on that: before,
    normalize_email() accepted it, token_hash() raised UnicodeEncodeError and password_problem() let it reach scrypt."""
    from aivision_backend.core import security

    r = run(client(client_ip=fresh_ip()).post(COMPLETE, json={"token": "\ud800" * 20, "password": PASSPHRASE, "display_name": "X"}))
    assert r.status_code == 422 and r.json()["errors"][0]["field"] == "token"
    assert security.normalize_email("\ud800x@example.com") is None
    assert security.token_hash("\ud800" * 20) != security.token_hash("?" * 20)  # no exception, no collision with '?'
    assert security.password_problem("Good-pass-\ud800-2026") is not None
    assert security.text_problem("a\ud800b") and security.text_problem("a\u0000b") and security.text_problem("a\tb")
    assert security.text_problem("Plot 4\nNoida", newlines=True) is None and security.text_problem("Plot 4\nNoida")


def test_sites_refuse_control_characters_with_a_field_error(client, app_ctx, caplog):
    """Before (verifier): PATCH /sites/{id} with a NUL in name, address or timezone, and POST /sites with a NUL name,
    answered 500 internal_error with a logged stack trace (the timezone case inside _valid_timezone)."""
    c, _ = register_tenant(client, app_ctx["mailer"])
    site = create_site(c)
    caplog.set_level(logging.ERROR)
    post = run(c.post("/api/v1/sites", json={"name": "a\u0000b", "country": "IN", "timezone": "Asia/Kolkata"}))
    assert post.status_code == 422 and post.json()["errors"][0]["field"] == "name"
    for field, value in (("name", "a\u0000b"), ("address", "a\u0000b"), ("timezone", "Asia/Kol\u0000kata"),
                         ("name", "bell\u0007"), ("timezone", "Asia/\ud800"), ("address", "x\u007f")):
        r = run(c.request("PATCH", f"/api/v1/sites/{site['id']}", json={field: value}))
        assert r.status_code == 422 and r.json()["errors"][0]["field"] == field, (field, repr(value), r.status_code)
    multi = run(c.request("PATCH", f"/api/v1/sites/{site['id']}", json={"address": "Plot 4\nSector 62\r\nNoida"}))
    assert multi.status_code == 200 and multi.json()["address"] == "Plot 4\nSector 62\r\nNoida"  # postal lines are fine
    created = run(c.post("/api/v1/sites", json={"name": "Second", "country": "IN", "timezone": "Asia/Kolkata",
                                                "address": "a\u0000b"}))
    assert created.status_code == 422 and created.json()["errors"][0]["field"] == "address"
    assert _errors_logged(caplog) == []


def test_database_text_errors_map_to_validation_failed(app_ctx, admin_conn, caplog):
    """Before: from_db() mapped neither 22021 (NUL in text), 22P05 (\\u0000 in jsonb) nor asyncpg's own encoding error
    (lone surrogate), so any route that let such a value through answered 500 and logged 'database error'."""
    from asgi_client import Client
    from fastapi import FastAPI

    caught = {}
    for name, sql, arg in (("nul_text", "SELECT $1::text", "a\u0000b"), ("nul_jsonb", "SELECT $1::jsonb", '{"a": "\\u0000"}'),
                           ("surrogate", "SELECT $1::text", "a\ud800b")):
        try:
            run(admin_conn.fetchval(sql, arg))
        except asyncpg.PostgresError as exc:
            caught[name] = exc
    assert set(caught) == {"nul_text", "nul_jsonb", "surrogate"}
    for name, exc in caught.items():
        mapped = errors.from_db(exc)
        assert mapped is not None and mapped.code == "validation_failed", (name, type(exc).__name__)
    assert errors.from_db(asyncpg.exceptions.DataError("other data error")) is None  # not every DataError is the client's

    tiny = FastAPI()
    errors.install(tiny)

    @tiny.get("/probe")
    async def probe(v: str):
        async with app_ctx["db"].tx() as conn:
            return {"v": await conn.fetchval("SELECT $1::text", v)}

    caplog.set_level(logging.ERROR)
    r = run(Client(tiny).get("/probe", params={"v": "a\u0000b"}))
    assert r.status_code == 422 and r.json()["code"] == "validation_failed"
    assert _errors_logged(caplog) == []
