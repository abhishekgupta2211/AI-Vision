"""Sites, edge pairing, device tokens, revocation, recorder inventory and the audit chain (AC-04, AC-19 notice part, TEN-05)."""
from __future__ import annotations

import uuid

from aivision_backend.core import security
from conftest import run
from helpers import create_site, register_tenant

NO_CSRF = {"x-aiv-request": None}


def _start(edge, code, secret):
    return run(edge.post("/edge/v1/pairing/start", headers=NO_CSRF, json={
        "code": code, "device_name": "Shop PC", "hostname": "SHOP-PC", "version": "0.1.0",
        "device_secret_sha256": security.token_hash(secret).hex()}))


def test_site_crud_validation_and_conflicts(client, app_ctx):
    c, _ = register_tenant(client, app_ctx["mailer"])
    s = create_site(c, "Main Gate", "Asia/Kolkata")
    assert run(c.get("/api/v1/sites")).json()["items"][0]["name"] == "Main Gate"
    dup = run(c.post("/api/v1/sites", json={"name": "main gate", "country": "IN", "timezone": "UTC"}))
    assert dup.status_code == 409 and dup.json()["code"] == "conflict"
    badtz = run(c.post("/api/v1/sites", json={"name": "Bad TZ", "country": "IN", "timezone": "Mars/Base"}))
    assert badtz.status_code == 422 and badtz.json()["errors"][0]["field"] == "timezone"
    badc = run(c.post("/api/v1/sites", json={"name": "Bad C", "country": "india", "timezone": "UTC"}))
    assert badc.status_code == 422
    up = run(c.patch(f"/api/v1/sites/{s['id']}", json={"name": "Main Gate 2", "address": "Plot 7"}))
    assert up.status_code == 200 and up.json()["name"] == "Main Gate 2" and up.json()["address"] == "Plot 7"
    assert run(c.delete(f"/api/v1/sites/{s['id']}")).status_code == 204
    assert run(c.get(f"/api/v1/sites/{s['id']}")).status_code == 404
    again = create_site(c, "Main Gate 2")  # the name is free again after deletion
    assert again["id"] != s["id"]


