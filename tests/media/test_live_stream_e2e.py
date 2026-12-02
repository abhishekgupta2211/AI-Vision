"""End-to-end live video on this PC (L1, simulated recorder): AC-02/AC-09 subset, ISO-09/ISO-11/ISO-12, MED-02 (WHEP).

Real processes: public API (8000), internal API (8001), media agent (8020), cloud MediaMTX (RTSP 8554, WHEP 8889, ICE UDP
127.0.0.1:8189, API 9997), mock recorder (127.0.0.77:10554, Digest), FFmpeg pump using the publish block the edge gets
from /edge/v1/desired, and Microsoft Edge (headless) playing the camera over WHEP with a view ticket from the API.
Checks: a forwarding camera plays (frames decoded); wrong-path, publish-purpose and garbage tickets are refused;
logging out a second login session kicks only that session's WebRTC viewer within 5 s (D-028); switching forwarding off
kicks the viewer and the publisher within 5 s (MediaRevocation); after an edge is revoked and a replacement edge adopts
the recorder, the revoked edge's publish ticket is refused while the replacement's publishes (assignment epoch).

Run (browser and heavy apps closed):
  scripts\\aiv.ps1 heavy -Label P1-live-e2e -- .local\\.venv\\Scripts\\python.exe -m pytest tests\\media\\test_live_stream_e2e.py -q -s
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import secrets
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT / "contracts" / "src", ROOT / "backend" / "src", ROOT / "media" / "agent" / "src", ROOT / "tests" / "spikes"):
    sys.path.insert(0, str(p))

import media_helpers as mh  # noqa: E402  (proven process and mock-recorder helpers from Phase 0)

from aivision_backend.db import devdb  # noqa: E402
from aivision_backend.db.migrate import migrate  # noqa: E402
from aivision_media_agent.mediamtx import NodeConfig, cloud_config  # noqa: E402

RUN = ROOT / ".local" / "e2e" / "live"
PY = ROOT / ".local" / ".venv" / "Scripts" / "python.exe"
API, INTERNAL, AGENT, MTX_API, WHEP = "http://127.0.0.1:8000", "http://127.0.0.1:8001", "http://127.0.0.1:8020", "http://127.0.0.1:9997", "http://127.0.0.1:8889"
PASS = "e2e passphrase " + secrets.token_hex(4)
STATE: dict = {}


def _env(db: str) -> dict:
    e = dict(os.environ)
    e.update({"PYTHONPATH": os.pathsep.join(str(ROOT / x) for x in ("contracts/src", "backend/src", "media/agent/src")),
              "AIV_ENV": "dev", "AIV_DB_API_DSN": devdb.dsn("app_api", db), "AIV_DB_WORKER_DSN": devdb.dsn("app_worker", db),
              "AIV_MAIL_DIR": str(RUN / "mail"), "AIV_PUBLIC_APP_ORIGIN": WHEP, "AIV_INTERNAL_URL": INTERNAL,
              "AIV_MEDIAMTX_API": MTX_API, "AIV_MEDIA_INGEST_BASE": "rtsp://127.0.0.1:8554"})
    return e


def _uvicorn(name: str, target: str, port: int, env: dict) -> mh.Proc:
    p = mh.Proc(name, [PY, "-m", "uvicorn", "--factory", target, "--host", "127.0.0.1", "--port", str(port), "--log-level", "warning",
                       "--no-proxy-headers"], RUN, env=env)
    assert mh.wait_tcp("127.0.0.1", port, 30, proc=p), f"{name} did not start: {p.stdout_text()[-2000:]}"
    return p


class Api:
    """Browser-API client over real HTTP. Keeps cookies itself: the session cookie is Secure (__Host-), which a real
    browser accepts on http://localhost but urllib's CookieJar refuses over plain HTTP."""

    def __init__(self) -> None:
        self.cookies: dict[str, str] = {}

    def call(self, method: str, path: str, body=None, headers=None):
        from http.cookies import SimpleCookie
        data = None if body is None else json.dumps(body).encode()
        h = {"x-aiv-request": "1", **({"content-type": "application/json"} if body is not None else {}), **(headers or {})}
        if self.cookies:
            h["cookie"] = "; ".join(f"{k}={v}" for k, v in self.cookies.items())
        req = urllib.request.Request(API + path, data=data, method=method, headers=h)
        try:
            r = urllib.request.urlopen(req, timeout=15)
            status, raw, hdrs = r.status, r.read(), r.headers
        except urllib.error.HTTPError as e:
            status, raw, hdrs = e.code, e.read(), e.headers
        for v in hdrs.get_all("set-cookie") or []:
            c = SimpleCookie()
            c.load(v)
            for k, m in c.items():
                self.cookies[k] = m.value
        return status, (json.loads(raw) if raw else None)


