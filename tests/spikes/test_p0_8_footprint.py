"""Spike P0-8: M1 footprint, Profile M (docs/phases/PHASE0_SPIKES.md section 3; acceptance row GOV-04, gate G0-core).

Everything of Profile M (D-012) runs together on this PC, loopback only, for a 10-minute measured window:
   1. PostgreSQL 18.7 scratch cluster .local\\spikes\\P0-8\\pg on 127.0.0.1:15432 (P0-1 settings and roles from
      infrastructure/db/bootstrap.sql; app.cameras with RLS ENABLE+FORCE, tenants A (2 rows) and B (1 row));
   2. API stand-in tests/spikes/standins/api_app.py (FastAPI + SQLAlchemy asyncio + asyncpg) under uvicorn on
      127.0.0.1:8000 as app_api; a request loop at 5 requests/s through Caddy cycles tenant A, tenant B and no tenant and
      checks every answer (A sees exactly its 2 cameras, B its 1, no tenant 0);
   3. Caddy 2.11.9 on 127.0.0.1:8443 and [::1]:8443 (admin 127.0.0.1:2019): app.localhost -> next start, api.localhost ->
      the API; certificates from Caddy's local CA under .local\\xdg-data (never trusted by Windows; clients verify
      against that root file or not at all);
   4. next start (the P0-5 app, .local\\spikes\\web) on 127.0.0.1:3100; a page request through Caddy every 5 s;
   5. mock recorder (P0-2: MediaMTX alwaysAvailableFile on 127.0.0.77:10554, Digest, API 127.0.0.1:29997);
   6. edge MediaMTX (18554/19997/19998) pulling the mock over TCP, and the FFmpeg pump (runOnAvailable: -rtsp_transport
      tcp -an -c copy -> rtsps://127.0.0.1:8322 with -tls_verify 0, as found in P0-3a). NOT the native forward;
   7. cloud MediaMTX: RTSP 8554, RTSPS 8322 (self-signed certificate from Git's OpenSSL), WHEP 127.0.0.1:8889, ICE UDP
      127.0.0.1:8189, API 9997, metrics 9998, authMethod http -> the agent stand-in (hook stub process, 127.0.0.1:8020);
   8. AI stand-in tests/spikes/standins/ai_standin.py: FFmpeg reads the cloud path over RTSP/TCP and pipes every decoded
      frame as raw BGR 416x234; the stand-in samples 3 fps from its one-slot mailbox (first frame at or after each 1/3 s
      tick) into OpenVINO YOLOX-Tiny (2 threads, f32); health on 127.0.0.1:8030. (Selecting the 3 fps with FFmpeg's fps
      filter instead held ~3 frames = ~300 ms: measurements.ai_sampling; P08_AI_SAMPLE_IN=ffmpeg selects that variant.)
   9. one headless Edge WHEP tile (Playwright channel msedge, whep_client.HARDENED_SWITCHES) playing the cloud path;
  10. pytest itself (orchestrator, reference RTSP readers, request loops, samplers).

Frame age (method): the AI stand-in records, per inferred frame, when its raw bytes left FFmpeg's pipe (t_read) and when
inference and head decode finished (t_done), plus the MD5 of the raw frame. The MD5 identifies the picture (frame number
0..299 of the 30 s synthetic clip, from a framemd5 of the clip through the same filter chain). A Python RTSP/TCP reader on
the mock recorder records when every access unit leaves the recorder (slice-NAL hash -> frame number from the clip's
Annex B stream). Frame age = t_done - emission of the same picture at the recorder (the right loop instance is chosen by
continuity). A second reader on the cloud (8554) splits it into edge+pump transport and decode+pipe. All times are
time.monotonic() (QueryPerformanceCounter, one clock for all processes; checked at start). A real camera's capture and
encode delay before the recorder is outside this measurement.

Memory: every 2 s, per component, summed private bytes (Windows PrivateUsage), working set and CPU; system available
memory (psutil), commit (GetPerformanceInfo) and CPU. The heavy lock samples system memory every 2 s too and marks the
run PARTIAL when available memory stays below 200 MB for more than 10 s (merged in afterwards with --merge-run).

Pass (GOV-04, D-012) = frame-age p95 <= 1.0 s AND available memory >= 300 MB in every sample of the 10-minute window AND
the run is not PARTIAL. Otherwise the fallback is recorded in the ADR named in the evidence (M1-SIM as 3 stages, D-012).

Run (PowerShell, browser closed): Set-Location 'D:\\AI Vision'; $env:PYTHONPATH='D:\\AI Vision\\tests\\spikes'
  & .\\scripts\\aiv.ps1 heavy -Label P0-8 -- 'D:\\AI Vision\\.local\\.venv\\Scripts\\python.exe' -m pytest
      'D:\\AI Vision\\tests\\spikes\\test_p0_8_footprint.py' -q -p no:cacheprovider -s
then: .local\\.venv\\Scripts\\python.exe tests\\spikes\\test_p0_8_footprint.py --merge-run .local\\runs\\P0-8-<utc>.json
P08_WINDOW_S / P08_SETTLE_S shorten the run for a smoke test (results then go to .local\\spikes\\P0-8 only).
Writes docs\\evidence\\spikes\\P0-8.json and docs\\evidence\\ram.json. Runtime files: .local\\spikes\\P0-8 (git-ignored).
"""
from __future__ import annotations

import base64
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

import psutil
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cloud_edge_helpers as ce  # noqa: E402
import footprint_helpers as fh  # noqa: E402
import media_helpers as mh  # noqa: E402
import whep_client as wc  # noqa: E402
from evidence import ROOT, Evidence, cap, utc  # noqa: E402

SPIKE = ROOT / ".local" / "spikes" / "P0-8"
RUN = SPIKE / "run"
TLS = SPIKE / "tls"
PG_DIR = SPIKE / "pg"
PG_DATA = PG_DIR / "data"
PG_LOG = PG_DIR / "postgres.log"
SECRETS = SPIKE / "secrets.json"
STANDINS = ROOT / "tests" / "spikes" / "standins"
AI_PY = STANDINS / "ai_standin.py"
HOOK_PY = STANDINS / "hook_stub_main.py"
EVIDENCE_JSON = ROOT / "docs" / "evidence" / "spikes" / "P0-8.json"
RAM_JSON = ROOT / "docs" / "evidence" / "ram.json"

WINDOW_S = float(os.environ.get("P08_WINDOW_S", "600") or 600)
SETTLE_S = float(os.environ.get("P08_SETTLE_S", "20") or 20)
SMOKE = abs(WINDOW_S - 600.0) > 1e-9
SAMPLE_S = 2.0
API_RATE_HZ = 5.0
PAGE_EVERY_S = 5.0
AGE_P95_MAX_S = 1.0
AVAIL_MIN_MB = 300
PARTIAL_MB, PARTIAL_S = 200, 10
AI_FPS = 3.0
AI_THREADS = 2
AI_W, AI_H = 416, 234  # 640x360 letterboxed into YOLOX 416: r = 0.65
AI_VF_ALL = f"scale={AI_W}:{AI_H}:flags=bilinear"  # the AI stand-in's FFmpeg filter chain (frame selection is not a pixel change)
AI_SAMPLE_IN = os.environ.get("P08_AI_SAMPLE_IN", "python")  # python: FFmpeg pipes every frame, 3 fps sampled in Python (default)
EXPLORATION = {
    "question": "where does the AI decoder's delay come from (cloud arrival -> raw frame read from FFmpeg's pipe, mock -> cloud MediaMTX "
                "direct, no other load; P0-8 exploration runs, not evidence)",
    "runs": [".local/runs/P0-8-explore-20261127T080926Z.json", ".local/runs/P0-8-explore2-20261127T081448Z.json"],
    "median_ms": {"FFmpeg defaults (frame threads) + fps=3 filter": 1301.0, "-fflags nobuffer -flags low_delay -threads 1 + fps=3 filter": 502.3,
                  "same + fps=3:round=down": 502.0, "same + select (~3 fps)": 402.5, "same, no fps filter (all 10 fps piped)": 201.5,
                  "same, no fps filter, -probesize 32 -analyzeduration 0": 201.8, "same, output -r 3 -fps_mode cfr": 2801.0,
                  "same, output -r 3 -fps_mode vfr": "refused by FFmpeg 9 (-r with a non-CFR fps_mode)"},
    "conclusion": ("latency moves in whole frames (100 ms at 10 fps); FFmpeg's fps filter holds ~3 frames, so the AI stand-in pipes every "
                   "decoded frame and samples 3 fps itself (first frame at or after each 1/3 s tick), as the AI annex's decode_fps / "
                   "sampled_fps / mailbox design does"),
    "full_stack_smoke_with_ffmpeg_fps_filter": {"run": ".local/runs/P0-8-smoke-20261127T080354Z.json", "window_s": 40,
                                                "frame_age_s": {"p50": 0.758, "p95": 1.176, "max": 1.866},
                                                "cloud_to_pipe_s_p50": 0.502, "note": "spec-literal variant (FFmpeg fps=3 filter before the pipe)"},
}
NOMINAL_FPS = 10
EXPECT_SIZE = (640, 360)
CAM = "cam1"
PG_PORT = 15432
DB = "aiv_p08"
TENANT_A = "018f0000-0000-7000-8000-00000000000a"
TENANT_B = "018f0000-0000-7000-8000-00000000000b"
CASES = [("tenant A", TENANT_A, {"a-cam-1", "a-cam-2"}), ("tenant B", TENANT_B, {"b-cam-1"}), ("no tenant", None, set())]
PAGES = ["/", "/cameras"]
MOCK_USER, EDGE_USER, PUMP_USER, VIEWER, AI_USER, PROBE_USER = "aivmock", "edge-node-1", "pump", "viewer", "ai-worker", "probe"
CLOUD_API = "http://" + ce.CLOUD_API
MOCK_API = "http://" + mh.MOCK_API
HOOK_URL = f"http://{ce.HOOK_ADDR[0]}:{ce.HOOK_ADDR[1]}/mediamtx/auth"
WHEP_ORIGIN = "http://127.0.0.1:8889"
WHEP_URL = f"{WHEP_ORIGIN}/{CAM}/whep"
CADDY_ROOT_CA = ROOT / ".local" / "xdg-data" / "caddy" / "pki" / "authorities" / "local" / "root.crt"
NODE = shutil.which("node") or "node"
PORTS = [PG_PORT, 8554, 8322, 8889, 8189, 9997, 9998, 18554, 19997, 19998, mh.MOCK_PORT, mh.MOCK_INNER_PORT, 29997, 8020, 8000,
         8030, 3100, 8443, 2019]
COMPONENTS = ["postgres", "api stand-in (uvicorn)", "caddy", "next start", "agent stand-in (hook stub)", "mock recorder (mediamtx)",
              "edge mediamtx", "ffmpeg pump", "cloud mediamtx", "ai stand-in (python + openvino)", "ai decoder (ffmpeg)",
              "playwright driver (node)", "msedge (1 WHEP tile)", "pytest orchestrator"]
