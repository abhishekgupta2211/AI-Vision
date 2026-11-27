"""Registration, login, sessions, CSRF and step-up (TEN-02, SCY-01, SCY-02, SCY-06)."""
from __future__ import annotations

import secrets

from conftest import run
from helpers import PASSPHRASE, last_token, register_tenant


def test_register_complete_creates_tenant_and_signs_in(client, app_ctx):
    c, s = register_tenant(client, app_ctx["mailer"], company="Acme Security")
    assert s["tenant"]["name"] == "Acme Security" and s["tenant"]["ref"].startswith("T-")
    assert s["membership"]["role"] == "company_admin" and s["membership"]["scope_mode"] == "all"
    assert "edge.pair" in s["permissions"] and "site.create" in s["permissions"]
    company = run(c.get("/api/v1/company")).json()
    assert company["tenant"]["home_region"] == "in-mum" and company["company"]["name"] == "Acme Security"


def test_session_cookie_flags(client, app_ctx):
    c = client()
    email = f"flags-{secrets.token_hex(3)}@example.com"
    run(c.post("/api/v1/auth/register", json={"email": email, "company_name": "Flags", "country": "IN", "home_region": "in-mum"}))
    r = run(c.post("/api/v1/auth/register/complete", json={"token": last_token(app_ctx["mailer"], email), "password": PASSPHRASE, "display_name": "A"}))
    cookie = next(v for k, v in r.raw_headers if k.lower() == "set-cookie")
    assert cookie.startswith("__Host-aiv_sid=")
    low = cookie.lower()
    assert "secure" in low and "httponly" in low and "samesite=lax" in low and "path=/" in low and "domain" not in low


def test_register_answer_is_identical_for_existing_email(client, app_ctx):
    c, s = register_tenant(client, app_ctx["mailer"])
    anon = client()
    r1 = run(anon.post("/api/v1/auth/register", json={"email": s["email"], "company_name": "Again", "country": "IN", "home_region": "in-mum"}))
    r2 = run(anon.post("/api/v1/auth/register", json={"email": f"new-{secrets.token_hex(3)}@example.com", "company_name": "New",
                                                       "country": "IN", "home_region": "in-mum"}))
    assert r1.status_code == r2.status_code == 202 and r1.body == r2.body
    assert "already has an account" in app_ctx["mailer"].sent[-2]["body"]  # the owner is told, the requester learns nothing


def test_registration_link_works_once_and_rejects_bad_tokens(client, app_ctx):
    c = client()
    email = f"once-{secrets.token_hex(3)}@example.com"
    run(c.post("/api/v1/auth/register", json={"email": email, "company_name": "Once", "country": "IN", "home_region": "in-mum"}))
    token = last_token(app_ctx["mailer"], email)
    ok = run(c.post("/api/v1/auth/register/complete", json={"token": token, "password": PASSPHRASE, "display_name": "A"}))
    again = run(client().post("/api/v1/auth/register/complete", json={"token": token, "password": PASSPHRASE, "display_name": "A"}))
    bad = run(client().post("/api/v1/auth/register/complete", json={"token": "x" * 43, "password": PASSPHRASE, "display_name": "A"}))
    assert ok.status_code == 201 and again.status_code == 409 and again.json()["code"] == "already_used"
    assert bad.status_code == 400 and bad.json()["code"] == "token_invalid"


def test_weak_password_rejected_and_unknown_region_rejected(client, app_ctx):
    c = client()
    email = f"weak-{secrets.token_hex(3)}@example.com"
    run(c.post("/api/v1/auth/register", json={"email": email, "company_name": "W", "country": "IN", "home_region": "in-mum"}))
    r = run(c.post("/api/v1/auth/register/complete", json={"token": last_token(app_ctx["mailer"], email), "password": "short", "display_name": "A"}))
    assert r.status_code == 422 and r.json()["errors"][0]["field"] == "password"
    r = run(c.post("/api/v1/auth/register", json={"email": f"r-{secrets.token_hex(3)}@example.com", "company_name": "R", "country": "IN",
                                                  "home_region": "mars-1"}))
    assert r.status_code == 422 and r.json()["code"] == "invalid_reference"


def test_no_login_before_mailbox_proof(client, app_ctx):
    """D-223: registering does not create an account, so no password can authenticate before the link is used."""
    c = client()
    email = f"prehijack-{secrets.token_hex(3)}@example.com"
    run(c.post("/api/v1/auth/register", json={"email": email, "company_name": "P", "country": "IN", "home_region": "in-mum"}))
    r = run(c.post("/api/v1/auth/login", json={"email": email, "password": PASSPHRASE}))
    assert r.status_code == 401 and r.json()["code"] == "invalid_credentials"