@pytest.fixture(scope="module", autouse=True)
def stack():
    RUN.mkdir(parents=True, exist_ok=True)
    devdb.init()
    db = f"aiv_e2e_{secrets.token_hex(3)}"
    asyncio.run(devdb.create_database(db))
    asyncio.run(migrate(devdb.dsn("app_migrator", db)))
    env = _env(db)
    procs = []
    try:
        mh.ensure_synthetic_clip("sub", RUN)
        STATE["mock_user"], STATE["mock_pass"] = "viewer", secrets.token_urlsafe(12)
        procs.append(mh.start_mediamtx("mock", mh.mock_recorder_config(STATE["mock_user"], STATE["mock_pass"], RUN / "mock.log", api_address=None),
                                       RUN, wait_addr=(mh.MOCK_HOST, mh.MOCK_PORT)))
        procs.append(_uvicorn("api", "aivision_backend.api.app:create_app", 8000, env))
        procs.append(_uvicorn("internal", "aivision_backend.internal.app:create_app", 8001, env))
        procs.append(_uvicorn("agent", "aivision_media_agent.app:create_app", 8020, env))
        node = NodeConfig(allow_origins=(WHEP,))
        procs.append(mh.start_mediamtx("cloud", cloud_config(node, RUN / "cloud.log"), RUN, wait_addr=("127.0.0.1", 8554)))
        STATE["procs"] = procs
        yield
    finally:
        for p in reversed(procs + STATE.get("extra", [])):
            p.stop()
        asyncio.run(devdb.drop_database(db))


def _pair_edge(a: Api, site_id: str, name: str = "Edge") -> tuple[Api, dict, str]:
    from aivision_backend.core import security
    code = a.call("POST", f"/api/v1/sites/{site_id}/edge-pairing-codes")[1]
    secret = security.new_token()
    e = Api()
    start = e.call("POST", "/edge/v1/pairing/start", {"code": code["code"], "device_name": name, "device_secret_sha256": security.token_hash(secret).hex()})[1]
    dev = a.call("POST", f"/api/v1/edge-pairings/{start['pairing_id']}/confirm", {"match_code": start["match_code"]})[1]
    tok = e.call("POST", "/edge/v1/oauth/token", {"device_id": dev["id"], "device_secret": secret})[1]["access_token"]
    return e, {"authorization": f"Bearer {tok}"}, dev["id"]


