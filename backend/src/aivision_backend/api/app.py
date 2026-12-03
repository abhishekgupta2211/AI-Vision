"""Tenant API application: /api/v1 (browser, cookie session) and /edge/v1 (edge devices, bearer tokens).

Run (development): python -m uvicorn --factory aivision_backend.api.app:create_app --host 127.0.0.1 --port 8000 --no-proxy-headers

Client address (security review ACI-01, ACI-08). Rate limits, the login lock, audit rows, sessions and edge last_ip use
the client address, so the app decides it itself, in its outermost layer (ClientAddressMiddleware):
- The peer is taken from the connection (uvicorn's transport), so uvicorn's own proxy-header rewrite cannot change it.
  Launchers still pass --no-proxy-headers (tests/repo/test_launchers.py checks every uvicorn command line).
- X-Forwarded-For is honoured only when that peer is listed in AIV_TRUSTED_PROXIES (comma-separated IP addresses or
  CIDR networks; empty by default). The header is then read from the right and the first address that is not itself a
  trusted proxy is the client; the left-most entry, which the client wrote, is never taken on trust.
- From any other peer the forwarding headers (X-Forwarded-*, X-Real-IP, Forwarded) are removed.
- Uvicorn's trace-level message logger wraps `receive` in a closure; the transport is found through that wrapper too
  (_transport), so trace logging no longer hides the connection (round-2 verification: with any AIV_TRUSTED_PROXIES
  set, a hidden transport fell back to scope["client"], which uvicorn had rewritten from a client's X-Forwarded-For).
- When the transport is still hidden (another ASGI server, an unknown wrapper) and forwarding headers are present,
  scope["client"] may already have been rewritten from them. The address is then unknown (None) and all such requests
  share one rate bucket instead of choosing their own: always when no proxy is trusted, and in production whatever
  AIV_TRUSTED_PROXIES says (fail closed and loud: production behind the front proxy always sends X-Forwarded-For, so a
  hidden transport shows up at once as one shared bucket and a warning instead of trusting a rewrite). Outside
  production, with a trusted list, the scope's peer is still used (in-process test clients expose no transport).

Production topology (docs/deployment/client-address-and-keys.md, infrastructure/caddy/Caddyfile.production.template).
Next cannot be a trusted proxy on its own: its /api rewrite only sets X-Forwarded-For when the request has none, so a
browser's own header passes straight through. A front proxy (Caddy, behind HAProxy's PROXY protocol, D-084) therefore
OVERWRITES X-Forwarded-For with the peer it received (header_up X-Forwarded-For {remote_host}) and routes /api/* and
/edge/v1/* straight to this app; AIV_TRUSTED_PROXIES lists that proxy's address. If /api is routed through Next instead,
both the front proxy and Next are listed, and Next must be reachable only from the front proxy. In production the app
refuses to start with an empty AIV_TRUSTED_PROXIES unless AIV_DIRECT_CLIENTS=1 says clients connect to it directly, so
a forgotten setting cannot quietly put every browser behind one address and one shared rate limit.

Request bodies are limited before they are read or parsed (ACI-07): API_MAX_BODY for everything, EDGE_MAX_BODY for
/edge/v1. A declared Content-Length over the limit is answered by errors.RequestGate before the app runs, a streamed body
is cut off by the framework at the limit; both answer 413 payload_too_large as problem+json with the usual headers.
"""
from __future__ import annotations

import ipaddress
import logging
import os
import time
from contextlib import asynccontextmanager

from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi.responses import JSONResponse

from aivision_backend.api import auth, devices, edge_gateway, events, live, sites, users
from aivision_backend.api.deps import csrf_guard
from aivision_backend.core import errors
from aivision_backend.core.config import Settings, load_settings
from aivision_backend.core.db import Database
from aivision_backend.core.mail import FileMailer
from aivision_backend.core.objectstore import FsObjectStore

log = logging.getLogger("aivision.api")

SECURITY_HEADERS = errors.SECURITY_HEADERS

API_MAX_BODY = 64 * 1024     # browser JSON bodies are a few KiB (the largest: 200 notification ids, an AI zone polygon)
EDGE_MAX_BODY = 256 * 1024   # edge reports: up to 128 channels, heartbeat state
FORWARDING_HEADERS = frozenset({b"x-forwarded-for", b"x-forwarded-proto", b"x-forwarded-host", b"x-forwarded-port",
                                b"x-real-ip", b"forwarded"})

Network = ipaddress.IPv4Network | ipaddress.IPv6Network
Address = ipaddress.IPv4Address | ipaddress.IPv6Address


