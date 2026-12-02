"""Request principals and guards: browser session, permission and scope checks, CSRF, edge device tokens."""
from __future__ import annotations

import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

from fastapi import Depends, Request

from aivision_backend.core import security
from aivision_backend.core.errors import ApiError
from aivision_contracts import permissions as perms
from aivision_contracts import timings

SESSION_COOKIE = "__Host-aiv_sid"
UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}


@dataclass(frozen=True)
class Principal:
    session_id: uuid.UUID
    token_hash: bytes
    user_id: uuid.UUID
    tenant_id: uuid.UUID
    membership_id: uuid.UUID
    role: str
    scope_mode: str
    site_ids: tuple[uuid.UUID, ...] | None  # None = every site of the tenant (scope_mode 'all' only); () = no site
    reauth_at: datetime | None
    email: str
    display_name: str
    tenant_name: str
    tenant_ref: str
    tenant_status: str

    def can(self, permission: str) -> bool:
        return perms.allowed(self.role, permission)

    def sees_site(self, site_id: uuid.UUID) -> bool:
        return self.site_ids is None or site_id in self.site_ids


def settings(request: Request):
    return request.app.state.settings


def db(request: Request):
    return request.app.state.db


def client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


async def csrf_guard(request: Request) -> None:
    """Cookie-authenticated unsafe requests need X-AIV-Request: 1 and a same-origin Origin (D-049)."""
    if request.method not in UNSAFE:
        return
    if request.headers.get("x-aiv-request") != "1":
        raise ApiError("csrf_failed")
    origin = request.headers.get("origin")
    if origin is not None and origin.rstrip("/") != request.app.state.settings.public_app_origin:
        raise ApiError("csrf_failed")
    site = request.headers.get("sec-fetch-site")
    if site is not None and site not in ("same-origin", "none"):
        raise ApiError("csrf_failed")


def scope_sites(scope_mode: str, site_ids) -> tuple[uuid.UUID, ...] | None:
    """AccessScope fails closed (D-022; security review AUTHZ-4): only 'all' means every site. 'sites' is its grant
    list, and 'cameras' (no camera grant table yet) or any unknown mode gets no site at all, never the whole tenant."""
    if scope_mode == "all":
        return None
    if scope_mode == "sites":
        return tuple(site_ids or ())
    return ()


async def optional_principal(request: Request) -> Principal | None:
    token = request.cookies.get(SESSION_COOKIE)
    if not token or len(token) > 200:
        return None
    th = security.token_hash(token)
    async with request.app.state.db.tx() as conn:
        row = await conn.fetchrow("SELECT * FROM authn.session_resolve($1, $2)", th, timings.SESSION_IDLE_S)
    if row is None:
        return None
    return Principal(session_id=row["r_session_id"], token_hash=th, user_id=row["r_user_id"], tenant_id=row["r_tenant_id"],
                     membership_id=row["r_membership_id"], role=row["r_role_key"], scope_mode=row["r_scope_mode"],
                     site_ids=scope_sites(row["r_scope_mode"], row["r_site_ids"]), reauth_at=row["r_reauth_at"],
                     email=row["r_email"], display_name=row["r_display_name"], tenant_name=row["r_tenant_name"],
                     tenant_ref=row["r_tenant_ref"], tenant_status=row["r_tenant_status"])


async def current_principal(request: Request, p: Principal | None = Depends(optional_principal)) -> Principal:
    if p is None:
        raise ApiError("unauthenticated")
    request.state.principal = p
    return p


def require(permission: str):
    """Dependency factory: the session's role must grant `permission`; re-auth ops also need a fresh password check."""
    async def _check(p: Principal = Depends(current_principal)) -> Principal:
        if not p.can(permission):
            raise ApiError("forbidden")
        if permission in perms.REAUTH_OPS:
            fresh = p.reauth_at and (datetime.now(timezone.utc) - p.reauth_at).total_seconds() <= timings.REAUTH_WINDOW_S
            if not fresh:
                raise ApiError("reauth_required")
        return p
    return _check


def scope_filter(p: Principal, column: str, param_index: int) -> tuple[str, list]:
    """SQL fragment that limits rows to the principal's sites (AccessScope, D-022)."""
    if p.site_ids is None:
        return "TRUE", []
    return f"{column} = ANY(${param_index}::uuid[])", [list(p.site_ids)]


# ------------------------------------------------------------------------------------------------- edge devices

@dataclass(frozen=True)
class Device:
    device_id: uuid.UUID
    tenant_id: uuid.UUID
    site_id: uuid.UUID


async def current_device(request: Request) -> Device:
    auth = request.headers.get("authorization", "")
    if not auth.startswith("Bearer "):
        raise ApiError("unauthenticated")
    try:
        claims = security.verify(auth[7:], request.app.state.settings.keys["device_token"], typ="dt+jwt", aud="edge")
        device_id = uuid.UUID(claims["sub"])
    except (security.TokenError, KeyError, ValueError):
        raise ApiError("unauthenticated")
    async with request.app.state.db.tx() as conn:  # revocation is checked on every call, so it takes effect at once
        row = await conn.fetchrow("SELECT * FROM authn.edge_device_status($1)", device_id)
    if row is None or str(row["r_tenant_id"]) != claims.get("tid"):
        raise ApiError("unauthenticated")
    if row["r_status"] != "active":
        raise ApiError("device_revoked")
    return Device(device_id=device_id, tenant_id=row["r_tenant_id"], site_id=row["r_site_id"])


def device_token(device_id: uuid.UUID, tenant_id: uuid.UUID, key: bytes) -> tuple[str, int]:
    now = int(time.time())
    claims = {"sub": str(device_id), "tid": str(tenant_id), "aud": "edge", "iat": now, "nbf": now,
              "exp": now + timings.DEVICE_TOKEN_TTL_S, "jti": uuid.uuid4().hex}
    return security.sign(claims, key, typ="dt+jwt"), timings.DEVICE_TOKEN_TTL_S
