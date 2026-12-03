"""Super Admin (platform) API: /admin/v1 (SAAS-B3.1, D-035, D-044, P2 core).

A SEPARATE small FastAPI app, modelled on internal/app.py: its own database role (app_platform), its own opaque cookie
session (__Host-aiv_adm, only the SHA-256 is stored), its own CSRF check (header X-AIV-Admin + an Origin that must match
the admin origin) and a TOTP second factor (core/totp.py). It is bound to loopback in development and is never routed by
the public proxy.

Strict separation from tenants (never weakened here):
- The process logs in as app_platform, which has USAGE on the schemas but NO table grants and is RLS-bound. It touches
  data ONLY through the platform_adm.* SECURITY DEFINER functions (0015), which return the D-035 tenant column allowlist
  (id, ref, name, country, home_region, status, service_profile, created_at) plus aggregate counts. No function returns a
  camera name, recorder host/IP, tenant user email, event content or snapshot.
- A tenant (__Host-aiv_sid) cookie means nothing here, and an admin (__Host-aiv_adm) cookie means nothing to /api/v1:
  the apps resolve different cookies against different session tables with different roles.

Sign-in is two-staged and fails closed to a second factor: activating a single-use token sets the password and opens an
ENROLL-stage session; TOTP is enrolled and confirmed from that session; only a confirmed code (or, on later logins, a
correct TOTP code presented with the password) opens a FULL session. Overview, tenant reads and suspend/activate need a
FULL session; suspend/activate additionally need a fresh re-auth (D-044).

Run (development): python -m uvicorn --factory aivision_backend.admin.app:create_app --host 127.0.0.1 --port 8010 --no-proxy-headers
"""
from __future__ import annotations

import logging
import os
import uuid
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, FastAPI, Request, Response
from pydantic import BaseModel, Field, field_validator

from aivision_backend.core import errors, security, totp
from aivision_backend.core.db import Database
from aivision_backend.core.errors import ApiError
from aivision_contracts import timings

log = logging.getLogger("aivision.admin")

ADMIN_COOKIE = "__Host-aiv_adm"
CSRF_HEADER = "x-aiv-admin"
UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}
ADMIN_MAX_BODY = 16 * 1024
ACTIVATE_TOKEN_TTL_S = 24 * 3600
TOTP_ISSUER = "Technobren AI Vision Admin"

ACTIVATE_IP = (3600, 30)
LOGIN_IP = (300, 30)            # (window seconds, limit)
LOGIN_PAIR = (900, 10)         # failures for one (email, address): a 15-minute lock
LOGIN_EMAIL = (900, 50)        # failures for one email from everywhere
REAUTH_SESSION = (900, 10)
BUSY_RETRY_S = 5


# --------------------------------------------------------------------------------------------------- settings

@dataclass(frozen=True)
class AdminSettings:
    env: str
    db_platform_dsn: str
    admin_origin: str

    @property
    def production(self) -> bool:
        return self.env == "production"


def platform_dsn(env: str) -> str:
    dsn = os.environ.get("AIV_DB_PLATFORM_DSN")
    if dsn:
        return dsn
    if env == "production":
        raise RuntimeError("production needs AIV_DB_PLATFORM_DSN")
    from aivision_backend.db import devdb
    return devdb.dsn("app_platform", os.environ.get("AIV_DB_NAME", devdb.DEV_DB))


def load_admin_settings(**overrides) -> AdminSettings:
    env = overrides.pop("env", None) or os.environ.get("AIV_ENV", "dev")
    if env not in ("dev", "test", "production"):
        raise RuntimeError(f"AIV_ENV must be dev, test or production, not {env!r}")
    dsn = overrides.pop("db_platform_dsn", None) or platform_dsn(env)
    origin = overrides.pop("admin_origin", None) or os.environ.get("AIV_ADMIN_ORIGIN", "http://localhost:3200")
    return AdminSettings(env=env, db_platform_dsn=dsn, admin_origin=origin.rstrip("/"), **overrides)


# --------------------------------------------------------------------------------------------------- guards

def client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


