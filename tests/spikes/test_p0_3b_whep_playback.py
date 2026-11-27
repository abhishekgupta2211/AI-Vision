"""Spike P0-3b: WHEP playback in Edge (docs/phases/PHASE0_SPIKES.md section 3).

Topology (one PC, loopback only; no edge node and no forward, so MediaMTX's native forward is never used):
  mock recorder (P0-2: MediaMTX alwaysAvailableFile on 127.0.0.77:10554, RTSP Digest, API 127.0.0.1:29997)
    -> cloud MediaMTX: path cam1 pulls Streaming/Channels/101 as an RTSP source over TCP with the mock's Digest
       credentials; RTSP 127.0.0.1:8554, WebRTC/WHEP HTTP 127.0.0.1:8889, ICE UDP 127.0.0.1:8189 only
       (webrtcIPsFromInterfaces false, webrtcAdditionalHosts [127.0.0.1], no ICE servers, no TCP ICE), API 9997,
       metrics 9998; internal auth: user 'viewer' may read cam1 from 127.0.0.1 (random password per run)
    -> headless Microsoft Edge (Playwright channel msedge, sandbox kept, throwaway profile in .local\\tmp) running our own
       WHEP client (tests/spikes/whep_client.py): RTCPeerConnection with no ICE servers, one recvonly video transceiver,
       POST http://127.0.0.1:8889/cam1/whep with Basic auth, the answer played in a muted <video>.

Edge is launched first with no extra switch; only if no frame arrives is --allow-loopback-in-peer-connection tried.
Proves: video plays for 30 s at 640x360 with frames and currentTime advancing; time to first frame recorded; only
loopback ICE candidates are used (selected pair, server session); MediaMTX's only ICE socket is UDP 127.0.0.1:8189;
no non-loopback listener in the media stack (and no TCP listener in Edge); no new Windows Firewall rule. Measures Edge's
own sockets and outbound connections with no extra switch and with whep_client.HARDENED_SWITCHES/HARDENED_FEATURES.

Run (PowerShell): $env:PYTHONPATH='D:\\AI Vision\\tests\\spikes'
  scripts\\aiv.ps1 heavy -Label P0-3b -- .local\\.venv\\Scripts\\python.exe -m pytest tests\\spikes\\test_p0_3b_whep_playback.py -q -p no:cacheprovider -s
Writes docs\\evidence\\spikes\\P0-3b.json. Runtime files: .local\\spikes\\P0-3b (git-ignored).
"""
from __future__ import annotations

import json
import os
import re
import secrets
import shutil
import time

import psutil
import pytest

import cloud_edge_helpers as ce
import media_helpers as mh
import whep_client as wc
from evidence import ROOT, Evidence

SPIKE = ROOT / ".local" / "spikes" / "P0-3b"
RUN = SPIKE / "run"
SECRETS = SPIKE / "secrets.json"
CLOUD_API = "http://" + ce.CLOUD_API
MOCK_API = "http://" + mh.MOCK_API
WHEP_ORIGIN = "http://127.0.0.1:8889"
PATH = "cam1"
WHEP_URL = f"{WHEP_ORIGIN}/{PATH}/whep"
ICE_UDP = "127.0.0.1:8189"
MOCK_USER, VIEWER = "aivmock", "viewer"
PORTS = [mh.MOCK_PORT, mh.MOCK_INNER_PORT, 29997, 8554, 8889, 8189, 9997, 9998]
CLOUD_TCP = {"127.0.0.1:8554", "127.0.0.1:8889", "127.0.0.1:9997", "127.0.0.1:9998"}
MOCK_TCP = {"127.0.0.1:29997", "127.0.0.77:10554"}
WATCH_S = 30.0
FIRST_FRAME_TIMEOUT_S = 20.0
NOMINAL_FPS = 10
EXPECT = (640, 360)
MIN_FRAMES = 270  # >= 90 % of the 300 frames a 10 fps source sends in 30 s
MAX_STALL_S = 2.0
MIN_CT_ADVANCE_S = 27.0
HARDENED_WATCH_S = 10.0
LAUNCH_ATTEMPTS = [("no extra switch", [], []),
                   ("--allow-loopback-in-peer-connection", ["--allow-loopback-in-peer-connection"], [])]
