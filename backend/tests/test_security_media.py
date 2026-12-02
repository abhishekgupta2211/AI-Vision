"""Regression tests for the media and internal-plane findings of the 2026-11-27 security review.

AUTHZ-1/ACI-03/MAO-2  separate secrets, route-scoped service tokens, AI ingest re-checks the camera's assignment
AUTHZ-2/ACI-04/MAO-3  publish tickets bound to the assigned edge and the camera's publish epoch
AUTHZ-3/ACI-02/MAO-1  viewer sessions end on logout, session revoke, access loss and expiry, and the media agent kicks them
AUTHZ-5               another edge at the site cannot take over a recorder

Each test fails on the code before the fix (noted per test) and passes after it.
"""
from __future__ import annotations

import secrets
import sys
import time
import uuid
from pathlib import Path

import asyncpg
import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "media" / "agent" / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "media" / "agent" / "src"))

from aivision_backend.api.live import media_path  # noqa: E402
from aivision_backend.core import security  # noqa: E402
from aivision_contracts import timings  # noqa: E402
from aivision_media_agent.app import Agent  # noqa: E402
from aivision_media_agent.hook import SyncState, decide  # noqa: E402
from conftest import run  # noqa: E402
from helpers import PASSPHRASE, create_site, register_tenant  # noqa: E402
from test_events import ZONE, _event_body  # noqa: E402
from test_live import internal_client  # noqa: E402,F401  (fixture reuse)


def _ip() -> str:
    return f"10.{secrets.randbelow(250)}.{secrets.randbelow(250)}.{1 + secrets.randbelow(250)}"


def _auth(app_ctx, account: str) -> dict:
    return {"authorization": f"Service {app_ctx['settings'].service_tokens[account]}"}


def pair_edge(owner, make, site_id: str, name: str = "Edge") -> dict:
    code = run(owner.post(f"/api/v1/sites/{site_id}/edge-pairing-codes")).json()
    edge = make(client_ip=_ip())  # own address per edge: the per-IP pairing limit is shared by the whole suite
    secret = security.new_token()
    st = run(edge.post("/edge/v1/pairing/start", json={"code": code["code"], "device_name": name,
                                                       "device_secret_sha256": security.token_hash(secret).hex()})).json()
    dev = run(owner.post(f"/api/v1/edge-pairings/{st['pairing_id']}/confirm", json={"match_code": st["match_code"]})).json()
    tok = run(edge.post("/edge/v1/oauth/token", json={"device_id": dev["id"], "device_secret": secret})).json()["access_token"]
    return {"id": dev["id"], "client": edge, "h": {"authorization": f"Bearer {tok}"}}


def register_recorder(edge: dict, uid: str, host: str = "127.0.0.77", port: int = 10554):
    return run(edge["client"].post("/edge/v1/recorders", headers=edge["h"],
                                   json={"device_uid": uid, "name": "NVR", "adapter_key": "mock", "host": host, "port": port}))


def channels(edge: dict, recorder_id: str) -> list[str]:
    r = run(edge["client"].post(f"/edge/v1/recorders/{recorder_id}/channels", headers=edge["h"],
                                json={"channels": [{"channel_key": "101", "name": "Gate"}]}))
    assert r.status_code == 200, r.text
    return r.json()["ids"]


def desired_ticket(edge: dict) -> str | None:
    d = run(edge["client"].get("/edge/v1/desired", headers=edge["h"])).json()
    for rec in d["recorders"]:
        for ch in rec["channels"]:
            if "publish" in ch:
                return ch["publish"]["ticket"]
    return None


def site_with_camera(c, make) -> dict:
    site = create_site(c, f"Sec {uuid.uuid4().hex[:6]}")
    edge = pair_edge(c, make, site["id"], "Edge A")
    uid = f"SN-{uuid.uuid4().hex[:8]}"
    rec = register_recorder(edge, uid)
    assert rec.status_code == 200, rec.text
    cam_id = channels(edge, rec.json()["id"])[0]
    assert run(c.patch(f"/api/v1/cameras/{cam_id}", json={"forwarding_enabled": True})).status_code == 200
    return {"site": site, "edge": edge, "uid": uid, "recorder_id": rec.json()["id"], "camera_id": cam_id}


