"""Events list paging (exact cursor for equal occurred_at) and zone validation (edges that cross are refused).

The web app's events list refreshes every row it shows by paging from the newest event, so the cursor must never skip
or repeat an event, also when several events share one occurred_at. A zone whose edges cross is refused because the AI
worker tests "inside" with the even-odd rule, which does not match the drawn area of such a polygon.
"""
from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone

from conftest import run
from helpers import register_tenant
from test_events import ZONE, _assignment, _event_body
from test_live import _paired_camera, internal_client  # noqa: F401  (fixture reuse)


def test_event_pages_follow_an_exact_cursor(client, app_ctx, internal_client):  # noqa: F811
    c, _ = register_tenant(client, app_ctx["mailer"])
    cid = _paired_camera(c, client)["camera_id"]
    assert run(c.request("PUT", f"/api/v1/cameras/{cid}/ai", json={"enabled": True, "module_key": "restricted_zone_intrusion",
                                                                   "zone": ZONE})).status_code == 200
    item, auth = _assignment(internal_client, app_ctx["settings"], cid)
    base = datetime.now(timezone.utc).replace(microsecond=123456) - timedelta(hours=1)
    # three events at one time, two at another, then two on their own: 7 events, 4 distinct times
    times = [base, base, base, base + timedelta(seconds=1), base + timedelta(seconds=1), base + timedelta(seconds=2),
             base + timedelta(seconds=3)]
    for t in times:
        r = run(internal_client.post("/internal/v1/ai/events", headers=auth, json=_event_body(
            item, occurred_at=t.isoformat(), snapshot_png_b64=None, source_key=f"{cid}:{secrets.token_hex(6)}")))
        assert r.status_code == 201 and r.json()["duplicate"] is False, r.json()

    everything = run(c.get("/api/v1/events", params={"limit": 200})).json()["items"]
    assert len(everything) == 7
    keys = [(e["occurred_at"], e["id"]) for e in everything]
    assert keys == sorted(keys, key=lambda k: (datetime.fromisoformat(k[0]), k[1]), reverse=True)

    for size in (1, 2, 3):
        seen, cursor = [], None
        for _ in range(10):
            params = {"limit": size}
            if cursor:
                params.update(before=cursor["occurred_at"], before_id=cursor["id"])
            page = run(c.get("/api/v1/events", params=params)).json()["items"]
            seen += page
            if len(page) < size:
                break
            cursor = page[-1]
        assert [e["id"] for e in seen] == [e["id"] for e in everything], size  # nothing skipped, nothing twice

    # `before` alone keeps its old meaning (strictly older), and `before_id` alone changes nothing
    older = run(c.get("/api/v1/events", params={"before": everything[0]["occurred_at"], "limit": 200})).json()["items"]
    assert [e["id"] for e in older] == [e["id"] for e in everything[1:]]
    at_base = run(c.get("/api/v1/events", params={"before": base.isoformat(), "limit": 200})).json()["items"]
    assert at_base == []
    ignored = run(c.get("/api/v1/events", params={"before_id": everything[0]["id"], "limit": 200})).json()["items"]
    assert len(ignored) == 7
    assert run(c.get("/api/v1/events", params={"before": base.isoformat(), "before_id": "nope"})).status_code == 422


def test_zones_with_crossing_edges_are_refused(client, app_ctx):
    c, _ = register_tenant(client, app_ctx["mailer"])
    cid = _paired_camera(c, client)["camera_id"]

    def put(zone):
        return run(c.request("PUT", f"/api/v1/cameras/{cid}/ai", json={"enabled": True, "module_key": "restricted_zone_intrusion",
                                                                       "zone": zone}))

    crossing = {
        "bow-tie (corners clicked in Z order)": [[0.1, 0.1], [0.9, 0.1], [0.1, 0.9], [0.9, 0.9]],
        "uneven bow-tie with a large area": [[0.1, 0.1], [0.9, 0.1], [0.2, 0.9], [0.9, 0.5]],
        "pentagram": [[0.5, 0.1], [0.73511, 0.82361], [0.11958, 0.37639], [0.88042, 0.37639], [0.26489, 0.82361]],
        "a corner lying on another edge": [[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.5, 0.1], [0.1, 0.9]],
        "the same corner twice": [[0.1, 0.1], [0.5, 0.5], [0.9, 0.1], [0.9, 0.9], [0.5, 0.5], [0.1, 0.9]],
    }
    for name, zone in crossing.items():
        r = put(zone)
        assert r.status_code == 422, (name, r.status_code)
        errors = r.json()["errors"]
        assert errors[0]["field"] == "zone" and "cross" in errors[0]["message"], (name, errors)

    simple = {
        "triangle": [[0.2, 0.2], [0.8, 0.2], [0.5, 0.8]],
        "rectangle": [[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]],
        "concave L shape": [[0.1, 0.1], [0.5, 0.1], [0.5, 0.5], [0.9, 0.5], [0.9, 0.9], [0.1, 0.9]],
        "a point halfway along an edge": [[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9], [0.1, 0.5]],
    }
    version = 0
    for name, zone in simple.items():
        r = put(zone)
        assert r.status_code == 200, (name, r.json())
        assert r.json()["config_version"] == version + 1
        version += 1