def parse_trusted_proxies(value: str) -> tuple[Network, ...]:
    nets = []
    for item in (value or "").split(","):
        item = item.strip()
        if not item:
            continue
        try:
            net = ipaddress.ip_network(item, strict=False)
        except ValueError:
            raise RuntimeError(f"AIV_TRUSTED_PROXIES: {item!r} is not an IP address or network") from None
        if net.prefixlen == 0:  # would trust every client's X-Forwarded-For
            raise RuntimeError(f"AIV_TRUSTED_PROXIES: {item!r} trusts every address; list the front proxy only")
        nets.append(net)
    return tuple(nets)


def client_address_config(production: bool, trusted_value: str, direct_value: str) -> tuple[Network, ...]:
    """AIV_TRUSTED_PROXIES and AIV_DIRECT_CLIENTS, checked at start-up (see the module notes)."""
    trusted = parse_trusted_proxies(trusted_value)
    direct = (direct_value or "").strip()
    if direct not in ("", "0", "1"):
        raise RuntimeError("AIV_DIRECT_CLIENTS must be 1 (clients connect to the API directly) or unset")
    if production and not trusted and direct != "1":
        raise RuntimeError("production needs AIV_TRUSTED_PROXIES (the front proxy that overwrites X-Forwarded-For), or "
                           "AIV_DIRECT_CLIENTS=1 when clients connect to the API directly; see "
                           "docs/deployment/client-address-and-keys.md")
    return trusted


def _address(value) -> Address | None:
    try:
        a = ipaddress.ip_address(str(value).strip())
    except ValueError:
        return None
    if a.version == 6 and a.ipv4_mapped is not None:  # a dual-stack socket reports IPv4 peers as ::ffff:a.b.c.d
        return a.ipv4_mapped
    return a


_WRAPPER_DEPTH = 3  # how many closure layers around the server's own receive are searched


def _transport(receive, depth: int = 0):
    """The connection's transport, when the server exposes it. Uvicorn passes a bound method of its request cycle as
    `receive`, and the cycle holds the transport, whose peer name stays the TCP peer even after uvicorn's own proxy-header
    middleware rewrote scope["client"] and scope["scheme"]. A wrapper around that `receive` (uvicorn's trace-level
    MessageLoggerMiddleware passes a closure over it) is looked through, a few layers deep. Any other server: None."""
    transport = getattr(getattr(receive, "__self__", None), "transport", None)
    if callable(getattr(transport, "get_extra_info", None)):
        return transport
    if depth < _WRAPPER_DEPTH:
        for cell in getattr(receive, "__closure__", None) or ():
            try:
                inner = cell.cell_contents
            except ValueError:  # an empty cell
                continue
            if inner is not receive and callable(inner):
                found = _transport(inner, depth + 1)
                if found is not None:
                    return found
    return None


class ClientAddressMiddleware:
    """Outermost layer: sets scope["client"] (and scope["scheme"]) from the connection, honouring forwarding headers only
    from a trusted proxy; otherwise the headers are removed, so no code further in can read them by mistake."""

    def __init__(self, app, trusted: tuple[Network, ...], *, strict_hidden: bool = False) -> None:
        """strict_hidden: a hidden transport with forwarding headers means "unknown address" even with trusted proxies
        (production; see the module notes)."""
        self.app, self.trusted, self.strict_hidden = app, trusted, strict_hidden
        self._warned = False

    def _is_trusted(self, a: Address | None) -> bool:
        return a is not None and any(a in net for net in self.trusted)

    def _forwarded_client(self, headers) -> Address | None:
        """Walking X-Forwarded-For from the right, the first entry that is not one of our proxies; None when the header
        gives nothing usable (absent, or garbage before such an entry is reached: nothing to its left is trusted)."""
        entries = ",".join(v.decode("latin-1") for k, v in headers if k == b"x-forwarded-for").split(",")
        for entry in reversed(entries):
            a = _address(entry)
            if a is None:
                return None
            if not self._is_trusted(a):
                return a
        return None

    def _unknown(self) -> None:
        if not self._warned:
            self._warned = True
            log.warning("client address unknown: forwarding headers arrived and the server hides the connection, so the "
                        "address it reports may come from those headers; such requests share one rate bucket. Run the API "
                        "under uvicorn with --no-proxy-headers and without a wrapper that hides the connection.")

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] in ("http", "websocket"):
            ws = scope["type"] == "websocket"
            headers = scope["headers"]
            transport = _transport(receive)
            client = scope.get("client")
            from_connection = False
            if transport is not None:
                peername = transport.get_extra_info("peername")
                if isinstance(peername, (tuple, list)) and len(peername) >= 2:
                    client, from_connection = (peername[0], peername[1]), True
                tls = bool(transport.get_extra_info("sslcontext"))
                scope["scheme"] = ("wss" if tls else "ws") if ws else ("https" if tls else "http")
            forwarding = any(k in FORWARDING_HEADERS for k, _ in headers)
            if not from_connection and forwarding and (self.strict_hidden or not self.trusted):
                # scope["client"] (and scope["scheme"], when the transport is hidden) may come from these very headers
                self._unknown()
                scope["client"] = None
                if transport is None:
                    scope["scheme"] = "ws" if ws else "http"
                scope["headers"] = [(k, v) for k, v in headers if k not in FORWARDING_HEADERS]
                await self.app(scope, receive, send)
                return
            peer = _address(client[0]) if client else None
            forwarded = self._forwarded_client(headers) if self._is_trusted(peer) else None
            if forwarded is not None:
                scope["client"] = (str(forwarded), 0)
                proto = next((v.decode("latin-1").strip() for k, v in headers if k == b"x-forwarded-proto"), "")
                if not ws and proto in ("http", "https"):
                    scope["scheme"] = proto
            else:
                scope["client"] = (str(peer), int(client[1] or 0)) if peer is not None else None
                if not self._is_trusted(peer):
                    scope["headers"] = [(k, v) for k, v in headers if k not in FORWARDING_HEADERS]
        await self.app(scope, receive, send)


