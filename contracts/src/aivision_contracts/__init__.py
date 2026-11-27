"""Shared contracts for Technobren AI Vision (D-009): ids, enums, errors, permissions and timings.

Everything that two components must agree on lives here, so the backend, edge connector, media agent and AI worker
cannot drift apart.
"""
from aivision_contracts import errors, permissions, timings  # noqa: F401

__all__ = ["errors", "permissions", "timings"]
