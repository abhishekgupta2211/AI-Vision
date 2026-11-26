"""P0-8 API stand-in: FastAPI + SQLAlchemy (asyncio) + asyncpg with the tenant context pattern from the design.

Each transaction runs `set_config('app.tenant_id', <tenant>, true)` from a SQLAlchemy `after_begin` hook, so PostgreSQL
RLS (proved in P0-1) scopes every query; a request without a tenant sees nothing. In the real API the tenant comes from
the server-side session membership; this stand-in reads it from the X-AIV-Tenant header for footprint measurement only.

Run: python -m uvicorn api_app:app --host 127.0.0.1 --port 8000   (AIV_DB_URL=postgresql+asyncpg://app_api:...@127.0.0.1:15432/aiv_spike)
"""
from __future__ import annotations

import contextvars
import os
import time
import uuid

from fastapi import FastAPI, Header, HTTPException
from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

DB_URL = os.environ.get("AIV_DB_URL", "")
_tenant: contextvars.ContextVar[str | None] = contextvars.ContextVar("tenant", default=None)
engine = create_async_engine(DB_URL, pool_size=4, max_overflow=0, pool_pre_ping=True) if DB_URL else None
Session = async_sessionmaker(engine, expire_on_commit=False) if engine else None

if Session is not None:
    @event.listens_for(Session.class_.sync_session_class, "after_begin")
    def _set_tenant(session, transaction, connection):  # runs at the start of every ORM transaction
        connection.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": _tenant.get() or ""})

app = FastAPI(title="aiv-p0-api-standin", docs_url=None, redoc_url=None, openapi_url=None)
STARTED = time.time()


@app.get("/healthz")
async def healthz() -> dict:
    ok = False
    if Session is not None:
        async with Session() as s:
            ok = (await s.execute(text("SELECT 1"))).scalar_one() == 1
    return {"ok": ok, "uptime_s": round(time.time() - STARTED, 1)}


@app.get("/v1/cameras")
async def cameras(x_aiv_tenant: str | None = Header(default=None)) -> dict:
    if Session is None:
        raise HTTPException(503, "database not configured")
    if x_aiv_tenant:
        try:
            uuid.UUID(x_aiv_tenant)
        except ValueError:
            raise HTTPException(422, "invalid tenant id")
    token = _tenant.set(x_aiv_tenant)
    try:
        async with Session() as s, s.begin():
            rows = (await s.execute(text("SELECT id::text, name FROM app.cameras ORDER BY id"))).all()
    finally:
        _tenant.reset(token)
    return {"items": [{"id": r[0], "name": r[1]} for r in rows], "count": len(rows)}
