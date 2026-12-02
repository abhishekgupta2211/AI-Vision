"""Media agent enforcement fails closed (security review MAO-5, AUTHZ-2/ACI-04/MAO-3, AUTHZ-3/ACI-02/MAO-1; D-136).

Uses the real Agent (authorize, tick, enforce) with an in-memory MediaMTX API stand-in."""
from __future__ import annotations

import json
import sys
import time
import urllib.error
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
for p in (ROOT / "contracts" / "src", ROOT / "media" / "agent" / "src"):
    sys.path.insert(0, str(p))

import pytest  # noqa: E402

from aivision_contracts.tokens import sign, sign_compact  # noqa: E402
from aivision_media_agent.app import Agent, _load_keys  # noqa: E402

KEY = b"m" * 32
DEV, DEV2 = str(uuid.UUID(int=0xA1)), str(uuid.UUID(int=0xB2))
PATH = "s" + "a" * 24


class FakeMtx:
    """Paths as /v3/paths/list returns them; kick() removes the member unless told to fail."""

    def __init__(self) -> None:
        self.paths: dict[str, dict] = {}
        self.kicks: list[tuple[str, str]] = []
        self.kick_status = 200
        self.down = False

    def add(self, path: str, sid: str, *, source: bool, typ: str) -> None:
        p = self.paths.setdefault(path, {"name": path, "source": None, "readers": []})
        if source:
            p["source"] = {"type": typ, "id": sid}
        else:
            p["readers"].append({"type": typ, "id": sid})

    def items(self, endpoint: str) -> list[dict]:
        if self.down:
            raise urllib.error.URLError("mediamtx down")
        return json.loads(json.dumps(list(self.paths.values())))

    def kick(self, kind: str, sid: str) -> int:
        self.kicks.append((kind, sid))
        if 200 <= self.kick_status < 300:
            for p in self.paths.values():
                if p["source"] and p["source"]["id"] == sid:
                    p["source"] = None
                p["readers"] = [r for r in p["readers"] if r["id"] != sid]
        return self.kick_status


def view_ticket(sub: str) -> str:
    return sign({"aud": "media", "pur": "view", "path": PATH, "sub": sub, "tid": "t", "exp": time.time() + 600}, KEY, typ="mt+jwt")


def pub_ticket(device: str = DEV, epoch: int = 1) -> str:
    return sign_compact(KEY, purpose="publish", path=PATH, exp=int(time.time()) + 600, device=device, epoch=epoch)


def synced_agent(mtx: FakeMtx, *, epoch: int = 1) -> Agent:
    a = Agent("http://127.0.0.1:9", "t" * 64, KEY, mtx)
    a.state.publishers = {PATH: (DEV, epoch)}
    a.state.active_paths = {PATH}
    a.state.synced_at = time.time()
    a._swept = True  # these tests start after the first sync; the restart sweep has its own test
    return a


def admit(agent: Agent, mtx: FakeMtx, sid: str, token: str, *, action: str, protocol: str, typ: str) -> None:
    status, reason = agent.authorize({"action": action, "token": token, "path": PATH, "protocol": protocol, "ip": "127.0.0.1", "id": sid})
    assert status == 200, reason
    mtx.add(PATH, sid, source=action == "publish", typ=typ)


def failing_sync():
    raise urllib.error.URLError("internal API down")


def test_stale_sync_kicks_readers_after_120s_and_publishers_after_900s():
    """MAO-5 (c): before the fix enforce() ran only after a successful sync, so an internal-API outage froze every
    revocation; D-136 bounds are 120 s for readers and 900 s for publishers."""
    mtx = FakeMtx()
    agent = synced_agent(mtx)
    admit(agent, mtx, "pub-1", pub_ticket(), action="publish", protocol="rtsp", typ="rtspSession")
    admit(agent, mtx, "web-1", view_ticket("v1"), action="read", protocol="webrtc", typ="webRTCSession")
    agent.sync_once = failing_sync
    assert agent.tick() == []                                   # fresh enough: nothing is kicked
    agent.state.synced_at = time.time() - 200                   # internal API unreachable for 200 s
    assert agent.tick() == [("webrtcsessions", "web-1")]        # readers go after 120 s
    assert agent.stats["sync_errors"] == 2
    agent.state.synced_at = time.time() - 1000
    assert agent.tick() == [("rtspsessions", "pub-1")]          # publishers after 900 s


