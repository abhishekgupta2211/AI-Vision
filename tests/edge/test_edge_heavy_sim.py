"""Heavy: the mock recorder simulator and the connector's RTSP client and stream probe against it.

Run under the heavy lock:  AIV_EDGE_HEAVY=1 scripts/aiv.ps1 heavy -Label edge-sim -- python -m pytest tests/edge/test_edge_heavy_sim.py
"""
from __future__ import annotations

import json
import os
import secrets
import socket
import subprocess
import sys
import time
from pathlib import Path

import psutil
import pytest

from aivision_edge.canary import CanaryGuard
from aivision_edge.probe import probe_channel
from aivision_edge.rtsp import Credentials, RtspAuthFailed, RtspClient, parse_sdp
from aivision_edge.target_policy import TargetPolicy
from aivision_sim import _paths
from aivision_sim.mock_recorder import MockRecorder, MockRecorderError

pytestmark = pytest.mark.heavy

ROOT = Path(__file__).resolve().parents[2]
PY = sys.executable
PORT, API = 10654, 10697


def proc_ident(pid: int) -> tuple[int, float]:
    return pid, psutil.Process(pid).create_time()


def proc_gone(ident: tuple[int, float], timeout: float = 10.0) -> bool:
    """True once the process with this PID and creation time no longer exists (PID reuse is not mistaken for it)."""
    end = time.monotonic() + timeout
    while True:
        try:
            if psutil.Process(ident[0]).create_time() != ident[1]:
                return True
        except psutil.NoSuchProcess:
            return True
        if time.monotonic() > end:
            return False
        time.sleep(0.2)


@pytest.fixture(scope="module")
def rec():
    r = MockRecorder(PORT, api_port=API, log_level="debug")
    r.start()
    ident = proc_ident(r.proc.pid)
    yield r
    r.stop()
    assert not r.config_file.exists(), "the config holding the password must be removed on stop"
    assert proc_gone(ident), f"MediaMTX {ident[0]} survived stop()"


def test_reserved_ports_and_non_loopback_refused():
    for kw in ({"port": 10554}, {"port": 10660, "api_port": 29997}, {"port": 10660, "host": "192.168.1.5"}):
        with pytest.raises(MockRecorderError):
            MockRecorder(**kw)


def test_clips_match_spec(rec):
    main, sub = rec.clips["main"], rec.clips["sub"]
    assert (main["width"], main["height"], sub["width"], sub["height"]) == (1280, 720, 640, 360)
    for c in (main, sub):
        assert c["codec"] == "h264" and c["has_b_frames"] == 0 and c["avg_frame_rate"] == "10/1" and c["packets"] == 300
        assert c["profile"] == "Constrained Baseline"


def test_binds_only_loopback_tcp(rec):
    pid = rec.proc.pid
    tcp, udp = set(), set()
    for c in psutil.net_connections(kind="inet"):
        if c.pid != pid or not c.laddr:
            continue
        if c.type == socket.SOCK_STREAM and c.status == psutil.CONN_LISTEN:
            tcp.add(f"{c.laddr.ip}:{c.laddr.port}")
        elif c.type == socket.SOCK_DGRAM:
            udp.add(f"{c.laddr.ip}:{c.laddr.port}")
    assert tcp == {f"127.0.0.77:{PORT}", f"127.0.0.1:{API}"} and udp == set()
    assert rec.proc.in_job, "MediaMTX must be in the kill-on-close job"


def test_options_unauthenticated_and_digest_only(rec):
    with RtspClient(rec.host, rec.port, policy=TargetPolicy()) as c:
        r = c.options()
        assert r.status == 200 and r.header("server") == "gortsplib"
        d = c.request("DESCRIBE", c.url("Streaming/Channels/101"), {"Accept": "application/sdp"})
        assert d.status == 401 and d.www_authenticate and all(x.lower().startswith("digest") for x in d.www_authenticate)
    # the right password sent as pre-emptive Basic is refused (Digest only)
    import base64
    with socket.create_connection((rec.host, rec.port), timeout=5) as s:
        tok = base64.b64encode(f"{rec.user}:{rec.password}".encode()).decode()
        s.sendall(f"DESCRIBE rtsp://{rec.host}:{rec.port}/Streaming/Channels/101 RTSP/1.0\r\nCSeq: 1\r\n"
                  f"Authorization: Basic {tok}\r\n\r\n".encode())
        assert s.recv(4096).startswith(b"RTSP/1.0 401")


