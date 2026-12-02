"""Hook decision matrix for the media agent (ISO-11, ISO-12 logic; P0-3a facts; security review AUTHZ-2/ACI-04/MAO-3/MAO-4)."""
from __future__ import annotations

import sys
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
for p in (ROOT / "contracts" / "src", ROOT / "media" / "agent" / "src"):
    sys.path.insert(0, str(p))

import pytest  # noqa: E402

from aivision_contracts.tokens import TokenError, sign, sign_compact, verify_compact  # noqa: E402
from aivision_media_agent.hook import SyncState, decide  # noqa: E402

KEY = b"m" * 32
DEV = str(uuid.UUID(int=0xA1))       # the edge the sync says serves path sabc
OTHER_DEV = str(uuid.UUID(int=0xB2))
EPOCH = 3


def ticket(pur="view", path="sabc", sub="v1", exp=None, key=KEY, typ="mt+jwt", aud="media"):
    return sign({"aud": aud, "pur": pur, "path": path, "sub": sub, "tid": "t", "exp": exp or time.time() + 60}, key, typ=typ)


def pub(path="sabc", device=DEV, epoch=EPOCH, exp=None, key=KEY):
    return sign_compact(key, purpose="publish", path=path, exp=exp or int(time.time()) + 60, device=device, epoch=epoch)


def ai(path="sabc", exp=None, key=KEY):
    return sign_compact(key, purpose="ai", path=path, exp=exp or int(time.time()) + 60)


@pytest.fixture()
def state():
    return SyncState(active_paths={"sabc"}, publishers={"sabc": (DEV, EPOCH)}, ended_viewers={"gone"}, synced_at=time.time())


def req(action="read", token="", path="sabc", ip="127.0.0.1", protocol="webrtc"):
    return {"action": action, "token": token, "path": path, "ip": ip, "protocol": protocol, "id": "x"}


def test_allow_paths(state):
    assert decide(req("read", ticket("view")), KEY, state).status == 200                    # browser WHEP
    assert decide(req("read", ai(), protocol="rtsp"), KEY, state).status == 200             # AI worker over RTSP
    d = decide(req("publish", pub(), protocol="rtsp"), KEY, state)                          # assigned edge, current epoch
    assert d.status == 200 and d.claims["bind"] == (DEV, EPOCH)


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
    (req("publish", ticket("view"), protocol="rtsp"), 403),    # view ticket cannot publish
    (req("read", ticket("view", sub="gone")), 403),            # ended viewer session
    (req("api", "", ip="10.0.0.5"), 403),                      # API only from loopback
    (req("unknown", ticket("view")), 403),
    # D-149 protocol binding (MAO-4): view only over WebRTC, ai and publish only over RTSP(S)
    (req("read", ticket("view"), protocol="rtsp"), 403),
    (req("read", ai(), protocol="webrtc"), 403),               # a leaked AI ticket cannot watch over public WHEP
    (req("read", ticket("ai")), 403),
    (req("publish", pub(), protocol="webrtc"), 403),
    # publish must be the compact ticket bound to the assigned edge and epoch (AUTHZ-2/ACI-04/MAO-3)
    (req("publish", ticket("publish"), protocol="rtsp"), 403),            # unbound JWS publish ticket
    (req("publish", pub(epoch=EPOCH - 1), protocol="rtsp"), 403),         # issued before revoke/rebind/forwarding change
    (req("publish", pub(device=OTHER_DEV), protocol="rtsp"), 403),        # issued to another (e.g. revoked) edge
    (req("publish", pub(path="sother"), path="sother", protocol="rtsp"), 403),  # path not forwarding
])
def test_deny_paths(state, case, expected):
    assert decide(case, KEY, state).status == expected


def test_stale_sync_refuses_new_sessions(state):
    state.synced_at = time.time() - 200
    assert decide(req("read", ticket("view")), KEY, state).status == 403                    # view refused after 120 s
    assert decide(req("publish", pub(), protocol="rtsp"), KEY, state).status == 200         # publish still allowed until 900 s
    state.synced_at = time.time() - 1000
    assert decide(req("publish", pub(), protocol="rtsp"), KEY, state).status == 403
    assert decide(req("read", ticket("view")), KEY, SyncState()).status == 403              # never synced


