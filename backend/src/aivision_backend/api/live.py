"""Live view: media paths, typed media tickets and viewer sessions (MEDIA-B8-05/06, SEC-B19-09, D-028, D-149).

- A camera's media path is a keyed hash of its id, so paths reveal nothing about tenants or cameras.
- Tickets are compact JWS (typ mt+jwt, aud media) with a purpose (publish | view | ai) and the path they are bound to.
  The media agent verifies them locally with the media_ticket key (it has no database access).
- Publish tickets (compact form for FFmpeg) are also bound to the edge device that serves the camera and to the camera's
  publish epoch, which moves on revoke, recorder reassignment and forwarding changes (D-019, D-149 assignment epoch).
- A viewer session row backs every view ticket and remembers the login session that opened it, so ending the session
  (close, logout, session revoke, forwarding off, access loss, expiry without renewal) is visible to the media agent
  through /internal/v1/media/sync, which then kicks the WebRTC session.
- Renew and close are bound to that login session (security review AUTHZ-3): another login session, even of the same
  user, gets the same 404 as a missing id, so it can neither keep a viewer alive nor end it.
- Expiry has a VIEWER_EXPIRY_GRACE_S grace: authn.media_sync (0012) reports a viewer that stopped renewing only that long
  after expires_at, and renew still accepts it within the same grace (a renewal that lands a few seconds late).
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

# Must equal the interval in authn.media_sync (migration 0012): a late renewal within it still works, and the media agent
# kicks a viewer that stopped renewing only after it.
VIEWER_EXPIRY_GRACE_S = 10


def media_path(camera_id: uuid.UUID, key: bytes) -> str:
    return "s" + hmac.new(key, b"path:" + camera_id.bytes, hashlib.sha256).hexdigest()[:24]


def media_ticket(*, key: bytes, purpose: str, path: str, sub: uuid.UUID, tenant_id: uuid.UUID, ttl: int) -> tuple[str, int]:
    now = int(time.time())
    exp = now + ttl
    claims = {"aud": "media", "pur": purpose, "path": path, "sub": str(sub), "tid": str(tenant_id), "iat": now, "nbf": now - 5,
              "exp": exp, "jti": uuid.uuid4().hex}
    return security.sign(claims, key, typ="mt+jwt"), exp


def publish_info_factory(settings):
    """Builds the 'publish' block the edge receives in /edge/v1/desired for each forwarding camera. `cam` must carry the
    camera's id and publish_epoch; the edge asking is the recorder's assigned edge (desired lists only its recorders)."""
    key = settings.keys["media_ticket"]

    def publish(device: Device, cam) -> dict:
        path = media_path(cam["id"], key)
        exp = int(time.time()) + timings.PUBLISH_TICKET_TTL_S
        # compact form: RTSP clients (FFmpeg) keep user:password in a 128-byte buffer
        ticket = security.sign_compact(key, purpose="publish", path=path, exp=exp, device=device.device_id, epoch=cam["publish_epoch"])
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
        # auth_session_id: logout or revoking this login session ends the viewer session too (D-028, trigger in 0010)
        sid = await conn.fetchval("""INSERT INTO app.viewer_sessions (tenant_id, camera_id, site_id, membership_id, auth_session_id, expires_at, client_ip)
                                     VALUES (app.tenant_id(), $1, $2, $3, $4, $5, $6) RETURNING id""",
                                  camera_id, cam["site_id"], p.membership_id, p.session_id, expires, audit.ip_or_none(client_ip(request)))
        await audit.record(conn, tenant_id=p.tenant_id, actor_kind="user", actor_id=p.user_id, action="live.view_started",
                           target_type="camera", target_id=camera_id, details={"viewer_session_id": str(sid)}, ip=client_ip(request))
    path = media_path(camera_id, key)
    ticket, _ = media_ticket(key=key, purpose="view", path=path, sub=sid, tenant_id=p.tenant_id, ttl=timings.VIEW_TICKET_TTL_S)
    return _view_body(settings, sid, path, ticket, expires)


async def _open_session(conn, p: Principal, session_id: uuid.UUID):
    """The caller's own viewer session: same membership AND the login session that opened it (AUTHZ-3, D-028). Anything
    else, including a row with no login session recorded, is the same 404 as a missing id."""
    row = await conn.fetchrow("""SELECT v.id, v.camera_id, v.ended_at, v.expires_at <= now() - make_interval(secs => $4) AS expired
                                 FROM app.viewer_sessions v
                                 WHERE v.id = $1 AND v.membership_id = $2 AND v.auth_session_id = $3""",
                              session_id, p.membership_id, p.session_id, float(VIEWER_EXPIRY_GRACE_S))
    if row is None:
        raise ApiError("not_found")
    return row


@router.post("/viewer-sessions/{viewer_session_id}/renew")
async def renew_viewer_session(viewer_session_id: uuid.UUID, request: Request, p: Principal = Depends(require("live.view"))):
    settings = request.app.state.settings
    key = settings.keys["media_ticket"]
    expires = datetime.now(timezone.utc) + timedelta(seconds=timings.VIEW_TICKET_TTL_S)
    end_with = failure = None
    async with request.app.state.db.tx(p.tenant_id, p.user_id) as conn:
        row = await _open_session(conn, p, viewer_session_id)
        if row["ended_at"] is not None:
            raise ApiError("conflict", "This viewer session has ended.")
        if row["expired"]:  # not renewed within the grace: it ended at expires_at (MED-02), a new session is needed
            end_with, failure = "expired", ApiError("conflict", "This viewer session has ended.")
        else:
            try:
                cam = await load_camera(conn, p, row["camera_id"])  # access is re-checked on every renewal
            except ApiError as exc:
                if exc.code != "not_found":
                    raise
                end_with, failure = "access_lost", exc
            else:
                if not cam["forwarding_enabled"]:
                    end_with, failure = "forwarding_off", ApiError("forwarding_off")
        if end_with:
            # recorded in this transaction, which commits; the error is raised after it (a raise inside would roll back)
            await conn.execute("""UPDATE app.viewer_sessions SET ended_at = CASE WHEN $2 = 'expired' THEN expires_at ELSE now() END,
                                         end_reason = $2 WHERE id = $1 AND ended_at IS NULL""", viewer_session_id, end_with)
        else:
            await conn.execute("UPDATE app.viewer_sessions SET expires_at = $2 WHERE id = $1", viewer_session_id, expires)
    if failure:
        raise failure
    path = media_path(row["camera_id"], key)
    ticket, _ = media_ticket(key=key, purpose="view", path=path, sub=viewer_session_id, tenant_id=p.tenant_id, ttl=timings.VIEW_TICKET_TTL_S)
    return _view_body(settings, viewer_session_id, path, ticket, expires)


@router.delete("/viewer-sessions/{viewer_session_id}", status_code=204)
async def end_viewer_session(viewer_session_id: uuid.UUID, request: Request, p: Principal = Depends(require("live.view"))):
    async with request.app.state.db.tx(p.tenant_id, p.user_id) as conn:
        row = await _open_session(conn, p, viewer_session_id)
        if row["ended_at"] is None:
            await conn.execute("UPDATE app.viewer_sessions SET ended_at = now(), end_reason = 'closed' WHERE id = $1", viewer_session_id)
