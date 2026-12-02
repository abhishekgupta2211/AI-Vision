"""A minimal RTSP/1.0 client for recorder discovery and health checks (standard library only).

- OPTIONS never carries credentials (unauthenticated identity and reachability check, D-133).
- DESCRIBE answers a 401 Digest (MD5) challenge with one credentialed request. Basic is used only when the recorder
  offers nothing else AND the recorder was explicitly allowed to use Basic. Every unproven credentialed request goes
  through the canary guard first (aivision_edge.canary). Once the request has left the connector, a refusal AND a
  missing answer (timeout, dropped connection) are both recorded as failures and never retried; only a request that
  could not be sent at all is released without a verdict. Credentialed requests wait longer for their answer
  (credential_timeout, default 12 s) than other requests, because recorders often delay a 401 on purpose.
- SETUP/PLAY with RTP interleaved over the RTSP TCP connection, and an H.264/H.265 depacketizer (RFC 6184, RFC 7798),
  so a short sample of the stream can be analysed locally without ever handing credentials to another process.
- Every dial passes the target policy first. Credentials never appear in URLs, logs or exceptions.
"""
from __future__ import annotations

import base64
import hashlib
import os
import re
import socket
import struct
import time
from dataclasses import dataclass, field

from aivision_edge import USER_AGENT
from aivision_edge.canary import NO_ANSWER, REFUSED, CanaryGuard
from aivision_edge.target_policy import TargetPolicy

MAX_HEADER_BYTES = 64 * 1024
MAX_BODY_BYTES = 1024 * 1024


# ---------------------------------------------------------------------------------------------------------------- errors
class RtspError(RuntimeError):
    pass


class RtspConnectError(RtspError):
    """The recorder could not be reached or closed the connection."""


class RtspNoAnswer(RtspConnectError):
    """A credentialed request was sent but not answered (timeout or dropped connection); counted as a failed attempt."""


class RtspProtocolError(RtspError):
    pass


class RtspAuthFailed(RtspError):
    """The recorder refused the credential (counted by the canary guard)."""


class RtspUnsupportedAuth(RtspError):
    pass


class RtspStatusError(RtspError):
    def __init__(self, method: str, status: int, reason: str) -> None:
        super().__init__(f"{method} answered {status} {reason}")
        self.method, self.status, self.reason = method, status, reason


@dataclass(frozen=True)
class Credentials:
    user: str
    password: str = field(repr=False)

    def __repr__(self) -> str:  # never print the password, even in tracebacks
        return f"Credentials(user={self.user!r}, password=<redacted>)"


@dataclass
class RtspResponse:
    status: int
    reason: str
    headers: dict
    www_authenticate: list
    body: bytes

    @property
    def text(self) -> str:
        return self.body.decode("utf-8", errors="replace")

    def header(self, name: str, default: str | None = None) -> str | None:
        return self.headers.get(name.lower(), default)


# ---------------------------------------------------------------------------------------------------------------- auth
def parse_challenge(value: str) -> tuple[str, dict]:
    """'Digest realm="x", nonce="y", algorithm=MD5' -> ('digest', {'realm': 'x', 'nonce': 'y', 'algorithm': 'MD5'})."""
    scheme, _, rest = value.strip().partition(" ")
    params = {k.lower(): (v1 if v1 or q else v2) for k, q, v1, v2 in
              re.findall(r'([A-Za-z0-9_-]+)\s*=\s*(?:(")((?:[^"\\]|\\.)*)"|([^,\s]*))', rest)}
    return scheme.lower(), params


