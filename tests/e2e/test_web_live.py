"""Live view in the browser: the web app's WhepPlayer plays a simulated camera through MediaMTX over WHEP.

Simulated input only: the shared synthetic clip .local/media/synthetic_main_640x360_10fps_gop20.mp4 (FFmpeg testsrc2,
no camera footage) is published by FFmpeg (copy, no re-encode) to a loopback MediaMTX 1.21.4 on the media path the API
assigns to the camera. MediaMTX binds loopback only (RTSP TCP 127.0.0.1:8554, WHEP 127.0.0.1:8889, ICE UDP
127.0.0.1:8189, API 127.0.0.1:9997). Its auth here is a permissive internal user limited to 127.0.0.1 and to that one
path: verifying the view ticket is the media component's job and is not what this test proves.

Proves: the player creates a viewer session and sends its WHEP offer only after ICE gathering (the candidates are in
the offer), receive-only, as application/sdp, with the viewer session's ticket as the bearer token and without the
session cookie (MediaMTX's permissive test auth would not notice a missing token, so the request itself is checked);
it reaches "playing" with 640x360 frames and advancing time; leaving the page (client-side navigation, with the WHEP
DELETE through the /media proxy, and a full page load) ends the viewer session in the API and closes the WebRTC session
in MediaMTX. Only the WHEP endpoints are proxied, by the app's route handlers (MediaMTX's own player page is not on the
app origin), and their answers carry nosniff, no-framing and no-store headers. With the browser clock 30 minutes fast the player still renews on the server's
schedule (no renewal requests while watching).
"""
from __future__ import annotations

import datetime
import json
import re
import secrets
import socket
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest
from conftest import APP_ORIGIN, LOGS, ROOT, stop_tree
from playwright.sync_api import Page, expect
from web_helpers import edge_start, new_page, register, shot, sign_in

MEDIAMTX = ROOT / ".tools" / "mediamtx-1.21.4" / "mediamtx.exe"
FFMPEG = ROOT / ".tools" / "ffmpeg-n9.0.2-39-lgpl-shared" / "bin" / "ffmpeg.exe"
CLIP = ROOT / ".local" / "media" / "synthetic_main_640x360_10fps_gop20.mp4"
MTX_API = "http://127.0.0.1:9997"
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def tcp_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) != 0


def udp_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def mtx_get(path: str) -> dict:
    with _OPENER.open(MTX_API + path, timeout=5) as r:
        return json.loads(r.read())


def wait_until(check, timeout: float, interval: float = 0.5):
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        try:
            last = check()
            if last:
                return last
        except OSError:
            last = None
        time.sleep(interval)
    return last


def mediamtx_config(path: str, log_file: Path) -> dict:
    loopback = ["127.0.0.1/32", "::1/128"]
    return {
        "logLevel": "info", "logDestinations": ["file"], "logFile": log_file.as_posix(),
        "readTimeout": "10s", "writeTimeout": "10s",
        "authMethod": "internal",
        "authInternalUsers": [{"user": "any", "pass": "", "ips": loopback,
                               "permissions": [{"action": "publish", "path": path}, {"action": "read", "path": path},
                                               {"action": "api"}]}],
        "api": True, "apiAddress": "127.0.0.1:9997", "metrics": False, "pprof": False, "playback": False,
        "rtsp": True, "rtspTransports": ["tcp"], "rtspEncryption": "no", "rtspAddress": "127.0.0.1:8554",
        "rtspAuthMethods": ["basic"],
        "rtmp": False, "hls": False, "srt": False, "moq": False,
        "webrtc": True, "webrtcAddress": "127.0.0.1:8889", "webrtcEncryption": False,
        "webrtcAllowOrigins": [APP_ORIGIN], "webrtcTrustedProxies": [],
        "webrtcLocalUDPAddress": "127.0.0.1:8189", "webrtcLocalTCPAddress": "",
        "webrtcIPsFromInterfaces": False, "webrtcIPsFromInterfacesList": [], "webrtcIPsFromInterfacesExcludeList": [],
        "webrtcAdditionalHosts": ["127.0.0.1"], "webrtcICEServers2": [],
        "pathDefaults": {"rtspTransport": "tcp"},
        "paths": {path: {}},
    }


