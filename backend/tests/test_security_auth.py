"""Regression tests for the security review's authentication and API-edge findings (2026-11-27): ACI-01, ACI-05,
ACI-06, ACI-07, ACI-08, ACI-09, ACI-10, ACI-11, ACI-12. Each test fails on the code before the fix (see the docstrings).

Client addresses come from 100.64.0.0/10 through fresh_ip(), so the per-address limits of other tests are not touched.
"""
from __future__ import annotations

import asyncio
import base64
import itertools
import json
import secrets
import sys
import time
import uuid

from conftest import ROOT, run
from helpers import PASSPHRASE, create_site, last_token, register_tenant

for _p in (ROOT / "media" / "agent" / "src",):  # the media hook's token check (ACI-09) is tested here too
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

REG, COMPLETE, LOGIN = "/api/v1/auth/register", "/api/v1/auth/register/complete", "/api/v1/auth/login"
WRONG = "wrong password here"
_N = itertools.count(1)


def fresh_ip() -> str:
    n = next(_N)
    return f"100.64.{n // 250}.{1 + n % 250}"


def reg_body(email: str, **over) -> dict:
    return {"email": email, "company_name": "Acme", "country": "IN", "home_region": "in-mum", **over}


def new_email(prefix: str = "u") -> str:
    return f"{prefix}-{secrets.token_hex(4)}@example.com"


def _login(c, email: str, password: str):
    return run(c.post(LOGIN, json={"email": email, "password": password}))


def _b64j(obj) -> str:
    return base64.urlsafe_b64encode(json.dumps(obj).encode()).rstrip(b"=").decode()


# --- ACI-05: registration must not reveal which emails have accounts; refused attempts still count ------------------

def test_register_refusals_look_the_same_for_registered_and_new_emails(client, app_ctx):
    """Old code: an unknown home_region gave 202 for a registered email (and mailed its owner) but 422 for a new one; a
    blank or NUL company name likewise failed only on the new-email branch."""
    mailer = app_ctx["mailer"]
    _, owner = register_tenant(client, mailer)
    new = new_email("new")
    for bad in ({"home_region": "mars-1"}, {"company_name": "   "}, {"company_name": "Acme\u0000Ltd"}):
        sent = len(mailer.sent)
        answers = [run(client(client_ip=fresh_ip()).post(REG, json=reg_body(e, **bad))) for e in (owner["email"], new)]
        assert answers[0].status_code == answers[1].status_code == 422, (bad, [a.text for a in answers])
        assert answers[0].body == answers[1].body, bad
        assert len(mailer.sent) == sent, "a refused registration must not mail anyone"


def test_refused_registrations_still_count_toward_the_rate_limits(client):
    """Old code: the rate hits ran in the transaction that the refusal rolled back, so probes were never counted."""
    c = client(client_ip=fresh_ip())
    codes = [run(c.post(REG, json=reg_body(new_email(f"probe{i}"), home_region="mars-1"))).status_code for i in range(21)]
    assert codes == [422] * 20 + [429]
    email = new_email("probe")
    codes = [run(client(client_ip=fresh_ip()).post(REG, json=reg_body(email, home_region="mars-1"))).status_code for _ in range(6)]
    assert codes == [422] * 5 + [429]


# --- ACI-11: no requester-supplied text in mail sent to someone else ------------------------------------------------

def test_mail_to_an_existing_account_holder_carries_no_requester_text(client, app_ctx):
    """Old code put the requester's company_name into the mail sent to the registered owner (phishing via our sender)."""
    mailer = app_ctx["mailer"]
    _, owner = register_tenant(client, mailer)
    bait = "Account locked! Call +1-800-555-0100 or verify at https://aivision-verify.example now"
    r = run(client(client_ip=fresh_ip()).post(REG, json=reg_body(owner["email"], company_name=bait)))
    assert r.status_code == 202
    mail = mailer.sent[-1]
    assert mail["to"] == owner["email"] and "already has an account" in mail["body"]
    for piece in ("800-555-0100", "aivision-verify", "Account locked"):
        assert piece not in mail["body"] and piece not in mail["subject"]


# --- ACI-12: the password may not contain the registration email -----------------------------------------------------

