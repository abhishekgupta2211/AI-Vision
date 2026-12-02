"""Regression tests for the round-2 live and edge-plane security items (security review 2026-11-27, verifier round 1).

AUTHZ-3 residual  viewer-session renew and close are bound to the login session that opened the viewer session
0010 new issue    the tenant publish epoch moves only when the tenant's media eligibility changes (no tenant-wide
                  outage on a benign plan change such as full -> limited)
MED-02 nit        a 10 s expiry grace: media sync reports a stopped viewer only 10 s after expires_at, and renew accepts
                  the same 10 s
ACI-07 secondary  heartbeat 'reported' is stored only up to 128 KiB of storable JSON (round-2 follow-up: otherwise a
                  marker, and the heartbeat still counts); recorder status 'channels' is capped (128 entries,
                  bounded keys and values) and written with one statement
AUTHZ-5 nit       recorder.takeover_refused audit rows are rate limited per device (the 409 is still answered)
AUTHZ-5 item 3    only an edge paired after a recorder lost its owner may adopt it; an older edge at the site gets 409

Each test fails on the code before the round-2 fix (noted per test) and passes after it.
"""
from __future__ import annotations

import asyncio
import json
import secrets
import uuid
from contextlib import asynccontextmanager

import asyncpg

from aivision_backend.api.edge_gateway import REPORTED_MAX_BYTES
from aivision_backend.api.live import media_path
from aivision_backend.core import security
from conftest import run
from helpers import PASSPHRASE, create_site, register_tenant
from test_live import internal_client  # noqa: F401  (fixture reuse)

# ---------------------------------------------------------------------------------------------------------------
# helpers (self-contained, so other owners' test files can change without breaking these)


def _ip() -> str:
    return f"10.{secrets.randbelow(250)}.{secrets.randbelow(250)}.{1 + secrets.randbelow(250)}"


def _pair_edge(owner, make, site_id: str, name: str = "Edge") -> dict:
    code = run(owner.post(f"/api/v1/sites/{site_id}/edge-pairing-codes")).json()
    edge = make(client_ip=_ip())  # own address per edge: the per-IP pairing limit is shared by the whole suite
    secret = security.new_token()
    st = run(edge.post("/edge/v1/pairing/start", json={"code": code["code"], "device_name": name,
                                                       "device_secret_sha256": security.token_hash(secret).hex()})).json()
    dev = run(owner.post(f"/api/v1/edge-pairings/{st['pairing_id']}/confirm", json={"match_code": st["match_code"]})).json()
    tok = run(edge.post("/edge/v1/oauth/token", json={"device_id": dev["id"], "device_secret": secret})).json()["access_token"]
    return {"id": dev["id"], "client": edge, "h": {"authorization": f"Bearer {tok}"}}


def _register(edge: dict, uid: str, host: str = "127.0.0.77", port: int = 10554):
    return run(edge["client"].post("/edge/v1/recorders", headers=edge["h"],
                                   json={"device_uid": uid, "name": "NVR", "adapter_key": "mock", "host": host, "port": port}))


def _channels(edge: dict, recorder_id: str, keys=("101",)) -> list[str]:
    r = run(edge["client"].post(f"/edge/v1/recorders/{recorder_id}/channels", headers=edge["h"],
                                json={"channels": [{"channel_key": k, "name": f"Cam {k}"} for k in keys]}))
    assert r.status_code == 200, r.text
    return [str(i) for i in r.json()["ids"]]


def _site_with_camera(c, make) -> dict:
    site = create_site(c, f"R2 {uuid.uuid4().hex[:6]}")
    edge = _pair_edge(c, make, site["id"], "Edge A")
    uid = f"SN-{uuid.uuid4().hex[:8]}"
    rec = _register(edge, uid)
    assert rec.status_code == 200, rec.text
    cam_id = _channels(edge, rec.json()["id"])[0]
    assert run(c.patch(f"/api/v1/cameras/{cam_id}", json={"forwarding_enabled": True})).status_code == 200
    return {"site": site, "edge": edge, "uid": uid, "recorder_id": str(rec.json()["id"]), "camera_id": cam_id}


async def _admin(app_ctx):
    from aivision_backend.db import devdb
    return await asyncpg.connect(host=devdb.HOST, port=devdb.PORT, user="aiv_admin", password=devdb.load_secrets()["aiv_admin"],
                                 database=app_ctx["db_name"])


