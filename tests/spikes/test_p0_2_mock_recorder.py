"""Spike P0-2: mock recorder loop (docs/phases/PHASE0_SPIKES.md section 3).

Makes the shared synthetic clips in .local\\media (FFmpeg testsrc2, libopenh264, 10 fps, GOP 20, no B-frames), then runs
the mock recorder: one MediaMTX 1.21.4 with its RTSP listener on 127.0.0.77:10554, RTSP Digest only (one read-only
user whose random password is generated at run time and kept only in .local\\spikes\\P0-2), Hikvision-style paths
Streaming/Channels/101 (640x360 main) and Streaming/Channels/102 (320x180 sub) served from alwaysAvailableFile.
Proves: authenticated TCP reads decode H.264 with no B-frames at the right size; a wrong password gets 401; the loop
runs 120 s with no frame gap above 2 s; 127.0.0.77 binds. The FFmpeg-publisher variant is smoke-tested for P0-8.

Run: scripts\\aiv.ps1 heavy -Label P0-2 -- .local\\.venv\\Scripts\\python.exe -m pytest tests\\spikes\\test_p0_2_mock_recorder.py -q -s
Writes docs\\evidence\\spikes\\P0-2.json.
"""
from __future__ import annotations

import json
import secrets
import shutil
import socket
import threading
import time

import psutil
import pytest

import media_helpers as mh
from evidence import ROOT, Evidence

RUN = ROOT / ".local" / "spikes" / "P0-2" / "run"
SECRETS = ROOT / ".local" / "spikes" / "P0-2" / "secrets.json"
API = "http://" + mh.MOCK_API
LOOP_READ_S = 125.0  # read a little longer than the 120 s criterion
LOOP_MIN_S = 120.0
MAX_GAP_S = 2.0
EXPECT = {"Streaming/Channels/101": (640, 360), "Streaming/Channels/102": (320, 180)}
USER = "aivmock"
CRED: dict[str, str] = {}
STATE: dict = {}
EV = Evidence("P0-2", "Can a MediaMTX mock recorder on 127.0.0.77:10554 serve looping synthetic H.264 main and sub streams on "
                      "Hikvision-style paths behind RTSP Digest auth, over TCP, for 120 s without a frame gap above 2 s?",
              simulated=["mock recorder: MediaMTX 1.21.4 alwaysAvailableFile on 127.0.0.77:10554 stands in for a real NVR/camera",
                         "synthetic video: FFmpeg testsrc2 encoded with libopenh264 (no camera footage)",
                         "loopback network: client and recorder on the same PC (127.0.0.1 -> 127.0.0.77), no LAN"])


def url(path: str, password: str | None = None) -> str:
    return f"rtsp://{USER}:{password if password is not None else CRED['reader']}@{mh.MOCK_HOST}:{mh.MOCK_PORT}/{path}"


def s(text) -> str:
    """Evidence-safe text: secrets removed."""
    return mh.scrub(text if isinstance(text, str) else json.dumps(text, default=str), *CRED.values())


