"""Live view sessions, media tickets, publish info for the edge and the internal media sync (ISO-09/11/12 logic)."""
from __future__ import annotations

import time
import uuid

import pytest

from aivision_backend.api.live import media_path
from aivision_backend.core import security
from aivision_backend.db import devdb
from aivision_contracts.tokens import verify
from conftest import run
from helpers import create_site, register_tenant


def _paired_camera(c, make, forwarding=True):
    site = create_site(c, f"Live {uuid.uuid4().hex[:6]}")
    code = run(c.post(f"/api/v1/sites/{site['id']}/edge-pairing-codes")).json()
    edge = make()
    secret = security.new_token()
    st = run(edge.post("/edge/v1/pairing/start", json={"code": code["code"], "device_name": "E", "device_secret_sha256": security.token_hash(secret).hex()})).json()
    dev = run(c.post(f"/api/v1/edge-pairings/{st['pairing_id']}/confirm", json={"match_code": st["match_code"]})).json()
    tok = run(edge.post("/edge/v1/oauth/token", json={"device_id": dev["id"], "device_secret": secret})).json()["access_token"]
    h = {"authorization": f"Bearer {tok}"}
    rec = run(edge.post("/edge/v1/recorders", headers=h, json={"device_uid": f"u-{uuid.uuid4().hex[:6]}", "name": "R", "adapter_key": "mock",
                                                                "host": "127.0.0.77", "port": 10554})).json()
    cam_id = run(edge.post(f"/edge/v1/recorders/{rec['id']}/channels", headers=h, json={"channels": [{"channel_key": "102", "name": "Cam"}]})).json()["ids"][0]
    if forwarding:
        assert run(c.patch(f"/api/v1/cameras/{cam_id}", json={"forwarding_enabled": True})).status_code == 200
    return {"camera_id": cam_id, "edge": edge, "headers": h, "edge_id": dev["id"]}


def MEDIA_AUTH(app_ctx) -> dict:  # noqa: N802  (the media agent's own service token)
    return {"authorization": f"Service {app_ctx['settings'].service_tokens['media_agent']}"}


@pytest.fixture()
def internal_client(app_ctx):
    from asgi_client import Client

    from aivision_backend.core.db import Database
    from aivision_backend.internal.app import create_app

    db = Database(devdb.dsn("app_worker", app_ctx["db_name"]), max_size=2)
    run(db.open())
    app = create_app(app_ctx["settings"], database=db)
    yield Client(app, host="127.0.0.1:8001", scheme="http", default_headers={})
    run(db.close())


def test_viewer_session_needs_forwarding_and_returns_a_bound_view_ticket(client, app_ctx):
    c, s = register_tenant(client, app_ctx["mailer"])
    cam = _paired_camera(c, client, forwarding=False)
    off = run(c.post(f"/api/v1/cameras/{cam['camera_id']}/viewer-sessions"))
    assert off.status_code == 409 and off.json()["code"] == "forwarding_off"
    run(c.patch(f"/api/v1/cameras/{cam['camera_id']}", json={"forwarding_enabled": True}))
    r = run(c.post(f"/api/v1/cameras/{cam['camera_id']}/viewer-sessions"))
    assert r.status_code == 201, r.text
    body = r.json()
    key = app_ctx["settings"].keys["media_ticket"]
    path = media_path(uuid.UUID(cam["camera_id"]), key)
    assert body["whep_url"] == f"/media/{path}/whep"
    assert cam["camera_id"] not in body["whep_url"] and str(s["tenant"]["id"]) not in body["whep_url"]
    claims = verify(body["token"], key, typ="mt+jwt", aud="media")
    assert claims["pur"] == "view" and claims["path"] == path and claims["sub"] == body["viewer_session_id"]
    assert claims["exp"] - time.time() <= 12 * 60 + 5
    with pytest.raises(security.TokenError):  # a view ticket is not a device token
        verify(body["token"], app_ctx["settings"].keys["device_token"], typ="dt+jwt", aud="edge")
    renewed = run(c.post(f"/api/v1/viewer-sessions/{body['viewer_session_id']}/renew"))
    assert renewed.status_code == 200 and renewed.json()["token"] != body["token"]
    assert run(c.delete(f"/api/v1/viewer-sessions/{body['viewer_session_id']}")).status_code == 204
    assert run(c.post(f"/api/v1/viewer-sessions/{body['viewer_session_id']}/renew")).status_code == 409