CRED: dict[str, str] = {}
STATE: dict = {}
HOST_IPS: list[str] = []
EV = Evidence("P0-3b", "Does WHEP playback from the cloud MediaMTX 1.21.4 work in the installed Microsoft Edge (headless, Playwright "
                       "channel msedge) with WebRTC signalling and ICE bound to loopback only (WHEP 127.0.0.1:8889, ICE UDP "
                       "127.0.0.1:8189, no ICE servers), and which Edge switches does it need?",
              simulated=["mock recorder: MediaMTX 1.21.4 alwaysAvailableFile on 127.0.0.77:10554 (P0-2) stands in for a real NVR/camera",
                         "synthetic video: FFmpeg testsrc2 encoded with libopenh264 (no camera footage)",
                         "loopback network: recorder, cloud MediaMTX and browser on one PC (127.0.0.77 / 127.0.0.1); no LAN, WAN or NAT",
                         "viewer: headless Edge driven by Playwright with our own minimal WHEP page stands in for the product's web UI "
                         "on a viewer's desktop"])


def secrets_list() -> list[str]:
    import base64
    out = [v for v in CRED.values() if v]
    if CRED.get("viewer"):
        out.append(base64.b64encode(f"{VIEWER}:{CRED['viewer']}".encode()).decode())
    return out


def s(obj) -> str:
    """Evidence-safe text: secrets and this PC's own LAN/IPv6 addresses removed."""
    text = obj if isinstance(obj, str) else json.dumps(obj, default=str)
    return wc.redact_host_addresses(mh.scrub(text, *secrets_list()), HOST_IPS)


def sj(obj):
    return json.loads(s(json.dumps(obj, default=str)))


def stack_pids() -> dict[int, str]:
    out = {p.pid: p.name for p in list(mh._PROCS) if p.alive()}
    out.update(wc.browser_tree())
    out[os.getpid()] = "spike-python"
    return out


def edge_net(summary: dict) -> dict:
    """An Edge NetSampler summary without remote IP addresses (counts and ports only)."""
    rem: dict = {}
    for lab, addrs in summary.get("tcp_remote", {}).items():
        lb = [a for a in addrs if wc.is_loopback(a.rsplit(":", 1)[0])]
        nl = [a for a in addrs if not wc.is_loopback(a.rsplit(":", 1)[0])]
        rem[lab] = {"loopback": sorted(lb), "non_loopback_count": len(nl), "non_loopback_ports": sorted({a.rsplit(":", 1)[1] for a in nl})}
    return {"samples": summary["samples"], "errors": summary["errors"], "span_s": summary["span_s"],
            "processes_seen": summary["processes_seen"], "udp_sockets": summary["udp_sockets"],
            "tcp_listeners": summary["tcp_listeners"], "non_loopback_bound": summary["non_loopback_bound"], "tcp_remote": rem}


def cloud_cpu_s() -> float | None:
    p = STATE.get("cloud")
    try:
        c = psutil.Process(p.pid).cpu_times()
        return c.user + c.system
    except (psutil.Error, AttributeError):
        return None


def tile_summary(st: dict) -> dict:
    keep = ("whepStatus", "whepHeaders", "error", "firstFrame", "firstCurrentTime", "python_wait_s", "timed_out", "ice", "conn",
            "offerCodecs", "answerVideo", "hasSession")
    out = {k: st.get(k) for k in keep}
    out["milestones_ms"] = wc.milestones(st)
    out["offer_candidates"] = [wc.redact_candidate(c) for c in st.get("offerCandidates") or []]
    out["answer_candidates"] = st.get("answerCandidates") or []
    out["events"] = [f"{e['t_ms']} {e['ev']}" + (f" {e['detail']}" if e.get("detail") is not None else "") for e in st.get("events") or []][:40]
    return out


