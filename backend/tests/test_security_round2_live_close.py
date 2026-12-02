"""Round-2 verification follow-ups for the live and edge-plane items (2026-12-02).

heartbeat cap    a report over the cap (or one jsonb cannot hold) no longer fails the heartbeat: liveness and version are
                 recorded and the report is replaced by a marker; the cap fits the largest inventory the API accepts;
                 a literal backslash followed by 'u0000' is not mistaken for a NUL
adoption 409     an edge paired before the recorder lost its edge gets a distinguishable refusal (reason and detail)
sync window      /internal/v1/media/sync adds the 10 s expiry grace to ended_window_s, so even the smallest window still
                 reports a viewer that stopped renewing
login            signing in again in the same browser ends the viewer sessions of the replaced login session

Each test names what the code before this follow-up did.
"""
from __future__ import annotations

import json
import logging
import uuid

from conftest import run
from helpers import PASSPHRASE, register_tenant
from test_live import internal_client  # noqa: F401  (fixture reuse)
from test_security_round2_live import _pair_edge, _register, _site_with_camera, _sql, _sync, _view, _viewer_row

from aivision_backend.api import edge_gateway


def _reported(app_ctx, edge) -> dict:
    return json.loads(_sql(app_ctx, "SELECT reported FROM app.edge_devices WHERE id = $1", uuid.UUID(edge["id"]))[0]["reported"])


def _seen(app_ctx, edge):
    row = _sql(app_ctx, "SELECT last_seen_at, version FROM app.edge_devices WHERE id = $1", uuid.UUID(edge["id"]))[0]
    return row["last_seen_at"], row["version"]


def _max_inventory_report(key_len: int = 64, error_len: int = 1024) -> dict:
    """agent.reported_state at the largest inventory the API accepts: 8 recorders (D-129) x 128 channels (ChannelsIn),
    64-character channel keys (the channel_key limit), every channel in the longest status word, a long error per
    recorder and 32 forwarded streams."""
    ts = "2026-12-02T10:00:00+00:00"
    recs = {str(uuid.uuid4()): {"status": "online", "channels": {f"{i:0{key_len}d}": "stream_unavailable" for i in range(128)},
                                "reachable": False, "checked_at": ts, "described_at": ts, "error": "E" * error_len,
                                "canary_blocked_s": None} for _ in range(8)}
    fw = {str(uuid.uuid4()): {"state": "requested", "channel_key": "k" * key_len, "recorder_id": str(uuid.uuid4())} for _ in range(32)}
    return {"agent": {"version": "0.1.0", "pid": 4242, "started_at": ts, "uptime_s": 1, "os": "Windows-11-10.0.26100-SP0"},
            "recorders": recs, "forwarding": fw}


def _beat(edge, reported=None, *, raw: bytes | None = None, version: str = "0.1.0"):
    if raw is not None:
        return run(edge["client"].post("/edge/v1/heartbeat", headers=edge["h"], content=raw))
    return run(edge["client"].post("/edge/v1/heartbeat", headers=edge["h"], json={"version": version, "reported": reported}))


def test_the_largest_real_inventory_is_stored(client, app_ctx):
    """Before: 16 KiB cap; 8 recorders x 48 channels (18,066 B) already got 422 and the edge showed as offline."""
    c, _ = register_tenant(client, app_ctx["mailer"])
    edge = _site_with_camera(c, client)["edge"]
    report = _max_inventory_report()
    size = len(json.dumps(report, separators=(",", ":")).encode())
    assert 100 * 1024 < size <= edge_gateway.REPORTED_MAX_BYTES < 256 * 1024
    r = _beat(edge, report)
    assert r.status_code == 200, r.status_code
    assert _reported(app_ctx, edge) == report


def test_an_oversize_or_unstorable_report_never_stops_the_heartbeat(client, app_ctx, caplog):
    """Before: 422 for every heartbeat while the report was over the cap or held a NUL, so last_seen_at stopped and the
    dashboard showed a working edge as offline (exactly during a recorder outage, when error strings grow)."""
    caplog.set_level(logging.WARNING, logger="aivision.api.edge")
    c, _ = register_tenant(client, app_ctx["mailer"])
    edge = _site_with_camera(c, client)["edge"]
    assert _beat(edge, {"cpu": 1}, version="0.1.0").status_code == 200
    t0, _ = _seen(app_ctx, edge)

    big = _max_inventory_report(error_len=8 * 1024)                    # 8 KiB errors: over the cap
    size = len(json.dumps(big, separators=(",", ":")).encode())
    assert size > edge_gateway.REPORTED_MAX_BYTES
    r = _beat(edge, big, version="0.1.1")
    assert r.status_code == 200 and "EEEE" not in r.text
    t1, version = _seen(app_ctx, edge)
    assert t1 > t0 and version == "0.1.1"                             # liveness and version recorded
    assert _reported(app_ctx, edge) == {"_dropped": {"reason": "too_large", "bytes": size, "limit": edge_gateway.REPORTED_MAX_BYTES}}

    for bad, why in ((b'{"reported": {"s": "a\\u0000b"}}', "unstorable_text"), (b'{"reported": {"k": "\\ud800"}}', "unstorable_text"),
                     (b'{"reported": {"n": NaN}}', "not_json")):
        r = _beat(edge, raw=bad)
        assert r.status_code == 200, (bad, r.status_code, r.text)
        assert _reported(app_ctx, edge)["_dropped"]["reason"] == why
    t2, _ = _seen(app_ctx, edge)
    assert t2 > t1
    warned = [m for m in (r.getMessage() for r in caplog.records) if "reported state not stored" in m]
    assert len(warned) == 1 and edge["id"] in warned[0]                 # at most once per DROPPED_WARN_EVERY_S per edge