@pytest.fixture(scope="session", autouse=True)
def mock_recorder():
    if RUN.exists():
        shutil.rmtree(RUN)
    RUN.mkdir(parents=True)
    CRED.update({"reader": secrets.token_urlsafe(24), "inner_publisher": secrets.token_urlsafe(24)})
    SECRETS.write_text(json.dumps({"mock_reader": {"user": USER, "pass": CRED["reader"]},
                                   "inner_publisher": {"user": "aivpub", "pass": CRED["inner_publisher"]}}), encoding="utf-8")  # .local is git-ignored
    EV.doc["env"]["tools"] = mh.tool_versions(RUN)
    EV.doc["env"]["ram_total_mb"] = round(psutil.virtual_memory().total / 1048576)
    EV.doc["measurements"]["method"] = "alwaysAvailableFile"
    try:
        yield
    finally:
        left = mh.stop_all()
        time.sleep(1.0)
        procs = mh.tool_processes()
        ports = mh.listeners_on_ports([mh.MOCK_PORT, mh.MOCK_INNER_PORT, 29997])
        m = EV.doc["measurements"]
        m["cleanup"] = {"stopped_at_teardown": left, "tool_processes_left": procs, "listeners_left": ports}
        EV.doc["notes"] = (
            "Method: MediaMTX 1.21.4 supports pathDefaults/paths 'alwaysAvailable' + 'alwaysAvailableFile' (documented in its "
            "reference mediamtx.yml: an MP4 played on repeat while no publisher is connected), so the mock recorder needs no FFmpeg "
            "process: one MediaMTX serves both paths, paths report ready=true, online=false, source=null. The FFmpeg variant "
            "(-re -stream_loop -1 -c copy publishing over RTSP/TCP to an inner MediaMTX on 127.0.0.1:10555, re-served by a facade on "
            "127.0.0.77:10554) was smoke-tested only (measurements.alternative_ffmpeg_publisher, not a proof). MediaMTX's Digest realm "
            "is 'ipcam' and only MD5 is offered. The clip encode asked for -profile:v constrained_baseline; libopenh264 warned that "
            "it maps that request to its default profile, which is Constrained Baseline (avc1.42c016), as ffprobe confirms. "
            "Password random per run, kept only in git-ignored .local (the MediaMTX config there needs it in clear text for Digest); "
            "it is scrubbed from this file. Frame timing comes from a minimal Python RTSP client reading RTP interleaved over TCP "
            "(arrival of each frame's marker-bit packet, time.monotonic) and from FFmpeg decoding every frame (framemd5 with "
            "wall-clock timestamps). All processes stopped after the run.")
        doc = json.loads(s(json.dumps(EV.doc, default=str)))
        EV.doc.clear()
        EV.doc.update(doc)
        path = EV.write("PASS-SIMULATED",
                        "The mock recorder works on this PC: MediaMTX 1.21.4 alwaysAvailableFile on 127.0.0.77:10554 serves the 640x360 "
                        "main (Streaming/Channels/101) and 320x180 sub (Streaming/Channels/102) synthetic H.264 loops behind RTSP Digest; "
                        "authenticated TCP reads decode with no B-frames, wrong passwords and Basic get 401, UDP transport is refused, and "
                        "a 120 s read of both paths showed no frame gap above 2 s with continuous RTP timestamps across the loop point.")
        print(f"evidence -> {path}")


def test_synthetic_clips():
    out = {}
    for kind in ("main", "sub"):
        prev = mh.sha256(mh.clip_path(kind)) if mh.clip_path(kind).exists() else None
        info = mh.ensure_synthetic_clip(kind, RUN, force=True)
        info["sha256_previous_copy"] = prev
        info["deterministic_reencode"] = (prev == info["sha256"]) if prev else None
        out[kind] = info
    EV.doc["measurements"]["clips"] = out
    ok = True
    for kind, info in out.items():
        c = mh.CLIPS[kind]
        ok &= (info["codec"] == "h264" and info["has_b_frames"] == 0 and info["width"] == c["width"] and info["height"] == c["height"]
               and info["avg_frame_rate"] == "10/1" and info["packets"] == 300 and abs(info["duration_s"] - 30.0) < 0.05
               and info["keyframe_intervals_frames"] == [20] and info["pts_equals_dts_all_packets"])
    main_kbps = out["main"]["bit_rate"] / 1000
    ok &= 400 <= main_kbps <= 600
    assert EV.proof("synthetic clips: H.264 (libopenh264) 30 s, 10 fps, 300 frames, GOP 20, no B-frames; main 640x360 ~500 kb/s, sub 320x180",
                    ok, s({k: {x: v[x] for x in ("path", "profile", "width", "height", "avg_frame_rate", "has_b_frames", "packets",
                                                  "duration_s", "bit_rate", "keyframe_intervals_frames", "pts_equals_dts_all_packets", "sha256")}
                           for k, v in out.items()}))