def test_login_logout_and_uniform_failures(client, app_ctx):
    _, s = register_tenant(client, app_ctx["mailer"])
    c = client()
    wrong = run(c.post("/api/v1/auth/login", json={"email": s["email"], "password": "wrong password here"}))
    unknown = run(c.post("/api/v1/auth/login", json={"email": "nobody-x@example.com", "password": "wrong password here"}))
    assert wrong.status_code == unknown.status_code == 401 and wrong.body == unknown.body
    ok = run(c.post("/api/v1/auth/login", json={"email": s["email"].upper(), "password": PASSPHRASE}))
    assert ok.status_code == 200 and run(c.get("/api/v1/auth/session")).status_code == 200
    token = c.cookies["__Host-aiv_sid"]
    assert run(c.post("/api/v1/auth/logout")).status_code == 204
    replay = client()
    replay.cookies["__Host-aiv_sid"] = token
    r = run(replay.get("/api/v1/auth/session"))
    assert r.status_code == 401 and r.json()["code"] == "unauthenticated"


def test_csrf_guard(client, app_ctx):
    c, _ = register_tenant(client, app_ctx["mailer"])
    body = {"name": "CSRF", "country": "IN", "timezone": "Asia/Kolkata"}
    no_header = run(c.post("/api/v1/sites", json=body, headers={"x-aiv-request": None}))
    foreign = run(c.post("/api/v1/sites", json=body, headers={"origin": "https://evil.example"}))
    cross = run(c.post("/api/v1/sites", json=body, headers={"sec-fetch-site": "cross-site"}))
    assert [r.status_code for r in (no_header, foreign, cross)] == [403, 403, 403]
    assert {r.json()["code"] for r in (no_header, foreign, cross)} == {"csrf_failed"}
    ok = run(c.post("/api/v1/sites", json=body, headers={"origin": app_ctx["settings"].public_app_origin, "sec-fetch-site": "same-origin"}))
    assert ok.status_code == 201


def test_unauthenticated_requests_are_refused(client):
    anon = client()
    for path in ("/api/v1/auth/session", "/api/v1/sites", "/api/v1/edges", "/api/v1/cameras", "/api/v1/company"):
        r = run(anon.get(path))
        assert r.status_code == 401 and r.json()["code"] == "unauthenticated", path


def test_reauth(client, app_ctx, admin_conn):
    c, s = register_tenant(client, app_ctx["mailer"])
    run(admin_conn.execute("UPDATE identity.sessions SET reauth_at = now() - interval '1 hour' WHERE user_id = $1", s["user"]["id"]))
    site = run(c.post("/api/v1/sites", json={"name": "Reauth site", "country": "IN", "timezone": "UTC"})).json()
    r = run(c.delete(f"/api/v1/sites/{site['id']}"))
    assert r.status_code == 403 and r.json()["code"] == "reauth_required"
    bad = run(c.post("/api/v1/auth/reauth", json={"password": "not the password"}))
    assert bad.status_code == 401
    good = run(c.post("/api/v1/auth/reauth", json={"password": PASSPHRASE}))
    assert good.status_code == 200
    assert run(c.delete(f"/api/v1/sites/{site['id']}")).status_code == 204


def test_security_headers_and_request_id(client):
    r = run(client().get("/healthz", headers={"x-request-id": "abc-123"}))
    assert r.headers["x-request-id"] == "abc-123"
    assert r.headers["x-content-type-options"] == "nosniff" and r.headers["x-frame-options"] == "DENY"
    assert "strict-transport-security" in r.headers
    r = run(client().get("/healthz", headers={"x-request-id": "bad id <script>"}))
    assert r.headers["x-request-id"] != "bad id <script>"


def test_readiness_reports_schema(client):
    r = run(client().get("/readyz"))
    assert r.status_code == 200 and r.json()["ok"] is True and r.json()["schema"] == r.json()["expected_schema"]


def test_registration_is_rate_limited_per_ip(client):
    c = client(client_ip="10.250.250.250")
    codes = [run(c.post("/api/v1/auth/register", json={"email": f"rl-{i}-{secrets.token_hex(2)}@example.com", "company_name": "RL",
                                                       "country": "IN", "home_region": "in-mum"})).status_code for i in range(21)]
    assert codes[:20] == [202] * 20 and codes[20] == 429
