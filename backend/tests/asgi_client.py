"""Minimal in-process ASGI client with a cookie jar (httpx is not in the approved dependency set)."""
from __future__ import annotations

import asyncio
import json as _json
from dataclasses import dataclass, field
from http.cookies import SimpleCookie
from urllib.parse import urlencode


@dataclass
class Response:
    status_code: int
    headers: dict[str, str]
    raw_headers: list[tuple[str, str]]
    body: bytes

    def json(self):
        return _json.loads(self.body) if self.body else None

    @property
    def text(self) -> str:
        return self.body.decode("utf-8", "replace")


@dataclass
class Client:
    app: object
    host: str = "app.localhost:8443"
    scheme: str = "https"
    client_ip: str = "127.0.0.1"
    cookies: dict[str, str] = field(default_factory=dict)
    default_headers: dict[str, str] = field(default_factory=lambda: {"x-aiv-request": "1"})

    async def request(self, method: str, path: str, *, json=None, headers: dict | None = None, params: dict | None = None,
                      cookies: bool = True) -> Response:
        body = b"" if json is None else _json.dumps(json, default=str).encode()
        hdrs = {"host": self.host, **self.default_headers, **(headers or {})}
        if json is not None:
            hdrs["content-type"] = "application/json"
        if cookies and self.cookies:
            hdrs["cookie"] = "; ".join(f"{k}={v}" for k, v in self.cookies.items())
        raw = [(k.lower().encode(), str(v).encode()) for k, v in hdrs.items() if v is not None]
        scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": method.upper(), "scheme": self.scheme,
                 "path": path, "raw_path": path.encode(), "query_string": urlencode(params or {}).encode(), "headers": raw,
                 "client": (self.client_ip, 50000), "server": ("app.localhost", 8443), "root_path": ""}
        sent = False
        status, out_headers, chunks = 500, [], []

        async def receive():
            nonlocal sent
            if not sent:
                sent = True
                return {"type": "http.request", "body": body, "more_body": False}
            await asyncio.sleep(3600)
            return {"type": "http.disconnect"}

        async def send(message):
            nonlocal status, out_headers
            if message["type"] == "http.response.start":
                status = message["status"]
                out_headers = [(k.decode(), v.decode()) for k, v in message.get("headers", [])]
            elif message["type"] == "http.response.body":
                chunks.append(message.get("body", b""))

        await self.app(scope, receive, send)
        for k, v in out_headers:
            if k.lower() == "set-cookie":
                c = SimpleCookie()
                c.load(v)
                for name, morsel in c.items():
                    if morsel["max-age"] == "0" or morsel.value in ("", '""'):
                        self.cookies.pop(name, None)
                    else:
                        self.cookies[name] = morsel.value
        return Response(status, {k.lower(): v for k, v in out_headers}, out_headers, b"".join(chunks))

    async def get(self, path, **kw):
        return await self.request("GET", path, **kw)

    async def post(self, path, **kw):
        return await self.request("POST", path, **kw)

    async def patch(self, path, **kw):
        return await self.request("PATCH", path, **kw)

    async def delete(self, path, **kw):
        return await self.request("DELETE", path, **kw)
