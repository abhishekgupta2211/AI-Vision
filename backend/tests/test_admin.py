"""Super Admin backend: auth (activate + TOTP login), platform overview/tenant reads under the D-035 column allowlist,
suspend/activate (D-044), and strict separation from tenants (ADM-01, TEN-04, SCY-06; SAAS-B3.1).

Everything runs against the shared session test database. The canary tenant is seeded directly as the superuser (the
"admin_sql" path) with recognisable camera/user/host strings, which must never appear in any /admin/v1 response.
"""
from __future__ import annotations

import secrets

import asyncpg
import pytest

from aivision_backend.core import security, totp
from aivision_backend.db import devdb
from conftest import run

PASSPHRASE = "correct horse battery staple 42"  # test-only; passes the policy

# Canary strings that the column allowlist must keep hidden.
CAM_NAME = "SECRET-CAM-GATE-7"
USER_EMAIL = "canary-user@hidden.example"
REC_HOST = "camhost-10-9-8-7.private"
EDGE_HOST = "edge-box-canary"
CANARY_IP = "10.9.8.7"
TENANT_NAME = "Canary Tenant Ltd"  # allowlisted: this one SHOULD appear
CANARIES = [CAM_NAME, USER_EMAIL, REC_HOST, EDGE_HOST, CANARY_IP]


# --------------------------------------------------------------------------------------------------- fixtures

@pytest.fixture(scope="module")
def admin_env(app_ctx):
    from aivision_backend.admin.app import AdminSettings, create_app
    from aivision_backend.core.db import Database

    settings = AdminSettings(env="test", db_platform_dsn=devdb.dsn("app_platform", app_ctx["db_name"]),
                             admin_origin="https://admin.localhost:8443")
    database = Database(settings.db_platform_dsn, max_size=4)
    run(database.open())
    app = create_app(settings, database=database)
    yield {"app": app, "db": database, "settings": settings}
    run(database.close())


def admin_client(admin_env, **kw):
    from asgi_client import Client

    kw.setdefault("default_headers", {"x-aiv-admin": "1"})
    return Client(admin_env["app"], **kw)


async def _superuser_conn(db_name: str) -> asyncpg.Connection:
    return await asyncpg.connect(host=devdb.HOST, port=devdb.PORT, user="aiv_admin",
                                 password=devdb.load_secrets()["aiv_admin"], database=db_name)


@pytest.fixture(scope="module")
def canary(app_ctx):
    """Seed one tenant with a company, a user (email), a site, an edge (host/IP), a recorder (host) and a camera (name)."""
    async def seed():
        conn = await _superuser_conn(app_ctx["db_name"])
        try:
            ref = "T-" + "".join(secrets.choice("0123456789ABCDEFGHJKMNPQRSTVWXYZ") for _ in range(10))
            tid = await conn.fetchval("INSERT INTO platform.tenants (ref, name, country, home_region) "
                                      "VALUES ($1, $2, 'IN', 'in-mum') RETURNING id", ref, TENANT_NAME)
            cid = await conn.fetchval("INSERT INTO app.companies (tenant_id, name, is_default) VALUES ($1, $2, true) RETURNING id",
                                      tid, TENANT_NAME)
            uid = await conn.fetchval("INSERT INTO identity.users (email, email_normalized, display_name) "
                                      "VALUES ($1, $1, 'Canary User') RETURNING id", USER_EMAIL)
            await conn.execute("INSERT INTO identity.memberships (tenant_id, user_id, role_key, scope_mode) "
                               "VALUES ($1, $2, 'company_admin', 'all')", tid, uid)
            sid = await conn.fetchval("INSERT INTO app.sites (tenant_id, company_id, name, country, timezone) "
                                      "VALUES ($1, $2, 'HQ', 'IN', 'Asia/Kolkata') RETURNING id", tid, cid)
            eid = await conn.fetchval("INSERT INTO app.edge_devices (tenant_id, site_id, name, secret_hash, hostname, last_ip, "
                                      "last_seen_at, status) VALUES ($1, $2, 'Edge A', $3, $4, $5, now(), 'active') RETURNING id",
                                      tid, sid, b"\x00" * 32, EDGE_HOST, CANARY_IP)
            rid = await conn.fetchval("INSERT INTO app.recorders (tenant_id, site_id, edge_device_id, name, device_uid, "
                                      "adapter_key, host, port) VALUES ($1, $2, $3, 'NVR', 'uid-canary', 'mock', $4, 554) RETURNING id",
                                      tid, sid, eid, REC_HOST)
            cam = await conn.fetchval("INSERT INTO app.camera_channels (tenant_id, site_id, recorder_id, channel_key, name, "
                                      "forwarding_enabled) VALUES ($1, $2, $3, '101', $4, true) RETURNING id", tid, sid, rid, CAM_NAME)
            return {"tenant_id": tid, "camera_id": cam, "ref": ref}
        finally:
            await conn.close()
    return run(seed())


