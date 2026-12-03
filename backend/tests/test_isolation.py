"""Tenant isolation (ISO-01, ISO-02, ISO-06, T-SEC-05/06): every route, every path id, the database floor and scope."""
from __future__ import annotations

import re
import uuid

import pytest

from aivision_backend.core import security
from conftest import run
from helpers import PASSPHRASE, create_site, register_tenant

ID_PARAM = re.compile(r"\{([a-z_]+_id)\}")


def _pair_edge(owner, edge_client, site_id):
    code = run(owner.post(f"/api/v1/sites/{site_id}/edge-pairing-codes")).json()
    secret = security.new_token()
    start = run(edge_client.post("/edge/v1/pairing/start", json={"code": code["code"], "device_name": "Edge A", "hostname": "pc",
                                                                  "version": "0.1", "device_secret_sha256": security.token_hash(secret).hex()},
                                 headers={"x-aiv-request": None})).json()
    dev = run(owner.post(f"/api/v1/edge-pairings/{start['pairing_id']}/confirm", json={"match_code": start["match_code"]})).json()
    tok = run(edge_client.post("/edge/v1/oauth/token", json={"device_id": dev["id"], "device_secret": secret})).json()["access_token"]
    h = {"authorization": f"Bearer {tok}"}
    rec = run(edge_client.post("/edge/v1/recorders", headers=h, json={"device_uid": "mock-1", "name": "NVR", "adapter_key": "mock",
                                                                       "host": "127.0.0.77", "port": 10554})).json()
    cams = run(edge_client.post(f"/edge/v1/recorders/{rec['id']}/channels", headers=h,
                                json={"channels": [{"channel_key": "101", "name": "Gate"}]})).json()
    return {"edge_id": dev["id"], "recorder_id": rec["id"], "camera_id": cams["ids"][0], "pairing_id": start["pairing_id"], "token": tok}


def _seed_event(app_ctx, session, site_id, camera_id):
    """An event of tenant A (test setup as superuser; app_api may not write events, only the worker role may)."""
    import asyncpg

    from aivision_backend.db import devdb

    async def go():
        conn = await asyncpg.connect(host=devdb.HOST, port=devdb.PORT, user="aiv_admin", password=devdb.load_secrets()["aiv_admin"],
                                     database=app_ctx["db_name"])
        try:
            return await conn.fetchval("""INSERT INTO app.events (tenant_id, site_id, camera_id, type, occurred_at, model_sha256, config_version, source_key)
                                          VALUES ($1, $2, $3, 'person_detected', now(), $4, 1, $5) RETURNING id""",
                                       uuid.UUID(str(session["tenant"]["id"])), uuid.UUID(str(site_id)), uuid.UUID(str(camera_id)), "a" * 64,
                                       f"seed-{uuid.uuid4().hex}")
        finally:
            await conn.close()
    return str(run(go()))


@pytest.fixture(scope="module")
def two_tenants(app_ctx):
    from asgi_client import Client

    def make(**kw):
        return Client(app_ctx["app"], **kw)
    a, sa = register_tenant(make, app_ctx["mailer"], company="Tenant A")
    b, sb = register_tenant(make, app_ctx["mailer"], company="Tenant B")
    site_a = create_site(a, "A HQ")
    create_site(b, "B HQ")
    objs = _pair_edge(a, make(), site_a["id"])
    pending = run(a.post(f"/api/v1/sites/{site_a['id']}/edge-pairing-codes")).json()
    assert run(a.patch(f"/api/v1/cameras/{objs['camera_id']}", json={"forwarding_enabled": True})).status_code == 200
    viewer = run(a.post(f"/api/v1/cameras/{objs['camera_id']}/viewer-sessions")).json()
    event_id = _seed_event(app_ctx, sa, site_a["id"], objs["camera_id"])
    invitation_id = run(a.post("/api/v1/invitations", json={"email": "iso-invite@example.com", "role_key": "viewer", "scope_mode": "all"})).json()["invitation_id"]
    return {"a": a, "b": b, "sa": sa, "sb": sb, "make": make,
            "ids": {"site_id": site_a["id"], "edge_id": objs["edge_id"], "recorder_id": objs["recorder_id"],
                    "camera_id": objs["camera_id"], "pairing_id": pending["pairing_id"],
                    "viewer_session_id": viewer["viewer_session_id"], "event_id": event_id,
                    "membership_id": sa["membership"]["id"], "invitation_id": invitation_id}, "token": objs["token"]}


def _api_routes(app):
    """Every operation the app serves, from its OpenAPI schema (independent of FastAPI's internal router layout)."""
    app.openapi_schema = None
    out = []
    for path, ops in app.openapi()["paths"].items():
        if not path.startswith("/api/v1/"):
            continue
        for method in ops:
            if method.upper() in ("GET", "POST", "PUT", "PATCH", "DELETE"):
                out.append((method.upper(), path))
    return out