def digest_authorization(params: dict, user: str, password: str, method: str, uri: str, nc: int = 1,
                         cnonce: str | None = None) -> str:
    """RFC 2617 / RFC 7616 Digest Authorization value (MD5 or MD5-sess, qop=auth or none)."""
    algorithm = (params.get("algorithm") or "MD5").upper()
    if algorithm not in ("MD5", "MD5-SESS"):
        raise RtspUnsupportedAuth(f"Digest algorithm {algorithm} is not supported")
    realm, nonce = params.get("realm", ""), params.get("nonce", "")

    def h(s: str) -> str:
        return hashlib.md5(s.encode("utf-8")).hexdigest()
    qops = [q.strip() for q in params.get("qop", "").split(",") if q.strip()]
    cnonce = cnonce or os.urandom(8).hex()
    ha1 = h(f"{user}:{realm}:{password}")
    if algorithm == "MD5-SESS":
        ha1 = h(f"{ha1}:{nonce}:{cnonce}")
    ha2 = h(f"{method}:{uri}")
    out = f'Digest username="{user}", realm="{realm}", nonce="{nonce}", uri="{uri}"'
    if "auth" in qops:
        ncs = f"{nc:08x}"
        out += f', response="{h(f"{ha1}:{nonce}:{ncs}:{cnonce}:auth:{ha2}")}", qop=auth, nc={ncs}, cnonce="{cnonce}"'
    else:
        out += f', response="{h(f"{ha1}:{nonce}:{ha2}")}"'
    if "opaque" in params:
        out += f', opaque="{params["opaque"]}"'
    if "algorithm" in params:
        out += f", algorithm={params['algorithm']}"
    return out


# ---------------------------------------------------------------------------------------------------------------- SDP
@dataclass
class SdpMedia:
    kind: str
    port: int
    proto: str
    formats: list
    rtpmap: dict = field(default_factory=dict)   # pt -> (encoding, clock_rate, params)
    fmtp: dict = field(default_factory=dict)     # pt -> {key: value}
    control: str | None = None
    attributes: list = field(default_factory=list)

    @property
    def payload_type(self) -> int | None:
        return self.formats[0] if self.formats else None

    @property
    def encoding(self) -> str | None:
        pt = self.payload_type
        if pt in self.rtpmap:
            return self.rtpmap[pt][0]
        return {26: "JPEG", 32: "MPV", 34: "H263"}.get(pt)

    @property
    def codec(self) -> str | None:
        """Normalised codec name: H264, H265, MJPEG, MPEG4, ... (or the SDP encoding name)."""
        e = (self.encoding or "").upper()
        return {"H264": "H264", "H265": "H265", "HEVC": "H265", "JPEG": "MJPEG", "MP4V-ES": "MPEG4"}.get(e, e or None)

    @property
    def clock_rate(self) -> int:
        pt = self.payload_type
        return self.rtpmap[pt][1] if pt in self.rtpmap else 90000

    def fmtp_params(self) -> dict:
        return self.fmtp.get(self.payload_type, {})

    def parameter_sets(self) -> list[bytes]:
        """In-SDP parameter sets in decoding order: H.264 SPS, PPS; H.265 VPS, SPS, PPS."""
        p = self.fmtp_params()
        out: list[bytes] = []
        keys = ["sprop-parameter-sets"] if self.codec == "H264" else ["sprop-vps", "sprop-sps", "sprop-pps"]
        for k in keys:
            for part in (p.get(k) or "").split(","):
                part = part.strip()
                if part:
                    try:
                        out.append(base64.b64decode(part + "=" * (-len(part) % 4)))
                    except ValueError:
                        pass
        return out

    def control_url(self, base: str) -> str:
        return resolve_control(base, self.control)


@dataclass
class Sdp:
    session_attributes: list
    media: list
    session_control: str | None = None

    def first_video(self) -> SdpMedia | None:
        return next((m for m in self.media if m.kind == "video"), None)