async def csrf_guard(request: Request) -> None:
    """Cookie-authenticated unsafe requests need X-AIV-Admin: 1 and a same-origin Origin."""
    if request.method not in UNSAFE:
        return
    if request.headers.get(CSRF_HEADER) != "1":
        raise ApiError("csrf_failed")
    origin = request.headers.get("origin")
    if origin is not None and origin.rstrip("/") != request.app.state.settings.admin_origin:
        raise ApiError("csrf_failed")
    site = request.headers.get("sec-fetch-site")
    if site is not None and site not in ("same-origin", "none"):
        raise ApiError("csrf_failed")


@dataclass(frozen=True)
class AdminPrincipal:
    session_id: uuid.UUID
    token_hash: bytes
    admin_user_id: uuid.UUID
    stage: str
    reauth_at: datetime | None
    email: str
    display_name: str
    totp_enabled: bool


async def optional_principal(request: Request) -> AdminPrincipal | None:
    token = request.cookies.get(ADMIN_COOKIE)
    if not token or len(token) > 200:
        return None
    th = security.token_hash(token)
    async with request.app.state.db.tx() as conn:
        row = await conn.fetchrow("SELECT * FROM platform_adm.admin_session_resolve($1, $2)", th, timings.SESSION_IDLE_S)
    if row is None:
        return None
    return AdminPrincipal(session_id=row["r_session_id"], token_hash=th, admin_user_id=row["r_admin_user_id"],
                          stage=row["r_stage"], reauth_at=row["r_reauth_at"], email=row["r_email"],
                          display_name=row["r_display_name"], totp_enabled=row["r_totp_enabled"])


async def current_principal(request: Request, p: AdminPrincipal | None = Depends(optional_principal)) -> AdminPrincipal:
    if p is None:
        raise ApiError("unauthenticated")
    return p


async def require_full(p: AdminPrincipal = Depends(current_principal)) -> AdminPrincipal:
    if p.stage != "full":
        raise ApiError("forbidden", "Finish two-factor enrolment to continue.")
    return p


async def require_reauth(p: AdminPrincipal = Depends(require_full)) -> AdminPrincipal:
    fresh = p.reauth_at and (datetime.now(timezone.utc) - p.reauth_at).total_seconds() <= timings.REAUTH_WINDOW_S
    if not fresh:
        raise ApiError("reauth_required")
    return p


# --------------------------------------------------------------------------------------------------- helpers

def _set_cookie(response: Response, token: str) -> None:
    response.set_cookie(ADMIN_COOKIE, token, max_age=timings.SESSION_ABSOLUTE_S, path="/", secure=True, httponly=True,
                        samesite="strict")


def _limited(window_s: int) -> ApiError:
    return ApiError("rate_limited", headers={"Retry-After": str(window_s)})


async def _rate_hit(db, key: str, rule: tuple[int, int]) -> bool:
    async with db.tx() as conn:
        return bool(await conn.fetchval("SELECT platform_adm.admin_rate_hit($1, $2, $3)", key, rule[0], rule[1]))


async def _password_work(coro):
    try:
        return await coro
    except security.PasswordWorkBusy:
        raise ApiError("rate_limited", headers={"Retry-After": str(BUSY_RETRY_S)}) from None


def _plain_text(v: str, what: str) -> str:
    v = v.strip()
    if not v:
        raise ValueError(f"Enter {what}.")
    problem = security.text_problem(v)
    if problem:
        raise ValueError(problem)
    return v


# --------------------------------------------------------------------------------------------------- bodies

class ActivateIn(BaseModel):
    token: str = Field(min_length=16, max_length=200)
    password: str = Field(min_length=1, max_length=512)
    display_name: str = Field(min_length=1, max_length=120)

    @field_validator("display_name")
    @classmethod
    def _display_name(cls, v: str) -> str:
        return _plain_text(v, "your name")


class LoginIn(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=512)
    totp_code: str | None = Field(default=None, max_length=12)

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        problem = security.text_problem(v)
        if problem:
            raise ValueError(problem)
        return v


class ConfirmIn(BaseModel):
    code: str = Field(min_length=6, max_length=12)


class ReauthIn(BaseModel):
    password: str = Field(min_length=1, max_length=512)


