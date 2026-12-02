"""Recorder adapters (SPI). An adapter knows how one family of recorders names itself and its channels.

Built in: 'mock' (the aivision_sim mock NVR, Hikvision-style paths 101/102) and 'generic_rtsp' (any RTSP source with
paths given by the installer). ONVIF, Hikvision ISAPI and Dahua adapters plug in through the same base class.
"""
from __future__ import annotations

from aivision_edge.adapters.base import AdapterError, ChannelSpec, RecorderAdapter, RecorderIdentity, RecorderTarget
from aivision_edge.adapters.generic_rtsp import GenericRtspAdapter
from aivision_edge.adapters.mock import MockAdapter

ADAPTERS: dict[str, type[RecorderAdapter]] = {MockAdapter.key: MockAdapter, GenericRtspAdapter.key: GenericRtspAdapter}


def get_adapter(key: str, target: RecorderTarget, **options) -> RecorderAdapter:
    try:
        cls = ADAPTERS[key]
    except KeyError:
        raise AdapterError(f"unknown adapter {key!r}; available: {', '.join(sorted(ADAPTERS))}") from None
    return cls(target, **options)


__all__ = ["ADAPTERS", "AdapterError", "ChannelSpec", "GenericRtspAdapter", "MockAdapter", "RecorderAdapter",
           "RecorderIdentity", "RecorderTarget", "get_adapter"]
