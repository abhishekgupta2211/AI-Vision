"""Internal API (/internal/v1) for media agents and AI workers (D-150).

Private bind only (127.0.0.1:8001 in development), never routed by the public proxy, database role app_worker.
Callers authenticate with 'Authorization: Service <token>', one random token per service account (core/config.py
SERVICE_ACCOUNTS). This process keeps only the SHA-256 of each token (load_settings("internal")) and compares the hash
of the presented token in constant time. Each account may call only its own routes: the media agent GET /media/sync,
the AI worker /ai/*. Tenant ids never come from a request body: cross-tenant reads go through definer functions that
return only what the caller is entitled to, and event ingest takes the tenant from a lease signed with the 'ai_lease'
key, which in production only this process holds (the public API loads neither it nor any service token), and
re-checks the camera's current assignment before it writes.

Bodies (security review ACI-07): a caller without a known service token is refused before any body byte is read. So is
a known token on another account's route prefix (ROUTE_ACCOUNTS: the media agent's token on /internal/v1/ai/ gets 403
with nothing read; the route dependency stays the authoritative check). A declared Content-Length over the limit gets
413 at once, and a streamed body is cut off at the limit: INTERNAL_MAX_BODY
for every route, EVENT_MAX_BODY for POST /internal/v1/ai/events (PNG snapshot up to 4 MiB as base64). EventIn.details
is bounded (DETAILS_MAX_BYTES of compact JSON, DETAILS_MAX_DEPTH levels).

Run: python -m uvicorn --factory aivision_backend.internal.app:create_app --host 127.0.0.1 --port 8001 --no-proxy-headers
"""
from __future__ import annotations

import base64
import binascii
import hmac
import json
import logging
import os
import time
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone

import asyncpg
from fastapi import APIRouter, Depends, FastAPI, Request
from pydantic import BaseModel, Field, field_validator

from aivision_backend.api.live import VIEWER_EXPIRY_GRACE_S, media_path
from aivision_backend.core import errors, security
from aivision_backend.core.config import Settings, load_settings, token_digest
from aivision_backend.core.db import Database
from aivision_backend.core.errors import ApiError
from aivision_backend.core.objectstore import FsObjectStore
from aivision_contracts import timings

log = logging.getLogger("aivision.internal")
LEASE_TTL_S = timings.AI_LEASE_TTL_S
SWEEP_EVERY_S = 60
MAX_SNAPSHOT_BYTES = 4 * 1024 * 1024
PNG_SIGNATURE = bytes([0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A])
TYPE_FOR_MODULE = {"person_detection": "person_detected", "restricted_zone_intrusion": "zone_intrusion"}
INTERNAL_MAX_BODY = 16 * 1024            # every route but event ingest: the GET routes carry no body
EVENTS_PATH = "/internal/v1/ai/events"
EVENT_MAX_BODY = 6 * 1024 * 1024         # snapshot_png_b64 (at most 6,000,000 characters) plus the small fields
DETAILS_MAX_BYTES = 16 * 1024
DETAILS_MAX_DEPTH = 8
MAX_TOKEN_CHARS = 512
# route prefix -> the only service account that may call it (checked again, authoritatively, by service_auth per route)
ROUTE_ACCOUNTS = {"/internal/v1/ai/": "ai_worker", "/internal/v1/media/": "media_agent"}
ENDED_WINDOW_MIN_S, ENDED_WINDOW_MAX_S = 10, 3600

# The camera must still be what the lease was issued for: AI on with the same configuration version, forwarding on, an
# active edge, an active tenant. RLS (tenant context from the lease) keeps the lookup inside the lease's tenant.
ASSIGNED_SQL = """
    SELECT c.site_id, c.name, a.module_key
    FROM app.camera_channels c
    JOIN app.ai_configurations a ON a.tenant_id = c.tenant_id AND a.camera_id = c.id
    JOIN app.recorders r ON r.tenant_id = c.tenant_id AND r.id = c.recorder_id
    JOIN app.edge_devices e ON e.tenant_id = r.tenant_id AND e.id = r.edge_device_id
    JOIN platform.tenants t ON t.id = c.tenant_id
    WHERE c.id = $1 AND a.config_version = $2 AND a.enabled AND c.forwarding_enabled AND c.deleted_at IS NULL
      AND r.deleted_at IS NULL AND e.status = 'active' AND t.status = 'active'
      AND t.service_profile IN ('full', 'limited', 'read_only')"""