class SuspendIn(BaseModel):
    reason: str = Field(min_length=1, max_length=500)
    mode: str = Field(pattern=r"^(read_only|blocked)$")

    @field_validator("reason")
    @classmethod
    def _reason(cls, v: str) -> str:
        return _plain_text(v, "a reason")


class ActivateTenantIn(BaseModel):
    reason: str = Field(default="Operator reactivation", min_length=1, max_length=500)

    @field_validator("reason")
    @classmethod
    def _reason(cls, v: str) -> str:
        return _plain_text(v, "a reason")


# --------------------------------------------------------------------------------------------------- app

def _body_limit(method: str, path: str) -> int:
    return ADMIN_MAX_BODY


class AdminApp(FastAPI):
    def build_middleware_stack(self):
        return errors.RequestGate(super().build_middleware_stack(), _body_limit)


def session_body(p: AdminPrincipal) -> dict:
    return {"admin_user": {"id": str(p.admin_user_id), "email": p.email, "display_name": p.display_name},
            "stage": p.stage, "totp_enabled": p.totp_enabled, "reauth_at": p.reauth_at}


def create_app(settings: AdminSettings | None = None, *, database: Database | None = None) -> FastAPI:
    settings = settings or load_admin_settings()
    database = database or Database(settings.db_platform_dsn, max_size=4)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        await database.open()
        yield
        await database.close()

    app = AdminApp(title="Technobren AI Vision Super Admin API", lifespan=lifespan, docs_url=None, redoc_url=None,
                   openapi_url=None, max_body_size=ADMIN_MAX_BODY)
    app.state.settings = settings
    app.state.db = database
    errors.install(app)

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        rid = errors.request_id(request.headers.get("x-request-id"))
        request.state.request_id = rid
        response = await call_next(request)
        response.headers["x-request-id"] = rid
        for k, v in errors.SECURITY_HEADERS.items():
            response.headers.setdefault(k, v)
        response.headers.setdefault("cache-control", "no-store")
        return response

    r = APIRouter(prefix="/admin/v1", dependencies=[Depends(csrf_guard)])

    # ------------------------------------------------------------------ auth

    @r.post("/auth/activate", status_code=201)
    async def activate(body: ActivateIn, request: Request, response: Response):
        """Consume a single-use activation token, set the password and open an ENROLL-stage session so TOTP can be set up."""
        await _rate_limit_or_raise(request, (f"adm:activate:ip:{security.rate_subject(client_ip(request))}", ACTIVATE_IP))
        problem = security.password_problem(body.password)
        if problem:
            raise ApiError("validation_failed", extra={"errors": [{"field": "password", "message": problem}]})
        password_hash = await _password_work(security.hash_password_async(body.password))
        token = security.new_token()  # the session token
        async with request.app.state.db.tx() as conn:
            admin_id = await conn.fetchval("SELECT platform_adm.admin_activate($1, $2, $3)",
                                           security.token_hash(body.token), password_hash, body.display_name.strip())
            sid = await conn.fetchval(
                "SELECT platform_adm.admin_session_create($1, $2, 'enroll', $3, $4, $5, $6)", admin_id,
                security.token_hash(token), timings.SESSION_IDLE_S, timings.SESSION_ABSOLUTE_S,
                _ip_or_none(client_ip(request)), request.headers.get("user-agent", ""))
        _set_cookie(response, token)
        return {"admin_user_id": str(admin_id), "session_id": str(sid), "stage": "enroll"}

    @r.post("/auth/login")
    async def login(body: LoginIn, request: Request, response: Response):
        """Password, plus a TOTP code when the admin has enrolled. A not-yet-enrolled admin gets an ENROLL-stage session."""
        email = security.normalize_email(body.email) or body.email.strip().lower()
        ip = client_ip(request)
        sub = security.rate_subject(ip)
        pair_key, email_key = f"adm:login:pair:{sub}|{email}", f"adm:login:email:{email}"
        exceeded = None
        if not await _rate_hit(request.app.state.db, f"adm:login:ip:{sub}", LOGIN_IP):
            exceeded = LOGIN_IP[0]
        elif not await _rate_hit(request.app.state.db, pair_key, LOGIN_PAIR):
            exceeded = LOGIN_PAIR[0]
        elif not await _rate_hit(request.app.state.db, email_key, LOGIN_EMAIL):
            exceeded = LOGIN_EMAIL[0]
        if exceeded is not None:
            raise _limited(exceeded)
        async with request.app.state.db.tx() as conn:
            row = await conn.fetchrow("SELECT * FROM platform_adm.admin_login_lookup($1)", email)
        if row is None or row["r_password_hash"] is None or row["r_status"] != "active":
            await _password_work(security.dummy_verify_async(body.password))
            raise ApiError("invalid_credentials")
        if not await _password_work(security.verify_password_async(body.password, row["r_password_hash"])):
            raise ApiError("invalid_credentials")
        enrolled = row["r_totp_secret"] is not None
        if enrolled:
            if not body.totp_code or not totp.verify(bytes(row["r_totp_secret"]), body.totp_code):
                raise ApiError("invalid_credentials")
            stage = "full"
        else:
            stage = "enroll"  # fail closed: no full session until a second factor is enrolled
        token = security.new_token()
        async with request.app.state.db.tx() as conn:
            sid = await conn.fetchval(
                "SELECT platform_adm.admin_session_create($1, $2, $3, $4, $5, $6, $7)", row["r_admin_user_id"],
                security.token_hash(token), stage, timings.SESSION_IDLE_S, timings.SESSION_ABSOLUTE_S,
                _ip_or_none(ip), request.headers.get("user-agent", ""))
            previous = request.cookies.get(ADMIN_COOKIE)
            if previous:
                await conn.execute("SELECT platform_adm.admin_session_revoke($1)", security.token_hash(previous))
        _set_cookie(response, token)
        return {"session_id": str(sid), "stage": stage}

    @r.get("/auth/session")
    async def session(p: AdminPrincipal = Depends(current_principal)):
        return session_body(p)

    @r.post("/auth/totp/enroll")
    async def totp_enroll(request: Request, p: AdminPrincipal = Depends(current_principal)):
        """Only from an enrol-stage session. Generates and stores a pending secret and returns it for the authenticator app."""
        if p.stage != "enroll":
            raise ApiError("forbidden", "Two-factor is already set up.")
        secret = totp.generate_secret()
        async with request.app.state.db.tx() as conn:
            await conn.execute("SELECT platform_adm.admin_totp_set($1, $2)", p.admin_user_id, secret)
        return {"secret_base32": totp.b32encode(secret),
                "otpauth_uri": totp.otpauth_uri(secret, account=p.email, issuer=TOTP_ISSUER)}

    @r.post("/auth/totp/confirm")
    async def totp_confirm(body: ConfirmIn, request: Request, p: AdminPrincipal = Depends(current_principal)):
        """Verify the first code against the pending secret and promote the session to FULL."""
        if p.stage != "enroll":
            raise ApiError("forbidden", "Two-factor is already set up.")
        async with request.app.state.db.tx() as conn:
            row = await conn.fetchrow("SELECT * FROM platform_adm.admin_totp_secret_for_session($1)", p.token_hash)
            if row is None or row["r_totp_secret"] is None:
                raise ApiError("forbidden", "Start two-factor enrolment first.")
            if not totp.verify(bytes(row["r_totp_secret"]), body.code):
                raise ApiError("invalid_credentials", "The code is not correct.")
            await conn.execute("SELECT platform_adm.admin_session_mark_full($1)", p.token_hash)
        return {"stage": "full"}

    @r.post("/auth/reauth")
    async def reauth(body: ReauthIn, request: Request, p: AdminPrincipal = Depends(require_full)):
        await _rate_limit_or_raise(request, (f"adm:reauth:session:{p.session_id}", REAUTH_SESSION))
        async with request.app.state.db.tx() as conn:
            stored = await conn.fetchval("SELECT platform_adm.admin_session_password_hash($1)", p.token_hash)
        if not stored or not await _password_work(security.verify_password_async(body.password, stored)):
            raise ApiError("invalid_credentials")
        async with request.app.state.db.tx() as conn:
            at = await conn.fetchval("SELECT platform_adm.admin_session_mark_reauth($1)", p.token_hash)
        return {"reauth_at": at}

    @r.post("/auth/logout", status_code=204)
    async def logout(request: Request, response: Response):
        token = request.cookies.get(ADMIN_COOKIE)
        if token:
            async with request.app.state.db.tx() as conn:
                await conn.execute("SELECT platform_adm.admin_session_revoke($1)", security.token_hash(token))
        response.delete_cookie(ADMIN_COOKIE, path="/", secure=True, httponly=True, samesite="strict")
        response.status_code = 204
        return response

    # ------------------------------------------------------------------ platform reads

    @r.get("/overview")
    async def overview(request: Request, _p: AdminPrincipal = Depends(require_full)):
        async with request.app.state.db.tx() as conn:
            o = await conn.fetchrow("SELECT * FROM platform_adm.admin_overview()")
        return {"tenants": {"total": o["r_tenants_total"], "active": o["r_tenants_active"],
                            "suspended": o["r_tenants_suspended"], "closing_closed": o["r_tenants_closing_closed"]},
                "sites": o["r_sites"], "cameras": o["r_cameras"],
                "edges": {"total": o["r_edges_total"], "online": o["r_edges_online"]},
                "users": o["r_users"], "events_24h": o["r_events_24h"], "snapshots": o["r_snapshots"]}

    @r.get("/tenants")
    async def tenants(request: Request, _p: AdminPrincipal = Depends(require_full)):
        async with request.app.state.db.tx() as conn:
            rows = await conn.fetch("SELECT * FROM platform_adm.admin_tenant_list()")
        return {"items": [_tenant_item(row) for row in rows]}

    @r.get("/tenants/{tenant_id}")
    async def tenant_get(tenant_id: uuid.UUID, request: Request, _p: AdminPrincipal = Depends(require_full)):
        async with request.app.state.db.tx() as conn:
            row = await conn.fetchrow("SELECT * FROM platform_adm.admin_tenant_get($1)", tenant_id)
        if row is None:
            raise ApiError("not_found")
        item = _tenant_item(row)
        item["event_count_24h"] = row["r_event_count_24h"]
        return item

    @r.post("/tenants/{tenant_id}/suspend")
    async def suspend(tenant_id: uuid.UUID, body: SuspendIn, request: Request, p: AdminPrincipal = Depends(require_reauth)):
        return await _set_status(request, tenant_id, "suspended", body.mode, body.reason, p)

    @r.post("/tenants/{tenant_id}/activate")
    async def activate_tenant(tenant_id: uuid.UUID, body: ActivateTenantIn, request: Request,
                              p: AdminPrincipal = Depends(require_reauth)):
        return await _set_status(request, tenant_id, "active", "full", body.reason, p)

    app.include_router(r)

    @app.get("/healthz")
    async def healthz():
        return {"ok": True}

    return app


