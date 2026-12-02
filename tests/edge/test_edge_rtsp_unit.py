"""RTSP client units: Digest, challenges, SDP, SPS, depacketizer, and the one-credentialed-attempt behaviour against a
small in-process RTSP server (no MediaMTX needed)."""
from __future__ import annotations

import base64
import hashlib
import re
import secrets
import socket
import struct
import threading
import time

import pytest

from aivision_edge.canary import CanaryBlocked, CanaryGuard, StoredCredentialRefused
from aivision_edge.rtsp import (Credentials, Depacketizer, RtspAuthFailed, RtspClient, RtspConnectError, RtspNoAnswer,
                                RtspUnsupportedAuth, digest_authorization, parse_challenge, parse_h264_sps, parse_sdp,
                                resolve_control)
from aivision_edge.target_policy import TargetPolicy

# RFC 2617 section 3.5 worked example (published test vector)
RFC2617 = {"user": "Mufasa", "pw": "Circle Of Life", "realm": "testrealm@host.com", "nonce": "dcd98b7102dd2f0e8b11d0f600bfb0c093",
           "uri": "/dir/index.html", "cnonce": "0a4f113b", "opaque": "5ccc069c403ebaf9f0171e9517f40e41",
           "response": "6629fae49393a05397450978507c4ef1"}

# SDP exactly as MediaMTX 1.21.4 serves the mock recorder's 1280x720 main stream
MEDIAMTX_SDP = ("v=0\r\no=- 0 0 IN IP4 127.0.0.1\r\ns= \r\nc=IN IP4 0.0.0.0\r\nt=0 0\r\nm=video 0 RTP/AVP 96\r\n"
                "a=control:trackID=0\r\na=rtpmap:96 H264/90000\r\n"
                "a=fmtp:96 packetization-mode=1; profile-level-id=42C01F; sprop-parameter-sets=Z0LAH4xoBQBbsBAeEQjU,aM48gA==\r\n")


def test_digest_rfc2617_known_answer():
    ch = f'Digest realm="{RFC2617["realm"]}", qop="auth,auth-int", nonce="{RFC2617["nonce"]}", opaque="{RFC2617["opaque"]}"'
    scheme, params = parse_challenge(ch)
    assert scheme == "digest" and params["qop"] == "auth,auth-int" and params["opaque"] == RFC2617["opaque"]
    h = digest_authorization(params, RFC2617["user"], RFC2617["pw"], "GET", RFC2617["uri"], nc=1, cnonce=RFC2617["cnonce"])
    assert f'response="{RFC2617["response"]}"' in h
    assert "qop=auth" in h and "nc=00000001" in h and f'opaque="{RFC2617["opaque"]}"' in h
    assert RFC2617["pw"] not in h


def test_digest_without_qop_matches_mediamtx_style():
    scheme, p = parse_challenge('Digest realm="ipcam", nonce="7e82db72cbee74fd53aed17b51e08f1f", algorithm="MD5"')
    assert scheme == "digest" and p == {"realm": "ipcam", "nonce": "7e82db72cbee74fd53aed17b51e08f1f", "algorithm": "MD5"}
    pw = secrets.token_urlsafe(8)
    h = digest_authorization(p, "u", pw, "DESCRIBE", "rtsp://127.0.0.77:10654/Streaming/Channels/101")
    ha1 = hashlib.md5(f"u:ipcam:{pw}".encode()).hexdigest()
    ha2 = hashlib.md5(b"DESCRIBE:rtsp://127.0.0.77:10654/Streaming/Channels/101").hexdigest()
    assert f'response="{hashlib.md5(f"{ha1}:{p["nonce"]}:{ha2}".encode()).hexdigest()}"' in h and "qop" not in h


def test_sdp_parsing_of_mediamtx_stream():
    sdp = parse_sdp(MEDIAMTX_SDP)
    v = sdp.first_video()
    assert v.codec == "H264" and v.payload_type == 96 and v.clock_rate == 90000 and v.control == "trackID=0"
    assert v.fmtp_params()["profile-level-id"] == "42C01F" and v.fmtp_params()["packetization-mode"] == "1"
    sps, pps = v.parameter_sets()
    assert sps[0] & 0x1F == 7 and pps[0] & 0x1F == 8
    assert v.control_url("rtsp://127.0.0.77:10654/Streaming/Channels/101/") == "rtsp://127.0.0.77:10654/Streaming/Channels/101/trackID=0"
    assert resolve_control("rtsp://h/a/", "rtsp://other/x") == "rtsp://other/x" and resolve_control("rtsp://h/a/", "*") == "rtsp://h/a/"