class EventIn(BaseModel):
    lease: str = Field(min_length=20, max_length=2000)
    occurred_at: datetime
    peak_confidence: float = Field(ge=0, le=1)
    model_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_key: str = Field(min_length=8, max_length=200)
    details: dict = Field(default_factory=dict)
    snapshot_png_b64: str | None = Field(default=None, max_length=6_000_000)

    @field_validator("details")
    @classmethod
    def _details(cls, v: dict) -> dict:
        """Stored as jsonb: bounded size and depth, no NaN or Infinity (not JSON), no NUL (PostgreSQL refuses it)."""
        stack, seen = [(v, 1)], 0
        while stack:  # iterative, so a deep value cannot exhaust the stack here
            node, depth = stack.pop()
            if depth > DETAILS_MAX_DEPTH:
                raise ValueError(f"details may nest at most {DETAILS_MAX_DEPTH} levels")
            if isinstance(node, dict):
                children = [*node.keys(), *node.values()]
            elif isinstance(node, list):
                children = node
            else:
                children = ()
                if isinstance(node, str) and any(ord(c) == 0 or 0xD800 <= ord(c) <= 0xDFFF for c in node):
                    raise ValueError("details may not contain NUL characters or lone surrogates")
            for child in children:
                seen += 1
                if seen > DETAILS_MAX_BYTES:  # every key and value costs at least one byte of JSON
                    raise ValueError(f"details may be at most {DETAILS_MAX_BYTES} bytes of JSON")
                stack.append((child, depth + 1 if isinstance(child, (dict, list)) else depth))  # containers nest
        try:
            text = json.dumps(v, separators=(",", ":"), allow_nan=False, ensure_ascii=False)
        except ValueError:
            raise ValueError("details must be plain JSON (no NaN or Infinity)") from None
        if len(text.encode("utf-8")) > DETAILS_MAX_BYTES:
            raise ValueError(f"details may be at most {DETAILS_MAX_BYTES} bytes of JSON")
        return v


def worker_dsn(settings: Settings) -> str:
    dsn = os.environ.get("AIV_DB_WORKER_DSN")
    if dsn:
        return dsn
    if settings.production:
        raise RuntimeError("production needs AIV_DB_WORKER_DSN")
    from aivision_backend.db import devdb
    return devdb.dsn("app_worker", os.environ.get("AIV_DB_NAME", devdb.DEV_DB))


def caller_of(settings: Settings, authorization: str | None) -> str | None:
    """The service account whose token the Authorization header carries, or None. The SHA-256 of the presented token is
    compared with every stored hash, each in constant time, so timing says nothing about which one nearly matched."""
    auth = authorization or ""
    presented = auth[8:].strip() if auth.startswith("Service ") else ""
    if not presented or len(presented) > MAX_TOKEN_CHARS:
        return None
    digest = token_digest(presented)
    caller = None
    for acc, stored in settings.service_token_hashes.items():
        if hmac.compare_digest(digest, stored):
            caller = acc
    return caller


def service_auth(account: str):
    """Dependency factory: the caller must present the token of `account` (401 for no or an unknown token, 403 for
    another account's token)."""
    async def _check(request: Request) -> str:
        caller = caller_of(request.app.state.settings, request.headers.get("authorization"))
        if caller is None:
            raise ApiError("unauthenticated")
        if caller != account:
            raise ApiError("forbidden", "This service account may not call this route.")
        return caller
    return _check


def _body_limit(method: str, path: str) -> int:
    return EVENT_MAX_BODY if method == "POST" and path == EVENTS_PATH else INTERNAL_MAX_BODY


class InternalApp(FastAPI):
    """FastAPI behind errors.RequestGate: an unknown service token or a declared oversize body is refused before the
    framework reads anything (the route dependency still decides which account may call which route)."""

    def build_middleware_stack(self):
        settings = self.state.settings

        def gate(scope) -> str | None:
            path = scope["path"]
            if not path.startswith("/internal/v1/"):
                return None
            caller = caller_of(settings, errors.header(scope, b"authorization"))
            if caller is None:
                return "unauthenticated"
            owner = next((acc for prefix, acc in ROUTE_ACCOUNTS.items() if path.startswith(prefix)), None)
            if owner is not None and caller != owner:  # another account's route: refused before its body is read
                return "forbidden"
            return None
        return errors.RequestGate(super().build_middleware_stack(), _body_limit, gate)