BROWSER_LABELS = ("msedge (1 WHEP tile)",)
EXPECTED_LISTEN = {
    "postgres": ({f"127.0.0.1:{PG_PORT}"}, set()),
    "agent stand-in (hook stub)": ({"127.0.0.1:8020"}, set()),
    "mock recorder (mediamtx)": ({"127.0.0.77:10554", "127.0.0.1:29997"}, set()),
    "cloud mediamtx": ({"127.0.0.1:8554", "127.0.0.1:8322", "127.0.0.1:8889", "127.0.0.1:9997", "127.0.0.1:9998"}, {"127.0.0.1:8189"}),
    "edge mediamtx": ({"127.0.0.1:18554", "127.0.0.1:19997", "127.0.0.1:19998"}, set()),
    "api stand-in (uvicorn)": ({"127.0.0.1:8000"}, set()),
    "next start": ({"127.0.0.1:3100"}, set()),
    "caddy": ({"127.0.0.1:8443", "::1:8443", "127.0.0.1:2019"}, set()),
    "ai stand-in (python + openvino)": ({"127.0.0.1:8030"}, set()),
}

CRED: dict[str, str] = {}
STATE: dict = {}
HOST_IPS: list[str] = []
EV = Evidence("P0-8", "Does Profile M (the M1 process union: PostgreSQL, API stand-in, Caddy, next start, mock recorder, edge MediaMTX + "
                      "FFmpeg pump, cloud MediaMTX + auth-hook agent stand-in, AI stand-in at 3 fps with OpenVINO YOLOX-Tiny, one "
                      "headless Edge WHEP tile, pytest + Playwright) run together on this 7.8 GB PC for 10 minutes with frame-age "
                      "p95 <= 1.0 s and at least 300 MB of RAM available throughout (GOV-04, D-012)?",
              simulated=["mock recorder: MediaMTX 1.21.4 alwaysAvailableFile on 127.0.0.77:10554 (P0-2) stands in for a real NVR/camera",
                         "synthetic video: FFmpeg testsrc2 640x360 10 fps encoded with libopenh264 (no camera footage)",
                         "loopback network: recorder, edge, cloud, API, web and browser on one PC (127.0.0.77 / 127.0.0.1 / ::1); no LAN, WAN or NAT",
                         "API stand-in: a minimal FastAPI + SQLAlchemy/asyncpg app with one RLS-scoped endpoint stands in for the product API",
                         "agent stand-in: the Python stdlib auth-hook stub on 127.0.0.1:8020 stands in for the media agent",
                         "AI stand-in: FFmpeg pipe decode + OpenVINO YOLOX-Tiny with no tracking, rules, events or storage stands in for the AI worker",
                         "web app: the 4-route P0-5 Next.js spike app stands in for the product web app",
                         "viewer: headless Edge (Playwright) with our own WHEP page stands in for a viewer's live tile"])


# ---------------------------------------------------------------------------------------------------------------
# small helpers


def secrets_list() -> list[str]:
    out = [v for v in CRED.values() if v]
    for user, key in ((MOCK_USER, "mock"), (EDGE_USER, "edge"), (PUMP_USER, "pump"), (VIEWER, "viewer"), (AI_USER, "ai"), (PROBE_USER, "probe")):
        if CRED.get(key):
            out.append(base64.b64encode(f"{user}:{CRED[key]}".encode()).decode())
    return out


def s(obj) -> str:
    """Evidence-safe text: secrets, their Basic encodings and this PC's own LAN/IPv6 addresses removed."""
    text = obj if isinstance(obj, str) else json.dumps(obj, default=str)
    return wc.redact_host_addresses(mh.scrub(text, *secrets_list()), HOST_IPS)


def sj(obj):
    return json.loads(s(json.dumps(obj, default=str)))


def r1(x, n: int = 1):
    return None if x is None else round(x, n)


def run_env(name: str, args: list, env: dict | None = None, timeout: float = 120.0) -> tuple[int | None, str, str]:
    """A short tool run to completion with output in log files (never pipes)."""
    p = mh.Proc(name, args, RUN, env=env)
    rc = p.wait(timeout)
    p.stop()
    mh._PROCS.remove(p)
    return rc, p.out_path.read_text(encoding="utf-8", errors="replace"), p.err_path.read_text(encoding="utf-8", errors="replace")


def psql(name: str, user: str, db: str, sql: str, timeout: float = 60.0, keep: bool = True) -> tuple[int | None, str, str]:
    f = PG_DIR / f"{name}.sql"
    f.write_text(sql, encoding="utf-8")
    try:
        return run_env(name, [fh.PG_BIN / "psql.exe", "-X", "-q", "-v", "ON_ERROR_STOP=1", "-h", "127.0.0.1", "-p", str(PG_PORT), "-U", user,
                              "-d", db, "-f", f], env={"PGPASSWORD": CRED[f"pg_{user}"], "PGCONNECT_TIMEOUT": "10"}, timeout=timeout)
    finally:
        if not keep:
            f.unlink(missing_ok=True)


def pg_ctl(*args: str, timeout: float = 90.0) -> int:
    """pg_ctl with no captured pipes (pg_ctl start leaves postgres running; captured pipes would never close)."""
    p = subprocess.run([str(fh.PG_BIN / "pg_ctl.exe"), "-D", str(PG_DATA), *args], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, timeout=timeout)
    return p.returncode


def pg_pid() -> int | None:
    try:
        return int((PG_DATA / "postmaster.pid").read_text(encoding="utf-8").splitlines()[0].strip())
    except (OSError, ValueError, IndexError):
        return None


def http_json(url: str, timeout: float = 5.0) -> dict:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            return {"status": resp.status, "json": json.loads(resp.read().decode("utf-8") or "null")}
    except Exception as e:  # noqa: BLE001 - recorded
        return {"status": None, "error": f"{type(e).__name__}: {str(e)[:160]}"}


def http_status(url: str, timeout: float = 10.0) -> dict:
    t = time.monotonic()
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            body = resp.read()
            return {"status": resp.status, "bytes": len(body), "elapsed_s": round(time.monotonic() - t, 3)}
    except urllib.error.HTTPError as e:
        return {"status": e.code, "elapsed_s": round(time.monotonic() - t, 3)}
    except Exception as e:  # noqa: BLE001 - recorded
        return {"status": None, "error": f"{type(e).__name__}: {str(e)[:160]}"}


def wait_until(fn, timeout: float, step: float = 0.5):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        v = fn()
        if v:
            return v
        time.sleep(step)
    return None


def log_issue_lines(path: Path, n: int = 5) -> dict:
    lines = [re.sub(r"^\d{4}/\d\d/\d\d \d\d:\d\d:\d\d(\.\d+)? ", "", ln) for ln in ce.log_lines(path)]
    bad = [ln for ln in lines if ln.startswith(("ERR", "WAR"))]
    return {"lines": len(lines), "err_war": len(bad), "first": [s(ln)[:240] for ln in bad[:n]],
            "pump_command_exits": sum("command exited" in ln for ln in lines)}


def venv_launcher_parent() -> int | None:
    try:
        pp = psutil.Process(os.getpid()).parent()
        if pp is not None and (pp.name() or "").lower() == "python.exe":
            return pp.pid
    except psutil.Error:
        pass
    return None


def classify(pm: dict[int, tuple[int, str]]) -> dict[str, list[int]]:
    """{component: [pids]} for the running stack (see COMPONENTS)."""
    kids = fh.children_map(pm)
    out: dict[str, list[int]] = {k: [] for k in COMPONENTS}
    tracked: set[int] = set()

    def proc_pid(key: str) -> int | None:
        p = STATE.get(key)
        return p.pid if p is not None and p.alive() else None
    out["postgres"] = fh.descendants(STATE.get("pg_pid"), pm, kids)
    for label, key in (("api stand-in (uvicorn)", "api"), ("caddy", "caddy"), ("next start", "next"), ("agent stand-in (hook stub)", "hook"),
                       ("mock recorder (mediamtx)", "mock"), ("cloud mediamtx", "cloud")):
        out[label] = fh.descendants(proc_pid(key), pm, kids)
    e = fh.descendants(proc_pid("edge"), pm, kids)
    out["edge mediamtx"] = [p for p in e if pm[p][1] != "ffmpeg.exe"]
    out["ffmpeg pump"] = [p for p in e if pm[p][1] == "ffmpeg.exe"]
    a = fh.descendants(proc_pid("ai"), pm, kids)
    out["ai stand-in (python + openvino)"] = [p for p in a if pm[p][1] != "ffmpeg.exe"]
    out["ai decoder (ffmpeg)"] = [p for p in a if pm[p][1] == "ffmpeg.exe"]
    for v in out.values():
        tracked.update(v)
    me = os.getpid()
    out["pytest orchestrator"] = [me] + ([STATE["launcher"]] if STATE.get("launcher") in pm else [])
    for c in kids.get(me, []):
        if c in tracked or c not in pm:
            continue
        if pm[c][1] == "node.exe":
            out["playwright driver (node)"].append(c)
            out["msedge (1 WHEP tile)"] += [d for d in fh.descendants(c, pm, kids) if d != c]
    return out


def stack_pids() -> dict[int, str]:
    out = {}
    for label, pids in classify(fh.pid_map()).items():
        for p in pids:
            out[p] = label
    return out


def background_snapshot() -> dict:
    """Memory held outside this spike when it starts (the owner was asked to close the browser)."""
    chrome_n = chrome_priv = tot = 0
    n = 0
    for p in psutil.process_iter(["name", "memory_info"]):
        try:
            mi = p.info["memory_info"]
            if mi is None:
                continue
            n += 1
            tot += getattr(mi, "private", 0)
            if (p.info["name"] or "").lower() == "chrome.exe":
                chrome_n += 1
                chrome_priv += getattr(mi, "private", 0)
        except psutil.Error:
            pass
    vm = psutil.virtual_memory()
    return {"available_mb": round(vm.available / 1048576), "processes": n, "all_processes_private_mb": round(tot / 1048576),
            "chrome_exe_processes": chrome_n, "chrome_exe_private_mb": round(chrome_priv / 1048576), **fh.commit_info()}


# ---------------------------------------------------------------------------------------------------------------
# request loops


class RequestLoop(threading.Thread):
    """Periodic HTTPS GETs through Caddy (SNI/Host = host) on one keep-alive connection; checks each answer with check()."""

    def __init__(self, name: str, host: str, period_s: float, plan, check, ctx) -> None:
        super().__init__(daemon=True, name=name)
        self.host, self.period_s, self.plan, self.check, self.ctx = host, period_s, plan, check, ctx
        self.records: list[tuple] = []  # (t_mono, case, status, ok, latency_s, error)
        self.stop_ev = threading.Event()

    def stop(self) -> None:
        self.stop_ev.set()
        self.join(15)

    def run(self) -> None:
        conn = None
        i = 0
        nxt = time.monotonic()
        while not self.stop_ev.is_set():
            case, path, headers = self.plan(i)
            i += 1
            t0 = time.monotonic()
            status = ok = err = None
            try:
                if conn is None:
                    conn = fh.SniHttpsConnection(self.host, 8443, self.ctx, timeout=10.0)
                conn.request("GET", path, headers=headers)
                resp = conn.getresponse()
                body = resp.read()
                status = resp.status
                ok = self.check(case, status, body, resp)
                if (resp.getheader("Connection") or "").lower() == "close":
                    conn.close()
                    conn = None
            except Exception as e:  # noqa: BLE001 - counted
                err = f"{type(e).__name__}: {str(e)[:100]}"
                try:
                    if conn is not None:
                        conn.close()
                except OSError:
                    pass
                conn = None
            self.records.append((t0, case, status, ok, time.monotonic() - t0, err))
            nxt += self.period_s
            delay = nxt - time.monotonic()
            if delay < -self.period_s:
                nxt = time.monotonic()
            self.stop_ev.wait(max(0.0, delay))
        if conn is not None:
            conn.close()

    def window(self, m0: float, m1: float) -> list[tuple]:
        return [x for x in list(self.records) if m0 <= x[0] <= m1]


