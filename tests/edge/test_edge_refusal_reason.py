"""The edge reads the optional 'reason' of a problem answer (for example the 409 recorder_owned_by_other_edge refinement
'paired_before_unowned', which tells the operator to pair the PC again instead of waiting for another edge)."""
from __future__ import annotations

import json

from aivision_edge.cloud import ApiRefusal, DeviceRevoked, _refusal


def test_reason_is_read_from_the_problem_body() -> None:
    raw = json.dumps({"code": "recorder_owned_by_other_edge", "title": "x", "reason": "paired_before_unowned"}).encode()
    e = _refusal(409, raw, None)
    assert isinstance(e, ApiRefusal) and e.code == "recorder_owned_by_other_edge" and e.reason == "paired_before_unowned"


def test_reason_is_optional_and_must_be_a_string() -> None:
    assert _refusal(409, json.dumps({"code": "conflict"}).encode(), None).reason is None
    assert _refusal(409, json.dumps({"code": "conflict", "reason": {"x": 1}}).encode(), None).reason is None
    assert _refusal(502, b"not json", None).reason is None
    revoked = _refusal(401, json.dumps({"code": "device_revoked"}).encode(), "3")
    assert isinstance(revoked, DeviceRevoked) and revoked.retry_after == 3.0 and revoked.reason is None
