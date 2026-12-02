"""Health checker units against the in-process fake RTSP recorder, with fake clocks: a stored credential that stops
working costs exactly one failed login (sticky auth_failed), and unanswered credentialed checks back off with an
escalating hold instead of one attempt every few minutes."""
from __future__ import annotations

import secrets

import pytest

from aivision_edge.canary import CanaryGuard
from aivision_edge.config import ChannelRecord, RecorderRecord
from aivision_edge.health import HealthChecker
from aivision_edge.rtsp import Credentials, RtspClient
from aivision_edge.target_policy import TargetPolicy
from test_edge_rtsp_unit import FakeRecorder


class Clock:
    def __init__(self, t: float) -> None:
        self.t = t

    def __call__(self) -> float:
        return self.t


@pytest.fixture()
def fake():
    srvs = []

    def make(**kw):
        s = FakeRecorder("admin", secrets.token_urlsafe(10), **kw)
        srvs.append(s)
        return s
    yield make
    for s in srvs:
        s.close()


def _record(f: FakeRecorder) -> RecorderRecord:
    return RecorderRecord(local_id="r1", name="Fake NVR", adapter="generic_rtsp", host="127.0.0.1", port=f.port,
                          device_uid=f"rtsp:127.0.0.1:{f.port}",
                          channels=[ChannelRecord("101", "Main", "Streaming/Channels/101", "main"),
                                    ChannelRecord("102", "Missing", "missing", "sub")])


def _setup(f, tmp_path, password):
    wall, mono = Clock(3_000_000.0), Clock(1_000.0)
    canary = CanaryGuard(tmp_path / "canary.json", clock=wall)
    creds = {"c": Credentials(f.user, password)}
    hc = HealthChecker(_record(f), lambda: creds["c"], policy=TargetPolicy(), canary=canary, timeout=2.0, clock=mono)
    return hc, canary, creds, wall, mono


def _advance(wall: Clock, mono: Clock, s: float) -> None:
    wall.t += s
    mono.t += s


def test_changed_recorder_password_costs_one_failed_login_not_one_every_few_minutes(fake, tmp_path):
    f = fake()
    hc, canary, creds, wall, mono = _setup(f, tmp_path, "old-" + f.pw)
    st = hc.check()
    assert st.status == "auth_failed" and "recorder add" in st.error and f.credentialed() == 1
    options_before = sum(1 for r in f.requests if r["method"] == "OPTIONS")
    for _ in range(4 * 24 * 3):  # three days of checks every 15 minutes (well past every hold of the schedule)
        _advance(wall, mono, 900)
        st = hc.check()
        assert st.status == "auth_failed" and "recorder add" in st.error and st.reachable
    assert f.credentialed() == 1  # Hikvision/Dahua lock after ~5 failures: this install never gets near that
    assert sum(1 for r in f.requests if r["method"] == "OPTIONS") - options_before == 4 * 24 * 3  # still watched
    # a restarted agent (new checker, same canary.json) does not try again either
    hc2 = HealthChecker(_record(f), lambda: creds["c"], policy=TargetPolicy(), canary=CanaryGuard(tmp_path / "canary.json", clock=wall),
                        timeout=2.0, clock=mono)
    assert hc2.check().status == "auth_failed" and f.credentialed() == 1
    # 'recorder add' with the new password succeeds (one credentialed request) and clears the sticky refusal
    with RtspClient("127.0.0.1", f.port, policy=TargetPolicy(), credentials=Credentials(f.user, f.pw), canary=canary) as c:
        assert c.describe("Streaming/Channels/101").status == 200
    creds["c"] = Credentials(f.user, f.pw)  # the agent reloads the vault after state.json changed
    _advance(wall, mono, 61)
    st = hc.check()
    assert st.status == "online" and st.channels == {"101": "online", "102": "stream_unavailable"} and st.error is None
    assert f.credentialed() == 1 + 1 + 2  # the refused one, the add, one check of two channels on one connection


def test_unanswered_credentialed_checks_back_off_with_an_escalating_hold(fake, tmp_path):
    f = fake(bad_auth="drop")
    hc, canary, creds, wall, mono = _setup(f, tmp_path, "wrong-" + f.pw)
    st = hc.check()
    assert st.status == "unknown" and "counted as a failed attempt" in st.error and st.canary_blocked_s == 300
    assert f.credentialed() == 1
    _advance(wall, mono, 290)
    st = hc.check()
    assert st.status == "auth_failed" and 0 < st.canary_blocked_s <= 10 and f.credentialed() == 1
    _advance(wall, mono, 15)  # first hold (300 s) over: one more attempt, then a 30 min hold
    st = hc.check()
    assert f.credentialed() == 2 and st.canary_blocked_s == 1800
    for _ in range(7):  # 7 x 4 min = 28 min: still inside the second hold
        _advance(wall, mono, 240)
        hc.check()
    assert f.credentialed() == 2
    _advance(wall, mono, 240)  # 32 min after the second failure: third attempt, then 2 h
    assert hc.check().canary_blocked_s == 7200 and f.credentialed() == 3


def test_options_only_when_no_credential_is_stored(fake, tmp_path):
    f = fake()
    wall, mono = Clock(3_000_000.0), Clock(1_000.0)
    hc = HealthChecker(_record(f), lambda: None, policy=TargetPolicy(), canary=CanaryGuard(tmp_path / "c.json", clock=wall),
                       timeout=2.0, clock=mono)
    st = hc.check()
    assert st.status == "auth_failed" and st.error == "no stored credentials" and f.credentialed() == 0
    assert [r["method"] for r in f.requests] == ["OPTIONS"]