def api_plan(i: int):
    name, tid, _ = CASES[i % len(CASES)]
    return name, "/v1/cameras", ({"X-AIV-Tenant": tid} if tid else {})


def api_check(case: str, status: int, body: bytes, resp) -> bool:
    if status != 200:
        return False
    want = next(c[2] for c in CASES if c[0] == case)
    j = json.loads(body.decode("utf-8"))
    names = {x["name"] for x in j.get("items", [])}
    return j.get("count") == len(want) and names == want


def page_plan(i: int):
    p = PAGES[i % len(PAGES)]
    return p, p, {}


def page_check(case: str, status: int, body: bytes, resp) -> bool:
    return status == 200 and "text/html" in (resp.getheader("Content-Type") or "") and b"<html" in body[:2000].lower()


def loop_stats(recs: list[tuple], seconds: float) -> dict:
    by_case: dict[str, Counter] = {}
    for t, case, status, ok, lat, err in recs:
        c = by_case.setdefault(case, Counter())
        c["requests"] += 1
        c["ok" if ok else ("wrong_answer" if status == 200 else ("http_" + str(status) if status else "error"))] += 1
    lats = [x[4] for x in recs if x[2] is not None]
    errs = Counter(x[5].split(":")[0] for x in recs if x[5])
    return {"requests": len(recs), "rate_per_s": r1(len(recs) / seconds, 2) if seconds > 0 else None,
            "ok": sum(1 for x in recs if x[3]), "by_case": {k: dict(v) for k, v in by_case.items()},
            "errors": dict(errs), "latency_ms": fh.summary(lats, 1000.0, 1)}


# ---------------------------------------------------------------------------------------------------------------
# fixture


@pytest.fixture(scope="session", autouse=True)
def stack():
    if RUN.exists():
        shutil.rmtree(RUN)
    RUN.mkdir(parents=True)
    TLS.mkdir(parents=True, exist_ok=True)
    HOST_IPS[:] = wc.host_addresses()
    m = EV.doc["measurements"]
    m["run_mode"] = {"window_s": WINDOW_S, "settle_s": SETTLE_S, "sample_interval_s": SAMPLE_S, "smoke": SMOKE}
    m["ports_busy_before_start"] = mh.listeners_on_ports(PORTS)
    CRED.update({k: secrets.token_urlsafe(24) for k in ("mock", "edge", "pump", "viewer", "ai", "probe", "pg_aiv_admin", "pg_app_migrator", "pg_app_api")})
    SECRETS.write_text(json.dumps({k: v for k, v in CRED.items()}), encoding="utf-8")  # .local is git-ignored
    EV.doc["env"]["tools"] = {**mh.tool_versions(RUN), "openssl": ce.openssl_version(RUN), "edge_installed": wc.edge_file_version(),
                              "playwright": wc.playwright_version(), "node": subprocess.run([NODE, "--version"], capture_output=True, text=True,
                                                                                            stdin=subprocess.DEVNULL).stdout.strip(),
                              "caddy": subprocess.run([str(fh.CADDY_EXE), "version"], capture_output=True, text=True,
                                                      stdin=subprocess.DEVNULL).stdout.strip().split(" ")[0],
                              "postgres": subprocess.run([str(fh.PG_BIN / "postgres.exe"), "--version"], capture_output=True, text=True,
                                                         stdin=subprocess.DEVNULL).stdout.strip(), "next": "16.4.6"}
    EV.doc["env"]["ram_total_mb"] = round(psutil.virtual_memory().total / 1048576)
    EV.doc["env"]["logical_cpus"] = psutil.cpu_count()
    m["background_at_start"] = background_snapshot()
    STATE["launcher"] = venv_launcher_parent()
    STATE["fw_before"] = wc.firewall_rule_counts(RUN)
    sampler = fh.ComponentSampler(classify, RUN / "samples.jsonl", SAMPLE_S)
    sampler.start()
    STATE["sampler"] = sampler
    net = wc.NetSampler(stack_pids, 1.0).start()
    STATE["net"] = net
    try:
        yield
    finally:
        stop_stack()
        sampler.stop()
        net.stop()
        m.setdefault("cleanup", cleanup_report())
        write_evidence()


def stop_stack() -> dict:
    """Stop everything this spike started (idempotent); returns what had to be stopped."""
    rep: dict = {}
    for key in ("api_loop", "page_loop", "reader_mock", "reader_cloud"):
        th = STATE.pop(key, None)
        if th is not None:
            th.stop()
            STATE[f"{key}_stopped"] = th
    sess = STATE.pop("edge_session", None)
    if sess is not None:
        try:
            if STATE.get("tile") is not None:
                rep["whep_delete_status"] = wc.stop_tile(sess.page, STATE["tile"])
        except Exception as e:  # noqa: BLE001 - recorded
            rep["whep_delete_status"] = f"{type(e).__name__}: {str(e)[:120]}"
        rep["edge_close"] = sess.close()
    ai = STATE.get("ai")
    if ai is not None and ai.alive():
        (RUN / "ai.stop").write_text("stop", encoding="utf-8")
        rep["ai_exit"] = ai.wait(20)
    hook = STATE.get("hook")
    if hook is not None and hook.alive():
        (RUN / "hook.stop").write_text("stop", encoding="utf-8")
        rep["hook_exit"] = hook.wait(10)
    caddy = STATE.get("caddy")
    if caddy is not None and caddy.alive():
        rep["caddy_admin_stop"] = fh.http_post("http://127.0.0.1:2019/stop")
        rep["caddy_exit"] = caddy.wait(10)
    rep["stopped_by_terminate"] = mh.stop_all()
    if PG_DATA.exists() and pg_pid() is not None:
        rep["pg_ctl_stop_rc"] = pg_ctl("stop", "-m", "fast", "-t", "60")
    STATE.setdefault("stop_reports", []).append(rep)
    return rep


def cleanup_report() -> dict:
    time.sleep(1.0)
    root = str(ROOT).lower()
    me = {os.getpid(), STATE.get("launcher")}
    left = []
    for p in psutil.process_iter(["name", "pid", "exe"]):
        try:
            n = (p.info["name"] or "").lower()
            exe = (p.info["exe"] or "").lower()
            if p.info["pid"] in me:
                continue
            if n in ("mediamtx.exe", "ffmpeg.exe", "ffprobe.exe", "caddy.exe", "postgres.exe", "pg_ctl.exe") and root in exe:
                left.append(f"{n} pid={p.info['pid']}")
            elif n in ("node.exe", "python.exe"):
                cmd = " ".join(p.cmdline()).lower()
                if root in cmd and any(k in cmd for k in ("next", "uvicorn", "ai_standin", "hook_stub_main", "playwright")):
                    left.append(f"{n} pid={p.info['pid']}")
        except psutil.Error:
            pass
    ports = mh.listeners_on_ports(PORTS)
    edge_left = wc.edge_leftovers()
    tree_left = wc.browser_tree()
    return {"processes_left": left, "listeners_left": ports, "edge_with_playwright_profile_left": edge_left,
            "browser_tree_left": tree_left, "temp_profiles_left": sorted(p.name for p in (ROOT / ".local" / "tmp").glob(wc.PROFILE_PREFIX + "*")),
            "postmaster_pid_file_left": (PG_DATA / "postmaster.pid").exists(),
            "clean": not left and not ports and not edge_left and not tree_left and not (PG_DATA / "postmaster.pid").exists()}


# ---------------------------------------------------------------------------------------------------------------
# start-up


def start_postgres() -> dict:
    out: dict = {}
    PG_DIR.mkdir(parents=True, exist_ok=True)
    if PG_DATA.exists():
        if pg_pid() is not None:
            pg_ctl("stop", "-m", "fast", "-t", "60")
        shutil.rmtree(PG_DATA)
    pw = PG_DIR / "initdb-pw.txt"
    pw.write_text(CRED["pg_aiv_admin"], encoding="utf-8")
    t = time.monotonic()
    rc, so, se = run_env("initdb", [fh.PG_BIN / "initdb.exe", "-D", PG_DATA, "-U", "aiv_admin", "--pwfile", pw, "--auth=scram-sha-256",
                                    "--locale-provider=builtin", "--builtin-locale=C.UTF-8", "-E", "UTF8"], timeout=240)
    pw.unlink(missing_ok=True)
    out["initdb"] = {"rc": rc, "s": round(time.monotonic() - t, 1)}
    if rc != 0:
        raise RuntimeError(f"initdb failed: {se[-500:]}")
    conf = PG_DATA / "postgresql.conf"
    conf.write_text(conf.read_text(encoding="utf-8") + "\n# Phase 0 spike P0-8 settings (P0-1 values)\nlisten_addresses = '127.0.0.1'\n"
                    f"port = {PG_PORT}\nshared_buffers = '64MB'\nmax_connections = 20\nmin_wal_size = '32MB'\nmax_wal_size = '128MB'\n",
                    encoding="utf-8")
    t = time.monotonic()
    out["pg_ctl_start_rc"] = pg_ctl("-l", str(PG_LOG), "-w", "-t", "60", "start")
    out["start_s"] = round(time.monotonic() - t, 1)
    STATE["pg_pid"] = pg_pid()
    if out["pg_ctl_start_rc"] != 0 or STATE["pg_pid"] is None:
        raise RuntimeError(f"pg_ctl start failed rc={out['pg_ctl_start_rc']}: {mh.log_tail(PG_LOG, 800)}")
    rc, so, se = psql("01-createdb", "aiv_admin", "postgres", f"CREATE DATABASE {DB};\n")
    assert rc == 0, se
    boot = (ROOT / "infrastructure" / "db" / "bootstrap.sql").read_text(encoding="utf-8")
    rc, so, se = psql("02-roles", "aiv_admin", DB, boot + "\n" +
                      f"ALTER ROLE app_migrator PASSWORD '{CRED['pg_app_migrator']}';\nALTER ROLE app_api PASSWORD '{CRED['pg_app_api']}';\n"
                      f"GRANT CREATE, CONNECT ON DATABASE {DB} TO app_owner;\nREVOKE CREATE ON SCHEMA public FROM PUBLIC;\n", keep=False)
    assert rc == 0, s(se)
    schema = f"""SET ROLE app_owner;
CREATE SCHEMA app;
CREATE FUNCTION app.tenant_id() RETURNS uuid LANGUAGE sql STABLE AS $$ SELECT nullif(current_setting('app.tenant_id', true), '')::uuid $$;
CREATE TABLE app.cameras (tenant_id uuid NOT NULL, id uuid NOT NULL DEFAULT uuidv7(), name text NOT NULL, PRIMARY KEY (tenant_id, id));
ALTER TABLE app.cameras ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.cameras FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON app.cameras FOR ALL TO app_api, app_owner
    USING (tenant_id = (SELECT app.tenant_id())) WITH CHECK (tenant_id = (SELECT app.tenant_id()));
GRANT USAGE ON SCHEMA app TO app_api;
GRANT SELECT ON app.cameras TO app_api;
BEGIN;
SELECT set_config('app.tenant_id', '{TENANT_A}', true);
INSERT INTO app.cameras (tenant_id, name) VALUES ('{TENANT_A}', 'a-cam-1'), ('{TENANT_A}', 'a-cam-2');
COMMIT;
BEGIN;
SELECT set_config('app.tenant_id', '{TENANT_B}', true);
INSERT INTO app.cameras (tenant_id, name) VALUES ('{TENANT_B}', 'b-cam-1');
COMMIT;
"""
    rc, so, se = psql("03-schema", "app_migrator", DB, schema)
    assert rc == 0, se
    checks = f"""\\pset tuples_only on
\\pset format unaligned
SELECT 'no_context=' || count(*) FROM app.cameras;
BEGIN;
SELECT 'ctx=' || set_config('app.tenant_id', '{TENANT_A}', true);
SELECT 'tenant_a=' || count(*) FROM app.cameras;
COMMIT;
SELECT 'after_commit=' || count(*) FROM app.cameras;
SELECT 'force=' || relforcerowsecurity || ',enabled=' || relrowsecurity FROM pg_class WHERE oid = 'app.cameras'::regclass;
SELECT 'role=' || rolname || ',super=' || rolsuper || ',bypassrls=' || rolbypassrls FROM pg_roles WHERE rolname = current_user;
"""
    rc, so, se = psql("04-checks", "app_api", DB, checks)
    kv = dict(ln.split("=", 1) for ln in so.splitlines() if "=" in ln and not ln.startswith("ctx="))
    out["app_api_checks"] = kv
    out["psql_rc"] = rc
    return out