def _setup_camera() -> dict:
    a = Api()
    email_addr = f"live-{secrets.token_hex(3)}@example.com"
    assert a.call("POST", "/api/v1/auth/register", {"email": email_addr, "company_name": "Live Co", "country": "IN", "home_region": "in-mum"})[0] == 202
    import email
    from email import policy
    msg = email.message_from_bytes(sorted((RUN / "mail").glob("*.eml"))[-1].read_bytes(), policy=policy.default)
    token = re.search(r"token=([A-Za-z0-9_\-]+)", msg.get_content()).group(1)
    assert a.call("POST", "/api/v1/auth/register/complete", {"token": token, "password": PASS, "display_name": "Owner"})[0] == 201
    st, site = a.call("POST", "/api/v1/sites", {"name": "Gate", "country": "IN", "timezone": "Asia/Kolkata"})
    assert st == 201
    e, h, edge_id = _pair_edge(a, site["id"])
    rec = e.call("POST", "/edge/v1/recorders", {"device_uid": "mock-1", "name": "Mock NVR", "adapter_key": "mock", "host": mh.MOCK_HOST, "port": mh.MOCK_PORT}, h)[1]
    cam = e.call("POST", f"/edge/v1/recorders/{rec['id']}/channels", {"channels": [{"channel_key": "102", "name": "Gate cam", "source_path": "Streaming/Channels/102"}]}, h)[1]["ids"][0]
    assert a.call("PATCH", f"/api/v1/cameras/{cam}", {"forwarding_enabled": True})[0] == 200
    desired = e.call("GET", "/edge/v1/desired", headers=h)[1]
    pub = desired["recorders"][0]["channels"][0]["publish"]
    return {"api": a, "edge": e, "edge_headers": h, "camera_id": cam, "publish": pub, "path": pub["url"].rsplit("/", 1)[1],
            "email": email_addr, "site_id": site["id"], "edge_id": edge_id}


def _pump(pub: dict, name: str = "pump") -> mh.Proc:
    src = f"rtsp://{STATE['mock_user']}:{STATE['mock_pass']}@{mh.MOCK_HOST}:{mh.MOCK_PORT}/Streaming/Channels/102"
    host = pub["url"].split("://", 1)[1]
    dest = f"rtsp://{pub['user']}:{pub['ticket']}@{host}"
    p = mh.start_ffmpeg(name, ["-loglevel", "warning", "-rtsp_transport", "tcp", "-i", src, "-map", "0:v:0", "-an", "-c", "copy",
                               "-f", "rtsp", "-rtsp_transport", "tcp", dest], RUN)
    STATE.setdefault("extra", []).append(p)
    return p


def _wait_ready(path: str, timeout: float = 30) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline and not ((_path_info(path) or {}).get("ready")):
        time.sleep(0.5)
    return bool((_path_info(path) or {}).get("ready"))


def _readers(path: str) -> int:
    return len((_path_info(path) or {}).get("readers") or [])


def _path_info(path: str) -> dict | None:
    try:
        return mh.api_get(MTX_API, f"/v3/paths/get/{path}")
    except Exception:
        return None


WHEP_JS = """async (a) => {
  const pc = new RTCPeerConnection({iceServers: []});
  pc.addTransceiver('video', {direction: 'recvonly'});
  const v = document.createElement('video'); v.muted = true; v.autoplay = true; v.playsInline = true; document.body.appendChild(v);
  window.__frames = 0; window.__pc = pc;
  pc.ontrack = (e) => { v.srcObject = e.streams[0] || new MediaStream([e.track]);
    const cb = () => { window.__frames++; v.requestVideoFrameCallback(cb); }; v.requestVideoFrameCallback(cb); };
  await pc.setLocalDescription(await pc.createOffer());
  await new Promise(r => { if (pc.iceGatheringState === 'complete') return r();
    pc.onicegatheringstatechange = () => { if (pc.iceGatheringState === 'complete') r(); }; setTimeout(r, 3000); });
  const res = await fetch(a.url, {method: 'POST', headers: {'Content-Type': 'application/sdp', 'Authorization': 'Bearer ' + a.token}, body: pc.localDescription.sdp});
  if (res.status !== 201) return {status: res.status};
  await pc.setRemoteDescription({type: 'answer', sdp: await res.text()});
  return {status: 201};
}"""


