"""Internal API (/internal/v1) for media agents and AI workers (D-150).

Private bind only (127.0.0.1:8001 in development), never routed by the public proxy, database role app_worker,
callers authenticate with 'Authorization: Service <token>'. Tenant ids never come from a request body: cross-tenant
reads go through definer functions that return only what the caller is entitled to.

Run: python -m uvicorn --factory aivision_backend.internal.app:create_app --host 127.0.0.1 --port 8001
"""
from __future__ import annotations

import hmac
import os
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, FastAPI, Request

from aivision_backend.api.live import media_path
from aivision_backend.core import errors
from aivision_backend.core.config import Settings, load_settings
from aivision_backend.core.db import Database
from aivision_backend.core.errors import ApiError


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
    errors.install(app)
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

    app.include_router(r)

    @app.get("/healthz")
    async def healthz():
        return {"ok": True}

    return app
