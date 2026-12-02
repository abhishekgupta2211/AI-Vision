"""Agent, adapters, state and CLI units (no network)."""
from __future__ import annotations

import io
import json
import logging
import secrets
import subprocess
import sys
from pathlib import Path

import pytest

from aivision_edge.adapters import AdapterError, get_adapter
from aivision_edge.adapters.base import RecorderTarget
from aivision_edge.agent import Agent, channel_bodies, merge_cloud_ids, recorder_body
from aivision_edge.cloud import ApiRefusal
from aivision_edge.config import AgentLock, ChannelRecord, DataDir, EdgeState, RecorderRecord, resolve_data_dir
from aivision_edge.forwarder import LoggingForwarder
from aivision_edge.health import adapter_for
from aivision_edge.vault import SecretVault

ROOT = Path(__file__).resolve().parents[2]


def _rec(local_id="r1", cloud_id="rec-1") -> RecorderRecord:
    return RecorderRecord(local_id=local_id, name="Mock NVR", adapter="mock", host="127.0.0.77", port=10654,
                          device_uid="mock:127.0.0.77:10654", cloud_id=cloud_id,
                          channels=[ChannelRecord("101", "Cam main", "Streaming/Channels/101", "main", codec="H264", width=1280,
                                                  height=720, fps=10.0),
                                    ChannelRecord("102", "Cam sub", "Streaming/Channels/102", "sub")])


def test_mock_and_generic_adapters():
    m = get_adapter("mock", RecorderTarget("127.0.0.77", 10654))
    assert m.identity().device_uid == "mock:127.0.0.77:10654" and [c.channel_key for c in m.channels()] == ["101", "102"]
    assert [c.profile for c in m.channels()] == ["main", "sub"]
    g = get_adapter("generic_rtsp", RecorderTarget("192.168.1.20", 554), paths=["gate=Streaming/Channels/101", "Streaming/Channels/102", "/live/sub"])
    assert [(c.channel_key, c.source_path, c.profile) for c in g.channels()] == [
        ("gate", "Streaming/Channels/101", "main"), ("2", "Streaming/Channels/102", "sub"), ("3", "live/sub", "sub")]
    assert g.stream_url(g.channels()[0]) == "rtsp://192.168.1.20:554/Streaming/Channels/101"
    assert get_adapter("generic_rtsp", RecorderTarget("fd00::5", 554), paths=["a"]).stream_url(
        get_adapter("generic_rtsp", RecorderTarget("fd00::5", 554), paths=["a"]).channels()[0]) == "rtsp://[fd00::5]:554/a"
    for bad in (["rtsp://admin:{pw}@10.0.0.1/x"], ["admin:pw@10.0.0.1/x"], ["a b"], ["k=x", "k=y"], [], ["x#frag"], ["?channel=1"],
                ["a\tb"]):
        with pytest.raises(AdapterError):
            get_adapter("generic_rtsp", RecorderTarget("10.0.0.1", 554), paths=bad)
    with pytest.raises(AdapterError):
        get_adapter("onvif-x", RecorderTarget("10.0.0.1", 554))


def test_generic_rtsp_accepts_query_string_paths():
    g = get_adapter("generic_rtsp", RecorderTarget("192.168.1.30", 554),
                    paths=["cam/realmonitor?channel=1&subtype=0", "cam/realmonitor?channel=1&subtype=1",
                           "door=cam/realmonitor?channel=2&subtype=0", "h264Preview_01_sub", "/live?stream=1"])
    assert [(c.channel_key, c.source_path, c.profile) for c in g.channels()] == [
        ("1", "cam/realmonitor?channel=1&subtype=0", "main"), ("2", "cam/realmonitor?channel=1&subtype=1", "sub"),
        ("door", "cam/realmonitor?channel=2&subtype=0", "main"), ("4", "h264Preview_01_sub", "sub"), ("5", "live?stream=1", "main")]
    assert g.stream_url(g.channels()[0]) == "rtsp://192.168.1.30:554/cam/realmonitor?channel=1&subtype=0"
    # the stored inventory rebuilds the same adapter (agent side: stream URLs for the forwarder)
    rec = RecorderRecord(local_id="x", name="Dahua", adapter="generic_rtsp", host="192.168.1.30", port=554, device_uid="rtsp:x",
                         channels=[ChannelRecord(c.channel_key, c.name, c.source_path, c.profile) for c in g.channels()])
    again = adapter_for(rec, None)
    assert [(c.channel_key, c.source_path) for c in again.channels()] == [(c.channel_key, c.source_path) for c in g.channels()]