def test_every_id_route_hides_foreign_objects_exactly_like_missing_ones(app_ctx, two_tenants):
    """Auto-enumerated: a new route with a path id is covered without editing this test."""
    b, ids = two_tenants["b"], two_tenants["ids"]
    routes = [(m, p) for m, p in _api_routes(app_ctx["app"]) if ID_PARAM.search(p)]
    assert len(routes) >= 12
    bodies = {"PATCH": {"name": "hijack"}, "POST": {"match_code": "000000"}, "PUT": {"enabled": False, "module_key": "person_detection"}}
    checked = 0
    for method, path in routes:
        params = ID_PARAM.findall(path)
        assert all(p in ids for p in params), f"add an object for {path} to the fixture"
        foreign = path
        missing = path
        for p in params:
            foreign = foreign.replace("{" + p + "}", str(ids[p]))
            missing = missing.replace("{" + p + "}", str(uuid.uuid4()))
        body = bodies.get(method)
        rf = run(b.request(method, foreign, json=body))
        rm = run(b.request(method, missing, json=body))
        assert rf.status_code == 404, (method, path, rf.status_code, rf.text)
        assert rf.body == rm.body, (method, path)
        checked += 1
    assert checked == len(routes)


def test_lists_never_show_other_tenants(two_tenants):
    b, ids = two_tenants["b"], two_tenants["ids"]
    for path, key in (("/api/v1/sites", "site_id"), ("/api/v1/edges", "edge_id"), ("/api/v1/recorders", "recorder_id"),
                      ("/api/v1/cameras", "camera_id"), ("/api/v1/edge-pairings", "pairing_id")):
        r = run(b.get(path))
        assert r.status_code == 200
        assert str(ids[key]) not in r.text, path


def test_foreign_object_unchanged_after_attacks(two_tenants):
    a, ids = two_tenants["a"], two_tenants["ids"]
    assert run(a.get(f"/api/v1/sites/{ids['site_id']}")).json()["name"] == "A HQ"
    assert run(a.get(f"/api/v1/edges/{ids['edge_id']}")).json()["status"] == "active"
    assert run(a.get(f"/api/v1/cameras/{ids['camera_id']}")).json()["name"] == "Gate"


def test_database_floor_without_and_with_wrong_tenant(app_ctx, two_tenants):
    tables = ["app.sites", "app.edge_devices", "app.recorders", "app.camera_channels", "app.companies", "platform.tenants",
              "identity.memberships", "identity.membership_sites", "audit.audit_logs"]

    async def check():
        async with app_ctx["db"].tx() as conn:  # no tenant context
            for t in tables:
                cols = "id" if t not in ("identity.membership_sites", "audit.audit_logs") else "tenant_id"
                assert await conn.fetchval(f"SELECT count({cols}) FROM {t}") == 0, t
            assert await conn.fetchval("SELECT count(id) FROM identity.users") == 0
        async with app_ctx["db"].tx(uuid.UUID(str(two_tenants["sb"]["tenant"]["id"]))) as conn:
            for key, t in (("site_id", "app.sites"), ("edge_id", "app.edge_devices"), ("camera_id", "app.camera_channels")):
                assert await conn.fetchval(f"SELECT count(*) FROM {t} WHERE id = $1", uuid.UUID(str(two_tenants["ids"][key]))) == 0
            users = await conn.fetch("SELECT email FROM identity.users")
            assert [u["email"] for u in users] == [two_tenants["sb"]["email"]]
    run(check())


def test_rls_blocks_cross_tenant_writes_at_the_database(app_ctx, two_tenants):
    import asyncpg

    tb = uuid.UUID(str(two_tenants["sb"]["tenant"]["id"]))

    async def check():
        async with app_ctx["db"].tx(tb) as conn:
            with pytest.raises(asyncpg.InsufficientPrivilegeError):  # WITH CHECK: cannot insert a row for tenant A
                await conn.execute("""INSERT INTO app.sites (tenant_id, company_id, name, country, timezone)
                                      SELECT $1, uuidv7(), 'x', 'IN', 'UTC'""", uuid.UUID(str(two_tenants["sa"]["tenant"]["id"])))
        async with app_ctx["db"].tx(tb) as conn:
            n = await conn.execute("UPDATE app.sites SET name = 'pwned' WHERE id = $1", uuid.UUID(str(two_tenants["ids"]["site_id"])))
            assert n == "UPDATE 0"
    run(check())


def test_device_token_of_tenant_a_cannot_touch_tenant_b(app_ctx, two_tenants):
    make = two_tenants["make"]
    b = two_tenants["b"]
    site_b = run(b.get("/api/v1/sites")).json()["items"][0]["id"]
    edge = make()
    h = {"authorization": f"Bearer {two_tenants['token']}"}
    recs = run(edge.get("/edge/v1/desired", headers=h)).json()
    assert recs["site_id"] == two_tenants["ids"]["site_id"] and recs["site_id"] != site_b
    # a recorder id of another tenant is not found through the device either
    other = run(edge.post(f"/edge/v1/recorders/{uuid.uuid4()}/channels", headers=h, json={"channels": []}))
    assert other.status_code == 404