def _body_limit(method: str, path: str) -> int:
    return EDGE_MAX_BODY if path == "/edge/v1" or path.startswith("/edge/v1/") else API_MAX_BODY


class ApiApp(FastAPI):
    """FastAPI with ClientAddressMiddleware outside every other layer, so it sees the server's own `receive`, and the
    early body-size answer (errors.RequestGate) just inside it."""

    def build_middleware_stack(self):
        return ClientAddressMiddleware(errors.RequestGate(super().build_middleware_stack(), _body_limit),
                                       self.state.trusted_proxies, strict_hidden=self.state.settings.production)


def create_app(settings: Settings | None = None, *, database: Database | None = None, mailer=None,
               trusted_proxies: str | None = None, direct_clients: str | None = None) -> FastAPI:
    """trusted_proxies / direct_clients: see the module notes; None reads AIV_TRUSTED_PROXIES / AIV_DIRECT_CLIENTS."""
    settings = settings or load_settings("api")
    trusted = client_address_config(
        settings.production,
        os.environ.get("AIV_TRUSTED_PROXIES", "") if trusted_proxies is None else trusted_proxies,
        os.environ.get("AIV_DIRECT_CLIENTS", "") if direct_clients is None else direct_clients)
    database = database or Database(settings.db_api_dsn)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        await database.open()
        yield
        await database.close()

    app = ApiApp(title="Technobren AI Vision API", version="0.1.0", lifespan=lifespan,
                 docs_url=None if settings.production else "/api/docs", redoc_url=None,
                 openapi_url=None if settings.production else "/api/openapi.json", max_body_size=API_MAX_BODY)
    app.state.trusted_proxies = trusted
    app.state.settings = settings
    app.state.db = database
    app.state.mailer = mailer or FileMailer(settings.mail_dir)
    app.state.publish_info = live.publish_info_factory(settings)
    app.state.objects = FsObjectStore(settings.object_dir)
    errors.install(app)

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        rid = errors.request_id(request.headers.get("x-request-id"))
        request.state.request_id = rid
        t0 = time.perf_counter()
        response = await call_next(request)
        response.headers["x-request-id"] = rid
        for k, v in SECURITY_HEADERS.items():
            response.headers.setdefault(k, v)
        if request.url.path.startswith(("/api/", "/edge/")):
            response.headers.setdefault("cache-control", "no-store")
        if request.url.scheme == "https":
            response.headers.setdefault("strict-transport-security", "max-age=31536000")
        log.info("%s %s %s %.1fms rid=%s", request.method, request.url.path, response.status_code, (time.perf_counter() - t0) * 1000, rid)
        return response

    api = APIRouter(prefix="/api/v1", dependencies=[Depends(csrf_guard)])
    api.include_router(auth.router)
    api.include_router(sites.router)
    api.include_router(devices.router)
    api.include_router(live.router)
    api.include_router(events.router)
    api.include_router(users.router)
    app.include_router(api)
    app.include_router(edge_gateway.router, prefix="/edge/v1", max_body_size=EDGE_MAX_BODY)

    @app.get("/healthz")
    async def healthz():
        return {"ok": True}

    @app.get("/readyz")
    async def readyz(request: Request):
        from aivision_backend.db.migrate import discover

        expected = discover()[-1].version
        async with request.app.state.db.tx() as conn:
            version = await conn.fetchval("SELECT max(version) FROM platform.schema_migrations")
        ok = version == expected
        return JSONResponse({"ok": ok, "schema": version, "expected_schema": expected}, status_code=200 if ok else 503)

    return app
