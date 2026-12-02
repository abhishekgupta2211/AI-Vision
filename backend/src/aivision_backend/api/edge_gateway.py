"""Edge gateway (/edge/v1): pairing, device tokens, heartbeat, desired state and recorder inventory (EDGE-B6, D-134).
No cookies and no CORS: devices authenticate with a short-lived dt+jwt obtained with their device secret.

Edge reports are bounded below the 256 KiB transport cap (security review ACI-07): the heartbeat's reported state is
stored only when it is at most REPORTED_MAX_BYTES of JSON that jsonb can hold, and a recorder status names at most 128
channels, written with one statement.

A heartbeat is never refused for its reported state (round-2 verification): the cap used to answer 422, so an edge whose
report outgrew it (large recorders, long error strings, typically during a recorder outage) stopped updating
last_seen_at and showed as offline while it kept working. Now liveness and version are always recorded, and an
oversize or unstorable report is replaced by a small marker ({"_dropped": {"reason", "bytes", "limit"}}) and logged.

Recorder adoption: an edge paired before the recorder lost its edge gets 409 recorder_owned_by_other_edge with reason
'paired_before_unowned' and a detail saying to pair the edge again (docs/deployment/client-address-and-keys.md,
section "Replacing an edge device": revoke the old edge first, then pair the replacement)."""
from __future__ import annotations

import json
import logging
import math
import re
import time
import uuid

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field, field_validator

from aivision_backend.api.deps import Device, client_ip, current_device, device_token
from aivision_backend.core import audit, security
from aivision_backend.core.errors import ApiError

router = APIRouter()
log = logging.getLogger("aivision.api.edge")

HEX64 = r"^[0-9a-f]{64}$"
# The Edge Connector's state (agent.reported_state) at the largest inventory the API accepts (8 recorders x 128
# channels, the longest status word, 64-character channel keys, a 1 KiB error per recorder, 32 forwarded streams) is
# about 104 KiB of compact JSON; half the 256 KiB transport cap leaves room for it. Larger reports become a marker.
REPORTED_MAX_BYTES = 128 * 1024
DROPPED_KEY = "_dropped"
DROPPED_WARN_EVERY_S = 600          # per edge device
_dropped_warned: dict[uuid.UUID, float] = {}
_UNSTORABLE_TEXT = re.compile("[\x00\ud800-\udfff]")  # jsonb refuses NUL; a lone surrogate cannot be UTF-8 at all
STATUS_MAX_CHANNELS = 128           # same cap as ChannelsIn
CHANNEL_STATUSES = ("online", "offline", "stream_unavailable", "unknown")
# Refused takeovers are audited at most this often per device; the 409 is answered every time (security review AUTHZ-5)
TAKEOVER_AUDIT_RULE = (3600, 10)
PAIRED_BEFORE_UNOWNED_DETAIL = ("This edge device was paired before the recorder lost its previous edge device, so it may not "
                                "adopt it. Pair this edge device again to adopt the recorder.")


def _no_control_chars(v: str) -> bool:
    return not any(ord(ch) < 32 or ord(ch) == 127 for ch in v)