def sync(internal_client, app_ctx) -> dict:  # noqa: F811
    r = run(internal_client.get("/internal/v1/media/sync", headers=_auth(app_ctx, "media_agent")))
    assert r.status_code == 200, r.text
    return r.json()


def sync_state(data: dict) -> SyncState:
    pubs = {p["path"]: (str(p["edge_device_id"]), int(p["epoch"])) for p in data["publish"]}
    return SyncState(active_paths=set(pubs), publishers=pubs, ended_viewers={str(v) for v in data["viewer_ended"]}, synced_at=time.time())


def publish_req(ticket: str, path: str) -> dict:
    return {"action": "publish", "token": ticket, "password": ticket, "user": "pub", "path": path, "protocol": "rtsp",
            "ip": "198.51.100.7", "id": f"pub-{uuid.uuid4().hex[:8]}"}


class FakeMtx:
    def __init__(self) -> None:
        self.paths: dict[str, dict] = {}
        self.kicks: list[tuple[str, str]] = []

    def add(self, path, sid, *, source, typ):
        p = self.paths.setdefault(path, {"name": path, "source": None, "readers": []})
        if source:
            p["source"] = {"type": typ, "id": sid}
        else:
            p["readers"].append({"type": typ, "id": sid})

    def items(self, endpoint):
        return [dict(p, readers=list(p["readers"])) for p in self.paths.values()]

    def kick(self, kind, sid):
        self.kicks.append((kind, sid))
        for p in self.paths.values():
            if p["source"] and p["source"]["id"] == sid:
                p["source"] = None
            p["readers"] = [r for r in p["readers"] if r["id"] != sid]
        return 200


def agent_for(app_ctx, data: dict, mtx: FakeMtx) -> Agent:
    a = Agent("http://127.0.0.1:9", "t" * 64, app_ctx["settings"].keys["media_ticket"], mtx)
    a.state = sync_state(data)
    a._swept = True
    return a


async def _admin(app_ctx):
    from aivision_backend.db import devdb
    return await asyncpg.connect(host=devdb.HOST, port=devdb.PORT, user="aiv_admin", password=devdb.load_secrets()["aiv_admin"],
                                 database=app_ctx["db_name"])


def admin_exec(app_ctx, sql: str, *args):
    async def go():
        conn = await _admin(app_ctx)
        try:
            return await conn.fetch(sql, *args)
        finally:
            await conn.close()
    return run(go())


# ---------------------------------------------------------------------------------------------------------------
# AUTHZ-1 / ACI-03 / MAO-2: secrets and service accounts

def test_service_tokens_are_separate_random_values_scoped_to_their_routes(app_ctx, internal_client):  # noqa: F811
    """Before: one shared token (= hex of the lease signing key) for every caller and every route."""
    st = app_ctx["settings"]
    assert set(st.service_tokens) == {"media_agent", "ai_worker"}
    assert st.service_tokens["media_agent"] != st.service_tokens["ai_worker"]
    signing_hex = {k.hex() for k in st.keys.values()}
    assert not signing_hex & set(st.service_tokens.values())
    assert "internal_service" not in st.keys and len(set(st.keys.values())) == len(st.keys) == 3  # ai_lease is its own key
    media, ai = _auth(app_ctx, "media_agent"), _auth(app_ctx, "ai_worker")
    assert run(internal_client.get("/internal/v1/media/sync", headers=media)).status_code == 200
    assert run(internal_client.get("/internal/v1/ai/assignments", headers=ai)).status_code == 200
    assert run(internal_client.get("/internal/v1/ai/assignments", headers=media)).status_code == 403   # media agent: sync only
    assert run(internal_client.post("/internal/v1/ai/events", headers=media, json={})).status_code == 403
    assert run(internal_client.get("/internal/v1/media/sync", headers=ai)).status_code == 403          # AI worker: /ai/* only
    for bad in ("Service " + "0" * 64, "Service " + st.keys["media_ticket"].hex(), "Bearer " + st.service_tokens["media_agent"], ""):
        assert run(internal_client.get("/internal/v1/media/sync", headers={"authorization": bad})).status_code == 401