def test_right_password_describe_both_paths_and_unknown_path(rec, tmp_path):
    g = CanaryGuard(tmp_path / "canary.json")
    with RtspClient(rec.host, rec.port, policy=TargetPolicy(), credentials=Credentials(rec.user, rec.password), canary=g) as c:
        r101 = c.describe("Streaming/Channels/101")
        r102 = c.describe("Streaming/Channels/102")
        r999 = c.describe("Streaming/Channels/999")
    assert r101.status == 200 and r102.status == 200 and r999.status in (400, 404)
    v = parse_sdp(r101.text).first_video()
    assert v.codec == "H264" and len(v.parameter_sets()) == 2
    assert g.state(f"{rec.host}:{rec.port}").attempts == 1


def test_probe_reports_codec_size_fps_and_no_b_frames(rec, tmp_path):
    expect = {"Streaming/Channels/101": (1280, 720), "Streaming/Channels/102": (640, 360)}
    for path, (w, h) in expect.items():
        with RtspClient(rec.host, rec.port, policy=TargetPolicy(), credentials=Credentials(rec.user, rec.password), timeout=8) as c:
            info = probe_channel(c, path, tmp_path / "tmp")
        assert info.method == "rtsp+ffprobe"
        assert (info.codec, info.width, info.height) == ("H264", w, h), info
        assert info.b_frames is False and info.pict_types.get("B", 0) == 0 and info.frames_analysed >= 20, info
        assert 9.5 <= info.fps <= 10.5 and info.keyframe_interval_s == 2.0, info
        assert info.profile == "Constrained Baseline"
    assert not list((tmp_path / "tmp").glob("*")), "probe samples must be deleted"


def test_udp_transport_refused(rec):
    with RtspClient(rec.host, rec.port, policy=TargetPolicy(), credentials=Credentials(rec.user, rec.password)) as c:
        d = c.describe("Streaming/Channels/101")
        base = d.header("content-base")
        s = c.request("SETUP", base.rstrip("/") + "/trackID=0", {"Transport": "RTP/AVP;unicast;client_port=41000-41001"})
    assert d.status == 200 and s.status != 200


def test_wrong_password_one_credentialed_describe_in_mediamtx_log(rec, tmp_path):
    g = CanaryGuard(tmp_path / "canary.json")
    before = rec.count_requests("DESCRIBE", with_authorization=True)
    fails_before = rec.auth_failures()
    for _ in range(3):  # three tries by an impatient installer: only the first reaches the recorder
        try:
            with RtspClient(rec.host, rec.port, policy=TargetPolicy(), credentials=Credentials(rec.user, "wrong-" + secrets.token_hex(6)),
                            canary=g) as c:
                c.describe("Streaming/Channels/101")
        except RtspAuthFailed:
            pass
        except Exception as e:  # noqa: BLE001
            assert type(e).__name__ == "CanaryBlocked"
    time.sleep(2.5)  # MediaMTX logs the failure after its anti-brute-force pause
    assert rec.count_requests("DESCRIBE", with_authorization=True) - before == 1
    assert rec.auth_failures() - fails_before == 1


def test_cli_prints_credentials_and_stops(tmp_path):
    out, err = tmp_path / "sim.out", tmp_path / "sim.err"
    env = {**os.environ, "PYTHONPATH": str(ROOT / "simulators" / "src")}
    with open(out, "wb") as o, open(err, "wb") as e:
        p = subprocess.Popen([PY, "-m", "aivision_sim.mock_recorder", "--port", "10658", "--api-port", "10699", "--duration", "8",
                              "--run-dir", str(tmp_path / "run")], stdin=subprocess.DEVNULL, stdout=o, stderr=e, env=env)
        try:
            ready = None
            end = time.monotonic() + 40
            while time.monotonic() < end and ready is None:
                for line in out.read_text(encoding="utf-8", errors="replace").splitlines():
                    d = json.loads(line)
                    if d.get("event") in ("ready", "error"):
                        ready = d
                time.sleep(0.3)
            assert ready and ready["event"] == "ready", (out.read_text(), err.read_text())
            assert ready["port"] == 10658 and ready["user"] and ready["password"]
            assert set(ready["paths"]) == {"Streaming/Channels/101", "Streaming/Channels/102"}
            child = proc_ident(ready["mediamtx_pid"])
            assert psutil.Process(child[0]).name().lower() == "mediamtx.exe"
            with RtspClient("127.0.0.77", 10658, policy=TargetPolicy(), credentials=Credentials(ready["user"], ready["password"])) as c:
                assert c.describe("Streaming/Channels/102").status == 200
            assert p.wait(timeout=40) == 0
        finally:
            if p.poll() is None:
                p.kill()
                p.wait(10)
    assert json.loads(out.read_text().splitlines()[-1])["event"] == "stopped"
    assert not (tmp_path / "run" / "mediamtx.json").exists()
    assert proc_gone(child), f"the CLI's MediaMTX {child[0]} survived its parent"
    assert _paths.MEDIAMTX_EXE.is_file()