def reported_problem(v: dict) -> tuple[str | None, int]:
    """(why the reported state cannot be stored, its size in bytes of compact UTF-8 JSON). Keys and values are walked
    iteratively and tested for NUL and lone surrogates directly, so an escaped backslash followed by 'u0000' in a
    legitimate string (a Windows path, an error text) is not mistaken for a NUL."""
    stack: list = [v]
    while stack:
        node = stack.pop()
        if isinstance(node, dict):
            stack.extend(node.keys())
            stack.extend(node.values())
        elif isinstance(node, list):
            stack.extend(node)
        elif isinstance(node, str):
            if _UNSTORABLE_TEXT.search(node):
                return "unstorable_text", 0
        elif isinstance(node, float) and not math.isfinite(node):
            return "not_json", 0
    try:
        size = len(json.dumps(v, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8"))
    except (ValueError, TypeError, RecursionError):
        return "not_json", 0
    if size > REPORTED_MAX_BYTES:
        return "too_large", size
    return None, size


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

    @field_validator("reported")
    @classmethod
    def _bounded(cls, v: dict) -> dict:
        """Stored only when it is at most REPORTED_MAX_BYTES of compact UTF-8 JSON that jsonb can hold (no NaN or
        Infinity, no NUL, no lone surrogate); otherwise replaced by a marker, never refused (see the module notes)."""
        problem, size = reported_problem(v)
        if problem:
            return {DROPPED_KEY: {"reason": problem, "bytes": size, "limit": REPORTED_MAX_BYTES}}
        return v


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
    # keys are channel keys (1-64 characters, as app.camera_channels allows); values are short status words. Unknown
    # status words are ignored, as before; unknown channel keys simply match no row.
    channels: dict[str, str] = Field(default_factory=dict, max_length=STATUS_MAX_CHANNELS)

    @field_validator("channels")
    @classmethod
    def _bounded(cls, v: dict[str, str]) -> dict[str, str]:
        for key, st in v.items():
            if not 1 <= len(key) <= 64 or not _no_control_chars(key):
                raise ValueError("channel keys must be 1-64 printable characters")
            if len(st) > 32:
                raise ValueError("channel status values must be at most 32 characters")
        return v


def _secret_hash(secret: str) -> bytes:
    return security.token_hash(secret)


@router.post("/pairing/start")
async def pairing_start(body: PairingStartIn, request: Request):
    match = security.new_match_code()
    async with request.app.state.db.tx() as conn:
        if not await conn.fetchval("SELECT authn.rate_hit($1, 600, 20)", f"pair:ip:{security.rate_subject(client_ip(request))}"):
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
        if not await conn.fetchval("SELECT authn.rate_hit($1, 300, 60)", f"token:ip:{security.rate_subject(client_ip(request))}"):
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
    dropped = body.reported.get(DROPPED_KEY) if len(body.reported) == 1 else None
    if isinstance(dropped, dict):
        last = _dropped_warned.get(d.device_id)
        if last is None or time.monotonic() - last >= DROPPED_WARN_EVERY_S:
            _dropped_warned[d.device_id] = time.monotonic()
            log.warning("edge %s: reported state not stored (%s, %s bytes, limit %s); heartbeat recorded", d.device_id,
                        dropped.get("reason"), dropped.get("bytes"), REPORTED_MAX_BYTES)
    return {"server_time": now, "device_id": d.device_id}


@router.get("/desired")
async def desired(request: Request, d: Device = Depends(current_device)):
    """What the edge should do: the recorders it serves and, per camera, whether to forward it."""
    async with request.app.state.db.tx(d.tenant_id) as conn:
        recs = await conn.fetch("""SELECT id, device_uid, name, host, port, adapter_key FROM app.recorders
                                   WHERE edge_device_id = $1 AND deleted_at IS NULL ORDER BY name""", d.device_id)
        cams = await conn.fetch("""SELECT id, recorder_id, channel_key, source_path, profile, forwarding_enabled, publish_epoch
                                   FROM app.camera_channels
                                   WHERE deleted_at IS NULL AND recorder_id = ANY($1::uuid[]) ORDER BY channel_key""", [r["id"] for r in recs])
    publish = getattr(request.app.state, "publish_info", None)  # set by the live/media module when it is enabled
    by_rec: dict = {r["id"]: {**dict(r), "channels": []} for r in recs}
    for c in cams:
        ch = dict(c)
        ch.pop("publish_epoch")  # bound into the publish ticket; the edge has no use for the number itself
        if publish and c["forwarding_enabled"]:
            ch["publish"] = publish(d, c)
        by_rec[c["recorder_id"]]["channels"].append(ch)
    return {"device_id": d.device_id, "site_id": d.site_id, "recorders": list(by_rec.values())}


@router.post("/recorders")
async def register_recorder(body: RecorderIn, request: Request, d: Device = Depends(current_device)):
    """Register or refresh a recorder of this edge's site. A recorder that another active edge serves is refused with
    409 recorder_owned_by_other_edge (EDG-06). One without an edge (its edge was revoked) is adopted only by an edge that
    was paired after the recorder lost its edge (recorders.unowned_at, 0012), so an older edge at the site cannot win the
    adoption race when the owner revokes the recorder's edge (AUTHZ-5 item 3): the replacement is paired after the revoke.
    Adoption moves the cameras to a new publish epoch (trigger in 0010) so the old edge's publish tickets stop working."""
    async with request.app.state.db.tx(d.tenant_id) as conn:
        paired_at = await conn.fetchval("SELECT created_at FROM app.edge_devices WHERE id = $1", d.device_id)
        old = await conn.fetchrow("""SELECT id, edge_device_id, host, port FROM app.recorders
                                     WHERE site_id = $1 AND device_uid = $2 AND deleted_at IS NULL FOR UPDATE""", d.site_id, body.device_uid)
        row = await conn.fetchrow("""
            INSERT INTO app.recorders (tenant_id, site_id, edge_device_id, name, device_uid, adapter_key, vendor, model, firmware, host, port, status, last_seen_at)
            VALUES (app.tenant_id(), $1, $2, $3, $4, $5, $6, $7, $8, $9, $10, 'online', now())
            ON CONFLICT (tenant_id, site_id, device_uid) WHERE deleted_at IS NULL DO UPDATE
               SET edge_device_id = EXCLUDED.edge_device_id, vendor = EXCLUDED.vendor, model = EXCLUDED.model,
                   firmware = EXCLUDED.firmware, host = EXCLUDED.host, port = EXCLUDED.port, status = 'online',
                   last_seen_at = now(), updated_at = now()
             WHERE app.recorders.edge_device_id = EXCLUDED.edge_device_id
                OR (app.recorders.edge_device_id IS NULL AND app.recorders.unowned_at < $11)
            RETURNING id, (xmax = 0) AS created""",
            d.site_id, d.device_id, body.name, body.device_uid, body.adapter_key, body.vendor, body.model, body.firmware, body.host, body.port,
            paired_at)
        ip = client_ip(request)
        refusal = None
        if row is None:
            # the conflicting row belongs to another edge, or lost its edge before this edge was paired: nothing changed.
            # The attempt is audited (at most TAKEOVER_AUDIT_RULE per device, so a looping edge cannot flood the audit
            # log), then refused. old is None only if another edge inserted the row after our SELECT: owned elsewhere.
            owner = old["edge_device_id"] if old else None
            refusal = "paired_before_unowned" if old is not None and owner is None else "owned_by_other_edge"
            window_s, max_hits = TAKEOVER_AUDIT_RULE
            if await conn.fetchval("SELECT authn.rate_hit($1, $2::integer, $3::integer)", f"edge:takeover_audit:{d.device_id}", window_s, max_hits):
                await audit.record(conn, tenant_id=d.tenant_id, actor_kind="device", actor_id=d.device_id, action="recorder.takeover_refused",
                                   target_type="recorder", target_id=old["id"] if old else None,
                                   details={"owner": str(owner) if owner else None, "reason": refusal}, ip=ip)
        elif row["created"]:
            await audit.record(conn, tenant_id=d.tenant_id, actor_kind="device", actor_id=d.device_id, action="recorder.registered",
                               target_type="recorder", target_id=row["id"], details={"adapter": body.adapter_key}, ip=ip)
        elif old is not None:
            if old["edge_device_id"] is None:
                await audit.record(conn, tenant_id=d.tenant_id, actor_kind="device", actor_id=d.device_id, action="recorder.adopted",
                                   target_type="recorder", target_id=row["id"], details={"from": None, "to": str(d.device_id)}, ip=ip)
            if (old["host"], old["port"]) != (body.host, body.port):
                await audit.record(conn, tenant_id=d.tenant_id, actor_kind="device", actor_id=d.device_id, action="recorder.updated",
                                   target_type="recorder", target_id=row["id"],
                                   details={"host": [old["host"], body.host], "port": [old["port"], body.port]}, ip=ip)
    if row is None:  # raised after the transaction, so the audit row above commits
        if refusal == "paired_before_unowned":
            raise ApiError("recorder_owned_by_other_edge", PAIRED_BEFORE_UNOWNED_DETAIL, extra={"reason": refusal})
        raise ApiError("recorder_owned_by_other_edge", extra={"reason": refusal})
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
        known = [(key, st) for key, st in body.channels.items() if st in CHANNEL_STATUSES]
        if known:  # one statement for every channel (ACI-07), not one UPDATE per key
            await conn.execute("""UPDATE app.camera_channels c
                                     SET status = u.st, last_seen_at = CASE WHEN u.st = 'online' THEN now() ELSE c.last_seen_at END,
                                         updated_at = now()
                                    FROM unnest($2::text[], $3::text[]) AS u(k, st)
                                   WHERE c.recorder_id = $1 AND c.channel_key = u.k AND c.deleted_at IS NULL""",
                               recorder_id, [k for k, _ in known], [st for _, st in known])
    return {"ok": True}
