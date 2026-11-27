"""RFC 9457 problem responses with stable codes (D-220). Bodies never echo ids or input, so a foreign id and a missing
id give byte-identical answers; the request id travels only in the X-Request-ID header."""
from __future__ import annotations

import logging

import asyncpg
from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from aivision_contracts.errors import ERRORS

log = logging.getLogger("aivision.api")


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


def from_db(exc: asyncpg.PostgresError) -> ApiError | None:
    if isinstance(exc, asyncpg.exceptions.RaiseError) and str(exc) in ERRORS:
        return ApiError(str(exc))
    if isinstance(exc, asyncpg.exceptions.UniqueViolationError):
        return ApiError("conflict", "An object with the same name or key already exists.")
    if isinstance(exc, asyncpg.exceptions.ForeignKeyViolationError):
        return ApiError("invalid_reference")
    if isinstance(exc, (asyncpg.exceptions.CheckViolationError, asyncpg.exceptions.NotNullViolationError,
                        asyncpg.exceptions.StringDataRightTruncationError)):
        return ApiError("validation_failed")
    return None


def install(app) -> None:
    @app.exception_handler(ApiError)
    async def _api_error(request: Request, exc: ApiError):
        return problem(exc.code, exc.detail, exc.headers, exc.extra)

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
