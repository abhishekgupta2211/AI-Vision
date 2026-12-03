"""Registration, login, sessions and step-up re-authentication (SAAS-B2.1-4, SEC-B19-01/02, D-077, D-078, D-223).

Rate limits are counted in their own transaction, committed before any check that can fail, so refused and failing
requests still count (security review ACI-05). Password hashing runs off the event loop (ACI-06).

Login limits (ACI-08; design: delay after 5 failures, lock at 10). Failures are counted, successes are not: each attempt
reserves one failure on its counters before the password check, and a successful sign-in clears them.
- every attempt from one address: LOGIN_IP (anti-automation; bounds the scrypt work one address can cause);
- failures for one email from one address: LOGIN_PAIR, the hard 15-minute lock. Attempts from other addresses do not
  count, so nobody can lock a user out from somewhere else;
- failures for one email from all addresses: LOGIN_EMAIL, a much higher bound on distributed guessing. It never refuses
  an address that signed in to this account within LOGIN_KNOWN_S, so a user keeps access from their usual address.
  Known gap (deferred): about LOGIN_EMAIL failures spread over many addresses still refuse a correct password from an
  address the account has not used (new device, mobile CGNAT, travel) for one window. Closing it needs a one-time unlock
  link mailed to the account's mailbox: a new token table (migration), an unlock endpoint that marks the address known,
  its own rate limit and the MAIL_ALL budget.

Every per-address limit is only as good as the client address: api/app.py (ClientAddressMiddleware) takes it from the
connection, or from X-Forwarded-For only behind a proxy listed in AIV_TRUSTED_PROXIES that overwrites the header
(infrastructure/caddy). Per-address rate keys use security.rate_subject: an IPv6 client counts as its /64, so one host
cannot rotate through its own addresses for fresh budgets. Because one address is never the only bound, registration
and account mail also have address-independent ceilings (REGISTER_ALL, MAIL_ALL; security review ACI-01 item 5). They
are counted last, after the per-address and per-email rules, so one address that is already refused cannot use up
everybody's budget. A refusal by a global ceiling is logged as a WARNING (at most once a minute per ceiling), the hook
for alerting: sign-up for every tenant is blocked until the window ends.

A successful login revokes the session behind the cookie the browser sent, if any: the browser replaces that cookie
with the new one, so the old session could only linger (its viewer sessions ended only at expiry) or be replayed.

Text input is checked for control characters and lone surrogates (security.text_problem) before it is used in a rate
key or reaches PostgreSQL, so a NUL is a 422, not a logged 500 (NUL finding of the round-1 verification).
"""
from __future__ import annotations

import logging
import time

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field, field_validator

from aivision_backend.api.deps import SESSION_COOKIE, Principal, client_ip, current_principal
from aivision_backend.core import audit, security
from aivision_backend.core.db import set_tenant
from aivision_backend.core.errors import ApiError
from aivision_contracts import permissions as perms
from aivision_contracts import timings

router = APIRouter()
log = logging.getLogger("aivision.api.auth")

REGISTER_IP = (3600, 20)            # (window seconds, limit)
REGISTER_EMAIL = (3600, 5)
COMPLETE_IP = (3600, 30)
LOGIN_IP = (300, 30)
LOGIN_PAIR = (900, 10)
LOGIN_EMAIL = (900, 50)
INVITE_LOOKUP_IP = (3600, 60)      # accept-invite page token lookups per address
INVITE_ACCEPT_IP = (3600, 30)      # invitation acceptances per address
LOGIN_KNOWN_S = 30 * 86400         # an address that signed in to the account this recently is "known" for it
REAUTH_SESSION = (900, 10)
REGISTER_ALL_KEY, REGISTER_ALL = "register:all", (3600, 300)  # registration requests per hour, all addresses together
MAIL_ALL_KEY, MAIL_ALL = "mail:all", (3600, 600)              # account mail per hour, every flow (registration; reset later)
BUSY_RETRY_S = 5                    # Retry-After when too many password checks are queued (security.PasswordWorkBusy)
_KNOWN_MAX = 2**31 - 1              # the known-address marker is never "exceeded"
GLOBAL_WARN_EVERY_S = 60
_global_warned: dict[str, float] = {}