def test_password_may_not_contain_the_registration_email(client, app_ctx):
    """Old code called password_problem without the email, so 'john.smith-2026' was accepted for john.smith@..."""
    local = f"john.smith.{secrets.token_hex(3)}"
    email = f"{local}@example.com"
    c = client(client_ip=fresh_ip())
    assert run(c.post(REG, json=reg_body(email))).status_code == 202
    token = last_token(app_ctx["mailer"], email)
    r = run(c.post(COMPLETE, json={"token": token, "password": f"{local.upper()}-2026!", "display_name": "John"}))
    assert r.status_code == 422 and r.json()["code"] == "validation_failed"
    assert r.json()["errors"] == [{"field": "password", "message": "Do not use your email address in the password."}]
    ok = run(c.post(COMPLETE, json={"token": token, "password": PASSPHRASE, "display_name": "John"}))
    assert ok.status_code == 201  # the refused password left the link usable


# --- ACI-06: scrypt off the event loop, bounded, and never for an unusable link ---------------------------------------

def test_unusable_registration_link_is_refused_before_any_password_hashing(client, app_ctx, monkeypatch):
    """Old code hashed the password while building the SQL call, before the link was checked: one scrypt per bad token."""
    from aivision_backend.core import security

    calls = []
    real = security.hash_password
    monkeypatch.setattr(security, "hash_password", lambda pw: calls.append(1) or real(pw))
    bad = run(client(client_ip=fresh_ip()).post(COMPLETE, json={"token": "x" * 43, "password": PASSPHRASE, "display_name": "A"}))
    assert bad.status_code == 400 and bad.json()["code"] == "token_invalid" and calls == []
    c, email = client(client_ip=fresh_ip()), new_email("once")
    run(c.post(REG, json=reg_body(email)))
    token = last_token(app_ctx["mailer"], email)
    assert run(c.post(COMPLETE, json={"token": token, "password": PASSPHRASE, "display_name": "A"})).status_code == 201
    again = run(client(client_ip=fresh_ip()).post(COMPLETE, json={"token": token, "password": PASSPHRASE, "display_name": "A"}))
    assert again.status_code == 409 and again.json()["code"] == "already_used" and calls == [1]


def test_concurrent_logins_do_not_stall_other_requests(client):
    """Old code ran scrypt on the event loop: /healthz waited for every queued login's scrypt in turn."""
    from aivision_backend.core import security

    t0 = time.perf_counter()
    security.hash_password("calibration secret 1")
    one = time.perf_counter() - t0

    async def scenario():
        tasks = [asyncio.ensure_future(client(client_ip=fresh_ip()).post(
            LOGIN, json={"email": new_email(f"nobody{i}"), "password": WRONG})) for i in range(6)]
        await asyncio.sleep(0.05)
        probe, latencies = client(), []
        while not all(t.done() for t in tasks):
            t1 = time.perf_counter()
            assert (await probe.get("/healthz")).status_code == 200
            latencies.append(time.perf_counter() - t1)
            await asyncio.sleep(0.02)
        return [t.result().status_code for t in tasks], latencies

    codes, latencies = run(scenario())
    assert codes == [401] * 6
    assert latencies and max(latencies) < one / 2, f"/healthz took {max(latencies):.3f}s; one scrypt takes {one:.3f}s"


def test_overfull_password_queue_answers_429(client, monkeypatch):
    from aivision_backend.core import security

    monkeypatch.setattr(security, "SCRYPT_MAX_QUEUED", -security.SCRYPT_SLOTS)  # no room at all
    r = _login(client(client_ip=fresh_ip()), new_email("busy"), WRONG)
    assert r.status_code == 429 and r.json()["code"] == "rate_limited" and r.headers["retry-after"] == "5"


# --- ACI-08: failures count, successes do not; nobody can lock a user out from another address ------------------------

def test_failed_logins_from_one_address_cannot_lock_the_user_out_elsewhere(client, app_ctx):
    """Old code: 10 attempts for an email from anywhere blocked even the right password everywhere for 15 minutes."""
    _, owner = register_tenant(client, app_ctx["mailer"])
    email = owner["email"]
    attacker, user = client(client_ip=fresh_ip()), client(client_ip=fresh_ip())
    assert [_login(attacker, email, WRONG).status_code for _ in range(10)] == [401] * 10
    locked = _login(attacker, email, PASSPHRASE)  # the (email, address) lock still holds there, right password or not
    assert locked.status_code == 429 and locked.headers["retry-after"] == "900"
    assert _login(user, email, PASSPHRASE).status_code == 200
    assert _login(attacker, email, PASSPHRASE).status_code == 429


