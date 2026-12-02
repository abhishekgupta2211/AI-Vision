"""Media agent, security round 2: restart sweep retries (MAO-5), at most 2 media sessions per viewer session (MAO-1 item 4,
D-149), ticket expiry kicks for publish and AI sessions (MAO-4 a, overridePublisher squatters), the AI reader address
allow-list (MAO-4 b) and strict request field types in the hook (ACI-09 follow-up).

Uses the real Agent and hook.decide with an in-memory MediaMTX API stand-in (same shape as /v3/paths/list)."""
from __future__ import annotations

import ipaddress
import sys
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
for p in (ROOT / "contracts" / "src", ROOT / "media" / "agent" / "src"):
    sys.path.insert(0, str(p))

import pytest  # noqa: E402

from aivision_contracts.tokens import sign, sign_compact  # noqa: E402
from aivision_media_agent import app as agent_app  # noqa: E402
from aivision_media_agent.app import MAX_VIEW_SESSIONS_PER_VIEWER, Agent  # noqa: E402
from aivision_media_agent.hook import SyncState, decide, ip_allowed, parse_nets  # noqa: E402

KEY = b"m" * 32
DEV = str(uuid.UUID(int=0xA1))
PATH = "s" + "b" * 24


class FakeMtx:
    """Paths as /v3/paths/list returns them; kick() answers kick_status (a list is consumed one answer per kick) and
    removes the member on 2xx."""

    def __init__(self) -> None:
        self.paths: dict[str, dict] = {}
        self.kicks: list[tuple[str, str]] = []
        self.kick_status: int | list[int] = 200

    def add(self, path: str, sid: str, *, source: bool, typ: str) -> None:
        p = self.paths.setdefault(path, {"name": path, "source": None, "readers": []})
        if source:
            p["source"] = {"type": typ, "id": sid}
        else:
            p["readers"].append({"type": typ, "id": sid})

    def remove(self, sid: str) -> None:
        for p in self.paths.values():
            if p["source"] and p["source"]["id"] == sid:
                p["source"] = None
            p["readers"] = [r for r in p["readers"] if r["id"] != sid]

    def items(self, endpoint: str) -> list[dict]:
        import json
        return json.loads(json.dumps(list(self.paths.values())))

    def kick(self, kind: str, sid: str) -> int:
        self.kicks.append((kind, sid))
        status = self.kick_status.pop(0) if isinstance(self.kick_status, list) else self.kick_status
        if 200 <= status < 300:
            self.remove(sid)
        return status


def view_ticket(sub: str, exp: float | None = None) -> str:
    return sign({"aud": "media", "pur": "view", "path": PATH, "sub": sub, "tid": "t", "exp": exp or time.time() + 600}, KEY, typ="mt+jwt")


def pub_ticket(exp: int | None = None) -> str:
    return sign_compact(KEY, purpose="publish", path=PATH, exp=exp or int(time.time()) + 600, device=DEV, epoch=1)


def ai_ticket(exp: int | None = None) -> str:
    return sign_compact(KEY, purpose="ai", path=PATH, exp=exp or int(time.time()) + 600)


def synced_agent(mtx: FakeMtx, **kw) -> Agent:
    a = Agent("http://127.0.0.1:9", "t" * 64, KEY, mtx, **kw)
    a.state = SyncState(active_paths={PATH}, publishers={PATH: (DEV, 1)}, synced_at=time.time())
    a._swept = True
    return a


def hook_req(sid: str, token: str, *, action: str = "read", protocol: str = "webrtc", ip: str = "127.0.0.1") -> dict:
    return {"action": action, "token": token, "path": PATH, "protocol": protocol, "ip": ip, "id": sid}


def admit(agent: Agent, mtx: FakeMtx, sid: str, token: str, *, action: str = "read", protocol: str = "webrtc", typ: str = "webRTCSession",
          ip: str = "127.0.0.1") -> None:
    status, reason = agent.authorize(hook_req(sid, token, action=action, protocol=protocol, ip=ip))
    assert status == 200, reason
    mtx.add(PATH, sid, source=action == "publish", typ=typ)


# ---------------------------------------------------------------- MAO-5: restart sweep x failed kick