def _plain_text(v: str, what: str) -> str:
    v = v.strip()
    if not v:
        raise ValueError(f"Enter {what}.")
    problem = security.text_problem(v)
    if problem:
        raise ValueError(problem)
    return v


class RegisterIn(BaseModel):
    """Every field is checked here or before the branch on whether the email has an account, so a refused request is
    answered the same way for both (ACI-05)."""
    email: str = Field(min_length=3, max_length=254)
    company_name: str = Field(min_length=1, max_length=160)
    country: str = Field(pattern=r"^[A-Z]{2}$")
    home_region: str = Field(pattern=r"^[a-z0-9-]{1,40}$")

    @field_validator("company_name")
    @classmethod
    def _company(cls, v: str) -> str:
        return _plain_text(v, "a company name")


class RegisterCompleteIn(BaseModel):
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

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        """The raw email names rate counters and goes to PostgreSQL: a NUL used to fail there (500, uncounted, logged)."""
        problem = security.text_problem(v)
        if problem:
            raise ValueError(problem)
        return v


class ReauthIn(BaseModel):
    password: str = Field(min_length=1, max_length=512)


class InviteLookupIn(BaseModel):
    token: str = Field(min_length=16, max_length=200)


class InviteAcceptIn(BaseModel):
    token: str = Field(min_length=16, max_length=200)
    password: str | None = Field(default=None, max_length=512)
    display_name: str | None = Field(default=None, max_length=120)

    @field_validator("display_name")
    @classmethod
    def _display_name(cls, v: str | None) -> str | None:
        return None if v is None else _plain_text(v, "your name")


def _set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(SESSION_COOKIE, token, max_age=timings.SESSION_ABSOLUTE_S, path="/", secure=True, httponly=True,
                        samesite="lax")


def _limited(window_s: int) -> ApiError:
    return ApiError("rate_limited", headers={"Retry-After": str(window_s)})


async def _hit(conn, key: str, rule: tuple[int, int]) -> bool:
    return bool(await conn.fetchval("SELECT authn.rate_hit($1, $2, $3)", key, rule[0], rule[1]))


async def _count(request: Request, *rules: tuple[str, tuple[int, int]]) -> None:
    """Count one hit on each rule, in order, in a transaction of its own that commits before the request's work, so the
    hits stay counted whatever happens next. Stops at the first exceeded rule and raises 429 with its window."""
    exceeded = exceeded_key = None
    async with request.app.state.db.tx() as conn:
        for key, rule in rules:
            if not await _hit(conn, key, rule):
                exceeded, exceeded_key = rule[0], key
                break
    if exceeded is not None:
        if exceeded_key in (REGISTER_ALL_KEY, MAIL_ALL_KEY):  # the global ceilings
            _warn_global(exceeded_key)
        raise _limited(exceeded)


def _warn_global(key: str) -> None:
    now = time.monotonic()
    if now - _global_warned.get(key, -GLOBAL_WARN_EVERY_S) >= GLOBAL_WARN_EVERY_S:
        _global_warned[key] = now
        log.warning("global rate ceiling %s reached: requests from every address are refused until its window ends", key)


def _ip_key(request: Request) -> str:
    return security.rate_subject(client_ip(request))


async def _password_work(coro):
    """Await an off-loop scrypt call; a full queue answers 429 instead of making the caller wait (ACI-06)."""
    try:
        return await coro
    except security.PasswordWorkBusy:
        raise ApiError("rate_limited", headers={"Retry-After": str(BUSY_RETRY_S)}) from None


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
    await _count(request, (f"register:ip:{_ip_key(request)}", REGISTER_IP), (f"register:email:{email}", REGISTER_EMAIL),
                 (REGISTER_ALL_KEY, REGISTER_ALL), (MAIL_ALL_KEY, MAIL_ALL))  # global ceilings last (see the module notes)
    async with request.app.state.db.tx() as conn:
        # checked for both branches below, so an unknown region cannot tell registered emails apart (ACI-05)
        if not await conn.fetchval("SELECT EXISTS (SELECT 1 FROM catalog.regions WHERE key = $1 AND signup_enabled)", body.home_region):
            raise ApiError("invalid_reference")
        if await conn.fetchval("SELECT authn.email_registered($1)", email):
            # fixed text: nothing the requester typed goes into mail sent to someone else (ACI-11)
            subject, text = "Your AI Vision account", (
                "Someone tried to register a new organisation with this email address, which already has an account.\n"
                f"Sign in at {origin}/login. If this was not you, ignore this message.")
        else:
            token = security.new_token()
            await conn.fetchval("SELECT authn.registration_create($1, $2, $3, $4, $5, $6, $7)", body.email.strip(), email,
                                body.company_name, body.country, body.home_region, security.token_hash(token),
                                timings.REGISTRATION_TOKEN_TTL_S)
            subject, text = "Confirm your AI Vision registration", (
                f"Confirm your email address and set your password:\n{origin}/register/complete?token={token}\n\n"
                f"The link works once and expires in 24 hours.")
    await request.app.state.mailer.send(body.email.strip(), subject, text)
    return {"status": "accepted", "message": "If the details are valid, we sent an email with the next step."}