def test_cloud_bodies_match_the_edge_api():
    r = _rec()
    assert recorder_body(r) == {"device_uid": "mock:127.0.0.77:10654", "name": "Mock NVR", "adapter_key": "mock", "vendor": None,
                                "model": None, "firmware": None, "host": "127.0.0.77", "port": 10654}
    b = channel_bodies(r)
    assert b[0] == {"channel_key": "101", "name": "Cam main", "input_kind": "unknown", "profile": "main",
                    "source_path": "Streaming/Channels/101", "codec": "H264", "width": 1280, "height": 720, "fps": 10.0}
    assert "codec" not in b[1] and "width" not in b[1]


def test_state_round_trip_and_merge_under_lock(data_dir):
    st = EdgeState(api_base="http://127.0.0.1:8200", device_id="d", site_id="s", recorders=[_rec(cloud_id=None)])
    data_dir.save_state(st)
    loaded = data_dir.load_state()
    assert loaded.paired and loaded.recorders[0].channels[0].width == 1280 and loaded.recorders[0].key == "127.0.0.77:10654"
    registered = _rec(cloud_id="rec-9")
    registered.channels[0].cloud_id, registered.channels[1].cloud_id = "cam-1", "cam-2"
    # another process added a recorder meanwhile; merging keeps it
    data_dir.update_state(lambda s: s.recorders.append(_rec(local_id="r2", cloud_id=None)))
    data_dir.update_state(lambda s: merge_cloud_ids(s, registered))
    final = data_dir.load_state()
    assert [r.local_id for r in final.recorders] == ["r1", "r2"]
    assert final.recorders[0].cloud_id == "rec-9" and [c.cloud_id for c in final.recorders[0].channels] == ["cam-1", "cam-2"]
    assert final.recorders[1].cloud_id is None
    assert "password" not in data_dir.state_file.read_text()


def test_reconcile_starts_stops_and_restarts_forwarding(data_dir):
    log = logging.getLogger("test.reconcile")
    a = Agent(data_dir, log)
    a.state = EdgeState(api_base="http://127.0.0.1:8200", device_id="d", recorders=[_rec()])
    a.vault = SecretVault(data_dir.vault_file, data_dir.entropy_file)
    pw = secrets.token_urlsafe(10)
    a.vault.put("recorder:r1", {"user": "viewer", "password": pw})
    fw = a.forwarder
    assert isinstance(fw, LoggingForwarder)

    def desired(**flags):
        return {"recorders": [{"id": "rec-1", "channels": [
            {"id": "cam-101", "channel_key": "101", "profile": "main", "forwarding_enabled": flags.get("c101", False)},
            {"id": "cam-102", "channel_key": "102", "profile": "sub", "forwarding_enabled": flags.get("c102", False)}]},
            {"id": "unknown-rec", "channels": [{"id": "x", "channel_key": "1", "forwarding_enabled": True}]}]}
    a.reconcile(desired(c101=True))
    assert set(fw.active()) == {"cam-101"}
    spec = fw.active()["cam-101"]
    assert spec.stream_url == "rtsp://127.0.0.77:10654/Streaming/Channels/101" and pw not in repr(spec) and pw in spec.source_url.reveal()
    a.reconcile(desired(c101=True))  # unchanged: no restart
    assert fw.active()["cam-101"] is spec
    a.reconcile(desired(c101=True, c102=True))
    assert set(fw.active()) == {"cam-101", "cam-102"}
    a.reconcile(desired(c102=True))
    assert set(fw.active()) == {"cam-102"}
    a.reconcile({"recorders": []})
    assert fw.active() == {}
    assert "unknown-rec" in a._warned


class FakeEdgeClient:
    """The device API as far as inventory and status go: a recorder id answers only while it belongs to this device."""

    def __init__(self) -> None:
        self.owned: set[str] = set()
        self.calls: list[tuple] = []
        self.always_404 = False

    def register_recorder(self, token, body):
        self.calls.append(("register", body["device_uid"]))
        self.owned.add("rec-new")  # the cloud's upsert on site + device_uid moves the recorder to this device
        return {"id": "rec-new", "created": False}

    def register_channels(self, token, rid, channels):
        if rid not in self.owned:
            raise ApiRefusal(404, "not_found")
        return {"ids": [f"cam-{c['channel_key']}" for c in channels]}

    def recorder_status(self, token, rid, status, channels):
        self.calls.append(("status", rid))
        if self.always_404 or rid not in self.owned:
            raise ApiRefusal(404, "not_found", "Not found")
        return {"ok": True}


