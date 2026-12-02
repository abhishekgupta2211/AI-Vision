"""Adapter base class.

identity()          who the recorder is (device_uid is stable for the recorder; vendor/model/firmware when known)
channels()          the channels to register: key, display name, RTSP path, profile (main|sub)
stream_url(ch)      the channel's RTSP URL WITHOUT credentials (safe to show and log)
source_url(ch)      the URL WITH credentials, wrapped in SecretUrl (for the media pump only; never logged)

Adapters never dial on their own; they describe the recorder. Dialling goes through RtspClient, which enforces the
target policy and the canary rule.
"""
from __future__ import annotations

import urllib.parse
from dataclasses import dataclass, field

from aivision_edge.rtsp import Credentials


class AdapterError(ValueError):
    pass


@dataclass(frozen=True)
class RecorderTarget:
    host: str
    port: int
    credentials: Credentials | None = field(default=None, repr=False)


@dataclass(frozen=True)
class RecorderIdentity:
    device_uid: str
    name: str
    vendor: str | None = None
    model: str | None = None
    firmware: str | None = None


@dataclass(frozen=True)
class ChannelSpec:
    channel_key: str
    name: str
    source_path: str
    profile: str = "sub"
    input_kind: str = "unknown"


class SecretUrl:
    """A URL that embeds credentials. str() and repr() are redacted; reveal() returns the real value."""

    __slots__ = ("_value", "_display")

    def __init__(self, value: str, display: str) -> None:
        self._value, self._display = value, display

    def reveal(self) -> str:
        return self._value

    def __str__(self) -> str:
        return self._display

    __repr__ = __str__


class RecorderAdapter:
    key = "base"

    def __init__(self, target: RecorderTarget, **options) -> None:
        self.target = target
        self.options = options

    def _host_for_url(self) -> str:
        return f"[{self.target.host}]" if ":" in self.target.host else self.target.host

    def identity(self) -> RecorderIdentity:
        raise NotImplementedError

    def channels(self) -> list[ChannelSpec]:
        raise NotImplementedError

    def stream_url(self, channel: ChannelSpec) -> str:
        return f"rtsp://{self._host_for_url()}:{self.target.port}/{channel.source_path.lstrip('/')}"

    def source_url(self, channel: ChannelSpec) -> SecretUrl:
        plain = self.stream_url(channel)
        c = self.target.credentials
        if c is None:
            return SecretUrl(plain, plain)
        userinfo = f"{urllib.parse.quote(c.user, safe='')}:{urllib.parse.quote(c.password, safe='')}"
        return SecretUrl(plain.replace("rtsp://", f"rtsp://{userinfo}@", 1), plain.replace("rtsp://", "rtsp://<redacted>@", 1))