def test_config_refuses_shared_or_derived_service_tokens(monkeypatch, tmp_path):
    from aivision_backend.core import config
    for p in config.KEY_PURPOSES:
        (tmp_path / f"{p}.key").write_text(secrets.token_hex(32), encoding="utf-8")
    monkeypatch.setenv("AIV_KEYS_DIR", str(tmp_path))
    monkeypatch.delenv("AIV_SVC_MEDIA_AGENT_TOKEN", raising=False)
    monkeypatch.delenv("AIV_SVC_AI_WORKER_TOKEN", raising=False)
    monkeypatch.setenv("AIV_INTERNAL_TOKEN", "y" * 64)  # the old shared variable is not a backend secret any more
    with pytest.raises(RuntimeError, match="missing service token"):
        config.load_settings(env="production", db_api_dsn="postgresql://x/y")
    (tmp_path / "svc_media_agent.key").write_text("a" * 64, encoding="utf-8")
    (tmp_path / "svc_ai_worker.key").write_text("a" * 64, encoding="utf-8")
    with pytest.raises(RuntimeError, match="its own token"):
        config.load_settings(env="production", db_api_dsn="postgresql://x/y")
    (tmp_path / "svc_ai_worker.key").write_text((tmp_path / "ai_lease.key").read_text(encoding="utf-8"), encoding="utf-8")
    with pytest.raises(RuntimeError, match="equals a signing key"):
        config.load_settings(env="production", db_api_dsn="postgresql://x/y")
    (tmp_path / "svc_ai_worker.key").write_text("b" * 64, encoding="utf-8")
    s = config.load_settings(env="production", db_api_dsn="postgresql://x/y")
    assert s.service_tokens == {"media_agent": "a" * 64, "ai_worker": "b" * 64}
    (tmp_path / "ai_lease.key").unlink()
    with pytest.raises(RuntimeError, match="ai_lease"):  # production needs the dedicated lease key file
        config.load_settings(env="production", db_api_dsn="postgresql://x/y")


def test_lease_is_short_purpose_bound_and_unforgeable_with_a_bearer_token(client, app_ctx, internal_client):  # noqa: F811
    """Before: bytes.fromhex(service token) was the lease key, leases lived 1 h, and 'pur' was never checked."""
    c, _ = register_tenant(client, app_ctx["mailer"])
    cam = site_with_camera(c, client)
    run(c.request("PUT", f"/api/v1/cameras/{cam['camera_id']}/ai", json={"enabled": True, "module_key": "restricted_zone_intrusion", "zone": ZONE}))
    ai = _auth(app_ctx, "ai_worker")
    item = next(i for i in run(internal_client.get("/internal/v1/ai/assignments", headers=ai)).json()["items"] if i["camera_id"] == cam["camera_id"])
    claims = security.verify(item["lease"], app_ctx["settings"].keys["ai_lease"], typ="lease+jwt", aud="internal")
    assert claims["exp"] - claims["iat"] == timings.AI_LEASE_TTL_S <= 120 and claims["pur"] == "ai_lease" and claims["sub"] == "ai_worker"
    now = int(time.time())
    base = {k: claims[k] for k in ("aud", "cam", "tid", "site", "mod", "cfgv")} | {"pur": "ai_lease", "sub": "ai_worker", "iat": now, "exp": now + 60}
    for tok in app_ctx["settings"].service_tokens.values():  # the old attack: sign with the bearer token's bytes
        forged = security.sign(base, bytes.fromhex(tok) if all(ch in "0123456789abcdef" for ch in tok) else tok.encode(), typ="lease+jwt")
        r = run(internal_client.post("/internal/v1/ai/events", headers=ai, json=_event_body(item, lease=forged)))
        assert r.status_code == 401, r.text
    key = app_ctx["settings"].keys["ai_lease"]
    for bad in (base | {"pur": "media"}, base | {"sub": "media_agent"}, base | {"exp": now + 10 * 365 * 86400}):
        r = run(internal_client.post("/internal/v1/ai/events", headers=ai, json=_event_body(item, lease=security.sign(bad, key, typ="lease+jwt"))))
        assert r.status_code == 401, bad
    assert run(internal_client.post("/internal/v1/ai/events", headers=ai, json=_event_body(item))).status_code == 201


