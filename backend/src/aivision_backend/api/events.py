"""AI configuration per camera, events, snapshots and in-app notifications (AI-B12 core, OPS-B14, OPS-B15-2)."""
from __future__ import annotations

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field, field_validator

from aivision_backend.api.deps import Principal, client_ip, require, scope_filter
from aivision_backend.api.devices import load_camera
from aivision_backend.core import audit
from aivision_backend.core.errors import ApiError

router = APIRouter()

EVENT_COLS = ("e.id, e.site_id, e.camera_id, e.type, e.severity, e.status, e.occurred_at, e.peak_confidence, e.model_sha256, "
              "e.config_version, e.details, e.acknowledged_at, e.resolved_at, e.created_at, (e.snapshot_key IS NOT NULL) AS has_snapshot")


def polygon_area(points: list[list[float]]) -> float:
    a = 0.0
    for i in range(len(points)):
        x1, y1 = points[i]
        x2, y2 = points[(i + 1) % len(points)]
        a += x1 * y2 - x2 * y1
    return abs(a) / 2


def _orient(p: tuple[int, int], q: tuple[int, int], r: tuple[int, int]) -> int:
    v = (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    return (v > 0) - (v < 0)


def _within(p: tuple[int, int], q: tuple[int, int], r: tuple[int, int]) -> bool:
    return min(p[0], q[0]) <= r[0] <= max(p[0], q[0]) and min(p[1], q[1]) <= r[1] <= max(p[1], q[1])


def _segments_touch(a: tuple[int, int], b: tuple[int, int], c: tuple[int, int], d: tuple[int, int]) -> bool:
    d1, d2, d3, d4 = _orient(c, d, a), _orient(c, d, b), _orient(a, b, c), _orient(a, b, d)
    if d1 * d2 < 0 and d3 * d4 < 0:
        return True
    return ((d1 == 0 and _within(c, d, a)) or (d2 == 0 and _within(c, d, b))
            or (d3 == 0 and _within(a, b, c)) or (d4 == 0 and _within(a, b, d)))


def edges_cross(points: list[list[float]]) -> bool:
    """True when two edges that do not share a corner cross or touch (a bow-tie, a star, a corner on another edge).

    The AI worker tests "inside" with the even-odd rule, which only matches the drawn area for a simple polygon. Exact
    integer arithmetic on the 5-decimal coordinates; the web app's lib/zone.ts edgesCross is the same test."""
    pts = [(round(x * 100000), round(y * 100000)) for x, y in points]
    n = len(pts)
    for i in range(n):
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue  # the closing edge shares the first corner
            if _segments_touch(pts[i], pts[(i + 1) % n], pts[j], pts[(j + 1) % n]):
                return True
    return False


class AiConfigIn(BaseModel):
    enabled: bool
    module_key: str = Field(pattern=r"^(person_detection|restricted_zone_intrusion)$")
    confidence: float = Field(default=0.5, ge=0.1, le=0.95)
    min_duration_ms: int = Field(default=1000, ge=0, le=60000)
    cooldown_s: int = Field(default=60, ge=5, le=3600)
    zone: list[list[float]] | None = None

    @field_validator("zone")
    @classmethod
    def _zone(cls, v):
        """Points are 0..1 of the coded frame, origin top-left, 3-32 points, 5 decimals, edges that do not cross,
        area >= 0.0005 (D-174, D-176)."""
        if v is None:
            return v
        if not 3 <= len(v) <= 32 or any(len(p) != 2 for p in v):
            raise ValueError("a zone has 3 to 32 points of [x, y]")
        if any(not (0.0 <= c <= 1.0) for p in v for c in p):
            raise ValueError("zone coordinates are fractions of the frame between 0 and 1")
        pts = [[round(p[0], 5), round(p[1], 5)] for p in v]
        if edges_cross(pts):
            raise ValueError("the zone's edges cross; place the points in order around the area")
        if polygon_area(pts) < 0.0005:
            raise ValueError("the zone is too small")
        return pts


@router.get("/cameras/{camera_id}/ai")
async def get_ai_config(camera_id: uuid.UUID, request: Request, p: Principal = Depends(require("ai.read"))):
    async with request.app.state.db.tx(p.tenant_id, p.user_id) as conn:
        await load_camera(conn, p, camera_id)
        row = await conn.fetchrow("""SELECT enabled, module_key, confidence, min_duration_ms, cooldown_s, zone, config_version, updated_at
                                     FROM app.ai_configurations WHERE camera_id = $1""", camera_id)
    if row is None:
        return {"enabled": False, "module_key": "restricted_zone_intrusion", "confidence": 0.5, "min_duration_ms": 1000, "cooldown_s": 60,
                "zone": None, "config_version": 0, "updated_at": None}
    d = dict(row)
    d["confidence"] = float(d["confidence"])
    return d


@router.put("/cameras/{camera_id}/ai")
async def put_ai_config(camera_id: uuid.UUID, body: AiConfigIn, request: Request, p: Principal = Depends(require("ai.manage"))):
    if body.enabled and body.module_key == "restricted_zone_intrusion" and not body.zone:
        raise ApiError("validation_failed", extra={"errors": [{"field": "zone", "message": "Draw a zone for intrusion detection."}]})
    async with request.app.state.db.tx(p.tenant_id, p.user_id) as conn:
        cam = await load_camera(conn, p, camera_id)
        row = await conn.fetchrow("""
            INSERT INTO app.ai_configurations (tenant_id, camera_id, site_id, enabled, module_key, confidence, min_duration_ms, cooldown_s, zone)
            VALUES (app.tenant_id(), $1, $2, $3, $4, $5, $6, $7, $8)
            ON CONFLICT (tenant_id, camera_id) DO UPDATE SET enabled = EXCLUDED.enabled, module_key = EXCLUDED.module_key,
                confidence = EXCLUDED.confidence, min_duration_ms = EXCLUDED.min_duration_ms, cooldown_s = EXCLUDED.cooldown_s,
                zone = EXCLUDED.zone, config_version = app.ai_configurations.config_version + 1, updated_at = now()
            RETURNING enabled, module_key, confidence, min_duration_ms, cooldown_s, zone, config_version, updated_at""",
            camera_id, cam["site_id"], body.enabled, body.module_key, body.confidence, body.min_duration_ms, body.cooldown_s, body.zone)
        await audit.record(conn, tenant_id=p.tenant_id, actor_kind="user", actor_id=p.user_id, action="ai.config_saved",
                           target_type="camera", target_id=camera_id,
                           details={"enabled": body.enabled, "module": body.module_key, "version": row["config_version"]}, ip=client_ip(request))
    d = dict(row)
    d["confidence"] = float(d["confidence"])
    return d


@router.get("/events")
async def list_events(request: Request, p: Principal = Depends(require("event.read")),
                      status: str | None = Query(default=None, pattern=r"^(open|acknowledged|resolved)$"),
                      camera_id: uuid.UUID | None = None, before: datetime | None = None, before_id: uuid.UUID | None = None,
                      limit: int = Query(default=50, ge=1, le=200)):
    """Newest first (occurred_at, then id). The next page is before=<occurred_at> and before_id=<id> of the last event
    received: together they are an exact cursor, so events with the same occurred_at are never skipped. `before` alone
    (older clients) returns events strictly older than that time; `before_id` alone is ignored."""
    where, args = scope_filter(p, "e.site_id", 1)
    conds, params = [where], list(args)
    for cond, val in (("e.status = ${}", status), ("e.camera_id = ${}", camera_id)):
        if val is not None:
            params.append(val)
            conds.append(cond.format(len(params)))
    if before is not None and before_id is not None:
        params += [before, before_id]
        conds.append(f"(e.occurred_at, e.id) < (${len(params) - 1}::timestamptz, ${len(params)}::uuid)")
    elif before is not None:
        params.append(before)
        conds.append(f"e.occurred_at < ${len(params)}")
    params.append(limit)
    async with request.app.state.db.tx(p.tenant_id, p.user_id) as conn:
        rows = await conn.fetch(f"""SELECT {EVENT_COLS}, c.name AS camera_name FROM app.events e
                                    JOIN app.camera_channels c ON c.tenant_id = e.tenant_id AND c.id = e.camera_id
                                    WHERE {' AND '.join(conds)} ORDER BY e.occurred_at DESC, e.id DESC LIMIT ${len(params)}""", *params)
    return {"items": [_event(r) for r in rows]}


def _event(row) -> dict:
    d = dict(row)
    if d.get("peak_confidence") is not None:
        d["peak_confidence"] = float(d["peak_confidence"])
    return d


async def _load_event(conn, p: Principal, event_id: uuid.UUID):
    where, args = scope_filter(p, "e.site_id", 2)
    row = await conn.fetchrow(f"""SELECT {EVENT_COLS}, e.snapshot_key, e.snapshot_sha256, c.name AS camera_name FROM app.events e
                                  JOIN app.camera_channels c ON c.tenant_id = e.tenant_id AND c.id = e.camera_id
                                  WHERE e.id = $1 AND {where}""", event_id, *args)
    if row is None:
        raise ApiError("not_found")
    return row


@router.get("/events/{event_id}")
async def get_event(event_id: uuid.UUID, request: Request, p: Principal = Depends(require("event.read"))):
    async with request.app.state.db.tx(p.tenant_id, p.user_id) as conn:
        row = await _load_event(conn, p, event_id)
    d = _event(row)
    d.pop("snapshot_key", None)
    d.pop("snapshot_sha256", None)
    return d


@router.post("/events/{event_id}/acknowledge")
async def acknowledge_event(event_id: uuid.UUID, request: Request, p: Principal = Depends(require("event.ack"))):
    return await _transition(event_id, request, p, "acknowledged")


@router.post("/events/{event_id}/resolve")
async def resolve_event(event_id: uuid.UUID, request: Request, p: Principal = Depends(require("event.ack"))):
    return await _transition(event_id, request, p, "resolved")


async def _transition(event_id: uuid.UUID, request: Request, p: Principal, target: str):
    async with request.app.state.db.tx(p.tenant_id, p.user_id) as conn:
        row = await _load_event(conn, p, event_id)
        if row["status"] == target:  # same-state repeat: idempotent
            return {"id": event_id, "status": target}
        if row["status"] == "resolved":
            raise ApiError("conflict", "The event is already resolved.")
        if target == "acknowledged":
            await conn.execute("UPDATE app.events SET status = 'acknowledged', acknowledged_at = now(), acknowledged_by = $2 WHERE id = $1",
                               event_id, p.membership_id)
        else:
            await conn.execute("""UPDATE app.events SET status = 'resolved', resolved_at = now(),
                                  acknowledged_at = coalesce(acknowledged_at, now()), acknowledged_by = coalesce(acknowledged_by, $2)
                                  WHERE id = $1""", event_id, p.membership_id)
    return {"id": event_id, "status": target}


@router.get("/events/{event_id}/snapshot")
async def event_snapshot(event_id: uuid.UUID, request: Request, p: Principal = Depends(require("evidence.read"))):
    async with request.app.state.db.tx(p.tenant_id, p.user_id) as conn:
        row = await _load_event(conn, p, event_id)
        if row["snapshot_key"] is None:
            raise ApiError("not_found")
        await audit.record(conn, tenant_id=p.tenant_id, actor_kind="user", actor_id=p.user_id, action="evidence.viewed",
                           target_type="event", target_id=event_id, ip=client_ip(request))
    try:
        data = request.app.state.objects.get(p.tenant_id, row["snapshot_key"], row["snapshot_sha256"])
    except (OSError, ValueError):  # missing object or SHA-256 mismatch: never serve unverified evidence
        raise ApiError("internal_error", "The snapshot failed its integrity check.")
    return Response(data, media_type="image/png", headers={"Cache-Control": "private, no-store",
                                                           "Content-Security-Policy": "default-src 'none'; sandbox"})


@router.get("/notifications")
async def list_notifications(request: Request, p: Principal = Depends(require("notification.read")), limit: int = Query(default=30, ge=1, le=100)):
    where, args = scope_filter(p, "n.site_id", 2)
    async with request.app.state.db.tx(p.tenant_id, p.user_id) as conn:
        rows = await conn.fetch(f"""SELECT n.id, n.site_id, n.camera_id, n.event_id, n.title, n.body, n.created_at,
                                           (r.read_at IS NOT NULL) AS read
                                    FROM app.notifications n
                                    LEFT JOIN app.notification_reads r ON r.tenant_id = n.tenant_id AND r.notification_id = n.id AND r.membership_id = $1
                                    WHERE {where} ORDER BY n.created_at DESC LIMIT {int(limit)}""", p.membership_id, *args)
        unread_where, unread_args = scope_filter(p, "n.site_id", 2)
        unread = await conn.fetchval(f"""SELECT count(*) FROM app.notifications n WHERE {unread_where} AND NOT EXISTS (
                                            SELECT 1 FROM app.notification_reads r WHERE r.tenant_id = n.tenant_id AND r.notification_id = n.id
                                            AND r.membership_id = $1)""", p.membership_id, *unread_args)
    return {"items": [dict(r) for r in rows], "unread": unread}


class ReadIn(BaseModel):
    ids: list[uuid.UUID] = Field(default_factory=list, max_length=200)
    all: bool = False


@router.post("/notifications/read")
async def mark_read(body: ReadIn, request: Request, p: Principal = Depends(require("notification.read"))):
    where, args = scope_filter(p, "n.site_id", 2)
    async with request.app.state.db.tx(p.tenant_id, p.user_id) as conn:
        if body.all:
            sql = f"""INSERT INTO app.notification_reads (tenant_id, notification_id, membership_id)
                      SELECT n.tenant_id, n.id, $1 FROM app.notifications n WHERE {where} ON CONFLICT DO NOTHING"""
            res = await conn.execute(sql, p.membership_id, *args)
        else:
            sql = f"""INSERT INTO app.notification_reads (tenant_id, notification_id, membership_id)
                      SELECT n.tenant_id, n.id, $1 FROM app.notifications n WHERE {where} AND n.id = ANY(${len(args) + 2}::uuid[])
                      ON CONFLICT DO NOTHING"""
            res = await conn.execute(sql, p.membership_id, *args, body.ids)
    return {"marked": int(res.split()[-1])}