def test_sdp_h265_and_audio():
    text = ("v=0\r\ns=x\r\na=control:*\r\nm=audio 0 RTP/AVP 0\r\na=control:track1\r\nm=video 0 RTP/AVP 97\r\n"
            "a=rtpmap:97 H265/90000\r\na=fmtp:97 sprop-vps=QAEMAf//AWAAAAMAkAAAAwAAAwBdlZgJ; sprop-sps=QgEBAWAAAAMAkAAAAwAAAwBdoAKAgC0WWVmkkyuAQAAAAwBAAAAFAg==; sprop-pps=RAHBcrRiQA==\r\n"
            "a=control:track2\r\n")
    sdp = parse_sdp(text)
    assert sdp.session_control == "*" and [m.kind for m in sdp.media] == ["audio", "video"]
    v = sdp.first_video()
    assert v.codec == "H265" and len(v.parameter_sets()) == 3
    assert sdp.media[0].payload_type == 0 and sdp.media[0].control == "track1"


def test_h264_sps_parse_1280x720_constrained_baseline():
    sps = base64.b64decode("Z0LAH4xoBQBbsBAeEQjU")
    info = parse_h264_sps(sps)
    assert (info["width"], info["height"]) == (1280, 720)
    assert info["profile_idc"] == 66 and info["constrained_baseline"] and info["level_idc"] == 31
    with pytest.raises(ValueError):
        parse_h264_sps(b"\x68\xce\x3c\x80")  # a PPS


def test_depacketizer_single_stap_fu_and_marker():
    d = Depacketizer("H264")
    idr = bytes([0x65]) + secrets.token_bytes(3000)
    sps, pps = b"\x67\x42\xc0\x1f", b"\x68\xce\x3c\x80"
    stap = bytes([24]) + struct.pack(">H", len(sps)) + sps + struct.pack(">H", len(pps)) + pps
    assert d.push(stap, False, 9000) == []
    # FU-A: split the IDR into 3 fragments
    body = idr[1:]
    parts = [body[:1000], body[1000:2000], body[2000:]]
    ind = (idr[0] & 0xE0) | 28
    out = []
    for i, part in enumerate(parts):
        hdr = (0x80 if i == 0 else 0) | (0x40 if i == len(parts) - 1 else 0) | (idr[0] & 0x1F)
        out += d.push(bytes([ind, hdr]) + part, i == len(parts) - 1, 9000)
    assert len(out) == 1 and out[0].keyframe and out[0].rtp_ts == 9000
    assert out[0].data == b"\x00\x00\x00\x01" + sps + b"\x00\x00\x00\x01" + pps + b"\x00\x00\x00\x01" + idr
    # a P slice closed by a timestamp change rather than a marker
    p1 = bytes([0x41]) + secrets.token_bytes(50)
    assert d.push(p1, False, 18000) == []
    nxt = d.push(bytes([0x41, 1, 2]), True, 27000)
    assert [a.rtp_ts for a in nxt] == [18000, 27000] and not any(a.keyframe for a in nxt)