class FakeSession:
    def __init__(self, client) -> None:
        self.client = client

    def call(self, fn, *args):
        return fn("token", *args)


def test_recorder_unknown_to_the_cloud_is_registered_again_once_not_in_a_loop(data_dir):
    stale = _rec(cloud_id="rec-of-revoked-device")
    stale.channels[0].cloud_id, stale.channels[1].cloud_id = "old-101", "old-102"
    data_dir.save_state(EdgeState(api_base="http://127.0.0.1:8200", device_id="dev-2", site_id="s", recorders=[stale]))
    a = Agent(data_dir, logging.getLogger("test.reregister"))
    a.vault = SecretVault(data_dir.vault_file, data_dir.entropy_file)
    a._load_state()
    client = FakeEdgeClient()
    a.session = FakeSession(client)
    ch = a.checkers["r1"]
    ch.checks, ch.state.status, ch.state.channels = 1, "online", {"101": "online", "102": "online"}
    assert a.report_status_changes() == 0.0  # 404: handled, no backoff
    assert a.inventory_due and data_dir.load_state().recorders[0].cloud_id is None
    assert [c.cloud_id for c in data_dir.load_state().recorders[0].channels] == [None, None]
    assert a.sync_inventory() is None and not a.inventory_due
    st = data_dir.load_state().recorders[0]
    assert st.cloud_id == "rec-new" and [c.cloud_id for c in st.channels] == ["cam-101", "cam-102"]
    assert a.report_status_changes() is None and client.calls[-1] == ("status", "rec-new")
    # a cloud that keeps answering 404 right after the re-registration gets the refusal backoff, not a loop
    client.always_404 = True
    a.reported.clear()
    d = a.report_status_changes()
    assert d is not None and d > 0 and not a.inventory_due and data_dir.load_state().recorders[0].cloud_id == "rec-new"
    assert sum(1 for c in client.calls if c[0] == "register") == 1


def test_recorder_served_by_another_edge_is_parked_quietly(data_dir, caplog):
    data_dir.save_state(EdgeState(api_base="http://127.0.0.1:8200", device_id="dev-2", site_id="s", recorders=[_rec(cloud_id=None)]))
    a = Agent(data_dir, logging.getLogger("test.owned"))
    a.vault = SecretVault(data_dir.vault_file, data_dir.entropy_file)
    a._load_state()
    client = FakeEdgeClient()

    def owned(token, body):
        client.calls.append(("register", body["device_uid"]))
        raise ApiRefusal(409, "recorder_owned_by_other_edge", "This recorder is served by another edge device.")
    client.register_recorder = owned
    a.session = FakeSession(client)
    with caplog.at_level(logging.DEBUG, logger="test.owned"):
        assert a.sync_inventory() is None  # not a retry storm: parked, the loop goes on
        assert a.sync_inventory() is None
    assert len(client.calls) == 1  # parked for 10 minutes
    assert sum(1 for r in caplog.records if "another active edge" in r.getMessage()) == 1  # logged once
    assert not [r for r in caplog.records if "retrying" in r.getMessage()]
    a._owned_elsewhere["r1"] = 0.0  # the 10 minutes are over
    del client.register_recorder  # the other edge was revoked: the recorder is adopted
    assert a.sync_inventory() is None and data_dir.load_state().recorders[0].cloud_id == "rec-new"
    assert "r1" not in a._owned_elsewhere


def test_pairing_again_after_revocation_clears_cloud_ids_and_keeps_recorders(data_dir, monkeypatch):
    from aivision_edge import pairing

    class FakePairClient:
        def __init__(self, api):
            self.api_base = "http://127.0.0.1:9"

        def pairing_start(self, code, name, hostname, version, sha):
            return {"pairing_id": "p-2", "match_code": "123456"}

        def pairing_poll(self, pairing_id, secret):
            return {"status": "confirmed", "device_id": "dev-2", "site_id": "site-1"}

        def token(self, device_id, secret):
            return {"access_token": "t", "expires_in": 600}
    old = _rec(cloud_id="rec-of-dev-1")
    old.channels[0].cloud_id = "cam-of-dev-1"
    data_dir.save_state(EdgeState(api_base="http://127.0.0.1:9", device_id="dev-1", site_id="site-1",
                                  revoked_at="2026-12-01T10:00:00+00:00", recorders=[old]))
    v = SecretVault(data_dir.vault_file, data_dir.entropy_file)
    v.put("recorder:r1", {"user": "viewer", "password": secrets.token_urlsafe(10)})
    monkeypatch.setattr(pairing, "CloudClient", FakePairClient)
    out = io.StringIO()
    rc = pairing.pair(data_dir, logging.getLogger("test.repair"), api="http://127.0.0.1:9", code="AAAA-BBBB", name="PC",
                      poll_s=0, out=out)
    assert rc == 0, out.getvalue()
    st = data_dir.load_state()
    assert st.paired and st.device_id == "dev-2" and st.revoked_at is None and st.pending_pairing_id is None
    assert [r.local_id for r in st.recorders] == ["r1"]
    assert st.recorders[0].cloud_id is None and all(c.cloud_id is None for c in st.recorders[0].channels)
    assert v.get("recorder:r1") is not None and v.get("device_secret")