def _whep_status(url: str, token: str) -> int:
    req = urllib.request.Request(url, data=b"v=0\r\n", method="POST", headers={"Content-Type": "application/sdp", "Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code


def test_live_view_plays_and_revocation_kicks_within_5s():
    from playwright.sync_api import sync_playwright

    cam = _setup_camera()
    time.sleep(2.5)  # one agent sync so the path is known to the hook
    pump = _pump(cam["publish"])
    deadline = time.time() + 30
    while time.time() < deadline and not ((_path_info(cam["path"]) or {}).get("ready")):
        time.sleep(0.5)
    assert (_path_info(cam["path"]) or {}).get("ready"), f"publish did not arrive: {pump.stdout_text()[-1500:]}"

    st, view = cam["api"].call("POST", f"/api/v1/cameras/{cam['camera_id']}/viewer-sessions")
    assert st == 201
    whep_url = WHEP + view["whep_url"].removeprefix("/media")

    # refused tickets: garbage, a publish ticket, a view ticket for another path
    assert _whep_status(whep_url, "garbage") in (401, 403)
    assert _whep_status(whep_url, cam["publish"]["ticket"]) in (401, 403)
    assert _whep_status(WHEP + "/sother000000000000000000/whep", view["token"]) in (401, 403, 404)

    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="msedge", headless=True)
        try:
            page = browser.new_page()
            page.goto(WHEP + "/", wait_until="commit")  # same origin as WHEP: no CORS preflight, no local-network prompt
            page.set_content("<html><body></body></html>")
            t0 = time.time()
            r = page.evaluate(WHEP_JS, {"url": whep_url, "token": view["token"]})
            assert r["status"] == 201, r
            page.wait_for_function("window.__frames > 30", timeout=20000)
            first_frames_s = time.time() - t0
            frames = page.evaluate("window.__frames")
            readers = _readers(cam["path"])
            assert readers >= 1

            # D-028: logging out a second login session of the same user ends that session's viewer; the agent kicks
            # exactly that WebRTC reader (a session-level kick, so the hook id must match MediaMTX's session id)
            other = Api()
            assert other.call("POST", "/api/v1/auth/login", {"email": cam["email"], "password": PASS})[0] == 200
            st2, view2 = other.call("POST", f"/api/v1/cameras/{cam['camera_id']}/viewer-sessions")
            assert st2 == 201
            page2 = browser.new_page()
            page2.goto(WHEP + "/", wait_until="commit")
            page2.set_content("<html><body></body></html>")
            assert page2.evaluate(WHEP_JS, {"url": whep_url, "token": view2["token"]})["status"] == 201
            page2.wait_for_function("window.__frames > 10", timeout=20000)
            assert _readers(cam["path"]) == readers + 1
            t_lo = time.time()
            assert other.call("POST", "/api/v1/auth/logout")[0] == 204
            logout_kick_s = None
            while time.time() - t_lo < 10:
                if _readers(cam["path"]) == readers:
                    logout_kick_s = time.time() - t_lo
                    break
                time.sleep(0.2)
            assert logout_kick_s is not None and logout_kick_s <= 5.0, (logout_kick_s, _path_info(cam["path"]))
            assert (_path_info(cam["path"]) or {}).get("ready")              # the publisher and the first viewer stay
            f2, f1 = page2.evaluate("window.__frames"), page.evaluate("window.__frames")
            time.sleep(2)
            assert page2.evaluate("window.__frames") - f2 < 5 and page.evaluate("window.__frames") - f1 > 10
            assert _whep_status(whep_url, view2["token"]) in (401, 403)        # the logged-out session's ticket opens nothing
            page2.close()

            # MediaRevocation: forwarding off -> viewer and publisher kicked within 5 s
            t_off = time.time()
            assert cam["api"].call("PATCH", f"/api/v1/cameras/{cam['camera_id']}", {"forwarding_enabled": False})[0] == 200
            kicked_at = None
            while time.time() - t_off < 10:
                info = _path_info(cam["path"])
                if not info or (not info.get("ready") and not (info.get("readers") or [])):
                    kicked_at = time.time()
                    break
                time.sleep(0.2)
            assert kicked_at is not None, f"not kicked: {json.dumps(_path_info(cam['path']))[:500]}"
            kick_s = kicked_at - t_off
            assert kick_s <= 5.0, kick_s
            frames_at_kick = page.evaluate("window.__frames")
            time.sleep(2)
            assert page.evaluate("window.__frames") - frames_at_kick < 5  # playback stopped
            # the old view ticket cannot start a new session once the camera stopped forwarding
            assert _whep_status(whep_url, view["token"]) in (401, 403, 404)
        finally:
            browser.close()
    assert pump.wait(15) is not None  # the kicked publisher exits
    agent = json.loads(urllib.request.urlopen(AGENT + "/healthz", timeout=5).read())
    print(json.dumps({"first_frames_s": round(first_frames_s, 2), "frames": frames, "kick_s": round(kick_s, 2),
                      "logout_kick_s": round(logout_kick_s, 2),
                      "hook_p99_ms": agent["hook_p99_ms"], "hook_calls": agent["hook_calls"], "kicks": agent["kicks"]}))
    assert agent["hook_p99_ms"] is not None and agent["hook_p99_ms"] < 25  # D-232 PC L1 bound


def test_ai_worker_runs_real_inference_on_the_live_stream():
    """D-193 subset: RTSP -> edge pump -> cloud -> AI worker with real YOLOX-Tiny inference (OpenVINO). The scene is the
    synthetic test pattern (no person), so the counters must rise while no event is created (empty scene gives 0 events).
    A real person-detection run needs the approved evaluation clips (Table B, owner decision C-8)."""
    cam = _setup_camera()
    time.sleep(2.5)
    _pump(cam["publish"], name="pump-ai")
    deadline = time.time() + 30
    while time.time() < deadline and not ((_path_info(cam["path"]) or {}).get("ready")):
        time.sleep(0.5)
    assert (_path_info(cam["path"]) or {}).get("ready")
    zone = [[0.5, 0.0], [1.0, 0.0], [1.0, 1.0], [0.5, 1.0]]
    st, cfg = cam["api"].call("PUT", f"/api/v1/cameras/{cam['camera_id']}/ai", {"enabled": True, "module_key": "restricted_zone_intrusion", "zone": zone})
    assert st == 200 and cfg["config_version"] == 1
    stats_file = RUN / "ai-stats.json"
    stats_file.unlink(missing_ok=True)
    keys = json.loads((ROOT / ".local" / "secrets" / "keys.json").read_text(encoding="utf-8"))
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(str(ROOT / x) for x in ("contracts/src", "ai-engine/src")),
           "AIV_INTERNAL_URL": INTERNAL, "AIV_INTERNAL_TOKEN": keys["svc_ai_worker"]}  # the worker's own service token
    # the worker's single-instance lock is a fixed path (.local/ai/worker.lock): a running dev worker would make it exit 3
    sys.path.insert(0, str(ROOT / "scripts" / "py"))
    import devstack  # noqa: E402
    if devstack.ai_worker_lock_held():
        pytest.fail("a dev AI worker holds .local/ai/worker.lock; stop it first (python scripts/py/devstack.py down)")
    worker = mh.Proc("ai-worker", [PY, "-m", "aivision_ai.worker", "--fps", "3", "--poll", "2", "--stats-file", stats_file], RUN, env=env)
    STATE.setdefault("extra", []).append(worker)
    stats = {}
    deadline = time.time() + 60
    while time.time() < deadline:
        time.sleep(1)
        if stats_file.exists():
            try:
                stats = json.loads(stats_file.read_text(encoding="utf-8"))
            except ValueError:
                continue
            cs = stats.get("cameras", {}).get(cam["camera_id"], {})
            if cs.get("analysed", 0) >= 30:
                break
    assert worker.alive(), worker.stdout_text()[-2000:]
    cs = stats.get("cameras", {}).get(cam["camera_id"], {})
    assert cs.get("frames_in", 0) >= 60 and cs.get("analysed", 0) >= 30, stats
    assert stats["model_sha256"] == "427cc366d34e27ff7a03e2899b5e3671425c262ea2291f88bb942bc1cc70b0f7"
    assert stats["inferences"] >= 33 and stats["infer_ms_p50"] is not None
    assert stats["events_posted"] == 0 and stats["event_errors"] == 0
    assert cam["api"].call("GET", "/api/v1/events")[1]["items"] == []
    # switching AI off removes the camera from the worker within one poll
    cam["api"].call("PUT", f"/api/v1/cameras/{cam['camera_id']}/ai", {"enabled": False, "module_key": "restricted_zone_intrusion", "zone": zone})
    time.sleep(5)
    after = json.loads(stats_file.read_text(encoding="utf-8"))
    assert cam["camera_id"] not in after.get("cameras", {})
    print(json.dumps({"ai_frames_in": cs["frames_in"], "ai_analysed": cs["analysed"], "infer_ms_p50": stats["infer_ms_p50"],
                      "infer_ms_p95": stats["infer_ms_p95"], "events": stats["events_posted"]}))


