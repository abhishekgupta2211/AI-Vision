"""Company user management (team): a company admin lists, invites, re-roles, re-scopes, disables and removes the users
of their own tenant (SAAS-B2; permissions user.read / user.manage, company_admin-only, level T).

Every query runs in the tenant context and the authn.* functions filter by the principal's tenant, so a foreign or
missing membership / invitation answers exactly like a missing one (404). user.manage is a re-auth operation, so
api.deps.require() auto-enforces a fresh password check on the write routes. Tenant isolation (RLS) is never weakened:
the membership, scope and status changes here rely on the 0010 triggers to end the member's live viewer sessions.
"""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field, field_validator

from aivision_backend.api.deps import Principal, client_ip, require
from aivision_backend.core import audit, security
from aivision_backend.core.errors import ApiError
from aivision_contracts import permissions as perms

router = APIRouter()

BUILTIN_ROLES = frozenset(perms.ROLE_PERMISSIONS)          # the four seeded roles
INVITE_SCOPES = ("all", "sites")                           # 'cameras' has no grant table yet (D-020)
MEMBER_STATUSES = ("active", "disabled")
INVITE_TTL_S = 14 * 86400                                  # an invitation link is good for two weeks
INVITE_RATE = (3600, 30)                                   # invitations created per tenant per hour
RESEND_RATE = (86400, 3)                                   # resends per invitation per day


def _role(v: str | None) -> str | None:
    if v is not None and v not in BUILTIN_ROLES:
        raise ValueError("Choose one of the built-in roles.")
    return v


def _one_of(values: tuple[str, ...], what: str):
    def check(v: str | None) -> str | None:
        if v is not None and v not in values:
            raise ValueError(f"Choose a valid {what}.")
        return v
    return check


class UserPatch(BaseModel):
    """Only the fields sent are changed. scope_mode 'sites' needs a non-empty site_ids (checked in the handler against
    the tenant's own sites); 'all' clears the grants."""
    role_key: str | None = Field(default=None)
    scope_mode: str | None = Field(default=None)
    site_ids: list[uuid.UUID] | None = Field(default=None)
    status: str | None = Field(default=None)

    @field_validator("role_key")
    @classmethod
    def _v_role(cls, v: str | None) -> str | None:
        return _role(v)

    @field_validator("scope_mode")
    @classmethod
    def _v_scope(cls, v: str | None) -> str | None:
        return _one_of(INVITE_SCOPES, "scope")(v)

    @field_validator("status")
    @classmethod
    def _v_status(cls, v: str | None) -> str | None:
        return _one_of(MEMBER_STATUSES, "status")(v)