def test_successful_logins_are_not_counted(client, app_ctx):
    """Old code counted every attempt: the 11th correct sign-in within 15 minutes got 429."""
    _, owner = register_tenant(client, app_ctx["mailer"])
    c = client(client_ip=fresh_ip())
    assert [_login(c, owner["email"], PASSPHRASE).status_code for _ in range(12)] == [200] * 12


def test_a_successful_sign_in_clears_the_failure_counters(client, app_ctx, admin_conn):
    _, owner = register_tenant(client, app_ctx["mailer"])
    email, c = owner["email"], client(client_ip=fresh_ip())
    keys = [f"login:pair:{c.client_ip}|{email}", f"login:email:{email}"]

    def hits():
        rows = run(admin_conn.fetch("SELECT key, hits FROM platform.rate_limits WHERE key = ANY($1::text[])", keys))
        return {r["key"]: r["hits"] for r in rows}

    for _ in range(3):
        assert _login(c, email, WRONG).status_code == 401
    assert hits() == {keys[0]: 3, keys[1]: 3}
    assert _login(c, email, PASSPHRASE).status_code == 200
    assert hits() == {keys[0]: 0, keys[1]: 0}


def test_email_wide_failure_limit_spares_addresses_that_signed_in_before(client, app_ctx, admin_conn):
    """The email-wide failure limit (50 per 15 minutes) is the soft control: it never refuses an address that signed in
    to the account before. Old code: its email limit (10) refused the user's own address too."""
    window, limit = 900, 50
    _, owner = register_tenant(client, app_ctx["mailer"])
    email = owner["email"]
    home, elsewhere = client(client_ip=fresh_ip()), client(client_ip=fresh_ip())
    assert _login(home, email, PASSPHRASE).status_code == 200  # home is now a known address for this account
    marker = f"login:known:{home.client_ip}|{email}"
    # "known" counts from the latest sign-in: one 29 days ago, then another now, keeps the address known for 30 more days
    run(admin_conn.execute("UPDATE platform.rate_limits SET window_start = now() - interval '29 days' WHERE key = $1", marker))
    assert _login(home, email, PASSPHRASE).status_code == 200
    assert run(admin_conn.fetchval("SELECT window_start > now() - interval '1 minute' FROM platform.rate_limits WHERE key = $1",
                                   marker))
    # failures for this email from many addresses (seeded: LOGIN_EMAIL[1] real attempts would cost as many scrypts)
    run(admin_conn.execute("""INSERT INTO platform.rate_limits (key, window_start, hits) VALUES ($1, now(), $2)
                              ON CONFLICT (key) DO UPDATE SET window_start = now(), hits = $2""",
                           f"login:email:{email}", limit))
    refused = _login(elsewhere, email, PASSPHRASE)
    assert refused.status_code == 429 and refused.headers["retry-after"] == str(window)
    assert _login(home, email, PASSPHRASE).status_code == 200       # the user's usual address still gets in ...
    assert _login(elsewhere, email, PASSPHRASE).status_code == 200  # ... and that sign-in cleared the email-wide count
    from aivision_backend.api import auth

    assert auth.LOGIN_EMAIL == (window, limit)


def test_a_typed_email_cannot_name_another_accounts_counter(client, app_ctx, admin_conn):
    """Counter keys are unambiguous: 'victim@x|<victim address>' must not feed the victim's (email, address) lock."""
    _, owner = register_tenant(client, app_ctx["mailer"])
    user, attacker = fresh_ip(), client(client_ip=fresh_ip())
    assert _login(attacker, f"{owner['email']}|{user}", WRONG).status_code == 401
    rows = run(admin_conn.fetch("SELECT key FROM platform.rate_limits WHERE key LIKE 'login:%' AND strpos(key, $1) > 0",
                                owner["email"]))
    assert {r["key"] for r in rows} == {f"login:pair:{attacker.client_ip}|{owner['email']}|{user}",
                                        f"login:email:{owner['email']}|{user}"}


# --- ACI-10: explicit null for a required site field is a 422 field error -------------------------------------------

