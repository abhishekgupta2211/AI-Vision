"""Hook decision matrix for the media agent (ISO-11, ISO-12 logic; P0-3a facts)."""
from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
for p in (ROOT / "contracts" / "src", ROOT / "media" / "agent" / "src"):
    sys.path.insert(0, str(p))

import pytest  # noqa: E402

from aivision_contracts.tokens import sign, sign_compact  # noqa: E402
from aivision_media_agent.hook import SyncState, decide  # noqa: E402

KEY = b"m" * 32


def ticket(pur="view", path="sabc", sub="v1", exp=None, key=KEY, typ="mt+jwt", aud="media"):
    return sign({"aud": aud, "pur": pur, "path": path, "sub": sub, "tid": "t", "exp": exp or time.time() + 60}, key, typ=typ)


@pytest.fixture()
def state():
    return SyncState(active_paths={"sabc"}, ended_viewers={"gone"}, synced_at=time.time())


def req(action="read", token="", path="sabc", ip="127.0.0.1", protocol="webrtc"):
    return {"action": action, "token": token, "path": path, "ip": ip, "protocol": protocol, "id": "x"}


def test_allow_paths(state):
    assert decide(req("read", ticket("view")), KEY, state).status == 200
    assert decide(req("read", ticket("ai")), KEY, state).status == 200
    assert decide(req("publish", ticket("publish"), protocol="rtsp"), KEY, state).status == 200


@pytest.mark.parametrize("case,expected", [
    (req("read", ""), 401),                                    # first call without credentials: ask for them
    (req("read", "garbage"), 403),
    (req("read", ticket("view", key=b"x" * 32)), 403),         # wrong key
    (req("read", ticket("view", exp=time.time() - 60)), 403),  # expired
    (req("read", ticket("view", typ="dt+jwt")), 403),          # device token is not a media ticket
    (req("read", ticket("view", aud="edge")), 403),
    (req("read", ticket("view", path="sother")), 403),         # ticket for another camera
    (req("read", ticket("view", path="sother"), path="sother"), 403),  # path not forwarding
    (req("read", ticket("publish")), 403),                     # publish ticket cannot read
    (req("publish", ticket("view")), 403),                     # view ticket cannot publish
    (req("read", ticket("view", sub="gone")), 403),            # ended viewer session
    (req("api", "", ip="10.0.0.5"), 403),                      # API only from loopback
    (req("unknown", ticket("view")), 403),
])
def test_deny_paths(state, case, expected):
    assert decide(case, KEY, state).status == expected


def test_stale_sync_refuses_new_sessions(state):
    state.synced_at = time.time() - 200
    assert decide(req("read", ticket("view")), KEY, state).status == 403            # view refused after 120 s
    assert decide(req("publish", ticket("publish")), KEY, state).status == 200      # publish still allowed until 900 s
    state.synced_at = time.time() - 1000
    assert decide(req("publish", ticket("publish")), KEY, state).status == 403
    assert decide(req("read", ticket("view")), KEY, SyncState()).status == 403      # never synced


def test_hook_is_fast(state):
    t = ticket("view")
    t0 = time.perf_counter()
    for _ in range(2000):
        decide(req("read", t), KEY, state)
    per_call_ms = (time.perf_counter() - t0) * 1000 / 2000
    assert per_call_ms < 2.0, per_call_ms


def test_compact_publish_ticket(state):
    good = sign_compact(KEY, purpose="publish", path="sabc", exp=int(time.time()) + 60)
    assert len("pub:" + good) < 128
    assert decide(req("publish", good, protocol="rtsp"), KEY, state).status == 200
    other_path = sign_compact(KEY, purpose="publish", path="sother", exp=int(time.time()) + 60)
    assert decide(req("publish", other_path, protocol="rtsp"), KEY, state).status == 403
    expired = sign_compact(KEY, purpose="publish", path="sabc", exp=int(time.time()) - 60)
    assert decide(req("publish", expired, protocol="rtsp"), KEY, state).status == 403
    wrong_key = sign_compact(b"x" * 32, purpose="publish", path="sabc", exp=int(time.time()) + 60)
    assert decide(req("publish", wrong_key, protocol="rtsp"), KEY, state).status == 403
    assert decide(req("read", good), KEY, state).status == 403  # a publish ticket cannot read
    ai = sign_compact(KEY, purpose="ai", path="sabc", exp=int(time.time()) + 60)
    assert decide(req("read", ai, protocol="rtsp"), KEY, state).status == 200
    assert decide(req("publish", ai, protocol="rtsp"), KEY, state).status == 403
    assert decide(req("publish", "c1.publish.zz.!!", protocol="rtsp"), KEY, state).status == 403
