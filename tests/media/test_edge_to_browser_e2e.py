"""Edge to browser, end to end, with the real Edge Connector (AC-02/AC-08/AC-09/AC-19 subset, L1, simulated recorder).

mock recorder (aivision_sim, 127.0.0.77:10754, Digest) -> Edge Connector CLI as separate processes: 'pair' (match code
confirmed through the API), 'recorder add' (password via stdin, one canary), 'run' with the FFmpeg pump -> cloud MediaMTX
(publish ticket from desired state, checked by the media agent hook) -> Microsoft Edge over WHEP with a view ticket.
Then the edge is revoked in the dashboard: the publisher and the viewer are kicked and the agent stops.

Run (browser and heavy apps closed):
  scripts\\aiv.ps1 heavy -Label P1-edge-browser -- .local\\.venv\\Scripts\\python.exe -m pytest tests\\media\\test_edge_to_browser_e2e.py -q -s
"""
from __future__ import annotations

import email
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import time
from email import policy
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "simulators" / "src"))
from test_live_stream_e2e import (  # noqa: E402,F401  (stack is an autouse module fixture)
    API, MTX_API, PY, ROOT, RUN, WHEP, WHEP_JS, Api, _path_info, mh, stack,
)

EDGE_RUN = RUN / "edge-browser"
DATA_DIR = EDGE_RUN / "edge-data"
MOCK_PORT, MOCK_API_PORT = 10754, 10798
PASS = "edge e2e passphrase " + secrets.token_hex(4)


def edge_env() -> dict:
    return {**os.environ, "PYTHONPATH": str(ROOT / "edge-connector" / "src"), "PYTHONUNBUFFERED": "1"}


def edge_cmd(*args: str) -> list[str]:
    return [str(PY), "-m", "aivision_edge", "--data-dir", str(DATA_DIR), *args]


def _register(a: Api) -> None:
    mail_before = set((RUN / "mail").glob("*.eml")) if (RUN / "mail").exists() else set()
    em = f"edge-e2e-{secrets.token_hex(3)}@example.com"
    assert a.call("POST", "/api/v1/auth/register", {"email": em, "company_name": "Edge E2E", "country": "IN", "home_region": "in-mum"})[0] == 202
    new = sorted(set((RUN / "mail").glob("*.eml")) - mail_before)
    msg = email.message_from_bytes(new[-1].read_bytes(), policy=policy.default)
    token = re.search(r"token=([A-Za-z0-9_\-]+)", msg.get_content()).group(1)
    assert a.call("POST", "/api/v1/auth/register/complete", {"token": token, "password": PASS, "display_name": "Owner"})[0] == 201


