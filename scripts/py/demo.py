"""Local demo data on top of a running devstack: a company, a site, a mock NVR, a paired Edge Connector and live cameras.

  python scripts/py/demo.py up      (run 'python scripts/py/devstack.py up' first)
  python scripts/py/demo.py down    stop the demo edge agent and mock recorder

Everything goes through the real public interfaces (browser API, edge CLI); nothing is written to the database directly.
The demo login is kept in .local/demo/account.json (git-ignored) and is never printed.
"""
from __future__ import annotations

import email
import json
import os
import re
import secrets
import subprocess
import sys
import time
import urllib.error
import urllib.request
from email import policy
from http.cookies import SimpleCookie
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parents[2]
DEMO = ROOT / ".local" / "demo"
PY = ROOT / ".local" / ".venv" / "Scripts" / "python.exe"
API = "http://127.0.0.1:8000"
MAIL = ROOT / ".local" / "mail"
EDGE_DATA = DEMO / "edge"
MOCK_PORT, MOCK_API = 10654, 10697
FLAGS = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) | getattr(subprocess, "DETACHED_PROCESS", 0)


class Api:
    def __init__(self) -> None:
        self.cookies: dict[str, str] = {}

    def call(self, method: str, path: str, body=None):
        h = {"x-aiv-request": "1"}
        data = None
        if body is not None:
            data, h["content-type"] = json.dumps(body).encode(), "application/json"
        if self.cookies:
            h["cookie"] = "; ".join(f"{k}={v}" for k, v in self.cookies.items())
        req = urllib.request.Request(API + path, data=data, method=method, headers=h)
        try:
            r = urllib.request.urlopen(req, timeout=20)
            status, raw, hdrs = r.status, r.read(), r.headers
        except urllib.error.HTTPError as e:
            status, raw, hdrs = e.code, e.read(), e.headers
        for v in hdrs.get_all("set-cookie") or []:
            c = SimpleCookie()
            c.load(v)
            for k, m in c.items():
                self.cookies[k] = m.value
        return status, (json.loads(raw) if raw else None)


def env(extra: str) -> dict:
    return {**os.environ, "PYTHONPATH": str(ROOT / extra), "PYTHONUNBUFFERED": "1"}


def edge(*args: str, stdin: str | None = None, timeout: float = 120) -> subprocess.CompletedProcess:
    return subprocess.run([str(PY), "-m", "aivision_edge", "--data-dir", str(EDGE_DATA), *args], input=stdin.encode() if stdin else None,
                          env=env("edge-connector/src"), cwd=str(ROOT), capture_output=True, timeout=timeout)


def detached(name: str, args: list[str], stdin_text: str | None = None, extra: str = "edge-connector/src") -> int:
    log = open(DEMO / f"{name}.log", "ab")
    p = subprocess.Popen(args, stdin=subprocess.PIPE if stdin_text else subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                         env=env(extra), cwd=str(ROOT), creationflags=FLAGS)
    if stdin_text:
        p.stdin.write((stdin_text + "\n").encode())
        p.stdin.close()
    pids = json.loads((DEMO / "pids.json").read_text()) if (DEMO / "pids.json").exists() else {}
    pids[name] = {"pid": p.pid, "create_time": psutil.Process(p.pid).create_time()}
    (DEMO / "pids.json").write_text(json.dumps(pids))
    return p.pid