def _bootstrap_admin(app_ctx, email: str) -> str:
    """Create an admin and its single-use activation token directly (as gen_admin / the platform owner would). Returns the raw token."""
    async def go():
        conn = await _superuser_conn(app_ctx["db_name"])
        try:
            token = security.new_token()
            await conn.fetchval("SELECT platform_adm.admin_bootstrap($1, $2, $3, $4, $5)", email, email, "Operator",
                                security.token_hash(token), 24 * 3600)
            return token
        finally:
            await conn.close()
    return run(go())


def _enrolled_admin(admin_env, app_ctx, email: str | None = None) -> tuple[object, bytes]:
    """A fully enrolled admin signed in on a fresh client. Returns (client, totp_secret_bytes)."""
    email = email or f"admin-{secrets.token_hex(4)}@ops.example"
    token = _bootstrap_admin(app_ctx, email)
    c = admin_client(admin_env)
    r = run(c.post("/admin/v1/auth/activate", json={"token": token, "password": PASSPHRASE, "display_name": "Operator"}))
    assert r.status_code == 201, r.text
    assert r.json()["stage"] == "enroll"
    enroll = run(c.post("/admin/v1/auth/totp/enroll")).json()
    secret = totp.b32decode(enroll["secret_base32"])
    r = run(c.post("/admin/v1/auth/totp/confirm", json={"code": totp.totp(secret)}))
    assert r.status_code == 200, r.text
    assert r.json()["stage"] == "full"
    c.email = email  # type: ignore[attr-defined]
    return c, secret


# --------------------------------------------------------------------------------------------------- auth

def test_activate_enroll_confirm_then_login_with_totp(admin_env, app_ctx):
    c, secret = _enrolled_admin(admin_env, app_ctx)
    s = run(c.get("/admin/v1/auth/session")).json()
    assert s["stage"] == "full" and s["totp_enabled"] is True and s["admin_user"]["email"] == c.email

    # a brand-new client: password alone is not enough, password + a correct TOTP code is.
    fresh = admin_client(admin_env)
    r = run(fresh.post("/admin/v1/auth/login", json={"email": c.email, "password": PASSPHRASE}))
    assert r.status_code == 401, r.text  # enrolled, but no code
    r = run(fresh.post("/admin/v1/auth/login", json={"email": c.email, "password": PASSPHRASE, "totp_code": "000000"}))
    assert r.status_code == 401  # wrong code
    r = run(fresh.post("/admin/v1/auth/login", json={"email": c.email, "password": PASSPHRASE, "totp_code": totp.totp(secret)}))
    assert r.status_code == 200 and r.json()["stage"] == "full", r.text
    assert run(fresh.get("/admin/v1/auth/session")).json()["stage"] == "full"


def test_wrong_password_is_rejected(admin_env, app_ctx):
    c, secret = _enrolled_admin(admin_env, app_ctx)
    bad = admin_client(admin_env)
    r = run(bad.post("/admin/v1/auth/login", json={"email": c.email, "password": "nope nope nope 1", "totp_code": totp.totp(secret)}))
    assert r.status_code == 401