def test_full_pairing_flow_inventory_forwarding_and_revocation(client, app_ctx):
    c, sess = register_tenant(client, app_ctx["mailer"])
    site = create_site(c, "Store 1")
    code = run(c.post(f"/api/v1/sites/{site['id']}/edge-pairing-codes"))
    assert code.status_code == 201 and code.headers["cache-control"] == "no-store"
    code = code.json()
    edge = client()
    secret = security.new_token()

    # wrong code -> invalid; right code -> claimed with a 6-digit match code shown on the edge
    assert _start(edge, "ZZZZ-ZZZZ", secret).json()["code"] == "pairing_code_invalid"
    st = _start(edge, code["code"].lower(), secret)
    assert st.status_code == 200, st.text
    st = st.json()
    assert len(st["match_code"]) == 6
    # the same code cannot be claimed twice
    assert _start(client(), code["code"], security.new_token()).status_code == 400

    pend = run(c.get("/api/v1/edge-pairings")).json()["items"]
    assert pend[0]["status"] == "claimed" and pend[0]["device_name"] == "Shop PC"
    poll = run(edge.post("/edge/v1/pairing/poll", json={"pairing_id": st["pairing_id"], "device_secret": secret})).json()
    assert poll["status"] == "claimed" and poll["device_id"] is None
    wrong = "000000" if st["match_code"] != "000000" else "111111"
    r = run(c.post(f"/api/v1/edge-pairings/{st['pairing_id']}/confirm", json={"match_code": wrong}))
    assert r.status_code == 422 and r.json()["code"] == "match_code_mismatch"
    ok = run(c.post(f"/api/v1/edge-pairings/{st['pairing_id']}/confirm", json={"match_code": st["match_code"], "name": "Store PC"}))
    assert ok.status_code == 201, ok.text
    dev = ok.json()
    assert dev["name"] == "Store PC" and dev["site_id"] == site["id"] and dev["status"] == "active"
    poll = run(edge.post("/edge/v1/pairing/poll", json={"pairing_id": st["pairing_id"], "device_secret": secret})).json()
    assert poll["status"] == "confirmed" and poll["device_id"] == dev["id"]
    # a wrong secret learns nothing
    assert run(edge.post("/edge/v1/pairing/poll", json={"pairing_id": st["pairing_id"], "device_secret": security.new_token()})).status_code == 404

    tok = run(edge.post("/edge/v1/oauth/token", json={"device_id": dev["id"], "device_secret": secret}))
    assert tok.status_code == 200 and tok.json()["expires_in"] == 600
    h = {"authorization": f"Bearer {tok.json()['access_token']}"}
    assert run(edge.post("/edge/v1/oauth/token", json={"device_id": dev["id"], "device_secret": security.new_token()})).status_code == 401
    assert run(edge.post("/edge/v1/heartbeat", headers=h, json={"version": "0.1.0", "reported": {"cpu": 3}})).status_code == 200
    assert run(c.get(f"/api/v1/edges/{dev['id']}")).json()["connection"] == "online"

    rec = run(edge.post("/edge/v1/recorders", headers=h, json={"device_uid": "uuid:mock-nvr-1", "name": "Mock NVR", "adapter_key": "mock",
                                                                "vendor": "Sim", "model": "NVR-16", "host": "127.0.0.77", "port": 10554}))
    assert rec.status_code == 200 and rec.json()["created"] is True
    rec_again = run(edge.post("/edge/v1/recorders", headers=h, json={"device_uid": "uuid:mock-nvr-1", "name": "Mock NVR", "adapter_key": "mock",
                                                                      "host": "127.0.0.77", "port": 10554})).json()
    assert rec_again["id"] == rec.json()["id"] and rec_again["created"] is False
    chans = run(edge.post(f"/edge/v1/recorders/{rec_again['id']}/channels", headers=h, json={"channels": [
        {"channel_key": "101", "name": "Gate", "codec": "H264", "width": 640, "height": 360, "fps": 10, "source_path": "cam1"},
        {"channel_key": "201", "name": "Counter", "codec": "H264", "width": 640, "height": 360, "fps": 10, "source_path": "cam2"}]}))
    assert chans.status_code == 200 and len(chans.json()["ids"]) == 2
    cams = run(c.get("/api/v1/cameras")).json()["items"]
    assert {x["name"] for x in cams} == {"Gate", "Counter"} and all(not x["forwarding_enabled"] for x in cams)
    gate = next(x for x in cams if x["name"] == "Gate")
    up = run(c.patch(f"/api/v1/cameras/{gate['id']}", json={"forwarding_enabled": True, "name": "Main gate"}))
    assert up.status_code == 200 and up.json()["forwarding_enabled"] is True and up.json()["name"] == "Main gate"
    desired = run(edge.get("/edge/v1/desired", headers=h)).json()
    flags = {ch["channel_key"]: ch["forwarding_enabled"] for ch in desired["recorders"][0]["channels"]}
    assert flags == {"101": True, "201": False}

    # the site cannot be deleted while it has an edge and recorder
    busy = run(c.delete(f"/api/v1/sites/{site['id']}"))
    assert busy.status_code == 409 and busy.json()["code"] == "site_not_empty"

    # revocation takes effect on the very next device call, even with an unexpired token
    rv = run(c.post(f"/api/v1/edges/{dev['id']}/revoke"))
    assert rv.status_code == 200 and rv.json()["status"] == "revoked" and rv.json()["connection"] == "revoked"
    after = run(edge.get("/edge/v1/desired", headers=h))
    assert after.status_code == 401 and after.json()["code"] == "device_revoked"
    assert run(edge.post("/edge/v1/oauth/token", json={"device_id": dev["id"], "device_secret": secret})).json()["code"] == "device_revoked"
    assert run(c.get(f"/api/v1/recorders/{rec_again['id']}")).json()["edge_device_id"] is None

    # every step above left a verifiable audit trail
    actions = []

    async def audit_rows():
        async with app_ctx["db"].tx(uuid.UUID(str(sess["tenant"]["id"]))) as conn:
            rows = await conn.fetch("SELECT action FROM audit.audit_logs ORDER BY seq")
            ok = await conn.fetchrow("SELECT * FROM audit.verify($1)", uuid.UUID(str(sess["tenant"]["id"])))
            return [r["action"] for r in rows], ok
    actions, verdict = run(audit_rows())
    for a in ("tenant.registered", "site.created", "edge.pairing_code_created", "edge.pairing_confirm_failed", "edge.paired",
              "recorder.registered", "camera.updated", "edge.revoked"):
        assert a in actions, a
    assert verdict["r_ok"] is True and verdict["r_checked"] == len(actions)


