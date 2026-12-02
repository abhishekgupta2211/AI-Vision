"""Heavy integration: real API process + isolated PostgreSQL database + mock recorder + the connector CLI as subprocesses.

Flow: register a tenant and a site through the browser API -> pairing code -> 'pair' (match code read from its output
and confirmed through the API) -> 'recorder add' against the mock recorder (password on stdin) -> the cloud lists the
recorder and its 2 channels -> a wrong password elsewhere makes exactly one credentialed attempt -> 'run' for ~25 s:
edge online with reported recorder state, recorder online -> forwarding toggled in the API reaches the Forwarder ->
revocation (fresh login satisfies re-auth) stops the agent with exit code 3 -> pairing again with a new code moves the
recorder (same cloud id, same cameras) to the new device without errors or retries. Every process is stopped at the end,
and the MediaMTX processes the module started are verified gone by PID.

Run: AIV_EDGE_HEAVY=1 scripts/aiv.ps1 heavy -Label edge-it -- python -m pytest tests/edge/test_edge_heavy_integration.py
"""
from __future__ import annotations

import asyncio
import email
import email.policy
import json
import os
import re
import secrets
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import psutil
import pytest

pytestmark = pytest.mark.heavy

ROOT = Path(__file__).resolve().parents[2]
PY = sys.executable
API_PORT = 8200
API = f"http://127.0.0.1:{API_PORT}"
MOCK_A = (10654, 10697)
MOCK_B = (10656, 10698)
RUN = ROOT / ".local" / "edge-it"
S: dict = {}


# ---------------------------------------------------------------------------------------------------------------- helpers
class Browser:
    """Browser API client: cookie session (__Host-aiv_sid kept by hand, as urllib refuses Secure cookies on http) and the
    X-AIV-Request header on every unsafe method."""

    def __init__(self) -> None:
        self.cookie: str | None = None
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def call(self, method: str, path: str, body: dict | None = None) -> tuple[int, dict | None]:
        headers = {"Accept": "application/json"}
        data = None
        if method in ("POST", "PATCH", "PUT", "DELETE"):
            headers["X-AIV-Request"] = "1"
        if body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        if self.cookie:
            headers["Cookie"] = f"__Host-aiv_sid={self.cookie}"
        req = urllib.request.Request(API + "/api/v1" + path, data=data, method=method, headers=headers)
        try:
            with self.opener.open(req, timeout=20) as r:
                status, raw, hdrs = r.status, r.read(), r.headers
        except urllib.error.HTTPError as e:
            status, raw, hdrs = e.code, e.read(), e.headers
        for sc in hdrs.get_all("Set-Cookie") or []:
            m = re.match(r"__Host-aiv_sid=([^;]*)", sc)
            if m:
                self.cookie = m.group(1) or None
        return status, (json.loads(raw) if raw else None)


def edge_env() -> dict:
    return {**os.environ, "PYTHONPATH": os.pathsep.join([str(ROOT / "edge-connector" / "src")]), "PYTHONUNBUFFERED": "1"}


def edge_cmd(*args: str) -> list[str]:
    return [PY, "-m", "aivision_edge", "--data-dir", str(S["dd"]), *args]


class Proc:
    def __init__(self, name: str, args: list[str], env: dict) -> None:
        RUN.mkdir(parents=True, exist_ok=True)
        self.out_path, self.err_path = RUN / f"{name}.out.log", RUN / f"{name}.err.log"
        self._o, self._e = open(self.out_path, "wb"), open(self.err_path, "wb")
        self.p = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=self._o, stderr=self._e, env=env, cwd=str(ROOT))

    def out(self) -> str:
        return self.out_path.read_text(encoding="utf-8", errors="replace")

    def err(self) -> str:
        return self.err_path.read_text(encoding="utf-8", errors="replace")

    def stop(self) -> int | None:
        if self.p.poll() is None:
            try:
                for k in psutil.Process(self.p.pid).children(recursive=True):
                    k.kill()
            except psutil.Error:
                pass
            self.p.kill()
            self.p.wait(15)
        for f in (self._o, self._e):
            f.close()
        return self.p.returncode