def test_revoked_edge_ticket_is_refused_after_the_recorder_is_readopted():
    """AUTHZ-2/ACI-04/MAO-3 on the real media plane: revoking edge A kicks its publisher; edge B adopts the same recorder
    (same camera, same media path); A's old 24 h publish ticket is then refused by the hook (bound to edge A and an
    older publish epoch) while B's ticket publishes."""
    cam = _setup_camera()
    time.sleep(2.5)
    pump_a = _pump(cam["publish"], name="pump-edge-a")
    assert _wait_ready(cam["path"]), f"publish did not arrive: {pump_a.stdout_text()[-1500:]}"
    a = cam["api"]
    t0 = time.time()
    assert a.call("POST", f"/api/v1/edges/{cam['edge_id']}/revoke")[0] == 200
    revoke_kick_s = None
    while time.time() - t0 < 10:
        if not (_path_info(cam["path"]) or {}).get("ready"):
            revoke_kick_s = time.time() - t0
            break
        time.sleep(0.2)
    assert revoke_kick_s is not None and revoke_kick_s <= 5.0, revoke_kick_s
    assert pump_a.wait(15) is not None

    edge_b, hb, _ = _pair_edge(a, cam["site_id"], "Edge B")
    st, rec = edge_b.call("POST", "/edge/v1/recorders", {"device_uid": "mock-1", "name": "Mock NVR", "adapter_key": "mock",
                                                         "host": mh.MOCK_HOST, "port": mh.MOCK_PORT}, hb)
    assert st == 200 and rec["created"] is False
    ids = edge_b.call("POST", f"/edge/v1/recorders/{rec['id']}/channels",
                      {"channels": [{"channel_key": "102", "name": "Gate cam", "source_path": "Streaming/Channels/102"}]}, hb)[1]["ids"]
    assert ids == [cam["camera_id"]]
    pub_b = edge_b.call("GET", "/edge/v1/desired", headers=hb)[1]["recorders"][0]["channels"][0]["publish"]
    assert pub_b["url"] == cam["publish"]["url"] and pub_b["ticket"] != cam["publish"]["ticket"]
    time.sleep(2.5)  # one agent sync: the path is publishable again, now bound to edge B and a newer epoch

    stale = _pump(cam["publish"], name="pump-revoked-edge")
    assert stale.wait(30) is not None, "the revoked edge's ticket was not refused"
    assert not (_path_info(cam["path"]) or {}).get("ready")
    agent = next(p for p in STATE["procs"] if p.name == "agent")
    agent_log = agent.stdout_text() + agent.stderr_text()
    assert f"deny publish rtsp {cam['path']}: ticket: " in agent_log   # refused for its binding, not for a missing path

    pump_b = _pump(pub_b, name="pump-edge-b")
    assert _wait_ready(cam["path"]), f"replacement edge could not publish: {pump_b.stdout_text()[-1500:]}"
    pump_b.stop()
    print(json.dumps({"revoke_kick_s": round(revoke_kick_s, 2), "stale_ticket_refused": True, "replacement_publishes": True}))