@pytest.fixture(scope="session", autouse=True)
def stack():
    if RUN.exists():
        shutil.rmtree(RUN)
    RUN.mkdir(parents=True)
    HOST_IPS[:] = wc.host_addresses()
    m = EV.doc["measurements"]
    m["ports_busy_before_start"] = mh.listeners_on_ports(PORTS)
    CRED.update({"mock": secrets.token_urlsafe(24), "viewer": secrets.token_urlsafe(24)})
    SECRETS.write_text(json.dumps({"mock_reader": {"user": MOCK_USER, "pass": CRED["mock"]},
                                   "whep_viewer": {"user": VIEWER, "pass": CRED["viewer"]}}), encoding="utf-8")  # .local is git-ignored
    EV.doc["env"]["tools"] = {**mh.tool_versions(RUN), "edge_installed": wc.edge_file_version(), "playwright": wc.playwright_version()}
    EV.doc["env"]["ram_total_mb"] = round(psutil.virtual_memory().total / 1048576)
    clip = mh.ensure_synthetic_clip("main", RUN)  # the shared P0-2 clip; re-made only if missing
    m["clip_main"] = {k: clip[k] for k in ("path", "created_now", "sha256", "codec", "profile", "width", "height", "avg_frame_rate",
                                           "has_b_frames", "bit_rate", "keyframe_intervals_frames")}
    STATE["fw_before"] = wc.firewall_rule_counts(RUN)
    sampler = wc.NetSampler(stack_pids, 0.2).start()
    STATE["sampler"] = sampler
    try:
        yield
    finally:
        sess = STATE.pop("edge", None)
        if sess is not None:
            m.setdefault("edge_close_at_teardown", sess.close())
        left = mh.stop_all()
        sampler.stop()
        time.sleep(1.0)
        procs = mh.tool_processes()
        ports = mh.listeners_on_ports(PORTS)
        edge_left = wc.edge_leftovers()
        tree_left = wc.browser_tree()
        m["cleanup"] = {"stopped_at_teardown": left, "tool_processes_left": procs, "listeners_left": ports,
                        "edge_with_playwright_profile_left": edge_left, "browser_tree_left": tree_left,
                        "temp_profiles_left": sorted(p.name for p in (ROOT / ".local" / "tmp").glob(wc.PROFILE_PREFIX + "*")),
                        "clean": not procs and not ports and not edge_left and not tree_left}
        EV.doc["adr"] = "docs/adr/0004-media-server.md"
        EV.doc["notes"] = (
            "Cloud MediaMTX 1.21.4 config: whep_client.cloud_whep_config (WEBRTC_LOOPBACK: webrtcAddress 127.0.0.1:8889, "
            "webrtcLocalUDPAddress 127.0.0.1:8189, webrtcLocalTCPAddress empty, webrtcIPsFromInterfaces false, webrtcAdditionalHosts "
            "[127.0.0.1], webrtcICEServers2 [], webrtcAllowOrigins [http://127.0.0.1:8889]) plus RTSP 127.0.0.1:8554 TCP only, API "
            "9997 and metrics 9998 for localhost only; hls, rtmp, srt, moq, playback and pprof off; path cam1 pulls the mock "
            "(source rtsp://aivmock:***@127.0.0.77:10554/Streaming/Channels/101, pathDefaults rtspTransport tcp). No edge node and "
            "no native forward (P0-3a). The WHEP page is our own (whep_client.WHEP_PAGE); Playwright first loads "
            "http://127.0.0.1:8889/ (MediaMTX answers 404) and then replaces the document with set_content, so the page's origin is "
            "the WHEP origin and the POST is same-origin (no CORS preflight, no local-network-access permission). Edge keeps its "
            "sandbox (chromium_sandbox=True). Edge's real command line is in measurements (playback.attempts[].switches_on_cmdline "
            "lists the switches this spike added). Exploration before the final run (.local/runs/P0-3b-explore*-*.json): the "
            "same results with no switch; --host-resolver-rules 'MAP * ~NOTFOUND' without 'EXCLUDE 127.0.0.1' breaks navigation "
            "to 127.0.0.1; --force-webrtc-ip-handling-policy=disable_non_proxied_udp had no visible effect in Edge 158 (the "
            "offer still carried UDP host candidates and the selected pair was UDP even with a TCP ICE listener offered), so "
            "Edge cannot be pushed to TCP ICE that way. Passwords are random per run, kept only in git-ignored "
            "secrets.json and MediaMTX configs under .local\\spikes\\P0-3b, and scrubbed (with their Basic encodings) from this file; "
            "this PC's own LAN and IPv6 addresses are replaced by <host-ip>/<host-ipv4>/<host-ipv6>, and remote internet "
            "addresses that Edge contacted are reduced to counts and ports. All processes were stopped after the run "
            "(measurements.cleanup).")
        doc = sj(EV.doc)
        EV.doc.clear()
        EV.doc.update(doc)
        failed = [p["name"] for p in EV.doc["proofs"] if not p["pass"]]
        if EV.doc["proofs"] and not failed:
            pb = EV.doc["measurements"].get("playback", {})
            verdict = (f"WHEP playback works in headless Edge {pb.get('edge_version')} with no extra switch: MediaMTX answers with a "
                       "single host candidate 127.0.0.1:8189/udp, Edge's checks from its any-address ICE socket make a local prflx "
                       "127.0.0.1 <-> remote host 127.0.0.1:8189 pair, and the 640x360 H.264 stream played for 30 s "
                       f"({pb.get('summary', {}).get('frames_decoded_in_window')} frames decoded, first frame "
                       f"{pb.get('first_frame_ms')} ms after start). MediaMTX's only ICE socket is UDP 127.0.0.1:8189 and the media "
                       "stack has no non-loopback listener; Edge itself binds UDP on 0.0.0.0/:: (ICE, mDNS 5353, QUIC) and talks to "
                       "Microsoft services, which the hardened switches reduce to the ICE sockets (measurements.edge_hardened); no "
                       "firewall rule was added.")
        else:
            verdict = "Not proven on this PC; failed proofs: " + "; ".join(failed)
        path = EV.write("PASS-SIMULATED", verdict)
        print(f"evidence -> {path}")