def test_site_scope_mode_limits_a_member_to_their_sites(app_ctx, two_tenants, admin_conn):
    """A site manager scoped to one site sees and changes only that site (AccessScope, ISO-06)."""
    a, make = two_tenants["a"], two_tenants["make"]
    tenant = uuid.UUID(str(two_tenants["sa"]["tenant"]["id"]))
    second = create_site(a, "A Warehouse")
    email = "scoped-manager@example.com"

    async def setup():
        uid = await admin_conn.fetchval("""INSERT INTO identity.users (email, email_normalized, display_name) VALUES ($1, $1, 'Scoped')
                                           ON CONFLICT (email_normalized) DO UPDATE SET display_name = 'Scoped' RETURNING id""", email)
        await admin_conn.execute("""INSERT INTO identity.user_credentials (user_id, password_hash) VALUES ($1, $2)
                                    ON CONFLICT (user_id) DO UPDATE SET password_hash = EXCLUDED.password_hash""", uid, security.hash_password(PASSPHRASE))
        mid = await admin_conn.fetchval("""INSERT INTO identity.memberships (tenant_id, user_id, role_key, scope_mode)
                                           VALUES ($1, $2, 'site_manager', 'sites') RETURNING id""", tenant, uid)
        await admin_conn.execute("INSERT INTO identity.membership_sites (tenant_id, membership_id, site_id) VALUES ($1, $2, $3)",
                                 tenant, mid, uuid.UUID(second["id"]))
    run(setup())
    m = make()
    assert run(m.post("/api/v1/auth/login", json={"email": email, "password": PASSPHRASE})).status_code == 200
    s = run(m.get("/api/v1/auth/session")).json()
    assert s["membership"]["scope_mode"] == "sites" and s["membership"]["site_ids"] == [second["id"]]
    names = [x["name"] for x in run(m.get("/api/v1/sites")).json()["items"]]
    assert names == ["A Warehouse"]
    hidden = run(m.get(f"/api/v1/sites/{two_tenants['ids']['site_id']}"))
    assert hidden.status_code == 404
    assert run(m.get(f"/api/v1/cameras/{two_tenants['ids']['camera_id']}")).status_code == 404
    assert run(m.get("/api/v1/edges")).json()["items"] == []
    # site_manager cannot create sites (tenant-level permission)
    r = run(m.post("/api/v1/sites", json={"name": "Nope", "country": "IN", "timezone": "UTC"}))
    assert r.status_code == 403 and r.json()["code"] == "forbidden"


def test_cameras_scope_without_grants_sees_nothing(app_ctx, two_tenants, admin_conn):
    """AUTHZ-4: scope_mode 'cameras' has no grant table yet. authn.session_resolve returned NULL for it and the API read
    NULL as 'every site of the tenant', so such a member saw everything. It must fail closed: no site, no camera, no
    event, no live view (both the definer function and the API guard are checked)."""
    import secrets

    from aivision_backend.api.deps import scope_sites

    make = two_tenants["make"]
    tenant = uuid.UUID(str(two_tenants["sa"]["tenant"]["id"]))
    email = f"cams-{secrets.token_hex(3)}@example.com"

    async def setup():
        uid = await admin_conn.fetchval("INSERT INTO identity.users (email, email_normalized, display_name) VALUES ($1, $1, 'Cams') RETURNING id", email)
        await admin_conn.execute("INSERT INTO identity.user_credentials (user_id, password_hash) VALUES ($1, $2)", uid, security.hash_password(PASSPHRASE))
        await admin_conn.execute("""INSERT INTO identity.memberships (tenant_id, user_id, role_key, scope_mode)
                                    VALUES ($1, $2, 'security_operator', 'cameras')""", tenant, uid)
    run(setup())
    m = make(client_ip=f"10.77.{secrets.randbelow(250)}.{1 + secrets.randbelow(250)}")
    assert run(m.post("/api/v1/auth/login", json={"email": email, "password": PASSPHRASE})).status_code == 200
    s = run(m.get("/api/v1/auth/session")).json()
    assert s["membership"]["scope_mode"] == "cameras" and s["membership"]["site_ids"] == []
    ids = two_tenants["ids"]
    for path in ("/api/v1/sites", "/api/v1/cameras", "/api/v1/events", "/api/v1/edges", "/api/v1/recorders"):
        r = run(m.get(path))
        assert r.status_code == 200 and r.json()["items"] == [], path
    assert run(m.get(f"/api/v1/cameras/{ids['camera_id']}")).status_code == 404
    assert run(m.get(f"/api/v1/events/{ids['event_id']}")).status_code == 404
    assert run(m.post(f"/api/v1/cameras/{ids['camera_id']}/viewer-sessions")).status_code == 404

    # the database layer on its own also answers an empty scope (not NULL = every site) for 'cameras'
    row = run(admin_conn.fetchrow("SELECT r_scope_mode, r_site_ids FROM authn.session_resolve($1, 3600)",
                                  security.token_hash(m.cookies["__Host-aiv_sid"])))
    assert row["r_scope_mode"] == "cameras" and row["r_site_ids"] == []
    assert scope_sites("all", None) is None and scope_sites("sites", None) == () and scope_sites("cameras", None) == ()
    assert scope_sites("future-mode", None) == ()