def _sql(app_ctx, sql: str, *args):
    async def go():
        conn = await _admin(app_ctx)
        try:
            return await conn.fetch(sql, *args)
        finally:
            await conn.close()
    return run(go())


def _sync(internal_client, app_ctx) -> dict:  # noqa: F811
    auth = {"authorization": f"Service {app_ctx['settings'].service_tokens['media_agent']}"}
    r = run(internal_client.get("/internal/v1/media/sync", headers=auth))
    assert r.status_code == 200, r.text
    return r.json()


def _login(make, email: str):
    u = make(client_ip=_ip())
    r = run(u.post("/api/v1/auth/login", json={"email": email, "password": PASSPHRASE}))
    assert r.status_code == 200, r.text
    return u


def _view(c, camera_id: str) -> dict:
    r = run(c.post(f"/api/v1/cameras/{camera_id}/viewer-sessions"))
    assert r.status_code == 201, r.text
    return r.json()


def _viewer_row(app_ctx, vid: str) -> dict:
    return dict(_sql(app_ctx, "SELECT ended_at, end_reason, expires_at FROM app.viewer_sessions WHERE id = $1", uuid.UUID(vid))[0])


def _epoch(app_ctx, camera_id: str) -> int:
    return _sql(app_ctx, "SELECT publish_epoch FROM app.camera_channels WHERE id = $1", uuid.UUID(camera_id))[0]["publish_epoch"]


# ---------------------------------------------------------------------------------------------------------------
# AUTHZ-3 residual: renew and close belong to the login session that opened the viewer session

def test_viewer_session_renew_and_close_are_bound_to_the_opening_login_session(client, app_ctx, internal_client):  # noqa: F811
    """Before: renew and DELETE checked only the membership, so another login session of the same user renewed a viewer
    it did not open (200, a fresh ticket) and kept it alive after the opening session was revoked (D-028)."""
    c, s = register_tenant(client, app_ctx["mailer"])
    cam = _site_with_camera(c, client)
    other = _login(client, s["email"])                         # the same user, a second login session
    v = _view(c, cam["camera_id"])
    vid = v["viewer_session_id"]
    before = _viewer_row(app_ctx, vid)
    missing = str(uuid.uuid4())

    renew_foreign = run(other.post(f"/api/v1/viewer-sessions/{vid}/renew"))
    renew_missing = run(other.post(f"/api/v1/viewer-sessions/{missing}/renew"))
    assert renew_foreign.status_code == 404, renew_foreign.status_code   # never print a body: it would carry a ticket
    assert (renew_foreign.status_code, renew_foreign.headers["content-type"], renew_foreign.body) == \
           (renew_missing.status_code, renew_missing.headers["content-type"], renew_missing.body)   # byte-identical to a missing id
    close_foreign = run(other.delete(f"/api/v1/viewer-sessions/{vid}"))
    close_missing = run(other.delete(f"/api/v1/viewer-sessions/{missing}"))
    assert close_foreign.status_code == 404
    assert (close_foreign.status_code, close_foreign.body) == (close_missing.status_code, close_missing.body)
    after = _viewer_row(app_ctx, vid)
    assert after["ended_at"] is None and after["expires_at"] == before["expires_at"]    # untouched by the other session

    # the opening session renews; revoking it (logout) ends the viewer and nobody can keep it alive
    assert run(c.post(f"/api/v1/viewer-sessions/{vid}/renew")).status_code == 200
    assert run(c.post("/api/v1/auth/logout")).status_code == 204
    assert _viewer_row(app_ctx, vid)["end_reason"] == "revoked"
    assert run(other.post(f"/api/v1/viewer-sessions/{vid}/renew")).status_code == 404
    assert vid in _sync(internal_client, app_ctx)["viewer_ended"]

    # the second session's own viewer is renewable and closable by that session only
    v2 = _view(other, cam["camera_id"])
    assert run(other.post(f"/api/v1/viewer-sessions/{v2['viewer_session_id']}/renew")).status_code == 200
    assert run(other.delete(f"/api/v1/viewer-sessions/{v2['viewer_session_id']}")).status_code == 204
    assert _viewer_row(app_ctx, v2["viewer_session_id"])["end_reason"] == "closed"