# ---------------------------------------------------------------------------------------------------------------- fake server
class FakeRecorder:
    """A tiny RTSP server: Digest (or Basic-only) challenge, records every request.

    bad_auth   what a wrong credential gets: 'close' (401, then close: like MediaMTX), 'drop' (connection closed without
               any answer) or 'silent' (no answer at all; the connection stays open)
    delay_401  seconds to wait before answering a wrong credential with 401 (recorders slow down brute force)
    stale      'never', 'always' (every credentialed request gets 401 stale=true with a new nonce) or 'after_success'
               (the first credentialed request after an accepted one gets 401 stale=true, once)
    """

    def __init__(self, user: str, pw: str, *, scheme: str = "digest", close_after_challenge: bool = False,
                 bad_auth: str = "close", delay_401: float = 0.0, stale: str = "never") -> None:
        self.user, self.pw, self.scheme, self.close_after_challenge = user, pw, scheme, close_after_challenge
        self.bad_auth, self.delay_401, self.stale = bad_auth, delay_401, stale
        self.accepted = 0
        self._stale_sent = False
        self.requests: list[dict] = []
        self.srv = socket.create_server(("127.0.0.1", 0))
        self.port = self.srv.getsockname()[1]
        self.nonce = secrets.token_hex(16)
        self._stop = False
        self.t = threading.Thread(target=self._serve, daemon=True)
        self.t.start()

    def _serve(self) -> None:
        self.srv.settimeout(0.2)
        while not self._stop:
            try:
                conn, _ = self.srv.accept()
            except OSError:
                continue
            threading.Thread(target=self._client, args=(conn,), daemon=True).start()

    def _client(self, conn: socket.socket) -> None:
        buf = b""
        conn.settimeout(5)
        try:
            while True:
                while b"\r\n\r\n" not in buf:
                    chunk = conn.recv(4096)
                    if not chunk:
                        return
                    buf += chunk
                head, buf = buf.split(b"\r\n\r\n", 1)
                lines = head.decode().split("\r\n")
                method, uri, _ = lines[0].split(" ")
                hdr = {k.strip().lower(): v.strip() for k, _, v in (ln.partition(":") for ln in lines[1:])}
                auth = hdr.get("authorization")
                self.requests.append({"method": method, "uri": uri, "auth": auth is not None})
                cseq = hdr.get("cseq", "0")
                if method == "OPTIONS":
                    conn.sendall(f"RTSP/1.0 200 OK\r\nCSeq: {cseq}\r\nPublic: OPTIONS, DESCRIBE\r\nServer: fake\r\n\r\n".encode())
                    continue
                if auth is not None and self.scheme == "digest" and (
                        self.stale == "always" or (self.stale == "after_success" and self.accepted and not self._stale_sent)):
                    self._stale_sent = True
                    self.nonce = secrets.token_hex(16)
                    conn.sendall(f'RTSP/1.0 401 Unauthorized\r\nCSeq: {cseq}\r\nWWW-Authenticate: Digest realm="fake", '
                                 f'nonce="{self.nonce}", algorithm="MD5", stale=true\r\n\r\n'.encode())
                    continue
                if auth is None or not self._valid(auth, method, uri):
                    if auth is not None:
                        if self.bad_auth == "drop":
                            return  # closed without an answer
                        if self.bad_auth == "silent":
                            while not self._stop and conn.recv(4096):
                                pass
                            return
                        if self.delay_401:
                            time.sleep(self.delay_401)
                        conn.sendall(f"RTSP/1.0 401 Unauthorized\r\nCSeq: {cseq}\r\n\r\n".encode())
                        return  # like MediaMTX: close after a failed credential
                    ch = (f'Digest realm="fake", nonce="{self.nonce}", algorithm="MD5"' if self.scheme == "digest"
                          else 'Basic realm="fake"')
                    extra = "Connection: close\r\n" if self.close_after_challenge else ""
                    conn.sendall(f"RTSP/1.0 401 Unauthorized\r\nCSeq: {cseq}\r\nWWW-Authenticate: {ch}\r\n{extra}\r\n".encode())
                    if self.close_after_challenge:
                        return
                    continue
                self.accepted += 1
                if uri.endswith("/missing"):
                    conn.sendall(f"RTSP/1.0 404 Not Found\r\nCSeq: {cseq}\r\n\r\n".encode())
                    continue
                body = MEDIAMTX_SDP.encode()
                conn.sendall(f"RTSP/1.0 200 OK\r\nCSeq: {cseq}\r\nContent-Type: application/sdp\r\nContent-Length: {len(body)}\r\n\r\n".encode() + body)
        except OSError:
            return
        finally:
            conn.close()

    def _valid(self, auth: str, method: str, uri: str) -> bool:
        if auth.startswith("Basic "):
            return base64.b64decode(auth[6:]).decode() == f"{self.user}:{self.pw}"
        p = dict(re.findall(r'(\w+)="([^"]*)"', auth))
        ha1 = hashlib.md5(f"{self.user}:fake:{self.pw}".encode()).hexdigest()
        ha2 = hashlib.md5(f"{method}:{uri}".encode()).hexdigest()
        return p.get("username") == self.user and p.get("response") == hashlib.md5(f"{ha1}:{self.nonce}:{ha2}".encode()).hexdigest()

    def credentialed(self, method: str = "DESCRIBE") -> int:
        return sum(1 for r in self.requests if r["method"] == method and r["auth"])

    def close(self) -> None:
        self._stop = True
        self.srv.close()


@pytest.fixture()
def fake():
    srvs = []

    def make(**kw):
        s = FakeRecorder("admin", secrets.token_urlsafe(10), **kw)
        srvs.append(s)
        return s
    yield make
    for s in srvs:
        s.close()


