"""Run the whole Technobren AI Vision application locally (development profile, loopback only).

  python scripts/py/devstack.py up [--no-ai] [--no-web] [--mock]   start PostgreSQL, API, internal API, media agent,
                                                                    cloud MediaMTX, AI worker, web app (and a mock recorder)
  python scripts/py/devstack.py status                              health of every component
  python scripts/py/devstack.py down                                stop everything this script started

Ports (all 127.0.0.1): PostgreSQL 15432, API 8000, internal API 8001, Super Admin API 8010, media agent 8020, MediaMTX
RTSP 8554 / WHEP 8889 / ICE UDP 8189 / API 9997, web 3100 (open http://localhost:3100). Logs and PIDs live in .local/stack. Nothing is exposed
beyond loopback, no system setting is changed, and the RAM guard refuses to start below 300 MB available.

Process safety (MAO-6): every started component is recorded with its pid, create time, executable and command line.
'up' refuses while a recorded component is still running, while a port it needs is bound, or while another AI worker
holds the worker lock (.local/ai/worker.lock: a fixed path the worker itself cannot be pointed away from). 'up' holds
.local/stack/devstack.lock from its checks until every component is started, so two 'up' commands at the same moment
cannot both pass the checks. 'status' and 'down' act only on a process whose pid, create time (within 1 s) and
executable all match its record, so a reused pid after a reboot or crash is never touched; stale records are pruned.
Uvicorn runs with --no-proxy-headers (ACI-01): nothing in this stack is a trusted proxy, so a client-sent
X-Forwarded-For must never replace the peer address used for rate limits and audit rows.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parents[2]
STACK = ROOT / ".local" / "stack"
PIDS = STACK / "pids.json"
PY = ROOT / ".local" / ".venv" / "Scripts" / "python.exe"
MEDIAMTX = ROOT / ".tools" / "mediamtx-1.21.4" / "mediamtx.exe"
WEB = ROOT / "frontend" / "apps" / "web"
NODE = shutil.which("node") or "node"
AI_WORKER_LOCK = ROOT / ".local" / "ai" / "worker.lock"  # same file as aivision_ai.worker.LOCK_FILE (not configurable)
UP_LOCK_NAME = "devstack.lock"  # in STACK; held for the whole of 'up'
SRC = [ROOT / p for p in ("contracts/src", "backend/src", "media/agent/src", "ai-engine/src", "edge-connector/src", "simulators/src")]
for p in SRC:
    sys.path.insert(0, str(p))

ADMIN_PORT = int(os.environ.get("AIV_PLATFORM_PORT", "8010"))

CHECKS = {
    "api": "http://127.0.0.1:8000/readyz",
    "internal": "http://127.0.0.1:8001/healthz",
    "admin": f"http://127.0.0.1:{ADMIN_PORT}/healthz",
    "media-agent": "http://127.0.0.1:8020/healthz",
    "mediamtx": "http://127.0.0.1:9997/v3/paths/list",
    "web": "http://127.0.0.1:3100/login",
}
PORTS: dict[str, tuple[tuple[str, str, int], ...]] = {
    "api": (("tcp", "127.0.0.1", 8000),),
    "internal": (("tcp", "127.0.0.1", 8001),),
    "admin": (("tcp", "127.0.0.1", ADMIN_PORT),),
    "media-agent": (("tcp", "127.0.0.1", 8020),),
    "mediamtx": (("tcp", "127.0.0.1", 8554), ("tcp", "127.0.0.1", 8889), ("tcp", "127.0.0.1", 9997), ("udp", "127.0.0.1", 8189)),
    "web": (("tcp", "127.0.0.1", 3100),),
    "mock-recorder": (("tcp", "127.0.0.77", 10654), ("tcp", "127.0.0.1", 10697)),
}
# Uvicorn trusts X-Forwarded-For from 127.0.0.1 by default, and the web app (a 127.0.0.1 peer) passes a client's header
# through unchanged, so proxy headers stay off until a real proxy that overwrites them is configured on purpose (ACI-01).
UVICORN = [PY, "-m", "uvicorn", "--factory", "--host", "127.0.0.1", "--no-proxy-headers", "--log-level", "warning"]
CREATE_TIME_TOLERANCE_S = 1.0
EXIT_REFUSED = 3


def env() -> dict:
    e = dict(os.environ)
    e.update({"PYTHONPATH": os.pathsep.join(str(p) for p in SRC), "AIV_ENV": "dev", "AIV_PUBLIC_APP_ORIGIN": "http://localhost:3100",
              "AIV_INTERNAL_URL": "http://127.0.0.1:8001", "AIV_MEDIAMTX_API": "http://127.0.0.1:9997",
              # the Super Admin console is served from the same web origin at /admin, so its CSRF origin is the web origin too
              "AIV_ADMIN_ORIGIN": "http://localhost:3100", "AIV_ADMIN_API_ORIGIN": "http://127.0.0.1:8010",
              "AIV_API_ORIGIN": "http://127.0.0.1:8000", "AIV_MEDIA_ORIGIN": "http://127.0.0.1:8889", "NEXT_TELEMETRY_DISABLED": "1"})
    return e


# ---------------------------------------------------------------- process records

def load_records() -> dict:
    """pids.json as {component: record}. A record from an older version (a bare pid) or a damaged file is kept as is;
    owned() never treats such a record as ours, so it is only pruned, never acted on."""
    try:
        data = json.loads(PIDS.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        print(f"warning: {PIDS} is unreadable; ignoring it (no process is touched)")
        return {}
    return data if isinstance(data, dict) else {}


def save_records(records: dict) -> None:
    if records:
        STACK.mkdir(parents=True, exist_ok=True)
        PIDS.write_text(json.dumps(records, indent=2), encoding="utf-8")
    else:
        PIDS.unlink(missing_ok=True)


def identity(pid: int) -> dict | None:
    """pid, create time, executable and command line of a running process, or None when it is gone or unreadable."""
    try:
        p = psutil.Process(pid)
        with p.oneshot():
            return {"pid": pid, "create_time": p.create_time(), "exe": p.exe(), "cmdline": p.cmdline()}
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        return None


def _same_path(a: str, b: str) -> bool:
    return os.path.normcase(os.path.normpath(a)) == os.path.normcase(os.path.normpath(b))


def owned(rec) -> psutil.Process | None:
    """The live process a record describes, or None. pid, create time (within 1 s) and executable must all match;
    a vanished, reused, unreadable (AccessDenied) or zombie process is not ours."""
    if not isinstance(rec, dict):
        return None
    try:
        p = psutil.Process(int(rec["pid"]))
        if abs(p.create_time() - float(rec["create_time"])) > CREATE_TIME_TOLERANCE_S:
            return None
        if not rec.get("exe") or not _same_path(p.exe(), rec["exe"]):
            return None
        if p.status() == psutil.STATUS_ZOMBIE:
            return None
        return p
    except (psutil.NoSuchProcess, psutil.AccessDenied, KeyError, TypeError, ValueError):
        return None


def _rec_pid(rec) -> str:
    pid = rec.get("pid") if isinstance(rec, dict) else rec
    return str(pid) if isinstance(pid, int) else "?"


def start(name: str, args: list, *, cwd: Path | None = None) -> dict:
    STACK.mkdir(parents=True, exist_ok=True)
    flags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    with open(STACK / f"{name}.log", "ab") as out:  # the child keeps its own handle
        p = subprocess.Popen([str(a) for a in args], stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
                             cwd=str(cwd) if cwd else None, env=env(), creationflags=flags)
    rec = identity(p.pid) or {"pid": p.pid, "create_time": None, "exe": None, "cmdline": [str(a) for a in args]}
    records = load_records()
    records[name] = rec
    save_records(records)
    return rec


# ---------------------------------------------------------------- preflight

def port_in_use(proto: str, host: str, port: int) -> str | None:
    """None when (proto, host, port) is free, otherwise a short description of who holds it."""
    kind = "tcp" if proto == "tcp" else "udp"
    try:
        for c in psutil.net_connections(kind=kind):
            if not c.laddr or c.laddr.port != port or c.laddr.ip not in (host, "0.0.0.0", "::"):
                continue
            if kind == "tcp" and c.status != psutil.CONN_LISTEN:
                continue
            return f"pid {c.pid}" if c.pid else "another process"
    except (psutil.AccessDenied, OSError):
        pass  # fall back to the bind test alone
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM if kind == "tcp" else socket.SOCK_DGRAM)
    try:
        s.bind((host, port))
    except OSError:
        return "another process"
    finally:
        s.close()
    return None


def _try_lock(f) -> bool:
    """Take an exclusive, non-blocking OS lock on the first byte of an open file; False when another holder has it."""
    try:
        if os.name == "nt":
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return False
    return True


def _unlock(f) -> None:
    if os.name == "nt":
        import msvcrt
        f.seek(0)
        msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
    else:
        import fcntl
        fcntl.flock(f.fileno(), fcntl.LOCK_UN)


def ai_worker_lock_held(path: Path | None = None) -> bool:
    """True when a running AI worker holds its single-instance lock (aivision_ai.worker.acquire_single_instance)."""
    path = path or AI_WORKER_LOCK
    if not path.exists():
        return False
    try:
        f = open(path, "a+b")
    except OSError:
        return False
    try:
        if not _try_lock(f):
            return True
        _unlock(f)
        return False
    finally:
        f.close()


def acquire_up_lock():
    """The open lock file while this process is the only 'up' in progress, else None. The OS drops the lock if the
    process dies, so a crashed 'up' never leaves it stale."""
    STACK.mkdir(parents=True, exist_ok=True)
    f = open(STACK / UP_LOCK_NAME, "a+b")
    if _try_lock(f):
        return f
    f.close()
    return None


def preflight(names: list[str]) -> list[str]:
    """Reasons not to start: recorded components still running, needed ports bound, a running AI worker. Read-only:
    pids.json is left as it is (stale records are dropped by 'up' only once it really starts)."""
    records = load_records()
    problems = [f"{n} is still running (pid {p.pid})" for n, rec in records.items() if (p := owned(rec)) is not None]
    if problems:
        return [p + "; run 'python scripts/py/devstack.py down' first" for p in problems]
    for name in names:
        for proto, host, port in PORTS.get(name, ()):
            holder = port_in_use(proto, host, port)
            if holder:
                problems.append(f"{name} needs {proto.upper()} {host}:{port}, which is already in use by {holder}")
    if "ai-worker" in names and ai_worker_lock_held():
        problems.append(f"ai-worker: another AI worker is already running (it holds {AI_WORKER_LOCK})")
    return problems


# ---------------------------------------------------------------- commands

def plan(a) -> tuple[list[tuple[str, list, Path | None]], list[str]]:
    """The components 'up' starts, as (name, argv, cwd), plus notes about components that are skipped."""
    items: list[tuple[str, list, Path | None]] = [
        ("api", UVICORN + ["--port", "8000", "aivision_backend.api.app:create_app"], None),
        ("internal", UVICORN + ["--port", "8001", "aivision_backend.internal.app:create_app"], None),
        ("admin", UVICORN + ["--port", str(ADMIN_PORT), "aivision_backend.admin.app:create_app"], None),
        ("media-agent", UVICORN + ["--port", "8020", "aivision_media_agent.app:create_app"], None),
        ("mediamtx", [MEDIAMTX, STACK / "cloud-mediamtx.yml"], STACK),
    ]
    notes: list[str] = []
    if not a.no_ai:
        items.append(("ai-worker", [PY, "-m", "aivision_ai.worker", "--fps", "3", "--stats-file", STACK / "ai-stats.json"], None))
    if not a.no_web:
        if not (WEB / ".next" / "BUILD_ID").exists():
            notes.append("web: no production build yet; run 'node_modules\\.bin\\next build' in frontend/apps/web (under the heavy lock) first")
        else:
            items.append(("web", [NODE, WEB / "node_modules" / "next" / "dist" / "bin" / "next", "start", "-H", "127.0.0.1", "-p", "3100"], WEB))
    if a.mock:
        try:
            from aivision_sim import mock_recorder  # noqa: F401
            items.append(("mock-recorder", [PY, "-m", "aivision_sim.mock_recorder"], None))
        except ImportError:
            notes.append("mock recorder: aivision_sim.mock_recorder is not available yet")
    return items, notes


def healthy(url: str, timeout: float = 2.0) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return r.status < 500
    except Exception:
        return False


def wait(name: str, rec: dict, seconds: float = 40) -> str:
    """'ready' only when the health URL answers AND the process this script started is still the one running: a
    component that exited (for example on a port clash) is never reported ready because something else answers."""
    t0 = time.time()
    while time.time() - t0 < seconds:
        if owned(rec) is None:
            return f"EXITED (see .local/stack/{name}.log)"
        if healthy(CHECKS[name]):
            return "ready" if owned(rec) is not None else f"EXITED (see .local/stack/{name}.log)"
        time.sleep(0.5)
    return f"NOT READY (see .local/stack/{name}.log)"


def up(a) -> int:
    lock = acquire_up_lock()
    if lock is None:
        print(f"refusing to start: another 'devstack up' is running right now (it holds {STACK / UP_LOCK_NAME})")
        return EXIT_REFUSED
    try:  # held from the checks until every component is started: no window between preflight() and start()
        return _up(a)
    finally:
        lock.close()


def _up(a) -> int:
    items, notes = plan(a)
    problems = preflight([n for n, _, _ in items])
    if problems:
        print("refusing to start:")
        for p in problems:
            print(f"  - {p}")
        return EXIT_REFUSED
    avail = psutil.virtual_memory().available / 1e6
    if avail < 300:
        print(f"refusing to start: only {avail:.0f} MB RAM available (guard: 300 MB)")
        return 76
    if avail < 700:
        print(f"warning: {avail:.0f} MB RAM available; close the browser or other heavy apps for a smooth run")
    from aivision_backend.db import devdb
    from aivision_backend.db.migrate import migrate
    import asyncio

    devdb.init()
    print("database: migrations applied", asyncio.run(migrate(devdb.dsn("app_migrator"))) or "(up to date)")
    # Create the dev Super Admin once (idempotent; prints only the email, writes creds to .local/secrets/admin.json).
    gen = subprocess.run([str(PY), str(ROOT / "scripts" / "py" / "gen_admin.py")], env=env(), capture_output=True, text=True)
    print("admin:", (gen.stdout or gen.stderr).strip() or f"gen_admin exited {gen.returncode}")
    from aivision_media_agent.mediamtx import NodeConfig, cloud_config, write_config

    write_config(STACK / "cloud-mediamtx.yml", cloud_config(NodeConfig(allow_origins=("http://localhost:3100", "http://127.0.0.1:8889")),
                                                            STACK / "mediamtx.log"))
    for note in notes:
        print(note)
    stale = load_records()  # preflight found none of them running: their pids are gone or belong to other programs
    if stale:
        print(f"dropped {len(stale)} stale process record(s); no process was touched")
        save_records({})
    started = {name: start(name, args, cwd=cwd) for name, args, cwd in items}
    for name, rec in started.items():
        if name in CHECKS:
            print(f"{name:12s} {wait(name, rec)}")
    time.sleep(1)
    for name, rec in started.items():
        if name not in CHECKS:
            print(f"{name:12s} {'running' if owned(rec) is not None else 'EXITED (see .local/stack/' + name + '.log)'}")
    print("open http://localhost:3100  (stop with: python scripts/py/devstack.py down)")
    return 0


def status(_a=None) -> int:
    records = load_records()
    keep = {}
    for name, rec in records.items():
        p = owned(rec)
        if p is None:
            print(f"{name:14s} pid {_rec_pid(rec):<7s} stopped (stale record removed)")
            continue
        keep[name] = rec
        url = CHECKS.get(name)
        health = ("healthy" if healthy(url) else "unhealthy") if url else "running"
        print(f"{name:14s} pid {p.pid:<7d} {health}")
    if keep != records:
        save_records(keep)
    stats = STACK / "ai-stats.json"
    if stats.exists() and "ai-worker" in keep:
        s = json.loads(stats.read_text(encoding="utf-8"))
        print(f"ai-worker      cameras {len(s.get('cameras', {}))}, inferences {s.get('inferences')}, events {s.get('events_posted')}")
    return 0


def stop_process(p: psutil.Process, timeout: float = 10) -> str:
    """Terminate a verified process and its children; kill whatever is left after timeout."""
    try:
        procs = p.children(recursive=True) + [p]
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        procs = [p]
    for q in procs:
        try:
            q.terminate()
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
    _, alive = psutil.wait_procs(procs, timeout=timeout)
    if not alive:
        return "stopped"
    for q in alive:
        try:
            q.kill()
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
    _, alive = psutil.wait_procs(alive, timeout=5)
    return "killed" if not alive else "could not be stopped"


def down(_a=None) -> int:
    keep = {}
    for name, rec in load_records().items():
        p = owned(rec)
        if p is None:
            print(f"{name}: not running (stale record for pid {_rec_pid(rec)} removed; that pid was not touched)")
            continue
        result = stop_process(p)
        print(f"{result} {name}")
        if result == "could not be stopped":
            keep[name] = rec
    save_records(keep)
    return 1 if keep else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    u = sub.add_parser("up")
    u.add_argument("--no-ai", action="store_true")
    u.add_argument("--no-web", action="store_true")
    u.add_argument("--mock", action="store_true")
    sub.add_parser("status")
    sub.add_parser("down")
    a = ap.parse_args()
    return {"up": up, "status": status, "down": down}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
