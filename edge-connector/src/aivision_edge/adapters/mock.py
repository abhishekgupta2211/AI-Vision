"""Adapter for the aivision_sim mock recorder (MediaMTX NVR simulator): two channels on Hikvision-style paths,
Streaming/Channels/101 (main, 1280x720) and Streaming/Channels/102 (sub, 640x360)."""
from __future__ import annotations

from aivision_edge.adapters.base import ChannelSpec, RecorderAdapter, RecorderIdentity

MOCK_CHANNELS = (("101", "Streaming/Channels/101", "main"), ("102", "Streaming/Channels/102", "sub"))


class MockAdapter(RecorderAdapter):
    key = "mock"

    def identity(self) -> RecorderIdentity:
        name = self.options.get("name") or f"Mock NVR {self.target.host}:{self.target.port}"
        return RecorderIdentity(device_uid=f"mock:{self.target.host}:{self.target.port}", name=name,
                                vendor="Technobren Simulator", model="MockNVR-MTX", firmware="mediamtx-1.21.4")

    def channels(self) -> list[ChannelSpec]:
        return [ChannelSpec(channel_key=k, name=f"Camera 1 {prof} ({k})", source_path=p, profile=prof, input_kind="ip")
                for k, p, prof in MOCK_CHANNELS]
