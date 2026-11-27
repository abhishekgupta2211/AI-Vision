"""Spike P0-3a: RTSPS forward and HTTP auth hook, no browser (docs/phases/PHASE0_SPIKES.md section 3).

Topology (one PC, loopback only):
  mock recorder (P0-2: MediaMTX alwaysAvailableFile on 127.0.0.77:10554, RTSP Digest, API 127.0.0.1:29997)
    -> edge MediaMTX (RTSP 127.0.0.1:18554, API 19997, metrics 19998): every path pulls Streaming/Channels/101 over TCP
       - cam1, cam1-wrongfp, cam1-nofp push it on with the native path-level `forward` list (dest rtsps://...,
         destFingerprint = the cloud certificate / a second certificate / none)
       - cam2-pump pushes it on with the FFmpeg pump (runOnAvailable: ffmpeg -rtsp_transport tcp -an -c copy -> rtsps://)
    -> cloud MediaMTX: RTSP 127.0.0.1:8554 (private, plain) + RTSPS 127.0.0.1:8322 (rtspEncryption optional, TCP only,
       self-signed certificate from Git's OpenSSL), API 9997, metrics 9998, authMethod http ->
    -> auth hook stub on 127.0.0.1:8020 (cloud_edge_helpers.AuthHookStub, stdlib http.server in a thread) that records
       every request body.

Findings this test reproduces (MediaMTX 1.21.4): the native RTSPS forward sends SRTP inside TLS and dies with
'short buffer' unless the edge's udpMaxPayloadSize >= largest source RTP packet + 10 (measured with the default first, then
run with 1472); and it always offers UDP before TCP, binding UDP sockets on 0.0.0.0 and :: (shown with a stalling RTSPS
stub on 127.0.0.1:8322 after the cloud is stopped). The FFmpeg pump is TCP only, but FFmpeg's schannel TLS can reach a
self-signed server only with -tls_verify 0, i.e. with no certificate check at all.

Run (PowerShell): $env:PYTHONPATH='D:\\AI Vision\\tests\\spikes'
  scripts\\aiv.ps1 heavy -Label P0-3a -- .local\\.venv\\Scripts\\python.exe -m pytest tests\\spikes\\test_p0_3a_rtsps_forward.py -q -p no:cacheprovider -s
Writes docs\\evidence\\spikes\\P0-3a.json. Runtime files and configs: .local\\spikes\\P0-3a (git-ignored).
"""
from __future__ import annotations

import base64
import json
import os
import re
import secrets
import shutil
import threading
import time
import uuid
from collections import Counter
from datetime import datetime

import psutil
import pytest

import cloud_edge_helpers as ce
import media_helpers as mh
from evidence import ROOT, Evidence

SPIKE = ROOT / ".local" / "spikes" / "P0-3a"
RUN = SPIKE / "run"
TLS = SPIKE / "tls"
SECRETS = SPIKE / "secrets.json"
CLOUD_API = "http://" + ce.CLOUD_API
EDGE_API = "http://" + ce.EDGE_API
MOCK_API = "http://" + mh.MOCK_API
HOOK_URL = f"http://{ce.HOOK_ADDR[0]}:{ce.HOOK_ADDR[1]}/mediamtx/auth"
MOCK_USER, EDGE_USER, READER_USER, PUMP_USER = "aivmock", "edge-node-1", "viewer", "pump"
GOOD, WRONG, NOFP, PUMP = "cam1", "cam1-wrongfp", "cam1-nofp", "cam2-pump"
EDGE_UDP_MAX_PAYLOAD = 1472  # >= mock RTP packet (1452) + SRTP tag (10); see test_native_forward_default_payload_size
REFUSAL_WINDOW_S = 25.0  # watch the refused paths for at least this long after the edge starts
EXPECTED_FIELDS = {"user", "password", "token", "ip", "action", "path", "protocol", "id", "query"}
EDGE_NAMES = ("edge", "edge-default", "edge-stub")
CRED: dict[str, str] = {}
STATE: dict = {}
EV = Evidence("P0-3a", "Can an edge MediaMTX 1.21.4 forward a camera stream to the cloud MediaMTX over RTSPS with a pinned "
                       "self-signed certificate (wrong fingerprint refused), using TCP only, and what exactly does the cloud's "
                       "HTTP auth hook receive and how does MediaMTX treat each kind of hook answer?",
              simulated=["mock recorder: MediaMTX 1.21.4 alwaysAvailableFile on 127.0.0.77:10554 (P0-2) stands in for a real NVR/camera",
                         "synthetic video: FFmpeg testsrc2 encoded with libopenh264 (no camera footage)",
                         "loopback network: recorder, edge and cloud on one PC (127.0.0.77 / 127.0.0.1); no LAN, WAN, NAT or real uplink",
                         "auth hook: a Python stdlib stub on 127.0.0.1:8020 stands in for the media-agent authorisation endpoint",
                         "TLS: a throwaway self-signed certificate from Git's OpenSSL, pinned by fingerprint, stands in for the node certificate"])


def secrets_list() -> list[str]:
    out = [v for v in CRED.values() if v]
    for user, key in ((MOCK_USER, "mock"), (EDGE_USER, "edge"), (READER_USER, "reader"), (PUMP_USER, "pump")):
        if CRED.get(key):
            out.append(base64.b64encode(f"{user}:{CRED[key]}".encode()).decode())
    return out


def s(obj) -> str:
    """Evidence-safe text: secrets (and their Basic-auth encodings) removed."""
    return mh.scrub(obj if isinstance(obj, str) else json.dumps(obj, default=str), *secrets_list())


def sj(obj):
    return json.loads(s(json.dumps(obj, default=str)))


def strip_ts(line: str) -> str:
    return re.sub(r"^\d{4}/\d\d/\d\d \d\d:\d\d:\d\d(\.\d+)? ", "", line)


def hook_json_records(start: int = 0, end: int | None = None) -> list[dict]:
    return [r for r in STATE["hook"].records[start:end] if isinstance(r.get("json"), dict)]


def summarise_hook_record(r: dict) -> dict:
    j = r["json"]
    return {"seq": r["seq"], "t": r["t"], "mode": r["mode"],
            "json": {k: ("***" if k in ("password", "token") and v else v) for k, v in j.items()},
            "response": r.get("response", {}).get("status")}


def is_uuid(v) -> bool:
    try:
        uuid.UUID(str(v))
        return True
    except ValueError:
        return False


def src_url() -> str:
    return f"rtsp://{MOCK_USER}:{CRED['mock']}@{mh.MOCK_HOST}:{mh.MOCK_PORT}/Streaming/Channels/101"


def dest_url(path: str) -> str:
    return f"rtsps://{EDGE_USER}:{CRED['edge']}@{ce.CLOUD_RTSPS[0]}:{ce.CLOUD_RTSPS[1]}/{path}"


def cloud_path(name: str) -> dict | None:
    return next((x for x in mh.api_paths(CLOUD_API) if x.get("name") == name), None)


