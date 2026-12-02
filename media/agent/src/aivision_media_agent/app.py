"""Media agent: MediaMTX auth hook + sync with the internal API + kicks (MEDIA-B8-04, D-028, D-136, D-140).

Database-less by design. Every 2 s it reads which paths may publish (with the edge device and publish epoch a publisher
must hold) and which viewer sessions ended or expired (/internal/v1/media/sync), then enforces on MediaMTX. The hook
itself answers from memory (target p99 <= 10 ms).

Enforcement fails closed (security review MAO-5, D-136) and runs on every tick, whether or not the sync succeeded:
- kicked when synced: every session on a path that stopped forwarding; viewers of an ended or expired viewer session;
  a publisher whose edge device or publish epoch no longer matches the path's current assignment;
- kicked when the sync is stale: every reader after 120 s, every publisher after 900 s (counted from the last sync, or
  from the agent's start when it has not synced yet);
- after a restart the agent does not know who admitted the open sessions, so on its first successful sync it records
  every session it did not admit itself and kicks each of them on every tick until MediaMTX confirms the kick or the
  session is gone; clients reconnect through the hook with a current ticket;
- publish and AI sessions are kicked once the ticket they were admitted with has expired (MAO-4, overridePublisher
  squatters): the edge pump and the AI worker reconnect with a fresh ticket before that. View sessions are not: the web
  player renews its viewer row without reconnecting, and expiry is enforced from the server-side expires_at (sync);
- a kick that MediaMTX does not confirm (2xx, or 404 for a session already gone) keeps its mapping and is retried.

Admission limits: at most MAX_VIEW_SESSIONS_PER_VIEWER concurrent media sessions per viewer session (D-149), so a
leaked or shared view ticket cannot multiply streams; AI reads only from AIV_AI_READER_IPS (hook.py). A view, AI or
publish session is admitted only with a non-empty string session id from MediaMTX: the cap and every kick work on that
id, so a session without one would be outside all of them (refused 403 instead of fail-open).

Run: python -m uvicorn --factory aivision_media_agent.app:create_app --host 127.0.0.1 --port 8020 --no-proxy-headers
Secrets: AIV_KEYS_DIR/media_ticket.key and the agent's own service token (AIV_INTERNAL_TOKEN or AIV_KEYS_DIR/
svc_media_agent.key); in development .local/secrets/keys.json entries media_ticket and svc_media_agent. The agent never
holds another component's token or any signing key other than media_ticket. Production refuses a token shorter than
MIN_SERVICE_TOKEN_CHARS or with whitespace (the internal API keeps only its SHA-256, so the length rule is checked here;
scripts/py/gen_service_token.py writes a token and its hash together), and refuses an empty AIV_AI_READER_IPS.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import threading
import time
import urllib.request
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from aivision_media_agent.hook import PUBLISH_SYNC_MAX_AGE_S, VIEW_SYNC_MAX_AGE_S, IpNets, SyncState, decide, parse_nets
from aivision_media_agent.mediamtx import MediaMtxApi

log = logging.getLogger("aivision.media_agent")
ROOT = Path(__file__).resolve().parents[4]
SYNC_INTERVAL_S = 2.0
# path member type (lower-cased) -> kick endpoint. MediaMTX 1.21.4 lists WHEP readers as 'webRTCSession' (probe
# 2026-12-02); the old exact-case key 'webrtcSession' never matched, so WebRTC viewers were never kicked one by one.
KIND_FOR = {"rtspsession": "rtspsessions", "rtspssession": "rtspssessions", "webrtcsession": "webrtcsessions"}
TOKEN_NAME = "svc_media_agent"
MAX_VIEW_SESSIONS_PER_VIEWER = 2   # D-149: concurrent media sessions one viewer session (one view ticket) may hold
TICKET_EXP_GRACE_S = 5             # same leeway the ticket check itself allows (contracts.tokens)
EXP_KICKED_PURPOSES = ("publish", "ai")
UNSEEN_MAPPING_TTL_S = 30          # a mapping whose session never showed up in MediaMTX (failed negotiation) is dropped
MIN_SERVICE_TOKEN_CHARS = 32       # same rule as backend core/config.py (tests/repo/test_service_tokens.py keeps them equal)


def check_token_strength(token: str) -> None:
    """Production rule for the agent's own service token: the internal API stores only its hash, so only this process
    can still see a weak value."""
    if len(token) < MIN_SERVICE_TOKEN_CHARS or any(c.isspace() for c in token):
        raise RuntimeError(f"the media agent's service token must have at least {MIN_SERVICE_TOKEN_CHARS} characters and no "
                           "whitespace (scripts/py/gen_service_token.py)")


def _load_keys(environ=None, root: Path = ROOT, wait_s: float = 15.0) -> tuple[bytes, str]:
    env = os.environ if environ is None else environ
    token = (env.get("AIV_INTERNAL_TOKEN") or "").strip()
    keys_dir = env.get("AIV_KEYS_DIR")
    if keys_dir:
        media = bytes.fromhex(Path(keys_dir, "media_ticket.key").read_text(encoding="utf-8").strip())
        if not token:
            f = Path(keys_dir, f"{TOKEN_NAME}.key")
            if not f.exists():
                raise RuntimeError(f"the media agent needs AIV_INTERNAL_TOKEN or {f}")
            token = f.read_text(encoding="utf-8").strip()
    elif env.get("AIV_ENV") == "production":
        raise RuntimeError("production needs AIV_KEYS_DIR")
    else:
        path = root / ".local" / "secrets" / "keys.json"
        deadline = time.time() + wait_s
        while True:  # the API generates missing development secrets when it starts, possibly at this same moment
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                data = {}
            if data.get("media_ticket") and (token or data.get(TOKEN_NAME)):
                media, token = bytes.fromhex(data["media_ticket"]), token or data[TOKEN_NAME]
                break
            if time.time() > deadline:
                raise RuntimeError(f"no media agent secrets in {path}: start the API once (it generates them) or set AIV_INTERNAL_TOKEN")
            time.sleep(0.25)
    if not token or token.lower() == media.hex():
        raise RuntimeError("the media agent's service token must be its own random value, not a signing key")
    if env.get("AIV_ENV") == "production":
        check_token_strength(token)
    return media, token


def ai_reader_nets(environ=None) -> IpNets:
    """AIV_AI_READER_IPS as networks. A malformed entry stops the start (ValueError). Production refuses an empty value:
    the RTSP listener is internet-facing, so an AI ticket must only work from the AI worker addresses ('*' is the
    explicit allow-all, for a deployment that restricts the listener some other way)."""
    env = os.environ if environ is None else environ
    nets = parse_nets(env.get("AIV_AI_READER_IPS"))
    if not nets and env.get("AIV_ENV") == "production":
        raise RuntimeError("production needs AIV_AI_READER_IPS: the AI worker egress addresses (IPs or CIDRs), or '*' to "
                           "allow AI tickets from any address; see docs/deployment/client-address-and-keys.md")
    return nets


class Agent:
    def __init__(self, internal_url: str, service_token: str, media_key: bytes, mtx: MediaMtxApi, *, ai_nets: IpNets = ()) -> None:
        self.internal_url = internal_url.rstrip("/")
        self.service_token = service_token
        self.media_key = media_key
        self.mtx = mtx
        self.ai_nets = ai_nets                # AIV_AI_READER_IPS; empty allows every address (development only)
        self.state = SyncState()
        self.started_at = time.time()
        self.sessions: dict[str, dict] = {}   # MediaMTX session id -> {sub, pur, path, bind, exp, at, seen}
        self._lock = threading.Lock()         # the hook (event loop) and enforce (worker thread) share the map
        self._swept = False                   # True once the sessions admitted before this process started are known
        self._unadmitted: set[str] = set()    # those sessions: kicked on every tick until confirmed or gone (MAO-5)
        self.stats = {"hook_calls": 0, "hook_allowed": 0, "hook_ms_max": 0.0, "syncs": 0, "sync_errors": 0, "kicks": 0,
                      "kick_failures": 0}
        self._hook_ms: list[float] = []

    # -- hook
    def authorize(self, req: dict) -> tuple[int, str]:
        t0 = time.perf_counter()
        status, reason = self._admit(req)
        ms = (time.perf_counter() - t0) * 1000
        self.stats["hook_calls"] += 1
        self.stats["hook_allowed"] += status == 200
        self.stats["hook_ms_max"] = max(self.stats["hook_ms_max"], ms)
        self._hook_ms = (self._hook_ms + [ms])[-1000:]
        return status, reason

    def _admit(self, req: dict) -> tuple[int, str]:
        d = decide(req, self.media_key, self.state, ai_nets=self.ai_nets)
        if d.status != 200 or not d.claims:  # refused, or a local admin call (no ticket, nothing to track)
            return d.status, d.reason
        sid = req.get("id") if isinstance(req, dict) else None
        if not isinstance(sid, str) or not sid:
            # every control on an admitted session (the per-viewer cap, the ended-viewer, revoke and ticket-expiry kicks)
            # works on this id: admitting without one would be fail-open, e.g. after a MediaMTX upgrade
            return 403, "no media session id"
        c = d.claims
        exp = c.get("exp") if isinstance(c.get("exp"), (int, float)) and not isinstance(c.get("exp"), bool) else None
        with self._lock:  # count and insert under one lock: two concurrent hook calls cannot both take the last slot
            if c.get("pur") == "view":
                held = sum(1 for k, v in self.sessions.items() if k != sid and v.get("pur") == "view" and v.get("sub") == c.get("sub"))
                if held >= MAX_VIEW_SESSIONS_PER_VIEWER:
                    return 403, "too many media sessions for this viewer session"
            old = self.sessions.get(sid)
            self.sessions[sid] = {"sub": c.get("sub"), "pur": c.get("pur"), "path": req.get("path"), "bind": c.get("bind"),
                                  "exp": exp, "at": time.time(), "seen": bool(old and old.get("seen"))}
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
        publishers = {p["path"]: (str(p["edge_device_id"]), int(p["epoch"])) for p in data["publish"]}
        ended = {str(v) for v in data["viewer_ended"]}
        self.state.publishers, self.state.active_paths, self.state.ended_viewers = publishers, set(publishers), ended
        self.state.synced_at = time.time()
        self.stats["syncs"] += 1

    def tick(self) -> list[tuple[str, str]]:
        """One loop step: sync, then enforce whatever the outcome (a failed sync must not pause the kicks)."""
        try:
            self.sync_once()
        except Exception as exc:  # noqa: BLE001  (network, HTTP or payload errors: keep enforcing on what is known)
            self.stats["sync_errors"] += 1
            log.warning("sync failed: %s", type(exc).__name__)
        return self.enforce()

    def _kick(self, kind: str, sid: str) -> bool:
        try:
            status = self.mtx.kick(kind, sid)
        except OSError:
            status = None
        if status is not None and (200 <= status < 300 or status == 404):  # 404: already gone
            with self._lock:
                self.sessions.pop(sid, None)
            self._unadmitted.discard(sid)
            self.stats["kicks"] += 1
            return True
        self.stats["kick_failures"] += 1  # the mapping stays, so the next tick finds and kicks the session again
        return False

    def enforce(self, now: float | None = None) -> list[tuple[str, str]]:
        now = time.time() if now is None else now
        kicked: list[tuple[str, str]] = []
        try:
            paths = self.mtx.items("/v3/paths/list")
        except (OSError, ValueError):
            return kicked
        synced = self.state.synced_at > 0
        stale_s = now - (self.state.synced_at or self.started_at)
        stale_readers, stale_publishers = stale_s > VIEW_SYNC_MAX_AGE_S, stale_s > PUBLISH_SYNC_MAX_AGE_S
        members: list[tuple[str, str, dict, bool]] = []  # (path name, session id, member, is_source)
        for p in paths:
            name = p.get("name", "")
            for m, is_source in ([(p["source"], True)] if p.get("source") else []) + [(m, False) for m in (p.get("readers") or [])]:
                sid = str(m.get("id") or "") if isinstance(m, dict) else ""
                if sid:
                    members.append((name, sid, m, is_source))
        live = {sid for _, sid, _, _ in members}
        with self._lock:
            for sid in live & self.sessions.keys():
                self.sessions[sid]["seen"] = True
            sessions = dict(self.sessions)
            if synced and not stale_readers and not self._swept:
                # first fresh sync after start: whatever is open now and was not admitted by this process predates it
                self._unadmitted = {sid for sid in live if sid not in sessions}
                self._swept = True
        self._unadmitted &= live  # a session that left MediaMTX needs no kick any more
        for name, sid, m, is_source in members:
            kind = KIND_FOR.get(str(m.get("type") or "").lower())
            if not kind:
                continue
            info = sessions.get(sid)
            if synced and name not in self.state.active_paths:
                why = "path stopped forwarding"
            elif info is None and sid in self._unadmitted:
                why = "admitted before this agent started"
            elif info and info.get("pur") == "view" and info.get("sub") in self.state.ended_viewers:
                why = "viewer session ended"
            elif is_source and info and info.get("pur") == "publish" and tuple(info.get("bind") or ()) != self.state.publishers.get(name):
                why = "publisher no longer assigned"
            elif info and info.get("pur") in EXP_KICKED_PURPOSES and info.get("exp") is not None and now > info["exp"] + TICKET_EXP_GRACE_S:
                why = "ticket expired"
            elif stale_publishers or (stale_readers and not is_source):
                why = "sync stale"
            else:
                continue
            if self._kick(kind, sid):
                kicked.append((kind, sid))
                log.info("kicked %s on %s: %s", kind, name, why)
        with self._lock:  # forget mappings of sessions MediaMTX no longer has: at once when seen before, else after a grace
            for sid in [s for s, v in self.sessions.items()
                        if s not in live and (v.get("seen") or now - v["at"] > UNSEEN_MAPPING_TTL_S)]:
                self.sessions.pop(sid, None)
        return kicked


def create_app(agent: Agent | None = None) -> FastAPI:
    if agent is None:
        media_key, token = _load_keys()
        ai_nets = ai_reader_nets()
        if not ai_nets:
            log.warning("AIV_AI_READER_IPS is empty: AI tickets are accepted from any address (development only)")
        agent = Agent(os.environ.get("AIV_INTERNAL_URL", "http://127.0.0.1:8001"), token, media_key,
                      MediaMtxApi(os.environ.get("AIV_MEDIAMTX_API", "http://127.0.0.1:9997")), ai_nets=ai_nets)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        async def loop():
            while True:
                try:
                    await asyncio.to_thread(agent.tick)
                except Exception as exc:  # noqa: BLE001  (never let the loop die: it is the revocation path)
                    log.warning("enforce failed: %s", type(exc).__name__)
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
        req = req if isinstance(req, dict) else {}
        status, reason = agent.authorize(req)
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