def test_never_synced_agent_counts_staleness_from_its_start():
    mtx = FakeMtx()
    mtx.add(PATH, "web-old", source=False, typ="webRTCSession")
    mtx.add(PATH, "pub-old", source=True, typ="rtspSession")
    agent = Agent("http://127.0.0.1:9", "t" * 64, KEY, mtx)
    t0 = agent.started_at
    assert agent.enforce(now=t0 + 10) == []                     # a restart alone kicks nothing before the bounds
    assert agent.enforce(now=t0 + 130) == [("webrtcsessions", "web-old")]
    assert agent.enforce(now=t0 + 1000) == [("rtspsessions", "pub-old")]


def test_first_sync_after_restart_kicks_sessions_admitted_before():
    """MAO-5 (a): the session map is in memory only, so after a restart an ended viewer could never be matched. On the
    first successful sync every session this process did not admit is kicked once; clients reconnect through the hook."""
    mtx = FakeMtx()
    mtx.add(PATH, "web-old", source=False, typ="webRTCSession")
    mtx.add(PATH, "pub-old", source=True, typ="rtspSession")
    agent = Agent("http://127.0.0.1:9", "t" * 64, KEY, mtx)
    agent.state.publishers, agent.state.active_paths, agent.state.synced_at = {PATH: (DEV, 1)}, {PATH}, time.time()
    assert sorted(agent.enforce()) == [("rtspsessions", "pub-old"), ("webrtcsessions", "web-old")]
    admit(agent, mtx, "pub-new", pub_ticket(), action="publish", protocol="rtsp", typ="rtspSession")
    admit(agent, mtx, "web-new", view_ticket("v2"), action="read", protocol="webrtc", typ="webRTCSession")
    mtx.add(PATH, "web-unknown-later", source=False, typ="webRTCSession")
    assert agent.enforce() == []                                # only once, and own sessions are kept


def test_failed_kick_keeps_the_mapping_and_is_retried():
    """MAO-5 (b): a non-2xx kick used to drop the mapping, so the ended viewer was never kicked again."""
    mtx = FakeMtx()
    agent = synced_agent(mtx)
    admit(agent, mtx, "web-1", view_ticket("v-ended"), action="read", protocol="webrtc", typ="webRTCSession")
    agent.state.ended_viewers = {"v-ended"}
    mtx.kick_status = 500
    assert agent.enforce() == [] and "web-1" in agent.sessions and agent.stats["kick_failures"] == 1
    mtx.kick_status = 200
    assert agent.enforce() == [("webrtcsessions", "web-1")]
    assert "web-1" not in agent.sessions
    mtx.kick_status = 404                                       # already gone counts as done
    admit(agent, mtx, "web-2", view_ticket("v-ended-2"), action="read", protocol="webrtc", typ="webRTCSession")
    agent.state.ended_viewers.add("v-ended-2")
    assert agent.enforce() == [("webrtcsessions", "web-2")] and "web-2" not in agent.sessions


def test_publisher_of_an_old_assignment_is_kicked():
    """AUTHZ-2/ACI-04/MAO-3: a publisher admitted under (edge A, epoch 1) is kicked once the path moves to edge B or a
    new epoch, even though the path itself stays active (re-adoption by a replacement edge)."""
    mtx = FakeMtx()
    agent = synced_agent(mtx)
    admit(agent, mtx, "pub-a", pub_ticket(DEV, 1), action="publish", protocol="rtsp", typ="rtspSession")
    admit(agent, mtx, "web-1", view_ticket("v1"), action="read", protocol="webrtc", typ="webRTCSession")
    assert agent.enforce() == []
    agent.state.publishers = {PATH: (DEV2, 3)}                  # revoke + adoption by edge B: same path, new binding
    assert agent.enforce() == [("rtspsessions", "pub-a")]       # the viewer stays; only the stale publisher goes
    status, reason = agent.authorize({"action": "publish", "token": pub_ticket(DEV, 1), "path": PATH, "protocol": "rtsp",
                                      "ip": "198.51.100.7", "id": "pub-a2"})
    assert status == 403, reason                                # and cannot come back