def run_short(name: str, args: list[str], stdin_text: str | None = None, timeout: float = 120) -> tuple[int, str, str]:
    RUN.mkdir(parents=True, exist_ok=True)
    o, e = RUN / f"{name}.out.log", RUN / f"{name}.err.log"
    with open(o, "wb") as fo, open(e, "wb") as fe:
        r = subprocess.run(args, input=(stdin_text.encode() if stdin_text is not None else None),
                           stdin=None if stdin_text is not None else subprocess.DEVNULL, stdout=fo, stderr=fe,
                           env=edge_env(), cwd=str(ROOT), timeout=timeout)
    return r.returncode, o.read_text(encoding="utf-8", errors="replace"), e.read_text(encoding="utf-8", errors="replace")


def wait_for(fn, timeout: float, every: float = 1.0):
    end = time.monotonic() + timeout
    last = None
    while time.monotonic() < end:
        last = fn()
        if last:
            return last
        time.sleep(every)
    return last


def port_free(host: str, port: int) -> bool:
    try:
        with socket.create_connection((host, port), timeout=0.5):
            return False
    except OSError:
        return True


def proc_ident(pid: int) -> tuple[int, float]:
    return pid, psutil.Process(pid).create_time()


def proc_gone(ident: tuple[int, float]) -> bool:
    try:
        return psutil.Process(ident[0]).create_time() != ident[1]  # the PID was reused by an unrelated process
    except psutil.NoSuchProcess:
        return True


def start_mock(port: int, api_port: int, name: str):
    from aivision_sim.mock_recorder import MockRecorder
    rec = MockRecorder(port, api_port=api_port, log_level="debug", run_dir=RUN / name)
    rec.start()
    S["mocks"].append(rec)
    S["mock_procs"].append(proc_ident(rec.proc.pid))
    return rec


def pair_device(name: str) -> dict:
    """Create a pairing code, run 'pair', confirm the printed match code through the API; returns the new device."""
    b = S["browser"]
    st, code = b.call("POST", f"/sites/{S['site']['id']}/edge-pairing-codes")
    assert st == 201 and re.fullmatch(r"[0-9A-Z]{4}-[0-9A-Z]{4}", code["code"])
    pair = Proc(f"pair-{name.replace(' ', '-')}", edge_cmd("pair", "--api", API, "--code", code["code"], "--name", name), edge_env())
    S["procs"].append(pair)
    m = wait_for(lambda: re.search(r"MATCH CODE:\s+(\d{6})", pair.out()), 30, 0.3)
    assert m, f"no match code printed: {pair.out()} {pair.err()}"
    st, pend = b.call("GET", "/edge-pairings")
    item = next(i for i in pend["items"] if i["id"] == code["pairing_id"])
    assert item["status"] == "claimed" and item["device_name"] == name
    st, dev = b.call("POST", f"/edge-pairings/{code['pairing_id']}/confirm", {"match_code": m.group(1), "name": name})
    assert st == 201 and dev["status"] == "active", dev
    rc = pair.p.wait(timeout=30)
    assert rc == 0, pair.out() + pair.err()
    assert f"Paired. Device {dev['id']}" in pair.out()
    raw = b"".join(p.read_bytes() for p in S["dd"].rglob("*") if p.is_file() and p.suffix == ".jsonl")
    assert not re.search(rb"(?<![0-9A-Za-z])" + m.group(1).encode() + rb"(?![0-9A-Za-z])", raw)  # the match code is never logged
    return dev


def agent_events(event: str) -> list[dict]:
    f = S["dd"] / "logs" / "edge.jsonl"
    if not f.exists():
        return []
    out = []
    for line in f.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if d.get("event") == event:
            out.append(d)
    return out