def test_mock_starts_and_binds_127_0_0_77():
    log = RUN / "mock.log"
    cfg = mh.mock_recorder_config(USER, CRED["reader"], log)
    t0 = time.monotonic()
    p = mh.start_mediamtx("mock", cfg, RUN, wait_addr=(mh.MOCK_HOST, mh.MOCK_PORT))
    STATE["mock"] = p
    listen_s = time.monotonic() - t0
    ready = {name: mh.wait_path_ready(API, name, 15) for name in mh.MOCK_PATHS}
    ready_s = time.monotonic() - t0
    socks = mh.process_sockets(p.pid)
    refused_on_127_0_0_1 = False
    try:
        with socket.create_connection(("127.0.0.1", mh.MOCK_PORT), timeout=2):
            pass
    except OSError:
        refused_on_127_0_0_1 = True
    started = [ln for ln in mh.log_tail(log).splitlines() if "started with listener" in ln]
    EV.doc["measurements"]["startup"] = {"listen_s": round(listen_s, 3), "paths_ready_s": round(ready_s, 3), "sockets": socks,
                                         "log": [ln.split(" ", 2)[-1] for ln in started]}
    EV.doc["measurements"]["api_paths_at_start"] = {k: ({x: v.get(x) for x in ("ready", "available", "online", "source", "tracks2")} if v else None)
                                                    for k, v in ready.items()}
    assert EV.proof("binding 127.0.0.77 works: RTSP listens only on 127.0.0.77:10554 (API on 127.0.0.1:29997), no UDP socket, 127.0.0.1:10554 refused",
                    socks["tcp_listen"] == ["127.0.0.1:29997", "127.0.0.77:10554"] and socks["udp"] == [] and refused_on_127_0_0_1,
                    s({"sockets": socks, "127.0.0.1:10554 refused": refused_on_127_0_0_1, "log": started}))
    ok = all(v and v.get("ready") and v.get("online") is False and v.get("source") is None
             and v["tracks2"][0]["codec"] == "H264"
             and (v["tracks2"][0]["codecProps"]["width"], v["tracks2"][0]["codecProps"]["height"]) == EXPECT[k]
             for k, v in ready.items())
    assert EV.proof("alwaysAvailableFile serves both Hikvision-style paths with no publisher (API: ready, offline segment, H264 at the clip size)",
                    ok, s(EV.doc["measurements"]["api_paths_at_start"]))


def test_digest_only_and_wrong_password_rejected():
    path = "Streaming/Channels/101"
    noauth = mh.rtsp_describe(mh.MOCK_HOST, mh.MOCK_PORT, path)
    wrong = mh.rtsp_describe(mh.MOCK_HOST, mh.MOCK_PORT, path, USER, "wrong-" + secrets.token_hex(4))
    basic = mh.rtsp_describe(mh.MOCK_HOST, mh.MOCK_PORT, path, USER, CRED["reader"], auth="basic")
    right = mh.rtsp_describe(mh.MOCK_HOST, mh.MOCK_PORT, path, USER, CRED["reader"])
    probe_wrong = mh.ffprobe_json(url(path, "not-the-password"), RUN, "probe-wrong-password")
    chal = noauth.get("steps", [{}])[0].get("www_authenticate", [])
    log_fail = sum("failed to authenticate" in ln for ln in mh.log_tail(RUN / "mock.log", 200000).splitlines())
    EV.doc["measurements"]["auth"] = {"no_credentials": noauth, "wrong_password_digest": wrong, "basic_with_right_password": basic,
                                      "right_password_digest": {k: right.get(k) for k in ("status", "steps", "auth_used", "elapsed_s", "local", "peer")},
                                      "ffprobe_wrong_password": {"returncode": probe_wrong.get("returncode"), "error": probe_wrong.get("error")},
                                      "mediamtx_log_failed_to_authenticate": log_fail}
    assert EV.proof("RTSP Digest is the only scheme: no-credential DESCRIBE gets 401 with a Digest challenge only, the right password "
                    "sent as Basic gets 401, the right password via Digest gets 200",
                    noauth.get("status") == 401 and bool(chal) and all(c.lower().startswith("digest") for c in chal)
                    and basic.get("status") == 401 and basic.get("auth_used") == "basic"
                    and right.get("status") == 200 and right.get("auth_used") == "digest",
                    s({"challenge": chal, "basic (pre-emptive, right password)": basic.get("status"), "digest right": right.get("status")}))
    assert EV.proof("wrong password rejected with 401 Unauthorized (raw Digest client and ffprobe)",
                    wrong.get("status") == 401 and [st["status"] for st in wrong.get("steps", [])] == [401, 401]
                    and probe_wrong.get("returncode") not in (0, None) and "401" in (probe_wrong.get("error") or ""),
                    s({"digest steps": [st["status"] for st in wrong.get("steps", [])], "ffprobe": probe_wrong.get("error"),
                       "server log 'failed to authenticate' lines": log_fail}))