def ready_samples(name: str, seconds: float, step: float = 0.5) -> list[bool]:
    out, end = [], time.monotonic() + seconds
    while time.monotonic() < end:
        it = cloud_path(name)
        out.append(bool(it and it.get("ready")))
        time.sleep(step)
    return out


def ready_after_edge_start(item: dict | None) -> float | None:
    """Seconds from the main edge's start to the cloud path's readyTime (API), independent of when it is polled."""
    rt = (item or {}).get("readyTime")
    if not rt or "t_edge_wall" not in STATE:
        return None
    try:
        return round(datetime.fromisoformat(re.sub(r"(\.\d{6})\d+", lambda mt: mt.group(1), rt)).timestamp() - STATE["t_edge_wall"], 3)
    except ValueError:
        return None


def setups(log: str, head_filter: str = "") -> list[dict]:
    p = RUN / log
    return ce.rtsp_setups(p.read_text(encoding="utf-8", errors="replace"), head_filter) if p.is_file() else []


@pytest.fixture(scope="session", autouse=True)
def stack():
    if RUN.exists():
        shutil.rmtree(RUN)
    RUN.mkdir(parents=True)
    TLS.mkdir(parents=True, exist_ok=True)
    busy = mh.listeners_on_ports(ce.SPIKE_PORTS)
    CRED.update({k: secrets.token_urlsafe(24) for k in ("mock", "edge", "reader", "pump")})
    SECRETS.write_text(json.dumps({"mock_reader": {"user": MOCK_USER, "pass": CRED["mock"]},
                                   "edge_publisher": {"user": EDGE_USER, "pass": CRED["edge"]},
                                   "cloud_reader": {"user": READER_USER, "pass": CRED["reader"]},
                                   "edge_pump_reader": {"user": PUMP_USER, "pass": CRED["pump"]}}), encoding="utf-8")  # .local is git-ignored
    EV.doc["env"]["tools"] = {**mh.tool_versions(RUN), "openssl": ce.openssl_version(RUN)}
    EV.doc["env"]["ram_total_mb"] = round(psutil.virtual_memory().total / 1048576)
    m = EV.doc["measurements"]
    m["ports_busy_before_start"] = busy
    clip = mh.ensure_synthetic_clip("main", RUN)  # the shared P0-2 clip; re-made only if missing
    m["clip_main"] = {k: clip[k] for k in ("path", "created_now", "sha256", "codec", "profile", "width", "height", "avg_frame_rate",
                                           "has_b_frames", "bit_rate", "keyframe_intervals_frames")}
    sampler = ce.SocketSampler(0.1, extra={os.getpid(): "spike-python"})
    sampler.start()
    STATE["sampler"] = sampler
    STATE["hook"] = ce.AuthHookStub(
        allow=[{"user": EDGE_USER, "password": CRED["edge"], "actions": ["publish"], "path": r"cam[12].*"},
               {"user": READER_USER, "password": CRED["reader"], "actions": ["read"], "path": r".*"}],
        log_path=RUN / "hook.log")
    try:
        yield
    finally:
        hook = STATE["hook"]
        hook.stop()
        stub = STATE.get("stub")
        if stub is not None:
            stub.close()
        left = mh.stop_all()
        sampler.stop()
        time.sleep(1.0)
        hook.dump(RUN / "hook_requests.json")  # full records, git-ignored
        procs = mh.tool_processes()
        ports = mh.listeners_on_ports(ce.SPIKE_PORTS)
        m["socket_sampler_full_run"] = sampler.summary()
        m["hook_requests_total"] = len(hook.records)
        m["cleanup"] = {"stopped_at_teardown": left, "tool_processes_left": procs, "listeners_left": ports,
                        "hook_stopped": not hook.running, "clean": not procs and not ports}
        EV.doc["adr"] = "docs/adr/0004-media-server.md"
        EV.doc["notes"] = (
            "Forward methods: MediaMTX 1.21.4 documents a native path-level forward list (reference mediamtx.yml, 'Default path "
            "settings -> Forward': forward[].dest rtsp(s)://..., forward[].destFingerprint) and no runOnReady (its hooks are "
            "runOnInit/runOnDemand/runOnAvailable/runOnOnline/runOnRead...), so the FFmpeg pump runs from runOnAvailable. MediaMTX "
            "splits runOn* commands itself and treats backslashes as escapes, so the pump's ffmpeg.exe is given as a forward-slash "
            "path relative to the edge's working directory. The cloud uses rtspEncryption optional (plain 8554 and RTSPS 8322 at "
            "once), rtspTransports [tcp], rtspAuthMethods [basic] and authMethod http with authHTTPExclude api+metrics (both bound "
            "to 127.0.0.1). Cloud, edge and mock ran at logLevel debug so that every RTSP SETUP (Transport, User-Agent) is in their "
            "logs; MediaMTX redacts Authorization there but prints the native forward's MIKEY KeyMgmt header, whose URI contains "
            "the edge publisher's user and password in clear text (git-ignored .local logs only; scrubbed here). Passwords are "
            "random per run, kept only in git-ignored .local\\spikes\\P0-3a and scrubbed (with their Basic encodings) from this "
            "file; hook records show password and token only as '***'. The certificate and key are throwaway (30 days) and were "
            "never added to any trust store. The stalling RTSPS stub (cloud_edge_helpers.StallingRtspsStub) ran on 127.0.0.1:8322 "
            "only after the cloud was stopped. All processes were stopped after the run (measurements.cleanup).")
        doc = sj(EV.doc)
        EV.doc.clear()
        EV.doc.update(doc)
        failed = [p["name"] for p in EV.doc["proofs"] if not p["pass"]]
        if EV.doc["proofs"] and not failed:
            verdict = "All P0-3a proofs passed (see proofs and measurements)."
        elif failed and all(n.startswith("native forward uses TCP only") for n in failed):
            verdict = ("Spec not met; fallback recorded in docs/adr/0004-media-server.md. Native MediaMTX 1.21.4 forward pushes over "
                       "RTSPS with destFingerprint (wrong or missing fingerprint refused at TLS before any hook call) once the edge's "
                       "udpMaxPayloadSize >= source RTP packet + 10 ('short buffer' otherwise), but every connection attempt first "
                       "offers UDP and binds UDP sockets on 0.0.0.0 and ::, with no setting to stop it, so 'TCP only' fails. The FFmpeg "
                       "pump (runOnAvailable, -rtsp_transport tcp -an -c copy) is TCP only but its schannel TLS reaches a self-signed "
                       "cloud only with -tls_verify 0 (no pinning). The HTTP hook gets user, password, token (= the password), ip, "
                       "action, path, protocol ('rtsp' for RTSPS too), id (connection id at DESCRIBE, session id at ANNOUNCE/SETUP), query and "
                       "userAgent; MediaMTX "
                       "decides on the HTTP status alone: every 2xx allows whatever the body says, anything else denies.")
        else:
            verdict = "Not proven on this PC; failed proofs: " + "; ".join(failed)
        path = EV.write("PASS-SIMULATED", verdict)
        print(f"evidence -> {path}")