# ---------------------------------------------------------------------------------------------------------------- fixture
@pytest.fixture(scope="module", autouse=True)
def stack(tmp_path_factory):
    from aivision_backend.db import devdb
    from aivision_backend.db.migrate import migrate

    assert port_free("127.0.0.1", API_PORT), f"port {API_PORT} is in use"
    devdb.start()
    name = f"aiv_edge_it_{secrets.token_hex(4)}"
    asyncio.run(devdb.create_database(name))
    procs: list[Proc] = []
    mocks: list = []
    S.update({"db": name, "mail": tmp_path_factory.mktemp("mail"), "dd": tmp_path_factory.mktemp("edge") / "data",
              "procs": procs, "mocks": mocks, "mock_procs": []})
    try:
        asyncio.run(migrate(devdb.dsn("app_migrator", name)))
        env = {**os.environ, "PYTHONPATH": os.pathsep.join([str(ROOT / "contracts" / "src"), str(ROOT / "backend" / "src")]),
               "AIV_ENV": "dev", "AIV_MAIL_DIR": str(S["mail"]), "AIV_PUBLIC_APP_ORIGIN": "https://app.localhost:8443",
               "AIV_DB_API_DSN": devdb.dsn("app_api", name)}
        api = Proc("api", [PY, "-m", "uvicorn", "--factory", "aivision_backend.api.app:create_app", "--host", "127.0.0.1",
                           "--port", str(API_PORT), "--no-access-log", "--no-proxy-headers"], env)
        procs.append(api)

        def healthy():
            try:
                with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(API + "/healthz", timeout=2) as r:
                    return r.status == 200
            except OSError:
                return api.p.poll() is not None and "exited"
        assert wait_for(healthy, 40, 0.5) is True, f"API did not start: {api.err()[-1500:]}"
        S["mock"] = start_mock(MOCK_A[0], MOCK_A[1], "mock-a")
        yield
    finally:
        for p in reversed(procs):
            p.stop()
        for m in mocks:
            m.stop()
        asyncio.run(devdb.drop_database(name))


# ---------------------------------------------------------------------------------------------------------------- tests
def test_01_register_tenant_and_site():
    b = Browser()
    S["email"] = f"owner-{secrets.token_hex(4)}@example.com"
    S["tenant_pw"] = secrets.token_urlsafe(18)
    st, _ = b.call("POST", "/auth/register", {"email": S["email"], "company_name": f"Edge IT {secrets.token_hex(3)}",
                                              "country": "IN", "home_region": "in-mum"})
    assert st == 202

    def token():
        for f in sorted(Path(S["mail"]).glob("*.eml")):
            msg = email.message_from_bytes(f.read_bytes(), policy=email.policy.default)
            if msg["To"] == S["email"]:
                m = re.search(r"token=([A-Za-z0-9_\-]+)", msg.get_content())
                if m:
                    return m.group(1)
        return None
    tok = wait_for(token, 10, 0.3)
    assert tok, "no registration mail"
    st, _ = b.call("POST", "/auth/register/complete", {"token": tok, "password": S["tenant_pw"], "display_name": "Owner"})
    assert st == 201 and b.cookie
    st, site = b.call("POST", "/sites", {"name": "Store 1", "country": "IN", "timezone": "Asia/Kolkata"})
    assert st == 201, site
    S["browser"], S["site"] = b, site


def test_02_pair_with_cli_and_confirm_match_code():
    b = S["browser"]
    dev = pair_device("Store PC")
    S["device"] = dev
    st, edges = b.call("GET", "/edges")
    assert [e["id"] for e in edges["items"]] == [dev["id"]]
    from aivision_edge.vault import SecretVault
    v = SecretVault(S["dd"] / "vault.json", S["dd"] / "install.key")
    secret = v.get("device_secret")
    assert secret and len(secret) >= 43
    S["device_secret"] = secret
    raw = b"".join(p.read_bytes() for p in S["dd"].rglob("*") if p.is_file())
    assert secret.encode() not in raw
    rc, out, _ = run_short("status-paired", edge_cmd("status", "--json"))
    doc = json.loads(out)
    assert rc == 0 and doc["paired"] and doc["device_id"] == dev["id"] and doc["site_id"] == S["site"]["id"]