def test_ingest_rechecks_the_assignment_and_derives_the_site(client, app_ctx, internal_client):  # noqa: F811
    """Before: ai_event trusted tid/cam/site from the lease and never re-checked, so leases kept working after AI off,
    forwarding off or edge revoke, and a lease naming another site of the tenant was stored as given."""
    c, _ = register_tenant(client, app_ctx["mailer"])
    cam = site_with_camera(c, client)
    other_site = create_site(c, "No cameras here")
    cid = cam["camera_id"]
    ai = _auth(app_ctx, "ai_worker")

    def lease():
        items = run(internal_client.get("/internal/v1/ai/assignments", headers=ai)).json()["items"]
        return next((i for i in items if i["camera_id"] == cid), None)

    def post(item, **kw):
        return run(internal_client.post("/internal/v1/ai/events", headers=ai, json=_event_body(item, **kw)))

    assert lease() is None
    key = app_ctx["settings"].keys["ai_lease"]
    tenant = run(c.get("/api/v1/auth/session")).json()["tenant"]["id"]
    now = int(time.time())
    never_on = {"aud": "internal", "pur": "ai_lease", "sub": "ai_worker", "cam": cid, "tid": str(tenant), "site": cam["site"]["id"],
                "mod": "person_detection", "cfgv": 1, "iat": now, "exp": now + 60}
    r = post({"camera_id": cid, "lease": security.sign(never_on, key, typ="lease+jwt")})
    assert r.status_code == 409 and r.json()["code"] == "assignment_changed"            # AI never enabled on this camera

    run(c.request("PUT", f"/api/v1/cameras/{cid}/ai", json={"enabled": True, "module_key": "person_detection"}))
    item = lease()
    wrong_site = security.sign(security.verify(item["lease"], key, typ="lease+jwt", aud="internal") | {"site": other_site["id"]}, key, typ="lease+jwt")
    assert post(item, lease=wrong_site).status_code == 409                              # site must be the camera's own
    ok = post(item)
    assert ok.status_code == 201
    ev = run(c.get(f"/api/v1/events/{ok.json()['event_id']}")).json()
    assert ev["site_id"] == cam["site"]["id"]

    run(c.request("PUT", f"/api/v1/cameras/{cid}/ai", json={"enabled": False, "module_key": "person_detection"}))
    assert post(item).status_code == 409                                                # AI switched off
    run(c.request("PUT", f"/api/v1/cameras/{cid}/ai", json={"enabled": True, "module_key": "person_detection"}))
    assert post(item).status_code == 409                                                # configuration version moved on
    item = lease()
    assert post(item).status_code == 201
    run(c.patch(f"/api/v1/cameras/{cid}", json={"forwarding_enabled": False}))
    assert post(item).status_code == 409                                                # forwarding off
    run(c.patch(f"/api/v1/cameras/{cid}", json={"forwarding_enabled": True}))
    item = lease()
    tenant_id = uuid.UUID(str(tenant))
    admin_exec(app_ctx, "UPDATE platform.tenants SET status = 'suspended' WHERE id = $1", tenant_id)
    try:
        assert post(item).status_code == 409                                            # tenant suspended
    finally:
        admin_exec(app_ctx, "UPDATE platform.tenants SET status = 'active' WHERE id = $1", tenant_id)
    assert post(item).status_code == 201                                                # active again: the lease holds
    assert run(c.post(f"/api/v1/edges/{cam['edge']['id']}/revoke")).status_code == 200
    assert post(item).status_code == 409                                                # edge revoked


