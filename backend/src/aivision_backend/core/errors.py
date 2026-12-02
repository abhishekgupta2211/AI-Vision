"""RFC 9457 problem responses with stable codes (D-220). Bodies never echo ids or input, so a foreign id and a missing
id give byte-identical answers; the request id travels only in the X-Request-ID header.

RequestGate is the early answer both ASGI apps put outside the framework: a declared Content-Length over the route's
limit is refused before one body byte is read, with the same problem+json, request id and security headers as every
other answer (security review ACI-07; Starlette's own Content-Length refusal is a bare text/plain 413 sent outside the
app). The internal API also refuses an unknown service token there, before any body is read.
"""
from __future__ import annotations

import logging
import uuid
from collections.abc import Callable

import asyncpg
from fastapi import Request
from fastapi.exception_handlers import http_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from aivision_contracts.errors import ERRORS

log = logging.getLogger("aivision.api")

SECURITY_HEADERS = {
    "x-content-type-options": "nosniff",
    "referrer-policy": "no-referrer",
    "x-frame-options": "DENY",
    "cross-origin-resource-policy": "same-origin",
    "content-security-policy": "default-src 'none'; frame-ancestors 'none'",
    "permissions-policy": "camera=(), microphone=(), geolocation=()",
}

# Problems raised by the framework itself rather than by a handler: the request body limit answers 413 (ACI-07), and a
# body the JSON parser gives up on (nesting deeper than its recursion limit, an integer over 4300 digits) is 400
# "There was an error parsing the body". That is the same client error as malformed JSON, which FastAPI already answers
# as a validation error, so it gets the same validation_failed problem instead of a bare {"detail": ...} (D-220).
_FRAMEWORK_STATUS = {400: "validation_failed", 413: "payload_too_large"}

# Characters PostgreSQL refuses in text or jsonb (22021 NUL, 22P05 \u0000 in jsonb), and strings asyncpg cannot encode
# (a lone surrogate from a JSON "\ud800" escape): client input, answered 422 instead of a logged 500.
_BAD_TEXT = (asyncpg.exceptions.CharacterNotInRepertoireError, asyncpg.exceptions.UntranslatableCharacterError)


class ApiError(Exception):
    def __init__(self, code: str, detail: str | None = None, *, headers: dict | None = None, extra: dict | None = None) -> None:
        if code not in ERRORS:
            raise ValueError(f"unknown error code {code}")
        super().__init__(code)
        self.code, self.detail, self.headers, self.extra = code, detail, headers or {}, extra or {}


def problem(code: str, detail: str | None = None, headers: dict | None = None, extra: dict | None = None) -> JSONResponse:
    spec = ERRORS[code]
    body = {"type": f"https://errors.technobren.ai/{code}", "title": spec.title, "status": spec.status, "code": code}
    if detail:
        body["detail"] = detail
    if extra:
        body.update(extra)
    return JSONResponse(body, status_code=spec.status, media_type="application/problem+json", headers=headers)


def request_id(value: str | None) -> str:
    """The caller's X-Request-ID when it is short and plain, otherwise a new one."""
    if not value or len(value) > 64 or not all(c.isalnum() or c in "-_" for c in value):
        return uuid.uuid4().hex
    return value


def header(scope, name: bytes) -> str | None:
    """First value of a request header straight from the ASGI scope (name in lower case)."""
    return next((v.decode("latin-1") for k, v in scope.get("headers", ()) if k == name), None)


def declared_length(scope) -> int | None:
    """The Content-Length the client declared; None when absent or not one plain number (servers refuse those)."""
    values = [v for k, v in scope.get("headers", ()) if k == b"content-length"]
    if len(values) != 1 or not values[0].strip().isdigit():
        return None
    return int(values[0].strip())


class RequestGate:
    """Outer ASGI layer: answers before the framework, and before any body byte is read, when the declared body is larger
    than limit_for(method, path) (413 payload_too_large) or when gate(scope) names an error code. A streamed body
    without Content-Length is still counted and cut off by the framework's own limit (max_body_size)."""

    def __init__(self, app, limit_for: Callable[[str, str], int], gate: Callable[[dict], str | None] | None = None) -> None:
        self.app, self.limit_for, self.gate = app, limit_for, gate

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] == "http":
            code = None
            declared = declared_length(scope)
            if declared is not None and declared > self.limit_for(scope["method"], scope["path"]):
                code = "payload_too_large"
            elif self.gate is not None:
                code = self.gate(scope)
            if code:
                headers = {"x-request-id": request_id(header(scope, b"x-request-id")), **SECURITY_HEADERS,
                           "cache-control": "no-store"}
                await problem(code, headers=headers)(scope, receive, send)
                return
        await self.app(scope, receive, send)


def from_db(exc: asyncpg.PostgresError) -> ApiError | None:
    if isinstance(exc, asyncpg.exceptions.RaiseError) and str(exc) in ERRORS:
        return ApiError(str(exc))
    if isinstance(exc, asyncpg.exceptions.UniqueViolationError):
        return ApiError("conflict", "An object with the same name or key already exists.")
    if isinstance(exc, asyncpg.exceptions.ForeignKeyViolationError):
        return ApiError("invalid_reference")
    if isinstance(exc, (asyncpg.exceptions.CheckViolationError, asyncpg.exceptions.NotNullViolationError,
                        asyncpg.exceptions.StringDataRightTruncationError) + _BAD_TEXT):
        return ApiError("validation_failed")
    if type(exc) is asyncpg.exceptions.DataError and isinstance(exc.__cause__, UnicodeEncodeError):
        return ApiError("validation_failed")  # asyncpg could not encode a query argument (lone surrogate)
    return None


def install(app) -> None:
    @app.exception_handler(ApiError)
    async def _api_error(request: Request, exc: ApiError):
        return problem(exc.code, exc.detail, exc.headers, exc.extra)

    @app.exception_handler(StarletteHTTPException)
    async def _http(request: Request, exc: StarletteHTTPException):
        code = _FRAMEWORK_STATUS.get(exc.status_code)
        if code:
            return problem(code)
        return await http_exception_handler(request, exc)  # everything else keeps FastAPI's default answer

    @app.exception_handler(RequestValidationError)
    async def _validation(request: Request, exc: RequestValidationError):
        fields = [{"field": ".".join(str(x) for x in e.get("loc", ())[1:]), "message": e.get("msg", "")} for e in exc.errors()]
        return problem("validation_failed", extra={"errors": fields})

    @app.exception_handler(asyncpg.PostgresError)
    async def _db(request: Request, exc: asyncpg.PostgresError):
        mapped = from_db(exc)
        if mapped:
            return problem(mapped.code, mapped.detail)
        log.exception("database error", extra={"request_id": getattr(request.state, "request_id", None)})
        return problem("internal_error")

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception):
        log.exception("unhandled error", extra={"request_id": getattr(request.state, "request_id", None)})
        return problem("internal_error")