# ---------------------------------------------------------------------------------------------------------------
# 0010 new issue: the tenant publish epoch moves only when media eligibility changes

def test_tenant_epoch_moves_only_when_media_eligibility_changes(client, app_ctx, internal_client):  # noqa: F811
    """Before: trg_tenant_publish_epoch bumped every camera of the tenant on ANY status or service_profile change, so a
    plan change full -> limited kicked every publisher of the tenant (10-20 s outage) although media stayed allowed."""
    c, s = register_tenant(client, app_ctx["mailer"])
    cam = _site_with_camera(c, client)
    tenant = uuid.UUID(str(s["tenant"]["id"]))
    path = media_path(uuid.UUID(cam["camera_id"]), app_ctx["settings"].keys["media_ticket"])

    def set_tenant(status: str, profile: str) -> int:
        _sql(app_ctx, "UPDATE platform.tenants SET status = $2, service_profile = $3 WHERE id = $1", tenant, status, profile)
        return _epoch(app_ctx, cam["camera_id"])

    e = _epoch(app_ctx, cam["camera_id"])
    try:
        # (status, profile) -> epoch delta: eligible = active and profile in (full, limited, read_only)
        steps = [("active", "limited", 0), ("active", "read_only", 0), ("active", "full", 0),   # plan changes, media kept
                 ("suspended", "full", 1), ("suspended", "limited", 0),                         # loses media; stays without
                 ("active", "limited", 1),                                                      # media back
                 ("active", "paused", 1), ("active", "blocked", 0), ("closing", "blocked", 0),  # profile without media
                 ("active", "full", 1)]
        for status, profile, delta in steps:
            new = set_tenant(status, profile)
            assert new == e + delta, (status, profile, e, new)
            e = new
        published = {p["path"]: p["epoch"] for p in _sync(internal_client, app_ctx)["publish"]}
        assert published[path] == e                                 # the media sync carries the same epoch
        set_tenant("active", "limited")
        assert {p["path"]: p["epoch"] for p in _sync(internal_client, app_ctx)["publish"]}[path] == e  # no kick on a plan change
    finally:
        _sql(app_ctx, "UPDATE platform.tenants SET status = 'active', service_profile = 'full' WHERE id = $1", tenant)


# ---------------------------------------------------------------------------------------------------------------
# MED-02 nit: 10 s expiry grace, the same in media sync and renew

def test_viewer_expiry_grace_is_the_same_10s_in_media_sync_and_renew(client, app_ctx, internal_client):  # noqa: F811
    """Before: an unended row was reported for kicking as soon as expires_at < now(), and renew refused it at once, so a
    player whose renewal landed a few seconds late (background-tab timer throttling) was kicked and had to start over."""
    c, _ = register_tenant(client, app_ctx["mailer"])
    cam = _site_with_camera(c, client)
    late, gone, live = (_view(c, cam["camera_id"]) for _ in range(3))
    # 1 s past expiry leaves 9 s of the grace for the sync and the renewal below, even on a loaded machine (with 4 s the
    # full suite under CPU load sometimes took longer than the remaining 6 s)
    _sql(app_ctx, "UPDATE app.viewer_sessions SET expires_at = now() - interval '1 second' WHERE id = $1", uuid.UUID(late["viewer_session_id"]))
    _sql(app_ctx, "UPDATE app.viewer_sessions SET expires_at = now() - interval '25 seconds' WHERE id = $1", uuid.UUID(gone["viewer_session_id"]))
    ended = set(_sync(internal_client, app_ctx)["viewer_ended"])
    assert late["viewer_session_id"] not in ended                  # within the grace: not kicked
    assert gone["viewer_session_id"] in ended                      # past the grace: kicked
    assert live["viewer_session_id"] not in ended

    r = run(c.post(f"/api/v1/viewer-sessions/{late['viewer_session_id']}/renew"))   # a late renewal within the grace works
    assert r.status_code == 200, r.status_code
    row = _viewer_row(app_ctx, late["viewer_session_id"])
    assert row["ended_at"] is None
    assert late["viewer_session_id"] not in set(_sync(internal_client, app_ctx)["viewer_ended"])

    r = run(c.post(f"/api/v1/viewer-sessions/{gone['viewer_session_id']}/renew"))   # past the grace: ended, 409
    assert r.status_code == 409
    row = _viewer_row(app_ctx, gone["viewer_session_id"])
    assert row["end_reason"] == "expired" and row["ended_at"] == row["expires_at"]
    # the sweep still writes 'expired' only well after the grace (60 s, unchanged from 0010)
    _sql(app_ctx, "UPDATE app.viewer_sessions SET expires_at = now() - interval '30 seconds' WHERE id = $1", uuid.UUID(live["viewer_session_id"]))
    assert _sql(app_ctx, "SELECT authn.viewer_sessions_sweep() AS n")[0]["n"] == 0
    assert _viewer_row(app_ctx, live["viewer_session_id"])["ended_at"] is None