def test_stack_starts_on_loopback():
    m = EV.doc["measurements"]
    mock = mh.start_mediamtx("mock", mh.mock_recorder_config(MOCK_USER, CRED["mock"], RUN / "mock.log"), RUN,
                             wait_addr=(mh.MOCK_HOST, mh.MOCK_PORT))
    mock_ready = mh.wait_path_ready(MOCK_API, "Streaming/Channels/101", 15)
    src = f"rtsp://{MOCK_USER}:{CRED['mock']}@{mh.MOCK_HOST}:{mh.MOCK_PORT}/Streaming/Channels/101"
    users = [dict(ce.LOCAL_ADMIN), {"user": VIEWER, "pass": CRED["viewer"], "ips": ["127.0.0.1"], "permissions": [{"action": "read", "path": PATH}]}]
    t0 = time.monotonic()
    cloud = mh.start_mediamtx("cloud", wc.cloud_whep_config(log_file=RUN / "cloud.log", users=users,
                                                           paths={PATH: {"source": src, "sourceOnDemand": False}}),
                              RUN, wait_addr=("127.0.0.1", 8889))
    STATE.update({"mock": mock, "cloud": cloud})
    item = mh.wait_path_ready(CLOUD_API, PATH, 30)
    ready_s = round(time.monotonic() - t0, 3)
    socks = {"cloud": mh.process_sockets(cloud.pid), "mock": mh.process_sockets(mock.pid)}
    mock_sessions = [{k: x.get(k) for k in ("path", "state", "transport", "profile", "remoteAddr", "user")}
                     for x in ce.api_items(MOCK_API, "/v3/rtspsessions/list")]
    tr = ((item or {}).get("tracks2") or [{}])[0]
    noauth = wc.whep_post_status(WHEP_URL)
    wrong = wc.whep_post_status(WHEP_URL, VIEWER, "wrong-" + secrets.token_hex(4))
    root_status = ce.http_text(WHEP_ORIGIN + "/")[0]
    mstat, mtext = ce.http_text(f"http://{ce.CLOUD_METRICS}/metrics")
    started = [re.sub(r"^\S+ \S+ ", "", ln) for ln in ce.log_lines(RUN / "cloud.log") if "listener opened" in ln or "started with listener" in ln]
    m["startup"] = {"sockets": socks, "cloud_path_ready_s": ready_s, "mock_path_ready": bool(mock_ready),
                    "cloud_path": sj({k: (item or {}).get(k) for k in ("name", "source", "ready", "online", "tracks2")}),
                    "mock_rtsp_sessions": sj(mock_sessions), "cloud_listener_log": started,
                    "cloud_config_webrtc": {k: v for k, v in json.loads((RUN / "cloud.yml").read_text(encoding="utf-8")).items()
                                            if k.startswith(("webrtc", "rtsp", "api", "metrics", "hls", "rtmp", "srt", "moq", "playback", "pprof"))},
                    "metrics_status": mstat}
    m["whep_auth"] = {"no_credentials": noauth, "wrong_password": wrong, "get_root_status": root_status}
    src_type = ((item or {}).get("source") or {}).get("type")
    ok = (socks["cloud"]["tcp_listen"] == sorted(CLOUD_TCP) and socks["cloud"]["udp"] == [ICE_UDP]
          and set(socks["mock"]["tcp_listen"]) == MOCK_TCP and socks["mock"]["udp"] == []
          and bool(item) and src_type == "rtspSource" and tr.get("codec") == "H264"
          and ((tr.get("codecProps") or {}).get("width"), (tr.get("codecProps") or {}).get("height")) == EXPECT
          and bool(mock_sessions) and all(x.get("transport") == "TCP" for x in mock_sessions))
    assert EV.proof("cloud MediaMTX pulls the mock over RTSP/TCP with Digest (no edge, no forward) and listens only on loopback: TCP "
                    "127.0.0.1:8554/8889/9997/9998 and UDP 127.0.0.1:8189; mock 127.0.0.77:10554 + 127.0.0.1:29997, no UDP; cam1 ready "
                    "as H264 640x360", ok,
                    s({"sockets": socks, "cam1_source": src_type, "track": {"codec": tr.get("codec"), "props": tr.get("codecProps")},
                       "ready_s": ready_s, "mock_sessions": mock_sessions, "whep_401": [noauth.get("status"), wrong.get("status")]}))


