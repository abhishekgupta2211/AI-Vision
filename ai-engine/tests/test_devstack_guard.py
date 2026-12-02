"""scripts/py/devstack.py safety (MAO-6, ACI-01 launcher part), tested without starting the real stack: STACK and PIDS
point at a temp directory, the RAM guard is forced to refuse and start() is replaced, so even a regression can never
touch the database or launch real components.

(Lives here because devstack.py has no test folder of its own; it guards the duplicate AI worker case.)
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import socket
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

import psutil
import pytest

ROOT = Path(__file__).resolve().parents[2]
DEVSTACK = ROOT / "scripts" / "py" / "devstack.py"
SLEEPER = [sys.executable, "-c", "import time; time.sleep(120)"]


def _load():
    spec = importlib.util.spec_from_file_location("devstack_under_test", DEVSTACK)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture
def ds(tmp_path, monkeypatch):
    mod = _load()
    monkeypatch.setattr(mod, "STACK", tmp_path / "stack")
    monkeypatch.setattr(mod, "PIDS", tmp_path / "stack" / "pids.json")
    monkeypatch.setattr(mod, "AI_WORKER_LOCK", tmp_path / "ai" / "worker.lock", raising=False)
    # safety net: if a check ever lets 'up' through, it stops at the RAM guard (old order) or at start() (new order)
    monkeypatch.setattr(mod.psutil, "virtual_memory", lambda: SimpleNamespace(available=1e6))
    procs: list[psutil.Process] = []  # psutil checks create_time before kill(), so cleanup never hits a reused pid

    def track(rec) -> None:  # a pid or a start() record
        try:
            procs.append(psutil.Process(rec["pid"] if isinstance(rec, dict) else rec))
        except psutil.NoSuchProcess:
            pass
    yield SimpleNamespace(mod=mod, track=track, tmp=tmp_path)
    for p in procs:
        try:
            tree = [*p.children(recursive=True), p]
        except psutil.NoSuchProcess:
            continue
        for q in tree:
            try:
                q.kill()
            except psutil.NoSuchProcess:
                pass


def _args(**kw):
    return argparse.Namespace(**{"no_ai": True, "no_web": True, "mock": False, **kw})


def _unrelated(ds) -> subprocess.Popen:
    p = subprocess.Popen(SLEEPER, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    ds.track(p.pid)
    return p


def _write(ds, records: dict) -> None:
    ds.mod.PIDS.parent.mkdir(parents=True, exist_ok=True)
    ds.mod.PIDS.write_text(json.dumps(records), encoding="utf-8")


# ---------------------------------------------------------------- ACI-01

def test_every_uvicorn_command_disables_proxy_headers(ds):
    items, _ = ds.mod.plan(_args(no_ai=False))
    uv = [args for _, args, _ in items if "uvicorn" in [str(a) for a in args]]
    assert len(uv) == 3  # api, internal, media agent
    for args in uv:
        assert "--no-proxy-headers" in [str(a) for a in args]
        assert "--host" in args and args[args.index("--host") + 1] == "127.0.0.1"
    assert "--no-proxy-headers" in ds.mod.UVICORN


# ---------------------------------------------------------------- MAO-6: records, down, status

def test_start_records_identity_and_down_stops_only_that_tree(ds):
    rec = ds.mod.start("sleeper", SLEEPER)
    ds.track(rec)
    assert set(rec) >= {"pid", "create_time", "exe", "cmdline"}
    assert rec["create_time"] == pytest.approx(psutil.Process(rec["pid"]).create_time(), abs=0.01)
    assert json.loads(ds.mod.PIDS.read_text(encoding="utf-8"))["sleeper"]["pid"] == rec["pid"]
    assert ds.mod.owned(rec) is not None
    assert ds.mod.down() == 0
    assert ds.mod.owned(rec) is None and not ds.mod.PIDS.exists()


def test_down_never_touches_a_reused_or_unverifiable_pid(ds, capsys):
    victim = _unrelated(ds)
    real = psutil.Process(victim.pid)
    _write(ds, {
        "api": victim.pid,                                                                    # old format: bare pid
        "internal": {"pid": victim.pid, "create_time": real.create_time() - 3600, "exe": real.exe(), "cmdline": []},  # pid reused
        "media-agent": {"pid": victim.pid, "create_time": real.create_time(), "exe": "C:/elsewhere/other.exe", "cmdline": []},
        "mediamtx": {"pid": victim.pid},                                                      # damaged record
    })
    assert ds.mod.down() == 0
    time.sleep(0.5)
    assert victim.poll() is None, "down() killed a process it never started"
    assert not ds.mod.PIDS.exists()  # stale records are pruned
    assert capsys.readouterr().out.count("was not touched") == 4


def test_access_denied_is_not_ours(ds, monkeypatch):
    victim = _unrelated(ds)
    rec = ds.mod.identity(victim.pid)
    assert ds.mod.owned(rec) is not None

    def denied(pid):
        raise psutil.AccessDenied(pid)
    with monkeypatch.context() as m:  # psutil is the shared module: undo before the fixture's cleanup runs
        m.setattr(ds.mod.psutil, "Process", denied)
        assert ds.mod.owned(rec) is None
        _write(ds, {"api": rec})
        assert ds.mod.down() == 0
    assert victim.poll() is None


def test_status_prunes_stale_records(ds, capsys):
    victim = _unrelated(ds)
    real = psutil.Process(victim.pid)
    live = ds.mod.start("sleeper", SLEEPER)
    ds.track(live)
    _write(ds, {"sleeper": live, "api": {"pid": victim.pid, "create_time": real.create_time() + 50, "exe": real.exe()}})
    assert ds.mod.status() == 0
    out = capsys.readouterr().out
    assert "stale record removed" in out and "running" in out
    assert set(json.loads(ds.mod.PIDS.read_text(encoding="utf-8"))) == {"sleeper"}
    assert victim.poll() is None


# ---------------------------------------------------------------- MAO-6: up refuses

def _no_start(*a, **k):
    raise AssertionError("up() must not start anything here")


def test_up_refuses_while_a_recorded_component_still_runs(ds, monkeypatch, capsys):
    rec = ds.mod.start("api", SLEEPER)
    ds.track(rec)
    monkeypatch.setattr(ds.mod, "start", _no_start)
    assert ds.mod.up(_args()) == ds.mod.EXIT_REFUSED
    assert f"api is still running (pid {rec['pid']})" in capsys.readouterr().out
    assert json.loads(ds.mod.PIDS.read_text(encoding="utf-8"))["api"] == rec  # the record of the running stack is kept


def test_up_refuses_when_a_needed_port_is_bound(ds, monkeypatch, capsys):
    tcp = socket.create_server(("127.0.0.1", 0))
    udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    udp.bind(("127.0.0.1", 0))
    try:
        tport, uport = tcp.getsockname()[1], udp.getsockname()[1]
        monkeypatch.setattr(ds.mod, "PORTS", {"api": (("tcp", "127.0.0.1", tport),), "mediamtx": (("udp", "127.0.0.1", uport),)})
        monkeypatch.setattr(ds.mod, "start", _no_start)
        _write(ds, {"api": 4242424})  # stale old-format record: not trusted, so it does not hide the port check
        assert ds.mod.up(_args()) == ds.mod.EXIT_REFUSED
        out = capsys.readouterr().out
        assert f"api needs TCP 127.0.0.1:{tport}" in out and f"mediamtx needs UDP 127.0.0.1:{uport}" in out
        assert "is still running" not in out
        assert json.loads(ds.mod.PIDS.read_text(encoding="utf-8")) == {"api": 4242424}  # a refused 'up' changes nothing
    finally:
        tcp.close()
        udp.close()
    assert ds.mod.port_in_use("tcp", "127.0.0.1", tport) is None


def test_up_drops_stale_records_and_records_what_it_starts(ds, monkeypatch, capsys):
    """Happy path with every external effect stubbed: no database, no MediaMTX config, one harmless component."""
    from aivision_backend.db import devdb, migrate as migrate_mod
    from aivision_media_agent import mediamtx

    async def no_migrate(*a, **k):
        return []
    monkeypatch.setattr(ds.mod.psutil, "virtual_memory", lambda: SimpleNamespace(available=4e9))
    monkeypatch.setattr(devdb, "init", lambda: None)
    monkeypatch.setattr(devdb, "dsn", lambda *a, **k: "postgresql://stub")
    monkeypatch.setattr(migrate_mod, "migrate", no_migrate)
    monkeypatch.setattr(mediamtx, "write_config", lambda path, cfg: path)
    monkeypatch.setattr(ds.mod, "plan", lambda a: ([("helper", SLEEPER, None)], []))
    monkeypatch.setattr(ds.mod, "PORTS", {})
    _write(ds, {"api": 4242424, "web": {"pid": 4242425, "create_time": 1.0, "exe": "x"}})
    assert ds.mod.up(_args()) == 0
    records = json.loads(ds.mod.PIDS.read_text(encoding="utf-8"))
    ds.track(records["helper"])
    assert set(records) == {"helper"} and ds.mod.owned(records["helper"]) is not None
    out = capsys.readouterr().out
    assert "dropped 2 stale process record(s)" in out and "helper       running" in out
    assert ds.mod.up(_args()) == ds.mod.EXIT_REFUSED  # a second 'up' refuses instead of orphaning the first
    assert "helper is still running" in capsys.readouterr().out
    assert ds.mod.down() == 0 and ds.mod.owned(records["helper"]) is None


def test_up_refuses_while_another_ai_worker_holds_the_lock(ds, monkeypatch, capsys):
    from aivision_ai import worker as wk
    assert _load().AI_WORKER_LOCK == wk.LOCK_FILE  # devstack checks the worker's own lock file
    monkeypatch.setattr(ds.mod, "PORTS", {})
    monkeypatch.setattr(ds.mod, "start", _no_start)
    lock = wk.acquire_single_instance(ds.mod.AI_WORKER_LOCK)
    try:
        assert ds.mod.ai_worker_lock_held()
        assert ds.mod.up(_args(no_ai=False)) == ds.mod.EXIT_REFUSED
        assert "another AI worker is already running" in capsys.readouterr().out
    finally:
        lock.close()
    assert not ds.mod.ai_worker_lock_held()


def test_wait_never_reports_ready_for_a_component_that_exited(ds, monkeypatch):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            self.send_response(200)
            self.end_headers()

    other = ThreadingHTTPServer(("127.0.0.1", 0), H)  # "the old stack" still answers the health URL
    threading.Thread(target=other.serve_forever, daemon=True).start()
    try:
        monkeypatch.setitem(ds.mod.CHECKS, "api", f"http://127.0.0.1:{other.server_address[1]}/readyz")
        rec = ds.mod.start("api", [sys.executable, "-c", "raise SystemExit(1)"])  # e.g. failed to bind its port
        deadline = time.time() + 20
        while time.time() < deadline and psutil.pid_exists(rec["pid"]) and ds.mod.owned(rec) is not None:
            time.sleep(0.2)
        assert ds.mod.wait("api", rec, seconds=5).startswith("EXITED")
        live = ds.mod.start("api2", SLEEPER)
        ds.track(live)
        monkeypatch.setitem(ds.mod.CHECKS, "api2", ds.mod.CHECKS["api"])
        assert ds.mod.wait("api2", live, seconds=5) == "ready"
    finally:
        other.shutdown()
        other.server_close()