# ---------------------------------------------------------------------------------------------------------------
# ACI-07 secondary: bounded heartbeat state and recorder status

def _realistic_reported(recorders: int = 8, channels: int = 32, forwarded: int = 32) -> dict:
    """The shape the Edge Connector sends (agent.reported_state), at the D-129 maximum (8 recorders, 32 streams) with
    32 channels per recorder all reporting the longest status and a 200-character error."""
    ts = "2026-12-02T10:00:00+00:00"
    recs = {str(uuid.uuid4()): {"status": "online", "channels": {str(100 + i): "stream_unavailable" for i in range(channels)},
                                "reachable": True, "checked_at": ts, "described_at": ts, "error": "e" * 200, "canary_blocked_s": None}
            for _ in range(recorders)}
    fw = {str(uuid.uuid4()): {"state": "requested", "channel_key": str(100 + i), "recorder_id": str(uuid.uuid4())} for i in range(forwarded)}
    return {"agent": {"version": "0.1.0", "pid": 4242, "started_at": ts, "uptime_s": 123456, "os": "Windows-11"},
            "recorders": recs, "forwarding": fw}


def test_heartbeat_reported_state_is_bounded(client, app_ctx):
    """Before: HeartbeatIn.reported was an unbounded dict stored as is in edge_devices.reported; only the 256 KiB
    transport cap limited it (a 255 KiB body answered 200 and was stored). Since the round-2 follow-up an oversize or
    unstorable report is replaced by a small marker and the heartbeat still counts (test_security_round2_live_close.py
    covers liveness and the largest real inventory)."""
    c, _ = register_tenant(client, app_ctx["mailer"])
    cam = _site_with_camera(c, client)
    edge = cam["edge"]
    ok = _realistic_reported()
    r = run(edge["client"].post("/edge/v1/heartbeat", headers=edge["h"], json={"version": "0.1.0", "reported": ok}))
    assert r.status_code == 200, r.text
    stored = _sql(app_ctx, "SELECT reported FROM app.edge_devices WHERE id = $1", uuid.UUID(edge["id"]))[0]["reported"]
    assert json.loads(stored) == ok

    def reported() -> dict:
        return json.loads(_sql(app_ctx, "SELECT reported FROM app.edge_devices WHERE id = $1", uuid.UUID(edge["id"]))[0]["reported"])

    big = {"blob": "x" * (255 * 1024)}                              # a 255 KiB body: under the transport cap
    body = json.dumps({"version": "0.1.0", "reported": big}).encode()
    assert 250 * 1024 < len(body) < 256 * 1024
    r = run(edge["client"].post("/edge/v1/heartbeat", headers=edge["h"], content=body))
    assert r.status_code == 200, r.status_code
    assert "x" * 64 not in r.text                                   # the answer does not echo the input
    assert reported() == {"_dropped": {"reason": "too_large", "bytes": len(json.dumps(big, separators=(",", ":"))),
                                       "limit": REPORTED_MAX_BYTES}}  # never stored
    for bad, why in (({"s": "a\u0000b"}, "unstorable_text"), ({"n": float("nan")}, "not_json")):  # never a 500
        raw = json.dumps({"reported": bad}).encode()
        r = run(edge["client"].post("/edge/v1/heartbeat", headers=edge["h"], content=raw))
        assert r.status_code == 200, (bad, r.status_code, r.text)
        assert reported()["_dropped"]["reason"] == why