def test_tls_certificates():
    srv = ce.make_self_signed_cert(TLS, "cloud-rtsps", RUN)
    other = ce.make_self_signed_cert(TLS, "other-wrongfp", RUN)
    STATE["cert"], STATE["other"] = srv, other
    EV.doc["measurements"]["tls"] = {
        "cloud_cert": {"crt": str(srv["crt"].relative_to(ROOT)), "key": str(srv["key"].relative_to(ROOT)), "key_type": srv["key_type"],
                       "subject": srv["subject"], "san": srv["san"], "not_after": srv["not_after"],
                       "sha256_python_der": srv["sha256"], "sha256_openssl": srv["openssl_sha256"]},
        "wrong_fingerprint_used": other["sha256"], "openssl_x509_output": srv["openssl_x509_text"].splitlines(),
        "fingerprint_format": "lower-case hex SHA-256 of the DER certificate, no colons (the reference config's openssl | tr -d ':' recipe, lower-cased)"}
    san = srv["san"] or ""
    ok = (re.fullmatch(r"CN ?= ?localhost", srv["subject"] or "") is not None and "DNS:localhost" in san and "IP Address:127.0.0.1" in san
          and re.fullmatch(r"[0-9a-f]{64}", srv["sha256"]) is not None and srv["sha256"] == srv["openssl_sha256"]
          and other["sha256"] != srv["sha256"])
    assert EV.proof("self-signed certificate from Git's OpenSSL: CN=localhost, SAN DNS:localhost + IP:127.0.0.1; SHA-256 fingerprint "
                    "computed in Python from the DER equals OpenSSL's", ok,
                    f"subject={srv['subject']}; san={san}; sha256={srv['sha256']}; openssl={srv['openssl_sha256']}; "
                    f"second certificate (wrong-fingerprint case) sha256={other['sha256']}")


def test_cloud_mock_and_hook_start_on_loopback_ports():
    hook = STATE["hook"]
    hook.start()
    mock_cfg = mh.mock_recorder_config(MOCK_USER, CRED["mock"], RUN / "mock.log")
    mock_cfg["logLevel"] = "debug"
    mock = mh.start_mediamtx("mock", mock_cfg, RUN, wait_addr=(mh.MOCK_HOST, mh.MOCK_PORT))
    mock_ready = mh.wait_path_ready(MOCK_API, "Streaming/Channels/101", 15)
    cloud = mh.start_mediamtx("cloud", ce.cloud_config(log_file=RUN / "cloud.log", key=STATE["cert"]["key"], crt=STATE["cert"]["crt"],
                                                       hook_url=HOOK_URL, log_level="debug"), RUN, wait_addr=ce.CLOUD_RTSPS)
    cloud_rtsp = mh.wait_tcp(*ce.CLOUD_RTSP, 10, proc=cloud)
    STATE.update({"mock": mock, "cloud": cloud})
    socks = {n: mh.process_sockets(p.pid) for n, p in (("mock", mock), ("cloud", cloud))}
    hook_listen = mh.listeners_on_ports([ce.HOOK_ADDR[1]])
    started = {n: [strip_ts(ln) for ln in ce.log_lines(RUN / f"{n}.log") if "started with listener" in ln] for n in ("mock", "cloud")}
    EV.doc["measurements"]["startup"] = {"sockets": socks, "hook_listener": hook_listen, "listener_log_lines": started,
                                         "mock_path_ready": bool(mock_ready), "cloud_rtsp_8554_accepts": cloud_rtsp,
                                         "cloud_config": sj({k: v for k, v in json.loads((RUN / "cloud.yml").read_text(encoding="utf-8")).items()
                                                             if k.startswith(("rtsp", "auth", "api", "metrics", "log"))})}
    want = {"cloud": {"127.0.0.1:8322", "127.0.0.1:8554", "127.0.0.1:9997", "127.0.0.1:9998"}, "mock": {"127.0.0.1:29997", "127.0.0.77:10554"}}
    ok = (all(set(socks[n]["tcp_listen"]) == want[n] and socks[n]["udp"] == [] for n in want)
          and hook_listen == [f"tcp 127.0.0.1:8020 pid={os.getpid()}"] and bool(mock_ready) and cloud_rtsp)
    assert EV.proof("cloud, mock and hook listen only on their allowed loopback TCP ports: cloud 8554 (RTSP) + 8322 (RTSPS) + 9997 + 9998, "
                    "mock 127.0.0.77:10554 + 29997, hook 127.0.0.1:8020; no UDP socket", ok,
                    s({"sockets": socks, "hook": hook_listen, "log": started}))


def test_native_forward_default_payload_size():
    """Measurement only: the native RTSPS forward with MediaMTX's default udpMaxPayloadSize (1452)."""
    with mh.RtspClient(mh.MOCK_HOST, mh.MOCK_PORT, MOCK_USER, CRED["mock"]) as c:
        r = c.read_video("Streaming/Channels/101", 3.0)
    t0 = time.monotonic()
    e = mh.start_mediamtx("edge-default", ce.edge_config(log_file=RUN / "edge-default.log", log_level="debug",
                                                         paths={GOOD: ce.forward_path(src_url(), dest_url(GOOD), STATE["cert"]["sha256"])}),
                          RUN, wait_addr=ce.EDGE_RTSP)
    try:
        ready = ready_samples(GOOD, 12.0)
    finally:
        e.stop()
    time.sleep(1.0)
    lines = [strip_ts(ln) for ln in ce.log_lines(RUN / "edge-default.log")]
    errs = [ln for ln in lines if ln.startswith(("ERR", "WAR"))]
    EV.doc["measurements"]["native_forward_default_payload_size"] = {
        "edge_udpMaxPayloadSize": "default (1452)", "mock_max_rtp_packet_bytes": r.get("max_rtp_packet_bytes"),
        "mock_rtp_packets_3s": r.get("packets"), "observed_s": round(time.monotonic() - t0, 1),
        "cloud_cam1_ready_samples": dict(Counter(ready)), "short_buffer_errors": sum("short buffer" in ln for ln in lines),
        "connect_attempts": sum("forwarding to" in ln for ln in lines), "edge_errors_first": errs[:4],
        "explanation": "SRTP adds a 10-byte auth tag; the forward's packet buffer is udpMaxPayloadSize bytes, so a 1452-byte source "
                       "packet cannot be encrypted (exploration: 1461 fails, 1462 works)."}