def test_three_wrong_match_codes_reject_the_pairing(client, app_ctx):
    c, _ = register_tenant(client, app_ctx["mailer"])
    site = create_site(c)
    code = run(c.post(f"/api/v1/sites/{site['id']}/edge-pairing-codes")).json()
    secret = security.new_token()
    st = _start(client(), code["code"], secret).json()
    wrong = "123456" if st["match_code"] != "123456" else "654321"
    codes = [run(c.post(f"/api/v1/edge-pairings/{st['pairing_id']}/confirm", json={"match_code": wrong})).json()["code"] for _ in range(3)]
    assert codes == ["match_code_mismatch", "match_code_mismatch", "pairing_rejected"]
    late = run(c.post(f"/api/v1/edge-pairings/{st['pairing_id']}/confirm", json={"match_code": st["match_code"]}))
    assert late.status_code == 409


def test_expired_and_cancelled_codes_cannot_be_used(client, app_ctx, admin_conn):
    c, _ = register_tenant(client, app_ctx["mailer"])
    site = create_site(c)
    expired = run(c.post(f"/api/v1/sites/{site['id']}/edge-pairing-codes")).json()
    run(admin_conn.execute("UPDATE app.edge_pairing_tokens SET expires_at = now() - interval '1 minute' WHERE id = $1",
                           uuid.UUID(str(expired["pairing_id"]))))
    assert _start(client(), expired["code"], security.new_token()).json()["code"] == "pairing_code_invalid"
    cancelled = run(c.post(f"/api/v1/sites/{site['id']}/edge-pairing-codes")).json()
    assert run(c.post(f"/api/v1/edge-pairings/{cancelled['pairing_id']}/cancel")).status_code == 204
    assert _start(client(), cancelled["code"], security.new_token()).json()["code"] == "pairing_code_invalid"


def test_audit_chain_detects_tampering(client, app_ctx, admin_conn):
    c, sess = register_tenant(client, app_ctx["mailer"])
    create_site(c, "Tamper")
    tid = uuid.UUID(str(sess["tenant"]["id"]))
    run(admin_conn.execute("UPDATE audit.audit_logs SET details = '{\"name\": \"forged\"}' WHERE tenant_id = $1 AND action = 'site.created'", tid))

    async def verify():
        async with app_ctx["db"].tx(tid) as conn:
            return await conn.fetchrow("SELECT * FROM audit.verify($1)", tid)
    v = run(verify())
    assert v["r_ok"] is False and v["r_first_bad"] == 2


def test_device_token_type_and_audience_are_enforced(client, app_ctx):
    from aivision_backend.api.deps import device_token
    edge = client()
    key = app_ctx["settings"].keys["device_token"]
    tok, _ = device_token(uuid.uuid4(), uuid.uuid4(), key)
    r = run(edge.get("/edge/v1/desired", headers={"authorization": f"Bearer {tok}"}))
    assert r.status_code == 401  # well-signed but unknown device
    forged = security.sign({"sub": str(uuid.uuid4()), "aud": "edge", "exp": 9e9}, app_ctx["settings"].keys["media_ticket"], typ="dt+jwt")
    assert run(edge.get("/edge/v1/desired", headers={"authorization": f"Bearer {forged}"})).status_code == 401
    assert run(edge.get("/edge/v1/desired")).status_code == 401