def _count_statements(app_ctx, monkeypatch) -> list[str]:
    """Record every statement the public API runs (asyncpg query loggers on each transaction's connection)."""
    db = app_ctx["db"]
    original = db.tx
    seen: list[str] = []

    @asynccontextmanager
    async def tx(*a, **kw):
        async with original(*a, **kw) as conn:
            def log(rec):
                seen.append(rec.query)
            conn.add_query_logger(log)
            try:
                yield conn
            finally:
                conn.remove_query_logger(log)
    monkeypatch.setattr(db, "tx", tx)
    return seen


def test_recorder_status_channels_are_capped_and_written_with_one_statement(client, app_ctx, monkeypatch):
    """Before: StatusIn.channels was an unbounded dict[str, str] and recorder_status ran one UPDATE per key (about
    12,000 UPDATEs in one transaction for a 256 KiB body); 129 entries, 65-character keys and long values were accepted."""
    c, _ = register_tenant(client, app_ctx["mailer"])
    site = create_site(c, f"St {uuid.uuid4().hex[:6]}")
    edge = _pair_edge(c, client, site["id"])
    rec = _register(edge, f"SN-{uuid.uuid4().hex[:8]}").json()
    keys = [f"{i:03d}" for i in range(128)]
    cams = dict(zip(keys, _channels(edge, rec["id"], keys)))

    def status(chs: dict, raw: bytes | None = None):
        url = f"/edge/v1/recorders/{rec['id']}/status"
        if raw is not None:
            return run(edge["client"].post(url, headers=edge["h"], content=raw))
        return run(edge["client"].post(url, headers=edge["h"], json={"status": "online", "channels": chs}))

    # 256 KiB-class body (just under the transport cap): 12,000 entries
    many = {f"k{i:05d}": "offline" for i in range(12000)}
    raw = json.dumps({"status": "online", "channels": many}).encode()
    assert 200 * 1024 < len(raw) < 256 * 1024
    r = status({}, raw)
    assert r.status_code == 422 and r.json()["code"] == "validation_failed", r.status_code
    assert status({f"c{i}": "online" for i in range(129)}).status_code == 422          # more than 128 entries
    assert status({"k" * 65: "online"}).status_code == 422                             # key longer than channel_key allows
    assert status({"101": "o" * 33}).status_code == 422                                # value too long
    assert status({"a\u0000b": "online"}).status_code == 422                            # control character in a key: 422, not 500
    assert status({"": "online"}).status_code == 422

    seen = _count_statements(app_ctx, monkeypatch)
    want = {k: ("offline" if i % 3 == 0 else "stream_unavailable" if i % 3 == 1 else "online") for i, k in enumerate(keys)}
    r = status(want | {keys[5]: "bogus"})                                              # an unknown status: ignored (as before)
    assert r.status_code == 200, r.text
    run(asyncio.sleep(0))                                                              # query loggers run on the loop
    updates = [q for q in seen if "UPDATE app.camera_channels" in q]
    assert len(updates) == 1, len(updates)                                             # 128 channels, one statement
    monkeypatch.undo()
    assert status({"no-such-channel": "offline"}).status_code == 200                   # an unknown key matches no row
    rows = {str(r["id"]): r["status"] for r in _sql(app_ctx, "SELECT id, status FROM app.camera_channels WHERE recorder_id = $1",
                                                     uuid.UUID(str(rec["id"])))}
    for i, k in enumerate(keys):
        expected = "online" if k == keys[5] else want[k]   # keys[5] kept its previous status ('online' from registration)
        assert rows[cams[k]] == expected, (k, rows[cams[k]], expected)


# ---------------------------------------------------------------------------------------------------------------
# AUTHZ-5 nit: refused takeovers are audited at most 10 times per device per hour

def test_refused_takeover_audit_is_rate_limited_per_device(client, app_ctx):
    """Before: every refused takeover committed an audit row, so one compromised edge could flood the tenant audit log."""
    c, s = register_tenant(client, app_ctx["mailer"])
    cam = _site_with_camera(c, client)
    edge_b = _pair_edge(c, client, cam["site"]["id"], "Edge B")
    codes = [_register(edge_b, cam["uid"], host="10.66.6.6").status_code for _ in range(14)]
    assert codes == [409] * 14                                                          # always refused
    tenant = uuid.UUID(str(s["tenant"]["id"]))
    n = _sql(app_ctx, """SELECT count(*) AS n FROM audit.audit_logs WHERE tenant_id = $1 AND action = 'recorder.takeover_refused'
                         AND actor_id = $2""", tenant, uuid.UUID(edge_b["id"]))[0]["n"]
    assert n == 10
    rec = run(c.get(f"/api/v1/recorders/{cam['recorder_id']}")).json()
    assert rec["edge_device_id"] == cam["edge"]["id"] and rec["host"] == "127.0.0.77"  # nothing changed