# --------------------------------------------------------------------------------------------------- module helpers

def _ip_or_none(host: str | None):
    import ipaddress
    try:
        return ipaddress.ip_address(host) if host else None
    except ValueError:
        return None


def _tenant_item(row) -> dict:
    return {"id": str(row["r_id"]), "ref": row["r_ref"], "name": row["r_name"], "country": row["r_country"],
            "home_region": row["r_home_region"], "status": row["r_status"], "service_profile": row["r_service_profile"],
            "created_at": row["r_created_at"],
            "counts": {"sites": row["r_site_count"], "cameras": row["r_camera_count"],
                       "edges": row["r_edge_count"], "users": row["r_user_count"]}}


async def _rate_limit_or_raise(request: Request, *rules: tuple[str, tuple[int, int]]) -> None:
    for key, rule in rules:
        if not await _rate_hit(request.app.state.db, key, rule):
            raise _limited(rule[0])


async def _set_status(request: Request, tenant_id: uuid.UUID, status: str, profile: str, reason: str,
                      p: AdminPrincipal) -> dict:
    async with request.app.state.db.tx() as conn:
        row = await conn.fetchrow("SELECT * FROM platform_adm.admin_tenant_set_status($1, $2, $3, $4, $5, $6)",
                                  tenant_id, status, profile, reason, p.admin_user_id, _ip_or_none(client_ip(request)))
    return {"status": row["r_status"], "service_profile": row["r_service_profile"]}