def verify_lease(token: str, key: bytes, caller: str) -> dict:
    claims = security.verify(token, key, typ="lease+jwt", aud="internal")
    if claims.get("pur") != "ai_lease" or claims.get("sub") != caller:
        raise security.TokenError("wrong purpose or account")
    iat = claims.get("iat")
    if not isinstance(iat, (int, float)) or claims["exp"] - iat > LEASE_TTL_S + 5:
        raise security.TokenError("lease lifetime too long")
    return claims


def create_app(settings: Settings | None = None, *, database: Database | None = None) -> FastAPI:
    settings = settings or load_settings("internal")
    if not settings.service_token_hashes or not {"media_ticket", "ai_lease"} <= set(settings.keys):
        raise RuntimeError("the internal API needs the media_ticket and ai_lease keys and the service token hashes")
    database = database or Database(worker_dsn(settings), max_size=4)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        await database.open()
        yield
        await database.close()

    app = InternalApp(title="AI Vision internal API", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None,
                      max_body_size=INTERNAL_MAX_BODY)
    app.state.settings = settings
    app.state.db = database
    app.state.objects = FsObjectStore(settings.object_dir)
    app.state.next_sweep = 0.0
    errors.install(app)

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        rid = errors.request_id(request.headers.get("x-request-id"))
        response = await call_next(request)
        response.headers["x-request-id"] = rid
        for k, v in errors.SECURITY_HEADERS.items():
            response.headers.setdefault(k, v)
        response.headers.setdefault("cache-control", "no-store")
        return response

    lease_key = settings.keys["ai_lease"]
    r = APIRouter(prefix="/internal/v1")

    @r.get("/media/sync")
    async def media_sync(request: Request, ended_window_s: int = 900, _caller: str = Depends(service_auth("media_agent"))):
        """Which paths may publish now (with the edge device and publish epoch a publish ticket must be bound to), and
        which viewer sessions ended or expired recently (to kick)."""
        key = settings.keys["media_ticket"]
        # authn.media_sync reports a viewer that stopped renewing only VIEWER_EXPIRY_GRACE_S after expires_at, and only
        # while expires_at is inside the window: the grace is added, so even the smallest window still reports it
        window_s = max(ENDED_WINDOW_MIN_S, min(ended_window_s, ENDED_WINDOW_MAX_S)) + VIEWER_EXPIRY_GRACE_S
        since = datetime.now(timezone.utc) - timedelta(seconds=window_s)
        if time.monotonic() >= app.state.next_sweep:
            app.state.next_sweep = time.monotonic() + SWEEP_EVERY_S
            try:
                async with request.app.state.db.tx() as conn:
                    await conn.fetchval("SELECT authn.viewer_sessions_sweep()")
            except asyncpg.PostgresError as exc:  # the sweep only records end_reason; the sync below still reports expiry
                log.warning("viewer session sweep failed: %s", type(exc).__name__)
        async with request.app.state.db.tx() as conn:
            rows = await conn.fetch("SELECT * FROM authn.media_sync($1)", since)
            now = await conn.fetchval("SELECT now()")
        publish = [{"path": media_path(r["r_camera_id"], key), "edge_device_id": r["r_edge_device_id"], "epoch": r["r_epoch"]}
                   for r in rows if r["r_kind"] == "publish"]
        ended = [r["r_id"] for r in rows if r["r_kind"] == "viewer_ended"]
        return {"server_time": now, "publish": publish, "viewer_ended": ended}

    @r.get("/ai/assignments")
    async def ai_assignments(request: Request, caller: str = Depends(service_auth("ai_worker"))):
        """Work list for AI workers: per camera a compact read ticket for the private RTSP path and a short signed lease
        that later carries tenant, site and camera into event ingest (the worker never names a tenant itself)."""
        media_key = settings.keys["media_ticket"]
        async with request.app.state.db.tx() as conn:
            rows = await conn.fetch("SELECT * FROM authn.ai_assignments()")
        now = int(time.time())
        items = []
        for row in rows:
            path = media_path(row["r_camera_id"], media_key)
            lease = security.sign({"aud": "internal", "pur": "ai_lease", "sub": caller, "cam": str(row["r_camera_id"]),
                                   "tid": str(row["r_tenant_id"]), "site": str(row["r_site_id"]), "mod": row["r_module_key"],
                                   "cfgv": row["r_config_version"], "iat": now, "exp": now + LEASE_TTL_S}, lease_key, typ="lease+jwt")
            ticket = security.sign_compact(media_key, purpose="ai", path=path, exp=now + timings.AI_TICKET_TTL_S)
            items.append({"camera_id": row["r_camera_id"], "path": path, "rtsp_url": f"{settings.media_read_base}/{path}",
                          "user": "ai", "ticket": ticket, "lease": lease, "module_key": row["r_module_key"],
                          "confidence": float(row["r_confidence"]), "min_duration_ms": row["r_min_duration_ms"],
                          "cooldown_s": row["r_cooldown_s"], "zone": row["r_zone"], "config_version": row["r_config_version"]})
        return {"items": items, "lease_ttl_s": LEASE_TTL_S}

    @r.post("/ai/events", status_code=201, max_body_size=EVENT_MAX_BODY)
    async def ai_event(body: EventIn, request: Request, caller: str = Depends(service_auth("ai_worker"))):
        try:
            claims = verify_lease(body.lease, lease_key, caller)
            tenant, camera, site = uuid.UUID(claims["tid"]), uuid.UUID(claims["cam"]), uuid.UUID(claims["site"])
            cfgv = int(claims["cfgv"])
        except (security.TokenError, KeyError, ValueError, TypeError):
            raise ApiError("unauthenticated", "The lease is not valid.")
        snapshot = None
        if body.snapshot_png_b64:
            try:
                snapshot = base64.b64decode(body.snapshot_png_b64, validate=True)
            except (binascii.Error, ValueError):
                raise ApiError("validation_failed")
            if len(snapshot) > MAX_SNAPSHOT_BYTES or not snapshot.startswith(PNG_SIGNATURE):
                raise ApiError("validation_failed", "The snapshot must be a PNG image of at most 4 MiB.")
        async with request.app.state.db.tx(tenant) as conn:
            cam = await conn.fetchrow(ASSIGNED_SQL, camera, cfgv)
            if cam is None or cam["site_id"] != site:  # AI off, config changed, forwarding off, edge revoked, tenant inactive
                raise ApiError("assignment_changed")
            existing = await conn.fetchval("SELECT id FROM app.events WHERE source_key = $1", body.source_key)
            if existing:
                return {"event_id": existing, "duplicate": True}
            etype = TYPE_FOR_MODULE.get(cam["module_key"], "person_detected")
            key = sha = None
            if snapshot:
                key = request.app.state.objects.new_key(tenant, "snapshots", "png")
                sha = request.app.state.objects.put(tenant, key, snapshot)
            event_id = await conn.fetchval("""
                INSERT INTO app.events (tenant_id, site_id, camera_id, type, severity, occurred_at, peak_confidence, model_sha256,
                                        config_version, source_key, snapshot_key, snapshot_sha256, details)
                VALUES (app.tenant_id(), $1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12) RETURNING id""",
                cam["site_id"], camera, etype, "high" if etype == "zone_intrusion" else "medium", body.occurred_at, body.peak_confidence,
                body.model_sha256, cfgv, body.source_key, key, sha, body.details)
            title = ("Intrusion detected" if etype == "zone_intrusion" else "Person detected") + f" on {cam['name']}"
            await conn.execute("""INSERT INTO app.notifications (tenant_id, site_id, camera_id, event_id, title, body)
                                  VALUES (app.tenant_id(), $1, $2, $3, $4, $5)""", cam["site_id"], camera, event_id, title[:200],
                               f"Confidence {body.peak_confidence:.0%}.")
        return {"event_id": event_id, "duplicate": False}

    app.include_router(r)

    @app.get("/healthz")
    async def healthz():
        return {"ok": True}

    return app
