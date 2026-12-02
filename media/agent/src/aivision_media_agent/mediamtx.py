"""Cloud media node configuration for MediaMTX 1.21.4 and a small API client.

Proven settings from spikes P0-3a/P0-3b (ADR 0004): RTSP over TCP only, Basic only (the only RTSP scheme an HTTP hook
can check), WHEP on loopback with ICE on UDP 127.0.0.1:8189 only, every unused server off, authMethod http to the media
agent, api/metrics excluded from the hook and bound to loopback, recording off (L1), and no publisher override (a
publisher holding a valid ticket cannot evict the one already on the path).
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class NodeConfig:
    rtsp_address: str = "127.0.0.1:8554"
    webrtc_address: str = "127.0.0.1:8889"
    ice_udp_address: str = "127.0.0.1:8189"
    api_address: str = "127.0.0.1:9997"
    hook_url: str = "http://127.0.0.1:8020/auth"
    allow_origins: tuple[str, ...] = ("http://localhost:3100", "http://127.0.0.1:8889")
    log_level: str = "info"


def cloud_config(node: NodeConfig, log_file: Path) -> dict:
    return {
        "logLevel": node.log_level, "logDestinations": ["file"], "logFile": log_file.as_posix(),
        "readTimeout": "10s", "writeTimeout": "10s",
        "authMethod": "http", "authHTTPAddress": node.hook_url,
        "authHTTPExclude": [{"action": "api"}, {"action": "metrics"}],
        "api": True, "apiAddress": node.api_address, "metrics": False, "pprof": False, "playback": False,
        "rtsp": True, "rtspTransports": ["tcp"], "rtspEncryption": "no", "rtspAddress": node.rtsp_address, "rtspAuthMethods": ["basic"],
        "rtmp": False, "hls": False, "srt": False, "moq": False,
        "webrtc": True, "webrtcAddress": node.webrtc_address, "webrtcEncryption": False,
        "webrtcAllowOrigins": list(node.allow_origins), "webrtcTrustedProxies": [],
        "webrtcLocalUDPAddress": node.ice_udp_address, "webrtcLocalTCPAddress": "",
        "webrtcIPsFromInterfaces": False, "webrtcIPsFromInterfacesList": [], "webrtcIPsFromInterfacesExcludeList": [],
        "webrtcAdditionalHosts": [node.ice_udp_address.split(":")[0]], "webrtcICEServers2": [],
        # overridePublisher off: a second publisher is refused instead of evicting the current one (MAO-3/ACI-04)
        "pathDefaults": {"rtspTransport": "tcp", "record": False, "overridePublisher": False},
        "paths": {"all_others": {}},
    }


def write_config(path: Path, cfg: dict) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cfg, indent=2), encoding="utf-8")  # JSON is valid YAML for MediaMTX; UTF-8 without BOM
    return path


class MediaMtxApi:
    def __init__(self, base: str, timeout: float = 3.0) -> None:
        self.base = base.rstrip("/")
        self.timeout = timeout

    def _get(self, path: str) -> dict:
        with urllib.request.urlopen(self.base + path, timeout=self.timeout) as r:
            return json.loads(r.read() or b"{}")

    def items(self, endpoint: str) -> list[dict]:
        out, page = [], 0
        while True:
            d = self._get(f"{endpoint}?page={page}&itemsPerPage=200")
            out += d.get("items", [])
            page += 1
            if page >= int(d.get("pageCount", 1) or 1):
                return out

    def kick(self, kind: str, session_id: str) -> int:
        req = urllib.request.Request(f"{self.base}/v3/{kind}/kick/{session_id}", data=b"", method="POST")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                return r.status
        except urllib.error.HTTPError as e:
            return e.code