def test_a_literal_backslash_u0000_is_not_a_nul(client, app_ctx):
    """Before: the NUL check ran on json.dumps output, so a Windows path or error text containing a backslash followed
    by 'u0000' (no NUL at all) got 422 on every heartbeat."""
    c, _ = register_tenant(client, app_ctx["mailer"])
    edge = _site_with_camera(c, client)["edge"]
    report = {"p": "C:\\u0000x", "e": "escaped \\\\u0000 too"}
    assert "\x00" not in json.dumps(report) and "\\\\u0000" in json.dumps(report)
    assert _beat(edge, report).status_code == 200
    assert _reported(app_ctx, edge) == report


def test_an_edge_paired_before_the_revoke_gets_a_distinguishable_refusal(client, app_ctx):
    """Before: both refusals were the same bare 409, and the edge logged that the recorder was served by another edge
    'until that edge is revoked', which is false for an edge paired before the revoke."""
    c, _ = register_tenant(client, app_ctx["mailer"])
    cam = _site_with_camera(c, client)
    pre = _pair_edge(c, client, cam["site"]["id"], "Replacement paired first")
    owned = _register(pre, cam["uid"], host="10.66.6.7")                 # A still owns it
    assert owned.status_code == 409 and owned.json()["code"] == "recorder_owned_by_other_edge"
    assert owned.json()["reason"] == "owned_by_other_edge" and "detail" not in owned.json()

    assert run(c.post(f"/api/v1/edges/{cam['edge']['id']}/revoke")).status_code == 200
    r = _register(pre, cam["uid"])
    body = r.json()
    assert r.status_code == 409 and body["code"] == "recorder_owned_by_other_edge" and body["reason"] == "paired_before_unowned"
    assert "Pair this edge device again" in body["detail"]
    assert cam["uid"] not in r.text and cam["edge"]["id"] not in r.text   # nothing echoed
    fresh = _pair_edge(c, client, cam["site"]["id"], "Replacement paired after")
    assert _register(fresh, cam["uid"]).status_code == 200            # pairing (again) after the revoke adopts


def test_the_smallest_sync_window_still_reports_a_viewer_that_stopped_renewing(client, app_ctx, internal_client):  # noqa: F811
    """Before: ended_window_s=10 meant the window [now-10 s, ...) while 0012 reports an unended viewer only once
    expires_at < now-10 s, so such a viewer was never reported (verifier: expired 11 s ago, window 10 -> missing)."""
    c, _ = register_tenant(client, app_ctx["mailer"])
    cam = _site_with_camera(c, client)
    stopped, fresh, old = (_view(c, cam["camera_id"]) for _ in range(3))
    # window 10 s + grace 10 s: reported while 10 s < age < 20 s; offsets keep several seconds of margin under load
    for v, ago in ((stopped, 12), (fresh, 1), (old, 40)):
        _sql(app_ctx, "UPDATE app.viewer_sessions SET expires_at = now() - make_interval(secs => $2) WHERE id = $1",
             uuid.UUID(v["viewer_session_id"]), float(ago))
    auth = {"authorization": f"Service {app_ctx['settings'].service_tokens['media_agent']}"}
    r = run(internal_client.get("/internal/v1/media/sync", headers=auth, params={"ended_window_s": 10}))
    assert r.status_code == 200
    ended = set(r.json()["viewer_ended"])
    assert stopped["viewer_session_id"] in ended                      # past the grace, inside window + grace
    assert fresh["viewer_session_id"] not in ended                    # still within the grace
    assert old["viewer_session_id"] not in ended                      # the window stays bounded
    assert old["viewer_session_id"] in set(_sync(internal_client, app_ctx)["viewer_ended"])  # the default 900 s window


def test_signing_in_again_ends_the_viewer_sessions_of_the_replaced_login(client, app_ctx, internal_client):  # noqa: F811
    """Before: login left the old session valid, so its viewer row lived until expires_at plus the grace and the old
    player's renew and DELETE got 404 without ending it."""
    c, s = register_tenant(client, app_ctx["mailer"])
    cam = _site_with_camera(c, client)
    v = _view(c, cam["camera_id"])
    assert run(c.post("/api/v1/auth/login", json={"email": s["email"], "password": PASSPHRASE})).status_code == 200
    row = _viewer_row(app_ctx, v["viewer_session_id"])
    assert row["end_reason"] == "revoked" and row["ended_at"] is not None
    assert v["viewer_session_id"] in set(_sync(internal_client, app_ctx)["viewer_ended"])   # the media agent kicks it
    assert run(c.post(f"/api/v1/viewer-sessions/{v['viewer_session_id']}/renew")).status_code == 404
    v2 = _view(c, cam["camera_id"])                                    # the player starts over with the new session
    assert run(c.post(f"/api/v1/viewer-sessions/{v2['viewer_session_id']}/renew")).status_code == 200