def test_options_never_sends_credentials(fake):
    f = fake()
    with RtspClient("127.0.0.1", f.port, policy=TargetPolicy(), credentials=Credentials(f.user, f.pw)) as c:
        assert c.options().status == 200
    assert f.requests == [{"method": "OPTIONS", "uri": f"rtsp://127.0.0.1:{f.port}/", "auth": False}]


def test_right_password_digest_then_proven_on_connection(fake, tmp_path):
    f = fake()
    g = CanaryGuard(tmp_path / "c.json")
    with RtspClient("127.0.0.1", f.port, policy=TargetPolicy(), credentials=Credentials(f.user, f.pw), canary=g) as c:
        assert c.describe("Streaming/Channels/101").status == 200
        assert c.describe("missing").status == 404
        assert c.proven
    assert [r["auth"] for r in f.requests] == [False, True, True]
    assert g.state(f"127.0.0.1:{f.port}").attempts == 1  # one unproven attempt, then proven


def test_wrong_password_makes_exactly_one_credentialed_attempt_and_opens_the_circuit(fake, tmp_path):
    f = fake()
    g = CanaryGuard(tmp_path / "c.json")
    key = f"127.0.0.1:{f.port}"
    with pytest.raises(RtspAuthFailed) as e:
        with RtspClient("127.0.0.1", f.port, policy=TargetPolicy(), credentials=Credentials(f.user, "wrong-" + f.pw), canary=g) as c:
            c.describe("Streaming/Channels/101")
    assert "wrong-" not in str(e.value) and f.pw not in str(e.value)
    assert f.credentialed() == 1
    for _ in range(3):  # later tries are refused locally, nothing reaches the recorder
        with pytest.raises(CanaryBlocked):
            with RtspClient("127.0.0.1", f.port, policy=TargetPolicy(), credentials=Credentials(f.user, f.pw), canary=g) as c:
                c.describe("Streaming/Channels/101")
    assert f.credentialed() == 1 and g.blocked_until(key) is not None


def test_basic_only_recorder_is_refused_unless_allowed(fake):
    f = fake(scheme="basic")
    with pytest.raises(RtspUnsupportedAuth):
        with RtspClient("127.0.0.1", f.port, policy=TargetPolicy(), credentials=Credentials(f.user, f.pw)) as c:
            c.describe("x")
    assert f.credentialed() == 0  # the password never left the connector
    with RtspClient("127.0.0.1", f.port, policy=TargetPolicy(), credentials=Credentials(f.user, f.pw), allow_basic=True) as c:
        assert c.describe("x").status == 200


def test_recorder_closing_after_challenge_gets_one_attempt_on_a_fresh_connection(fake, tmp_path):
    f = fake(close_after_challenge=True)
    g = CanaryGuard(tmp_path / "c.json")
    with RtspClient("127.0.0.1", f.port, policy=TargetPolicy(), credentials=Credentials(f.user, f.pw), canary=g) as c:
        r = c.describe("Streaming/Channels/101")
    assert r.status == 200 and f.credentialed() == 1


# ---------------------------------------------------------------------------------------------------------------- canary on the wire
def _try(f, g, pw, n, **kw):
    """n describe attempts by impatient callers; returns the exception types in order (None for success)."""
    out = []
    for _ in range(n):
        try:
            with RtspClient("127.0.0.1", f.port, policy=TargetPolicy(), credentials=Credentials(f.user, pw), canary=g, **kw) as c:
                c.describe("Streaming/Channels/101")
            out.append(None)
        except Exception as e:  # noqa: BLE001
            out.append(type(e))
    return out


def test_connection_dropped_after_credentials_counts_as_a_failure(fake, tmp_path):
    f = fake(bad_auth="drop")
    g = CanaryGuard(tmp_path / "c.json")
    res = _try(f, g, "wrong-" + f.pw, 4)
    assert res == [RtspNoAnswer, CanaryBlocked, CanaryBlocked, CanaryBlocked]
    assert f.credentialed() == 1  # exactly one credentialed request on the wire
    st = g.state(f"127.0.0.1:{f.port}")
    assert st.failures == 1 and st.last_verdict == "no_answer" and g.blocked_until(f"127.0.0.1:{f.port}") is not None