def parse_sdp(text: str) -> Sdp:
    session_attrs: list[str] = []
    media: list[SdpMedia] = []
    session_control = None
    cur: SdpMedia | None = None
    for raw in text.replace("\r\n", "\n").split("\n"):
        line = raw.strip()
        if len(line) < 2 or line[1] != "=":
            continue
        t, v = line[0], line[2:]
        if t == "m":
            f = v.split()
            fmts = [int(x) for x in f[3:] if x.isdigit()]
            cur = SdpMedia(kind=f[0] if f else "", port=int(f[1].split("/")[0]) if len(f) > 1 and f[1].split("/")[0].isdigit() else 0,
                           proto=f[2] if len(f) > 2 else "", formats=fmts)
            media.append(cur)
        elif t == "a":
            if cur is None:
                session_attrs.append(v)
                if v.startswith("control:"):
                    session_control = v[len("control:"):].strip()
                continue
            cur.attributes.append(v)
            if v.startswith("control:"):
                cur.control = v[len("control:"):].strip()
            elif v.startswith("rtpmap:"):
                m = re.match(r"rtpmap:(\d+)\s+([^/\s]+)/(\d+)(?:/(\S+))?", v)
                if m:
                    cur.rtpmap[int(m.group(1))] = (m.group(2), int(m.group(3)), m.group(4))
            elif v.startswith("fmtp:"):
                m = re.match(r"fmtp:(\d+)\s+(.*)", v)
                if m:
                    params = {}
                    for kv in m.group(2).split(";"):
                        k, _, val = kv.strip().partition("=")
                        if k:
                            params[k.strip().lower()] = val.strip()
                    cur.fmtp[int(m.group(1))] = params
    return Sdp(session_attrs, media, session_control)


def resolve_control(base: str, control: str | None) -> str:
    if not control or control == "*":
        return base
    if re.match(r"(?i)^rtsps?://", control):
        return control
    return base.rstrip("/") + "/" + control.lstrip("/")


# ---------------------------------------------------------------------------------------------------------------- H.264 SPS
class _Bits:
    def __init__(self, data: bytes) -> None:
        self.data, self.pos = data, 0

    def u(self, n: int) -> int:
        v = 0
        for _ in range(n):
            byte = self.data[self.pos >> 3] if (self.pos >> 3) < len(self.data) else 0
            v = (v << 1) | ((byte >> (7 - (self.pos & 7))) & 1)
            self.pos += 1
        return v

    def ue(self) -> int:
        zeros = 0
        while self.u(1) == 0:
            zeros += 1
            if zeros > 31:
                raise ValueError("invalid Exp-Golomb code")
        return (1 << zeros) - 1 + self.u(zeros)

    def se(self) -> int:
        k = self.ue()
        return (k + 1) // 2 if k % 2 else -(k // 2)


def unescape_rbsp(nal: bytes) -> bytes:
    return re.sub(b"\x00\x00\x03(?=[\x00-\x03])", b"\x00\x00", nal)


def parse_h264_sps(nal: bytes) -> dict:
    """Profile, level, coded size (after cropping) and VUI frame rate of an H.264 SPS NAL unit (header byte included)."""
    if not nal or (nal[0] & 0x1F) != 7:
        raise ValueError("not an H.264 SPS")
    b = _Bits(unescape_rbsp(nal[1:]))
    profile_idc, constraints, level_idc = b.u(8), b.u(8), b.u(8)
    b.ue()  # seq_parameter_set_id
    chroma_format_idc = 1
    if profile_idc in (100, 110, 122, 244, 44, 83, 86, 118, 128, 138, 139, 134, 135):
        chroma_format_idc = b.ue()
        if chroma_format_idc == 3:
            b.u(1)
        b.ue()
        b.ue()
        b.u(1)
        if b.u(1):  # seq_scaling_matrix_present_flag
            for i in range(8 if chroma_format_idc != 3 else 12):
                if b.u(1):
                    last, nxt = 8, 8
                    for _ in range(16 if i < 6 else 64):
                        if nxt:
                            nxt = (last + b.se() + 256) % 256
                        last = nxt or last
    b.ue()  # log2_max_frame_num_minus4
    poc_type = b.ue()
    if poc_type == 0:
        b.ue()
    elif poc_type == 1:
        b.u(1)
        b.se()
        b.se()
        for _ in range(b.ue()):
            b.se()
    max_refs = b.ue()
    b.u(1)
    w_mbs, h_units = b.ue() + 1, b.ue() + 1
    frame_mbs_only = b.u(1)
    if not frame_mbs_only:
        b.u(1)
    b.u(1)
    crop = (0, 0, 0, 0)
    if b.u(1):
        crop = (b.ue(), b.ue(), b.ue(), b.ue())
    cx, cy = (1, 2 - frame_mbs_only) if chroma_format_idc == 0 else (2, 2 * (2 - frame_mbs_only))
    width = w_mbs * 16 - cx * (crop[0] + crop[1])
    height = (2 - frame_mbs_only) * h_units * 16 - cy * (crop[2] + crop[3])
    fps = None
    if b.u(1):  # vui_parameters_present_flag
        if b.u(1) and b.u(8) == 255:
            b.u(32)
        if b.u(1):
            b.u(1)
        if b.u(1):
            b.u(4)
            if b.u(1):
                b.u(24)
        if b.u(1):
            b.ue()
            b.ue()
        if b.u(1):
            units, scale = b.u(32), b.u(32)
            if units:
                fps = round(scale / (2 * units), 3)
    return {"profile_idc": profile_idc, "constraint_flags": constraints, "level_idc": level_idc,
            "constrained_baseline": profile_idc == 66 and bool(constraints & 0x40), "chroma_format_idc": chroma_format_idc,
            "width": width, "height": height, "max_num_ref_frames": max_refs, "vui_fps": fps}


