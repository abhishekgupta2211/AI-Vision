"""Registration, login, sessions and step-up re-authentication (SAAS-B2.1-4, SEC-B19-01/02, D-077, D-078, D-223)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field

from aivision_backend.api.deps import SESSION_COOKIE, Principal, client_ip, current_principal
from aivision_backend.core import audit, security
from aivision_backend.core.db import set_tenant
from aivision_backend.core.errors import ApiError
from aivision_contracts import permissions as perms
from aivision_contracts import timings

router = APIRouter()


class RegisterIn(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    company_name: str = Field(min_length=1, max_length=160)
    country: str = Field(pattern=r"^[A-Z]{2}$")
    home_region: str = Field(min_length=1, max_length=40)


class RegisterCompleteIn(BaseModel):
    token: str = Field(min_length=16, max_length=200)
    password: str = Field(min_length=1, max_length=512)
    display_name: str = Field(min_length=1, max_length=120)


class LoginIn(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=512)


class ReauthIn(BaseModel):
    password: str = Field(min_length=1, max_length=512)


def _set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(SESSION_COOKIE, token, max_age=timings.SESSION_ABSOLUTE_S, path="/", secure=True, httponly=True,
                        samesite="lax")


async def _rate(conn, key: str, window_s: int, limit: int) -> None:
    if not await conn.fetchval("SELECT authn.rate_hit($1, $2, $3)", key, window_s, limit):
        raise ApiError("rate_limited", headers={"Retry-After": str(window_s)})


def session_body(p: Principal) -> dict:
    return {"user": {"id": p.user_id, "email": p.email, "display_name": p.display_name},
            "tenant": {"id": p.tenant_id, "name": p.tenant_name, "ref": p.tenant_ref, "status": p.tenant_status},
            "membership": {"id": p.membership_id, "role": p.role, "scope_mode": p.scope_mode,
                           "site_ids": None if p.site_ids is None else list(p.site_ids)},
            "permissions": sorted(perms.ROLE_PERMISSIONS.get(p.role, ())),
            "reauth_at": p.reauth_at}


@router.get("/regions")
async def regions(request: Request):
    async with request.app.state.db.tx() as conn:
        rows = await conn.fetch("SELECT key, name, country FROM catalog.regions WHERE signup_enabled ORDER BY name")
    return {"items": [dict(r) for r in rows]}


@router.post("/auth/register", status_code=202)
async def register(body: RegisterIn, request: Request):
    """Stores the request only and mails a link; the password is set at completion (D-223). The answer is identical
    whether or not the email already has an account."""
    email = security.normalize_email(body.email)
    if email is None:
        raise ApiError("validation_failed", extra={"errors": [{"field": "email", "message": "Enter a valid email address."}]})
    origin = request.app.state.settings.public_app_origin
    async with request.app.state.db.tx() as conn:
        await _rate(conn, f"register:ip:{client_ip(request)}", 3600, 20)
        await _rate(conn, f"register:email:{email}", 3600, 5)
        if await conn.fetchval("SELECT authn.email_registered($1)", email):
            subject, text = "Your AI Vision account", (
                f"Someone asked to register {body.company_name!r} with this email address, which already has an account.\n"
                f"Sign in at {origin}/login. If this was not you, ignore this message.")
        else:
            token = security.new_token()
            await conn.fetchval("SELECT authn.registration_create($1, $2, $3, $4, $5, $6, $7)", body.email.strip(), email,
                                body.company_name.strip(), body.country, body.home_region, security.token_hash(token),
                                timings.REGISTRATION_TOKEN_TTL_S)
            subject, text = "Confirm your AI Vision registration", (
                f"Confirm your email address and set your password:\n{origin}/register/complete?token={token}\n\n"
                f"The link works once and expires in 24 hours.")
    await request.app.state.mailer.send(body.email.strip(), subject, text)
    return {"status": "accepted", "message": "If the details are valid, we sent an email with the next step."}


@router.post("/auth/register/complete", status_code=201)
async def register_complete(body: RegisterCompleteIn, request: Request, response: Response):
    problem = security.password_problem(body.password)
    if problem:
        raise ApiError("validation_failed", extra={"errors": [{"field": "password", "message": problem}]})
    session_token = security.new_token()
    async with request.app.state.db.tx() as conn:  # own transaction: failed attempts still count
        await _rate(conn, f"complete:ip:{client_ip(request)}", 3600, 30)
    async with request.app.state.db.tx() as conn:
        row = await conn.fetchrow("SELECT * FROM authn.registration_complete($1, $2, $3, $4, $5, $6, $7, $8)",
                                  security.token_hash(body.token), security.hash_password(body.password), body.display_name.strip(),
                                  security.token_hash(session_token), timings.SESSION_IDLE_S, timings.SESSION_ABSOLUTE_S,
                                  audit.ip_or_none(client_ip(request)), request.headers.get("user-agent", ""))
        await set_tenant(conn, row["r_tenant_id"])
        await audit.record(conn, tenant_id=row["r_tenant_id"], actor_kind="user", actor_id=row["r_user_id"],
                           action="tenant.registered", target_type="tenant", target_id=row["r_tenant_id"], ip=client_ip(request))
    _set_session_cookie(response, session_token)
    return {"tenant_id": row["r_tenant_id"], "user_id": row["r_user_id"]}


@router.post("/auth/login")
async def login(body: LoginIn, request: Request, response: Response):
    email = security.normalize_email(body.email) or body.email.strip().lower()
    async with request.app.state.db.tx() as conn:
        await _rate(conn, f"login:ip:{client_ip(request)}", 300, 30)
        await _rate(conn, f"login:email:{email}", 900, 10)
        row = await conn.fetchrow("SELECT * FROM authn.login_lookup($1)", email)
    if row is None:
        security.dummy_verify(body.password)
        raise ApiError("invalid_credentials")
    if not security.verify_password(body.password, row["r_password_hash"]):
        raise ApiError("invalid_credentials")
    session_token = security.new_token()
    async with request.app.state.db.tx() as conn:
        s = await conn.fetchrow("SELECT * FROM authn.session_create($1, $2, $3, $4, $5, $6)", row["r_user_id"],
                                security.token_hash(session_token), timings.SESSION_IDLE_S, timings.SESSION_ABSOLUTE_S,
                                audit.ip_or_none(client_ip(request)), request.headers.get("user-agent", ""))
        await set_tenant(conn, s["r_tenant_id"])
        await audit.record(conn, tenant_id=s["r_tenant_id"], actor_kind="user", actor_id=row["r_user_id"], action="auth.login",
                           target_type="session", target_id=s["r_session_id"], ip=client_ip(request))
    _set_session_cookie(response, session_token)
    return {"status": "signed_in"}


@router.post("/auth/logout", status_code=204)
async def logout(request: Request, response: Response):
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        async with request.app.state.db.tx() as conn:
            await conn.execute("SELECT authn.session_revoke($1)", security.token_hash(token))
    response.delete_cookie(SESSION_COOKIE, path="/", secure=True, httponly=True, samesite="lax")
    response.status_code = 204
    return response


@router.get("/auth/session")
async def session(p: Principal = Depends(current_principal)):
    return session_body(p)


@router.post("/auth/reauth")
async def reauth(body: ReauthIn, request: Request, p: Principal = Depends(current_principal)):
    async with request.app.state.db.tx() as conn:
        await _rate(conn, f"reauth:session:{p.session_id}", 900, 10)
        stored = await conn.fetchval("SELECT authn.session_password_hash($1)", p.token_hash)
    if not stored or not security.verify_password(body.password, stored):
        raise ApiError("invalid_credentials")
    async with request.app.state.db.tx(p.tenant_id, p.user_id) as conn:
        at = await conn.fetchval("SELECT authn.session_mark_reauth($1)", p.token_hash)
        await audit.record(conn, tenant_id=p.tenant_id, actor_kind="user", actor_id=p.user_id, action="auth.reauth",
                           target_type="session", target_id=p.session_id, ip=client_ip(request))
    return {"reauth_at": at}