def test_site_patch_rejects_null_for_required_fields(client, app_ctx):
    """Old code: {"name": null} reached .strip() on None and answered 500 with a logged stack trace."""
    c, _ = register_tenant(client, app_ctx["mailer"])
    site = create_site(c, name="Null test")
    url = f"/api/v1/sites/{site['id']}"
    for field in ("name", "country", "timezone"):
        r = run(c.patch(url, json={field: None}))
        assert r.status_code == 422 and r.json()["code"] == "validation_failed", (field, r.text)
        assert [e["field"] for e in r.json()["errors"]] == [field]
    blank = run(c.patch(url, json={"name": "   "}))
    assert blank.status_code == 422 and [e["field"] for e in blank.json()["errors"]] == ["name"]
    assert run(c.get(url)).json()["name"] == "Null test"
    cleared = run(c.patch(url, json={"address": None, "name": "  Branch  "}))
    assert cleared.status_code == 200 and cleared.json()["address"] is None and cleared.json()["name"] == "Branch"


# --- ACI-09: a token whose header is not a JSON object is 401/403, never 500 -----------------------------------------

def test_bearer_token_with_a_non_object_header_is_401(client):
    """Old code: header.get on a list raised AttributeError in verify(), so /edge/v1 answered 500."""
    for header in (["x"], "s", 1, None):
        token = f"{_b64j(header)}.{_b64j({})}.AAAA"
        r = run(client().post("/edge/v1/heartbeat", json={"version": "0.1.0", "reported": {}},
                              headers={"authorization": f"Bearer {token}"}))
        assert r.status_code == 401 and r.json()["code"] == "unauthenticated", (header, r.status_code)


def test_media_hook_refuses_malformed_credentials_without_raising():
    from aivision_media_agent.hook import SyncState, decide

    state = SyncState(active_paths={"t/c"}, synced_at=time.time())
    for token in (123, 1.5, True, ["x"], {"a": 1}, f"{_b64j(['x'])}.{_b64j({})}.AAAA", f"{_b64j('s')}.{_b64j({})}.AAAA"):
        for action, protocol in (("read", "webrtc"), ("read", "rtsp"), ("publish", "rtsp")):
            d = decide({"action": action, "path": "t/c", "protocol": protocol, "ip": "203.0.113.1", "token": token},
                       b"k" * 32, state)
            assert d.status == 403, (token, action, d)


# --- ACI-07: bodies are limited before they are read or parsed -------------------------------------------------------