class InviteIn(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    role_key: str
    scope_mode: str
    site_ids: list[uuid.UUID] | None = Field(default=None)

    @field_validator("role_key")
    @classmethod
    def _v_role(cls, v: str) -> str:
        if v not in BUILTIN_ROLES:
            raise ValueError("Choose one of the built-in roles.")
        return v

    @field_validator("scope_mode")
    @classmethod
    def _v_scope(cls, v: str) -> str:
        if v not in INVITE_SCOPES:
            raise ValueError("Choose a valid scope.")
        return v


async def _rate(request: Request, key: str, rule: tuple[int, int]) -> None:
    """Count one hit on a fixed-window counter in its own transaction (authn.rate_hit); 429 when the window is full."""
    async with request.app.state.db.tx() as conn:
        ok = await conn.fetchval("SELECT authn.rate_hit($1, $2, $3)", key, rule[0], rule[1])
    if not ok:
        raise ApiError("rate_limited", headers={"Retry-After": str(rule[0])})


async def _member(conn, p: Principal, membership_id: uuid.UUID) -> dict:
    row = await conn.fetchrow("SELECT * FROM authn.members_list($1, $2, $3)", p.tenant_id, p.membership_id, membership_id)
    if row is None:
        raise ApiError("not_found")
    return dict(row)


async def _valid_sites(conn, site_ids) -> None:
    rows = await conn.fetch("SELECT id FROM app.sites WHERE tenant_id = app.tenant_id() AND id = ANY($1::uuid[]) AND deleted_at IS NULL",
                            list(site_ids))
    if {r["id"] for r in rows} != set(site_ids):
        raise ApiError("invalid_reference")


# ------------------------------------------------------------------------------------------------- members

@router.get("/users")
async def list_users(request: Request, p: Principal = Depends(require("user.read"))):
    async with request.app.state.db.tx(p.tenant_id, p.user_id) as conn:
        rows = await conn.fetch("SELECT * FROM authn.members_list($1, $2)", p.tenant_id, p.membership_id)
    return {"items": [dict(r) for r in rows]}


@router.get("/users/{membership_id}")
async def get_user(membership_id: uuid.UUID, request: Request, p: Principal = Depends(require("user.read"))):
    async with request.app.state.db.tx(p.tenant_id, p.user_id) as conn:
        return await _member(conn, p, membership_id)


@router.patch("/users/{membership_id}")
async def update_user(membership_id: uuid.UUID, body: UserPatch, request: Request, p: Principal = Depends(require("user.manage"))):
    if membership_id == p.membership_id:
        raise ApiError("cannot_change_self")
    changes = body.model_dump(exclude_unset=True)
    async with request.app.state.db.tx(p.tenant_id, p.user_id) as conn:
        current = await _member(conn, p, membership_id)
        if not changes:
            return current
        new_role = changes.get("role_key", current["role_key"])
        new_scope = changes.get("scope_mode", current["scope_mode"])
        new_status = changes.get("status", current["status"])
        if new_scope == "sites":
            site_ids = changes.get("site_ids", current["site_ids"])
            if not site_ids:
                raise ApiError("validation_failed", extra={"errors": [{"field": "site_ids", "message": "Choose at least one site."}]})
            await _valid_sites(conn, site_ids)
        else:
            site_ids = []
        await conn.execute("SELECT authn.member_update($1, $2, $3, $4, $5, $6)", p.tenant_id, membership_id, new_role,
                           new_scope, list(site_ids), new_status)
        updated = await _member(conn, p, membership_id)
        await audit.record(conn, tenant_id=p.tenant_id, actor_kind="user", actor_id=p.user_id, action="user.updated",
                           target_type="membership", target_id=membership_id, details={"fields": sorted(changes)}, ip=client_ip(request))
    return updated


@router.delete("/users/{membership_id}", status_code=204)
async def remove_user(membership_id: uuid.UUID, request: Request, p: Principal = Depends(require("user.manage"))):
    if membership_id == p.membership_id:
        raise ApiError("cannot_change_self")
    async with request.app.state.db.tx(p.tenant_id, p.user_id) as conn:
        await _member(conn, p, membership_id)
        await conn.execute("SELECT authn.member_remove($1, $2)", p.tenant_id, membership_id)
        await audit.record(conn, tenant_id=p.tenant_id, actor_kind="user", actor_id=p.user_id, action="user.removed",
                           target_type="membership", target_id=membership_id, ip=client_ip(request))


# ------------------------------------------------------------------------------------------------- invitations

@router.get("/invitations")
async def list_invitations(request: Request, p: Principal = Depends(require("user.read"))):
    async with request.app.state.db.tx(p.tenant_id, p.user_id) as conn:
        rows = await conn.fetch("SELECT * FROM authn.invitations_list($1)", p.tenant_id)
    return {"items": [dict(r) for r in rows]}


@router.post("/invitations", status_code=201)
async def create_invitation(body: InviteIn, request: Request, p: Principal = Depends(require("user.manage"))):
    email_normalized = security.normalize_email(body.email)
    if email_normalized is None:
        raise ApiError("validation_failed", extra={"errors": [{"field": "email", "message": "Enter a valid email address."}]})
    site_ids = list(body.site_ids or []) if body.scope_mode == "sites" else []
    if body.scope_mode == "sites" and not site_ids:
        raise ApiError("validation_failed", extra={"errors": [{"field": "site_ids", "message": "Choose at least one site."}]})
    await _rate(request, f"invite:{p.tenant_id}", INVITE_RATE)
    token = security.new_token()
    async with request.app.state.db.tx(p.tenant_id, p.user_id) as conn:
        if site_ids:
            await _valid_sites(conn, site_ids)
        invitation_id = await conn.fetchval("SELECT authn.invitation_create($1, $2, $3, $4, $5, $6, $7, $8, $9)",
                                            p.tenant_id, body.email.strip(), email_normalized, body.role_key, body.scope_mode,
                                            site_ids, p.membership_id, security.token_hash(token), INVITE_TTL_S)
        await audit.record(conn, tenant_id=p.tenant_id, actor_kind="user", actor_id=p.user_id, action="user.invited",
                           target_type="invitation", target_id=invitation_id,
                           details={"email": email_normalized, "role": body.role_key}, ip=client_ip(request))
    origin = request.app.state.settings.public_app_origin
    await request.app.state.mailer.send(body.email.strip(), "You have been invited to AI Vision", (
        f"You have been invited to join {p.tenant_name} on Technobren AI Vision.\n"
        f"Accept the invitation and set up your access:\n{origin}/accept-invite?token={token}\n\n"
        f"The link expires in 14 days."))
    return {"invitation_id": invitation_id}


@router.delete("/invitations/{invitation_id}", status_code=204)
async def revoke_invitation(invitation_id: uuid.UUID, request: Request, p: Principal = Depends(require("user.manage"))):
    async with request.app.state.db.tx(p.tenant_id, p.user_id) as conn:
        result = await conn.fetchval("SELECT authn.invitation_revoke($1, $2)", p.tenant_id, invitation_id)
        if result is None:
            raise ApiError("not_found")
        if result == "not_pending":
            raise ApiError("conflict", "The invitation is no longer pending.")
        await audit.record(conn, tenant_id=p.tenant_id, actor_kind="user", actor_id=p.user_id, action="user.invite_revoked",
                           target_type="invitation", target_id=invitation_id, ip=client_ip(request))


@router.post("/invitations/{invitation_id}/resend")
async def resend_invitation(invitation_id: uuid.UUID, request: Request, p: Principal = Depends(require("user.manage"))):
    await _rate(request, f"invite:resend:{invitation_id}", RESEND_RATE)
    token = security.new_token()
    async with request.app.state.db.tx(p.tenant_id, p.user_id) as conn:
        row = await conn.fetchrow("SELECT * FROM authn.invitation_resend($1, $2, $3, $4)", p.tenant_id, invitation_id,
                                  security.token_hash(token), INVITE_TTL_S)
        if row["r_result"] == "not_found":
            raise ApiError("not_found")
        if row["r_result"] == "not_pending":
            raise ApiError("conflict", "The invitation is no longer pending.")
        await audit.record(conn, tenant_id=p.tenant_id, actor_kind="user", actor_id=p.user_id, action="user.invite_resent",
                           target_type="invitation", target_id=invitation_id, ip=client_ip(request))
    origin = request.app.state.settings.public_app_origin
    await request.app.state.mailer.send(row["r_email"], "Your AI Vision invitation", (
        f"You have been invited to join {p.tenant_name} on Technobren AI Vision.\n"
        f"Accept the invitation and set up your access:\n{origin}/accept-invite?token={token}\n\n"
        f"The link expires in 14 days."))
    return {"status": "sent"}