def test_03_recorder_add_registers_recorder_and_two_channels():
    rec = S["mock"]
    rc, out, err = run_short("recorder-add", edge_cmd("recorder", "add", "--host", rec.host, "--port", str(rec.port), "--user", rec.user,
                                                      "--password-stdin", "--adapter", "mock", "--name", "Mock NVR A"),
                             stdin_text=rec.password + "\n", timeout=180)
    assert rc == 0, out + err
    assert rec.password not in out + err
    st, recs = S["browser"].call("GET", "/recorders")
    assert st == 200 and len(recs["items"]) == 1
    r = recs["items"][0]
    assert (r["name"], r["adapter_key"], r["host"], r["port"], r["edge_device_id"]) == ("Mock NVR A", "mock", "127.0.0.77", rec.port, S["device"]["id"])
    st, full = S["browser"].call("GET", f"/recorders/{r['id']}")
    ch = {c["channel_key"]: c for c in full["channels"]}
    assert set(ch) == {"101", "102"}
    assert (ch["101"]["codec"], ch["101"]["width"], ch["101"]["height"], ch["101"]["profile"]) == ("H264", 1280, 720, "main")
    assert (ch["102"]["codec"], ch["102"]["width"], ch["102"]["height"], ch["102"]["profile"]) == ("H264", 640, 360, "sub")
    assert all(9.5 <= float(c["fps"]) <= 10.5 for c in ch.values())
    st, cams = S["browser"].call("GET", "/cameras")
    assert {c["channel_key"] for c in cams["items"]} == {"101", "102"} and not any(c["forwarding_enabled"] for c in cams["items"])
    S["recorder"], S["cameras"] = r, {c["channel_key"]: c for c in cams["items"]}
    S["describe_auth_after_add"] = rec.count_requests("DESCRIBE", with_authorization=True)


def test_04_wrong_password_makes_exactly_one_credentialed_attempt():
    b_rec = start_mock(MOCK_B[0], MOCK_B[1], "mock-b")
    try:
        args = edge_cmd("recorder", "add", "--host", b_rec.host, "--port", str(b_rec.port), "--user", b_rec.user, "--password-stdin",
                        "--adapter", "mock")
        wrong = "wrong-" + secrets.token_hex(8)
        rc1, out1, err1 = run_short("recorder-add-wrong-1", args, stdin_text=wrong + "\n")
        rc2, out2, err2 = run_short("recorder-add-wrong-2", args, stdin_text=wrong + "\n")
        time.sleep(2.5)  # MediaMTX logs the refusal after its pause
        assert rc1 == 5 and "Authentication failed" in out1, out1 + err1
        assert rc2 == 6 and "Not trying" in out2, out2 + err2
        assert b_rec.count_requests("DESCRIBE", with_authorization=True) == 1
        assert b_rec.auth_failures() == 1
        assert wrong not in out1 + err1 + out2 + err2
        st, recs = S["browser"].call("GET", "/recorders")
        assert len(recs["items"]) == 1  # nothing registered for the refused recorder
        canary = json.loads((S["dd"] / "canary.json").read_text())
        assert canary[f"{b_rec.host}:{b_rec.port}"]["failures"] == 1
    finally:
        b_rec.stop()
    assert wait_for(lambda: proc_gone(S["mock_procs"][-1]), 10, 0.5), "mock B's MediaMTX survived stop()"