def test_real_edge_connector_streams_to_the_browser_and_revocation_stops_it():
    from aivision_sim.mock_recorder import MockRecorder
    from playwright.sync_api import sync_playwright

    shutil.rmtree(EDGE_RUN, ignore_errors=True)
    EDGE_RUN.mkdir(parents=True)
    procs: list[mh.Proc] = []
    mock = MockRecorder(MOCK_PORT, api_port=MOCK_API_PORT, run_dir=EDGE_RUN / "mock").start()
    try:
        a = Api()
        _register(a)
        st, site = a.call("POST", "/api/v1/sites", {"name": "Edge site", "country": "IN", "timezone": "Asia/Kolkata"})
        assert st == 201
        st, code = a.call("POST", f"/api/v1/sites/{site['id']}/edge-pairing-codes")
        assert st == 201

        # 1. pair with the CLI; confirm the match code it prints
        pair = mh.Proc("edge-pair", edge_cmd("pair", "--api", API, "--code", code["code"], "--name", "Shop PC"), EDGE_RUN, env=edge_env())
        procs.append(pair)
        m = None
        for _ in range(100):
            m = re.search(r"MATCH CODE:\s+(\d{6})", pair.out_path.read_text(encoding="utf-8", errors="replace"))
            if m:
                break
            time.sleep(0.3)
        assert m, pair.err_path.read_text(encoding="utf-8", errors="replace")[-2000:]
        st, dev = a.call("POST", f"/api/v1/edge-pairings/{code['pairing_id']}/confirm", {"match_code": m.group(1)})
        assert st == 201, dev
        assert pair.wait(30) == 0

        # 2. add the mock recorder with the CLI (password via stdin, never on a command line)
        add = subprocess.run(edge_cmd("recorder", "add", "--host", mock.host, "--port", str(mock.port), "--user", mock.user, "--password-stdin",
                                      "--adapter", "mock", "--name", "Mock NVR"), input=mock.password.encode(), env=edge_env(),
                             cwd=str(ROOT), capture_output=True, timeout=120)
        assert add.returncode == 0, add.stderr.decode(errors="replace")[-2000:]
        st, cams = a.call("GET", "/api/v1/cameras")
        assert st == 200 and len(cams["items"]) == 2, cams
        sub = next(c for c in cams["items"] if c["channel_key"].endswith("102"))
        assert a.call("PATCH", f"/api/v1/cameras/{sub['id']}", {"forwarding_enabled": True})[0] == 200

        # 3. run the agent with the FFmpeg pump; the camera must arrive at the cloud node on its own
        agent = mh.Proc("edge-run", edge_cmd("run"), EDGE_RUN, env=edge_env())
        procs.append(agent)
        st, view = a.call("POST", f"/api/v1/cameras/{sub['id']}/viewer-sessions")
        assert st == 201, view
        path = view["whep_url"].split("/")[2]
        t0 = time.time()
        while time.time() - t0 < 60 and not (_path_info(path) or {}).get("ready"):
            time.sleep(0.5)
        arrive_s = time.time() - t0
        assert (_path_info(path) or {}).get("ready"), agent.err_path.read_text(encoding="utf-8", errors="replace")[-3000:]
        st, edge = a.call("GET", f"/api/v1/edges/{dev['id']}")
        assert edge["connection"] == "online"

        whep_url = WHEP + view["whep_url"].removeprefix("/media")
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="msedge", headless=True)
            try:
                page = browser.new_page()
                page.goto(WHEP + "/", wait_until="commit")
                page.set_content("<html><body></body></html>")
                r = page.evaluate(WHEP_JS, {"url": whep_url, "token": view["token"]})
                assert r["status"] == 201, r
                page.wait_for_function("window.__frames > 30", timeout=25000)
                frames = page.evaluate("window.__frames")

                # 4. revoke the edge in the dashboard: publisher and viewer are kicked, the agent stops
                t_rev = time.time()
                st, rv = a.call("POST", f"/api/v1/edges/{dev['id']}/revoke")
                assert st == 200 and rv["status"] == "revoked", rv
                kicked = None
                while time.time() - t_rev < 15:
                    info = _path_info(path)
                    if not info or (not info.get("ready") and not (info.get("readers") or [])):
                        kicked = time.time() - t_rev
                        break
                    time.sleep(0.2)
                assert kicked is not None and kicked <= 5.0, (kicked, json.dumps(_path_info(path))[:400])
                f_at = page.evaluate("window.__frames")
                time.sleep(2)
                assert page.evaluate("window.__frames") - f_at < 5
            finally:
                browser.close()
        rc = agent.wait(60)  # the agent learns of the revocation at its next cloud call and stops
        assert rc is not None and rc != 0, "agent did not stop after revocation"
        logs = b"".join(p.read_bytes() for p in DATA_DIR.rglob("*") if p.is_file() and p.suffix in (".jsonl", ".log"))
        assert mock.password.encode() not in logs  # recorder password never logged
        assert b"c1.publish." not in logs or b"c1.publish.<redacted>" in logs
        print(json.dumps({"arrive_s": round(arrive_s, 1), "frames": frames, "kick_after_revoke_s": round(kicked, 2), "agent_exit": rc}))
    finally:
        for p in reversed(procs):
            p.stop()
        mock.stop()