# ---------------------------------------------------------------------------------------------------------------- RTP
START = b"\x00\x00\x00\x01"


@dataclass
class AccessUnit:
    data: bytes
    rtp_ts: int
    keyframe: bool


class Depacketizer:
    """RTP payloads -> Annex-B access units. H.264 (RFC 6184: single NAL, STAP-A, FU-A) and H.265 (RFC 7798: single,
    AP, FU). An access unit ends on the RTP marker bit or a timestamp change."""

    def __init__(self, codec: str) -> None:
        if codec not in ("H264", "H265"):
            raise RtspProtocolError(f"codec {codec} cannot be depacketized")
        self.codec = codec
        self.nals: list[bytes] = []
        self.fu: bytearray | None = None
        self.ts: int | None = None
        self.key = False
        self.lost_fragments = 0

    def _is_key(self, nal: bytes) -> bool:
        if self.codec == "H264":
            return (nal[0] & 0x1F) == 5
        return 16 <= ((nal[0] >> 1) & 0x3F) <= 21

    def _add(self, nal: bytes) -> None:
        if nal:
            self.nals.append(nal)
            self.key = self.key or self._is_key(nal)

    def _finish(self) -> AccessUnit | None:
        if not self.nals:
            self.key = False
            return None
        au = AccessUnit(b"".join(START + n for n in self.nals), self.ts or 0, self.key)
        self.nals, self.key = [], False
        return au

    def push(self, payload: bytes, marker: bool, ts: int) -> list[AccessUnit]:
        out: list[AccessUnit] = []
        if self.ts is not None and ts != self.ts:
            au = self._finish()
            if au:
                out.append(au)
            self.fu = None
        self.ts = ts
        if not payload:
            return out
        if self.codec == "H264":
            self._push264(payload)
        else:
            self._push265(payload)
        if marker:
            au = self._finish()
            if au:
                out.append(au)
        return out

    def _push264(self, p: bytes) -> None:
        t = p[0] & 0x1F
        if 1 <= t <= 23:
            self._add(p)
        elif t == 24:  # STAP-A
            i = 1
            while i + 2 <= len(p):
                n = struct.unpack(">H", p[i:i + 2])[0]
                self._add(p[i + 2:i + 2 + n])
                i += 2 + n
        elif t == 28 and len(p) > 2:  # FU-A
            s, e, nt = p[1] & 0x80, p[1] & 0x40, p[1] & 0x1F
            if s:
                self.fu = bytearray([(p[0] & 0xE0) | nt]) + p[2:]
            elif self.fu is not None:
                self.fu += p[2:]
            else:
                self.lost_fragments += 1
            if e and self.fu is not None:
                self._add(bytes(self.fu))
                self.fu = None

    def _push265(self, p: bytes) -> None:
        if len(p) < 3:
            return
        t = (p[0] >> 1) & 0x3F
        if t < 48:
            self._add(p)
        elif t == 48:  # aggregation packet
            i = 2
            while i + 2 <= len(p):
                n = struct.unpack(">H", p[i:i + 2])[0]
                self._add(p[i + 2:i + 2 + n])
                i += 2 + n
        elif t == 49:  # fragmentation unit
            s, e, nt = p[2] & 0x80, p[2] & 0x40, p[2] & 0x3F
            if s:
                self.fu = bytearray([(p[0] & 0x81) | (nt << 1), p[1]]) + p[3:]
            elif self.fu is not None:
                self.fu += p[3:]
            else:
                self.lost_fragments += 1
            if e and self.fu is not None:
                self._add(bytes(self.fu))
                self.fu = None


