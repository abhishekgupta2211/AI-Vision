"""AI configuration, event ingest from the worker (lease-bound tenant), events API, snapshots and notifications."""
from __future__ import annotations

import base64
import secrets
import struct
import uuid
import zlib
from datetime import datetime, timezone

import pytest

from aivision_backend.core import security
from conftest import run
from helpers import PASSPHRASE, register_tenant
from test_live import _paired_camera, internal_client  # noqa: F401  (fixture reuse)

ZONE = [[0.5, 0.0], [1.0, 0.0], [1.0, 1.0], [0.5, 1.0]]
PNG_SIG = bytes([0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A])


def tiny_png() -> bytes:
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    raw = b"\x00" + b"\xff\x00\x00" * 2
    return PNG_SIG + chunk(b"IHDR", struct.pack(">IIBBBBB", 2, 1, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


def _assignment(internal_client, settings, camera_id):
    auth = {"authorization": f"Service {settings.service_tokens['ai_worker']}"}
    items = run(internal_client.get("/internal/v1/ai/assignments", headers=auth)).json()["items"]
    return next((i for i in items if i["camera_id"] == camera_id), None), auth


def _event_body(item, **kw):
    body = {"lease": item["lease"], "occurred_at": datetime.now(timezone.utc).isoformat(), "peak_confidence": 0.87,
            "model_sha256": "427cc366d34e27ff7a03e2899b5e3671425c262ea2291f88bb942bc1cc70b0f7",
            "source_key": f"{item['camera_id']}:{secrets.token_hex(4)}", "details": {"boxes": [[1, 2, 3, 4, 0.87]]},
            "snapshot_png_b64": base64.b64encode(tiny_png()).decode()}
    body.update(kw)
    return body


def test_ai_config_validation_and_versioning(client, app_ctx):
    c, _ = register_tenant(client, app_ctx["mailer"])
    cam = _paired_camera(c, client)
    cid = cam["camera_id"]
    assert run(c.get(f"/api/v1/cameras/{cid}/ai")).json()["enabled"] is False
    nozone = run(c.request("PUT", f"/api/v1/cameras/{cid}/ai", json={"enabled": True, "module_key": "restricted_zone_intrusion"}))
    assert nozone.status_code == 422 and nozone.json()["errors"][0]["field"] == "zone"
    for bad in ([[0, 0], [1, 1]], [[0, 0], [2, 0], [0, 1]], [[0.1, 0.1], [0.1001, 0.1], [0.1, 0.1001]]):
        r = run(c.request("PUT", f"/api/v1/cameras/{cid}/ai", json={"enabled": True, "module_key": "restricted_zone_intrusion", "zone": bad}))
        assert r.status_code == 422, bad
    ok = run(c.request("PUT", f"/api/v1/cameras/{cid}/ai", json={"enabled": True, "module_key": "restricted_zone_intrusion", "zone": ZONE,
                                                                  "confidence": 0.6}))
    assert ok.status_code == 200 and ok.json()["config_version"] == 1 and ok.json()["confidence"] == 0.6
    again = run(c.request("PUT", f"/api/v1/cameras/{cid}/ai", json={"enabled": True, "module_key": "person_detection"}))
    assert again.json()["config_version"] == 2


def test_worker_ingest_events_snapshots_and_notifications(client, app_ctx, internal_client, admin_conn):  # noqa: F811
    c, s = register_tenant(client, app_ctx["mailer"])
    cam = _paired_camera(c, client)
    cid = cam["camera_id"]
    assert _assignment(internal_client, app_ctx["settings"], cid)[0] is None  # AI off: not in the work list
    run(c.request("PUT", f"/api/v1/cameras/{cid}/ai", json={"enabled": True, "module_key": "restricted_zone_intrusion", "zone": ZONE}))
    item, auth = _assignment(internal_client, app_ctx["settings"], cid)
    assert item and item["ticket"].startswith("c1.ai.") and len("ai:" + item["ticket"]) < 128 and item["zone"] == ZONE

    assert run(internal_client.post("/internal/v1/ai/events", json=_event_body(item))).status_code == 401  # needs the service token
    bad = run(internal_client.post("/internal/v1/ai/events", headers=auth, json=_event_body(item, lease="x" * 40)))
    assert bad.status_code == 401
    notpng = run(internal_client.post("/internal/v1/ai/events", headers=auth,
                                      json=_event_body(item, snapshot_png_b64=base64.b64encode(b"GIF89a....").decode())))
    assert notpng.status_code == 422
    body = _event_body(item)
    r = run(internal_client.post("/internal/v1/ai/events", headers=auth, json=body))
    assert r.status_code == 201 and r.json()["duplicate"] is False
    dup = run(internal_client.post("/internal/v1/ai/events", headers=auth, json=body))
    assert dup.json() == {"event_id": r.json()["event_id"], "duplicate": True}
    eid = r.json()["event_id"]

    events = run(c.get("/api/v1/events")).json()["items"]
    assert [e["id"] for e in events] == [eid]
    ev = events[0]
    assert ev["type"] == "zone_intrusion" and ev["severity"] == "high" and ev["has_snapshot"] and ev["camera_name"] == "Cam"
    assert "snapshot_key" not in run(c.get(f"/api/v1/events/{eid}")).json()
    snap = run(c.get(f"/api/v1/events/{eid}/snapshot"))
    assert snap.status_code == 200 and snap.headers["content-type"] == "image/png" and snap.body == tiny_png()
    assert "sandbox" in snap.headers["content-security-policy"]

    notes = run(c.get("/api/v1/notifications")).json()
    assert notes["unread"] == 1 and notes["items"][0]["event_id"] == eid and "Intrusion detected on Cam" in notes["items"][0]["title"]
    assert run(c.post("/api/v1/notifications/read", json={"all": True})).json()["marked"] == 1
    assert run(c.get("/api/v1/notifications")).json()["unread"] == 0

    assert run(c.post(f"/api/v1/events/{eid}/acknowledge")).json()["status"] == "acknowledged"
    assert run(c.post(f"/api/v1/events/{eid}/acknowledge")).json()["status"] == "acknowledged"  # idempotent
    assert run(c.post(f"/api/v1/events/{eid}/resolve")).json()["status"] == "resolved"
    assert run(c.post(f"/api/v1/events/{eid}/acknowledge")).status_code == 409
    assert run(c.get("/api/v1/events", params={"status": "open"})).json()["items"] == []

    # tampered evidence is refused, never served
    run(admin_conn.execute("UPDATE app.events SET snapshot_sha256 = $2 WHERE id = $1", uuid.UUID(eid), b"\x00" * 32))
    assert run(c.get(f"/api/v1/events/{eid}/snapshot")).status_code == 500

    # the viewer role sees events but not evidence (D-029)
    tenant = uuid.UUID(str(s["tenant"]["id"]))
    email = f"viewer-{secrets.token_hex(3)}@example.com"

    async def add_viewer():
        uid = await admin_conn.fetchval("INSERT INTO identity.users (email, email_normalized, display_name) VALUES ($1, $1, 'V') RETURNING id", email)
        await admin_conn.execute("INSERT INTO identity.user_credentials (user_id, password_hash) VALUES ($1, $2)", uid, security.hash_password(PASSPHRASE))
        await admin_conn.execute("INSERT INTO identity.memberships (tenant_id, user_id, role_key, scope_mode) VALUES ($1, $2, 'viewer', 'all')", tenant, uid)
    run(add_viewer())
    v = client()
    assert run(v.post("/api/v1/auth/login", json={"email": email, "password": PASSPHRASE})).status_code == 200
    assert len(run(v.get("/api/v1/events")).json()["items"]) == 1
    r = run(v.get(f"/api/v1/events/{eid}/snapshot"))
    assert r.status_code == 403 and r.json()["code"] == "forbidden"
    assert run(v.post(f"/api/v1/events/{eid}/acknowledge")).status_code == 403
    assert run(v.request("PUT", f"/api/v1/cameras/{cid}/ai", json={"enabled": False, "module_key": "person_detection"})).status_code == 403


def test_events_are_isolated_between_tenants(client, app_ctx, internal_client):  # noqa: F811
    a, _ = register_tenant(client, app_ctx["mailer"])
    b, _ = register_tenant(client, app_ctx["mailer"])
    cam = _paired_camera(a, client)
    run(a.request("PUT", f"/api/v1/cameras/{cam['camera_id']}/ai", json={"enabled": True, "module_key": "person_detection"}))
    item, auth = _assignment(internal_client, app_ctx["settings"], cam["camera_id"])
    eid = run(internal_client.post("/internal/v1/ai/events", headers=auth, json=_event_body(item))).json()["event_id"]
    assert run(b.get("/api/v1/events")).json()["items"] == []
    assert run(b.get("/api/v1/notifications")).json() == {"items": [], "unread": 0}
    for method, path in (("GET", f"/api/v1/events/{eid}"), ("GET", f"/api/v1/events/{eid}/snapshot"), ("POST", f"/api/v1/events/{eid}/acknowledge"),
                         ("GET", f"/api/v1/cameras/{cam['camera_id']}/ai")):
        r = run(b.request(method, path))
        assert r.status_code == 404, path
    assert run(b.post("/api/v1/notifications/read", json={"all": True})).json()["marked"] == 0