def test_events_must_name_the_cameras_own_site(client, app_ctx):
    c, s = register_tenant(client, app_ctx["mailer"])
    cam = site_with_camera(c, client)
    other = create_site(c, "Elsewhere")
    with pytest.raises(asyncpg.ForeignKeyViolationError):
        admin_exec(app_ctx, """INSERT INTO app.events (tenant_id, site_id, camera_id, type, occurred_at, model_sha256, config_version, source_key)
                               VALUES ($1, $2, $3, 'person_detected', now(), $4, 1, $5)""",
                   uuid.UUID(str(s["tenant"]["id"])), uuid.UUID(other["id"]), uuid.UUID(cam["camera_id"]), "a" * 64, f"fk-{uuid.uuid4().hex}")


# ---------------------------------------------------------------------------------------------------------------
# AUTHZ-2 / ACI-04 / MAO-3: publish tickets and the publish epoch

def test_revoked_edges_ticket_is_refused_after_the_recorder_is_readopted(client, app_ctx, internal_client):  # noqa: F811
    """Before: the ticket MAC covered only (purpose, path, exp); after revoke + adoption by a replacement edge the path was
    active again and the revoked edge's 24 h ticket published (200), even byte-identical to the new edge's ticket."""
    c, _ = register_tenant(client, app_ctx["mailer"])
    cam = site_with_camera(c, client)
    key = app_ctx["settings"].keys["media_ticket"]
    path = media_path(uuid.UUID(cam["camera_id"]), key)
    ticket_a = desired_ticket(cam["edge"])
    before = sync(internal_client, app_ctx)
    st = sync_state(before)
    assert st.publishers[path][0] == cam["edge"]["id"]
    mtx = FakeMtx()
    agent = agent_for(app_ctx, before, mtx)
    req_a = publish_req(ticket_a, path)
    assert agent.authorize(req_a)[0] == 200                     # edge A publishes
    mtx.add(path, req_a["id"], source=True, typ="rtspSession")

    assert run(c.post(f"/api/v1/edges/{cam['edge']['id']}/revoke")).status_code == 200
    edge_b = pair_edge(c, client, cam["site"]["id"], "Edge B")
    adopt = register_recorder(edge_b, cam["uid"])
    assert adopt.status_code == 200 and adopt.json() == {"id": cam["recorder_id"], "created": False}
    assert channels(edge_b, cam["recorder_id"]) == [cam["camera_id"]]  # same camera, same media path
    ticket_b = desired_ticket(edge_b)
    assert ticket_b and ticket_b != ticket_a

    after = sync(internal_client, app_ctx)
    st2 = sync_state(after)
    assert st2.publishers[path][0] == edge_b["id"] and st2.publishers[path][1] >= st.publishers[path][1] + 2  # revoke, adopt
    assert decide(publish_req(ticket_a, path), key, st2).status == 403
    assert decide(publish_req(ticket_b, path), key, st2).status == 200
    agent.state = st2
    assert agent.enforce() == [("rtspsessions", req_a["id"])]  # a publisher still running from edge A is kicked
    assert agent.authorize(publish_req(ticket_a, path))[0] == 403