def test_restart_sweep_keeps_kicking_until_the_kick_is_confirmed():
    """Before: the sweep kicked each pre-restart session once and then set _swept whatever MediaMTX answered, so a failed
    sweep kick left the session unmapped (never matched as an ended viewer) for good."""
    mtx = FakeMtx()
    mtx.add(PATH, "web-old", source=False, typ="webRTCSession")
    mtx.add(PATH, "pub-old", source=True, typ="rtspSession")
    agent = Agent("http://127.0.0.1:9", "t" * 64, KEY, mtx)
    agent.state = SyncState(active_paths={PATH}, publishers={PATH: (DEV, 1)}, synced_at=time.time())
    mtx.kick_status = [500, 500]                                      # MediaMTX refuses both sweep kicks once
    assert agent.enforce() == []
    assert sorted(mtx.kicks) == [("rtspsessions", "pub-old"), ("webrtcsessions", "web-old")]
    mtx.kick_status = [503, 200]                                      # next tick: one fails again, one goes through
    first = agent.enforce()
    assert len(first) == 1
    mtx.kick_status = 200
    second = agent.enforce()
    assert sorted(first + second) == [("rtspsessions", "pub-old"), ("webrtcsessions", "web-old")]
    assert agent.enforce() == [] and not agent._unadmitted
    # the sweep set is fixed at the first fresh sync: a session admitted by this process is never swept
    admit(agent, mtx, "web-new", view_ticket("v-new"))
    assert agent.enforce() == []


def test_restart_sweep_stops_kicking_a_session_that_left_mediamtx():
    mtx = FakeMtx()
    mtx.add(PATH, "web-old", source=False, typ="webRTCSession")
    agent = Agent("http://127.0.0.1:9", "t" * 64, KEY, mtx)
    agent.state = SyncState(active_paths={PATH}, publishers={PATH: (DEV, 1)}, synced_at=time.time())
    mtx.kick_status = 500
    assert agent.enforce() == [] and agent._unadmitted == {"web-old"}
    agent.enforce()
    assert mtx.kicks == [("webrtcsessions", "web-old")] * 2             # retried on every tick while it is there
    mtx.remove("web-old")                                             # the client went away on its own
    assert agent.enforce() == [] and not agent._unadmitted
    assert len(mtx.kicks) == 2


def test_restart_sweep_waits_for_mediamtx_when_its_listing_fails():
    """A tick whose path listing fails does not count as the sweep: the next listing still finds the old sessions."""
    mtx = FakeMtx()
    mtx.add(PATH, "pub-old", source=True, typ="rtspSession")
    agent = Agent("http://127.0.0.1:9", "t" * 64, KEY, mtx)
    agent.state = SyncState(active_paths={PATH}, publishers={PATH: (DEV, 1)}, synced_at=time.time())
    real = mtx.items
    mtx.items = lambda endpoint: (_ for _ in ()).throw(OSError("down"))
    assert agent.enforce() == [] and not agent._swept
    mtx.items = real
    assert agent.enforce() == [("rtspsessions", "pub-old")]


# ---------------------------------------------------------------- MAO-1 item 4 (D-149): 2 media sessions per viewer session

def test_a_viewer_session_holds_at_most_two_media_sessions():
    """Before: one view ticket opened any number of concurrent WHEP sessions (probe: [200, 200, 200])."""
    assert MAX_VIEW_SESSIONS_PER_VIEWER == 2
    mtx = FakeMtx()
    agent = synced_agent(mtx)
    t = view_ticket("v-1")
    admit(agent, mtx, "web-1", t)
    admit(agent, mtx, "web-2", t)
    status, reason = agent.authorize(hook_req("web-3", t))
    assert status == 403 and "too many" in reason
    assert "web-3" not in agent.sessions
    assert agent.authorize(hook_req("web-2", t))[0] == 200            # a repeated hook call for a held session is not a new one
    assert agent.authorize(hook_req("web-x", view_ticket("v-2")))[0] == 200  # another viewer session has its own budget
    for i in range(3):                                                # AI and publish tickets are not viewer sessions
        assert agent.authorize(hook_req(f"ai-{i}", ai_ticket(), protocol="rtsp"))[0] == 200