def test_authenticated_tcp_read_decodes_h264_without_b_frames():
    per = {}
    ok = True
    for path, (w, h) in EXPECT.items():
        info = mh.ffprobe_json(url(path), RUN, f"probe-{path.rsplit('/', 1)[-1]}")
        v = next((x for x in info.get("streams", []) if x.get("codec_type") == "video"), {})
        fr = mh.ffprobe_frame_types(url(path), RUN, 6.0, name=f"frames-{path.rsplit('/', 1)[-1]}")
        with mh.RtspClient(mh.MOCK_HOST, mh.MOCK_PORT, USER, CRED["reader"]) as c:
            rv = c.read_video(path, 3.0)
        per[path] = {"codec": v.get("codec_name"), "profile": v.get("profile"), "width": v.get("width"), "height": v.get("height"),
                     "has_b_frames": v.get("has_b_frames"), "avg_frame_rate": v.get("avg_frame_rate"), "pix_fmt": v.get("pix_fmt"),
                     "probe_error": info.get("error"), "decoded_pict_types_6s": fr["pict_types"], "decoded_sizes": fr["decoded_sizes"],
                     "decode_returncode": fr["returncode"], "setup_transport": rv.get("setup_transport"), "sdp_video": rv.get("sdp_video"),
                     "rtp_frames_3s": rv.get("frames")}
        ok &= (v.get("codec_name") == "h264" and v.get("has_b_frames") == 0 and (v.get("width"), v.get("height")) == (w, h)
               and fr["returncode"] == 0 and fr["decoded_sizes"] == [f"{w}x{h}"] and "B" not in fr["pict_types"]
               and sum(fr["pict_types"].values()) >= 30 and (rv.get("setup_transport") or "").startswith("RTP/AVP/TCP"))
    EV.doc["measurements"]["authenticated_read"] = per
    assert EV.proof("authenticated RTSP/TCP read decodes H.264 with has_b_frames=0 and only I/P pictures: 101 at 640x360, 102 at 320x180",
                    ok, s(per))
    # UDP must not be served at all (rtspTransports: [tcp])
    with mh.RtspClient(mh.MOCK_HOST, mh.MOCK_PORT, USER, CRED["reader"]) as c:
        d = c.request("DESCRIBE", c.url("Streaming/Channels/101"), {"Accept": "application/sdp"})
        base = d["headers"].get("content-base", c.url("Streaming/Channels/101") + "/")
        ctrl = mh.parse_sdp_video(d["body"])["control"] or "trackID=0"
        r = c.request("SETUP", base.rstrip("/") + "/" + ctrl, {"Transport": "RTP/AVP;unicast;client_port=41000-41001"})
    EV.doc["measurements"]["udp_setup"] = {"status": r["status"], "reason": r["reason"]}
    assert EV.proof("SETUP asking for RTP over UDP is refused (TCP only)", d["status"] == 200 and r["status"] != 200,
                    f"{r['status']} {r['reason']}")


