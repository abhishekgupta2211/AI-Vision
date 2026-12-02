"""Generic RTSP adapter: any RTSP source; the installer gives the stream paths (one channel per path).

Paths may be written 'path' or 'key=path' (e.g. 'gate=Streaming/Channels/101'). A path may carry a query string, as
many recorders and cameras need (Dahua 'cam/realmonitor?channel=1&subtype=0'); the optional 'key=' prefix is split off
only when the part before the first '=' is a valid channel key (no '/', '?' or '&'), so such paths are never cut at
'channel='. Profile: a Dahua-style 'subtype=0' query is the main stream and any other subtype a sub stream; otherwise a
path whose last segment ends in '02' (Hikvision sub stream) or contains 'sub' is 'sub', anything else 'main'.
Refused: a scheme ('://'), user info ('@'), whitespace, a fragment ('#') - give the path only, never credentials.
"""
from __future__ import annotations

import re
import urllib.parse

from aivision_edge.adapters.base import AdapterError, ChannelSpec, RecorderAdapter, RecorderIdentity

KEY_RE = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
_FORBIDDEN = re.compile(r"[\s@#\\]")


def _profile(path: str) -> str:
    base, _, query = path.partition("?")
    q = urllib.parse.parse_qs(query, keep_blank_values=True)
    if "subtype" in q:
        return "main" if q["subtype"][0].strip() in ("", "0") else "sub"
    last = base.rstrip("/").rsplit("/", 1)[-1].lower()
    return "sub" if ("sub" in last or re.fullmatch(r"\d*02", last)) else "main"


def split_path_spec(raw: str, index: int) -> tuple[str, str]:
    """'gate=Streaming/Channels/101' -> ('gate', 'Streaming/Channels/101');
    'cam/realmonitor?channel=1&subtype=0' -> (str(index), 'cam/realmonitor?channel=1&subtype=0')."""
    key, sep, rest = raw.partition("=")
    if sep and KEY_RE.match(key):
        return key, rest
    return str(index), raw


class GenericRtspAdapter(RecorderAdapter):
    key = "generic_rtsp"

    def __init__(self, target, **options) -> None:
        super().__init__(target, **options)
        paths = list(options.get("paths") or [])
        if not paths:
            raise AdapterError("the generic_rtsp adapter needs at least one stream path (--paths)")
        specs, seen = [], set()
        for i, raw in enumerate(paths, start=1):
            if "://" in raw or _FORBIDDEN.search(raw.strip()):
                raise AdapterError(f"invalid stream path {raw!r}: give the path only, without scheme, host or credentials")
            key, path = split_path_spec(raw.strip(), i)
            path = path.strip().lstrip("/")
            if not path or path.startswith("?") or len(path) > 255:
                raise AdapterError(f"invalid stream path {raw!r}: give the path only, without scheme, host or credentials")
            if not KEY_RE.match(key) or key in seen:
                raise AdapterError(f"invalid or duplicate channel key {key!r}")
            seen.add(key)
            specs.append(ChannelSpec(channel_key=key, name=f"Channel {key}", source_path=path, profile=_profile(path)))
        self._channels = specs

    def identity(self) -> RecorderIdentity:
        name = self.options.get("name") or f"RTSP {self.target.host}:{self.target.port}"
        return RecorderIdentity(device_uid=f"rtsp:{self.target.host}:{self.target.port}", name=name)

    def channels(self) -> list[ChannelSpec]:
        return list(self._channels)
