"""Internal API (/internal/v1) for media agents and AI workers (D-150).

Private bind only (127.0.0.1:8001 in development), never routed by the public proxy, database role app_worker,
callers authenticate with 'Authorization: Service <token>'. Tenant ids never come from a request body: cross-tenant
reads go through definer functions that return only what the caller is entitled to.

Run: python -m uvicorn --factory aivision_backend.internal.app:create_app --host 127.0.0.1 --port 8001
"""
from __future__ import annotations

import base64
import binascii
import hmac
import os
import time
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, FastAPI, Request
from pydantic import BaseModel, Field

from aivision_backend.api.live import media_path
from aivision_backend.core import errors, security
from aivision_backend.core.config import Settings, load_settings
from aivision_backend.core.db import Database
from aivision_backend.core.errors import ApiError
from aivision_backend.core.objectstore import FsObjectStore
from aivision_contracts import timings

LEASE_TTL_S = 3600
MAX_SNAPSHOT_BYTES = 4 * 1024 * 1024
PNG_SIGNATURE = bytes([0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A])
TYPE_FOR_MODULE = {"person_detection": "person_detected", "restricted_zone_intrusion": "zone_intrusion"}


class EventIn(BaseModel):
    lease: str = Field(min_length=20, max_length=2000)
    occurred_at: datetime
    peak_confidence: float = Field(ge=0, le=1)
    model_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_key: str = Field(min_length=8, max_length=200)
    details: dict = Field(default_factory=dict)
    snapshot_png_b64: str | None = Field(default=None, max_length=6_000_000)


def worker_dsn(settings: Settings) -> str:
    dsn = os.environ.get("AIV_DB_WORKER_DSN")
    if dsn:
        return dsn
    if settings.production:
        raise RuntimeError("production needs AIV_DB_WORKER_DSN")
    from aivision_backend.db import devdb
    return devdb.dsn("app_worker", os.environ.get("AIV_DB_NAME", devdb.DEV_DB))


async def service_auth(request: Request) -> None:
    auth = request.headers.get("authorization", "")
    expected = request.app.state.settings.internal_service_token
    if not auth.startswith("Service ") or not expected or not hmac.compare_digest(auth[8:].encode(), expected.encode()):
        raise ApiError("unauthenticated")