def test_oversized_bodies_are_refused_before_they_are_read_or_parsed(client):
    """Old code read and JSON-parsed any body (about 27x its size in heap) before CSRF or authentication."""
    API_MAX_BODY, EDGE_MAX_BODY = 64 * 1024, 256 * 1024
    piece = 64 * 1024
    chunk = b"{}," * (piece // 3) + b" " * (piece % 3)
    anon = client(default_headers={})  # no CSRF header: a body that got parsed would be answered 403 or 422
    streamed = run(anon.post(LOGIN, chunks=[chunk] * 16))  # 1 MiB, chunked (no Content-Length)
    assert streamed.status_code == 413, streamed.text
    assert streamed.json()["code"] == "payload_too_large" and streamed.headers["content-type"] == "application/problem+json"
    assert streamed.consumed <= API_MAX_BODY + piece  # stopped at the chunk that crossed the limit
    announced = run(anon.post(LOGIN, content=chunk * 16, headers={"content-length": str(len(chunk) * 16)}))
    assert announced.status_code == 413 and announced.consumed == 0  # refused on Content-Length, nothing read
    small = run(anon.post(LOGIN, content=b"x" * (API_MAX_BODY - 1)))
    assert small.status_code != 413
    # the edge gateway allows more (reports of up to 128 channels), with the same rule
    under = run(anon.post("/edge/v1/heartbeat", chunks=[chunk] * (EDGE_MAX_BODY // piece - 1)))
    assert under.status_code == 422 and under.consumed == len(chunk) * (EDGE_MAX_BODY // piece - 1)  # read, then parsed
    over = run(anon.post("/edge/v1/heartbeat", chunks=[chunk] * 16))
    assert over.status_code == 413 and over.consumed <= EDGE_MAX_BODY + piece
    from aivision_backend.api import app as app_module

    assert (app_module.API_MAX_BODY, app_module.EDGE_MAX_BODY) == (API_MAX_BODY, EDGE_MAX_BODY)


# --- ACI-01: the client address cannot be chosen by the client ----------------------------------------------------

async def _raw_http(port: int, path: str, body: dict, headers: dict) -> tuple[int, dict | None]:
    reader, writer = await asyncio.open_connection("127.0.0.1", port)
    data = json.dumps(body).encode()
    lines = [f"POST {path} HTTP/1.1", "Host: app.localhost:8443", "Connection: close", "X-AIV-Request: 1",
             "Content-Type: application/json", f"Content-Length: {len(data)}", *(f"{k}: {v}" for k, v in headers.items())]
    writer.write(("\r\n".join(lines) + "\r\n\r\n").encode() + data)
    await writer.drain()
    raw = await reader.read()
    writer.close()
    head, _, payload = raw.partition(b"\r\n\r\n")
    return int(head.split(b" ", 2)[1]), (json.loads(payload) if payload else None)


def test_spoofed_forwarded_for_through_real_uvicorn_neither_dodges_limits_nor_forges_ips(app_ctx, admin_conn):
    """The app served by uvicorn with its default proxy-header handling (trusting 127.0.0.1, where the Next dev server
    connects from). Old code: uvicorn took the client address from X-Forwarded-For, so a new value per request got a
    fresh per-address budget each time, and the forged address was stored in sessions and audit rows."""
    import uvicorn

    app, mailer = app_ctx["app"], app_ctx["mailer"]
    peer_keys = ["register:ip:127.0.0.1", "complete:ip:127.0.0.1"]
    emails = [new_email(f"xff{i}") for i in range(21)]

    async def scenario():
        config = uvicorn.Config(app, host="127.0.0.1", port=0, lifespan="off", log_config=None, log_level="warning",
                                proxy_headers=True, forwarded_allow_ips="127.0.0.1,::1")  # uvicorn's defaults, stated
        server = uvicorn.Server(config)
        task = asyncio.create_task(server.serve())
        try:
            for _ in range(1000):
                if server.started or task.done():
                    break
                await asyncio.sleep(0.01)
            assert server.started, "uvicorn did not start"
            port = server.servers[0].sockets[0].getsockname()[1]
            codes = [(await _raw_http(port, REG, reg_body(e), {"X-Forwarded-For": f"203.0.113.{i + 1}"}))[0]
                     for i, e in enumerate(emails)]
            done = await _raw_http(port, COMPLETE, {"token": last_token(mailer, emails[0]), "password": PASSPHRASE,
                                                    "display_name": "X"}, {"X-Forwarded-For": "198.51.100.77"})
            return codes, done
        finally:
            server.should_exit = True
            await task

    run(admin_conn.execute("DELETE FROM platform.rate_limits WHERE key = ANY($1::text[])", peer_keys))
    try:
        codes, (status, out) = run(scenario())
    finally:  # other tests' clients use 127.0.0.1 too
        run(admin_conn.execute("DELETE FROM platform.rate_limits WHERE key = ANY($1::text[])", peer_keys))
    assert codes == [202] * 20 + [429], codes
    assert status == 201, out
    forged = run(admin_conn.fetch("""SELECT key FROM platform.rate_limits
                                     WHERE key LIKE 'register:ip:203.0.113.%' OR key LIKE 'complete:ip:198.51.100.%'"""))
    assert forged == []
    user_id = uuid.UUID(out["user_id"])
    sessions = run(admin_conn.fetch("SELECT host(ip) AS ip FROM identity.sessions WHERE user_id = $1", user_id))
    audits = run(admin_conn.fetch("SELECT host(ip) AS ip FROM audit.audit_logs WHERE actor_id = $1", user_id))
    assert [r["ip"] for r in sessions] == ["127.0.0.1"] and audits and {r["ip"] for r in audits} == {"127.0.0.1"}


def test_a_configured_trusted_proxy_supplies_the_client_address(app_ctx, admin_conn):
    """AIV_TRUSTED_PROXIES (here the create_app argument) is the explicit opt-in for a proxy that overwrites the header."""
    from aivision_backend.api.app import create_app
    from asgi_client import Client

    app = create_app(app_ctx["settings"], database=app_ctx["db"], mailer=app_ctx["mailer"], trusted_proxies="127.0.0.1")
    behind = fresh_ip()
    r = run(Client(app).post(REG, json=reg_body(new_email("proxied")), headers={"x-forwarded-for": f"{behind}, 127.0.0.1"}))
    assert r.status_code == 202
    rows = run(admin_conn.fetch("SELECT key FROM platform.rate_limits WHERE key = $1", f"register:ip:{behind}"))
    assert [x["key"] for x in rows] == [f"register:ip:{behind}"]