def test_05_agent_online_forwarding_and_revocation():
    b = S["browser"]
    dev, rec_cloud = S["device"], S["recorder"]
    agent = Proc("agent", edge_cmd("run", "--pump", "logging"), edge_env())  # decisions only; the FFmpeg pump: tests/media
    S["procs"].append(agent)
    t0 = time.monotonic()

    def online():
        st, e = b.call("GET", f"/edges/{dev['id']}")
        rep = ((e or {}).get("reported") or {}).get("recorders", {}).get(rec_cloud["id"], {})
        return st == 200 and e["connection"] == "online" and rep.get("status") == "online" and e
    assert wait_for(online, 40, 2), f"edge not online: {agent.err()[-2000:]}"
    time.sleep(max(0.0, 25 - (time.monotonic() - t0)))  # let the agent run ~25 s (two heartbeats, three desired polls)
    assert agent.p.poll() is None, agent.err()[-2000:]
    st, e = b.call("GET", f"/edges/{dev['id']}")
    assert e["connection"] == "online" and e["version"] == "0.1.0"
    assert e["reported"]["agent"]["version"] == "0.1.0"
    assert e["reported"]["recorders"][rec_cloud["id"]]["channels"] == {"101": "online", "102": "online"}
    st, r = b.call("GET", f"/recorders/{rec_cloud['id']}")
    assert r["status"] == "online" and {c["channel_key"]: c["status"] for c in r["channels"]} == {"101": "online", "102": "online"}
    snap = json.loads((S["dd"] / "status.json").read_text())
    assert snap["cloud"]["heartbeats"] >= 2 and snap["cloud"]["desired_polls"] >= 2
    assert agent_events("recorder.status") and agent_events("recorder.status")[0]["status"] == "online"
    # the agent's checks: unauthenticated OPTIONS every 15 s, credentialed DESCRIBE at most every 60 s
    mock = S["mock"]
    describes = mock.count_requests("DESCRIBE", with_authorization=True) - S["describe_auth_after_add"]
    assert mock.count_requests("OPTIONS", with_authorization=True) == 0 and mock.count_requests("OPTIONS") >= 2
    assert 1 <= describes <= 2 * 2, describes  # 2 channels per credentialed check; <= 1 check per 60 s in ~25-30 s

    # forwarding toggled in the dashboard API reaches the Forwarder
    cam = S["cameras"]["101"]
    st, up = b.call("PATCH", f"/cameras/{cam['id']}", {"forwarding_enabled": True})
    assert st == 200 and up["forwarding_enabled"] is True
    started = wait_for(lambda: [x for x in agent_events("forwarder.start") if x.get("camera_id") == cam["id"]], 25, 1)
    assert started, agent.err()[-2000:]
    assert started[0]["channel_key"] == "101" and started[0]["stream_url"] == "rtsp://127.0.0.77:10654/Streaming/Channels/101"
    assert not [x for x in agent_events("forwarder.start") if x.get("camera_id") == S["cameras"]["102"]["id"]]
    st, e = b.call("GET", f"/edges/{dev['id']}")
    assert wait_for(lambda: cam["id"] in ((b.call("GET", f"/edges/{dev['id']}")[1] or {}).get("reported") or {}).get("forwarding", {}), 20, 2)

    # revocation from a fresh login (re-auth satisfied) stops the agent: exit code 3, no retry loop
    fresh = Browser()
    st, _ = fresh.call("POST", "/auth/login", {"email": S["email"], "password": S["tenant_pw"]})
    assert st == 200
    st, rv = fresh.call("POST", f"/edges/{dev['id']}/revoke")
    assert st == 200 and rv["status"] == "revoked", rv
    t_rev = time.monotonic()
    rc = None
    try:
        rc = agent.p.wait(timeout=40)
    except subprocess.TimeoutExpired:
        pass
    assert rc == 3, f"rc={rc} {agent.err()[-2000:]}"
    took = time.monotonic() - t_rev
    assert took <= 20, took  # next desired poll (10 s) or heartbeat (15 s)
    assert "has been revoked" in agent.err()
    assert agent_events("agent.revoked") and agent_events("forwarder.stop")
    retries_after = [x for x in agent_events("cloud.retry")]
    assert not retries_after, retries_after
    rc, out, _ = run_short("status-revoked", edge_cmd("status", "--json"))
    doc = json.loads(out)
    assert doc["revoked_at"] and not doc["paired"] and not doc["agent_running"]
    from aivision_edge.vault import SecretVault
    assert SecretVault(S["dd"] / "vault.json", S["dd"] / "install.key").get("device_secret") is None
    st, e = b.call("GET", f"/edges/{dev['id']}")
    assert e["connection"] == "revoked"
    S["agent"] = agent