def test_session_required_and_reauth(admin_env, app_ctx):
    anon = admin_client(admin_env)
    assert run(anon.get("/admin/v1/auth/session")).status_code == 401
    assert run(anon.get("/admin/v1/overview")).status_code == 401
    c, _ = _enrolled_admin(admin_env, app_ctx)
    r = run(c.post("/admin/v1/auth/reauth", json={"password": PASSPHRASE}))
    assert r.status_code == 200 and r.json()["reauth_at"], r.text


# --------------------------------------------------------------------------------------------------- overview

def test_overview_returns_numeric_totals(admin_env, app_ctx, canary):
    c, _ = _enrolled_admin(admin_env, app_ctx)
    o = run(c.get("/admin/v1/overview")).json()
    assert o["tenants"]["total"] >= 1 and isinstance(o["tenants"]["total"], int)
    for key in ("active", "suspended", "closing_closed"):
        assert isinstance(o["tenants"][key], int)
    assert o["cameras"] >= 1 and o["sites"] >= 1 and o["edges"]["total"] >= 1 and o["users"] >= 1
    assert isinstance(o["edges"]["online"], int) and isinstance(o["events_24h"], int) and isinstance(o["snapshots"], int)
    # not one canary string is in the numbers-only overview
    text = run(c.get("/admin/v1/overview")).text
    for canary_str in CANARIES:
        assert canary_str not in text


# --------------------------------------------------------------------------------------------------- allowlist

def test_tenant_list_and_detail_are_allowlisted(admin_env, app_ctx, canary):
    c, _ = _enrolled_admin(admin_env, app_ctx)
    listing = run(c.get("/admin/v1/tenants"))
    assert listing.status_code == 200
    mine = [t for t in listing.json()["items"] if t["id"] == str(canary["tenant_id"])]
    assert len(mine) == 1
    item = mine[0]
    # the allowlist: tenant name and ref ARE present; counts are numbers
    assert item["name"] == TENANT_NAME and item["ref"] == canary["ref"]
    assert item["counts"]["cameras"] == 1 and item["counts"]["users"] == 1 and item["counts"]["edges"] == 1
    # no camera name, user email, recorder/edge host or IP anywhere in the list response
    for canary_str in CANARIES:
        assert canary_str not in listing.text, canary_str

    detail = run(c.get(f"/admin/v1/tenants/{canary['tenant_id']}"))
    assert detail.status_code == 200
    d = detail.json()
    assert d["name"] == TENANT_NAME and d["status"] == "active" and "event_count_24h" in d
    for canary_str in CANARIES:
        assert canary_str not in detail.text, canary_str
    # a missing tenant is 404
    import uuid
    assert run(c.get(f"/admin/v1/tenants/{uuid.uuid4()}")).status_code == 404


# --------------------------------------------------------------------------------------------------- suspend / activate

def test_suspend_then_activate_changes_tenant_and_bumps_publish_epoch(admin_env, app_ctx, canary, admin_conn):
    c, _ = _enrolled_admin(admin_env, app_ctx)
    tid, cam = canary["tenant_id"], canary["camera_id"]

    async def epoch():
        return await admin_conn.fetchval("SELECT publish_epoch FROM app.camera_channels WHERE id = $1", cam)

    async def tenant_row():
        return await admin_conn.fetchrow("SELECT status, service_profile FROM platform.tenants WHERE id = $1", tid)

    before_epoch = run(epoch())
    before = run(tenant_row())
    assert before["status"] == "active" and before["service_profile"] == "full"

    r = run(c.post(f"/admin/v1/tenants/{tid}/suspend", json={"reason": "security review", "mode": "read_only"}))
    assert r.status_code == 200, r.text
    assert r.json() == {"status": "suspended", "service_profile": "read_only"}
    mid = run(tenant_row())
    assert mid["status"] == "suspended" and mid["service_profile"] == "read_only"
    after_suspend_epoch = run(epoch())
    assert after_suspend_epoch > before_epoch  # the status trigger tore down viewers (0010)

    r = run(c.post(f"/admin/v1/tenants/{tid}/activate", json={"reason": "cleared"}))
    assert r.status_code == 200, r.text
    assert r.json() == {"status": "active", "service_profile": "full"}
    after = run(tenant_row())
    assert after["status"] == "active" and after["service_profile"] == "full"
    assert run(epoch()) > after_suspend_epoch

    # it is audited in the platform chain (no tenant audit chain touched)
    n = run(admin_conn.fetchval("SELECT count(*) FROM platform.admin_audit WHERE target_tenant_id = $1", tid))
    assert n >= 2