def test_edge_starts_on_loopback_ports():
    pump_cmd = ce.ffmpeg_pump_command(RUN, f"rtsp://{PUMP_USER}:{CRED['pump']}@{ce.EDGE_RTSP[0]}:{ce.EDGE_RTSP[1]}/{PUMP}", dest_url(PUMP),
                                      extra_out=["-tls_verify", "0"])
    paths = {GOOD: ce.forward_path(src_url(), dest_url(GOOD), STATE["cert"]["sha256"]),
             WRONG: ce.forward_path(src_url(), dest_url(WRONG), STATE["other"]["sha256"]),
             NOFP: ce.forward_path(src_url(), dest_url(NOFP)),
             PUMP: {"source": src_url(), "sourceOnDemand": False, "runOnAvailable": pump_cmd, "runOnAvailableRestart": True}}
    pump_user = {"user": PUMP_USER, "pass": CRED["pump"], "ips": ["127.0.0.1"], "permissions": [{"action": "read", "path": PUMP}]}
    STATE["t_edge"], STATE["t_edge_wall"] = time.monotonic(), time.time()
    edge = mh.start_mediamtx("edge", ce.edge_config(log_file=RUN / "edge.log", paths=paths, log_level="debug",
                                                    udp_max_payload_size=EDGE_UDP_MAX_PAYLOAD, extra_users=[pump_user]),
                             RUN, wait_addr=ce.EDGE_RTSP)
    STATE["edge"] = edge
    socks = mh.process_sockets(edge.pid)
    started = [strip_ts(ln) for ln in ce.log_lines(RUN / "edge.log") if "started with listener" in ln]
    EV.doc["measurements"]["edge_startup"] = {"sockets": socks, "listener_log_lines": started, "udpMaxPayloadSize": EDGE_UDP_MAX_PAYLOAD,
                                              "paths": sj(paths)}
    ok = set(socks["tcp_listen"]) == {"127.0.0.1:18554", "127.0.0.1:19997", "127.0.0.1:19998"}
    assert EV.proof("edge listens only on its allowed loopback TCP ports 18554 (RTSP), 19997 (API), 19998 (metrics) "
                    "(its UDP use is covered by the TCP-only proofs)", ok, s({"sockets": socks, "log": started}))


def test_rtsps_listener_serves_the_pinned_certificate():
    crt, fp = STATE["cert"]["crt"], STATE["cert"]["sha256"]
    served = ce.tls_probe(*ce.CLOUD_RTSPS, server_hostname="localhost", verify=False)
    by_name = ce.tls_probe(*ce.CLOUD_RTSPS, server_hostname="localhost", cafile=crt)
    by_ip = ce.tls_probe(*ce.CLOUD_RTSPS, server_hostname="127.0.0.1", cafile=crt)
    system = ce.tls_probe(*ce.CLOUD_RTSPS, server_hostname="localhost")
    EV.doc["measurements"]["rtsps_listener_tls"] = {"served_unverified": served, "verify_against_cert_localhost": by_name,
                                                    "verify_against_cert_127_0_0_1": by_ip, "verify_against_windows_store": system}
    ok = (served.get("ok") and served.get("sha256") == fp and by_name.get("ok") and by_ip.get("ok")
          and not system.get("ok") and "CERTIFICATE_VERIFY_FAILED" in (system.get("error") or ""))
    assert EV.proof("the cloud RTSPS listener 127.0.0.1:8322 serves exactly this certificate (same SHA-256); it verifies against "
                    "itself for 'localhost' and '127.0.0.1', and is not trusted by the Windows store (no trust-store change)", ok,
                    f"served sha256={served.get('sha256')} {served.get('tls_version')} {served.get('cipher')}; localhost={by_name.get('ok')}; "
                    f"127.0.0.1={by_ip.get('ok')}; system store: {system.get('error')}")


def forward_check(name: str, probe_tag: str) -> tuple[dict, dict]:
    item = mh.wait_path_ready(CLOUD_API, name, 40)
    ready_after = ready_after_edge_start(item)
    stable = ready_samples(name, 6.0)
    sess = [x for x in ce.api_items(CLOUD_API, "/v3/rtspssessions/list") if x.get("path") == name]
    url = f"rtsp://{READER_USER}:{CRED['reader']}@{ce.CLOUD_RTSP[0]}:{ce.CLOUD_RTSP[1]}/{name}"
    info = mh.ffprobe_json(url, RUN, f"probe-{probe_tag}")
    fr = mh.ffprobe_frame_types(url, RUN, 5.0, name=f"frames-{probe_tag}")
    v = next((x for x in info.get("streams", []) if x.get("codec_type") == "video"), {})

    def inbound(x):
        return None if not x else x.get("inboundBytes", x.get("bytesReceived"))
    b0, t0 = inbound(cloud_path(name)), time.monotonic()
    time.sleep(4.0)
    b1, t1 = inbound(cloud_path(name)), time.monotonic()
    out = {"cloud_ready_after_edge_start_s": ready_after,
           "ready_samples_6s": dict(Counter(stable)),
           "cloud_path": sj({k: (item or {}).get(k) for k in ("name", "confName", "source", "ready", "readyTime", "online", "tracks2")}),
           "cloud_rtsps_sessions": sj([{k: x.get(k) for k in ("id", "path", "state", "transport", "profile", "remoteAddr", "query")} for x in sess]),
           "ffprobe_8554": {k: v.get(k) for k in ("codec_name", "profile", "width", "height", "has_b_frames", "avg_frame_rate", "pix_fmt")}
                           | {"error": s(info.get("error") or "")},
           "decode_5s_8554": {"returncode": fr["returncode"], "pict_types": fr["pict_types"], "sizes": fr["decoded_sizes"]},
           "cloud_inbound_kbps_4s": round((b1 - b0) * 8 / 1000 / (t1 - t0), 1) if b0 is not None and b1 is not None else None}
    ok = {"ready": bool(item) and all(stable) and bool(stable), "session": len(sess) == 1 and sess[0].get("transport") == "TCP",
          "h264": (v.get("codec_name") == "h264" and (v.get("width"), v.get("height")) == (640, 360) and v.get("has_b_frames") == 0
                   and fr["returncode"] == 0 and fr["decoded_sizes"] == ["640x360"] and "B" not in fr["pict_types"]
                   and sum(fr["pict_types"].values()) >= 25)}
    return out, ok


def test_native_forward_with_correct_fingerprint():
    out, ok = forward_check(GOOD, "cam1-8554")
    lines = [strip_ts(ln) for ln in ce.log_lines(RUN / "edge.log") if re.search(r"\[path cam1\] \[RTSPS dest", ln)]
    out["edge_forward_log"] = [ln for ln in lines if ln.startswith(("INF", "WAR", "ERR"))][:6]
    out["short_buffer_errors"] = sum("short buffer" in ln for ln in lines)
    mstat, mtext = ce.http_text(f"http://{ce.CLOUD_METRICS}/metrics")
    estat, etext = ce.http_text(f"http://{ce.EDGE_METRICS}/metrics")
    out["cloud_metrics"] = {"status": mstat, "sample": [ln for ln in mtext.splitlines() if ln.startswith(("paths{", "rtsps_sessions{"))][:8]}
    out["edge_metrics"] = {"status": estat, "sample": [ln for ln in etext.splitlines() if ln.startswith("paths{")][:8]}
    STATE["publish_api"] = {"rtspssessions": ce.api_items(CLOUD_API, "/v3/rtspssessions/list"), "rtspsconns": ce.api_items(CLOUD_API, "/v3/rtspsconns/list")}
    STATE["session_transports"] = {GOOD: out["cloud_rtsps_sessions"]}
    EV.doc["measurements"]["native_forward"] = out
    src_type = ((out["cloud_path"] or {}).get("source") or {}).get("type") or ""
    passed = all(ok.values()) and src_type == "rtspsSession" and out["short_buffer_errors"] == 0
    assert EV.proof(f"native forward, correct destFingerprint (edge udpMaxPayloadSize {EDGE_UDP_MAX_PAYLOAD}): cloud path cam1 becomes ready "
                    "from an RTSPS session over TCP, stays ready, and ffprobe reads it from 127.0.0.1:8554 as H.264 640x360 with no "
                    "B-frames", passed,
                    s({"ready_after_edge_start_s": out["cloud_ready_after_edge_start_s"], "ready_6s": out["ready_samples_6s"], "source": src_type,
                       "sessions": [{k: x.get(k) for k in ("state", "transport", "profile")} for x in out["cloud_rtsps_sessions"]],
                       "ffprobe": out["ffprobe_8554"], "decoded_pict_types_5s": out["decode_5s_8554"]["pict_types"],
                       "inbound_kbps": out["cloud_inbound_kbps_4s"], "short_buffer_errors": out["short_buffer_errors"]}))