def test_hook_is_fast(state):
    t = ticket("view")
    t0 = time.perf_counter()
    for _ in range(2000):
        decide(req("read", t), KEY, state)
    per_call_ms = (time.perf_counter() - t0) * 1000 / 2000
    assert per_call_ms < 2.0, per_call_ms


def test_compact_publish_ticket(state):
    good = pub()
    assert good.startswith("c1.publish.") and len("pub:" + good) < 128   # fits FFmpeg's RTSP userinfo buffer
    assert decide(req("publish", good, protocol="rtsp"), KEY, state).status == 200
    other_path = pub(path="sother")
    assert decide(req("publish", other_path, protocol="rtsp"), KEY, state).status == 403
    expired = pub(exp=int(time.time()) - 60)
    assert decide(req("publish", expired, protocol="rtsp"), KEY, state).status == 403
    wrong_key = pub(key=b"x" * 32)
    assert decide(req("publish", wrong_key, protocol="rtsp"), KEY, state).status == 403
    assert decide(req("read", good), KEY, state).status == 403  # a publish ticket cannot read
    assert decide(req("read", good, protocol="rtsp"), KEY, state).status == 403
    assert decide(req("read", ai(), protocol="rtsp"), KEY, state).status == 200
    assert decide(req("publish", ai(), protocol="rtsp"), KEY, state).status == 403
    assert decide(req("publish", "c1.publish.zz.!!", protocol="rtsp"), KEY, state).status == 403
    assert decide(req("publish", "c1.publish.3.zz.!!", protocol="rtsp"), KEY, state).status == 403
    # the replacement edge's ticket differs from the revoked edge's even when issued in the same second
    exp = int(time.time()) + 60
    assert pub(device=DEV, exp=exp) != pub(device=OTHER_DEV, exp=exp) != pub(device=OTHER_DEV, epoch=EPOCH + 1, exp=exp)


def test_epoch_move_invalidates_old_publish_ticket(state):
    """Regression for AUTHZ-2/ACI-04/MAO-3: edge A is revoked and edge B adopts the recorder (same path). Before the fix
    the hook only checked that the path was active, so A's old 24 h ticket published again (200)."""
    old_a = pub(device=DEV, epoch=EPOCH)
    assert decide(req("publish", old_a, protocol="rtsp"), KEY, state).status == 200
    state.publishers["sabc"] = (OTHER_DEV, EPOCH + 2)        # revoke (+1) then adoption by edge B (+1)
    d = decide(req("publish", old_a, protocol="rtsp"), KEY, state)
    assert d.status == 403 and "bad signature" in d.reason   # bound to edge A
    same_dev_old_epoch = pub(device=OTHER_DEV, epoch=EPOCH)
    d = decide(req("publish", same_dev_old_epoch, protocol="rtsp"), KEY, state)
    assert d.status == 403 and "stale epoch" in d.reason
    assert decide(req("publish", pub(device=OTHER_DEV, epoch=EPOCH + 2), protocol="rtsp"), KEY, state).status == 200


def test_compact_contract_needs_binding_for_publish():
    exp = int(time.time()) + 60
    with pytest.raises(ValueError):
        sign_compact(KEY, purpose="publish", path="sabc", exp=exp)                # unbound publish tickets cannot be made
    with pytest.raises(ValueError):
        sign_compact(KEY, purpose="publish", path="sabc", exp=exp, device="not-a-uuid", epoch=1)
    t = pub(exp=exp)
    with pytest.raises(TokenError):
        verify_compact(t, KEY, path="sabc")                                       # verifier must supply the binding
    with pytest.raises(TokenError):
        verify_compact(t, KEY, path="sabc", device=DEV, epoch=-1)
    assert verify_compact(t, KEY, path="sabc", device=DEV.upper(), epoch=EPOCH)["bind"] == (DEV, EPOCH)  # canonical uuid text
