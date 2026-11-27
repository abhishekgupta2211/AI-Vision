"""Device management for the dashboard: edge pairing, edge devices, recorders and cameras (P3/P5 core subset).
Edge-facing endpoints live in edge_gateway.py."""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field

from aivision_backend.api.deps import Principal, client_ip, require, scope_filter
from aivision_backend.api.sites import load_site
from aivision_backend.core import audit, security
from aivision_backend.core.errors import ApiError
from aivision_contracts import timings

router = APIRouter()

EDGE_COLS = "id, site_id, name, status, hostname, version, created_at, last_seen_at, revoked_at, revoked_reason"


def edge_view(row) -> dict:
    d = dict(row)
    seen = d.get("last_seen_at")
    online = seen is not None and (datetime.now(timezone.utc) - seen).total_seconds() <= timings.EDGE_OFFLINE_AFTER_S
    d["connection"] = "revoked" if d["status"] == "revoked" else ("online" if online else "offline")
    return d


class PairingConfirmIn(BaseModel):
    match_code: str = Field(pattern=r"^\d{6}$")
    name: str | None = Field(default=None, min_length=1, max_length=120)


class EdgePatch(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class CameraPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    forwarding_enabled: bool | None = None


# ------------------------------------------------------------------------------------------------- pairing

@router.post("/sites/{site_id}/edge-pairing-codes", status_code=201)
async def create_pairing_code(site_id: uuid.UUID, request: Request, response: Response, p: Principal = Depends(require("edge.pair"))):
    code = security.new_pairing_code()
    expires = datetime.now(timezone.utc) + timedelta(seconds=timings.PAIRING_CODE_TTL_S)
    async with request.app.state.db.tx(p.tenant_id, p.user_id) as conn:
        await load_site(conn, p, site_id)
        pid = await conn.fetchval("""INSERT INTO app.edge_pairing_tokens (tenant_id, site_id, code_hash, created_by, expires_at)
                                     VALUES (app.tenant_id(), $1, $2, $3, $4) RETURNING id""",
                                  site_id, security.token_hash(security.normalize_pairing_code(code)), p.membership_id, expires)
        await audit.record(conn, tenant_id=p.tenant_id, actor_kind="user", actor_id=p.user_id, action="edge.pairing_code_created",
                           target_type="pairing", target_id=pid, details={"site_id": str(site_id)}, ip=client_ip(request))
    response.headers["Cache-Control"] = "no-store"  # one-time secret response (D-226): never cached or replayed
    return {"pairing_id": pid, "code": code, "expires_at": expires}


@router.get("/edge-pairings")
async def list_pairings(request: Request, p: Principal = Depends(require("edge.read"))):
    where, args = scope_filter(p, "site_id", 1)
    async with request.app.state.db.tx(p.tenant_id, p.user_id) as conn:
        rows = await conn.fetch(f"""SELECT id, site_id, status, device_name, device_hostname, device_version, created_at,
                                           expires_at, claimed_at, confirmed_at, device_id, confirm_failures
                                    FROM app.edge_pairing_tokens
                                    WHERE {where} AND status IN ('pending', 'claimed') AND expires_at > now() - interval '1 hour'
                                    ORDER BY created_at DESC""", *args)
    return {"items": [dict(r) for r in rows]}


async def _load_pairing(conn, p: Principal, pairing_id: uuid.UUID):
    where, args = scope_filter(p, "site_id", 2)
    row = await conn.fetchrow(f"SELECT id, site_id, status FROM app.edge_pairing_tokens WHERE id = $1 AND {where}", pairing_id, *args)
    if row is None:
        raise ApiError("not_found")
    return row


@router.post("/edge-pairings/{pairing_id}/confirm", status_code=201)
async def confirm_pairing(pairing_id: uuid.UUID, body: PairingConfirmIn, request: Request, p: Principal = Depends(require("edge.pair"))):
    async with request.app.state.db.tx(p.tenant_id, p.user_id) as conn:
        await _load_pairing(conn, p, pairing_id)
        r = await conn.fetchrow("SELECT * FROM authn.edge_pairing_confirm($1, $2, $3)", pairing_id,
                                security.token_hash(body.match_code), body.name or "")
        result = r["r_result"]
        if result == "ok":
            await audit.record(conn, tenant_id=p.tenant_id, actor_kind="user", actor_id=p.user_id, action="edge.paired",
                               target_type="edge", target_id=r["r_device_id"], details={"pairing_id": str(pairing_id)}, ip=client_ip(request))
            row = await conn.fetchrow(f"SELECT {EDGE_COLS} FROM app.edge_devices WHERE id = $1", r["r_device_id"])
        elif result in ("mismatch", "rejected"):
            await audit.record(conn, tenant_id=p.tenant_id, actor_kind="user", actor_id=p.user_id,
                               action="edge.pairing_confirm_failed", target_type="pairing", target_id=pairing_id,
                               details={"result": result}, ip=client_ip(request))
    # the failure counter must commit, so the error is raised after the transaction
    if result == "ok":
        return edge_view(row)
    if result == "mismatch":
        raise ApiError("match_code_mismatch")
    if result == "rejected":
        raise ApiError("pairing_rejected")
    if result == "not_found":
        raise ApiError("not_found")
    raise ApiError("conflict", "This pairing is not waiting for confirmation.")


@router.post("/edge-pairings/{pairing_id}/cancel", status_code=204)
async def cancel_pairing(pairing_id: uuid.UUID, request: Request, p: Principal = Depends(require("edge.pair"))):
    async with request.app.state.db.tx(p.tenant_id, p.user_id) as conn:
        row = await _load_pairing(conn, p, pairing_id)
        if row["status"] not in ("pending", "claimed"):
            raise ApiError("conflict", "This pairing can no longer be cancelled.")
        await conn.execute("UPDATE app.edge_pairing_tokens SET status = 'cancelled' WHERE id = $1", pairing_id)
        await audit.record(conn, tenant_id=p.tenant_id, actor_kind="user", actor_id=p.user_id, action="edge.pairing_cancelled",
                           target_type="pairing", target_id=pairing_id, ip=client_ip(request))


# ------------------------------------------------------------------------------------------------- edges

@router.get("/edges")
async def list_edges(request: Request, p: Principal = Depends(require("edge.read"))):
    where, args = scope_filter(p, "site_id", 1)
    async with request.app.state.db.tx(p.tenant_id, p.user_id) as conn:
        rows = await conn.fetch(f"SELECT {EDGE_COLS} FROM app.edge_devices WHERE {where} ORDER BY created_at DESC", *args)
    return {"items": [edge_view(r) for r in rows]}


async def _load_edge(conn, p: Principal, edge_id: uuid.UUID):
    where, args = scope_filter(p, "site_id", 2)
    row = await conn.fetchrow(f"SELECT {EDGE_COLS}, reported FROM app.edge_devices WHERE id = $1 AND {where}", edge_id, *args)
    if row is None:
        raise ApiError("not_found")
    return row


@router.get("/edges/{edge_id}")
async def get_edge(edge_id: uuid.UUID, request: Request, p: Principal = Depends(require("edge.read"))):
    async with request.app.state.db.tx(p.tenant_id, p.user_id) as conn:
        return edge_view(await _load_edge(conn, p, edge_id))


@router.patch("/edges/{edge_id}")
async def rename_edge(edge_id: uuid.UUID, body: EdgePatch, request: Request, p: Principal = Depends(require("edge.manage"))):
    async with request.app.state.db.tx(p.tenant_id, p.user_id) as conn:
        await _load_edge(conn, p, edge_id)
        row = await conn.fetchrow(f"UPDATE app.edge_devices SET name = $2 WHERE id = $1 RETURNING {EDGE_COLS}", edge_id, body.name.strip())
        await audit.record(conn, tenant_id=p.tenant_id, actor_kind="user", actor_id=p.user_id, action="edge.renamed",
                           target_type="edge", target_id=edge_id, ip=client_ip(request))
    return edge_view(row)


@router.post("/edges/{edge_id}/revoke")
async def revoke_edge(edge_id: uuid.UUID, request: Request, p: Principal = Depends(require("edge.revoke"))):
    async with request.app.state.db.tx(p.tenant_id, p.user_id) as conn:
        current = await _load_edge(conn, p, edge_id)
        if current["status"] == "revoked":
            return edge_view(current)
        row = await conn.fetchrow(f"""UPDATE app.edge_devices SET status = 'revoked', revoked_at = now(), revoked_reason = 'user'
                                      WHERE id = $1 RETURNING {EDGE_COLS}""", edge_id)
        # recorders served by the device lose their edge; forwarding stops for their cameras
        await conn.execute("""UPDATE app.viewer_sessions v SET ended_at = now(), end_reason = 'access_lost'
                              FROM app.camera_channels c JOIN app.recorders r ON r.tenant_id = c.tenant_id AND r.id = c.recorder_id
                              WHERE v.camera_id = c.id AND v.tenant_id = c.tenant_id AND r.edge_device_id = $1 AND v.ended_at IS NULL""", edge_id)
        await conn.execute("UPDATE app.recorders SET edge_device_id = NULL, status = 'unknown', updated_at = now() WHERE edge_device_id = $1", edge_id)
        await audit.record(conn, tenant_id=p.tenant_id, actor_kind="user", actor_id=p.user_id, action="edge.revoked",
                           target_type="edge", target_id=edge_id, ip=client_ip(request))
    return edge_view(row)


# ------------------------------------------------------------------------------------------------- recorders and cameras

REC_COLS = "id, site_id, edge_device_id, name, device_uid, adapter_key, vendor, model, firmware, host, port, status, last_seen_at, created_at"
CAM_COLS = ("c.id, c.site_id, c.recorder_id, c.channel_key, c.name, c.input_kind, c.forwarding_enabled, c.status, c.codec, c.width, "
            "c.height, c.fps, c.profile, c.last_seen_at, c.created_at")


@router.get("/recorders")
async def list_recorders(request: Request, p: Principal = Depends(require("recorder.read"))):
    where, args = scope_filter(p, "site_id", 1)
    async with request.app.state.db.tx(p.tenant_id, p.user_id) as conn:
        rows = await conn.fetch(f"SELECT {REC_COLS} FROM app.recorders WHERE deleted_at IS NULL AND {where} ORDER BY name", *args)
    return {"items": [dict(r) for r in rows]}


@router.get("/recorders/{recorder_id}")
async def get_recorder(recorder_id: uuid.UUID, request: Request, p: Principal = Depends(require("recorder.read"))):
    where, args = scope_filter(p, "site_id", 2)
    async with request.app.state.db.tx(p.tenant_id, p.user_id) as conn:
        row = await conn.fetchrow(f"SELECT {REC_COLS} FROM app.recorders WHERE id = $1 AND deleted_at IS NULL AND {where}", recorder_id, *args)
        if row is None:
            raise ApiError("not_found")
        cams = await conn.fetch(f"SELECT {CAM_COLS} FROM app.camera_channels c WHERE c.recorder_id = $1 AND c.deleted_at IS NULL ORDER BY c.channel_key", recorder_id)
    return {**dict(row), "channels": [dict(c) for c in cams]}


@router.get("/cameras")
async def list_cameras(request: Request, p: Principal = Depends(require("camera.read"))):
    where, args = scope_filter(p, "c.site_id", 1)
    async with request.app.state.db.tx(p.tenant_id, p.user_id) as conn:
        rows = await conn.fetch(f"""SELECT {CAM_COLS}, r.name AS recorder_name FROM app.camera_channels c
                                    JOIN app.recorders r ON r.tenant_id = c.tenant_id AND r.id = c.recorder_id
                                    WHERE c.deleted_at IS NULL AND {where} ORDER BY r.name, c.channel_key""", *args)
    return {"items": [dict(r) for r in rows]}


async def load_camera(conn, p: Principal, camera_id: uuid.UUID) -> dict:
    where, args = scope_filter(p, "c.site_id", 2)
    row = await conn.fetchrow(f"SELECT {CAM_COLS} FROM app.camera_channels c WHERE c.id = $1 AND c.deleted_at IS NULL AND {where}",
                              camera_id, *args)
    if row is None:
        raise ApiError("not_found")
    return dict(row)


@router.get("/cameras/{camera_id}")
async def get_camera(camera_id: uuid.UUID, request: Request, p: Principal = Depends(require("camera.read"))):
    async with request.app.state.db.tx(p.tenant_id, p.user_id) as conn:
        return await load_camera(conn, p, camera_id)


@router.patch("/cameras/{camera_id}")
async def update_camera(camera_id: uuid.UUID, body: CameraPatch, request: Request, p: Principal = Depends(require("camera.manage"))):
    changes = body.model_dump(exclude_unset=True, exclude_none=True)
    async with request.app.state.db.tx(p.tenant_id, p.user_id) as conn:
        current = await load_camera(conn, p, camera_id)
        if not changes:
            return current
        cols = list(changes)
        sets = ", ".join(f"{c} = ${i + 2}" for i, c in enumerate(cols))
        await conn.execute(f"UPDATE app.camera_channels SET {sets}, updated_at = now() WHERE id = $1", camera_id, *[changes[c] for c in cols])
        if changes.get("forwarding_enabled") is False:  # MediaRevocation: open viewers lose the stream (D-028)
            await conn.execute("""UPDATE app.viewer_sessions SET ended_at = now(), end_reason = 'forwarding_off'
                                  WHERE camera_id = $1 AND ended_at IS NULL""", camera_id)
        await audit.record(conn, tenant_id=p.tenant_id, actor_kind="user", actor_id=p.user_id, action="camera.updated",
                           target_type="camera", target_id=camera_id, details=changes, ip=client_ip(request))
        return await load_camera(conn, p, camera_id)