def test_06_pair_again_after_revocation_moves_the_recorder_to_the_new_device():
    """The CLI tells the user to pair again after a revocation: the recorders held locally must follow, with no 404
    loop on the old device's recorder ids."""
    b = S["browser"]
    dev2 = pair_device("Store PC 2")
    assert dev2["id"] != S["device"]["id"]
    st = json.loads(run_short("status-repaired", edge_cmd("status", "--json"))[1])
    assert st["paired"] and st["device_id"] == dev2["id"] and [r["cloud_id"] for r in st["recorders"]] == [None]
    from aivision_edge.vault import SecretVault
    S["device_secret_2"] = SecretVault(S["dd"] / "vault.json", S["dd"] / "install.key").get("device_secret")
    marks = {ev: len(agent_events(ev)) for ev in ("cloud.retry", "recorder.registered", "recorder.unregistered", "forwarder.start")}
    rec_id, cam101 = S["recorder"]["id"], S["cameras"]["101"]["id"]
    agent = Proc("agent-2", edge_cmd("run", "--pump", "logging"), edge_env())
    S["procs"].append(agent)
    try:
        def moved():
            st, recs = b.call("GET", "/recorders")
            mine = [r for r in (recs or {}).get("items", []) if r["id"] == rec_id and r["edge_device_id"] == dev2["id"]]
            st, e = b.call("GET", f"/edges/{dev2['id']}")
            rep = ((e or {}).get("reported") or {}).get("recorders", {}).get(rec_id, {})
            return bool(mine) and (e or {}).get("connection") == "online" and rep.get("status") == "online"
        assert wait_for(moved, 45, 2), f"recorder not moved to the new device: {agent.err()[-2000:]}"
        st, recs = b.call("GET", "/recorders")
        assert [r["id"] for r in recs["items"]] == [rec_id]  # moved (same id, cameras kept), not duplicated
        st, full = b.call("GET", f"/recorders/{rec_id}")
        assert full["status"] == "online" and {c["id"] for c in full["channels"]} == {c["id"] for c in S["cameras"].values()}
        # forwarding enabled before the revocation resumes under the new device
        assert wait_for(lambda: [x for x in agent_events("forwarder.start")[marks["forwarder.start"]:] if x.get("camera_id") == cam101],
                        25, 1), agent.err()[-2000:]
        assert len(agent_events("recorder.registered")) - marks["recorder.registered"] == 1
        assert len(agent_events("recorder.unregistered")) == marks["recorder.unregistered"]  # ids were cleared at pairing
        assert len(agent_events("cloud.retry")) == marks["cloud.retry"], agent_events("cloud.retry")[marks["cloud.retry"]:]
        assert agent.p.poll() is None, agent.err()[-2000:]
    finally:
        agent.stop()


def test_07_no_secret_in_any_log_or_output():
    secrets_to_find = [S["mock"].password, S["device_secret"], S["device_secret_2"], S["tenant_pw"]]
    texts = []
    for p in list(S["dd"].rglob("*.jsonl")) + list(RUN.glob("*.log")):
        texts.append((p.name, p.read_text(encoding="utf-8", errors="replace")))
    assert texts
    for name, t in texts:
        for s in secrets_to_find:
            assert s not in t, f"a secret leaked into {name}"
        assert not re.search(r"rtsps?://[^/\s:@]+:[^/\s@]+@", t), f"credential-bearing URL in {name}"


def test_08_unpair_wipes_locally():
    rc, out, _ = run_short("unpair", edge_cmd("unpair", "--wipe-recorders"))
    assert rc == 0 and "Unpaired locally" in out
    from aivision_edge.vault import SecretVault
    v = SecretVault(S["dd"] / "vault.json", S["dd"] / "install.key")
    assert v.names() == []


def test_09_every_mediamtx_this_module_started_is_gone():
    """Checked by PID and creation time, so a MediaMTX run by another component can neither hide nor fake a leak."""
    assert len(S["mock_procs"]) == 2
    for m in S["mocks"]:
        m.stop()
    assert wait_for(lambda: all(proc_gone(i) for i in S["mock_procs"]), 10, 0.5), S["mock_procs"]
    assert all(not (m.run_dir / "mediamtx.json").exists() for m in S["mocks"])  # the config holding the password
