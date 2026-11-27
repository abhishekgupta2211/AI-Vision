"""Tenant API application: /api/v1 (browser, cookie session) and /edge/v1 (edge devices, bearer tokens).

Run (development): python -m uvicorn --factory aivision_backend.api.app:create_app --host 127.0.0.1 --port 8000
"""
from __future__ import annotations

import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi.responses import JSONResponse

from aivision_backend.api import auth, devices, edge_gateway, events, live, sites
from aivision_backend.api.deps import csrf_guard
from aivision_backend.core import errors
from aivision_backend.core.config import Settings, load_settings
from aivision_backend.core.db import Database
from aivision_backend.core.mail import FileMailer
from aivision_backend.core.objectstore import FsObjectStore

log = logging.getLogger("aivision.api")

SECURITY_HEADERS = {
    "x-content-type-options": "nosniff",
    "referrer-policy": "no-referrer",
    "x-frame-options": "DENY",
    "cross-origin-resource-policy": "same-origin",
    "content-security-policy": "default-src 'none'; frame-ancestors 'none'",
    "permissions-policy": "camera=(), microphone=(), geolocation=()",
}


def create_app(settings: Settings | None = None, *, database: Database | None = None, mailer=None) -> FastAPI:
    settings = settings or load_settings()
    database = database or Database(settings.db_api_dsn)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        await database.open()
        yield
        await database.close()

    app = FastAPI(title="Technobren AI Vision API", version="0.1.0", lifespan=lifespan,
                  docs_url=None if settings.production else "/api/docs", redoc_url=None,
                  openapi_url=None if settings.production else "/api/openapi.json")
    app.state.settings = settings
    app.state.db = database
    app.state.mailer = mailer or FileMailer(settings.mail_dir)
    app.state.publish_info = live.publish_info_factory(settings)
    app.state.objects = FsObjectStore(settings.object_dir)
    errors.install(app)

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        rid = request.headers.get("x-request-id")
        if not rid or len(rid) > 64 or not all(c.isalnum() or c in "-_" for c in rid):
            rid = uuid.uuid4().hex
        request.state.request_id = rid
        t0 = time.perf_counter()
        response = await call_next(request)
        response.headers["x-request-id"] = rid
        for k, v in SECURITY_HEADERS.items():
            response.headers.setdefault(k, v)
        if request.url.path.startswith(("/api/", "/edge/")):
            response.headers.setdefault("cache-control", "no-store")
        if request.url.scheme == "https":
            response.headers.setdefault("strict-transport-security", "max-age=31536000")
        log.info("%s %s %s %.1fms rid=%s", request.method, request.url.path, response.status_code, (time.perf_counter() - t0) * 1000, rid)
        return response

    api = APIRouter(prefix="/api/v1", dependencies=[Depends(csrf_guard)])
    api.include_router(auth.router)
    api.include_router(sites.router)
    api.include_router(devices.router)
    api.include_router(live.router)
    api.include_router(events.router)
    app.include_router(api)
    app.include_router(edge_gateway.router, prefix="/edge/v1")

    @app.get("/healthz")
    async def healthz():
        return {"ok": True}

    @app.get("/readyz")
    async def readyz(request: Request):
        from aivision_backend.db.migrate import discover

        expected = discover()[-1].version
        async with request.app.state.db.tx() as conn:
            version = await conn.fetchval("SELECT max(version) FROM platform.schema_migrations")
        ok = version == expected
        return JSONResponse({"ok": ok, "schema": version, "expected_schema": expected}, status_code=200 if ok else 503)

    return app