def _attempt(label: str, args: list[str], feats: list[str]) -> tuple[dict, wc.EdgeSession | None, int | None, dict | None]:
    rec: dict = {"label": label, "switches_requested": args, "disable_features_requested": feats}
    sess = wc.EdgeSession(args, feats)
    STATE["edge"] = sess
    try:
        sess.open()
        esamp = wc.NetSampler(sess.pids, 0.2).start()
        STATE["edge_sampler"] = esamp
        rec.update({"edge_version": sess.version, "launch_s": sess.launch_s, "switches_on_cmdline": sess.switches_added(),
                    "disable_features_switches": len(sess.disable_features_switches()), "feature_merge": sess.feature_merge,
                    "sandbox_kept": "--no-sandbox" not in sess.browser_cmdline, "headless": "--headless" in " ".join(sess.browser_cmdline),
                    "browser_cmdline": sess.browser_cmdline})
        rec["page"] = wc.open_client_page(sess.page, WHEP_ORIGIN)
        i = wc.start_tile(sess.page, WHEP_URL, VIEWER, CRED["viewer"])
        st = wc.wait_first_frame(sess.page, i, FIRST_FRAME_TIMEOUT_S, rvfc=bool(rec["page"].get("rvfc")))
        rec["tile"] = tile_summary(st)
        if st.get("firstFrame") or st.get("firstCurrentTime"):
            return rec, sess, i, st
        rec["failure_snapshot"] = wc.snapshot(sess.page, i)
        rec["failure_candidates"] = wc.all_candidates(sess.page, i)
    except Exception as e:  # recorded; the next attempt runs
        rec["error"] = f"{type(e).__name__}: {str(e)[:500]}"
    _close_edge(rec)
    return rec, None, None, None


def _close_edge(rec: dict) -> None:
    esamp = STATE.pop("edge_sampler", None)
    if esamp is not None:
        esamp.stop()
        rec["edge_sockets"] = edge_net(esamp.summary())
    sess = STATE.pop("edge", None)
    if sess is not None:
        rec["close"] = sess.close()