def test_401_slower_than_the_client_counts_as_a_failure(fake, tmp_path):
    f = fake(delay_401=2.0)
    g = CanaryGuard(tmp_path / "c.json")
    res = _try(f, g, "wrong-" + f.pw, 3, timeout=0.5, credential_timeout=1.0)
    assert res == [RtspNoAnswer, CanaryBlocked, CanaryBlocked] and f.credentialed() == 1


def test_silent_recorder_counts_as_a_failure(fake, tmp_path):
    f = fake(bad_auth="silent")
    g = CanaryGuard(tmp_path / "c.json")
    t0 = time.monotonic()
    res = _try(f, g, "wrong-" + f.pw, 3, timeout=0.5, credential_timeout=1.0)
    assert res == [RtspNoAnswer, CanaryBlocked, CanaryBlocked] and f.credentialed() == 1
    assert time.monotonic() - t0 < 5


def test_credentialed_requests_wait_longer_than_other_requests(fake, tmp_path):
    f = fake(delay_401=1.0)  # slower than the 0.5 s request timeout, faster than the default 12 s credential timeout
    g = CanaryGuard(tmp_path / "c.json")
    assert _try(f, g, "wrong-" + f.pw, 2, timeout=0.5) == [RtspAuthFailed, CanaryBlocked]
    assert f.credentialed() == 1 and g.state(f"127.0.0.1:{f.port}").last_verdict == "refused"


def test_credential_that_never_left_the_connector_records_nothing(fake, tmp_path):
    f = fake()
    g = CanaryGuard(tmp_path / "c.json")
    key = f"127.0.0.1:{f.port}"

    class SendFails(RtspClient):
        def _send(self, method, uri, headers, authorization):
            if authorization:
                raise RtspConnectError("send failed")
            return super()._send(method, uri, headers, authorization)
    with pytest.raises(RtspConnectError) as e:
        with SendFails("127.0.0.1", f.port, policy=TargetPolicy(), credentials=Credentials(f.user, f.pw), canary=g) as c:
            c.describe("Streaming/Channels/101")
    assert not isinstance(e.value, RtspNoAnswer) and f.credentialed() == 0
    st = g.state(key)
    assert st.attempts == 1 and st.failures == 0 and g.blocked_until(key) is None
    assert _try(f, g, f.pw, 1) == [None]  # the reservation was released: the next attempt may run


def test_stale_nonce_on_an_unproven_credential_is_one_failed_attempt(fake, tmp_path):
    f = fake(stale="always")
    g = CanaryGuard(tmp_path / "c.json")
    assert _try(f, g, f.pw, 3) == [RtspAuthFailed, CanaryBlocked, CanaryBlocked]
    assert f.credentialed() == 1  # no stale resend before the credential was proven


def test_stale_nonce_on_a_proven_connection_is_resent_once(fake, tmp_path):
    f = fake(stale="after_success")
    g = CanaryGuard(tmp_path / "c.json")
    with RtspClient("127.0.0.1", f.port, policy=TargetPolicy(), credentials=Credentials(f.user, f.pw), canary=g) as c:
        assert c.describe("Streaming/Channels/101").status == 200
        assert c.describe("Streaming/Channels/102").status == 200  # 401 stale=true, resent with the new nonce
    assert f.credentialed() == 3 and g.state(f"127.0.0.1:{f.port}").failures == 0


class Clock:
    def __init__(self) -> None:
        self.t = 2_000_000.0

    def __call__(self) -> float:
        return self.t


def test_refused_stored_credential_is_never_tried_again_until_add_succeeds(fake, tmp_path):
    f = fake()
    clock = Clock()
    g = CanaryGuard(tmp_path / "c.json", clock=clock)
    key = f"127.0.0.1:{f.port}"
    assert _try(f, g, "old-" + f.pw, 1, stored_credential=True) == [RtspAuthFailed]  # password changed on the recorder
    for _ in range(20):  # 20 days of agent checks, and agent restarts: no further failed login
        clock.t += 86400
        assert _try(f, g, "old-" + f.pw, 1, stored_credential=True) == [StoredCredentialRefused]
        assert CanaryGuard(tmp_path / "c.json", clock=clock).stored_credential_refused(key)
    assert f.credentialed() == 1
    assert _try(f, g, f.pw, 1) == [None]  # 'recorder add' with the new password (not the stored credential)
    assert not g.stored_credential_refused(key)
    assert _try(f, g, f.pw, 1, stored_credential=True) == [None]  # the agent checks the newly stored credential again
    assert f.credentialed() == 3