def test_ffmpeg_pump_forward():
    out, ok = forward_check(PUMP, "cam2-pump-8554")
    edge = STATE["edge"]
    kids = []
    for k in psutil.Process(edge.pid).children(recursive=True):
        try:
            kids.append({"name": k.name(), "pid": k.pid, "cmdline": s(" ".join(k.cmdline()))})
        except psutil.Error:
            pass
    pump_setups = [x for x in setups("cloud.log") if f"/{PUMP}/" in x["url"] or x["url"].endswith(f"/{PUMP}")]
    pub = [summarise_hook_record(r) for r in hook_json_records() if r["json"].get("path") == PUMP and r["json"].get("action") == "publish"]
    out.update({"edge_children": kids, "cloud_setups_for_path": ce.summarise_setups(pump_setups), "hook_publish_records": pub[:4],
                "pump_command": s(" ".join(next((k["cmdline"] for k in kids if k["name"].lower() == "ffmpeg.exe"), "").split()[1:]))})
    STATE.setdefault("session_transports", {})[PUMP] = out["cloud_rtsps_sessions"]
    EV.doc["measurements"]["ffmpeg_pump"] = out
    passed = (all(ok.values()) and any(k["name"].lower() == "ffmpeg.exe" for k in kids) and bool(pump_setups)
              and all(x["tcp"] for x in pump_setups) and all(x["user_agent"].startswith("Lavf") for x in pump_setups)
              and bool(pub) and all(p["json"].get("protocol") == "rtsp" for p in pub))
    assert EV.proof("FFmpeg pump (edge runOnAvailable: ffmpeg -rtsp_transport tcp -an -c copy -> rtsps://, with -tls_verify 0, i.e. NO "
                    "certificate check) forwards over RTSPS using TCP SETUPs only; cloud path cam2-pump ready and readable at 8554 as "
                    "H.264 640x360", passed,
                    s({"ready_after_edge_start_s": out["cloud_ready_after_edge_start_s"], "ready_6s": out["ready_samples_6s"],
                       "sessions": [{k: x.get(k) for k in ("state", "transport", "profile")} for x in out["cloud_rtsps_sessions"]],
                       "cloud_setups": out["cloud_setups_for_path"], "ffprobe": out["ffprobe_8554"], "hook_publish": pub[:1],
                       "edge_children": [k["name"] for k in kids]}))


def test_wrong_and_missing_fingerprint_refused():
    seen = {WRONG: [], NOFP: []}
    good_ready = []
    polls = 0
    end = max(STATE["t_edge"] + REFUSAL_WINDOW_S, time.monotonic() + 5.0)
    while time.monotonic() < end:
        for it in mh.api_paths(CLOUD_API):
            if it.get("name") in seen:
                seen[it["name"]].append(bool(it.get("ready")))
            elif it.get("name") == GOOD:
                good_ready.append(bool(it.get("ready")))
        polls += 1
        time.sleep(0.5)
    watched_s = round(time.monotonic() - STATE["t_edge"], 1)
    edge_lines = [strip_ts(ln) for ln in ce.log_lines(RUN / "edge.log")]
    cloud_lines = [strip_ts(ln) for ln in ce.log_lines(RUN / "cloud.log")]
    other_fp = STATE["other"]["sha256"]

    def lines_for(name: str) -> list[str]:
        return [ln for ln in edge_lines if f"[path {name}] [RTSPS dest" in ln or (name == WRONG and other_fp in ln)]
    wrong_lines, nofp_lines = lines_for(WRONG), lines_for(NOFP)
    wrong_err = [ln for ln in wrong_lines if ln.startswith("ERR") and "fingerprint" in ln.lower()]
    nofp_err = [ln for ln in nofp_lines if ln.startswith("ERR") and re.search(r"x509|certificate|authority", ln, re.I)]
    hook_paths = Counter((r["json"].get("path") or "") for r in hook_json_records())
    cloud_tls = [ln for ln in cloud_lines if re.search(r"tls: bad certificate|tls: unknown certificate", ln, re.I)]
    attempt_times = [ln for ln in ce.log_lines(RUN / "edge.log") if f"[path {WRONG}] [RTSPS dest" in ln and " ERR " in ln]
    EV.doc["measurements"]["refusal"] = {
        "watched_s_after_edge_start": watched_s, "api_polls": polls,
        "cloud_ready_samples": {k: dict(Counter(v)) for k, v in seen.items()}, "cam1_ready_samples": dict(Counter(good_ready)),
        "edge_log_wrongfp": {"errors_with_fingerprint": len(wrong_err), "first": wrong_err[:1], "retry_times": [ln[11:19] for ln in attempt_times][:6]},
        "edge_log_nofp": {"errors_with_certificate": len(nofp_err), "first": nofp_err[:1]},
        "cloud_log_tls_alerts": {"count": len(cloud_tls), "examples": sorted({re.sub(r"\[conn [^\]]+\]", "[conn *]", ln) for ln in cloud_tls})[:3]},
        "hook_requests_by_path": dict(hook_paths)}
    ok_w = not any(seen[WRONG]) and bool(wrong_err) and hook_paths.get(WRONG, 0) == 0 and bool(good_ready) and all(good_ready)
    assert EV.proof("native forward, wrong destFingerprint (a second self-signed certificate): refused at the TLS handshake; cloud path "
                    f"cam1-wrongfp never ready in {watched_s} s, the edge log reports the fingerprint mismatch, the cloud logs the TLS "
                    "alert, the hook is never called for it, and cam1 stays ready meanwhile", ok_w,
                    s({"ever_ready": any(seen[WRONG]), "edge_errors": len(wrong_err), "first_error": wrong_err[:1],
                       "hook_calls_for_path": hook_paths.get(WRONG, 0), "cloud_tls_alerts": len(cloud_tls),
                       "cam1_ready_samples": dict(Counter(good_ready))}))
    ok_n = not any(seen[NOFP]) and bool(nofp_err) and hook_paths.get(NOFP, 0) == 0
    assert EV.proof("native forward, no destFingerprint: the self-signed certificate fails Go's default verification, so the push is "
                    "refused too (cam1-nofp never ready, edge log reports the x509 error, no hook call)", ok_n,
                    s({"ever_ready": any(seen[NOFP]), "edge_errors": len(nofp_err), "first_error": nofp_err[:1],
                       "hook_calls_for_path": hook_paths.get(NOFP, 0)}))