@dataclass
class VideoSample:
    codec: str
    clock_rate: int
    sdp_media: SdpMedia
    access_units: list
    seconds: float
    packets: int
    bytes_read: int

    @property
    def keyframes(self) -> int:
        return sum(1 for a in self.access_units if a.keyframe)

    def fps(self) -> float | None:
        ts = [a.rtp_ts for a in self.access_units]
        if len(ts) < 3:
            return None
        span = 0
        for a, b in zip(ts, ts[1:]):
            d = (b - a) & 0xFFFFFFFF
            span += d - (1 << 32) if d >= (1 << 31) else d
        return round((len(ts) - 1) * self.clock_rate / span, 2) if span > 0 else None

    def keyframe_interval_s(self) -> float | None:
        idx = [i for i, a in enumerate(self.access_units) if a.keyframe]
        fps = self.fps()
        if len(idx) < 2 or not fps:
            return None
        return round((idx[1] - idx[0]) / fps, 2)

    def annexb_from_first_keyframe(self) -> bytes:
        """Parameter sets from the SDP, then every access unit from the first keyframe on (decodable from the start)."""
        first = next((i for i, a in enumerate(self.access_units) if a.keyframe), None)
        if first is None:
            return b""
        head = b"".join(START + ps for ps in self.sdp_media.parameter_sets())
        return head + b"".join(a.data for a in self.access_units[first:])


