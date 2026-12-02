"""Media agent, round-2 verification follow-ups (2026-12-02).

- A view, AI or publish session without a non-empty string MediaMTX session id is refused (403), not admitted outside
  the per-viewer cap and every kick (fail-open after a MediaMTX upgrade or a newly enabled protocol).
- AIV_AI_READER_IPS is required in production ('*' is the explicit allow-all); before, an empty value only logged a
  warning and AI tickets worked from any address.
- Production refuses a weak service token (shorter than 32 characters or with whitespace): the internal API keeps only
  the SHA-256 of the token, so the agent is the only place that can still see its strength.
"""
from __future__ import annotations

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
from aivision_media_agent.app import Agent, _load_keys  # noqa: E402
from aivision_media_agent.hook import SyncState, ip_allowed, parse_nets  # noqa: E402

KEY = b"m" * 32
DEV = str(uuid.UUID(int=0xB2))
PATH = "s" + "c" * 24


class Mtx:
    def items(self, endpoint: str) -> list[dict]:
        return []

    def kick(self, kind: str, sid: str) -> int:
        return 200


def _agent() -> Agent:
    a = Agent("http://127.0.0.1:9", "t" * 64, KEY, Mtx())
    a.state = SyncState(active_paths={PATH}, publishers={PATH: (DEV, 1)}, synced_at=time.time())
    a._swept = True
    return a


def _requests() -> dict[str, dict]:
    now = time.time()
    view = sign({"aud": "media", "pur": "view", "path": PATH, "sub": "v-1", "tid": "t", "exp": now + 600}, KEY, typ="mt+jwt")
    pub = sign_compact(KEY, purpose="publish", path=PATH, exp=int(now) + 600, device=DEV, epoch=1)
    ai = sign_compact(KEY, purpose="ai", path=PATH, exp=int(now) + 600)
    return {"view": {"action": "read", "protocol": "webrtc", "path": PATH, "ip": "127.0.0.1", "token": view},
            "publish": {"action": "publish", "protocol": "rtsp", "path": PATH, "ip": "198.51.100.7", "user": "pub", "password": pub},
            "ai": {"action": "read", "protocol": "rtsp", "path": PATH, "ip": "127.0.0.1", "user": "ai", "password": ai}}


@pytest.mark.parametrize("purpose", ["view", "publish", "ai"])
@pytest.mark.parametrize("sid", ["<absent>", "", None, 7, ["x"], {"a": 1}])
def test_a_ticketed_session_without_a_session_id_is_refused(purpose, sid):
    """Before: 200 with no mapping, so the session escaped the per-viewer cap, the ended-viewer, revoke and ticket-expiry
    kicks (verifier probe '6_malformed': id=['x'], 7, {'a': 1} and '' all answered 200 with 0 mappings)."""
    agent = _agent()
    req = dict(_requests()[purpose])
    if sid != "<absent>":
        req["id"] = sid
    assert agent.authorize(req) == (403, "no media session id")
    assert agent.sessions == {}
    assert agent.authorize({**req, "id": "sess-1"})[0] == 200          # the same request with an id is admitted and tracked
    assert set(agent.sessions) == {"sess-1"}


def test_local_admin_calls_need_no_session_id():
    agent = _agent()
    assert agent.authorize({"action": "api", "ip": "127.0.0.1"}) == (200, "local admin")
    assert agent.authorize({"action": "metrics", "ip": "203.0.113.4"})[0] == 403
    assert agent.sessions == {}