def test_hook_records_real_fields():
    hook = STATE["hook"]
    crt = STATE["cert"]["crt"]
    h0 = len(hook.records)
    res: dict = {}

    def rd_tls() -> None:
        try:
            with ce.TlsRtspClient(*ce.CLOUD_RTSPS, READER_USER, CRED["reader"], cafile=crt, server_hostname="localhost") as c:
                res["r"] = c.read_video(GOOD, 4.0)
                res["tls"] = {"version": c.tls_version, "cipher": c.cipher, "peer_sha256": c.peer_sha256}
        except Exception as e:  # recorded
            res["error"] = f"{type(e).__name__}: {e}"
    th = threading.Thread(target=rd_tls, daemon=True)
    th.start()
    time.sleep(2.0)
    tls_api = {"rtspsconns": ce.api_items(CLOUD_API, "/v3/rtspsconns/list"), "rtspssessions": ce.api_items(CLOUD_API, "/v3/rtspssessions/list")}
    th.join(30)
    h1 = len(hook.records)
    res2: dict = {}

    def rd_plain() -> None:
        try:
            with mh.RtspClient(*ce.CLOUD_RTSP, READER_USER, CRED["reader"], auth="basic") as c:
                res2["r"] = c.read_video(GOOD, 4.0)
        except Exception as e:
            res2["error"] = f"{type(e).__name__}: {e}"
    th = threading.Thread(target=rd_plain, daemon=True)
    th.start()
    time.sleep(2.0)
    plain_api = {"rtspconns": ce.api_items(CLOUD_API, "/v3/rtspconns/list"), "rtspsessions": ce.api_items(CLOUD_API, "/v3/rtspsessions/list")}
    th.join(30)
    h2 = len(hook.records)
    # FFmpeg (schannel TLS) reading RTSPS: measurement for the FFmpeg-pump option (ADR 0005)
    ff = {}
    rtsps_url = f"rtsps://{READER_USER}:{CRED['reader']}@{ce.CLOUD_RTSPS[0]}:{ce.CLOUD_RTSPS[1]}/{GOOD}"
    for name, extra in (("default_verify", []), ("tls_verify_0", ["-tls_verify", "0"]), ("ca_file_cert", ["-ca_file", crt.as_posix()])):
        i0 = len(hook.records)
        info = mh.ffprobe_json(rtsps_url, RUN, f"probe-rtsps-{name}", extra=extra, timeout=40)
        vv = next((x for x in info.get("streams", []) if x.get("codec_type") == "video"), {})
        ff[name] = {"returncode": info.get("returncode", 0), "codec": vv.get("codec_name"),
                    "size": f"{vv.get('width')}x{vv.get('height')}" if vv else None,
                    "error": s((info.get("error") or "")[-300:]), "hook_calls": len(hook.records) - i0}
    h3 = len(hook.records)

    recs = hook_json_records()
    fields = sorted(set().union(*[set(r["json"].keys()) for r in recs])) if recs else []
    publish = [r for r in recs if r["json"].get("action") == "publish"]
    pub_cred = [r for r in publish if r["json"].get("user") == EDGE_USER and r["json"].get("path") == GOOD]
    pub_pump = [r for r in publish if r["json"].get("path") == PUMP]
    reads_tls = [r for r in hook_json_records(h0, h1) if r["json"].get("action") == "read"]
    reads_plain = [r for r in hook_json_records(h1, h2) if r["json"].get("action") == "read"]
    reads_ff = [r for r in hook_json_records(h2, h3) if r["json"].get("action") == "read"]
    protocols = Counter(f"{r['json'].get('action')}:{r['json'].get('protocol')}" for r in recs)
    agents = Counter(f"{r['json'].get('action')}:{r['json'].get('userAgent')}" for r in recs)
    cred_recs = [r for r in recs if r["json"].get("password")]

    def id_match(rs: list[dict], api: dict) -> dict:
        out = {}
        for r in rs:
            rid = r["json"].get("id")
            out[str(rid)] = [k for k, items in api.items() if any(x.get("id") == rid for x in items)] or ["no match"]
        return out
    pub_match = id_match(pub_cred[-2:], STATE.get("publish_api", {}))
    tls_match = id_match(reads_tls, tls_api)
    plain_match = id_match(reads_plain, plain_api)
    tr, pr = res.get("r", {}), res2.get("r", {})
    m = EV.doc["measurements"]
    m["hook_fields"] = {
        "json_keys_seen": fields, "http": {"methods": sorted({r["method"] for r in hook.records}), "url_paths": sorted({r["url_path"] for r in hook.records}),
                                           "headers": {k: v for k, v in (hook.records[0]["headers"].items() if hook.records else [])}},
        "action_protocol_counts": dict(protocols), "action_userAgent_counts": dict(agents),
        "token_equals_password": {"credentialed_requests": len(cred_recs), "token_equal": sum(r["json"].get("token") == r["json"].get("password") for r in cred_recs)},
        "anonymous_requests": sum(not r["json"].get("user") and not r["json"].get("password") for r in recs),
        "publish_native_rtsps": [summarise_hook_record(r) for r in publish if r["json"].get("path") == GOOD][:3],
        "publish_ffmpeg_pump_rtsps": [summarise_hook_record(r) for r in pub_pump][:2],
        "read_rtsps_python_tls": [summarise_hook_record(r) for r in reads_tls][:3],
        "read_rtsp_8554_python": [summarise_hook_record(r) for r in reads_plain][:3],
        "read_rtsps_ffmpeg": [summarise_hook_record(r) for r in reads_ff][:3],
        "id_matches_api": {"publish": pub_match, "read_rtsps": tls_match, "read_rtsp": plain_match},
        "id_is_uuid": dict(Counter(is_uuid(r["json"].get("id")) for r in recs)),
        "query_values": sorted({str(r["json"].get("query")) for r in recs}), "ip_values": sorted({str(r["json"].get("ip")) for r in recs}),
        "calls": {"python RTSPS read (DESCRIBE+SETUP+PLAY)": len(reads_tls), "python RTSP read": len(reads_plain), "ffprobe RTSPS reads": len(reads_ff)}}
    m["rtsps_read_python"] = {"ok": tr.get("ok"), "error": tr.get("error") or res.get("error"), "frames": tr.get("frames"),
                              "setup_transport": tr.get("setup_transport"), "statuses": [st.get("status") for st in tr.get("steps", [])],
                              "tls": res.get("tls")}
    m["rtsp_read_python_8554"] = {"ok": pr.get("ok"), "error": pr.get("error") or res2.get("error"), "frames": pr.get("frames"),
                                  "setup_transport": pr.get("setup_transport"), "statuses": [st.get("status") for st in pr.get("steps", [])]}
    m["ffmpeg_rtsps_read_schannel"] = ff
    all_protocols = [r["json"].get("protocol") for r in recs]
    ok = (bool(pub_cred) and bool(pub_pump) and bool(reads_tls) and bool(reads_plain)
          and all(r["json"].get("protocol") == "rtsp" for r in publish + reads_tls + reads_plain + reads_ff)
          and "rtsps" not in all_protocols and EXPECTED_FIELDS <= set(fields)
          and all("id" in r["json"] and is_uuid(r["json"].get("id")) for r in recs)
          and tr.get("ok") and (tr.get("frames") or 0) >= 20 and res.get("tls", {}).get("peer_sha256") == STATE["cert"]["sha256"]
          and pr.get("ok") and (pr.get("frames") or 0) >= 20)
    assert EV.proof("the hook receives the real MediaMTX JSON (user, password, token, ip, action, path, protocol, id, query, plus userAgent): "
                    "the native and FFmpeg RTSPS publishes and the RTSPS/RTSP reads all report protocol 'rtsp', never 'rtsps'; every "
                    "request carries a UUID id", ok,
                    s({"keys": fields, "action:protocol": dict(protocols),
                       "publish_example": summarise_hook_record(pub_cred[-1])["json"] if pub_cred else None,
                       "pump_publish_example": summarise_hook_record(pub_pump[-1])["json"] if pub_pump else None,
                       "rtsps_read_example": summarise_hook_record(reads_tls[-1])["json"] if reads_tls else None,
                       "id_matches_api": {"publish": pub_match, "read_rtsps": tls_match, "read_rtsp": plain_match},
                       "token_equals_password": m["hook_fields"]["token_equals_password"],
                       "rtsps_read_frames": tr.get("frames"), "rtsp_read_frames": pr.get("frames")}))