def up() -> int:
    DEMO.mkdir(parents=True, exist_ok=True)
    try:
        urllib.request.urlopen(API + "/api/v1/regions", timeout=3)
    except OSError:
        print("the API is not running: start it with 'python scripts/py/devstack.py up'")
        return 2
    acct_file = DEMO / "account.json"
    a = Api()
    if acct_file.exists():
        acct = json.loads(acct_file.read_text(encoding="utf-8"))
        st, _ = a.call("POST", "/api/v1/auth/login", {"email": acct["email"], "password": acct["password"]})
        if st != 200:
            print(f"demo login failed ({st}); delete .local/demo to start over")
            return 3
        print("demo company exists; signed in")
    else:
        acct = {"email": f"demo-{secrets.token_hex(3)}@example.com", "password": "Demo " + secrets.token_urlsafe(15), "company": "Demo Security Pvt Ltd"}
        before = set(MAIL.glob("*.eml")) if MAIL.exists() else set()
        st, _ = a.call("POST", "/api/v1/auth/register", {"email": acct["email"], "company_name": acct["company"], "country": "IN", "home_region": "in-mum"})
        assert st == 202, st
        new = []
        for _ in range(50):
            new = sorted(set(MAIL.glob("*.eml")) - before)
            if new:
                break
            time.sleep(0.2)
        msg = email.message_from_bytes(new[-1].read_bytes(), policy=policy.default)
        token = re.search(r"token=([A-Za-z0-9_\-]+)", msg.get_content()).group(1)
        st, body = a.call("POST", "/api/v1/auth/register/complete", {"token": token, "password": acct["password"], "display_name": "Demo Owner"})
        assert st == 201, (st, body)
        acct_file.write_text(json.dumps(acct), encoding="utf-8")
        print(f"registered demo company '{acct['company']}' (login saved in .local/demo/account.json)")

    st, sites = a.call("GET", "/api/v1/sites")
    site = next((s for s in sites["items"] if s["name"] == "Main Gate"), None)
    if site is None:
        st, site = a.call("POST", "/api/v1/sites", {"name": "Main Gate", "country": "IN", "timezone": "Asia/Kolkata", "address": "Plot 12, Industrial Area"})
        assert st == 201, site
        a.call("POST", "/api/v1/sites", {"name": "Warehouse", "country": "IN", "timezone": "Asia/Kolkata"})
    print(f"site: {site['name']}")

    mock_pw = secrets.token_urlsafe(18)
    mock_user = "demoviewer"
    detached("mock-recorder", [str(PY), "-m", "aivision_sim.mock_recorder", "--port", str(MOCK_PORT), "--api-port", str(MOCK_API),
                               "--user", mock_user, "--password-stdin", "--run-dir", str(DEMO / "mock")], stdin_text=mock_pw, extra="simulators/src")
    for _ in range(60):
        try:
            import socket
            socket.create_connection(("127.0.0.77", MOCK_PORT), timeout=0.5).close()
            break
        except OSError:
            time.sleep(0.5)
    time.sleep(3)
    pid = json.loads((DEMO / "pids.json").read_text())["mock-recorder"]["pid"]
    if not psutil.pid_exists(pid):
        print("mock recorder exited; see .local/demo/mock-recorder.log")
        return 4
    print("mock NVR running on 127.0.0.77:10654 (2 channels: main 101, sub 102)")

    if not (EDGE_DATA / "state.json").exists() or '"device_id"' not in (EDGE_DATA / "state.json").read_text(encoding="utf-8"):
        st, code = a.call("POST", f"/api/v1/sites/{site['id']}/edge-pairing-codes")
        p = subprocess.Popen([str(PY), "-m", "aivision_edge", "--data-dir", str(EDGE_DATA), "pair", "--api", API, "--code", code["code"],
                              "--name", "Gate PC"], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             env=env("edge-connector/src"), cwd=str(ROOT))
        match = None
        buf = b""
        while match is None:
            line = p.stdout.readline()
            if not line:
                break
            buf += line
            match = re.search(rb"MATCH CODE:\s+(\d{6})", buf)
        assert match, buf.decode(errors="replace")[-1000:]
        st, dev = a.call("POST", f"/api/v1/edge-pairings/{code['pairing_id']}/confirm", {"match_code": match.group(1).decode()})
        assert st == 201, dev
        p.wait(60)
        print("edge 'Gate PC' paired (6-digit match code confirmed)")
    if not json.loads((EDGE_DATA / "state.json").read_text(encoding="utf-8")).get("recorders"):
        r = edge("recorder", "add", "--host", "127.0.0.77", "--port", str(MOCK_PORT), "--user", mock_user, "--password-stdin",
                 "--adapter", "mock", "--name", "Main NVR", stdin=mock_pw)
        assert r.returncode == 0, r.stdout.decode(errors="replace")[-1500:] + r.stderr.decode(errors="replace")[-1500:]
        print("recorder 'Main NVR' added through the edge (password stored with DPAPI on the edge only)")
    st, cams = a.call("GET", "/api/v1/cameras")
    for c in cams["items"]:
        if not c["forwarding_enabled"]:
            a.call("PATCH", f"/api/v1/cameras/{c['id']}", {"forwarding_enabled": True})
    sub = next((c for c in cams["items"] if c["channel_key"].endswith("102")), None)
    if sub:
        a.call("PUT", f"/api/v1/cameras/{sub['id']}/ai", {"enabled": True, "module_key": "restricted_zone_intrusion",
                                                          "zone": [[0.55, 0.1], [0.95, 0.1], [0.95, 0.9], [0.55, 0.9]], "confidence": 0.5})
    print(f"cameras: {len(cams['items'])} forwarding to the cloud; AI zone intrusion on the sub stream")
    detached("edge-agent", [str(PY), "-m", "aivision_edge", "--data-dir", str(EDGE_DATA), "run"])
    print("edge agent running with the FFmpeg pump; open http://localhost:3100")
    return 0


def down() -> int:
    pids = json.loads((DEMO / "pids.json").read_text()) if (DEMO / "pids.json").exists() else {}
    for name, rec in pids.items():
        try:
            p = psutil.Process(rec["pid"])
            if abs(p.create_time() - rec["create_time"]) > 1:
                continue
            for ch in p.children(recursive=True):
                ch.kill()
            p.kill()
            print(f"stopped {name}")
        except psutil.NoSuchProcess:
            pass
    (DEMO / "pids.json").unlink(missing_ok=True)
    return 0


if __name__ == "__main__":
    sys.exit({"up": up, "down": down}.get(sys.argv[1] if len(sys.argv) > 1 else "", lambda: print(__doc__) or 2)())