# ---------------------------------------------------------------------------------------------------------------
# AUTHZ-5 item 3: who may adopt a recorder that lost its edge

def test_only_an_edge_paired_after_the_recorder_lost_its_owner_may_adopt_it(client, app_ctx, internal_client):  # noqa: F811
    """Before: when the owner revoked edge A, ANY active edge of the site could adopt the recorder, so a compromised but
    not yet revoked older edge C won the adoption race (200) and took the recorder's publish tickets."""
    c, s = register_tenant(client, app_ctx["mailer"])
    cam = _site_with_camera(c, client)
    edge_c = _pair_edge(c, client, cam["site"]["id"], "Edge C (older)")
    assert run(c.post(f"/api/v1/edges/{cam['edge']['id']}/revoke")).status_code == 200

    r = _register(edge_c, cam["uid"], host="10.66.6.6")
    assert r.status_code == 409 and r.json()["code"] == "recorder_owned_by_other_edge", r.text
    rec = run(c.get(f"/api/v1/recorders/{cam['recorder_id']}")).json()
    assert rec["edge_device_id"] is None and rec["host"] == "127.0.0.77"
    assert run(edge_c["client"].post(f"/edge/v1/recorders/{cam['recorder_id']}/channels", headers=edge_c["h"],
                                     json={"channels": [{"channel_key": "101", "name": "X"}]})).status_code == 404
    path = media_path(uuid.UUID(cam["camera_id"]), app_ctx["settings"].keys["media_ticket"])
    assert path not in {p["path"] for p in _sync(internal_client, app_ctx)["publish"]}

    edge_b = _pair_edge(c, client, cam["site"]["id"], "Edge B (replacement)")
    r = _register(edge_b, cam["uid"])
    assert r.status_code == 200 and r.json() == {"id": cam["recorder_id"], "created": False}, r.text
    assert _channels(edge_b, cam["recorder_id"]) == [cam["camera_id"]]
    pubs = {p["path"]: str(p["edge_device_id"]) for p in _sync(internal_client, app_ctx)["publish"]}
    assert pubs[path] == edge_b["id"]
    assert _register(edge_c, cam["uid"]).status_code == 409                             # owned by B now
    assert _register(edge_c, f"SN-{uuid.uuid4().hex[:8]}").status_code == 200           # C still registers its own recorders

    # the database keeps when the recorder lost its edge, and clears it on adoption
    row = _sql(app_ctx, "SELECT unowned_at FROM app.recorders WHERE id = $1", uuid.UUID(cam["recorder_id"]))[0]
    assert row["unowned_at"] is None
    assert run(c.post(f"/api/v1/edges/{edge_b['id']}/revoke")).status_code == 200
    row = _sql(app_ctx, """SELECT r.unowned_at, b.revoked_at, c.created_at AS c_paired FROM app.recorders r, app.edge_devices b, app.edge_devices c
                           WHERE r.id = $1 AND b.id = $2 AND c.id = $3""", uuid.UUID(cam["recorder_id"]), uuid.UUID(edge_b["id"]), uuid.UUID(edge_c["id"]))[0]
    assert row["unowned_at"] == row["revoked_at"] and row["c_paired"] < row["unowned_at"]
    assert _register(edge_c, cam["uid"]).status_code == 409                             # still too old after the second revoke

    tenant = uuid.UUID(str(s["tenant"]["id"]))
    acts = [(r["action"], str(r["actor_id"])) for r in _sql(app_ctx, """SELECT action, actor_id FROM audit.audit_logs
                                                                        WHERE tenant_id = $1 AND action LIKE 'recorder.%' ORDER BY seq""", tenant)]
    assert acts[:4] == [("recorder.registered", cam["edge"]["id"]), ("recorder.takeover_refused", edge_c["id"]),
                        ("recorder.adopted", edge_b["id"]), ("recorder.takeover_refused", edge_c["id"])]