@router.post("/auth/register/complete", status_code=201)
async def register_complete(body: RegisterCompleteIn, request: Request, response: Response):
    await _count(request, (f"complete:ip:{_ip_key(request)}", COMPLETE_IP))
    link = security.token_hash(body.token)
    async with request.app.state.db.tx() as conn:
        # the link is checked before any scrypt work (ACI-06); its email feeds the password rule (ACI-12)
        email = await conn.fetchval("SELECT authn.registration_email($1)", link)
    problem = security.password_problem(body.password, email)
    if problem:
        raise ApiError("validation_failed", extra={"errors": [{"field": "password", "message": problem}]})
    password_hash = await _password_work(security.hash_password_async(body.password))
    session_token = security.new_token()
    async with request.app.state.db.tx() as conn:
        row = await conn.fetchrow("SELECT * FROM authn.registration_complete($1, $2, $3, $4, $5, $6, $7, $8)",
                                  link, password_hash, body.display_name.strip(),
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
    ip = client_ip(request)
    sub = security.rate_subject(ip)
    # One prefix per counter, and the address (which never contains '|') before the free-text email, so no typed
    # "email" can name another counter: "victim@x|1.2.3.4" must not be the pair counter of victim@x at 1.2.3.4.
    pair_key, email_key, known_key = f"login:pair:{sub}|{email}", f"login:email:{email}", f"login:known:{sub}|{email}"
    exceeded = None
    async with request.app.state.db.tx() as conn:  # own transaction: the reservations below count even if the check fails
        if not await _hit(conn, f"login:ip:{sub}", LOGIN_IP):
            exceeded = LOGIN_IP[0]
        elif not await _hit(conn, pair_key, LOGIN_PAIR):
            exceeded = LOGIN_PAIR[0]
        elif not await _hit(conn, email_key, LOGIN_EMAIL) and not await conn.fetchval(
                "SELECT authn.rate_count($1, $2)", known_key, LOGIN_KNOWN_S):
            exceeded = LOGIN_EMAIL[0]
    if exceeded is not None:
        raise _limited(exceeded)
    async with request.app.state.db.tx() as conn:
        row = await conn.fetchrow("SELECT * FROM authn.login_lookup($1)", email)
    if row is None:
        await _password_work(security.dummy_verify_async(body.password))
        raise ApiError("invalid_credentials")
    if not await _password_work(security.verify_password_async(body.password, row["r_password_hash"])):
        raise ApiError("invalid_credentials")
    session_token = security.new_token()
    async with request.app.state.db.tx() as conn:
        s = await conn.fetchrow("SELECT * FROM authn.session_create($1, $2, $3, $4, $5, $6)", row["r_user_id"],
                                security.token_hash(session_token), timings.SESSION_IDLE_S, timings.SESSION_ABSOLUTE_S,
                                audit.ip_or_none(ip), request.headers.get("user-agent", ""))
        # success: this attempt was not a failure, so the failure counters start again, and the address becomes known
        await conn.execute("SELECT authn.rate_clear($1::text[])", [pair_key, email_key])
        # a 1-second window restarts the marker's window at every sign-in, so rate_count(known_key, LOGIN_KNOWN_S) means
        # "signed in from this address within LOGIN_KNOWN_S", counted from the latest sign-in, not the first
        await conn.fetchval("SELECT authn.rate_hit($1, 1, $2)", known_key, _KNOWN_MAX)
        previous = request.cookies.get(SESSION_COOKIE)
        if previous:  # replaced in the browser by the new cookie below: end it (its viewer sessions end with it, 0010)
            await conn.execute("SELECT authn.session_revoke($1)", security.token_hash(previous))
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
    await _count(request, (f"reauth:session:{p.session_id}", REAUTH_SESSION))
    async with request.app.state.db.tx() as conn:
        stored = await conn.fetchval("SELECT authn.session_password_hash($1)", p.token_hash)
    if not stored or not await _password_work(security.verify_password_async(body.password, stored)):
        raise ApiError("invalid_credentials")
    async with request.app.state.db.tx(p.tenant_id, p.user_id) as conn:
        at = await conn.fetchval("SELECT authn.session_mark_reauth($1)", p.token_hash)
        await audit.record(conn, tenant_id=p.tenant_id, actor_kind="user", actor_id=p.user_id, action="auth.reauth",
                           target_type="session", target_id=p.session_id, ip=client_ip(request))
    return {"reauth_at": at}


@router.post("/auth/invitations/lookup")
async def invitation_lookup(body: InviteLookupIn, request: Request):
    """Public: the accept-invite page reads the invitation before sign-in. The answer is uniform (token_invalid /
    already_used), so nothing about who was invited can be enumerated. needs_account tells the page whether to ask for a
    password and name (no account yet for this email) or just a confirmation (an existing user joining another tenant)."""
    await _count(request, (f"invite_lookup:ip:{_ip_key(request)}", INVITE_LOOKUP_IP))
    async with request.app.state.db.tx() as conn:
        row = await conn.fetchrow("SELECT * FROM authn.invitation_lookup($1)", security.token_hash(body.token))
    return {"email": row["r_email"], "company_name": row["r_company_name"], "role_key": row["r_role_key"],
            "needs_account": row["r_needs_account"]}


@router.post("/auth/invitations/accept", status_code=201)
async def invitation_accept(body: InviteAcceptIn, request: Request, response: Response):
    """Public: consume a pending invitation. A brand-new email needs a password (validated like registration, email not
    allowed in it) and a display name and gets an account; an existing user is reused. Either way a membership and a
    session are created and the browser is signed in. Replaying an accepted link is 409 already_used."""
    await _count(request, (f"invite_accept:ip:{_ip_key(request)}", INVITE_ACCEPT_IP))
    link = security.token_hash(body.token)
    async with request.app.state.db.tx() as conn:
        # the link is checked before any scrypt work; its email feeds the password rule (ACI-06/ACI-12)
        info = await conn.fetchrow("SELECT * FROM authn.invitation_lookup($1)", link)
    password_hash = display_name = None
    if info["r_needs_account"]:
        if not body.password or not body.display_name:
            field = "password" if not body.password else "display_name"
            raise ApiError("validation_failed", extra={"errors": [{"field": field, "message": "This field is required."}]})
        problem = security.password_problem(body.password, info["r_email"])
        if problem:
            raise ApiError("validation_failed", extra={"errors": [{"field": "password", "message": problem}]})
        password_hash = await _password_work(security.hash_password_async(body.password))
        display_name = body.display_name.strip()
    session_token = security.new_token()
    async with request.app.state.db.tx() as conn:
        row = await conn.fetchrow("SELECT * FROM authn.invitation_accept($1, $2, $3, $4, $5, $6, $7, $8)", link,
                                  password_hash, display_name, security.token_hash(session_token), timings.SESSION_IDLE_S,
                                  timings.SESSION_ABSOLUTE_S, audit.ip_or_none(client_ip(request)), request.headers.get("user-agent", ""))
        await set_tenant(conn, row["r_tenant_id"])
        await audit.record(conn, tenant_id=row["r_tenant_id"], actor_kind="user", actor_id=row["r_user_id"],
                           action="user.joined", target_type="membership", target_id=row["r_membership_id"], ip=client_ip(request))
    _set_session_cookie(response, session_token)
    return {"tenant_id": row["r_tenant_id"], "membership_id": row["r_membership_id"]}