def start_media(m: dict) -> None:
    cert = ce.make_self_signed_cert(TLS, "cloud-rtsps", RUN)
    STATE["cert"] = cert
    allow = [{"user": EDGE_USER, "password": CRED["edge"], "actions": ["publish"], "path": CAM},
             {"user": VIEWER, "password": CRED["viewer"], "actions": ["read"], "path": CAM},
             {"user": AI_USER, "password": CRED["ai"], "actions": ["read"], "path": CAM},
             {"user": PROBE_USER, "password": CRED["probe"], "actions": ["read"], "path": CAM}]
    (SPIKE / "hook_allow.json").write_text(json.dumps(allow), encoding="utf-8")  # git-ignored .local
    t = time.monotonic()
    STATE["hook"] = mh.Proc("hook", [fh.VENV_PY, HOOK_PY, "--allow", SPIKE / "hook_allow.json", "--log", RUN / "hook.log",
                                     "--stats", RUN / "hook_stats.json", "--stop-file", RUN / "hook.stop"], RUN, cwd=ROOT)
    if not mh.wait_tcp(*ce.HOOK_ADDR, 30, proc=STATE["hook"]):
        raise RuntimeError(f"hook stub did not start: {STATE['hook'].stderr_text()[-600:]}")
    m["startup_s"]["agent_hook_stub"] = round(time.monotonic() - t, 2)
    t = time.monotonic()
    STATE["mock"] = mh.start_mediamtx("mock", mh.mock_recorder_config(MOCK_USER, CRED["mock"], RUN / "mock.log"), RUN,
                                      wait_addr=(mh.MOCK_HOST, mh.MOCK_PORT))
    mh.wait_path_ready(MOCK_API, "Streaming/Channels/101", 20)
    m["startup_s"]["mock_recorder"] = round(time.monotonic() - t, 2)
    t = time.monotonic()
    cfg = ce.cloud_config(log_file=RUN / "cloud.log", key=cert["key"], crt=cert["crt"], hook_url=HOOK_URL, paths={CAM: {}})
    cfg.update(wc.WEBRTC_LOOPBACK)
    STATE["cloud"] = mh.start_mediamtx("cloud", cfg, RUN, wait_addr=ce.CLOUD_RTSPS)
    mh.wait_tcp("127.0.0.1", 8889, 15, proc=STATE["cloud"])
    m["startup_s"]["cloud_mediamtx"] = round(time.monotonic() - t, 2)
    src = f"rtsp://{MOCK_USER}:{CRED['mock']}@{mh.MOCK_HOST}:{mh.MOCK_PORT}/Streaming/Channels/101"
    pump_cmd = ce.ffmpeg_pump_command(RUN, f"rtsp://{PUMP_USER}:{CRED['pump']}@{ce.EDGE_RTSP[0]}:{ce.EDGE_RTSP[1]}/{CAM}",
                                      f"rtsps://{EDGE_USER}:{CRED['edge']}@{ce.CLOUD_RTSPS[0]}:{ce.CLOUD_RTSPS[1]}/{CAM}",
                                      extra_out=["-tls_verify", "0"])
    paths = {CAM: {"source": src, "sourceOnDemand": False, "runOnAvailable": pump_cmd, "runOnAvailableRestart": True}}
    pump_user = {"user": PUMP_USER, "pass": CRED["pump"], "ips": ["127.0.0.1"], "permissions": [{"action": "read", "path": CAM}]}
    t = time.monotonic()
    STATE["edge"] = mh.start_mediamtx("edge", ce.edge_config(log_file=RUN / "edge.log", paths=paths, extra_users=[pump_user]), RUN,
                                      wait_addr=ce.EDGE_RTSP)
    item = mh.wait_path_ready(CLOUD_API, CAM, 45)
    m["startup_s"]["edge_to_cloud_ready"] = round(time.monotonic() - t, 2)
    if not item:
        raise RuntimeError("cloud path cam1 never became ready: " + s(log_issue_lines(RUN / "edge.log")))
    STATE["cloud_item_at_start"] = item


def start_web(m: dict) -> None:
    t = time.monotonic()
    url = f"postgresql+asyncpg://app_api:{CRED['pg_app_api']}@127.0.0.1:{PG_PORT}/{DB}"
    STATE["api"] = mh.Proc("api", [fh.VENV_PY, "-m", "uvicorn", "api_app:app", "--app-dir", STANDINS, "--host", "127.0.0.1", "--port", "8000",
                                   "--no-access-log", "--log-level", "warning"], RUN, cwd=ROOT, env={"AIV_DB_URL": url})
    if not mh.wait_tcp("127.0.0.1", 8000, 60, proc=STATE["api"]):
        raise RuntimeError(f"API stand-in did not start: {s(STATE['api'].stderr_text()[-800:])}")
    m["api_healthz_direct"] = wait_until(lambda: (lambda h: h if h.get("status") == 200 else None)(http_json("http://127.0.0.1:8000/healthz")), 20)
    m["startup_s"]["api_standin"] = round(time.monotonic() - t, 2)
    t = time.monotonic()
    if not (fh.WEB / ".next" / "BUILD_ID").exists():
        rc, _, se = run_env("next-build", [NODE, fh.WEB / "node_modules" / "next" / "dist" / "bin" / "next", "build"],
                            env={"AIV_NEXT_CPUS": "2", "TURBO_TASKS_AVAILABLE_PARALLELISM": "2", "NEXT_TELEMETRY_DISABLED": "1"}, timeout=900)
        m["next_build_needed"] = {"rc": rc, "s": round(time.monotonic() - t, 1)}
        t = time.monotonic()
    STATE["next"] = mh.Proc("next", [NODE, fh.WEB / "node_modules" / "next" / "dist" / "bin" / "next", "start", "-H", "127.0.0.1", "-p", "3100"],
                            RUN, cwd=fh.WEB, env={"NEXT_TELEMETRY_DISABLED": "1", "NODE_ENV": "production"})
    if not mh.wait_tcp("127.0.0.1", 3100, 90, proc=STATE["next"]):
        raise RuntimeError(f"next start did not listen: {STATE['next'].stdout_text()[-600:]} {STATE['next'].stderr_text()[-600:]}")
    m["next_direct"] = wait_until(lambda: (lambda h: h if h.get("status") == 200 else None)(http_status("http://127.0.0.1:3100/")), 60)
    m["startup_s"]["next_start"] = round(time.monotonic() - t, 2)
    t = time.monotonic()
    cdir = RUN / "caddy"
    cdir.mkdir(parents=True, exist_ok=True)
    cf = cdir / "Caddyfile"
    cf.write_bytes(fh.caddyfile("127.0.0.1:3100", "127.0.0.1:8000").encode("utf-8"))
    xdg = {"XDG_DATA_HOME": str(ROOT / ".local" / "xdg-data"), "XDG_CONFIG_HOME": str(ROOT / ".local" / "xdg-config"),
           "XDG_CACHE_HOME": str(ROOT / ".local" / "xdg-cache")}
    STATE["caddy"] = mh.Proc("caddy", [fh.CADDY_EXE, "run", "--config", cf, "--adapter", "caddyfile"], RUN, cwd=cdir, env=xdg)
    if not mh.wait_tcp("127.0.0.1", 8443, 60, proc=STATE["caddy"]):
        raise RuntimeError(f"caddy did not listen: {STATE['caddy'].stderr_text()[-1200:]}")
    ok = wait_until(lambda: CADDY_ROOT_CA.exists() and fh.tls_probe_sni("127.0.0.1", 8443, "app.localhost", CADDY_ROOT_CA, True).get("ok")
                    and fh.tls_probe_sni("127.0.0.1", 8443, "api.localhost", CADDY_ROOT_CA, True).get("ok"), 40)
    m["startup_s"]["caddy"] = round(time.monotonic() - t, 2)
    tls = {"app_verified_with_caddy_root": fh.tls_probe_sni("127.0.0.1", 8443, "app.localhost", CADDY_ROOT_CA if CADDY_ROOT_CA.exists() else None, True),
           "api_verified_with_caddy_root": fh.tls_probe_sni("127.0.0.1", 8443, "api.localhost", CADDY_ROOT_CA if CADDY_ROOT_CA.exists() else None, True),
           "app_against_windows_store": fh.tls_probe_sni("127.0.0.1", 8443, "app.localhost", None, True),
           "app_ipv6_loopback_unverified": fh.tls_probe_sni("::1", 8443, "app.localhost", None, False),
           "caddy_root_ca": str(CADDY_ROOT_CA.relative_to(ROOT)) if CADDY_ROOT_CA.exists() else None,
           "caddyfile": cf.read_text(encoding="utf-8").splitlines()}
    m["caddy_tls"] = tls
    STATE["tls_ctx_verified"] = bool(ok)
    ctx = fh.tls_context(CADDY_ROOT_CA if ok else None)
    STATE["ctx"] = ctx
    m["through_caddy_first"] = {"app": {k: v for k, v in fh.https_get("app.localhost", "/", ctx).items() if k != "body"},
                                "api_healthz": {k: (v if k != "body" else v[:200].decode("utf-8", "replace")) for k, v in
                                                fh.https_get("api.localhost", "/healthz", ctx).items()}}


def start_ai(m: dict) -> None:
    t = time.monotonic()
    STATE["ai"] = mh.Proc("ai", [fh.VENV_PY, AI_PY, "--url", f"rtsp://{AI_USER}:{CRED['ai']}@127.0.0.1:8554/{CAM}", "--model", fh.MODEL,
                                 "--ffmpeg", mh.FFMPEG_EXE, "--threads", str(AI_THREADS), "--fps", f"{AI_FPS:g}", "--width", str(AI_W),
                                 "--height", str(AI_H), "--hash-table", RUN / "raw_md5_table.json", "--out", RUN / "ai_frames.jsonl",
                                 "--stats", RUN / "ai_stats.json", "--stop-file", RUN / "ai.stop", "--decoder-log", RUN / "ai_decoder.log",
                                 "--health", "127.0.0.1:8030", "--sample-in", AI_SAMPLE_IN], RUN, cwd=ROOT, env={"OPENBLAS_NUM_THREADS": "1"})
    first = wait_until(lambda: (RUN / "ai_frames.jsonl").exists() and (RUN / "ai_frames.jsonl").stat().st_size > 0, 60)
    m["startup_s"]["ai_first_inference"] = round(time.monotonic() - t, 2)
    if not first:
        raise RuntimeError(f"AI stand-in produced no frame: {STATE['ai'].stderr_text()[-800:]} {mh.log_tail(RUN / 'ai_decoder.log', 600)}")