def test_the_ai_reader_allow_list_is_required_in_production():
    """Before: create_app only logged a warning for an empty AIV_AI_READER_IPS in production and allowed every address."""
    with pytest.raises(RuntimeError, match="AIV_AI_READER_IPS"):
        agent_app.ai_reader_nets({"AIV_ENV": "production"})
    with pytest.raises(RuntimeError, match="AIV_AI_READER_IPS"):
        agent_app.ai_reader_nets({"AIV_ENV": "production", "AIV_AI_READER_IPS": " , "})
    nets = agent_app.ai_reader_nets({"AIV_ENV": "production", "AIV_AI_READER_IPS": "10.8.0.0/24, 192.0.2.7"})
    assert ip_allowed("10.8.0.9", nets) and ip_allowed("192.0.2.7", nets) and not ip_allowed("203.0.113.1", nets)
    everyone = agent_app.ai_reader_nets({"AIV_ENV": "production", "AIV_AI_READER_IPS": "*"})   # explicit allow-all
    assert ip_allowed("203.0.113.1", everyone) and ip_allowed("2001:db8::1", everyone) and ip_allowed("::ffff:198.51.100.2", everyone)
    assert not ip_allowed("not-an-ip", everyone)
    with pytest.raises(ValueError):
        parse_nets("*, 10.0.0.0/8")                                     # '*' cannot be mixed with a list
    assert agent_app.ai_reader_nets({"AIV_ENV": "dev"}) == ()          # development keeps allow-all by default
    assert agent_app.ai_reader_nets({}) == ()


def test_create_app_refuses_to_start_in_production_without_the_allow_list(monkeypatch, tmp_path):
    kdir = tmp_path / "keys"
    kdir.mkdir()
    (kdir / "media_ticket.key").write_text("ab" * 32, encoding="utf-8")
    (kdir / "svc_media_agent.key").write_text("Q" * 43, encoding="utf-8")
    for name, value in (("AIV_ENV", "production"), ("AIV_KEYS_DIR", str(kdir))):
        monkeypatch.setenv(name, value)
    monkeypatch.delenv("AIV_INTERNAL_TOKEN", raising=False)
    monkeypatch.delenv("AIV_AI_READER_IPS", raising=False)
    with pytest.raises(RuntimeError, match="AIV_AI_READER_IPS"):
        agent_app.create_app()
    monkeypatch.setenv("AIV_AI_READER_IPS", "10.8.0.0/24")
    app = agent_app.create_app()
    assert app.state.agent.ai_nets == parse_nets("10.8.0.0/24")


@pytest.mark.parametrize("weak", ["agent", "a" * 31, "a b" * 16, "x" * 20 + "\t" + "y" * 20])
def test_production_refuses_a_weak_service_token(tmp_path, weak):
    """Before: a token such as 'agent' was accepted end to end in production (the internal API only has its hash)."""
    kdir = tmp_path / "keys"
    kdir.mkdir()
    (kdir / "media_ticket.key").write_text("ab" * 32, encoding="utf-8")
    with pytest.raises(RuntimeError, match="at least 32 characters"):
        _load_keys({"AIV_KEYS_DIR": str(kdir), "AIV_ENV": "production", "AIV_INTERNAL_TOKEN": weak}, root=tmp_path)
    (kdir / "svc_media_agent.key").write_text(weak, encoding="utf-8")
    with pytest.raises(RuntimeError, match="at least 32 characters"):
        _load_keys({"AIV_KEYS_DIR": str(kdir), "AIV_ENV": "production"}, root=tmp_path)


def test_a_strong_token_is_accepted_and_development_keeps_its_own_rules(tmp_path):
    kdir = tmp_path / "keys"
    kdir.mkdir()
    (kdir / "media_ticket.key").write_text("ab" * 32, encoding="utf-8")
    strong = "Zq3-" * 8 + "_x9"                                         # 35 URL-safe characters
    assert _load_keys({"AIV_KEYS_DIR": str(kdir), "AIV_ENV": "production", "AIV_INTERNAL_TOKEN": strong}, root=tmp_path)[1] == strong
    assert _load_keys({"AIV_KEYS_DIR": str(kdir), "AIV_INTERNAL_TOKEN": "short-dev-token"}, root=tmp_path)[1] == "short-dev-token"