def create_app(settings: Settings | None = None, *, database: Database | None = None) -> FastAPI:
    settings = settings or load_settings()
    database = database or Database(worker_dsn(settings), max_size=4)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        await database.open()
        yield
        await database.close()

    app = FastAPI(title="AI Vision internal API", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.settings = settings
    app.state.db = database
    app.state.objects = FsObjectStore(settings.object_dir)
    errors.install(app)
    lease_key = settings.keys["internal_service"]
    r = APIRouter(prefix="/internal/v1", dependencies=[Depends(service_auth)])

    @r.get("/media/sync")
    async def media_sync(request: Request, ended_window_s: int = 900):
        """Which paths may publish now, and which viewer sessions ended recently (to kick)."""
        key = settings.keys["media_ticket"]
        since = datetime.now(timezone.utc) - timedelta(seconds=max(10, min(ended_window_s, 3600)))
        async with request.app.state.db.tx() as conn:
            rows = await conn.fetch("SELECT * FROM authn.media_sync($1)", since)
            now = await conn.fetchval("SELECT now()")
        publish = [{"path": media_path(r["r_camera_id"], key), "camera_id": r["r_camera_id"], "tenant_id": r["r_tenant_id"]}
                   for r in rows if r["r_kind"] == "publish"]
        ended = [r["r_id"] for r in rows if r["r_kind"] == "viewer_ended"]
        return {"server_time": now, "publish": publish, "viewer_ended": ended}

    @r.get("/ai/assignments")
    async def ai_assignments(request: Request):
        """Work list for AI workers: per camera a compact read ticket for the private RTSP path and a signed lease that
        later carries tenant, site and camera into event ingest (the worker never names a tenant itself)."""
        media_key = settings.keys["media_ticket"]
        async with request.app.state.db.tx() as conn:
            rows = await conn.fetch("SELECT * FROM authn.ai_assignments()")
        now = int(time.time())
        items = []
        for row in rows:
            path = media_path(row["r_camera_id"], media_key)
            lease = security.sign({"aud": "internal", "pur": "ai_lease", "cam": str(row["r_camera_id"]), "tid": str(row["r_tenant_id"]),
                                   "site": str(row["r_site_id"]), "mod": row["r_module_key"], "cfgv": row["r_config_version"],
                                   "iat": now, "exp": now + LEASE_TTL_S}, lease_key, typ="lease+jwt")
            ticket = security.sign_compact(media_key, purpose="ai", path=path, exp=now + timings.AI_TICKET_TTL_S)
            items.append({"camera_id": row["r_camera_id"], "path": path, "rtsp_url": f"{settings.media_read_base}/{path}",
                          "user": "ai", "ticket": ticket, "lease": lease, "module_key": row["r_module_key"],
                          "confidence": float(row["r_confidence"]), "min_duration_ms": row["r_min_duration_ms"],
                          "cooldown_s": row["r_cooldown_s"], "zone": row["r_zone"], "config_version": row["r_config_version"]})
        return {"items": items, "lease_ttl_s": LEASE_TTL_S}

    @r.post("/ai/events", status_code=201)
    async def ai_event(body: EventIn, request: Request):
        try:
            claims = security.verify(body.lease, lease_key, typ="lease+jwt", aud="internal")
            tenant, camera, site = uuid.UUID(claims["tid"]), uuid.UUID(claims["cam"]), uuid.UUID(claims["site"])
        except (security.TokenError, KeyError, ValueError):
            raise ApiError("unauthenticated", "The lease is not valid.")
        snapshot = None
        if body.snapshot_png_b64:
            try:
                snapshot = base64.b64decode(body.snapshot_png_b64, validate=True)
            except (binascii.Error, ValueError):
                raise ApiError("validation_failed")
            if len(snapshot) > MAX_SNAPSHOT_BYTES or not snapshot.startswith(PNG_SIGNATURE):
                raise ApiError("validation_failed", "The snapshot must be a PNG image of at most 4 MiB.")
        etype = TYPE_FOR_MODULE.get(claims.get("mod"), "person_detected")
        async with request.app.state.db.tx(tenant) as conn:
            existing = await conn.fetchval("SELECT id FROM app.events WHERE source_key = $1", body.source_key)
            if existing:
                return {"event_id": existing, "duplicate": True}
            key = sha = None
            if snapshot:
                key = request.app.state.objects.new_key(tenant, "snapshots", "png")
                sha = request.app.state.objects.put(tenant, key, snapshot)
            event_id = await conn.fetchval("""
                INSERT INTO app.events (tenant_id, site_id, camera_id, type, severity, occurred_at, peak_confidence, model_sha256,
                                        config_version, source_key, snapshot_key, snapshot_sha256, details)
                VALUES (app.tenant_id(), $1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12) RETURNING id""",
                site, camera, etype, "high" if etype == "zone_intrusion" else "medium", body.occurred_at, body.peak_confidence,
                body.model_sha256, int(claims.get("cfgv", 0)), body.source_key, key, sha, body.details)
            cam_name = await conn.fetchval("SELECT name FROM app.camera_channels WHERE id = $1", camera)
            title = ("Intrusion detected" if etype == "zone_intrusion" else "Person detected") + f" on {cam_name}"
            await conn.execute("""INSERT INTO app.notifications (tenant_id, site_id, camera_id, event_id, title, body)
                                  VALUES (app.tenant_id(), $1, $2, $3, $4, $5)""", site, camera, event_id, title[:200],
                               f"Confidence {body.peak_confidence:.0%}.")
        return {"event_id": event_id, "duplicate": False}

    app.include_router(r)

    @app.get("/healthz")
    async def healthz():
        return {"ok": True}

    return app