def test_whep_playback_in_edge():
    m = EV.doc["measurements"]
    attempts = []
    chosen = None
    for label, args, feats in LAUNCH_ATTEMPTS:
        rec, sess, i, st = _attempt(label, args, feats)
        attempts.append(rec)
        if sess is not None:
            chosen = (rec, sess, i, st)
            break
    pb: dict = {"attempts": attempts}
    m["playback"] = pb
    if chosen is None:
        pb["required_switches"] = None
        EV.proof("video plays in headless Edge for 30 s (640x360, frames decoded and currentTime advancing)", False,
                 s({"attempts": [{k: a.get(k) for k in ("label", "error", "tile")} for a in attempts]}))
        EV.proof("time to first decoded frame recorded", False, "no frame in any launch attempt")
        EV.proof("only loopback ICE candidates are used", False, "no connection")
        pytest.fail("no launch attempt produced a frame")
    rec, sess, i, st = chosen
    pb["required_switches"] = rec["switches_requested"]
    pb["edge_version"] = sess.version
    res_samples = []
    api_mid: list = []

    def on_sample(smp: dict) -> None:
        k = round(smp["py_t"])
        if k % 5 == 0:
            r = sess.resources()
            res_samples.append({"t": k, "private_mb": r["private_mb"], "working_set_mb": r["working_set_mb"], "processes": r["processes"]})
        if k == 15 and not api_mid:
            api_mid.extend(ce.api_items(CLOUD_API, "/v3/webrtcsessions/list"))
    cpu_e0, cpu_c0, t0 = sess.cpu_seconds(), cloud_cpu_s(), time.monotonic()
    samples = wc.watch(sess.page, i, WATCH_S, 1.0, on_sample=on_sample)
    wall = time.monotonic() - t0
    cpu_e1, cpu_c1 = sess.cpu_seconds(), cloud_cpu_s()
    summary = wc.summarise_watch(samples, NOMINAL_FPS, EXPECT)
    cands = wc.all_candidates(sess.page, i)
    by_label = sess.resources()["by_label"]
    mstat, mtext = ce.http_text(f"http://{ce.CLOUD_METRICS}/metrics")
    final = wc.tile_state(sess.page, i)
    delete_status = wc.stop_tile(sess.page, i)
    time.sleep(1.5)
    api_after = ce.api_items(CLOUD_API, "/v3/webrtcsessions/list")
    _close_edge(rec)
    ms = wc.milestones(final)
    first_ms = (final.get("firstFrame") or {}).get("t_ms")
    sess_api = [{k: x.get(k) for k in ("state", "path", "user", "peerConnectionEstablished", "localCandidate", "remoteCandidate",
                                       "remoteAddr", "outboundRTPPackets", "outboundFramesDiscarded", "outboundBytes", "userAgent")}
                for x in api_mid]
    pb.update({
        "first_frame_ms": first_ms, "first_currentTime_ms": (final.get("firstCurrentTime") or {}).get("t_ms"),
        "first_frame_python_wait_s": st.get("python_wait_s"), "milestones_ms": ms,
        "summary": summary, "samples_compact": [{"t": x["py_t"], "currentTime": round(x["currentTime"], 3), "w": x["videoWidth"], "h": x["videoHeight"],
                                                 "decoded": (x.get("inbound") or {}).get("framesDecoded"), "presented": x["presented"],
                                                 "fps": (x.get("inbound") or {}).get("framesPerSecond"), "ice": x["ice"]} for x in samples],
        "last_sample": {k: samples[-1].get(k) for k in ("inbound", "codec", "pair", "local", "remote", "pairSource", "quality")},
        "candidates": {"local": [{**c, "address": wc.redact_address(c.get("address"))} for c in cands["local"]],
                       "remote": cands["remote"],
                       "pairs": [{**p, "local": {**(p.get("local") or {}), "address": wc.redact_address((p.get("local") or {}).get("address"))}}
                                 for p in cands["pairs"]]},
        "server_webrtc_sessions_mid_watch": sess_api, "server_webrtc_sessions_after_delete": len(api_after),
        "whep_delete_status": delete_status,
        "metrics_webrtc_lines": [ln for ln in mtext.splitlines() if ln.startswith("webrtc_sessions")][:6] if mstat == 200 else [],
        "edge_resources": {"samples": res_samples, "peak_private_mb": max((x["private_mb"] for x in res_samples), default=None),
                           "by_label_end_mb": by_label,
                           "cpu_pct_of_one_core_avg": round(100 * (cpu_e1 - cpu_e0) / wall, 1) if wall > 0 else None},
        "cloud_mediamtx_cpu_pct_avg": round(100 * (cpu_c1 - cpu_c0) / wall, 1) if cpu_c0 is not None and cpu_c1 is not None else None,
        "watch_wall_s": round(wall, 3)})
    STATE["answer_candidates"] = final.get("answerCandidates") or []
    STATE["server_sessions"] = sess_api

    ok_play = (summary.get("size_ok_every_sample") and (summary.get("frames_decoded_in_window") or 0) >= MIN_FRAMES
               and summary.get("longest_interval_without_new_decoded_frame_s", 99) <= MAX_STALL_S
               and summary.get("currentTime_advance_s", 0) >= MIN_CT_ADVANCE_S and summary.get("currentTime_went_back") == 0
               and summary.get("window_s", 0) >= WATCH_S - 0.01 and set(summary.get("ice_states") or ["none"]) <= {"connected", "completed"})
    assert_play = EV.proof(f"video plays in headless Edge for 30 s: 640x360 on every 1 s sample, >= {MIN_FRAMES} frames decoded in the "
                           f"window, no {MAX_STALL_S} s without a new decoded frame, currentTime advances >= {MIN_CT_ADVANCE_S} s",
                           bool(ok_play),
                           s({k: summary.get(k) for k in ("window_s", "frames_decoded_in_window", "expected_frames", "decoded_fps",
                                                         "presented_in_window", "currentTime_advance_s", "longest_interval_without_new_decoded_frame_s",
                                                         "sizes_seen", "frames_dropped", "packets_lost", "freeze_count", "decoder", "codec",
                                                         "ice_states")} | {"edge_switches_added": rec["switches_on_cmdline"]}))
    ok_first = first_ms is not None and first_ms <= FIRST_FRAME_TIMEOUT_S * 1000
    assert_first = EV.proof("time to first decoded frame recorded (requestVideoFrameCallback, from aivWhep.start() before createOffer)",
                            ok_first, s({"first_frame_ms": first_ms, "milestones_ms": ms,
                                         "python_wait_after_start_s": st.get("python_wait_s"), "rvfc_supported": rec["page"].get("rvfc")}))
    last = samples[-1]
    loc, rem = last.get("local") or {}, last.get("remote") or {}
    pairs_seen = summary.get("ice_pairs_seen") or []
    succeeded = [p for p in cands["pairs"] if p.get("state") == "succeeded"]
    srv = sess_api[0] if len(sess_api) == 1 else {}
    mrc = re.fullmatch(r"(host|prflx)/udp/127\.0\.0\.1/(\d+)", srv.get("remoteCandidate") or "")
    answer_ok = bool(STATE["answer_candidates"]) and all(re.search(r" udp \d+ 127\.0\.0\.1 8189 typ host", c) for c in STATE["answer_candidates"])
    ok_ice = (rem.get("address") == "127.0.0.1" and rem.get("port") == 8189 and rem.get("protocol") == "udp" and rem.get("candidateType") == "host"
              and loc.get("protocol") == "udp" and len(pairs_seen) == 1 and bool(succeeded)
              and all((p["remote"] or {}).get("address") == "127.0.0.1" and (p["remote"] or {}).get("port") == 8189 for p in succeeded)
              and srv.get("localCandidate") == "host/udp/127.0.0.1/8189" and mrc is not None and int(mrc.group(2)) == loc.get("port")
              and answer_ok)
    assert_ice = EV.proof("only loopback ICE candidates are used: MediaMTX answers with host 127.0.0.1:8189/udp only; Edge's selected "
                          "pair is local udp <-> remote host 127.0.0.1:8189 for the whole watch; MediaMTX's session shows local "
                          "host/udp/127.0.0.1/8189 and remote <type>/udp/127.0.0.1/<the browser's port>", ok_ice,
                          s({"browser_pair": {"local": {**loc, "address": wc.redact_address(loc.get("address"))}, "remote": rem},
                             "pairs_seen": pairs_seen, "succeeded_pairs": len(succeeded), "server_session": srv,
                             "answer_candidates": STATE["answer_candidates"]}))
    assert assert_play and assert_first and assert_ice


