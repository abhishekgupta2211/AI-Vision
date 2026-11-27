"""Run the whole Technobren AI Vision application locally (development profile, loopback only).

  python scripts/py/devstack.py up [--no-ai] [--no-web] [--mock]   start PostgreSQL, API, internal API, media agent,
                                                                    cloud MediaMTX, AI worker, web app (and a mock recorder)
  python scripts/py/devstack.py status                              health of every component
  python scripts/py/devstack.py down                                stop everything this script started

Ports (all 127.0.0.1): PostgreSQL 15432, API 8000, internal API 8001, media agent 8020, MediaMTX RTSP 8554 / WHEP 8889 /
ICE UDP 8189 / API 9997, web 3100 (open http://localhost:3100). Logs and PIDs live in .local/stack. Nothing is exposed
beyond loopback, no system setting is changed, and the RAM guard refuses to start below 300 MB available.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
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
SRC = [ROOT / p for p in ("contracts/src", "backend/src", "media/agent/src", "ai-engine/src", "edge-connector/src", "simulators/src")]
for p in SRC:
    sys.path.insert(0, str(p))

CHECKS = {
    "api": "http://127.0.0.1:8000/readyz",
    "internal": "http://127.0.0.1:8001/healthz",
    "media-agent": "http://127.0.0.1:8020/healthz",
    "mediamtx": "http://127.0.0.1:9997/v3/paths/list",
    "web": "http://127.0.0.1:3100/login",
}


def env() -> dict:
    e = dict(os.environ)
    e.update({"PYTHONPATH": os.pathsep.join(str(p) for p in SRC), "AIV_ENV": "dev", "AIV_PUBLIC_APP_ORIGIN": "http://localhost:3100",
              "AIV_INTERNAL_URL": "http://127.0.0.1:8001", "AIV_MEDIAMTX_API": "http://127.0.0.1:9997",
              "AIV_API_ORIGIN": "http://127.0.0.1:8000", "AIV_MEDIA_ORIGIN": "http://127.0.0.1:8889", "NEXT_TELEMETRY_DISABLED": "1"})
    return e


def load_pids() -> dict:
    return json.loads(PIDS.read_text(encoding="utf-8")) if PIDS.exists() else {}


def start(name: str, args: list, *, cwd: Path | None = None) -> int:
    STACK.mkdir(parents=True, exist_ok=True)
    out = open(STACK / f"{name}.log", "ab")
    flags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    p = subprocess.Popen([str(a) for a in args], stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, cwd=str(cwd) if cwd else None,
                         env=env(), creationflags=flags)
    pids = load_pids()
    pids[name] = p.pid
    PIDS.write_text(json.dumps(pids, indent=2), encoding="utf-8")
    return p.pid


def healthy(url: str, timeout: float = 2.0) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return r.status < 500
    except Exception:
        return False


def wait(name: str, seconds: float = 40) -> bool:
    t0 = time.time()
    while time.time() - t0 < seconds:
        if healthy(CHECKS[name]):
            return True
        time.sleep(0.5)
    return False


def up(a) -> int:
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
    uv = [PY, "-m", "uvicorn", "--factory", "--host", "127.0.0.1", "--log-level", "warning"]
    start("api", uv + ["--port", "8000", "aivision_backend.api.app:create_app"])
    start("internal", uv + ["--port", "8001", "aivision_backend.internal.app:create_app"])
    start("media-agent", uv + ["--port", "8020", "aivision_media_agent.app:create_app"])
    from aivision_media_agent.mediamtx import NodeConfig, cloud_config, write_config

    cfg = write_config(STACK / "cloud-mediamtx.yml", cloud_config(NodeConfig(allow_origins=("http://localhost:3100", "http://127.0.0.1:8889")),
                                                                   STACK / "mediamtx.log"))
    start("mediamtx", [MEDIAMTX, cfg], cwd=STACK)
    if not a.no_ai:
        start("ai-worker", [PY, "-m", "aivision_ai.worker", "--fps", "3", "--stats-file", STACK / "ai-stats.json"])
    if not a.no_web:
        if not (WEB / ".next" / "BUILD_ID").exists():
            print("web: no production build yet; run 'node_modules\\.bin\\next build' in frontend/apps/web (under the heavy lock) first")
        else:
            start("web", [NODE, WEB / "node_modules" / "next" / "dist" / "bin" / "next", "start", "-H", "127.0.0.1", "-p", "3100"], cwd=WEB)
    if a.mock:
        try:
            from aivision_sim import mock_recorder  # noqa: F401
            start("mock-recorder", [PY, "-m", "aivision_sim.mock_recorder"])
        except ImportError:
            print("mock recorder: aivision_sim.mock_recorder is not available yet")
    for name in ("api", "internal", "media-agent", "mediamtx") + (() if a.no_web else ("web",)):
        print(f"{name:12s} {'ready' if wait(name) else 'NOT READY (see .local/stack/' + name + '.log)'}")
    print("open http://localhost:3100  (stop with: python scripts/py/devstack.py down)")
    return 0


def status(_a=None) -> int:
    pids = load_pids()
    for name, pid in pids.items():
        alive = psutil.pid_exists(pid)
        url = CHECKS.get(name)
        health = ("healthy" if healthy(url) else "unhealthy") if url and alive else ("running" if alive else "stopped")
        print(f"{name:14s} pid {pid:<7d} {health}")
    stats = STACK / "ai-stats.json"
    if stats.exists():
        s = json.loads(stats.read_text(encoding="utf-8"))
        print(f"ai-worker      cameras {len(s.get('cameras', {}))}, inferences {s.get('inferences')}, events {s.get('events_posted')}")
    return 0


def down(_a=None) -> int:
    for name, pid in load_pids().items():
        try:
            proc = psutil.Process(pid)
            for child in proc.children(recursive=True):
                child.terminate()
            proc.terminate()
            proc.wait(10)
            print(f"stopped {name}")
        except psutil.NoSuchProcess:
            pass
        except psutil.TimeoutExpired:
            proc.kill()
            print(f"killed {name}")
    PIDS.unlink(missing_ok=True)
    return 0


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