def test_suspend_needs_reauth(admin_env, app_ctx, canary):
    """A session whose re-auth has gone stale cannot suspend (D-044 step-up)."""
    c, secret = _enrolled_admin(admin_env, app_ctx)
    # expire the re-auth marker directly, then the guarded call must demand re-auth
    async def stale():
        conn = await _superuser_conn(app_ctx["db_name"])
        try:
            await conn.execute("UPDATE platform.admin_sessions SET reauth_at = now() - interval '1 hour' "
                               "WHERE admin_user_id = (SELECT id FROM platform.admin_users WHERE email_normalized = $1)", c.email)
        finally:
            await conn.close()
    run(stale())
    r = run(c.post(f"/admin/v1/tenants/{canary['tenant_id']}/suspend", json={"reason": "x", "mode": "blocked"}))
    assert r.status_code == 403 and r.json()["code"] == "reauth_required", r.text


# --------------------------------------------------------------------------------------------------- strict separation

def test_tenant_cookie_cannot_call_admin_and_admin_cookie_cannot_call_api(admin_env, app_ctx):
    from asgi_client import Client
    from helpers import register_tenant

    def make(**kw):
        return Client(app_ctx["app"], **kw)

    tenant_client, _ = register_tenant(make, app_ctx["mailer"], company="Sep Co",
                                       email=f"sep-{secrets.token_hex(3)}@example.com")
    tenant_sid = tenant_client.cookies["__Host-aiv_sid"]
    admin, _ = _enrolled_admin(admin_env, app_ctx)
    admin_tok = admin.cookies["__Host-aiv_adm"]

    # the real tenant session token, offered to the admin app under its own cookie name, is not a valid admin session
    cross_admin = admin_client(admin_env, cookies={"__Host-aiv_adm": tenant_sid})
    assert run(cross_admin.get("/admin/v1/overview")).status_code == 401
    assert run(cross_admin.get("/admin/v1/auth/session")).status_code == 401

    # the real admin session token, offered to the tenant API, is not a valid tenant session
    cross_api = make(cookies={"__Host-aiv_sid": admin_tok})
    assert run(cross_api.get("/api/v1/auth/session")).status_code == 401

    # and each app simply ignores the other's cookie name
    assert run(admin_client(admin_env, cookies={"__Host-aiv_sid": tenant_sid}).get("/admin/v1/overview")).status_code == 401


def test_app_platform_cannot_read_tenant_tables_directly_only_via_definer(app_ctx, canary):
    """app_platform has no table grants: a direct SELECT is denied; the same data is reachable only through the definers."""
    async def check():
        conn = await asyncpg.connect(devdb.dsn("app_platform", app_ctx["db_name"]))
        try:
            for table in ("platform.tenants", "app.camera_channels", "app.edge_devices", "identity.users", "app.events"):
                with pytest.raises(asyncpg.InsufficientPrivilegeError):
                    await conn.fetch(f"SELECT * FROM {table} LIMIT 1")
            # overview and the tenant list work only through the definer surface
            o = await conn.fetchrow("SELECT * FROM platform_adm.admin_overview()")
            assert o["r_tenants_total"] >= 1
            rows = await conn.fetch("SELECT * FROM platform_adm.admin_tenant_list()")
            assert any(r["r_id"] == canary["tenant_id"] for r in rows)
        finally:
            await conn.close()
    run(check())


def test_app_platform_cannot_call_tenant_authn_definers(app_ctx):
    """The admin role may call only platform_adm.*, never the tenant authn.* definer functions."""
    async def check():
        conn = await asyncpg.connect(devdb.dsn("app_platform", app_ctx["db_name"]))
        try:
            with pytest.raises(asyncpg.InsufficientPrivilegeError):
                await conn.fetch("SELECT * FROM authn.session_resolve($1, 3600)", b"\x00" * 32)
        finally:
            await conn.close()
    run(check())