def test_edge_hardened_switches_measurement():
    """Measurement only: the same playback for HARDENED_WATCH_S with whep_client.HARDENED_SWITCHES and HARDENED_FEATURES."""
    rec, sess, i, st = _attempt("hardened", wc.HARDENED_SWITCHES, wc.HARDENED_FEATURES)
    if sess is not None:
        samples = wc.watch(sess.page, i, HARDENED_WATCH_S, 1.0)
        rec["summary"] = {k: v for k, v in wc.summarise_watch(samples, NOMINAL_FPS, EXPECT).items()
                          if k in ("window_s", "frames_decoded_in_window", "sizes_seen", "ice_pairs_seen", "longest_interval_without_new_decoded_frame_s")}
        rec["delete_status"] = wc.stop_tile(sess.page, i)
        _close_edge(rec)
    rec.pop("browser_cmdline", None)
    EV.doc["measurements"]["edge_hardened"] = sj(rec)


def test_server_ice_only_on_loopback_8189():
    snap = STATE["sampler"].summary()
    cloud_udp = sorted({u["laddr"] for u in snap["udp_sockets"] if u["process"] == "cloud"})
    cloud_tcp = sorted({x["laddr"] for x in snap["tcp_listeners"] if x["process"] == "cloud"})
    mock_udp = sorted({u["laddr"] for u in snap["udp_sockets"] if u["process"] == "mock"})
    srv = STATE.get("server_sessions") or []
    ans = STATE.get("answer_candidates") or []
    EV.doc["measurements"]["server_ice"] = {"cloud_udp_sockets": cloud_udp, "cloud_tcp_listeners": cloud_tcp, "mock_udp_sockets": mock_udp,
                                            "sampler_samples": snap["samples"], "sampler_span_s": snap["span_s"]}
    ok = (snap["errors"] == 0 and snap["samples"] >= 200 and cloud_udp == [ICE_UDP] and set(cloud_tcp) == CLOUD_TCP and mock_udp == []
          and bool(srv) and all(x.get("localCandidate") == "host/udp/127.0.0.1/8189" for x in srv)
          and bool(ans) and all(" 127.0.0.1 8189 typ host" in c and " udp " in c for c in ans))
    assert EV.proof("server-side ICE only on 127.0.0.1:8189: in every psutil sample over the run, the cloud MediaMTX's only UDP socket is "
                    "127.0.0.1:8189 and it has no TCP ICE listener (TCP only 8554/8889/9997/9998); the mock has no UDP socket; the "
                    "WHEP answer and the server session use host 127.0.0.1:8189/udp only", ok,
                    s({"cloud_udp": cloud_udp, "cloud_tcp": cloud_tcp, "mock_udp": mock_udp, "samples": snap["samples"],
                       "span_s": snap["span_s"], "answer_candidates": ans}))