def test_the_count_drops_when_a_media_session_leaves():
    mtx = FakeMtx()
    agent = synced_agent(mtx)
    t = view_ticket("v-1")
    admit(agent, mtx, "web-1", t)
    admit(agent, mtx, "web-2", t)
    assert agent.enforce() == []                                      # both seen in MediaMTX
    mtx.remove("web-1")                                               # the player closed one tab
    assert agent.authorize(hook_req("web-3", t))[0] == 403            # not before the agent has seen it leave
    agent.enforce()
    assert "web-1" not in agent.sessions
    admit(agent, mtx, "web-3", t)                                     # the next tick frees the slot
    # a kicked session frees its slot too
    agent.state.ended_viewers = {"v-1"}
    assert sorted(sid for _, sid in agent.enforce()) == ["web-2", "web-3"]
    assert not [s for s, v in agent.sessions.items() if v["sub"] == "v-1"]


def test_an_admitted_session_that_never_appears_frees_its_slot_after_the_grace():
    mtx = FakeMtx()
    agent = synced_agent(mtx)
    t = view_ticket("v-1")
    for sid in ("web-1", "web-2"):                                    # hook said yes, but WebRTC negotiation failed
        assert agent.authorize(hook_req(sid, t))[0] == 200
    assert agent.authorize(hook_req("web-3", t))[0] == 403
    agent.enforce(now=time.time() + 5)
    assert agent.authorize(hook_req("web-3", t))[0] == 403            # still inside the grace: it may yet show up
    agent.enforce(now=time.time() + agent_app.UNSEEN_MAPPING_TTL_S + 5)
    assert agent.authorize(hook_req("web-3", t))[0] == 200


# ---------------------------------------------------------------- MAO-4 a + overridePublisher squatter: ticket expiry

def test_publish_and_ai_sessions_are_kicked_once_their_ticket_expired():
    """Before: a running session was never checked against its ticket's exp. With overridePublisher false, whoever
    published first with a valid ticket (a captured one, or a cloned edge) kept the path for good; a leaked AI ticket
    that connected once streamed past its exp. View sessions are left alone (the player renews without reconnecting)."""
    mtx = FakeMtx()
    agent = synced_agent(mtx)
    now = time.time()
    admit(agent, mtx, "pub-1", pub_ticket(exp=int(now) + 60), action="publish", protocol="rtsp", typ="rtspSession")
    admit(agent, mtx, "ai-1", ai_ticket(exp=int(now) + 60), protocol="rtsp", typ="rtspSession")
    admit(agent, mtx, "web-1", view_ticket("v-1", exp=now + 60))
    assert agent.sessions["pub-1"]["exp"] == int(now) + 60
    assert agent.enforce(now=now + 30) == []
    agent.state.synced_at = now + 120                                 # the sync stays fresh; only time moved on
    assert agent.enforce(now=now + 63) == []                          # inside the 5 s leeway the ticket check allows
    assert sorted(agent.enforce(now=now + 120)) == [("rtspsessions", "ai-1"), ("rtspsessions", "pub-1")]
    assert "web-1" in agent.sessions and agent.enforce(now=now + 120) == []


def test_a_squatting_publisher_is_removed_at_exp_and_the_edge_publishes_with_its_fresh_ticket():
    mtx = FakeMtx()
    agent = synced_agent(mtx)
    now = int(time.time())
    admit(agent, mtx, "squatter", pub_ticket(exp=now + 30), action="publish", protocol="rtsp", typ="rtspSession")
    agent.state.synced_at = now + 40
    assert agent.enforce(now=now + 40) == [("rtspsessions", "squatter")]
    status, reason = agent.authorize(hook_req("edge", pub_ticket(exp=now + 86400), action="publish", protocol="rtsp"))
    assert status == 200, reason
    assert agent.authorize(hook_req("again", pub_ticket(exp=now - 30), action="publish", protocol="rtsp"))[0] == 403


# ---------------------------------------------------------------- MAO-4 b: AI reader allow-list

