"""Forwarder interface: start or stop forwarding one channel to the cloud media plane, as desired state says.

The agent reconciles desired.recorders[].channels[].forwarding_enabled into start()/stop() calls. The media pump that
actually moves video (RTSP pull from the recorder, publish to the cloud ingest) implements this interface; until it
exists, LoggingForwarder records the decisions only. A ForwardSpec never carries recorder credentials in clear text:
source_url is a SecretUrl whose str() is redacted.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Protocol

from aivision_edge.logs import log_event


@dataclass(frozen=True)
class ForwardSpec:
    camera_id: str
    recorder_id: str
    channel_key: str
    profile: str
    stream_url: str                                   # without credentials
    source_url: object = field(default=None, repr=False, compare=False)  # SecretUrl for the media pump
    publish: dict | None = field(default=None, compare=False)            # ingest details from desired state, if any

    def fingerprint(self) -> tuple:
        return (self.camera_id, self.recorder_id, self.channel_key, self.profile, self.stream_url,
                bool(self.publish), (self.publish or {}).get("url"))


class Forwarder(Protocol):
    def start(self, spec: ForwardSpec) -> None: ...

    def stop(self, camera_id: str, reason: str = "") -> None: ...

    def active(self) -> dict[str, ForwardSpec]: ...

    def stop_all(self, reason: str = "") -> None: ...


class LoggingForwarder:
    """No-op forwarder: logs forwarder.start / forwarder.stop events and keeps the active set."""

    def __init__(self, logger: logging.Logger) -> None:
        self.log = logger
        self._active: dict[str, ForwardSpec] = {}

    def start(self, spec: ForwardSpec) -> None:
        self._active[spec.camera_id] = spec
        log_event(self.log, "forwarder.start", f"forwarding requested for camera {spec.camera_id} ({spec.stream_url})",
                  camera_id=spec.camera_id, recorder_id=spec.recorder_id, channel_key=spec.channel_key, profile=spec.profile,
                  stream_url=spec.stream_url, has_publish_target=bool(spec.publish), implementation="logging-noop")

    def stop(self, camera_id: str, reason: str = "") -> None:
        spec = self._active.pop(camera_id, None)
        if spec is not None:
            log_event(self.log, "forwarder.stop", f"forwarding stopped for camera {camera_id} ({reason or 'desired'})",
                      camera_id=camera_id, recorder_id=spec.recorder_id, channel_key=spec.channel_key, reason=reason or "desired",
                      implementation="logging-noop")

    def active(self) -> dict[str, ForwardSpec]:
        return dict(self._active)

    def stop_all(self, reason: str = "") -> None:
        for cid in list(self._active):
            self.stop(cid, reason)