def test_hook_response_matrix():
    hook = STATE["hook"]
    cloud_log = RUN / "cloud.log"

    def describe(user, pw) -> dict:
        r = mh.rtsp_describe(ce.CLOUD_RTSP[0], ce.CLOUD_RTSP[1], GOOD, user, pw, timeout=20, auth="basic")
        return {"rtsp_status": r.get("status"), "elapsed_s": r.get("elapsed_s"), "error": r.get("error"),
                "www_authenticate": (r.get("steps") or [{}])[0].get("www_authenticate")}

    before = cloud_path(GOOD) or {}
    pub_before = [x.get("id") for x in ce.api_items(CLOUD_API, "/v3/rtspssessions/list") if x.get("path") == GOOD]
    out: dict = {}
    for mode in ("policy", "200-empty", "200-malformed", "200-json-deny", "204", "401", "403", "500", "drop", "slow", "unreachable"):
        if mode == "unreachable":
            hook.stop()
        else:
            if not hook.running:
                hook.start()
            hook.set_mode(mode)
        i0 = len(hook.records)
        pos = cloud_log.stat().st_size
        cases = {"valid": (READER_USER, CRED["reader"])}
        if mode != "slow":
            cases.update({"wrong_password": (READER_USER, "wrong-" + secrets.token_hex(4)), "anonymous": (None, None)})
        res = {c: describe(*a) for c, a in cases.items()}
        time.sleep(0.3)
        with open(cloud_log, "rb") as f:
            f.seek(pos)
            new = f.read().decode("utf-8", errors="replace").splitlines()
        auth_lines = sorted({re.sub(r"\[conn [^\]]+\]", "[conn *]", strip_ts(ln)) for ln in new
                             if re.match(r"^\d{4}/", ln) and re.search(r"authenticat", ln, re.I) and (" WAR " in ln or " ERR " in ln or " INF " in ln)})
        out[mode] = {"cases": res, "hook_calls": len(hook.records) - i0,
                     "hook_responses": [r.get("response", {}).get("status") for r in hook.records[i0:]],
                     "cloud_log_auth_lines": auth_lines[:6]}
        if mode == "unreachable":
            hook.start()
    hook.set_mode("policy")
    after = cloud_path(GOOD) or {}
    pub_after = [x.get("id") for x in ce.api_items(CLOUD_API, "/v3/rtspssessions/list") if x.get("path") == GOOD]

    def ib(x):
        return x.get("inboundBytes", x.get("bytesReceived"))
    running = {"cam1_ready_before": before.get("ready"), "cam1_ready_after": after.get("ready"),
               "inbound_bytes_before": ib(before), "inbound_bytes_after": ib(after),
               "publish_session_unchanged": bool(pub_before) and pub_before == pub_after}
    m = EV.doc["measurements"]
    m["hook_response_matrix"] = sj(out)
    m["running_forward_during_matrix"] = running
    summary = {mode: {c: v["rtsp_status"] for c, v in d["cases"].items()} for mode, d in out.items()}
    m["hook_response_matrix_summary"] = summary
    deny_modes = ("401", "403", "500", "drop", "unreachable")
    ok_deny = (summary["policy"] == {"valid": 200, "wrong_password": 401, "anonymous": 401}
               and all(summary[mm] == {"valid": 401, "wrong_password": 401, "anonymous": 401} for mm in deny_modes))
    assert EV.proof("reference policy works (valid 200, wrong password 401, anonymous 401) and every non-2xx hook answer, a dropped "
                    "connection or an unreachable hook denies even valid credentials (RTSP 401)", ok_deny,
                    s({mm: summary[mm] for mm in ("policy",) + deny_modes}))
    allow_modes = ("200-empty", "200-malformed", "200-json-deny", "204")
    recorded = all(all(v is not None for v in summary[mm].values()) for mm in allow_modes) and summary["slow"]["valid"] is not None
    verdicts = {mm: ("ALLOWS everyone: valid, wrong password and anonymous all get 200"
                     if summary[mm] == {"valid": 200, "wrong_password": 200, "anonymous": 200} else summary[mm]) for mm in allow_modes}
    assert EV.proof("behaviour for malformed/empty hook answers recorded: HTTP 200 with an empty body, a non-JSON body or a JSON "
                    "'deny' body, and 204, each tested with valid, wrong and no credentials; a 3 s slow hook tested too", recorded,
                    s({"outcome": verdicts, "slow_3s": out["slow"]["cases"]["valid"], "running_forward_not_reauthorised": running}))


def test_revocation_by_kick_and_denying_hook():
    """Measurement only (no proof): kick the running native forward's cloud session while the hook denies; then allow."""
    hook = STATE["hook"]
    res: dict = {}
    hook.set_mode("403")
    i0 = len(hook.records)
    sess = [x for x in ce.api_items(CLOUD_API, "/v3/rtspssessions/list") if x.get("path") == GOOD]
    res["sessions_before"] = len(sess)
    t0 = time.monotonic()
    res["kick_http_status"] = ce.api_post(CLOUD_API, f"/v3/rtspssessions/kick/{sess[0]['id']}") if sess else None
    states = []
    while time.monotonic() - t0 < 12.0:
        it = cloud_path(GOOD)
        states.append((round(time.monotonic() - t0, 2), bool(it and it.get("ready"))))
        time.sleep(0.25)
    res["not_ready_from_s"] = next((t for t, r in states if not r), None)
    res["ready_samples_while_denied"] = f"{sum(r for _, r in states)}/{len(states)}"
    denied = [r for r in hook.records[i0:] if isinstance(r.get("json"), dict) and r["json"].get("action") == "publish" and r["json"].get("path") == GOOD]
    res["publish_attempts_denied_in_12s"] = len(denied)
    res["publish_attempt_offsets_s"] = sorted({round(r["t"] - (hook.records[i0]["t"]), 1) for r in denied})[:12] if denied else []
    hook.set_mode("policy")
    t1 = time.monotonic()
    back = mh.wait_path_ready(CLOUD_API, GOOD, 40)
    res["ready_again_after_allow_s"] = round(time.monotonic() - t1, 2) if back else None
    edge_lines = [strip_ts(ln) for ln in ce.log_lines(RUN / "edge.log")]
    res["edge_log_after_kick"] = sorted({ln for ln in edge_lines if "[path cam1] [RTSPS dest" in ln and ln.startswith(("ERR", "WAR"))})[:4]
    EV.doc["measurements"]["revocation_kick"] = sj(res)


