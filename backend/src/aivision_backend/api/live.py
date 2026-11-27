"""Live view: media paths, typed media tickets and viewer sessions (MEDIA-B8-05/06, SEC-B19-09, D-028, D-149).

- A camera's media path is a keyed hash of its id, so paths reveal nothing about tenants or cameras.
- Tickets are compact JWS (typ mt+jwt, aud media) with a purpose (publish | view | ai) and the path they are bound to.
  The media agent verifies them locally with the media_ticket key (it has no database access).
- A viewer session row backs every view ticket, so ending the session (close, forwarding off, access loss) is visible
  to the media agent through /internal/v1/media/sync, which then kicks the WebRTC session.
"""
from __future__ import annotations

import hashlib
import hmac
import time
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Request

from aivision_backend.api.deps import Device, Principal, client_ip, require
from aivision_backend.api.devices import load_camera
from aivision_backend.core import audit, security
from aivision_backend.core.errors import ApiError
from aivision_contracts import timings

router = APIRouter()


def media_path(camera_id: uuid.UUID, key: bytes) -> str:
    return "s" + hmac.new(key, b"path:" + camera_id.bytes, hashlib.sha256).hexdigest()[:24]


def media_ticket(*, key: bytes, purpose: str, path: str, sub: uuid.UUID, tenant_id: uuid.UUID, ttl: int) -> tuple[str, int]:
    now = int(time.time())
    exp = now + ttl
    claims = {"aud": "media", "pur": purpose, "path": path, "sub": str(sub), "tid": str(tenant_id), "iat": now, "nbf": now - 5,
              "exp": exp, "jti": uuid.uuid4().hex}
    return security.sign(claims, key, typ="mt+jwt"), exp


def publish_info_factory(settings):
    """Builds the 'publish' block the edge receives in /edge/v1/desired for each forwarding camera."""
    key = settings.keys["media_ticket"]

    def publish(device: Device, cam) -> dict:
        path = media_path(cam["id"], key)
        exp = int(time.time()) + timings.PUBLISH_TICKET_TTL_S
        # compact form: RTSP clients (FFmpeg) keep user:password in a 128-byte buffer
        ticket = security.sign_compact(key, purpose="publish", path=path, exp=exp)
        return {"url": f"{settings.media_ingest_base}/{path}", "user": "pub", "ticket": ticket, "expires_at": exp}
    return publish


def _view_body(settings, session_id: uuid.UUID, path: str, ticket: str, expires_at: datetime) -> dict:
    return {"viewer_session_id": session_id, "whep_url": f"{settings.media_public_base}/{path}/whep", "token": ticket,
            "expires_at": expires_at, "ice": "loopback-dev" if not settings.production else "configured"}


@router.post("/cameras/{camera_id}/viewer-sessions", status_code=201)
async def create_viewer_session(camera_id: uuid.UUID, request: Request, p: Principal = Depends(require("live.view"))):
    settings = request.app.state.settings
    key = settings.keys["media_ticket"]
    expires = datetime.now(timezone.utc) + timedelta(seconds=timings.VIEW_TICKET_TTL_S)
    async with request.app.state.db.tx(p.tenant_id, p.user_id) as conn:
        cam = await load_camera(conn, p, camera_id)
        if not cam["forwarding_enabled"]:
            raise ApiError("forwarding_off")
        if not await conn.fetchval("""SELECT 1 FROM app.recorders r JOIN app.edge_devices e ON e.tenant_id = r.tenant_id AND e.id = r.edge_device_id
                                      WHERE r.id = $1 AND e.status = 'active'""", cam["recorder_id"]):
            raise ApiError("forwarding_off", "No active edge serves this camera.")
        sid = await conn.fetchval("""INSERT INTO app.viewer_sessions (tenant_id, camera_id, site_id, membership_id, expires_at, client_ip)
                                     VALUES (app.tenant_id(), $1, $2, $3, $4, $5) RETURNING id""",
                                  camera_id, cam["site_id"], p.membership_id, expires, audit.ip_or_none(client_ip(request)))
        await audit.record(conn, tenant_id=p.tenant_id, actor_kind="user", actor_id=p.user_id, action="live.view_started",
                           target_type="camera", target_id=camera_id, details={"viewer_session_id": str(sid)}, ip=client_ip(request))
    path = media_path(camera_id, key)
    ticket, _ = media_ticket(key=key, purpose="view", path=path, sub=sid, tenant_id=p.tenant_id, ttl=timings.VIEW_TICKET_TTL_S)
    return _view_body(settings, sid, path, ticket, expires)


async def _open_session(conn, p: Principal, session_id: uuid.UUID):
    row = await conn.fetchrow("""SELECT v.id, v.camera_id, v.ended_at FROM app.viewer_sessions v
                                 WHERE v.id = $1 AND v.membership_id = $2""", session_id, p.membership_id)
    if row is None:
        raise ApiError("not_found")
    return row


@router.post("/viewer-sessions/{viewer_session_id}/renew")
async def renew_viewer_session(viewer_session_id: uuid.UUID, request: Request, p: Principal = Depends(require("live.view"))):
    settings = request.app.state.settings
    key = settings.keys["media_ticket"]
    expires = datetime.now(timezone.utc) + timedelta(seconds=timings.VIEW_TICKET_TTL_S)
    async with request.app.state.db.tx(p.tenant_id, p.user_id) as conn:
        row = await _open_session(conn, p, viewer_session_id)
        if row["ended_at"] is not None:
            raise ApiError("conflict", "This viewer session has ended.")
        cam = await load_camera(conn, p, row["camera_id"])  # access is re-checked on every renewal
        if not cam["forwarding_enabled"]:
            await conn.execute("UPDATE app.viewer_sessions SET ended_at = now(), end_reason = 'forwarding_off' WHERE id = $1", viewer_session_id)
            raise ApiError("forwarding_off")
        await conn.execute("UPDATE app.viewer_sessions SET expires_at = $2 WHERE id = $1", viewer_session_id, expires)
    path = media_path(row["camera_id"], key)
    ticket, _ = media_ticket(key=key, purpose="view", path=path, sub=viewer_session_id, tenant_id=p.tenant_id, ttl=timings.VIEW_TICKET_TTL_S)
    return _view_body(settings, viewer_session_id, path, ticket, expires)


@router.delete("/viewer-sessions/{viewer_session_id}", status_code=204)
async def end_viewer_session(viewer_session_id: uuid.UUID, request: Request, p: Principal = Depends(require("live.view"))):
    async with request.app.state.db.tx(p.tenant_id, p.user_id) as conn:
        row = await _open_session(conn, p, viewer_session_id)
        if row["ended_at"] is None:
            await conn.execute("UPDATE app.viewer_sessions SET ended_at = now(), end_reason = 'closed' WHERE id = $1", viewer_session_id)