def test_forwarding_toggle_moves_the_epoch(client, app_ctx, internal_client):  # noqa: F811
    c, _ = register_tenant(client, app_ctx["mailer"])
    cam = site_with_camera(c, client)
    key = app_ctx["settings"].keys["media_ticket"]
    path = media_path(uuid.UUID(cam["camera_id"]), key)
    old = desired_ticket(cam["edge"])
    e1 = sync_state(sync(internal_client, app_ctx)).publishers[path][1]
    run(c.patch(f"/api/v1/cameras/{cam['camera_id']}", json={"forwarding_enabled": False}))
    run(c.patch(f"/api/v1/cameras/{cam['camera_id']}", json={"forwarding_enabled": True}))
    run(c.patch(f"/api/v1/cameras/{cam['camera_id']}", json={"name": "Renamed"}))  # other changes keep the epoch
    st = sync_state(sync(internal_client, app_ctx))
    assert st.publishers[path][1] == e1 + 2
    d = decide(publish_req(old, path), key, st)
    assert d.status == 403 and "stale epoch" in d.reason
    assert decide(publish_req(desired_ticket(cam["edge"]), path), key, st).status == 200


# ---------------------------------------------------------------------------------------------------------------
# AUTHZ-5: recorder takeover

def test_another_edge_cannot_take_over_a_recorder(client, app_ctx, internal_client):  # noqa: F811
    """Before: the second edge's POST /edge/v1/recorders silently re-pointed the recorder (200), took its publish tickets
    and locked the first edge out, with no audit row."""
    c, s = register_tenant(client, app_ctx["mailer"])
    cam = site_with_camera(c, client)
    edge_a = cam["edge"]
    edge_b = pair_edge(c, client, cam["site"]["id"], "Edge B")
    r = register_recorder(edge_b, cam["uid"], host="10.66.6.6")
    assert r.status_code == 409 and r.json()["code"] == "recorder_owned_by_other_edge"
    rec = run(c.get(f"/api/v1/recorders/{cam['recorder_id']}")).json()
    assert rec["edge_device_id"] == edge_a["id"] and rec["host"] == "127.0.0.77"
    assert desired_ticket(edge_a) is not None and desired_ticket(edge_b) is None
    assert run(edge_b["client"].post(f"/edge/v1/recorders/{cam['recorder_id']}/channels", headers=edge_b["h"],
                                     json={"channels": [{"channel_key": "101", "name": "X"}]})).status_code == 404
    st = sync_state(sync(internal_client, app_ctx))
    assert st.publishers[media_path(uuid.UUID(cam["camera_id"]), app_ctx["settings"].keys["media_ticket"])][0] == edge_a["id"]
    # the owner may refresh its own recorder; a changed address is audited
    assert register_recorder(edge_a, cam["uid"], host="127.0.0.78").status_code == 200
    # after a revoke, an edge paired before the revoke may not adopt it (round 2, AUTHZ-5 item 3); the replacement edge,
    # paired after the revoke, adopts it (audited)
    assert run(c.post(f"/api/v1/edges/{edge_a['id']}/revoke")).status_code == 200
    assert register_recorder(edge_b, cam["uid"]).status_code == 409
    edge_b2 = pair_edge(c, client, cam["site"]["id"], "Edge B2")
    adopt = register_recorder(edge_b2, cam["uid"])
    assert adopt.status_code == 200 and adopt.json()["created"] is False
    tenant = uuid.UUID(str(s["tenant"]["id"]))
    rows = admin_exec(app_ctx, "SELECT action, actor_id, details FROM audit.audit_logs WHERE tenant_id = $1 AND action LIKE 'recorder.%' ORDER BY seq", tenant)
    actions = [(r["action"], str(r["actor_id"])) for r in rows]
    assert actions == [("recorder.registered", edge_a["id"]), ("recorder.takeover_refused", edge_b["id"]),
                       ("recorder.updated", edge_a["id"]), ("recorder.takeover_refused", edge_b["id"]),
                       ("recorder.adopted", edge_b2["id"]), ("recorder.updated", edge_b2["id"])]