def test_edge_desired_carries_publish_ticket_only_for_forwarding_cameras(client, app_ctx, internal_client):
    c, _ = register_tenant(client, app_ctx["mailer"])
    cam = _paired_camera(c, client, forwarding=True)
    d = run(cam["edge"].get("/edge/v1/desired", headers=cam["headers"])).json()
    ch = d["recorders"][0]["channels"][0]
    key = app_ctx["settings"].keys["media_ticket"]
    assert ch["publish"]["url"].endswith("/" + media_path(uuid.UUID(cam["camera_id"]), key)) and ch["publish"]["user"] == "pub"
    assert "publish_epoch" not in ch
    from aivision_contracts.tokens import verify_compact
    path = media_path(uuid.UUID(cam["camera_id"]), key)
    sync = run(internal_client.get("/internal/v1/media/sync", headers=MEDIA_AUTH(app_ctx))).json()
    row = next(p for p in sync["publish"] if p["path"] == path)
    assert row["edge_device_id"] == cam["edge_id"] and set(row) == {"path", "edge_device_id", "epoch"}  # no tenant or camera ids
    assert len(f"pub:{ch['publish']['ticket']}") < 128  # fits FFmpeg's RTSP userinfo buffer
    assert verify_compact(ch["publish"]["ticket"], key, path=path, device=cam["edge_id"], epoch=row["epoch"])["pur"] == "publish"
    with pytest.raises(security.TokenError):  # bound to this camera's path
        verify_compact(ch["publish"]["ticket"], key, path="s" + "0" * 24, device=cam["edge_id"], epoch=row["epoch"])
    with pytest.raises(security.TokenError):  # and to this edge
        verify_compact(ch["publish"]["ticket"], key, path=path, device=str(uuid.uuid4()), epoch=row["epoch"])
    run(c.patch(f"/api/v1/cameras/{cam['camera_id']}", json={"forwarding_enabled": False}))
    d = run(cam["edge"].get("/edge/v1/desired", headers=cam["headers"])).json()
    assert "publish" not in d["recorders"][0]["channels"][0]


def test_internal_sync_requires_service_token_and_reflects_revocation(client, app_ctx, internal_client):
    c, _ = register_tenant(client, app_ctx["mailer"])
    cam = _paired_camera(c, client)
    key = app_ctx["settings"].keys["media_ticket"]
    path = media_path(uuid.UUID(cam["camera_id"]), key)
    assert run(internal_client.get("/internal/v1/media/sync")).status_code == 401
    assert run(internal_client.get("/internal/v1/media/sync", headers={"authorization": "Service wrong"})).status_code == 401
    auth = MEDIA_AUTH(app_ctx)
    sync = run(internal_client.get("/internal/v1/media/sync", headers=auth)).json()
    assert path in {p["path"] for p in sync["publish"]}
    view = run(c.post(f"/api/v1/cameras/{cam['camera_id']}/viewer-sessions")).json()
    # forwarding off: the path leaves the publish list and the open viewer session is ended (MediaRevocation)
    run(c.patch(f"/api/v1/cameras/{cam['camera_id']}", json={"forwarding_enabled": False}))
    sync = run(internal_client.get("/internal/v1/media/sync", headers=auth)).json()
    assert path not in {p["path"] for p in sync["publish"]}
    assert view["viewer_session_id"] in sync["viewer_ended"]
    # forwarding back on, then the edge is revoked: the path leaves the list again and viewers end with access_lost
    run(c.patch(f"/api/v1/cameras/{cam['camera_id']}", json={"forwarding_enabled": True}))
    view2 = run(c.post(f"/api/v1/cameras/{cam['camera_id']}/viewer-sessions")).json()
    assert path in {p["path"] for p in run(internal_client.get("/internal/v1/media/sync", headers=auth)).json()["publish"]}
    assert run(c.post(f"/api/v1/edges/{cam['edge_id']}/revoke")).status_code == 200
    sync = run(internal_client.get("/internal/v1/media/sync", headers=auth)).json()
    assert path not in {p["path"] for p in sync["publish"]} and view2["viewer_session_id"] in sync["viewer_ended"]


def test_viewer_sessions_are_private_to_their_member(client, app_ctx):
    a, _ = register_tenant(client, app_ctx["mailer"])
    b, _ = register_tenant(client, app_ctx["mailer"])
    cam = _paired_camera(a, client)
    v = run(a.post(f"/api/v1/cameras/{cam['camera_id']}/viewer-sessions")).json()
    assert run(b.post(f"/api/v1/cameras/{cam['camera_id']}/viewer-sessions")).status_code == 404
    assert run(b.delete(f"/api/v1/viewer-sessions/{v['viewer_session_id']}")).status_code == 404
    assert run(b.post(f"/api/v1/viewer-sessions/{v['viewer_session_id']}/renew")).status_code == 404