# ---------------------------------------------------------------------------------------------------------------- client
class RtspClient:
    """One RTSP connection to one recorder. Use as a context manager."""

    def __init__(self, host: str, port: int, *, policy: TargetPolicy, credentials: Credentials | None = None,
                 timeout: float = 5.0, allow_basic: bool = False, canary: CanaryGuard | None = None,
                 canary_key: str | None = None, credential_timeout: float = 12.0, stored_credential: bool = False) -> None:
        self.host = policy.check(host)  # target policy on every dial, before any packet
        self.port = int(port)
        if not 1 <= self.port <= 65535:
            raise ValueError("port must be 1-65535")
        self.credentials = credentials
        self.timeout = timeout
        self.credential_timeout = max(float(credential_timeout), float(timeout))
        self.stored_credential = stored_credential  # the vault's credential (agent checks): a refusal of it is sticky
        self.allow_basic = allow_basic
        self.canary = canary
        self.canary_key = canary_key or f"{self.host}:{self.port}"
        self.sock: socket.socket | None = None
        self.buf = b""
        self.cseq = 0
        self.nc = 0
        self.session: str | None = None
        self._digest: dict | None = None
        self._basic = False
        self.proven = False  # the credential was accepted on this connection
        self.credentialed_requests = 0
        self.interleaved = (0, 1)

    # -------------------------------------------------------------------------------------------- connection
    def connect(self) -> None:
        self.close()
        try:  # an IPv6 link-local zone id (fe80::1%12) is kept: getaddrinfo needs it to pick the interface
            self.sock = socket.create_connection((self.host, self.port), timeout=self.timeout)
        except OSError as e:
            raise RtspConnectError(f"cannot connect to {self.host}:{self.port}: {type(e).__name__}") from None
        self.buf = b""

    def close(self) -> None:
        if self.sock is not None:
            try:
                self.sock.close()
            except OSError:
                pass
            self.sock = None

    def __enter__(self) -> "RtspClient":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def url(self, path: str = "") -> str:
        h = f"[{self.host}]" if ":" in self.host else self.host
        return f"rtsp://{h}:{self.port}/{path.lstrip('/')}"

    def _peer_closed(self) -> bool:
        if self.sock is None:
            return True
        if self.buf:
            return False
        try:
            self.sock.setblocking(False)
            try:
                return self.sock.recv(1, socket.MSG_PEEK) == b""
            except (BlockingIOError, InterruptedError):
                return False
            except OSError:
                return True
        finally:
            if self.sock is not None:
                self.sock.settimeout(self.timeout)

    # -------------------------------------------------------------------------------------------- wire
    def _recv(self) -> None:
        try:
            chunk = self.sock.recv(65536)
        except socket.timeout:
            raise
        except OSError as e:
            raise RtspConnectError(f"connection to {self.host}:{self.port} failed: {type(e).__name__}") from None
        if not chunk:
            raise RtspConnectError(f"{self.host}:{self.port} closed the connection")
        self.buf += chunk

    def next_message(self) -> tuple:
        """('rtp', channel, payload) for an interleaved frame, ('rtsp', RtspResponse) for a response."""
        while True:
            if self.buf[:1] == b"$":
                if len(self.buf) >= 4:
                    n = struct.unpack(">H", self.buf[2:4])[0]
                    if len(self.buf) >= 4 + n:
                        ch, data = self.buf[1], self.buf[4:4 + n]
                        self.buf = self.buf[4 + n:]
                        return ("rtp", ch, data)
                self._recv()
                continue
            i = self.buf.find(b"\r\n\r\n")
            if i < 0:
                if len(self.buf) > MAX_HEADER_BYTES:
                    raise RtspProtocolError("response header too large")
                self._recv()
                continue
            lines = self.buf[:i].decode("utf-8", errors="replace").split("\r\n")
            hdrs: dict = {}
            auth: list = []
            for line in lines[1:]:
                k, _, v = line.partition(":")
                k = k.strip().lower()
                if k == "www-authenticate":
                    auth.append(v.strip())
                hdrs[k] = v.strip()
            try:
                length = int(hdrs.get("content-length", "0") or 0)
            except ValueError:
                raise RtspProtocolError("bad Content-Length") from None
            if length < 0 or length > MAX_BODY_BYTES:
                raise RtspProtocolError("response body too large")
            while len(self.buf) < i + 4 + length:
                self._recv()
            body = self.buf[i + 4:i + 4 + length]
            self.buf = self.buf[i + 4 + length:]
            m = re.match(r"RTSP/1\.\d (\d{3}) ?(.*)", lines[0])
            if not m:
                continue  # a request from the server (e.g. keep-alive OPTIONS): ignore
            return ("rtsp", RtspResponse(int(m.group(1)), m.group(2), hdrs, auth, body))

    def _send(self, method: str, uri: str, headers: dict | None, authorization: str | None) -> int:
        if self.sock is None:
            self.connect()
        self.cseq += 1
        h = {"CSeq": str(self.cseq), "User-Agent": USER_AGENT}
        if self.session:
            h["Session"] = self.session
        if authorization:
            h["Authorization"] = authorization
        h.update(headers or {})
        msg = f"{method} {uri} RTSP/1.0\r\n" + "".join(f"{k}: {v}\r\n" for k, v in h.items()) + "\r\n"
        try:
            self.sock.sendall(msg.encode("utf-8"))
        except OSError as e:
            raise RtspConnectError(f"send to {self.host}:{self.port} failed: {type(e).__name__}") from None
        return self.cseq

    def _await(self, method: str, cseq: int, timeout: float) -> RtspResponse:
        """The response to request `cseq`, waiting at most `timeout` seconds in total (RtspConnectError otherwise)."""
        deadline = time.monotonic() + timeout
        try:
            while True:
                left = deadline - time.monotonic()
                if left <= 0:
                    raise RtspConnectError(f"{method} to {self.host}:{self.port} timed out")
                self.sock.settimeout(min(self.timeout, left))
                try:
                    kind, *rest = self.next_message()
                except socket.timeout:
                    continue  # the deadline above decides
                if kind != "rtsp":
                    continue
                r = rest[0]
                if r.header("cseq") not in (None, str(cseq)):
                    continue  # an answer to an earlier keep-alive
                return r
        finally:
            if self.sock is not None:
                self.sock.settimeout(self.timeout)

    def _exchange(self, method: str, uri: str, headers: dict | None, authorization: str | None) -> RtspResponse:
        return self._await(method, self._send(method, uri, headers, authorization), self.timeout)

    # -------------------------------------------------------------------------------------------- auth
    def _authorization(self, method: str, uri: str) -> str | None:
        if self.credentials is None:
            return None
        if self._digest is not None:
            self.nc += 1
            return digest_authorization(self._digest, self.credentials.user, self.credentials.password, method, uri, self.nc)
        if self._basic:
            raw = f"{self.credentials.user}:{self.credentials.password}".encode("utf-8")
            return "Basic " + base64.b64encode(raw).decode("ascii")
        return None

    def _choose_scheme(self, challenges: list[str]) -> None:
        parsed = [parse_challenge(c) for c in challenges]
        digest = [p for s, p in parsed if s == "digest" and (p.get("algorithm") or "MD5").upper() in ("MD5", "MD5-SESS")]
        if digest:
            self._digest, self.nc = digest[0], 0
            return
        if any(s == "basic" for s, _ in parsed):
            if not self.allow_basic:
                raise RtspUnsupportedAuth("the recorder offers only Basic authentication (password sent unencrypted); "
                                          "it is refused unless Basic is explicitly allowed for this recorder")
            self._basic = True
            return
        raise RtspUnsupportedAuth("the recorder offers no supported authentication scheme")

    @staticmethod
    def _stale(r: RtspResponse) -> bool:
        return any(parse_challenge(c)[1].get("stale", "").lower() == "true" for c in r.www_authenticate)

    def _send_credentialed(self, method: str, uri: str, headers: dict | None) -> RtspResponse:
        """Put one credentialed request on the wire and wait (credential_timeout) for its answer.
        RtspConnectError: nothing was sent (connect or send failed). RtspNoAnswer: it was sent, but no usable answer came."""
        cseq = self._send(method, uri, headers, self._authorization(method, uri))
        self.credentialed_requests += 1  # from here on the credential has left the connector
        try:
            return self._await(method, cseq, self.credential_timeout)
        except RtspError as e:
            raise RtspNoAnswer(f"{method} to {self.host}:{self.port} was sent with credentials but not answered "
                               f"({type(e).__name__}: {e})") from None

    def _credentialed(self, method: str, uri: str, headers: dict | None) -> RtspResponse:
        """Send one credentialed request. An unproven credential goes through the canary guard and is never retried:
        - refused (401)                    -> failure recorded (sticky for the vault's credential), RtspAuthFailed
        - sent, but no answer / bad answer -> failure recorded ('no_answer'), RtspNoAnswer
        - not sent at all (connect/send)   -> reservation released, nothing recorded
        A Digest 401 with stale=true is resent once only on a connection where this credential was already accepted
        (RFC 7616: the nonce expired). On an unproven credential it is a failure like any other 401, so a recorder that
        always answers stale=true still gets exactly one credentialed request per attempt."""
        unproven = not self.proven
        guard = self.canary if unproven else None
        if guard is not None:
            guard.begin_attempt(self.canary_key, stored=self.stored_credential)  # raises CanaryBlocked
        sent_before = self.credentialed_requests
        try:
            r = self._send_credentialed(method, uri, headers)
            if r.status == 401 and not unproven and self._digest is not None and self._stale(r):
                self._choose_scheme(r.www_authenticate)
                r = self._send_credentialed(method, uri, headers)
        except BaseException:
            if guard is not None:
                if self.credentialed_requests > sent_before:
                    guard.record_failure(self.canary_key, NO_ANSWER, stored=self.stored_credential)
                else:
                    guard.abandon_attempt(self.canary_key)
            raise
        if r.status == 401:
            self.proven = False
            if self.canary is not None:
                self.canary.record_failure(self.canary_key, REFUSED, stored=self.stored_credential)
            raise RtspAuthFailed(f"{self.host}:{self.port} refused the credential for user {self.credentials.user!r}")
        if unproven:
            self.proven = True
            if self.canary is not None:
                self.canary.record_success(self.canary_key)
        return r

    def request(self, method: str, uri: str, headers: dict | None = None, *, credentials: bool = True) -> RtspResponse:
        if credentials and self.credentials is not None and (self._digest is not None or self._basic):
            return self._credentialed(method, uri, headers)
        r = self._exchange(method, uri, headers, None)
        if r.status == 401 and credentials and self.credentials is not None:
            self._choose_scheme(r.www_authenticate)
            if (r.header("connection") or "").lower() == "close" or self._peer_closed():
                self.connect()  # some recorders close after a challenge: the one attempt goes on a fresh connection
            return self._credentialed(method, uri, headers)
        return r

    # -------------------------------------------------------------------------------------------- methods
    def options(self, path: str = "") -> RtspResponse:
        """Unauthenticated: never sends credentials, whatever the recorder answers."""
        return self.request("OPTIONS", self.url(path), credentials=False)

    def describe(self, path: str) -> RtspResponse:
        if self.credentials is not None and not self.proven and self.canary is not None:
            # do not even ask for a challenge while the circuit is open (or the stored credential was refused)
            self.canary.check(self.canary_key, stored=self.stored_credential)
        return self.request("DESCRIBE", self.url(path), {"Accept": "application/sdp"})

    def read_video_sample(self, path: str, *, max_seconds: float = 6.0, min_seconds: float = 2.5, want_keyframes: int = 2,
                          max_bytes: int = 16 * 1024 * 1024) -> VideoSample:
        """DESCRIBE, SETUP (RTP/AVP/TCP interleaved) and PLAY the first video track; collect access units."""
        d = self.describe(path)
        if d.status != 200:
            raise RtspStatusError("DESCRIBE", d.status, d.reason)
        sdp = parse_sdp(d.text)
        video = sdp.first_video()
        if video is None:
            raise RtspProtocolError("the stream has no video track")
        base = d.header("content-base") or d.header("content-location") or (self.url(path) + "/")
        s = self.request("SETUP", video.control_url(base), {"Transport": "RTP/AVP/TCP;unicast;interleaved=0-1"})
        if s.status != 200:
            raise RtspStatusError("SETUP", s.status, s.reason)
        self.session = (s.header("session") or "").split(";")[0].strip() or None
        m = re.search(r"interleaved=(\d+)-(\d+)", s.header("transport") or "")
        if m:
            self.interleaved = (int(m.group(1)), int(m.group(2)))
        play_url = resolve_control(base, sdp.session_control) if sdp.session_control else base
        p = self.request("PLAY", play_url, {"Range": "npt=0.000-"})
        if p.status != 200:
            raise RtspStatusError("PLAY", p.status, p.reason)
        codec = video.codec or "unknown"
        depack = Depacketizer(codec) if codec in ("H264", "H265") else None
        aus: list[AccessUnit] = []
        packets = nbytes = 0
        start = time.monotonic()
        self.sock.settimeout(0.5)
        try:
            while True:
                el = time.monotonic() - start
                keys = sum(1 for a in aus if a.keyframe)
                if el >= max_seconds or nbytes >= max_bytes or (el >= min_seconds and keys >= want_keyframes):
                    break
                try:
                    msg = self.next_message()
                except socket.timeout:
                    continue
                if msg[0] != "rtp" or msg[1] != self.interleaved[0]:
                    continue
                data = msg[2]
                if len(data) < 12 or data[0] >> 6 != 2:
                    continue
                packets += 1
                nbytes += len(data)
                cc = data[0] & 0x0F
                hdr = 12 + 4 * cc
                if data[0] & 0x10 and len(data) >= hdr + 4:
                    hdr += 4 + 4 * struct.unpack(">H", data[hdr + 2:hdr + 4])[0]
                end = len(data)
                if data[0] & 0x20 and end > hdr:
                    end -= data[-1]  # padding
                ts = struct.unpack(">I", data[4:8])[0]
                if depack is not None:
                    aus.extend(depack.push(data[hdr:end], bool(data[1] & 0x80), ts))
        finally:
            self.sock.settimeout(self.timeout)
            try:
                self._send("TEARDOWN", play_url, None, self._authorization("TEARDOWN", play_url))
            except RtspError:
                pass
        return VideoSample(codec, video.clock_rate, video, aus, round(time.monotonic() - start, 3), packets, nbytes)
