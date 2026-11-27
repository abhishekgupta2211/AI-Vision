"""Edge gateway (/edge/v1): pairing, device tokens, heartbeat, desired state and recorder inventory (EDGE-B6, D-134).
No cookies and no CORS: devices authenticate with a short-lived dt+jwt obtained with their device secret."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from aivision_backend.api.deps import Device, client_ip, current_device, device_token
from aivision_backend.core import audit, security
from aivision_backend.core.errors import ApiError

router = APIRouter()

HEX64 = r"^[0-9a-f]{64}$"


class PairingStartIn(BaseModel):
    code: str = Field(min_length=8, max_length=16)
    device_name: str = Field(min_length=1, max_length=120)
    hostname: str = Field(default="", max_length=255)
    version: str = Field(default="", max_length=64)
    device_secret_sha256: str = Field(pattern=HEX64)


class PairingPollIn(BaseModel):
    pairing_id: uuid.UUID
    device_secret: str = Field(min_length=32, max_length=200)


class TokenIn(BaseModel):
    device_id: uuid.UUID
    device_secret: str = Field(min_length=32, max_length=200)


class HeartbeatIn(BaseModel):
    version: str = Field(default="", max_length=64)
    reported: dict = Field(default_factory=dict)


class RecorderIn(BaseModel):
    device_uid: str = Field(min_length=1, max_length=200)
    name: str = Field(min_length=1, max_length=120)
    adapter_key: str = Field(pattern=r"^(onvif|hikvision|dahua|generic_rtsp|mock)$")
    vendor: str | None = Field(default=None, max_length=120)
    model: str | None = Field(default=None, max_length=120)
    firmware: str | None = Field(default=None, max_length=120)
    host: str = Field(min_length=1, max_length=255)
    port: int = Field(ge=1, le=65535)


class ChannelIn(BaseModel):
    channel_key: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=120)
    input_kind: str = Field(default="unknown", pattern=r"^(analog|ip|unknown)$")
    codec: str | None = Field(default=None, max_length=32)
    width: int | None = Field(default=None, ge=16, le=16384)
    height: int | None = Field(default=None, ge=16, le=16384)
    fps: float | None = Field(default=None, ge=0, le=240)
    profile: str = Field(default="sub", pattern=r"^(main|sub)$")
    source_path: str | None = Field(default=None, max_length=255)


class ChannelsIn(BaseModel):
    channels: list[ChannelIn] = Field(max_length=128)


class StatusIn(BaseModel):
    status: str = Field(pattern=r"^(online|offline|auth_failed|unknown)$")
    channels: dict[str, str] = Field(default_factory=dict)


def _secret_hash(secret: str) -> bytes:
    return security.token_hash(secret)


@router.post("/pairing/start")
async def pairing_start(body: PairingStartIn, request: Request):
    match = security.new_match_code()
    async with request.app.state.db.tx() as conn:
        if not await conn.fetchval("SELECT authn.rate_hit($1, 600, 20)", f"pair:ip:{client_ip(request)}"):
            raise ApiError("rate_limited", headers={"Retry-After": "600"})
    async with request.app.state.db.tx() as conn:
        pid = await conn.fetchval("SELECT authn.edge_pairing_claim($1, $2, $3, $4, $5, $6, $7)",
                                  security.token_hash(security.normalize_pairing_code(body.code)), body.device_name, body.hostname,
                                  body.version, bytes.fromhex(body.device_secret_sha256), security.token_hash(match),
                                  audit.ip_or_none(client_ip(request)))
    # the edge shows the match code; the person pairing types it in the dashboard (D-134)
    return {"pairing_id": pid, "match_code": match}


@router.post("/pairing/poll")
async def pairing_poll(body: PairingPollIn, request: Request):
    async with request.app.state.db.tx() as conn:
        row = await conn.fetchrow("SELECT * FROM authn.edge_pairing_poll($1, $2)", body.pairing_id, _secret_hash(body.device_secret))
    if row is None:
        raise ApiError("not_found")
    return {"status": row["r_status"], "device_id": row["r_device_id"], "site_id": row["r_site_id"]}


@router.post("/oauth/token")
async def token(body: TokenIn, request: Request):
    async with request.app.state.db.tx() as conn:
        if not await conn.fetchval("SELECT authn.rate_hit($1, 300, 60)", f"token:ip:{client_ip(request)}"):
            raise ApiError("rate_limited", headers={"Retry-After": "300"})
    async with request.app.state.db.tx() as conn:
        row = await conn.fetchrow("SELECT * FROM authn.edge_device_auth($1, $2, $3)", body.device_id, _secret_hash(body.device_secret),
                                  audit.ip_or_none(client_ip(request)))
    if row is None:
        raise ApiError("unauthenticated")
    if row["r_status"] != "active":
        raise ApiError("device_revoked")
    tok, ttl = device_token(body.device_id, row["r_tenant_id"], request.app.state.settings.keys["device_token"])
    return {"access_token": tok, "token_type": "Bearer", "expires_in": ttl}


@router.post("/heartbeat")
async def heartbeat(body: HeartbeatIn, request: Request, d: Device = Depends(current_device)):
    async with request.app.state.db.tx(d.tenant_id) as conn:
        await conn.execute("""UPDATE app.edge_devices SET last_seen_at = now(), last_ip = $2, version = nullif($3, ''), reported = $4
                              WHERE id = $1""", d.device_id, audit.ip_or_none(client_ip(request)), body.version, body.reported)
        now = await conn.fetchval("SELECT now()")
    return {"server_time": now, "device_id": d.device_id}


@router.get("/desired")
async def desired(request: Request, d: Device = Depends(current_device)):
    """What the edge should do: the recorders it serves and, per camera, whether to forward it."""
    async with request.app.state.db.tx(d.tenant_id) as conn:
        recs = await conn.fetch("""SELECT id, device_uid, name, host, port, adapter_key FROM app.recorders
                                   WHERE edge_device_id = $1 AND deleted_at IS NULL ORDER BY name""", d.device_id)
        cams = await conn.fetch("""SELECT id, recorder_id, channel_key, source_path, profile, forwarding_enabled FROM app.camera_channels
                                   WHERE deleted_at IS NULL AND recorder_id = ANY($1::uuid[]) ORDER BY channel_key""", [r["id"] for r in recs])
    publish = getattr(request.app.state, "publish_info", None)  # set by the live/media module when it is enabled
    by_rec: dict = {r["id"]: {**dict(r), "channels": []} for r in recs}
    for c in cams:
        ch = dict(c)
        if publish and c["forwarding_enabled"]:
            ch["publish"] = publish(d, c)
        by_rec[c["recorder_id"]]["channels"].append(ch)
    return {"device_id": d.device_id, "site_id": d.site_id, "recorders": list(by_rec.values())}


@router.post("/recorders")
async def register_recorder(body: RecorderIn, request: Request, d: Device = Depends(current_device)):
    async with request.app.state.db.tx(d.tenant_id) as conn:
        row = await conn.fetchrow("""
            INSERT INTO app.recorders (tenant_id, site_id, edge_device_id, name, device_uid, adapter_key, vendor, model, firmware, host, port, status, last_seen_at)
            VALUES (app.tenant_id(), $1, $2, $3, $4, $5, $6, $7, $8, $9, $10, 'online', now())
            ON CONFLICT (tenant_id, site_id, device_uid) WHERE deleted_at IS NULL DO UPDATE
               SET edge_device_id = EXCLUDED.edge_device_id, vendor = EXCLUDED.vendor, model = EXCLUDED.model,
                   firmware = EXCLUDED.firmware, host = EXCLUDED.host, port = EXCLUDED.port, status = 'online',
                   last_seen_at = now(), updated_at = now()
            RETURNING id, (xmax = 0) AS created""",
            d.site_id, d.device_id, body.name, body.device_uid, body.adapter_key, body.vendor, body.model, body.firmware, body.host, body.port)
        if row["created"]:
            await audit.record(conn, tenant_id=d.tenant_id, actor_kind="device", actor_id=d.device_id, action="recorder.registered",
                               target_type="recorder", target_id=row["id"], details={"adapter": body.adapter_key}, ip=client_ip(request))
    return {"id": row["id"], "created": row["created"]}


async def _own_recorder(conn, d: Device, recorder_id: uuid.UUID) -> None:
    ok = await conn.fetchval("SELECT 1 FROM app.recorders WHERE id = $1 AND edge_device_id = $2 AND deleted_at IS NULL", recorder_id, d.device_id)
    if not ok:
        raise ApiError("not_found")


@router.post("/recorders/{recorder_id}/channels")
async def register_channels(recorder_id: uuid.UUID, body: ChannelsIn, request: Request, d: Device = Depends(current_device)):
    async with request.app.state.db.tx(d.tenant_id) as conn:
        await _own_recorder(conn, d, recorder_id)
        ids = []
        for ch in body.channels:
            cid = await conn.fetchval("""
                INSERT INTO app.camera_channels (tenant_id, site_id, recorder_id, channel_key, name, input_kind, codec, width, height, fps,
                                                 profile, source_path, status, last_seen_at)
                VALUES (app.tenant_id(), $1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, 'online', now())
                ON CONFLICT (tenant_id, recorder_id, channel_key) WHERE deleted_at IS NULL DO UPDATE
                   SET input_kind = EXCLUDED.input_kind, codec = EXCLUDED.codec, width = EXCLUDED.width, height = EXCLUDED.height,
                       fps = EXCLUDED.fps, profile = EXCLUDED.profile, source_path = EXCLUDED.source_path, status = 'online',
                       last_seen_at = now(), updated_at = now()
                RETURNING id""",
                d.site_id, recorder_id, ch.channel_key, ch.name, ch.input_kind, ch.codec, ch.width, ch.height, ch.fps, ch.profile, ch.source_path)
            ids.append(cid)
    return {"ids": ids}


@router.post("/recorders/{recorder_id}/status")
async def recorder_status(recorder_id: uuid.UUID, body: StatusIn, request: Request, d: Device = Depends(current_device)):
    async with request.app.state.db.tx(d.tenant_id) as conn:
        await _own_recorder(conn, d, recorder_id)
        await conn.execute("UPDATE app.recorders SET status = $2, last_seen_at = now(), updated_at = now() WHERE id = $1", recorder_id, body.status)
        for key, st in body.channels.items():
            if st in ("online", "offline", "stream_unavailable", "unknown"):
                await conn.execute("""UPDATE app.camera_channels SET status = $3, last_seen_at = CASE WHEN $3 = 'online' THEN now() ELSE last_seen_at END,
                                      updated_at = now() WHERE recorder_id = $1 AND channel_key = $2 AND deleted_at IS NULL""", recorder_id, key, st)
    return {"ok": True}