def test_loop_runs_120s_without_gap_over_2s():
    mock = STATE["mock"]
    results: dict = {}
    decoders = {}
    for path in EXPECT:
        tag = path.rsplit("/", 1)[-1]
        decoders[path] = mh.start_ffmpeg(f"decode-{tag}", mh.ffmpeg_decode_args(url(path), RUN / f"decode-{tag}.framemd5", LOOP_READ_S), RUN)

    def reader(path: str) -> None:
        try:
            with mh.RtspClient(mh.MOCK_HOST, mh.MOCK_PORT, USER, CRED["reader"]) as c:
                results[path] = c.read_video(path, LOOP_READ_S)
        except Exception as e:  # recorded as a failed read
            results[path] = {"ok": False, "error": f"{type(e).__name__}: {e}"}
    threads = [threading.Thread(target=reader, args=(p,), daemon=True) for p in EXPECT]
    for t in threads:
        t.start()
    pp = psutil.Process(mock.pid)
    pp.cpu_percent(None)
    samples = []
    t0 = time.monotonic()
    while any(t.is_alive() for t in threads) and time.monotonic() - t0 < LOOP_READ_S + 30:
        time.sleep(5)
        try:
            mi = pp.memory_info()
            samples.append({"t": round(time.monotonic() - t0, 1), "cpu_pct": pp.cpu_percent(None),
                            "rss_mb": round(mi.rss / 1048576, 1), "private_mb": round(getattr(mi, "private", 0) / 1048576, 1)})
        except psutil.Error:
            break
    for t in threads:
        t.join(15)
    dec_rc = {p: d.wait(60) for p, d in decoders.items()}
    dec_err = {p: s(d.stderr_text()[-600:]) for p, d in decoders.items()}
    for d in decoders.values():
        d.stop()
    api_end = {it["name"]: {k: it.get(k) for k in ("ready", "online", "inboundFramesInError", "outboundBytes", "bytesSent")}
               for it in mh.api_paths(API)}
    loop = {}
    all_ok = True
    loop_ok = True
    for path in EXPECT:
        tag = path.rsplit("/", 1)[-1]
        r = results.get(path, {"ok": False, "error": "no result"})
        a = mh.rtp_frame_analysis(r, nominal_fps=10)
        frames = mh.parse_framemd5(RUN / f"decode-{tag}.framemd5") if (RUN / f"decode-{tag}.framemd5").exists() else []
        dg = mh.gap_stats([t for t, _ in frames])
        lp = mh.loop_period_stats([h for _, h in frames], 300)
        loop[path] = {"rtp": {k: r.get(k) for k in ("ok", "error", "read_s", "frames", "packets", "bytes", "rtcp_packets", "bad_packets",
                                                       "seq_lost", "keepalive_statuses", "setup_transport", "local", "peer")},
                      "rtp_analysis": a, "decoder": {"returncode": dec_rc[path], "stderr_tail": dec_err[path], "gaps": dg}, "loop": lp}
        w, m = a.get("wall", {}), a.get("media", {})
        ok = (r.get("ok") and not r.get("error") and (w.get("span_s") or 0) >= LOOP_MIN_S and w.get("max_gap_s") is not None
              and w["max_gap_s"] <= MAX_GAP_S and w.get("gaps_over_2s") == 0 and m.get("steps_over_2s") == 0
              and m.get("backwards_or_zero") == 0 and 9.5 <= (w.get("mean_fps") or 0) <= 10.5
              and dec_rc[path] == 0 and (dg.get("span_s") or 0) >= LOOP_MIN_S - 5 and dg.get("max_gap_s") is not None
              and dg["max_gap_s"] <= MAX_GAP_S)
        all_ok &= bool(ok)
        loop_ok &= bool(lp["wraps_observed"] >= 3 and lp["period_mismatches"] == 0 and lp["unique_pictures"] == 300
                        and not dec_err[path].strip())
    EV.doc["measurements"]["loop_120s"] = {"read_s": LOOP_READ_S, "per_path": loop, "mediamtx_samples": samples,
                                           "mediamtx_peak_private_mb": max((x["private_mb"] for x in samples), default=None),
                                           "mediamtx_peak_rss_mb": max((x["rss_mb"] for x in samples), default=None),
                                           "mediamtx_mean_cpu_pct": round(sum(x["cpu_pct"] for x in samples) / len(samples), 2) if samples else None,
                                           "api_paths_end": api_end}
    summary = {p: {"rtp_span_s": v["rtp_analysis"]["wall"].get("span_s"), "rtp_max_gap_s": v["rtp_analysis"]["wall"].get("max_gap_s"),
                   "rtp_p99_gap_s": v["rtp_analysis"]["wall"].get("p99_gap_s"), "rtp_frames": v["rtp"].get("frames"),
                   "rtp_mean_fps": v["rtp_analysis"]["wall"].get("mean_fps"), "media_max_step_s": v["rtp_analysis"].get("media", {}).get("max_step_s"),
                   "media_backwards": v["rtp_analysis"].get("media", {}).get("backwards_or_zero"), "seq_lost": v["rtp"].get("seq_lost"),
                   "decoded_frames": v["decoder"]["gaps"].get("frames"), "decoded_span_s": v["decoder"]["gaps"].get("span_s"),
                   "decoded_max_gap_s": v["decoder"]["gaps"].get("max_gap_s")} for p, v in loop.items()}
    EV.doc["measurements"]["loop_120s_summary"] = summary
    assert EV.proof("loop runs >= 120 s on both paths with no frame gap above 2 s (RTP frame arrivals, RTP timestamps and decoded frames), ~10 fps",
                    all_ok, s(summary))
    assert EV.proof("the 30 s clip really loops: decoded pictures repeat exactly every 300 frames, >= 3 wraps per path, no decoder warnings",
                    loop_ok, s({p: {k: v["loop"][k] for k in ("decoded", "unique_pictures", "wraps_observed", "period_mismatches")}
                                for p, v in loop.items()}))


