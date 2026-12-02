"""Company and sites (SAAS-B2.6, FE-B25-7). Every query runs in the tenant context (RLS) and is narrowed to the
principal's sites (AccessScope); an out-of-scope or foreign id answers exactly like a missing one (404)."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field, field_validator

from aivision_backend.api.deps import Principal, client_ip, require, scope_filter
from aivision_backend.core import audit, security
from aivision_backend.core.errors import ApiError

router = APIRouter()

SITE_COLS = "id, company_id, name, country, timezone, address, created_at, updated_at"


def _site_name(v: str) -> str:
    v = v.strip()
    if not v:
        raise ValueError("Enter a site name.")
    return _plain(v)


def _plain(v: str | None, *, newlines: bool = False) -> str | None:
    """Control characters (NUL among them, which PostgreSQL refuses) and lone surrogates are a 422 field error, not a
    500 from the database (round-1 verification: a NUL in name, address or timezone answered 500)."""
    problem = None if v is None else security.text_problem(v, newlines=newlines)
    if problem:
        raise ValueError(problem)
    return v


class SiteIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    country: str = Field(pattern=r"^[A-Z]{2}$")
    timezone: str = Field(min_length=1, max_length=64)
    address: str | None = Field(default=None, max_length=500)

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        return _site_name(v)

    @field_validator("timezone")
    @classmethod
    def _timezone(cls, v: str) -> str:
        return _plain(v)

    @field_validator("address")
    @classmethod
    def _address(cls, v: str | None) -> str | None:
        return _plain(v, newlines=True)  # a postal address may span lines


class SitePatch(BaseModel):
    """Only the fields sent are changed. name, country and timezone cannot be cleared: an explicit null is a field error
    (422), not a server error (security review ACI-10). address may be null. Text with control characters is a 422."""
    name: str | None = Field(default=None, min_length=1, max_length=120)
    country: str | None = Field(default=None, pattern=r"^[A-Z]{2}$")
    timezone: str | None = Field(default=None, min_length=1, max_length=64)
    address: str | None = Field(default=None, max_length=500)

    @field_validator("name", "country", "timezone", mode="before")
    @classmethod
    def _not_null(cls, v):
        if v is None:
            raise ValueError("This field cannot be empty.")
        return v

    @field_validator("name")
    @classmethod
    def _name(cls, v: str | None) -> str | None:
        return None if v is None else _site_name(v)

    @field_validator("timezone")
    @classmethod
    def _timezone(cls, v: str | None) -> str | None:
        return _plain(v)

    @field_validator("address")
    @classmethod
    def _address(cls, v: str | None) -> str | None:
        return _plain(v, newlines=True)


async def _valid_timezone(conn, tz: str) -> None:
    if not await conn.fetchval("SELECT EXISTS (SELECT 1 FROM pg_timezone_names WHERE name = $1)", tz):
        raise ApiError("validation_failed", extra={"errors": [{"field": "timezone", "message": "Use an IANA time zone such as Asia/Kolkata."}]})


async def load_site(conn, p: Principal, site_id: uuid.UUID) -> dict:
    where, args = scope_filter(p, "id", 2)
    row = await conn.fetchrow(f"SELECT {SITE_COLS} FROM app.sites WHERE id = $1 AND deleted_at IS NULL AND {where}", site_id, *args)
    if row is None:
        raise ApiError("not_found")
    return dict(row)


@router.get("/company")
async def company(request: Request, p: Principal = Depends(require("company.read"))):
    async with request.app.state.db.tx(p.tenant_id, p.user_id) as conn:
        row = await conn.fetchrow("SELECT id, name, created_at FROM app.companies WHERE is_default")
        tenant = await conn.fetchrow("SELECT id, ref, name, country, home_region, status, service_profile FROM platform.tenants")
    return {"company": dict(row), "tenant": dict(tenant)}


@router.get("/sites")
async def list_sites(request: Request, p: Principal = Depends(require("site.read"))):
    where, args = scope_filter(p, "s.id", 1)
    async with request.app.state.db.tx(p.tenant_id, p.user_id) as conn:
        rows = await conn.fetch(f"""
            SELECT s.id, s.company_id, s.name, s.country, s.timezone, s.address, s.created_at, s.updated_at,
                   (SELECT count(*) FROM app.edge_devices e WHERE e.site_id = s.id AND e.status = 'active') AS edge_count,
                   (SELECT count(*) FROM app.camera_channels c WHERE c.site_id = s.id AND c.deleted_at IS NULL) AS camera_count
            FROM app.sites s WHERE s.deleted_at IS NULL AND {where} ORDER BY lower(s.name)""", *args)
    return {"items": [dict(r) for r in rows]}


@router.post("/sites", status_code=201)
async def create_site(body: SiteIn, request: Request, p: Principal = Depends(require("site.create"))):
    async with request.app.state.db.tx(p.tenant_id, p.user_id) as conn:
        await _valid_timezone(conn, body.timezone)
        company_id = await conn.fetchval("SELECT id FROM app.companies WHERE is_default")
        row = await conn.fetchrow(f"""INSERT INTO app.sites (tenant_id, company_id, name, country, timezone, address)
                                      VALUES (app.tenant_id(), $1, $2, $3, $4, $5) RETURNING {SITE_COLS}""",
                                  company_id, body.name, body.country, body.timezone, body.address)
        await audit.record(conn, tenant_id=p.tenant_id, actor_kind="user", actor_id=p.user_id, action="site.created",
                           target_type="site", target_id=row["id"], details={"name": row["name"]}, ip=client_ip(request))
    return dict(row)


@router.get("/sites/{site_id}")
async def get_site(site_id: uuid.UUID, request: Request, p: Principal = Depends(require("site.read"))):
    async with request.app.state.db.tx(p.tenant_id, p.user_id) as conn:
        return await load_site(conn, p, site_id)


@router.patch("/sites/{site_id}")
async def update_site(site_id: uuid.UUID, body: SitePatch, request: Request, p: Principal = Depends(require("site.update"))):
    changes = body.model_dump(exclude_unset=True)
    async with request.app.state.db.tx(p.tenant_id, p.user_id) as conn:
        current = await load_site(conn, p, site_id)
        if not changes:
            return current
        if "timezone" in changes:
            await _valid_timezone(conn, changes["timezone"])
        cols = list(changes)
        sets = ", ".join(f"{c} = ${i + 2}" for i, c in enumerate(cols))
        row = await conn.fetchrow(f"UPDATE app.sites SET {sets}, updated_at = now() WHERE id = $1 AND deleted_at IS NULL RETURNING {SITE_COLS}",
                                  site_id, *[changes[c] for c in cols])
        await audit.record(conn, tenant_id=p.tenant_id, actor_kind="user", actor_id=p.user_id, action="site.updated",
                           target_type="site", target_id=site_id, details={"fields": cols}, ip=client_ip(request))
    return dict(row)


@router.delete("/sites/{site_id}", status_code=204)
async def delete_site(site_id: uuid.UUID, request: Request, p: Principal = Depends(require("site.delete"))):
    async with request.app.state.db.tx(p.tenant_id, p.user_id) as conn:
        await load_site(conn, p, site_id)
        busy = await conn.fetchrow("""SELECT (SELECT count(*) FROM app.edge_devices WHERE site_id = $1 AND status = 'active') AS edges,
                                             (SELECT count(*) FROM app.recorders WHERE site_id = $1 AND deleted_at IS NULL) AS recorders""",
                                   site_id)
        if busy["edges"] or busy["recorders"]:
            raise ApiError("site_not_empty", extra={"edges": busy["edges"], "recorders": busy["recorders"]})
        await conn.execute("UPDATE app.sites SET deleted_at = $2, updated_at = $2 WHERE id = $1", site_id, datetime.now(timezone.utc))
        await audit.record(conn, tenant_id=p.tenant_id, actor_kind="user", actor_id=p.user_id, action="site.deleted",
                           target_type="site", target_id=site_id, ip=client_ip(request))
