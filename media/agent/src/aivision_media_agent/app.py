"""Media agent: MediaMTX auth hook + sync with the internal API + kicks (MEDIA-B8-04, D-028, D-136, D-140).

Database-less by design. Every 2 s it reads which paths may publish and which viewer sessions ended
(/internal/v1/media/sync) and kicks MediaMTX sessions that lost their right (publisher of a path that stopped
forwarding, viewers of an ended session or of a stopped path). The hook itself answers from memory (target p99 <= 10 ms).

Run: python -m uvicorn --factory aivision_media_agent.app:create_app --host 127.0.0.1 --port 8020
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import time
import urllib.request
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from aivision_media_agent.hook import SyncState, decide
from aivision_media_agent.mediamtx import MediaMtxApi

log = logging.getLogger("aivision.media_agent")
ROOT = Path(__file__).resolve().parents[4]
SYNC_INTERVAL_S = 2.0
KIND_FOR = {"rtspSession": "rtspsessions", "rtspsSession": "rtspssessions", "webrtcSession": "webrtcsessions"}


def _load_keys() -> tuple[bytes, str]:
    keys_dir = os.environ.get("AIV_KEYS_DIR")
    if keys_dir:
        media = bytes.fromhex(Path(keys_dir, "media_ticket.key").read_text(encoding="utf-8").strip())
        token = os.environ.get("AIV_INTERNAL_TOKEN") or Path(keys_dir, "internal_service.key").read_text(encoding="utf-8").strip()
        return media, token
    if os.environ.get("AIV_ENV") == "production":
        raise RuntimeError("production needs AIV_KEYS_DIR")
    data = json.loads((ROOT / ".local" / "secrets" / "keys.json").read_text(encoding="utf-8"))
    return bytes.fromhex(data["media_ticket"]), os.environ.get("AIV_INTERNAL_TOKEN") or data["internal_service"]


class Agent:
    def __init__(self, internal_url: str, service_token: str, media_key: bytes, mtx: MediaMtxApi) -> None:
        self.internal_url = internal_url.rstrip("/")
        self.service_token = service_token
        self.media_key = media_key
        self.mtx = mtx
        self.state = SyncState()
        self.sessions: dict[str, dict] = {}   # MediaMTX connection/session id -> {sub, pur, path}
        self.stats = {"hook_calls": 0, "hook_allowed": 0, "hook_ms_max": 0.0, "syncs": 0, "sync_errors": 0, "kicks": 0}
        self._hook_ms: list[float] = []

    # -- hook
    def authorize(self, req: dict) -> tuple[int, str]:
        t0 = time.perf_counter()
        d = decide(req, self.media_key, self.state)
        if d.status == 200 and d.claims and req.get("id"):
            self.sessions[str(req["id"])] = {"sub": d.claims.get("sub"), "pur": d.claims.get("pur"), "path": req.get("path"), "at": time.time()}
        ms = (time.perf_counter() - t0) * 1000
        self.stats["hook_calls"] += 1
        self.stats["hook_allowed"] += d.status == 200
        self.stats["hook_ms_max"] = max(self.stats["hook_ms_max"], ms)
        self._hook_ms = (self._hook_ms + [ms])[-1000:]
        return d.status, d.reason

    def hook_p99_ms(self) -> float | None:
        if not self._hook_ms:
            return None
        s = sorted(self._hook_ms)
        return s[min(len(s) - 1, int(0.99 * len(s)))]

    # -- sync and kicks (blocking I/O: run in a thread)
    def sync_once(self) -> None:
        req = urllib.request.Request(f"{self.internal_url}/internal/v1/media/sync",
                                     headers={"Authorization": f"Service {self.service_token}"})
        with urllib.request.urlopen(req, timeout=3) as r:
            data = json.loads(r.read())
        self.state.active_paths = {p["path"] for p in data["publish"]}
        self.state.ended_viewers = {str(v) for v in data["viewer_ended"]}
        self.state.synced_at = time.time()
        self.stats["syncs"] += 1
        self.enforce()

    def enforce(self) -> list[tuple[str, str]]:
        kicked = []
        try:
            paths = self.mtx.items("/v3/paths/list")
        except OSError:
            return kicked
        for p in paths:
            name = p.get("name", "")
            members = ([p["source"]] if p.get("source") else []) + list(p.get("readers") or [])
            for m in members:
                kind = KIND_FOR.get(m.get("type", ""))
                sid = str(m.get("id", ""))
                if not kind or not sid:
                    continue
                info = self.sessions.get(sid, {})
                lost_path = name not in self.state.active_paths
                ended = info.get("pur") == "view" and info.get("sub") in self.state.ended_viewers
                if lost_path or ended:
                    self.mtx.kick(kind, sid)
                    self.sessions.pop(sid, None)
                    self.stats["kicks"] += 1
                    kicked.append((kind, sid))
        # forget mappings of sessions MediaMTX no longer has
        live = {str(m.get("id")) for p in paths for m in ([p["source"]] if p.get("source") else []) + list(p.get("readers") or [])}
        for sid in list(self.sessions):
            if sid not in live and time.time() - self.sessions[sid]["at"] > 30:
                self.sessions.pop(sid, None)
        return kicked


def create_app(agent: Agent | None = None) -> FastAPI:
    if agent is None:
        media_key, token = _load_keys()
        agent = Agent(os.environ.get("AIV_INTERNAL_URL", "http://127.0.0.1:8001"), token, media_key,
                      MediaMtxApi(os.environ.get("AIV_MEDIAMTX_API", "http://127.0.0.1:9997")))

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        async def loop():
            while True:
                try:
                    await asyncio.to_thread(agent.sync_once)
                except Exception as exc:  # keep serving; the hook refuses new sessions once the sync is stale (D-136)
                    agent.stats["sync_errors"] += 1
                    log.warning("sync failed: %s", type(exc).__name__)
                await asyncio.sleep(SYNC_INTERVAL_S)
        task = asyncio.create_task(loop())
        yield
        task.cancel()

    app = FastAPI(title="AI Vision media agent", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.agent = agent

    @app.post("/auth")
    async def auth(request: Request):
        try:
            req = await request.json()
        except ValueError:
            return JSONResponse({"error": "bad request"}, status_code=400)
        status, reason = agent.authorize(req if isinstance(req, dict) else {})
        if status != 200:  # never logs credentials; shapes only, to diagnose clients that mangle tickets
            shape = {k: (len(v), v.count(".")) for k, v in req.items() if k in ("token", "password", "user") and isinstance(v, str)}
            log.warning("deny %s %s %s: %s %s", req.get("action"), req.get("protocol"), req.get("path"), reason, shape)
        return JSONResponse({"allow": status == 200} if status == 200 else {"error": reason}, status_code=status)

    @app.get("/healthz")
    async def healthz():
        age = agent.state.age()
        return {"ok": age < 10, "sync_age_s": None if age == float("inf") else round(age, 1), "active_paths": len(agent.state.active_paths),
                "hook_p99_ms": agent.hook_p99_ms(), **agent.stats}

    return app