def test_native_forward_udp_binding():
    """Measurement: which UDP sockets the native forward opens for its UDP-first SETUP. The cloud and the main edge are
    stopped; a stalling RTSPS stub on 127.0.0.1:8322 holds the UDP SETUP for 4 s so the sockets can be sampled."""
    m = EV.doc["measurements"]
    m["session_transports_seen"] = STATE.get("session_transports", {})
    STATE["edge"].stop()
    STATE["cloud"].stop()
    time.sleep(1.0)
    stub = ce.StallingRtspsStub(*ce.CLOUD_RTSPS, STATE["cert"]["crt"], STATE["cert"]["key"], stall_s=4.0)
    STATE["stub"] = stub
    e = mh.start_mediamtx("edge-stub", ce.edge_config(log_file=RUN / "edge-stub.log", log_level="debug", udp_max_payload_size=EDGE_UDP_MAX_PAYLOAD,
                                                      paths={GOOD: ce.forward_path(src_url(), dest_url(GOOD), STATE["cert"]["sha256"])}),
                          RUN, wait_addr=ce.EDGE_RTSP)
    seen: dict = {}
    t0 = time.monotonic()
    while time.monotonic() - t0 < 8.0:
        for c in psutil.net_connections(kind="udp"):
            if c.pid == e.pid and c.laddr:
                seen.setdefault(f"{c.laddr.ip}:{c.laddr.port}", round(time.monotonic() - t0, 2))
        time.sleep(0.02)
    e.stop()
    stub.close()
    STATE["stub"] = None
    m["native_forward_udp_binding"] = {"edge_udp_sockets": seen, "bind_addresses": sorted({a.rsplit(":", 1)[0] for a in seen}),
                                       "stub_requests": [{k: v for k, v in ev.items()} for ev in stub.events][:10],
                                       "edge_log": sorted({strip_ts(ln) for ln in ce.log_lines(RUN / "edge-stub.log")
                                                           if "[RTSPS dest" in ln and strip_ts(ln).startswith(("WAR", "ERR", "INF"))})[:5]}


def test_tcp_only_for_sources_pump_and_readers():
    sampler = STATE["sampler"]
    snap = sampler.summary()
    mock_s = setups("mock.log")
    src_s = [x for n in ("edge.log", "edge-default.log", "edge-stub.log") for x in setups(n, "[RTSP source]")]
    cloud_s = setups("cloud.log")
    cloud_other = [x for x in cloud_s if x["user_agent"] != "gortsplib"]  # ffprobe/FFmpeg pump (Lavf...), python client (aiv-spike)
    non_edge_udp = [u for u in snap["udp_sockets"] if u["process"] not in EDGE_NAMES]
    pump_names = [n for n in snap["processes_seen"] if n.startswith("ffmpeg.exe(child of edge")]
    pump_tcp = sorted({a for n in pump_names for a in snap["tcp_to_spike_ports"].get(n, [])})
    res = {"socket_sampler": {k: snap[k] for k in ("samples", "errors", "span_s", "interval_s", "sample_cost_ms_p50", "sample_cost_ms_max",
                                                   "processes_seen", "udp_sockets", "tcp_to_spike_ports")},
           "setups": {"mock (edge sources + the spike's packet-size read)": ce.summarise_setups(mock_s), "edge sources (client side)": ce.summarise_setups(src_s),
                      "cloud, non-gortsplib clients (ffprobe, FFmpeg pump, python)": ce.summarise_setups(cloud_other)},
           "pump_process_tcp": pump_tcp, "session_transports_seen": STATE.get("session_transports", {})}
    EV.doc["measurements"]["tcp_only_sources_pump_readers"] = res
    ok = (snap["errors"] == 0 and snap["samples"] >= 500 and non_edge_udp == []
          and bool(mock_s) and all(x["tcp"] for x in mock_s) and bool(src_s) and all(x["tcp"] for x in src_s)
          and bool(cloud_other) and all(x["tcp"] for x in cloud_other)
          and any(x["user_agent"].startswith("Lavf") for x in cloud_other) and any(x["user_agent"] == "aiv-spike" for x in cloud_other)
          and bool(pump_names) and "127.0.0.1:8322" in pump_tcp and "127.0.0.1:18554" in pump_tcp)
    assert EV.proof("TCP only for everything except the native forward: every SETUP by the edge's sources (to the mock), by the FFmpeg "
                    "pump and by every reader (ffprobe, python) is RTP/AVP/TCP; no UDP socket owned by the mock/cloud MediaMTX, FFmpeg "
                    f"pump, ffprobe, OpenSSL or the spike python in {snap['samples']} psutil samples over {snap['span_s']} s", ok,
                    s({"setups": res["setups"], "non_edge_udp": non_edge_udp, "pump_processes": pump_names, "pump_tcp": pump_tcp,
                       "samples": snap["samples"]}))


def test_native_forward_uses_tcp_only():
    snap = STATE["sampler"].summary()
    fw = [x for n in ("edge.log", "edge-default.log", "edge-stub.log") for x in setups(n, "[RTSPS dest")]
    cloud_fw = [x for x in setups("cloud.log") if x["user_agent"] == "gortsplib"]
    edge_udp = [u for u in snap["udp_sockets"] if u["process"] in EDGE_NAMES]
    binding = EV.doc["measurements"].get("native_forward_udp_binding", {})
    res = {"edge_forward_setups": ce.summarise_setups(fw), "cloud_side_forward_setups": ce.summarise_setups(cloud_fw),
           "udp_offer_then_tcp": sum(not x["tcp"] for x in fw), "sampler_edge_udp": edge_udp,
           "stub_capture_bind_addresses": binding.get("bind_addresses"), "stub_capture_sockets": binding.get("edge_udp_sockets")}
    EV.doc["measurements"]["tcp_only_native_forward"] = res
    ok = bool(fw) and all(x["tcp"] for x in fw) and edge_udp == [] and not binding.get("edge_udp_sockets")
    assert EV.proof("native forward uses TCP only (no UDP offer, no UDP socket)", ok,
                    s({"edge_forward_setups": res["edge_forward_setups"], "udp_offers": res["udp_offer_then_tcp"],
                       "udp_sockets_during_held_udp_setup": binding.get("edge_udp_sockets"), "sampler_edge_udp": edge_udp[:6]}))