def test_live_view_plays_in_the_browser(stack, browser, edge, admin_sql):
    for tool in (MEDIAMTX, FFMPEG, CLIP):
        if not tool.exists():
            pytest.skip(f"missing {tool.relative_to(ROOT)}")
    if not all(tcp_free(p) for p in (8554, 8889, 9997)) or not udp_free(8189):
        pytest.skip("media ports 8554/8889/9997 or UDP 8189 are in use by another process")

    page = new_page(browser, viewport={"width": 1366, "height": 900})
    address = f"live-{secrets.token_hex(4)}@example.com"
    register(page, f"Live Co {secrets.token_hex(2)}", address, "Lena Live")
    api = page.context.request
    h = {"X-AIV-Request": "1", "Origin": APP_ORIGIN}

    # a site, a paired edge and one forwarding camera, set up through the same APIs the pages use
    r = api.post(f"{APP_ORIGIN}/api/v1/sites", data={"name": "Lobby", "country": "IN", "timezone": "Asia/Kolkata"}, headers=h)
    assert r.status == 201, r.text()
    site_id = r.json()["id"]
    r = api.post(f"{APP_ORIGIN}/api/v1/sites/{site_id}/edge-pairing-codes", headers=h)
    assert r.status == 201, r.text()
    pairing = r.json()
    secret = secrets.token_urlsafe(32)
    status, body = edge_start(edge, pairing["code"], "Lobby PC", secret=secret)
    assert status == 200, body
    r = api.post(f"{APP_ORIGIN}/api/v1/edge-pairings/{pairing['pairing_id']}/confirm",
                 data={"match_code": body["match_code"]}, headers=h)
    assert r.status == 201, r.text()
    status, body = edge.call("POST", "/pairing/poll", {"pairing_id": pairing["pairing_id"], "device_secret": secret})
    assert status == 200 and body["status"] == "confirmed", body
    status, body = edge.call("POST", "/oauth/token", {"device_id": body["device_id"], "device_secret": secret})
    assert status == 200, body
    edge.token = body["access_token"]
    assert edge.call("POST", "/heartbeat", {"version": "0.1.0", "reported": {}})[0] == 200
    status, body = edge.call("POST", "/recorders", {"device_uid": "mock-live-01", "name": "Live NVR", "adapter_key": "mock",
                                                    "host": "127.0.0.1", "port": 8554})
    assert status == 200, body
    status, body = edge.call("POST", f"/recorders/{body['id']}/channels", {"channels": [
        {"channel_key": "1", "name": "Lobby door", "codec": "h264", "width": 640, "height": 360, "fps": 10, "profile": "main"}]})
    assert status == 200, body
    camera_id = str(body["ids"][0])
    r = api.patch(f"{APP_ORIGIN}/api/v1/cameras/{camera_id}", data={"forwarding_enabled": True}, headers=h)
    assert r.status == 200, r.text()

    # the media path the API assigns to this camera (read from a viewer session, which is then closed again)
    r = api.post(f"{APP_ORIGIN}/api/v1/cameras/{camera_id}/viewer-sessions", headers=h)
    if r.status == 404:
        pytest.skip("the live view API (viewer sessions) is not available in this build")
    assert r.status == 201, r.text()
    probe = r.json()
    # same-origin WHEP: /media/<path>/whep, which the app's route handlers proxy to MediaMTX on 127.0.0.1:8889
    found = re.fullmatch(r"/media/([A-Za-z0-9]+)/whep", probe["whep_url"])
    assert found, probe["whep_url"]
    media_path = found.group(1)
    assert api.delete(f"{APP_ORIGIN}/api/v1/viewer-sessions/{probe['viewer_session_id']}", headers=h).status == 204

    run = LOGS / "live"
    run.mkdir(parents=True, exist_ok=True)
    conf = run / "mediamtx.yml"
    conf.write_bytes(json.dumps(mediamtx_config(media_path, run / "mediamtx.log"), indent=2).encode("utf-8"))
    mtx = ff = None
    fast_page: Page | None = None
    mtx_out = open(run / "mediamtx.out.log", "w", encoding="utf-8")
    ff_out = open(run / "ffmpeg.log", "w", encoding="utf-8")
    try:
        mtx = subprocess.Popen([str(MEDIAMTX), str(conf)], cwd=str(run), stdin=subprocess.DEVNULL, stdout=mtx_out,
                               stderr=subprocess.STDOUT)
        assert wait_until(lambda: not tcp_free(8554) and not tcp_free(9997), 20), "MediaMTX did not start"
        ff = subprocess.Popen([str(FFMPEG), "-hide_banner", "-nostdin", "-loglevel", "warning", "-re", "-stream_loop", "-1",
                               "-i", str(CLIP), "-map", "0:v:0", "-c", "copy", "-f", "rtsp", "-rtsp_transport", "tcp",
                               f"rtsp://127.0.0.1:8554/{media_path}"],
                              cwd=str(run), stdin=subprocess.DEVNULL, stdout=ff_out, stderr=subprocess.STDOUT)
        assert wait_until(lambda: mtx_get(f"/v3/paths/get/{media_path}").get("ready"), 20), "the stream is not ready"

        # only the WHEP endpoints are proxied: MediaMTX serves its own HTML player at /<path>/, the app origin does not
        try:
            with _OPENER.open(f"http://127.0.0.1:8889/{media_path}/", timeout=5) as direct:
                direct_status = direct.status
        except urllib.error.HTTPError as e:
            direct_status = e.code
        r = api.get(f"{APP_ORIGIN}/media/{media_path}/")
        assert r.status == 404, (r.status, direct_status)
        assert api.get(f"{APP_ORIGIN}/media/{media_path}/whep").status == 405  # only OPTIONS and POST
        assert api.get(f"{APP_ORIGIN}/media/{media_path}/whep/../../v3/paths/list").status == 404
        r = api.fetch(f"{APP_ORIGIN}/media/{media_path}/whep", method="OPTIONS")
        assert r.status == 204, r.status
        assert r.headers.get("x-content-type-options") == "nosniff", r.headers
        assert r.headers.get("x-frame-options") == "DENY", r.headers

        whep_offer = re.compile(rf"/media/{media_path}/whep$")
        whep_resource = re.compile(rf"/media/{media_path}/whep/[0-9a-fA-F-]+$")
        new_session = re.compile(rf"/api/v1/cameras/{camera_id}/viewer-sessions$")

        def watch(pg: Page, label: str) -> str:
            """Opens the camera page, checks the WHEP offer and real playback, and returns the open viewer session id."""
            with pg.expect_response(lambda r: r.request.method == "POST" and new_session.search(r.url) is not None) as vs:
                with pg.expect_request(lambda r: r.method == "POST" and whep_offer.search(r.url) is not None,
                                       timeout=20000) as sent:
                    pg.goto(f"/cameras/{camera_id}")
            assert vs.value.status == 201, (label, vs.value.status)
            token = vs.value.json()["token"]
            offer = sent.value
            headers = offer.all_headers()
            # compared, never printed: the ticket is a credential
            bearer_ok = headers.get("authorization") == f"Bearer {token}"
            assert bearer_ok, f"{label}: the WHEP offer does not carry the viewer session's bearer token"
            assert "cookie" not in headers, f"{label}: the session cookie was sent to the media server"
            assert headers.get("content-type", "").split(";")[0].strip() == "application/sdp", headers.get("content-type")
            sdp = offer.post_data or ""
            assert re.search(r"^a=recvonly\r?$", sdp, re.M), f"{label}: the offer is not receive-only"
            assert not re.search(r"^a=(sendrecv|sendonly)\r?$", sdp, re.M), f"{label}: the offer sends media"
            # sent after ICE gathering completed: the candidates are in the offer itself (no trickle ICE)
            assert re.search(r"^a=candidate:", sdp, re.M), f"{label}: the offer has no ICE candidates"
            answer = offer.response()
            assert answer is not None and answer.status == 201, (label, answer and answer.status)
            answer_headers = answer.all_headers()
            assert answer_headers.get("content-type", "").startswith("application/sdp"), answer_headers
            assert whep_resource.search(answer_headers.get("location", "")), answer_headers.get("location")
            assert answer_headers.get("x-content-type-options") == "nosniff", answer_headers
            assert answer_headers.get("x-frame-options") == "DENY", answer_headers
            assert answer_headers.get("cache-control") == "no-store", answer_headers

            player = pg.get_by_test_id("whep-player")
            expect(player).to_have_attribute("data-state", "playing", timeout=30000)
            expect(player.get_by_text("LIVE", exact=True)).to_be_visible()
            video = player.locator("video")
            first = video.evaluate("v => ({w: v.videoWidth, h: v.videoHeight, t: v.currentTime})")
            assert (first["w"], first["h"]) == (640, 360), first
            pg.wait_for_timeout(3000)
            later = video.evaluate("v => ({t: v.currentTime, frames: v.getVideoPlaybackQuality().totalVideoFrames})")
            assert later["t"] - first["t"] >= 2.0, (label, first, later)
            assert later["frames"] >= 15, (label, later)
            rows = admin_sql("SELECT id FROM app.viewer_sessions WHERE camera_id = $1 AND ended_at IS NULL", camera_id,
                             fetch=True)
            assert len(rows) == 1, (label, rows)
            assert len(mtx_get("/v3/webrtcsessions/list")["items"]) == 1, label
            return rows[0]["id"]

        def assert_closed(session_id, label: str) -> None:
            ended = wait_until(lambda: admin_sql(
                "SELECT end_reason FROM app.viewer_sessions WHERE id = $1 AND ended_at IS NOT NULL", session_id,
                fetch=True), 10)
            assert ended and ended[0]["end_reason"] == "closed", (label, ended)
            assert wait_until(lambda: len(mtx_get("/v3/webrtcsessions/list")["items"]) == 0, 15), \
                f"WebRTC session left open after {label}"

        def leave_in_app(pg: Page) -> None:
            """Client-side navigation away from the camera page; the WHEP session is deleted through the /media proxy."""
            with pg.expect_response(lambda r: r.request.method == "DELETE" and whep_resource.search(r.url) is not None,
                                    timeout=15000) as deleted:
                pg.get_by_role("link", name="Cameras", exact=True).first.click()
            assert deleted.value.status in (200, 204), deleted.value.status
            expect(pg).to_have_url(re.compile(r"/cameras$"))

        # the camera page plays the stream; leaving it in the app (client-side navigation) closes everything
        session_id = watch(page, "first view")
        shot(page, "16-live-playing")
        leave_in_app(page)
        assert_closed(session_id, "client-side navigation")

        # a full page load (reload, typed URL, tab close) closes everything too, through pagehide
        session_id = watch(page, "second view")
        page.goto("/cameras")
        expect(page.get_by_test_id("camera-row")).to_have_count(1)
        assert_closed(session_id, "full page load")

        # the browser clock 30 minutes fast: renewal follows the server's expiry time, so nothing is renewed while
        # watching (a client-clock schedule would renew at once, again and again)
        fast_page = new_page(browser, viewport={"width": 1366, "height": 900})
        fast_page.clock.install(time=datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(minutes=30))
        renewals: list[str] = []
        fast_page.on("request", lambda r: renewals.append(r.url) if r.method == "POST" and r.url.endswith("/renew") else None)
        fast_page.goto("/login")
        sign_in(fast_page, address)
        expect(fast_page).to_have_url(re.compile(r"/dashboard$"))
        session_id = watch(fast_page, "view with a fast client clock")
        fast_page.wait_for_timeout(2000)
        assert renewals == [], f"{len(renewals)} renewal requests within seconds of starting the view"
        leave_in_app(fast_page)
        assert_closed(session_id, "fast-clock view")
    finally:
        stop_tree(ff)
        stop_tree(mtx)
        mtx_out.close()
        ff_out.close()
        if fast_page is not None:
            fast_page.context.close()
        page.context.close()