# ---------------------------------------------------------------------------------------------------------------
# AUTHZ-3 / ACI-02 / MAO-1: viewer sessions end on logout, revoke, access loss and expiry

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
    return dict(admin_exec(app_ctx, "SELECT ended_at, end_reason, expires_at FROM app.viewer_sessions WHERE id = $1", uuid.UUID(vid))[0])


def test_logout_ends_that_login_sessions_viewers_and_the_agent_kicks_them(client, app_ctx, internal_client):  # noqa: F811
    """Before: logout touched only identity.sessions; the viewer row stayed open, never reached viewer_ended, and the
    WebRTC session (and new sessions with the same ticket) kept playing."""
    c, s = register_tenant(client, app_ctx["mailer"])
    cam = site_with_camera(c, client)
    other_device = _login(client, s["email"])                  # the same user signed in elsewhere
    v1, v2 = _view(c, cam["camera_id"]), _view(other_device, cam["camera_id"])
    key = app_ctx["settings"].keys["media_ticket"]
    path = media_path(uuid.UUID(cam["camera_id"]), key)
    mtx = FakeMtx()
    agent = agent_for(app_ctx, sync(internal_client, app_ctx), mtx)
    for sid, v in (("web-1", v1), ("web-2", v2)):
        status, reason = agent.authorize({"action": "read", "token": v["token"], "path": path, "protocol": "webrtc", "ip": "127.0.0.1", "id": sid})
        assert status == 200, reason
        mtx.add(path, sid, source=False, typ="webRTCSession")

    assert run(c.post("/api/v1/auth/logout")).status_code == 204
    row = _viewer_row(app_ctx, v1["viewer_session_id"])
    assert row["ended_at"] is not None and row["end_reason"] == "revoked"
    assert _viewer_row(app_ctx, v2["viewer_session_id"])["ended_at"] is None  # the other login session keeps its viewer
    data = sync(internal_client, app_ctx)
    assert v1["viewer_session_id"] in data["viewer_ended"] and v2["viewer_session_id"] not in data["viewer_ended"]
    agent.state = sync_state(data)
    assert agent.enforce() == [("webrtcsessions", "web-1")]
    status, _ = agent.authorize({"action": "read", "token": v1["token"], "path": path, "protocol": "webrtc", "ip": "127.0.0.1", "id": "web-3"})
    assert status == 403                                       # the logged-out user's ticket opens nothing new


def test_expired_viewer_session_is_reported_swept_and_cannot_be_renewed(client, app_ctx, internal_client):  # noqa: F811
    """Before: expires_at was never enforced; a client that stopped renewing kept the stream forever."""
    c, _ = register_tenant(client, app_ctx["mailer"])
    cam = site_with_camera(c, client)
    recent, old, live = (_view(c, cam["camera_id"]) for _ in range(3))
    # 15 s: past the 10 s expiry grace (round 2, 0012) but within the sweep's 60 s
    admin_exec(app_ctx, "UPDATE app.viewer_sessions SET expires_at = now() - interval '15 seconds' WHERE id = $1", uuid.UUID(recent["viewer_session_id"]))
    admin_exec(app_ctx, "UPDATE app.viewer_sessions SET expires_at = now() - interval '5 minutes' WHERE id = $1", uuid.UUID(old["viewer_session_id"]))
    data = sync(internal_client, app_ctx)                       # first sync of this internal app also runs the sweep
    assert {recent["viewer_session_id"], old["viewer_session_id"]} <= set(data["viewer_ended"])
    assert live["viewer_session_id"] not in data["viewer_ended"]
    swept = _viewer_row(app_ctx, old["viewer_session_id"])
    assert swept["end_reason"] == "expired" and swept["ended_at"] == swept["expires_at"]
    assert _viewer_row(app_ctx, recent["viewer_session_id"])["ended_at"] is None   # within the sweep's grace, still reported
    r = run(c.post(f"/api/v1/viewer-sessions/{recent['viewer_session_id']}/renew"))
    assert r.status_code == 409
    assert _viewer_row(app_ctx, recent["viewer_session_id"])["end_reason"] == "expired"
    assert run(c.post(f"/api/v1/viewer-sessions/{live['viewer_session_id']}/renew")).status_code == 200


