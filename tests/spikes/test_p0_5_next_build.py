"""Spike P0-5: peak RAM of `next build` (Next 16.4.6, TypeScript 7.0.2, Tailwind 4.3.5, Biome 2.6.9) on this PC.

Measures the whole process tree (private bytes, sampled every 0.5 s with psutil) for:
  1. next build at defaults
  2. next build with experimental.cpus=2 and TURBO_TASKS_AVAILABLE_PARALLELISM=2
plus the standalone TypeScript 7 type-check (tsc --noEmit) and Biome check.
Run (browser closed): scripts\\aiv.ps1 heavy -Label P0-5 -- .local\\.venv\\Scripts\\python.exe -m pytest tests\\spikes\\test_p0_5_next_build.py -q -s
Writes docs\\evidence\\spikes\\P0-5.json and copies the spike app sources to docs\\evidence\\spikes\\P0-5\\.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import time
from pathlib import Path

import psutil
import pytest

from evidence import ROOT, Evidence

WEB = ROOT / ".local" / "spikes" / "web"
LOGS = ROOT / ".local" / "spikes" / "P0-5"
NODE = shutil.which("node") or "node"
EV = Evidence("P0-5", "How much RAM does a production Next.js build (TS 7, Tailwind 4, Biome) need on this 7.97 GB PC, and does TypeScript 7 work inside next build?",
              simulated=["web app: a 4-route spike app stands in for the product web app"])
RESULTS: dict = {}


def measure(name: str, args: list[str], extra_env: dict | None = None, timeout: int = 900) -> dict:
    LOGS.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env.update(extra_env or {})
    env["NEXT_TELEMETRY_DISABLED"] = "1"
    out = open(LOGS / f"{name}.log", "w", encoding="utf-8")
    t0 = time.time()
    p = subprocess.Popen(args, cwd=WEB, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, env=env)
    peak = 0
    peak_procs = 0
    min_avail = psutil.virtual_memory().available
    try:
        while p.poll() is None:
            if time.time() - t0 > timeout:
                p.kill()
                break
            try:
                root = psutil.Process(p.pid)
                procs = [root] + root.children(recursive=True)
                total = 0
                for pr in procs:
                    try:
                        total += pr.memory_info().private
                    except psutil.Error:
                        pass
                peak = max(peak, total)
                peak_procs = max(peak_procs, len(procs))
            except psutil.Error:
                pass
            min_avail = min(min_avail, psutil.virtual_memory().available)
            time.sleep(0.5)
    finally:
        if p.poll() is None:
            p.kill()
        out.close()
    r = {"exit": p.returncode, "seconds": round(time.time() - t0, 1), "peak_tree_private_mb": round(peak / 1e6), "peak_processes": peak_procs,
         "min_available_mb": round(min_avail / 1e6), "units": "MB = 10^6 bytes", "log": str((LOGS / f"{name}.log").relative_to(ROOT))}
    RESULTS[name] = r
    return r


@pytest.fixture(scope="session", autouse=True)
def evidence():
    EV.doc["env"]["node"] = subprocess.run([NODE, "--version"], capture_output=True, text=True).stdout.strip()
    EV.doc["env"]["next"] = "16.4.6"
    EV.doc["env"]["typescript"] = "7.0.2"
    yield
    EV.doc["measurements"] = RESULTS
    EV.doc["notes"] = ("Process-tree private bytes sampled every 0.5 s with psutil; the heavy-lock run record adds a 2 s system sample. "
                       "Numbers are for this PC only. The app is a 4-route spike, so a real app will need more.")
    dest = ROOT / "docs" / "evidence" / "spikes" / "P0-5"
    dest.mkdir(parents=True, exist_ok=True)
    for f in ("package.json", "pnpm-workspace.yaml", "next.config.mjs", "tsconfig.json", "postcss.config.mjs", "biome.json"):
        if (WEB / f).exists():
            shutil.copy2(WEB / f, dest / f)
    if (WEB / "app").exists():
        shutil.copytree(WEB / "app", dest / "app", dirs_exist_ok=True)
    print("evidence ->", EV.write("PASS-LOCAL", "next build measured on this PC; see measurements for default vs capped workers and the TS 7 result."))


def _clean():
    shutil.rmtree(WEB / ".next", ignore_errors=True)


def test_biome_check():
    biome = WEB / "node_modules" / ".bin" / "biome.cmd"
    r = measure("biome-check", ["cmd.exe", "/c", str(biome), "check", "app"])
    log = (LOGS / "biome-check.log").read_text(encoding="utf-8", errors="ignore")
    EV.proof("Biome 2.6.9 check runs", r["exit"] in (0, 1), f"exit {r['exit']} (1 = findings), peak {r['peak_tree_private_mb']} MB; {log.strip()[-300:]}")


def test_next_build_default():
    _clean()
    r = measure("next-build-default", [NODE, str(WEB / "node_modules" / "next" / "dist" / "bin" / "next"), "build"])
    log = (LOGS / "next-build-default.log").read_text(encoding="utf-8", errors="ignore")
    EV.doc["measurements"]["typescript_step_in_log"] = "Running TypeScript" in log or "Linting and checking validity of types" in log
    EV.proof("next build (default workers) succeeds", r["exit"] == 0, f"exit {r['exit']}, {r['seconds']} s, peak tree {r['peak_tree_private_mb']} MB, {r['peak_processes']} processes, min available {r['min_available_mb']} MB; tail: {log.strip()[-400:]}")


def test_next_build_capped():
    _clean()
    r = measure("next-build-capped", [NODE, str(WEB / "node_modules" / "next" / "dist" / "bin" / "next"), "build"],
                {"AIV_NEXT_CPUS": "2", "TURBO_TASKS_AVAILABLE_PARALLELISM": "2"})
    log = (LOGS / "next-build-capped.log").read_text(encoding="utf-8", errors="ignore")
    EV.proof("next build (workers capped at 2) succeeds", r["exit"] == 0, f"exit {r['exit']}, {r['seconds']} s, peak tree {r['peak_tree_private_mb']} MB, min available {r['min_available_mb']} MB; tail: {log.strip()[-300:]}")


def test_typescript7_typecheck_after_build():
    """Runs after next build, which generates next-env.d.ts (CSS and route type declarations)."""
    tsc = WEB / "node_modules" / ".bin" / "tsc.cmd"
    r = measure("tsc-noemit", ["cmd.exe", "/c", str(tsc), "--noEmit", "-p", "tsconfig.json"])
    log = (LOGS / "tsc-noemit.log").read_text(encoding="utf-8", errors="ignore")
    EV.proof("TypeScript 7.0.2 standalone type-check (tsc --noEmit) passes after next build generated next-env.d.ts", r["exit"] == 0, f"exit {r['exit']}, {r['seconds']} s, peak {r['peak_tree_private_mb']} MB; {log.strip()[-300:]}")