def test_ai_reads_only_from_the_listed_worker_addresses():
    """Before: an AI ticket was accepted from any source address over the internet-facing RTSP listener."""
    nets = parse_nets(" 10.20.0.0/16, 192.0.2.7 ,2001:db8::/32")
    assert nets == (ipaddress.ip_network("10.20.0.0/16"), ipaddress.ip_network("192.0.2.7/32"), ipaddress.ip_network("2001:db8::/32"))
    st = SyncState(active_paths={PATH}, publishers={PATH: (DEV, 1)}, synced_at=time.time())
    t = ai_ticket()

    def status(ip, ai_nets=nets):
        return decide(hook_req("x", t, protocol="rtsp", ip=ip), KEY, st, ai_nets=ai_nets)

    assert status("10.20.3.4").status == 200
    assert status("192.0.2.7").status == 200
    assert status("::ffff:10.20.3.4").status == 200                   # IPv4-mapped form of a listed address
    assert status("2001:db8::5").status == 200
    for ip in ("203.0.113.9", "192.0.2.8", "::1", "", "not-an-ip", "2001:db9::1"):
        d = status(ip)
        assert d.status == 403 and d.reason == "address not allowed for AI reads", ip
    assert status("203.0.113.9", ai_nets=()).status == 200            # empty list: every address (development only)
    view = decide(hook_req("w", view_ticket("v"), ip="203.0.113.9"), KEY, st, ai_nets=nets)
    assert view.status == 200                                         # the list applies to AI reads only
    assert ip_allowed("10.20.0.1", ()) is True


def test_agent_applies_the_allow_list_and_a_bad_entry_stops_the_start():
    mtx = FakeMtx()
    agent = synced_agent(mtx, ai_nets=parse_nets("192.0.2.0/24"))
    assert agent.authorize(hook_req("ai-1", ai_ticket(), protocol="rtsp", ip="192.0.2.10"))[0] == 200
    assert agent.authorize(hook_req("ai-2", ai_ticket(), protocol="rtsp", ip="198.51.100.1"))[0] == 403
    assert "ai-2" not in agent.sessions
    for bad in ("10.0.0.0/33", "300.1.1.1", "10.0.0.1/8/9", "host.example"):
        with pytest.raises(ValueError):
            parse_nets(bad)
    assert parse_nets("") == () and parse_nets(None) == () and parse_nets(" , ") == ()


# ---------------------------------------------------------------- hook request field types

@pytest.mark.parametrize("field", ["action", "path", "protocol", "ip", "token", "password", "user"])
@pytest.mark.parametrize("value", [["p"], {"a": 1}, 7, 1.5, True])
def test_hook_refuses_non_string_fields_as_malformed(field, value):
    """Before: only the token was type-checked; a list path raised TypeError (unhashable) and /auth answered 500."""
    st = SyncState(active_paths={PATH}, publishers={PATH: (DEV, 1)}, synced_at=time.time())
    for base in (hook_req("x", pub_ticket(), action="publish", protocol="rtsp"), hook_req("y", view_ticket("v")),
                 hook_req("z", ai_ticket(), protocol="rtsp"), {"action": "api", "ip": "127.0.0.1"}):
        req = {**base, field: value}
        d = decide(req, KEY, st)
        assert d.status == 403 and d.reason == "malformed request", (field, value, d)


def test_hook_keeps_absent_or_null_fields_working_and_never_raises():
    st = SyncState(active_paths={PATH}, publishers={PATH: (DEV, 1)}, synced_at=time.time())
    assert decide({"action": "read", "path": PATH, "protocol": "webrtc", "ip": "127.0.0.1"}, KEY, st).status == 401
    assert decide({"action": "read", "path": PATH, "protocol": "webrtc", "ip": "127.0.0.1", "token": None, "user": None}, KEY, st).status == 401
    assert decide({**hook_req("y", view_ticket("v")), "password": None, "user": None}, KEY, st).status == 200
    for junk in (None, [], "x", 3):
        assert decide(junk, KEY, st).status == 403
    agent = synced_agent(FakeMtx())
    for sid in (["l"], {"d": 1}, 5, None, ""):  # a non-string session id is never mapped, and (round-2 follow-up) not admitted
        assert agent.authorize({**hook_req("x", view_ticket("v-id")), "id": sid}) == (403, "no media session id")
    assert agent.sessions == {}