def test_access_loss_ends_viewer_sessions(client, app_ctx, internal_client):  # noqa: F811
    """D-028: membership disable, role or scope change, site removal from scope and user disable end open viewers."""
    c, s = register_tenant(client, app_ctx["mailer"])
    cam = site_with_camera(c, client)
    tenant = uuid.UUID(str(s["tenant"]["id"]))

    def member(role="security_operator", mode="all", site=None):
        email = f"m-{secrets.token_hex(4)}@example.com"
        uid = admin_exec(app_ctx, "INSERT INTO identity.users (email, email_normalized, display_name) VALUES ($1, $1, 'M') RETURNING id", email)[0]["id"]
        admin_exec(app_ctx, "INSERT INTO identity.user_credentials (user_id, password_hash) VALUES ($1, $2)", uid, security.hash_password(PASSPHRASE))
        mid = admin_exec(app_ctx, "INSERT INTO identity.memberships (tenant_id, user_id, role_key, scope_mode) VALUES ($1, $2, $3, $4) RETURNING id",
                         tenant, uid, role, mode)[0]["id"]
        if site:
            admin_exec(app_ctx, "INSERT INTO identity.membership_sites (tenant_id, membership_id, site_id) VALUES ($1, $2, $3)", tenant, mid, uuid.UUID(site))
        return uid, mid, _login(client, email)

    cases = []
    _, mid, u = member()
    cases.append((_view(u, cam["camera_id"]), "UPDATE identity.memberships SET status = 'disabled' WHERE id = $1", mid))
    _, mid, u = member()
    cases.append((_view(u, cam["camera_id"]), "UPDATE identity.memberships SET role_key = 'viewer' WHERE id = $1", mid))
    _, mid, u = member(mode="sites", site=cam["site"]["id"])
    cases.append((_view(u, cam["camera_id"]), "DELETE FROM identity.membership_sites WHERE membership_id = $1", mid))
    uid, _, u = member()
    cases.append((_view(u, cam["camera_id"]), "UPDATE identity.users SET status = 'disabled' WHERE id = $1", uid))
    for view, sql, arg in cases:
        admin_exec(app_ctx, sql, arg)
        row = _viewer_row(app_ctx, view["viewer_session_id"])
        assert row["ended_at"] is not None and row["end_reason"] == "access_lost", sql
    ended = set(sync(internal_client, app_ctx)["viewer_ended"])
    assert {v["viewer_session_id"] for v, _, _ in cases} <= ended


def test_renew_records_why_the_session_ended(client, app_ctx):
    """Before: the forwarding-off end was written inside the transaction that the raise rolled back, and a renewal that
    lost access (404) left the session open."""
    c, _ = register_tenant(client, app_ctx["mailer"])
    cam = site_with_camera(c, client)
    off, gone = _view(c, cam["camera_id"]), _view(c, cam["camera_id"])
    admin_exec(app_ctx, "UPDATE app.camera_channels SET forwarding_enabled = false WHERE id = $1", uuid.UUID(cam["camera_id"]))
    r = run(c.post(f"/api/v1/viewer-sessions/{off['viewer_session_id']}/renew"))
    assert r.status_code == 409 and r.json()["code"] == "forwarding_off"
    assert _viewer_row(app_ctx, off["viewer_session_id"])["end_reason"] == "forwarding_off"
    admin_exec(app_ctx, "UPDATE app.camera_channels SET deleted_at = now() WHERE id = $1", uuid.UUID(cam["camera_id"]))
    assert run(c.post(f"/api/v1/viewer-sessions/{gone['viewer_session_id']}/renew")).status_code == 404
    assert _viewer_row(app_ctx, gone["viewer_session_id"])["end_reason"] == "access_lost"