def start_whep(m: dict) -> None:
    t = time.monotonic()
    sess = wc.EdgeSession(wc.HARDENED_SWITCHES, wc.HARDENED_FEATURES)
    STATE["edge_session"] = sess
    sess.open()
    info = wc.open_client_page(sess.page, WHEP_ORIGIN)
    i = wc.start_tile(sess.page, WHEP_URL, VIEWER, CRED["viewer"])
    STATE["tile"] = i
    st = wc.wait_first_frame(sess.page, i, 25.0, rvfc=bool(info.get("rvfc")))
    m["startup_s"]["whep_first_frame"] = round(time.monotonic() - t, 2)
    m["whep_start"] = {"edge_version": sess.version, "launch_s": sess.launch_s, "switches_on_cmdline": sess.switches_added(),
                       "sandbox_kept": "--no-sandbox" not in sess.browser_cmdline, "page": info,
                       "whep_status": st.get("whepStatus"), "first_frame": st.get("firstFrame"), "error": st.get("error"),
                       "milestones_ms": wc.milestones(st), "timed_out": st.get("timed_out")}
    if not st.get("firstFrame"):
        raise RuntimeError("WHEP tile showed no frame: " + s(st.get("error") or st.get("events")))


# ---------------------------------------------------------------------------------------------------------------
# tests


def test_1_start_stack():
    m = EV.doc["measurements"]
    m["startup_s"] = {}
    t_all = time.monotonic()
    m["clock_check"] = fh.clock_check()
    clip = mh.clip_path("main")
    ci = mh.ensure_synthetic_clip("main", RUN)
    m["clip_main"] = {k: ci[k] for k in ("path", "created_now", "sha256", "codec", "profile", "width", "height", "avg_frame_rate",
                                         "has_b_frames", "bit_rate", "packets", "keyframe_intervals_frames")}
    aui = fh.clip_au_index(clip, RUN)
    rawi = fh.clip_raw_md5_index(clip, RUN, AI_VF_ALL, "bgr24")
    STATE["au_index"] = aui["index"]
    (RUN / "raw_md5_table.json").write_text(json.dumps(rawi["index"]), encoding="utf-8")
    m["frame_identity"] = {"clip_access_units": aui["access_units"], "unique_au_hashes": aui["unique"], "au_hash_duplicates": aui["duplicates"],
                           "raw_frames": rawi["frames"], "unique_raw_md5": rawi["unique"], "raw_md5_duplicates": rawi["duplicates"],
                           "raw_chain": f"{AI_VF_ALL}, bgr24 (identical in the AI stand-in; frame selection does not change pixels)"}
    m["ai_sampling"] = {"sample_in": AI_SAMPLE_IN, "sample_fps": AI_FPS, "exploration": EXPLORATION}
    started: list[str] = []
    errors: list[str] = []
    try:
        t = time.monotonic()
        STATE["pg"] = start_postgres()
        m["postgres"] = STATE["pg"]
        m["startup_s"]["postgres"] = round(time.monotonic() - t, 2)
        started.append("postgres")
        start_media(m)
        started += ["agent", "mock", "cloud", "edge+pump"]
        start_web(m)
        started += ["api", "next", "caddy"]
        rm = fh.AuReader("mock", mh.MOCK_HOST, mh.MOCK_PORT, "Streaming/Channels/101", MOCK_USER, CRED["mock"], auth="digest")
        rc_ = fh.AuReader("cloud", ce.CLOUD_RTSP[0], ce.CLOUD_RTSP[1], CAM, PROBE_USER, CRED["probe"], auth="basic")
        rm.start()
        rc_.start()
        STATE["reader_mock"], STATE["reader_cloud"] = rm, rc_
        start_ai(m)
        started.append("ai")
        start_whep(m)
        started.append("whep")
        ctx = STATE["ctx"]
        STATE["api_loop"] = RequestLoop("api-loop", "api.localhost", 1.0 / API_RATE_HZ, api_plan, api_check, ctx)
        STATE["page_loop"] = RequestLoop("page-loop", "app.localhost", PAGE_EVERY_S, page_plan, page_check, ctx)
        STATE["api_loop"].start()
        STATE["page_loop"].start()
    except Exception as e:  # noqa: BLE001 - recorded as a failed proof
        errors.append(s(f"{type(e).__name__}: {e}")[:1500])
    m["startup_s"]["total"] = round(time.monotonic() - t_all, 1)
    m["started"] = started
    m["startup_errors"] = errors
    procs = {"postgres": STATE.get("pg_pid")}
    for label, key in (("agent stand-in (hook stub)", "hook"), ("mock recorder (mediamtx)", "mock"), ("cloud mediamtx", "cloud"),
                       ("edge mediamtx", "edge"), ("api stand-in (uvicorn)", "api"), ("next start", "next"), ("caddy", "caddy"),
                       ("ai stand-in (python + openvino)", "ai")):
        if STATE.get(key) is not None:
            procs[label] = STATE[key].pid
    socks = {label: mh.process_sockets(pid) for label, pid in procs.items() if pid}
    m["listeners_at_start"] = socks
    bad = {k: v for k, v in socks.items() if k in EXPECTED_LISTEN and (set(v["tcp_listen"]) != EXPECTED_LISTEN[k][0] or set(v["udp"]) != EXPECTED_LISTEN[k][1])}
    stack_ok = not errors and len(started) == 10
    STATE["stack_ok"] = stack_ok
    EV.proof("all ten Profile M parts start: PostgreSQL, agent (hook stub), mock recorder, cloud MediaMTX, edge MediaMTX + FFmpeg pump "
             "(cloud path ready), API stand-in, next start, Caddy, AI stand-in (first inference), Edge WHEP tile (first frame); "
             "pytest orchestrates", stack_ok, s({"started": started, "errors": errors, "startup_s": m["startup_s"]}))
    EV.proof("every component listens only on its allowed loopback ports: PG 15432, hook 8020, mock 127.0.0.77:10554 + 29997, cloud "
             "8554/8322/8889/9997/9998 TCP + UDP 127.0.0.1:8189 (the only UDP socket), edge 18554/19997/19998, API 8000, next 3100, Caddy "
             "127.0.0.1:8443 + [::1]:8443 + 2019, AI health 8030", bool(socks) and not bad and len(socks) == len(EXPECTED_LISTEN),
             s({"sockets": socks, "unexpected": bad}))
    pgc = (STATE.get("pg") or {}).get("app_api_checks", {})
    ok_pg = (pgc.get("no_context") == "0" and pgc.get("tenant_a") == "2" and pgc.get("after_commit") == "0"
             and pgc.get("force") == "true,enabled=true" and pgc.get("role") == "app_api,super=false,bypassrls=false")
    EV.proof("PostgreSQL scratch cluster with the bootstrap.sql roles; app.cameras has RLS ENABLE+FORCE; app_api (not superuser, no "
             "BYPASSRLS) sees 0 rows without tenant context, 2 rows for tenant A, 0 again after the transaction", ok_pg, s(pgc))
    tls = m.get("caddy_tls", {})
    a_ok, b_ok, w = tls.get("app_verified_with_caddy_root", {}), tls.get("api_verified_with_caddy_root", {}), tls.get("app_against_windows_store", {})
    first = m.get("through_caddy_first", {})
    ok_tls = (a_ok.get("ok") and b_ok.get("ok") and not w.get("ok") and "CERTIFICATE_VERIFY_FAILED" in (w.get("error") or "")
              and (first.get("app") or {}).get("status") == 200 and (first.get("api_healthz") or {}).get("status") == 200)
    EV.proof("Caddy serves app.localhost and api.localhost with certificates from its own local CA (verify against that root file "
             "succeeds) that Windows does not trust (verify against the system store fails: no trust-store change); app and API "
             "answer 200 through Caddy", bool(ok_tls),
             s({"app": {k: a_ok.get(k) for k in ("ok", "tls_version", "issuer", "san", "alpn")}, "api": {k: b_ok.get(k) for k in ("ok", "issuer", "san")},
                "windows_store": w.get("error"), "through_caddy": {k: (v or {}).get("status") for k, v in first.items()}}))
    assert stack_ok


def test_2_measured_window():
    if not STATE.get("stack_ok"):
        EV.proof("the 10-minute window ran with every component alive", False, "stack did not start (see the first proof)")
        pytest.fail("stack did not start")
    m = EV.doc["measurements"]
    t_settle = time.monotonic()
    time.sleep(SETTLE_S)
    sess, tile = STATE["edge_session"], STATE["tile"]
    procs = {k: STATE[k] for k in ("hook", "mock", "cloud", "edge", "api", "next", "caddy", "ai")}
    t0 = time.monotonic()
    STATE["window"] = {"m0": t0, "utc0": datetime.now(timezone.utc).isoformat(timespec="milliseconds"), "settle_s": round(t0 - t_settle, 1)}
    snaps, alive, health = [], [], []
    k = 0
    while True:
        target = t0 + k * SAMPLE_S
        d = target - time.monotonic()
        if d > 0:
            time.sleep(d)
        if target - t0 > WINDOW_S + 1e-6:
            break
        try:
            sn = wc.snapshot(sess.page, tile)
            sn["py_t"] = round(time.monotonic() - t0, 3)
            snaps.append(sn)
        except Exception as e:  # noqa: BLE001 - recorded
            snaps.append({"py_t": round(time.monotonic() - t0, 3), "error": f"{type(e).__name__}: {str(e)[:120]}"})
        if k % 10 == 0:
            alive.append({"t": round(time.monotonic() - t0, 1), "dead": [n for n, p in procs.items() if not p.alive()],
                          "pg": psutil.pid_exists(STATE.get("pg_pid") or -1),
                          "pump": bool([c for c in psutil.Process(procs["edge"].pid).children() if (c.name() or "").lower() == "ffmpeg.exe"])
                          if procs["edge"].alive() else False})
            h = http_json("http://127.0.0.1:8030/healthz", 3.0)
            health.append({"t": round(time.monotonic() - t0, 1), **(h.get("json") or {"error": h.get("error")})})
        k += 1
    t1 = time.monotonic()
    STATE["window"].update({"m1": t1, "utc1": datetime.now(timezone.utc).isoformat(timespec="milliseconds"), "duration_s": round(t1 - t0, 2)})
    STATE["snaps"] = snaps
    m["window"] = {k2: v for k2, v in STATE["window"].items() if k2 not in ("m0", "m1")}
    m["liveness_checks"] = {"checks": len(alive), "any_dead": [a for a in alive if a["dead"] or not a["pg"] or not a["pump"]][:10]}
    m["ai_health_polls"] = {"polls": len(health), "first": health[:1], "last": health[-1:]}
    ok = (bool(alive) and all(not a["dead"] and a["pg"] and a["pump"] for a in alive) and t1 - t0 >= WINDOW_S - 0.5)
    assert EV.proof(f"the {WINDOW_S:g} s window ran with every component alive at every 20 s check (all processes, postgres, the pump "
                    "under the edge)", ok, s({"duration_s": round(t1 - t0, 1), "checks": len(alive), "problems": m["liveness_checks"]["any_dead"]}))


def _window() -> tuple[float, float] | None:
    w = STATE.get("window") or {}
    return (w["m0"], w["m1"]) if "m1" in w else None