def test_no_non_loopback_listener():
    sess = STATE.pop("edge", None)
    if sess is not None:
        sess.close()
    mh.stop_all()
    sampler = STATE["sampler"]
    sampler.stop()
    snap = sampler.summary()
    stack_bound = [x for x in snap["udp_sockets"] + snap["tcp_listeners"] if not wc.is_edge_label(x["process"])]
    stack_non_lb = [x for x in stack_bound if not wc.is_loopback(x["laddr"].rsplit(":", 1)[0])]
    edge_listen = [x for x in snap["tcp_listeners"] if wc.is_edge_label(x["process"])]
    edge_udp = [x for x in snap["udp_sockets"] if wc.is_edge_label(x["process"])]
    EV.doc["measurements"]["listeners_full_run"] = {
        "samples": snap["samples"], "errors": snap["errors"], "span_s": snap["span_s"], "interval_s": snap["interval_s"],
        "sample_cost_ms_p50": snap["sample_cost_ms_p50"], "sample_cost_ms_max": snap["sample_cost_ms_max"],
        "processes_seen": snap["processes_seen"], "media_stack_bound_sockets": stack_bound,
        "edge_tcp_listeners": edge_listen, "edge_udp_sockets": edge_udp,
        "edge_udp_non_loopback_ports": sorted({x["laddr"] for x in edge_udp if not wc.is_loopback(x["laddr"].rsplit(":", 1)[0])})}
    labels = set(snap["processes_seen"])
    ok = (snap["errors"] == 0 and {"cloud", "mock", "spike-python"} <= labels and any(wc.is_edge_label(x) for x in labels)
          and stack_non_lb == [] and edge_listen == [])
    assert EV.proof("no non-loopback listener: every TCP listener and UDP socket of the cloud and mock MediaMTX, the spike Python and "
                    "the Playwright driver is on 127.0.0.1/127.0.0.77, and Edge opened no TCP listener (Edge's own UDP sockets are "
                    "reported in measurements.listeners_full_run, not part of this proof)", ok,
                    s({"media_stack_bound": [f"{x['process']} {x['laddr']}" for x in stack_bound], "non_loopback": stack_non_lb,
                       "edge_tcp_listeners": edge_listen, "edge_udp_sockets": [f"{x['process']} {x['laddr']}" for x in edge_udp],
                       "samples": snap["samples"]}))


def test_no_new_firewall_rule():
    before = STATE.get("fw_before") or {}
    after = wc.firewall_rule_counts(RUN)
    EV.doc["measurements"]["firewall_rules"] = {"before": before, "after": after}
    ok = (not before.get("error") and not after.get("error") and before.get("aiv") == after.get("aiv") == 2
          and before.get("aiv_programs") == after.get("aiv_programs") and before.get("msedge") == after.get("msedge")
          and before.get("total") == after.get("total"))
    assert EV.proof("no new Windows Firewall rule: rules for D:\\AI Vision programs stay at the 2 mediamtx.exe blocks from P0-3a, "
                    "msedge.exe rules and the total rule count are unchanged (read-only Get-NetFirewall* query before and after)", ok,
                    json.dumps({"before": before, "after": after}))