def test_ended_or_expired_viewer_is_kicked_and_cannot_reconnect():
    """AUTHZ-3/ACI-02/MAO-1 media side: once the sync lists the viewer session (logout, revoke or expiry), its WebRTC
    session is kicked and its ticket refused."""
    mtx = FakeMtx()
    agent = synced_agent(mtx)
    t = view_ticket("v-logout")
    admit(agent, mtx, "web-1", t, action="read", protocol="webrtc", typ="webRTCSession")
    agent.state.ended_viewers = {"v-logout"}
    assert agent.enforce() == [("webrtcsessions", "web-1")]
    status, _ = agent.authorize({"action": "read", "token": t, "path": PATH, "protocol": "webrtc", "ip": "127.0.0.1", "id": "web-2"})
    assert status == 403


@pytest.mark.parametrize("typ", ["webRTCSession", "webrtcSession", "rtspSession", "rtspsSession"])
def test_every_session_member_type_is_kickable(typ):
    """MediaMTX 1.21.4 lists WHEP readers as 'webRTCSession' (probe 2026-12-02: hook id == listed reader id). The agent
    matched only 'webrtcSession', so an ended viewer's WebRTC session was skipped and never kicked."""
    mtx = FakeMtx()
    agent = synced_agent(mtx)
    proto = "webrtc" if "rtc" in typ.lower() else "rtsp"
    token = view_ticket("v-gone") if proto == "webrtc" else None
    if token:
        admit(agent, mtx, "s-1", token, action="read", protocol=proto, typ=typ)
        agent.state.ended_viewers = {"v-gone"}
    else:
        admit(agent, mtx, "s-1", pub_ticket(), action="publish", protocol=proto, typ=typ)
        agent.state.publishers = {PATH: (DEV2, 9)}
    assert [sid for _, sid in agent.enforce()] == ["s-1"]


def test_mediamtx_unreachable_keeps_state_for_the_next_tick():
    mtx = FakeMtx()
    agent = synced_agent(mtx)
    admit(agent, mtx, "web-1", view_ticket("v1"), action="read", protocol="webrtc", typ="webRTCSession")
    agent.state.ended_viewers = {"v1"}
    mtx.down = True
    assert agent.enforce() == [] and "web-1" in agent.sessions
    mtx.down = False
    assert agent.enforce() == [("webrtcsessions", "web-1")]


def test_load_keys_uses_the_agents_own_token_never_the_shared_key(tmp_path):
    """AUTHZ-1/ACI-03/MAO-2: the media agent used to send internal_service (the lease signing key) as its bearer token."""
    secrets_dir = tmp_path / ".local" / "secrets"
    secrets_dir.mkdir(parents=True)
    keys = {"media_ticket": "ab" * 32, "internal_service": "cd" * 32}
    (secrets_dir / "keys.json").write_text(json.dumps(keys), encoding="utf-8")
    with pytest.raises(RuntimeError):                           # no own token yet: refuse rather than fall back
        _load_keys({}, root=tmp_path, wait_s=0)
    keys["svc_media_agent"] = "ef" * 32
    (secrets_dir / "keys.json").write_text(json.dumps(keys), encoding="utf-8")
    media, token = _load_keys({}, root=tmp_path, wait_s=0)
    assert media == bytes.fromhex("ab" * 32) and token == "ef" * 32
    assert _load_keys({"AIV_INTERNAL_TOKEN": "x" * 40}, root=tmp_path, wait_s=0)[1] == "x" * 40
    kdir = tmp_path / "keys"
    kdir.mkdir()
    (kdir / "media_ticket.key").write_text("ab" * 32, encoding="utf-8")
    (kdir / "internal_service.key").write_text("cd" * 32, encoding="utf-8")
    with pytest.raises(RuntimeError):                           # production layout: internal_service.key is never read
        _load_keys({"AIV_KEYS_DIR": str(kdir), "AIV_ENV": "production"}, root=tmp_path)
    (kdir / "svc_media_agent.key").write_text("ef" * 32, encoding="utf-8")
    assert _load_keys({"AIV_KEYS_DIR": str(kdir), "AIV_ENV": "production"}, root=tmp_path)[1] == "ef" * 32
    with pytest.raises(RuntimeError):                           # a token equal to the media key is refused
        _load_keys({"AIV_KEYS_DIR": str(kdir), "AIV_INTERNAL_TOKEN": "ab" * 32}, root=tmp_path)