def test_3_api_isolation_and_pages():
    w = _window()
    if w is None:
        EV.proof("API request loop through Caddy at ~5 requests/s with tenant isolation checked on every answer", False, "no window")
        EV.proof("page requests to next start through Caddy every 5 s all answered 200 text/html", False, "no window")
        pytest.fail("no window")
    m0, m1 = w
    dur = m1 - m0
    api = STATE.get("api_loop") or STATE.get("api_loop_stopped")
    pages = STATE.get("page_loop") or STATE.get("page_loop_stopped")
    a = loop_stats(api.window(m0, m1), dur)
    p = loop_stats(pages.window(m0, m1), dur)
    a_all = loop_stats(list(api.records), (api.records[-1][0] - api.records[0][0]) if len(api.records) > 1 else 0)
    m = EV.doc["measurements"]
    m["api_loop"] = {"window": a, "whole_run": {k: a_all[k] for k in ("requests", "ok", "by_case", "errors")},
                     "tls": "verified against Caddy's local root" if STATE.get("tls_ctx_verified") else "NOT verified (verify=False)",
                     "expected_per_case": {c[0]: sorted(c[2]) for c in CASES}}
    m["page_loop"] = {"window": p, "paths": PAGES}
    wrong = sum(v.get("wrong_answer", 0) for v in a["by_case"].values())
    per_case_ok = all(a["by_case"].get(c[0], {}).get("requests", 0) > 0 for c in CASES)
    ok_api = (per_case_ok and wrong == 0 and a["requests"] >= 0.9 * API_RATE_HZ * dur and a["ok"] >= 0.99 * a["requests"])
    EV.proof(f"API request loop through Caddy (api.localhost -> uvicorn -> PostgreSQL RLS) ran at ~{API_RATE_HZ:g} requests/s cycling tenant "
             "A / tenant B / no tenant; isolation held on every answer (A exactly its 2 cameras, B its 1, no tenant 0) and >= 99 % "
             "answered 200", ok_api, s({"requests": a["requests"], "rate_per_s": a["rate_per_s"], "ok": a["ok"], "by_case": a["by_case"],
                                         "isolation_violations": wrong, "errors": a["errors"], "latency_ms": a["latency_ms"]}))
    ok_pages = p["requests"] >= 0.9 * dur / PAGE_EVERY_S and p["ok"] == p["requests"]
    EV.proof(f"page requests (/, /cameras) to next start through Caddy (app.localhost) every {PAGE_EVERY_S:g} s all answered 200 text/html",
             ok_pages, s({"requests": p["requests"], "ok": p["ok"], "by_case": p["by_case"], "errors": p["errors"], "latency_ms": p["latency_ms"]}))
    assert ok_api and ok_pages


def test_4_whep_tile_kept_playing():
    snaps = [x for x in STATE.get("snaps") or [] if "error" not in x]
    errs = [x for x in STATE.get("snaps") or [] if "error" in x]
    summ = wc.summarise_watch(snaps, NOMINAL_FPS, EXPECT_SIZE) if len(snaps) >= 2 else {"samples": len(snaps)}
    m = EV.doc["measurements"]
    m["whep_tile"] = {"summary": summ, "snapshot_errors": len(errs),
                      "last": sj({k: (snaps[-1] if snaps else {}).get(k) for k in ("inbound", "codec", "pair", "local", "remote", "quality")}),
                      "samples_compact": [[x["py_t"], (x.get("inbound") or {}).get("framesDecoded"), round(x.get("currentTime", 0), 2)]
                                          for x in snaps[::15]]}
    dec = summ.get("frames_decoded_in_window") or 0
    expected = NOMINAL_FPS * WINDOW_S
    series = [(x["py_t"], (x.get("inbound") or {}).get("framesDecoded")) for x in snaps]
    no_progress = [[a[0], b[0]] for a, b in zip(series, series[1:]) if a[1] is None or b[1] is None or b[1] <= a[1]]
    first_in, last_in = (snaps[0].get("inbound") or {}) if snaps else {}, (snaps[-1].get("inbound") or {}) if snaps else {}
    freezes = {"freeze_count_window": (last_in.get("freezeCount") or 0) - (first_in.get("freezeCount") or 0),
               "total_freezes_duration_s_window": r1((last_in.get("totalFreezesDuration") or 0) - (first_in.get("totalFreezesDuration") or 0), 3),
               "definition": "Chrome inbound-rtp freezeCount/totalFreezesDuration (a freeze = an inter-frame gap > max(3 x mean, mean + 150 ms))"}
    m["whep_tile"]["intervals_without_new_frame"] = no_progress[:20]
    m["whep_tile"]["freezes"] = freezes
    ok = (summ.get("size_ok_every_sample") and dec >= 0.9 * expected and not no_progress and len(series) >= 0.9 * WINDOW_S / SAMPLE_S
          and summ.get("currentTime_went_back") == 0 and not errs and set(summ.get("ice_states") or ["none"]) <= {"connected", "completed"})
    assert EV.proof(f"one Edge WHEP tile kept playing the cloud path for the whole window: 640x360 on every 2 s sample, >= 90 % of the "
                    f"{expected:g} frames decoded, framesDecoded rose in every 2 s sample interval (freezes reported from Chrome's stats)",
                    bool(ok),
                    s({k: summ.get(k) for k in ("window_s", "frames_decoded_in_window", "expected_frames", "decoded_fps", "currentTime_advance_s",
                                                "sizes_seen", "frames_dropped", "packets_lost", "ice_pairs_seen", "decoder")}
                      | {"intervals_without_new_frame": len(no_progress), "snapshot_errors": len(errs), **freezes}))


def _ai_frames() -> list[dict]:
    p = RUN / "ai_frames.jsonl"
    if not p.exists():
        return []
    out = []
    for ln in p.read_text(encoding="utf-8").splitlines():
        try:
            out.append(json.loads(ln))
        except ValueError:
            pass
    return sorted(out, key=lambda f: f["t_read"])