def test_agent_lock_is_exclusive(tmp_path):
    a, b = AgentLock(tmp_path / "agent.lock"), AgentLock(tmp_path / "agent.lock")
    assert a.acquire()
    assert not b.acquire() and b.held_by_other()
    a.release()
    assert b.acquire()
    b.release()


def test_data_dir_resolution(monkeypatch, tmp_path):
    monkeypatch.delenv("AIV_EDGE_DATA_DIR", raising=False)
    monkeypatch.delenv("AIV_EDGE_INSTANCE", raising=False)
    assert resolve_data_dir("shop1") == ROOT / ".local" / "edge-shop1"
    assert resolve_data_dir() == ROOT / ".local" / "edge-default"
    with pytest.raises(ValueError):
        resolve_data_dir("../evil")
    monkeypatch.setenv("AIV_EDGE_DATA_DIR", str(tmp_path / "x"))
    assert resolve_data_dir("shop1") == tmp_path / "x"


def _cli(args, data_dir: DataDir, stdin: bytes | None = None):
    import os
    env = {**os.environ, "PYTHONPATH": str(ROOT / "edge-connector" / "src")}
    return subprocess.run([sys.executable, "-m", "aivision_edge", "--data-dir", str(data_dir.path), *args], input=stdin,
                          capture_output=True, timeout=60, env=env, stdin=None if stdin is not None else subprocess.DEVNULL)


def test_cli_guards_without_network(data_dir):
    r = _cli(["recorder", "add", "--host", "127.0.0.77", "--port", "10654", "--user", "u", "--password-stdin"], data_dir, b"x\n")
    assert r.returncode == 2 and b"required: --adapter" in r.stderr  # no silent 'mock' default for a real recorder
    add = ["recorder", "add", "--adapter", "mock", "--port"]
    r = _cli([*add, "10654", "--host", "127.0.0.77", "--user", "u"], data_dir)
    assert r.returncode == 2 and b"--password-stdin" in r.stderr and b"never on the command line" in r.stderr
    r = _cli([*add, "10654", "--host", "127.0.0.77", "--user", "u", "--password-stdin"], data_dir, b"x\n")
    assert r.returncode == 2 and b"not paired" in r.stdout
    data_dir.save_state(EdgeState(api_base="http://127.0.0.1:9", device_id="d", site_id="s"))
    r = _cli([*add, "554", "--host", "8.8.8.8", "--user", "u", "--password-stdin"], data_dir, b"x\n")
    assert r.returncode == 7 and b"public addresses" in r.stdout
    r = _cli([*add, "554", "--host", "nvr.example.com", "--user", "u", "--password-stdin"], data_dir, b"x\n")
    assert r.returncode == 7 and b"host names are not allowed" in r.stdout
    r = _cli(["pair", "--api", "http://127.0.0.1:9", "--code", "AAAA-BBBB", "--name", "x"], data_dir)
    assert r.returncode == 2 and b"already paired" in r.stdout
    r = _cli(["status", "--json"], data_dir)
    doc = json.loads(r.stdout)
    assert r.returncode == 0 and doc["paired"] and not doc["agent_running"]
    r = _cli(["unpair"], data_dir)
    assert r.returncode == 0 and not data_dir.load_state().paired
    r = _cli(["pair", "--api", "http://api.example.com", "--code", "AAAA-BBBB", "--name", "x"], data_dir)
    assert r.returncode == 2 and b"loopback API only" in r.stdout
    r = _cli(["run"], data_dir)
    assert r.returncode == 2 and b"not paired" in r.stderr


def test_pairing_banner_is_prominent():
    from aivision_edge.pairing import banner, secret_sha256
    buf = io.StringIO()
    banner("042917", buf)
    assert "MATCH CODE:   042917" in buf.getvalue()
    assert secret_sha256("abc") == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