def test_alternative_ffmpeg_publisher_smoke():
    """Not a proof: the FFmpeg-publisher variant (inner MediaMTX 127.0.0.1:10555 + facade 127.0.0.77:10554) for P0-8's reference."""
    if STATE.get("mock"):
        STATE["mock"].stop()  # frees 127.0.0.77:10554 and 127.0.0.1:29997
    res: dict = {"topology": "FFmpeg -re -stream_loop -1 -c copy -> RTSP/TCP -> inner MediaMTX 127.0.0.1:10555 -> facade MediaMTX "
                             "127.0.0.77:10554 (path source rtsp://127.0.0.1:10555/..., rtspTransport tcp) -> Digest reader"}
    try:
        pub_pw = CRED["inner_publisher"]
        inner_users = [{"user": "aivpub", "pass": pub_pw, "ips": ["127.0.0.1"], "permissions": [{"action": "publish", "path": ""}, {"action": "read", "path": ""}]},
                       {"user": "any", "pass": "", "ips": ["127.0.0.1", "::1"], "permissions": [{"action": "api"}]}]
        inner = mh.start_mediamtx("inner", mh.mediamtx_config(rtsp_address=f"127.0.0.1:{mh.MOCK_INNER_PORT}", log_file=RUN / "inner.log",
                                                             users=inner_users, api_address=mh.MOCK_API, rtsp_auth_methods=["digest"],
                                                             paths={p: {} for p in mh.MOCK_PATHS}),
                                  RUN, wait_addr=("127.0.0.1", mh.MOCK_INNER_PORT))
        pubs = {p: mh.start_ffmpeg(f"publish-{p.rsplit('/', 1)[-1]}", mh.ffmpeg_loop_publish_args(
            mh.clip_path(k), f"rtsp://aivpub:{pub_pw}@127.0.0.1:{mh.MOCK_INNER_PORT}/{p}"), RUN) for p, k in mh.MOCK_PATHS.items()}
        res["inner_ready"] = {p: bool(mh.wait_path_ready(API, p, 20)) for p in mh.MOCK_PATHS}
        facade_users = [{"user": USER, "pass": CRED["reader"], "ips": ["127.0.0.0/8"], "permissions": [{"action": "read", "path": ""}]}]
        facade_paths = {p: {"source": f"rtsp://aivpub:{pub_pw}@127.0.0.1:{mh.MOCK_INNER_PORT}/{p}"} for p in mh.MOCK_PATHS}
        facade = mh.start_mediamtx("facade", mh.mediamtx_config(rtsp_address=f"{mh.MOCK_HOST}:{mh.MOCK_PORT}", log_file=RUN / "facade.log",
                                                               users=facade_users, rtsp_auth_methods=["digest"], paths=facade_paths),
                                   RUN, wait_addr=(mh.MOCK_HOST, mh.MOCK_PORT))
        res["sockets"] = {"inner": mh.process_sockets(inner.pid), "facade": mh.process_sockets(facade.pid)}
        time.sleep(3)  # facade pulls the inner streams
        reads: dict = {}

        def rd(p: str) -> None:
            with mh.RtspClient(mh.MOCK_HOST, mh.MOCK_PORT, USER, CRED["reader"]) as c:
                reads[p] = c.read_video(p, 12.0)
        ths = [threading.Thread(target=rd, args=(p,), daemon=True) for p in mh.MOCK_PATHS]
        for t in ths:
            t.start()
        for t in ths:
            t.join(40)
        for p in mh.MOCK_PATHS:
            r = reads.get(p, {})
            a = mh.rtp_frame_analysis(r, nominal_fps=10)
            res[p] = {"ok": r.get("ok"), "error": r.get("error"), "frames": r.get("frames"), "sdp_video": r.get("sdp_video"),
                      "wall_max_gap_s": a["wall"].get("max_gap_s"), "mean_fps": a["wall"].get("mean_fps"),
                      "media_max_step_s": a.get("media", {}).get("max_step_s"), "idr_intervals_frames": a.get("idr_intervals_frames")}
        res["publishers_alive"] = {p: q.alive() for p, q in pubs.items()}
        res["publisher_stderr"] = {p: s(q.stderr_text()[-300:]) for p, q in pubs.items()}
        res["works"] = all(res.get(p, {}).get("ok") and (res[p].get("frames") or 0) >= 100 for p in mh.MOCK_PATHS)
    except Exception as e:  # smoke only: record, never fail the spike on it
        res["error"] = s(f"{type(e).__name__}: {e}")
        res["works"] = False
    finally:
        mh.stop_all()
    EV.doc["measurements"]["alternative_ffmpeg_publisher"] = json.loads(s(res))