def test_5_ai_and_frame_age():
    w = _window()
    if w is None:
        EV.proof("AI stand-in inferred at ~3 fps for the whole window", False, "no window")
        EV.proof(f"frame age p95 <= {AGE_P95_MAX_S} s over the window (GOV-04 criterion)", False, "no window")
        pytest.fail("no window")
    m0, m1 = w
    rm = STATE.get("reader_mock") or STATE.get("reader_mock_stopped")
    rc_ = STATE.get("reader_cloud") or STATE.get("reader_cloud_stopped")
    src, unk_src = fh.arrivals_by_index(list(rm.frames), STATE["au_index"])
    mid, unk_mid = fh.arrivals_by_index(list(rc_.frames), STATE["au_index"])
    frames = _ai_frames()
    matched = fh.match_frame_ages(frames, src, mid)
    win = [f for f in matched if m0 <= f["t_done"] <= m1]
    ok_age = [f for f in win if f.get("matched")]
    ages = [f["age_s"] for f in ok_age]
    gaps = [b["t_done"] - a["t_done"] for a, b in zip(win, win[1:])]
    dur = m1 - m0
    hp = RUN / "ai_stats.json"
    m = EV.doc["measurements"]
    ai = {"frames_in_window": len(win), "fps_in_window": r1(len(win) / dur, 3), "expected": round(AI_FPS * dur),
          "md5_unknown_in_window": sum(1 for f in win if f.get("idx") is None), "unmatched_in_window": len(win) - len(ok_age),
          "longest_gap_between_inferences_s": r1(max(gaps), 3) if gaps else None, "decoder_generations": sorted({f.get("gen") for f in frames}),
          "sample_in": AI_SAMPLE_IN,
          "decoded_fps_in_window": r1((win[-1]["read"] - win[0]["read"]) / (win[-1]["t_read"] - win[0]["t_read"]), 3)
          if len(win) > 1 and win[-1]["t_read"] > win[0]["t_read"] else None,
          "skipped_ticks_in_window": (win[-1].get("skipped_ticks", 0) - win[0].get("skipped_ticks", 0)) if win else None,
          "stale_drops_in_window": (win[-1]["drops"] - win[0]["drops"]) if win else None, "frames_total": len(frames),
          "preprocess_ms": fh.summary([f["t_pre"] - f["t_inf0"] for f in win], 1000.0, 2),
          "inference_ms": fh.summary([f["t_inf1"] - f["t_pre"] for f in win], 1000.0, 2),
          "head_decode_ms": fh.summary([f["t_done"] - f["t_inf1"] for f in win], 1000.0, 2),
          "mailbox_wait_ms": fh.summary([f["t_inf0"] - f["t_read"] for f in win], 1000.0, 2),
          "candidates_score_ge_0_3": fh.summary([f["cands"] for f in win], 1.0, 1)}
    age = {"method": ("age = t_done (AI stand-in: OpenVINO infer + head decode finished) - time the same picture left the mock recorder "
                      "(Python RTSP/TCP reader on 127.0.0.77:10554, access unit identified by its slice-NAL hash -> clip frame number; the "
                      "AI frame identified by the MD5 of its raw bytes -> clip frame number; loop instance chosen by continuity); "
                      "time.monotonic() = QueryPerformanceCounter in every process (measurements.clock_check). Excludes a real camera's "
                      "capture + encode delay before the recorder."),
           "frames": len(ages), "age_s": fh.summary(ages, 1.0, 3),
           "upstream_mock_to_pipe_s": fh.summary([f["upstream_s"] for f in ok_age], 1.0, 3),
           "transport_mock_to_cloud_s (edge + FFmpeg pump + RTSPS)": fh.summary([f["transport_s"] for f in ok_age if "transport_s" in f], 1.0, 3),
           "cloud_to_pipe_s (AI FFmpeg RTSP read + decode + fps/scale + pipe)": fh.summary([f["mid_to_read_s"] for f in ok_age if "mid_to_read_s" in f], 1.0, 3),
           "pipe_to_done_s (mailbox + preprocess + inference + head decode)": fh.summary([f["decode_to_done_s"] for f in ok_age], 1.0, 3),
           "with_cloud_hop_matched": sum(1 for f in ok_age if "transport_s" in f),
           "over_1s": sum(1 for a in ages if a > 1.0), "over_2s": sum(1 for a in ages if a > 2.0),
           "per_minute_p95_s": [r1(fh.pct([f["age_s"] for f in ok_age if m0 + 60 * i <= f["t_done"] < m0 + 60 * (i + 1)], 0.95) or 0, 3)
                                for i in range(int(dur // 60))],
           "reference_readers": {"mock": rm.summary(m0, m1) | {"hash_not_in_clip": unk_src}, "cloud_8554": rc_.summary(m0, m1) | {"hash_not_in_clip": unk_mid}}}
    m["ai_standin"] = ai
    m["frame_age"] = age
    (RUN / "frame_ages.jsonl").write_text("\n".join(json.dumps({k: (round(v, 6) if isinstance(v, float) else v) for k, v in f.items()})
                                                    for f in matched), encoding="utf-8")
    STATE["age"] = age
    ok_ai = (len(win) >= 0.9 * AI_FPS * dur and ai["md5_unknown_in_window"] <= 0.01 * max(1, len(win)) and len(ai["decoder_generations"]) == 1
             and (ai["longest_gap_between_inferences_s"] or 99) <= 2.0)
    EV.proof(f"AI stand-in (FFmpeg RTSP/TCP decode -> 416x234 BGR pipe -> {AI_FPS:g} fps sampled ({AI_SAMPLE_IN}) -> OpenVINO YOLOX-Tiny, "
             f"{AI_THREADS} threads, f32) inferred >= 90 % of {AI_FPS:g} fps over the window with one decoder process (no restart), no 2 s "
             "gap, and >= 99 % of frames identified by MD5", bool(ok_ai),
             s({k: ai[k] for k in ("frames_in_window", "fps_in_window", "expected", "decoded_fps_in_window", "md5_unknown_in_window",
                                   "longest_gap_between_inferences_s", "decoder_generations", "skipped_ticks_in_window", "stale_drops_in_window",
                                   "inference_ms")}))
    p95 = (age["age_s"] or {}).get("p95")
    ok = bool(ages) and len(ok_age) >= 0.99 * len(win) and p95 is not None and p95 <= AGE_P95_MAX_S
    STATE["criterion_age"] = ok
    assert EV.proof(f"frame age p95 <= {AGE_P95_MAX_S} s over the window (GOV-04 criterion): recorder emission -> inference complete, "
                    ">= 99 % of inferred frames matched to their emission", ok,
                    s({"frames": len(ages), "unmatched": len(win) - len(ok_age), "age_s": age["age_s"],
                       "transport_s": age["transport_mock_to_cloud_s (edge + FFmpeg pump + RTSPS)"],
                       "cloud_to_pipe_s": age["cloud_to_pipe_s (AI FFmpeg RTSP read + decode + fps/scale + pipe)"],
                       "pipe_to_done_s": age["pipe_to_done_s (mailbox + preprocess + inference + head decode)"],
                       "over_1s": age["over_1s"], "per_minute_p95_s": age["per_minute_p95_s"]})) and ok_ai


def test_6_memory_footprint():
    sampler: fh.ComponentSampler = STATE["sampler"]
    w = _window()
    if w is None:
        EV.proof(f"available memory >= {AVAIL_MIN_MB} MB in every 2 s sample of the window (GOV-04 criterion)", False, "no window")
        pytest.fail("no window")
    m0, m1 = w
    win = sampler.window(m0, m1)
    allr = list(sampler.samples)
    tab = fh.component_table(win)
    tab_all = fh.component_table(allr)
    lows = fh.low_memory_spans(allr, PARTIAL_MB)
    below = fh.low_memory_spans(win, AVAIL_MIN_MB)
    m = EV.doc["measurements"]
    m["memory"] = {"window": tab, "whole_run": {"total": tab_all["total"], "system": tab_all["system"],
                                                "peak_private_mb_by_component": {k: v.get("peak_private_mb") for k, v in tab_all["components"].items()}},
                   "sampler": {"interval_s": SAMPLE_S, "samples_window": len(win), "samples_run": len(allr), "errors": dict(sampler.errors),
                               "cost_ms_p50": r1(fh.pct(sampler.cost_ms, 0.5)), "cost_ms_max": r1(max(sampler.cost_ms) if sampler.cost_ms else None)},
                   "spans_below_300mb_in_window": below, "spans_below_200mb_whole_run": lows,
                   "private_bytes_note": ("private = Windows PrivateUsage (commit charged to the process); shared sections such as "
                                          "PostgreSQL shared_buffers (64 MB) and mapped DLL images are not in it; working set is shown too")}
    STATE["memory_tab"], STATE["memory_all"] = tab, allr
    av_min = tab["system"]["available_min_mb"]
    ok_av = len(win) >= 0.9 * WINDOW_S / SAMPLE_S and av_min is not None and av_min >= AVAIL_MIN_MB
    STATE["criterion_mem"] = ok_av
    EV.proof(f"available memory >= {AVAIL_MIN_MB} MB in every 2 s sample of the window (GOV-04 criterion)", ok_av,
             s({"samples": len(win), "available_min_mb": av_min, "available_mean_mb": tab["system"]["available_mean_mb"],
                "spans_below_300": below[:5], "total_private_peak_mb": tab["total"]["peak_private_mb"], "commit_max_pct": tab["system"]["commit_max_pct"]}))
    partial = [x for x in lows if x["duration_s"] > PARTIAL_S]
    STATE["criterion_partial"] = not partial
    EV.proof(f"not PARTIAL by the pytest-side samples: available memory never below {PARTIAL_MB} MB for more than {PARTIAL_S} s over the "
             "whole run (the heavy lock's own record is checked by --merge-run)", not partial, s({"spans_below_200": lows[:5]}))
    comps = tab["components"]
    missing = [c for c in COMPONENTS if (comps.get(c) or {}).get("samples", 0) < 0.9 * len(win) or not (comps.get(c) or {}).get("peak_private_mb")]
    assert EV.proof(f"per-component private memory, working set and CPU recorded every {SAMPLE_S:g} s for all {len(COMPONENTS)} components "
                    "(PG, API, Caddy, next start, agent, mock, edge, pump, cloud, AI python, AI decoder, Playwright driver, msedge, pytest)",
                    not missing, s({"missing_or_sparse": missing,
                                    "peak_private_mb": {k: v.get("peak_private_mb") for k, v in comps.items()},
                                    "total_peak_private_mb": tab["total"]["peak_private_mb"]})) and ok_av and not partial


def test_7_stop_stack_and_loopback():
    m = EV.doc["measurements"]
    end = {}
    try:
        end["cloud_rtsp_sessions"] = [{k: x.get(k) for k in ("path", "state", "transport", "user")} for x in ce.api_items(CLOUD_API, "/v3/rtspsessions/list")]
        end["cloud_rtsps_sessions"] = [{k: x.get(k) for k in ("path", "state", "transport", "user")} for x in ce.api_items(CLOUD_API, "/v3/rtspssessions/list")]
        end["cloud_webrtc_sessions"] = [{k: x.get(k) for k in ("path", "state", "localCandidate", "remoteCandidate", "user")}
                                        for x in ce.api_items(CLOUD_API, "/v3/webrtcsessions/list")]
    except Exception as e:  # noqa: BLE001 - recorded
        end["error"] = f"{type(e).__name__}: {str(e)[:160]}"
    m["cloud_sessions_at_end"] = sj(end)
    m["logs"] = {n: log_issue_lines(RUN / f"{n}.log") for n in ("mock", "edge", "cloud")}
    m["logs"]["ai_decoder_tail"] = s(mh.log_tail(RUN / "ai_decoder.log", 600))
    rep = stop_stack()
    m["stop"] = sj(rep)
    net: wc.NetSampler = STATE["net"]
    net.stop()
    snap = net.summary()
    for f, key in ((RUN / "hook_stats.json", "agent_hook_stats"), (RUN / "ai_stats.json", "ai_standin_stats")):
        try:
            m[key] = sj(json.loads(f.read_text(encoding="utf-8")))
        except (OSError, ValueError) as e:
            m[key] = {"error": f"{type(e).__name__}: {e}"}
    stack_bound = [x for x in snap["udp_sockets"] + snap["tcp_listeners"] if x["process"] not in BROWSER_LABELS]
    non_lb = [x for x in stack_bound if not wc.is_loopback(x["laddr"].rsplit(":", 1)[0])]
    udp = sorted({f"{x['process']} {x['laddr']}" for x in snap["udp_sockets"] if x["process"] not in BROWSER_LABELS})
    br = [x for x in snap["udp_sockets"] + snap["tcp_listeners"] if x["process"] in BROWSER_LABELS]
    m["sockets_whole_run"] = {"samples": snap["samples"], "errors": snap["errors"], "span_s": snap["span_s"], "interval_s": snap["interval_s"],
                              "processes_seen": snap["processes_seen"], "stack_bound": sorted({f"{x['process']} {x['laddr']}" for x in stack_bound}),
                              "stack_udp": udp, "browser_bound": sorted({f"{x['process']} {x['laddr']}" for x in br}),
                              "tcp_remote_non_loopback": {k: len(v) for k, v in snap["tcp_remote_non_loopback"].items()}}
    ok_lb = snap["samples"] >= 0.9 * WINDOW_S and snap["errors"] == 0 and not non_lb and udp == ["cloud mediamtx 127.0.0.1:8189"]
    EV.proof("loopback only for the whole run (psutil every 1 s): every TCP listener and UDP socket of PostgreSQL, the stand-ins, Caddy, "
             "next start, the three MediaMTX, both FFmpeg processes, the Playwright driver and pytest is on 127.0.0.1/127.0.0.77/::1, and "
             "the only UDP socket is the cloud's ICE 127.0.0.1:8189 (Edge's own sockets are reported, not part of this proof)", ok_lb,
             s({"non_loopback": non_lb, "stack_udp": udp, "samples": snap["samples"], "browser_bound": m["sockets_whole_run"]["browser_bound"][:8]}))
    cl = cleanup_report()
    m["cleanup"] = cl
    assert EV.proof("clean-up: every process this spike started was stopped (PostgreSQL by pg_ctl stop -m fast, Caddy by its admin "
                    "/stop, the stand-ins by stop files) and no listener remains on the P0-8 ports", cl["clean"], s(cl)) and ok_lb


def test_8_no_new_firewall_rule():
    before = STATE.get("fw_before") or {}
    after = wc.firewall_rule_counts(RUN)
    EV.doc["measurements"]["firewall_rules"] = {"before": before, "after": after}
    ok = (not before.get("error") and not after.get("error") and before.get("aiv") == after.get("aiv") == 2
          and before.get("aiv_programs") == after.get("aiv_programs") and before.get("total") == after.get("total"))
    assert EV.proof("no new Windows Firewall rule: rules for D:\\AI Vision programs stay at the 2 mediamtx.exe blocks from P0-3a and the "
                    "total rule count is unchanged (read-only Get-NetFirewall* query before and after)", ok,
                    json.dumps({"before": before, "after": after}))


# ---------------------------------------------------------------------------------------------------------------
# evidence


def ram_doc(status: str, verdict: str) -> dict:
    tab = STATE.get("memory_tab") or {}
    allr = STATE.get("memory_all") or []
    w = STATE.get("window") or {}
    age = (STATE.get("age") or {}).get("age_s") or {}
    m0 = w.get("m0")
    series = [{"t": r1(x["mono"] - m0, 1) if m0 else x["t"], "avail_mb": x["avail_mb"], "commit_pct": x.get("commit_pct"),
               "total_private_mb": x["total_priv"], "total_ws_mb": x["total_ws"], "cpu_sys_pct": x["cpu_sys_pct"]} for x in allr]
    comps = [{"component": k, **v} for k, v in (tab.get("components") or {}).items()]
    return {"id": "GOV-04", "spike": "P0-8", "profile": "M (D-012: PG, api, Caddy, 2 MediaMTX + mock, agent, edge pump, next start, AI at 3 fps, "
                                                       "1 msedge WHEP tile, pytest + Playwright)",
            "status": status, "level": "L1", "commit": EV.doc["commit"], "started": EV.doc["started"], "ended": utc(),
            "env": {"ram_total_mb": EV.doc["env"].get("ram_total_mb"), "logical_cpus": EV.doc["env"].get("logical_cpus"), "os": EV.doc["env"]["os"]},
            "simulated": EV.doc["simulated"],
            "window": {"duration_s": w.get("duration_s"), "utc_start": w.get("utc0"), "utc_end": w.get("utc1"), "sample_interval_s": SAMPLE_S},
            "criteria": {"frame_age_p95_max_s": AGE_P95_MAX_S, "available_min_mb": AVAIL_MIN_MB, "partial_rule": f"< {PARTIAL_MB} MB for > {PARTIAL_S} s"},
            "results": {"frame_age_s": age, "available_min_mb_window": (tab.get("system") or {}).get("available_min_mb"),
                        "available_mean_mb_window": (tab.get("system") or {}).get("available_mean_mb"),
                        "commit_max_pct_window": (tab.get("system") or {}).get("commit_max_pct"),
                        "cpu_mean_pct_window": (tab.get("system") or {}).get("cpu_mean_pct"), "cpu_max_pct_window": (tab.get("system") or {}).get("cpu_max_pct"),
                        "frame_age_ok": STATE.get("criterion_age"), "available_ok": STATE.get("criterion_mem"),
                        "not_partial_pytest_side": STATE.get("criterion_partial")},
            "components": comps, "total": tab.get("total"), "background_at_start": EV.doc["measurements"].get("background_at_start"),
            "units": "MB = 2^20 bytes; private = Windows PrivateUsage; ws = working set; cpu = % of one logical core (system cpu = % of all cores)",
            "series": series, "heavy_run": None, "verdict": verdict,
            "raw_samples": ".local/spikes/P0-8/run/samples.jsonl (git-ignored; per component, every 2 s)"}


def make_verdict() -> tuple[str, str]:
    proofs = EV.doc["proofs"]
    failed = [p["name"] for p in proofs if not p["pass"]]
    age = (STATE.get("age") or {}).get("age_s") or {}
    tab = STATE.get("memory_tab") or {}
    av = (tab.get("system") or {}).get("available_min_mb")
    tot = (tab.get("total") or {}).get("peak_private_mb")
    crit = bool(STATE.get("criterion_age")) and bool(STATE.get("criterion_mem")) and bool(STATE.get("criterion_partial"))
    nums = (f"frame age p50/p95/max {age.get('p50')}/{age.get('p95')}/{age.get('max')} s over {age.get('n')} inferred frames; minimum "
            f"available memory {av} MB in the window; peak simultaneous private memory of the whole stack {tot} MB")
    if proofs and not failed:
        return "PASS-SIMULATED", (f"Profile M ran together for {WINDOW_S:g} s on this PC and met GOV-04: {nums}. All parts stayed up, tenant "
                                  "isolation held on every API answer, the Edge WHEP tile kept playing, every listener stayed on loopback "
                                  "and no firewall rule was added.")
    if not crit:
        return "FAIL", (f"GOV-04 criterion not met ({nums}); fallback per D-012 recorded in the ADR named in 'adr': M1-SIM runs as 3 "
                        "stages on one persisted database and one run id. Failed proofs: " + "; ".join(failed))
    return "FAIL", f"GOV-04 numbers: {nums}. Other proofs failed: " + "; ".join(failed)


def write_evidence() -> None:
    m = EV.doc["measurements"]
    EV.doc["resource"] = {"note": "filled from the heavy-lock run record by 'test_p0_8_footprint.py --merge-run <record>'"}
    if not STATE.get("criterion_age") or not STATE.get("criterion_mem") or not STATE.get("criterion_partial"):
        EV.doc["adr"] = "docs/adr/0015-status-vocabulary-and-caps.md"  # fallback note: M1-SIM as 3 stages (D-012)
    else:
        EV.doc["adr"] = "docs/adr/0007-ai-runtime.md"  # the AI decode/sampling finding that the frame-age result depends on
    EV.doc["notes"] = (
        "Topology and settings: module docstring of tests/spikes/test_p0_8_footprint.py. Mock recorder = the P0-2 alwaysAvailableFile "
        "MediaMTX (ADR 0014; the spec row's 'inner MediaMTX + FFmpeg source' variant would add one MediaMTX and one FFmpeg). Main stream "
        "101 (640x360, ~500 kb/s) is forwarded, decoded by the AI stand-in and shown in the WHEP tile (D-143's default is the sub stream, "
        "so this is the heavier case). Edge to cloud uses the FFmpeg pump (runOnAvailable, -rtsp_transport tcp -an -c copy, RTSPS with "
        "-tls_verify 0), never the native forward (P0-3a: it binds UDP on all interfaces). The cloud authenticates every RTSP/RTSPS/WHEP "
        "client through the agent stand-in (hook stub process on 127.0.0.1:8020; counts in measurements.agent_hook_stats). The AI stand-in "
        "runs with OPENBLAS_NUM_THREADS=1 (numpy's default OpenBLAS pool commits ~225 MB private for nothing, P0-4); FFmpeg decodes with "
        "-fflags nobuffer -flags low_delay -threads 1 and pipes every decoded frame, and the stand-in samples 3 fps itself: the spec row's "
        "wording (FFmpeg producing 3 fps) was tried first, but FFmpeg 9's fps filter holds ~3 frames (~300 ms) and FFmpeg's default frame "
        "threading another ~1.1 s (measurements.ai_sampling.exploration, with the full-stack smoke result of the literal variant: p95 "
        "1.176 s). Inference still runs at 3 fps. pytest never imports numpy. The Edge tile uses whep_client.HARDENED_SWITCHES/FEATURES (ADR 0004). "
        "Caddy runs with 'caddy run' (never start/trust), XDG_DATA_HOME/XDG_CONFIG_HOME under .local, local_certs, skip_install_trust, "
        "persist_config off, default_bind 127.0.0.1 ::1, protocols h1 h2, admin 127.0.0.1:2019; clients verify against Caddy's root file "
        "(measurements.api_loop.tls). PostgreSQL is not a child of pytest (pg_ctl detaches it), so the heavy lock's process-tree peak misses "
        "it; measurements.memory includes it. Reference timestamps come from Python reader threads (pytest) and the AI process; thread "
        "scheduling adds a few ms of noise (the hop split shows minima of about -3 ms), negligible against the 1.0 s bound. Inference "
        "inside the full stack is slower than isolated (P0-4) because of CPU contention with the stack and with the other programs "
        "running on the PC (measurements.background_at_start). Passwords are random per run, kept only in git-ignored .local\\spikes\\P0-8 and scrubbed "
        "(with their Basic encodings) from this file; this PC's own LAN/IPv6 addresses are redacted. All processes were stopped after the "
        "run (measurements.cleanup).")
    status, verdict = make_verdict()
    if SMOKE:
        all_pass = bool(EV.doc["proofs"]) and all(p["pass"] for p in EV.doc["proofs"])
        EV.doc["status"] = cap(status if all_pass else "FAIL", level=EV.doc["level"], simulated=EV.doc["simulated"])
        EV.doc["verdict"] = "SMOKE RUN (not evidence): " + verdict
        EV.doc["ended"] = utc()
        doc = sj(EV.doc)
        (SPIKE / "smoke-evidence.json").write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
        (SPIKE / "smoke-ram.json").write_text(json.dumps(sj(ram_doc(doc["status"], doc["verdict"])), indent=2) + "\n", encoding="utf-8")
        print(f"smoke evidence -> {SPIKE / 'smoke-evidence.json'}")
        return
    doc = sj(EV.doc)
    EV.doc.clear()
    EV.doc.update(doc)
    path = EV.write(status, verdict)
    ram = sj(ram_doc(EV.doc["status"], EV.doc["verdict"]))
    RAM_JSON.write_text(json.dumps(ram, indent=2) + "\n", encoding="utf-8")
    print(f"evidence -> {path}; ram -> {RAM_JSON}")


# ---------------------------------------------------------------------------------------------------------------
# merge the heavy-lock run record afterwards (the record is written only after pytest exits)


HEAVY_PROOF = "heavy-lock run record (scripts/Heavy.ps1, its own 2 s samples): the run is not marked PARTIAL and Available MBytes stays >= 300 MB in every sample inside the window"


def merge_run(record: Path, evidence: Path = EVIDENCE_JSON, ram_path: Path = RAM_JSON) -> dict:
    rec = json.loads(record.read_text(encoding="utf-8-sig"))
    ev = json.loads(evidence.read_text(encoding="utf-8"))
    ram = json.loads(ram_path.read_text(encoding="utf-8"))
    w = ev["measurements"].get("window") or {}
    t_start = datetime.fromisoformat(rec["started_utc"].replace("Z", "+00:00")[:26] + "+00:00") if rec.get("started_utc") else None
    lock_wait = float(rec.get("lock_wait_s") or 0)
    in_win = []
    if t_start and w.get("utc0") and w.get("utc1"):
        u0, u1 = datetime.fromisoformat(w["utc0"]), datetime.fromisoformat(w["utc1"])
        for smp in rec.get("samples") or []:
            ts = t_start + timedelta(seconds=float(smp["t"]))
            if u0 <= ts <= u1:
                in_win.append(smp)
    av_win = [float(x["available_mb"]) for x in in_win]
    res = {"runs": [str(record.relative_to(ROOT)).replace("\\", "/")], "heavy_status": rec.get("status"), "heavy_exit_code": rec.get("exit_code"),
           "duration_s": rec.get("duration_s"), "lock_wait_s": lock_wait, "peak_tree_private_mb": rec.get("peak_tree_private_mb"),
           "peak_tree_working_set_mb": rec.get("peak_tree_working_set_mb"), "min_available_mb": rec.get("min_available_mb"),
           "max_commit_pct": rec.get("max_commit_pct"), "guard_before_available_mb": (rec.get("guard_before") or {}).get("AvailableMB"),
           "guard_before_commit_pct": (rec.get("guard_before") or {}).get("CommitPct"), "samples": len(rec.get("samples") or []),
           "samples_in_window": len(in_win), "min_available_mb_in_window": min(av_win) if av_win else None,
           "note": ("Heavy.ps1 samples the pytest process tree (venv launcher + pytest + its children; PostgreSQL is detached by pg_ctl and "
                    "not in that tree) and system Available MBytes / commit every 2 s over the whole run (start-up and clean-up included); "
                    "heavy_status FAILED only means pytest exited non-zero because a proof failed.")}
    ok = rec.get("status") != "PARTIAL" and bool(av_win) and min(av_win) >= AVAIL_MIN_MB
    detail = json.dumps({k: res[k] for k in ("heavy_status", "min_available_mb", "min_available_mb_in_window", "samples_in_window", "max_commit_pct")})
    ev["proofs"] = [p for p in ev["proofs"] if p["name"] != HEAVY_PROOF] + [{"name": HEAVY_PROOF, "pass": ok, "detail": detail}]
    ev["resource"] = res
    all_pass = all(p["pass"] for p in ev["proofs"])
    old = ev["status"]
    ev["status"] = cap("PASS-SIMULATED" if all_pass else "FAIL", level=ev["level"], simulated=ev["simulated"])
    if old != ev["status"]:
        ev["verdict"] = f"Heavy-lock record check {'passed' if ok else 'FAILED'} ({detail}); status {old} -> {ev['status']}. " + ev["verdict"]
    if not ok:
        ev["adr"] = ev.get("adr") or "docs/adr/0015-status-vocabulary-and-caps.md"
    evidence.write_text(json.dumps(ev, indent=2) + "\n", encoding="utf-8")
    ram["heavy_run"] = res
    ram["status"] = ev["status"]
    ram["verdict"] = ev["verdict"]
    ram["results"]["not_partial_heavy_lock"] = rec.get("status") != "PARTIAL"
    ram["results"]["available_min_mb_window_heavy_lock"] = res["min_available_mb_in_window"]
    ram_path.write_text(json.dumps(ram, indent=2) + "\n", encoding="utf-8")
    return {"status": ev["status"], "heavy_proof": ok, **res}


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--merge-run":
        print(json.dumps(merge_run(Path(sys.argv[2]).resolve()), indent=1))
    else:
        print(__doc__)
