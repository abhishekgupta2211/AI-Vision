"""AI detection, events and notifications in the browser, against the real local stack (see conftest.py).

Besides the tenant API and `next start` from conftest.stack, this module starts the internal API
(aivision_backend.internal.app on 127.0.0.1:8001, database role app_worker, the same environment as the tenant API)
and acts as the AI worker against it with the svc_ai_worker service token, resolved exactly as the backend resolves it
(core/config.py) and never printed: it takes the signed lease from GET /internal/v1/ai/assignments and posts events with
a small generated PNG snapshot (zlib/struct, no camera footage).

Proves: the zone editor stores the clicked polygon (fractions of the frame) and the other AI settings; an event posted by
the worker raises the header bell within one 15 s poll, the panel links to the event page, which shows the snapshot
(same-origin, really decoded), the details and acknowledge/resolve without a reload; the events list, its filters (also
as deep links) and the camera page's cards show it; a camera name full of markup (it comes from the edge connector and
reaches the events table, the event page, the camera filter, the bell and the notifications page) is shown as text and
never runs; a repeated source_key is a duplicate, not a second event; a second tenant sees neither the event nor its
notification; a viewer sees the event without evidence (403 on the snapshot) and without the acknowledge/resolve buttons
or the AI card; turning AI off in the UI makes the worker's old lease answer 409 assignment_changed; dragging and arrow
keys move zone points; client validation blocks an intrusion zone that is missing. The events list stays complete and
current across a hidden tab and "Load more" (no gap, no stale status, equal occurred_at across a page boundary); the
zone editor works with a finger, the keyboard and typed values, refuses crossing edges and offers person detection an
optional zone (saved with its points, or null for the whole frame); polls never overlap and end after a timeout. Every test fails when a page raised an uncaught error
(conftest.no_page_errors).

Run (after `next build`, under the heavy lock):
  scripts\\aiv.ps1 heavy -Label web-events -- .local\\.venv\\Scripts\\python.exe -m pytest tests\\e2e\\test_web_events.py -q -s
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
import secrets
import struct
import subprocess
import time
import urllib.error
import urllib.request
import uuid
import zlib
from datetime import datetime, timedelta, timezone

import pytest
from conftest import APP_ORIGIN, PY, ROOT, port_free, stop_tree, wait_http
from playwright.sync_api import Browser, Locator, Page, expect
from web_helpers import edge_start, new_page, register, session_json, shot, sign_in

from aivision_backend.db import devdb

INTERNAL_PORT = 8001
INTERNAL = f"http://127.0.0.1:{INTERNAL_PORT}"
H = {"X-AIV-Request": "1", "Origin": APP_ORIGIN}  # CSRF headers for state-changing calls through the Next proxy
MODEL_SHA = hashlib.sha256(b"aivision e2e test model").hexdigest()
SNAPSHOT_SIZE = (64, 36)
VIEWPORT = {"width": 1366, "height": 900}
# A camera name as an edge connector could report it (channel names come from the recorder): if any page rendered it
# as HTML, the <b> would exist and the <img> would run its onerror handler.
MARKUP_CAMERA = 'Back gate <img src=x onerror=window.__xss=1> <b data-testid="injected-markup">bold</b>'
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


# ------------------------------------------------------------------------------------------------ AI worker side


class InternalClient:
    """Acts as the AI worker against /internal/v1 with urllib. The service token stays inside this object: it is
    never printed, and assertion messages built from its answers leave out leases and media tickets."""

    def __init__(self, token: str) -> None:
        self._authorization = f"Service {token}"

    def __repr__(self) -> str:
        return "InternalClient(token hidden)"

    def call(self, method: str, path: str, body: dict | None = None) -> tuple[int, object]:
        headers = {"Accept": "application/json", "Authorization": self._authorization}
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(f"{INTERNAL}{path}", data=data, method=method, headers=headers)
        try:
            with _OPENER.open(req, timeout=15) as r:
                raw = r.read()
                return r.status, json.loads(raw) if raw else None
        except urllib.error.HTTPError as e:
            raw = e.read()
            try:
                return e.code, json.loads(raw) if raw else None
            except ValueError:
                return e.code, raw.decode("utf-8", "replace")[:300]


def ai_worker_token(env: dict[str, str]) -> str:
    """The svc_ai_worker token as the backend resolves it (core/config.py: AIV_SVC_AI_WORKER_TOKEN, AIV_KEYS_DIR or
    .local/secrets/keys.json). `env` is the tenant API's environment, a copy of this process's environment plus the
    run's settings, so the token is the one the internal API started with it accepts."""
    from aivision_backend.core.config import load_settings

    return load_settings(env=env["AIV_ENV"], db_api_dsn=env["AIV_DB_API_DSN"]).service_tokens["ai_worker"]


@pytest.fixture(scope="module")
def internal_api(stack):
    """The internal API on 127.0.0.1:8001 against the run's database as app_worker; always stopped at the end."""
    if not port_free(INTERNAL_PORT):
        pytest.fail(f"port {INTERNAL_PORT} is already in use; stop the process using it first (the internal API needs it)")
    env = dict(stack["env"])
    env["AIV_DB_WORKER_DSN"] = devdb.dsn("app_worker", stack["db"])
    log_path = stack["logs"] / "internal.log"
    log = open(log_path, "w", encoding="utf-8")
    proc = None
    try:
        proc = subprocess.Popen(
            [str(PY), "-m", "uvicorn", "--factory", "aivision_backend.internal.app:create_app", "--host", "127.0.0.1",
             "--port", str(INTERNAL_PORT), "--no-proxy-headers"],
            cwd=str(ROOT), stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, env=env)
        try:
            wait_http(f"{INTERNAL}/healthz", 60, proc)
        except RuntimeError as exc:
            pytest.fail(f"the internal API did not start: {exc}; see {log_path}")
        yield InternalClient(ai_worker_token(env))
    finally:
        stop_tree(proc)
        log.close()


def tiny_png(width: int = SNAPSHOT_SIZE[0], height: int = SNAPSHOT_SIZE[1]) -> bytes:
    """A valid RGB PNG (a colour gradient), built with zlib and struct."""
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    rows = b"".join(b"\x00" + b"".join(bytes((x * 4 % 256, y * 7 % 256, 160)) for x in range(width)) for y in range(height))
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(rows, 9)) + chunk(b"IEND", b"")


def wait_for_assignment(internal: InternalClient, camera_id: str, timeout: float = 20.0) -> dict:
    """This camera's entry in the AI worker's work list (with its lease), polled like the worker does."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        status, body = internal.call("GET", "/internal/v1/ai/assignments")
        # the answer holds leases and media tickets: only the status and the error code go into messages
        assert status == 200, (status, body.get("code") if isinstance(body, dict) else None)
        for item in body["items"]:
            if str(item["camera_id"]) == camera_id:
                return item
        time.sleep(0.5)
    raise AssertionError(f"camera {camera_id} did not appear in the AI assignments within {timeout} s")


def assigned_camera_ids(internal: InternalClient) -> set[str]:
    status, body = internal.call("GET", "/internal/v1/ai/assignments")
    assert status == 200, (status, body.get("code") if isinstance(body, dict) else None)
    return {str(item["camera_id"]) for item in body["items"]}


def post_event(internal: InternalClient, lease: str, source_key: str, confidence: float = 0.87,
               snapshot: bool = True) -> tuple[int, dict]:
    body = {
        "lease": lease,
        "occurred_at": datetime.now(timezone.utc).isoformat(),
        "peak_confidence": confidence,
        "model_sha256": MODEL_SHA,
        "source_key": source_key,
        # event.details is never shown at all (checked on the event page)
        "details": {"track_id": 7, "frames": 12, "label": '<b data-testid="injected-markup">details label</b>'},
    }
    if snapshot:
        body["snapshot_png_b64"] = base64.b64encode(tiny_png()).decode("ascii")
    return internal.call("POST", "/internal/v1/ai/events", body)


# ------------------------------------------------------------------------------------------------ tenant side


def add_forwarding_camera(page: Page, edge, camera_name: str) -> dict:
    """A site, a paired and active edge, a recorder with one 640x360 channel and forwarding on, set up through the same
    APIs the pages use (as in test_web_live.py). The page must be signed in."""
    api = page.context.request
    r = api.post(f"{APP_ORIGIN}/api/v1/sites", data={"name": "Warehouse", "country": "IN", "timezone": "Asia/Kolkata"},
                 headers=H)
    assert r.status == 201, r.text()
    site_id = r.json()["id"]
    r = api.post(f"{APP_ORIGIN}/api/v1/sites/{site_id}/edge-pairing-codes", headers=H)
    assert r.status == 201, r.text()
    pairing = r.json()
    secret = secrets.token_urlsafe(32)
    status, body = edge_start(edge, pairing["code"], "Warehouse PC", secret=secret)
    assert status == 200, body
    r = api.post(f"{APP_ORIGIN}/api/v1/edge-pairings/{pairing['pairing_id']}/confirm",
                 data={"match_code": body["match_code"]}, headers=H)
    assert r.status == 201, r.text()
    status, body = edge.call("POST", "/pairing/poll", {"pairing_id": pairing["pairing_id"], "device_secret": secret})
    assert status == 200 and body["status"] == "confirmed", body
    status, body = edge.call("POST", "/oauth/token", {"device_id": body["device_id"], "device_secret": secret})
    assert status == 200, body.get("code") if isinstance(body, dict) else status
    edge.token = body["access_token"]
    assert edge.call("POST", "/heartbeat", {"version": "0.1.0", "reported": {}})[0] == 200
    status, body = edge.call("POST", "/recorders", {"device_uid": f"mock-ai-{secrets.token_hex(3)}", "name": "Yard NVR",
                                                    "adapter_key": "mock", "host": "127.0.0.1", "port": 8554})
    assert status == 200, body
    status, body = edge.call("POST", f"/recorders/{body['id']}/channels", {"channels": [
        {"channel_key": "1", "name": camera_name, "codec": "h264", "width": 640, "height": 360, "fps": 10,
         "profile": "main"}]})
    assert status == 200, body
    camera_id = str(body["ids"][0])
    r = api.patch(f"{APP_ORIGIN}/api/v1/cameras/{camera_id}", data={"forwarding_enabled": True}, headers=H)
    assert r.status == 200, r.text()
    return {"site_id": site_id, "camera_id": camera_id, "camera_name": camera_name}


def put_ai(page: Page, camera_id: str, **body) -> dict:
    r = page.context.request.put(f"{APP_ORIGIN}/api/v1/cameras/{camera_id}/ai", data=body, headers=H)
    assert r.status == 200, r.text()
    return r.json()


def get_ai(page: Page, camera_id: str) -> dict:
    r = page.context.request.get(f"{APP_ORIGIN}/api/v1/cameras/{camera_id}/ai")
    assert r.status == 200, r.text()
    return r.json()


def event_tenant(browser: Browser, edge, internal: InternalClient, label: str) -> tuple[Page, dict]:
    """A new tenant (registered in the browser) with one forwarding camera, intrusion detection on (set through the
    API) and one event posted by the AI worker. Returns the owner's signed-in page and the ids."""
    page = new_page(browser, viewport=VIEWPORT)
    address = f"{label.lower()}-{secrets.token_hex(4)}@example.com"
    register(page, f"{label} Co {secrets.token_hex(2)}", address, f"{label} Owner")
    cam = add_forwarding_camera(page, edge, "Side door")
    put_ai(page, cam["camera_id"], enabled=True, module_key="restricted_zone_intrusion", confidence=0.5,
           min_duration_ms=1000, cooldown_s=60, zone=[[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]])
    item = wait_for_assignment(internal, cam["camera_id"])
    status, out = post_event(internal, item["lease"], f"e2e-{secrets.token_hex(8)}")
    assert status == 201 and out["duplicate"] is False, (status, out)
    return page, {**cam, "address": address, "event_id": str(out["event_id"])}


# ------------------------------------------------------------------------------------------------ page helpers


def notification_bell(page: Page) -> Locator:
    return page.locator("header").get_by_role("button", name=re.compile(r"^Notifications"))


def card(page: Page, title: str) -> Locator:
    """The Card (a <section> with an h2 title) whose title is exactly `title`."""
    return page.get_by_role("heading", name=title, exact=True).locator("xpath=ancestor::section[1]")


def status_badge(page: Page, text: str) -> Locator:
    """The event's status badge with exactly this text; the details list has "Acknowledged" and "Resolved" labels
    (<dt>) with the same words, which are left out."""
    return page.locator("main").get_by_text(text, exact=True).and_(page.locator(":not(dt)"))


def zone_handles(page: Page) -> Locator:
    return page.locator('main [aria-label^="Point "]')


def assert_markup_inert(page: Page) -> None:
    """MARKUP_CAMERA shows as text on this page: no element was made from it and its handler never ran."""
    expect(page.get_by_test_id("injected-markup")).to_have_count(0)
    expect(page.locator('img[src="x"]')).to_have_count(0)
    assert page.evaluate("() => window.__xss === undefined"), "markup in a camera name ran as HTML"


def event_row(page: Page, event_id: str) -> Locator:
    """The visible table row that links to the event (the small-screen cards are hidden at desktop width)."""
    return page.get_by_role("row").filter(has=page.locator(f'a[href="/events/{event_id}"]'))


def chosen(select: Locator) -> Locator:
    """The selected <option> of a <select> (auto-waiting assertions can then follow it)."""
    return select.locator("option:checked")


# ------------------------------------------------------------------------------------------------ tests


def test_ai_zone_event_alert_and_lifecycle(stack, browser, edge, internal_api):
    page = new_page(browser, viewport=VIEWPORT)
    address = f"events-{secrets.token_hex(4)}@example.com"
    register(page, f"Events Co {secrets.token_hex(2)}", address, "Esha Events")
    cam = add_forwarding_camera(page, edge, MARKUP_CAMERA)
    camera_id, camera_name = cam["camera_id"], cam["camera_name"]
    api = page.context.request
    main = page.locator("main")
    bell = notification_bell(page)
    try:
        # 1. navigation: "Events" right after "Cameras"; the dashboard counts open events; nothing unread yet
        page.goto("/dashboard")  # reloaded: the site and camera were added through the API after registration
        nav = page.get_by_role("navigation", name="Main")
        expect(nav.get_by_role("link", name="Events", exact=True)).to_have_attribute("href", "/events")
        labels = [t.strip() for t in nav.get_by_role("link").all_inner_texts()]
        assert "Events" in labels and labels.index("Events") == labels.index("Cameras") + 1, labels
        open_stat = page.get_by_role("link", name=re.compile(r"Open events"))
        expect(open_stat).to_have_attribute("href", "/events?status=open")
        expect(open_stat).to_contain_text(re.compile(r"(^|\D)0(\D|$)"))
        expect(bell).to_have_attribute("aria-label", "Notifications")

        # 2. the camera page: AI is off, and the card leads to the configuration page
        page.goto(f"/cameras/{camera_id}")
        expect(page.get_by_role("heading", name=camera_name, level=1)).to_be_visible()
        expect(page.get_by_role("heading", level=1)).to_have_text(camera_name)  # the markup, literally
        assert_markup_inert(page)
        ai_card = card(page, "AI detection")
        expect(ai_card.get_by_text("Off", exact=True)).to_be_visible()
        expect(card(page, "Recent events")).to_be_visible()
        ai_card.get_by_role("link", name="Configure AI").click()
        expect(page).to_have_url(re.compile(rf"/cameras/{camera_id}/ai$"))
        expect(page.get_by_role("heading", name="AI detection", level=1)).to_be_visible()
        expect(main.locator(f'a[href="/cameras/{camera_id}"]').first).to_be_visible()  # back to the camera

        # 3. the form shows the stored defaults; AI on, intrusion kept, other settings changed
        switch = page.get_by_role("switch", name="AI detection")
        expect(switch).to_have_attribute("aria-checked", "false")
        detection = page.get_by_label("Detection", exact=True)
        expect(detection).to_have_value("restricted_zone_intrusion")
        options = detection.locator("option").evaluate_all("els => els.map(e => [e.value, e.textContent.trim()])")
        assert ["restricted_zone_intrusion", "Restricted zone intrusion"] in options, options
        assert ["person_detection", "Person detection"] in options, options
        expect(page.get_by_label("Confidence (%)", exact=True).first).to_have_value("50")
        duration = page.get_by_label("Minimum duration (seconds)", exact=True)
        cooldown = page.get_by_label("Cooldown (seconds)", exact=True)
        expect(duration).to_have_value("1")
        expect(cooldown).to_have_value("60")
        switch.click()
        expect(switch).to_have_attribute("aria-checked", "true")
        duration.fill("2")
        cooldown.fill("30")

        # 4. the zone: four clicks on the canvas, with undo and remove on the way
        canvas = page.get_by_test_id("zone-canvas")
        expect(canvas).to_have_attribute("aria-label", "Zone editor")
        canvas.scroll_into_view_if_needed()
        box = canvas.bounding_box()
        assert box and box["width"] > 200, box
        assert abs(box["width"] / box["height"] - 640 / 360) < 0.03, box  # the camera's aspect ratio
        handles = zone_handles(page)
        expect(handles).to_have_count(0)
        clicks = [(0.2, 0.2), (0.8, 0.2), (0.8, 0.8), (0.2, 0.8)]

        def click_at(fx: float, fy: float) -> None:
            canvas.click(position={"x": box["width"] * fx, "y": box["height"] * fy})

        for n, (fx, fy) in enumerate(clicks, 1):
            click_at(fx, fy)
            expect(handles).to_have_count(n)
            expect(page.locator(f'main [aria-label="Point {n}"]')).to_have_count(1)
        page.get_by_role("button", name="Undo last point").click()
        expect(handles).to_have_count(3)
        click_at(*clicks[3])
        expect(handles).to_have_count(4)
        remove = page.get_by_role("button", name=re.compile(r"^Remove"))
        expect(remove).to_have_count(4)  # one per point in the coordinates table
        remove.nth(3).click()
        expect(handles).to_have_count(3)
        click_at(*clicks[3])
        expect(handles).to_have_count(4)
        shot(page, "20-ai-zone-drawn")

        # 5. save: one PUT, the confirmation, and the stored configuration matches the clicks
        with page.expect_response(lambda r: r.request.method == "PUT"
                                  and r.url.endswith(f"/api/v1/cameras/{camera_id}/ai")) as put:
            page.get_by_role("button", name="Save", exact=True).click()
        assert put.value.status == 200, put.value.text()
        expect(main).to_contain_text(re.compile(r"Saved\.\s*Configuration version 1\b"))
        cfg = get_ai(page, camera_id)
        assert cfg["enabled"] is True and cfg["module_key"] == "restricted_zone_intrusion", cfg
        assert cfg["config_version"] == 1 and cfg["confidence"] == 0.5, cfg
        assert cfg["min_duration_ms"] == 2000 and cfg["cooldown_s"] == 30, cfg
        zone = cfg["zone"]
        assert isinstance(zone, list) and len(zone) == 4, zone
        for (fx, fy), (x, y) in zip(clicks, zone):
            assert abs(x - fx) <= 0.02 and abs(y - fy) <= 0.02, (clicks, zone)
            assert round(x, 5) == x and round(y, 5) == y, zone

        # 6. the AI worker gets the assignment and reports an intrusion; the same source_key again is a duplicate
        # (the bell's first load is awaited, so the unread count below can only come from its 15 s poll)
        with page.expect_response(lambda r: r.request.method == "GET" and "/api/v1/notifications" in r.url) as first:
            page.goto("/dashboard")
        assert first.value.status == 200 and first.value.json()["unread"] == 0, first.value.text()
        expect(bell).to_have_attribute("aria-label", "Notifications")
        item = wait_for_assignment(internal_api, camera_id)
        assert item["module_key"] == "restricted_zone_intrusion" and item["config_version"] == 1, \
            (item["module_key"], item["config_version"])
        assert len(item["zone"]) == 4, item["zone"]
        source_key = f"e2e-{secrets.token_hex(8)}"
        status, out = post_event(internal_api, item["lease"], source_key)
        assert status == 201 and out["duplicate"] is False, (status, out)
        event_id = str(out["event_id"])
        status, again = post_event(internal_api, item["lease"], source_key)
        assert status == 201 and again["duplicate"] is True and str(again["event_id"]) == event_id, (status, again)

        # 7. the bell picks it up within one poll (15 s), without a reload
        expect(bell).to_have_attribute("aria-label", "Notifications, 1 unread", timeout=20000)
        expect(bell).to_contain_text("1")
        page.reload()
        expect(open_stat).to_contain_text(re.compile(r"(^|\D)1(\D|$)"))
        expect(bell).to_have_attribute("aria-label", "Notifications, 1 unread")

        # 8. the panel: Escape and an outside click close it; the item leads to the event
        panel = page.get_by_role("dialog", name="Notifications")
        bell.click()
        expect(panel).to_be_visible()
        expect(panel.get_by_role("heading", name="Notifications")).to_be_visible()
        expect(panel.get_by_role("button", name="Mark all as read")).to_be_enabled()
        expect(panel.get_by_role("link", name="View all notifications")).to_have_attribute("href", "/notifications")
        # a plain (substring) name: the markup's "/" cannot go into a regex selector
        entry = panel.get_by_role("link", name=f"Intrusion detected on {camera_name}")
        expect(entry).to_have_count(1)
        expect(entry).to_have_attribute("href", f"/events/{event_id}")
        expect(entry).to_contain_text(f"Intrusion detected on {camera_name}")
        assert_markup_inert(page)
        shot(page, "21-notification-panel")
        page.keyboard.press("Escape")
        expect(panel).to_be_hidden()
        bell.click()
        expect(panel).to_be_visible()
        main_box = main.bounding_box()
        page.mouse.click(main_box["x"] + 8, main_box["y"] + 8)
        expect(panel).to_be_hidden()
        bell.click()
        expect(panel).to_be_visible()
        entry.click()
        expect(page).to_have_url(re.compile(rf"/events/{event_id}$"))

        # 9. the event page: title, status, snapshot (same origin, decoded), details; the camera name's markup stays
        #    text, and event.details is not shown at all
        expect(main.get_by_role("heading", name="Intrusion detected", level=1)).to_be_visible()
        expect(main.locator('a[href="/events"]').first).to_be_visible()  # back to Events
        expect(status_badge(page, "Open")).to_be_visible()
        img = main.locator('img[alt="Event snapshot"]')
        expect(img).to_have_attribute("src", f"/api/v1/events/{event_id}/snapshot")
        page.wait_for_function("img => img.complete && img.naturalWidth > 0", arg=img.element_handle(), timeout=15000)
        assert img.evaluate("i => [i.naturalWidth, i.naturalHeight]") == list(SNAPSHOT_SIZE)
        expect(main.get_by_text("The snapshot could not be loaded.")).to_have_count(0)
        for label in ("Camera", "Time", "Severity", "Confidence", "Model", "Configuration", "Acknowledged", "Resolved"):
            expect(main.get_by_text(label, exact=True).first).to_be_visible()
        camera_link = main.locator(f'a[href="/cameras/{camera_id}"]').first
        expect(camera_link).to_contain_text(camera_name)
        expect(main.get_by_text(re.compile(r"^87\s?%$")).first).to_be_visible()
        expect(main.get_by_text("High", exact=True).first).to_be_visible()
        expect(main.get_by_text(MODEL_SHA[:12]).first).to_be_visible()
        expect(main.get_by_text(re.compile(r"^version 1$", re.I)).first).to_be_visible()
        expect(main).to_contain_text(camera_name)
        assert_markup_inert(page)
        expect(main.get_by_text("details label")).to_have_count(0)
        shot(page, "22-event-open")

        # 10. acknowledge, then resolve: the badge and buttons follow without a page reload
        page.evaluate("() => { window.__aivSamePage = true; }")
        acknowledge = main.get_by_role("button", name="Acknowledge", exact=True)
        resolve = main.get_by_role("button", name="Resolve", exact=True)
        expect(resolve).to_be_visible()
        acknowledge.click()
        expect(status_badge(page, "Acknowledged")).to_be_visible()
        expect(acknowledge).to_have_count(0)
        expect(resolve).to_be_visible()
        resolve.click()
        expect(status_badge(page, "Resolved")).to_be_visible()
        expect(acknowledge).to_have_count(0)
        expect(resolve).to_have_count(0)
        assert page.evaluate("() => window.__aivSamePage === true"), "the page reloaded"
        shot(page, "23-event-resolved")
        r = api.get(f"{APP_ORIGIN}/api/v1/events/{event_id}")
        assert r.status == 200, r.text()
        ev = r.json()
        assert ev["status"] == "resolved" and ev["acknowledged_at"] and ev["resolved_at"], ev
        assert ev["has_snapshot"] is True and ev["peak_confidence"] == 0.87 and ev["config_version"] == 1, ev
        r = api.post(f"{APP_ORIGIN}/api/v1/events/{event_id}/acknowledge", headers=H)
        assert r.status == 409 and r.json()["code"] == "conflict", r.text()  # a resolved event does not change

        # 11. opening the notification marked it read: the bell is clear, the API agrees, and there is one only
        expect(bell).to_have_attribute("aria-label", "Notifications", timeout=20000)
        r = api.get(f"{APP_ORIGIN}/api/v1/notifications")
        assert r.status == 200, r.text()
        notes = r.json()
        assert notes["unread"] == 0 and len(notes["items"]) == 1 and notes["items"][0]["read"] is True, notes
        assert str(notes["items"][0]["event_id"]) == event_id, notes

        # 12. the notifications page lists it with the same link
        page.goto("/notifications")
        expect(page.get_by_role("heading", name="Notifications", level=1)).to_be_visible()
        expect(main.get_by_role("link", name=f"Intrusion detected on {camera_name}")
               ).to_have_attribute("href", f"/events/{event_id}")
        expect(main.get_by_role("button", name="Mark all as read")).to_be_visible()
        assert_markup_inert(page)

        # 13. the events list and its filters (the selects write the URL query)
        page.goto("/events")
        expect(page.get_by_role("heading", name="Events", level=1)).to_be_visible()
        for column in ("Time", "Camera", "Event", "Severity", "Status", "Confidence"):
            expect(page.get_by_role("columnheader", name=column, exact=True)).to_be_visible()
        row = event_row(page, event_id)
        expect(row).to_have_count(1)
        for text in ("Intrusion detected", camera_name, "High", "Resolved", re.compile(r"87\s?%")):
            expect(row).to_contain_text(text)
        assert_markup_inert(page)
        shot(page, "24-events-list")
        status_select = page.get_by_label("Status", exact=True)
        camera_select = page.get_by_label("Camera", exact=True)
        statuses = status_select.locator("option").evaluate_all("els => els.map(e => e.textContent.trim())")
        assert statuses == ["All", "Open", "Acknowledged", "Resolved"], statuses
        expect(camera_select.locator("option")).to_have_count(2)
        cameras = camera_select.locator("option").evaluate_all("els => els.map(e => e.textContent.trim())")
        assert cameras == ["All cameras", camera_name], cameras  # the option's text is the markup, literally

        def events_call(fragment: str):
            return lambda r: r.request.method == "GET" and "/api/v1/events?" in r.url and fragment in r.url

        with page.expect_response(events_call("status=open")):
            status_select.select_option(label="Open")
        expect(page).to_have_url(re.compile(r"[?&]status=open(&|$)"))
        expect(row).to_have_count(0)
        with page.expect_response(events_call("status=resolved")):
            status_select.select_option(label="Resolved")
        expect(page).to_have_url(re.compile(r"[?&]status=resolved(&|$)"))
        expect(row).to_have_count(1)
        # deep links
        page.goto(f"/events?camera={camera_id}")
        expect(chosen(camera_select)).to_contain_text(camera_name)
        expect(chosen(status_select)).to_have_text("All")
        expect(row).to_have_count(1)
        with page.expect_response(events_call("status=open")):
            page.goto(f"/events?status=open&camera={camera_id}")
        expect(chosen(status_select)).to_have_text("Open")
        expect(chosen(camera_select)).to_contain_text(camera_name)
        expect(row).to_have_count(0)

        # 14. the camera page: AI on, and the event in "Recent events"
        page.goto(f"/cameras/{camera_id}")
        expect(page.get_by_role("heading", name=camera_name, level=1)).to_be_visible()
        ai_card = card(page, "AI detection")
        expect(ai_card.get_by_text("On", exact=True)).to_be_visible()
        expect(ai_card).to_contain_text("Restricted zone intrusion")
        expect(ai_card.get_by_role("link", name="Configure AI")).to_have_attribute("href", f"/cameras/{camera_id}/ai")
        recent = card(page, "Recent events")
        expect(recent.locator(f'a[href="/events/{event_id}"]')).to_have_count(1)
        expect(recent.get_by_role("link", name="View all events")).to_have_attribute("href", f"/events?camera={camera_id}")
        assert_markup_inert(page)
        shot(page, "25-camera-ai-and-events")

        # 15. still exactly one event for this camera (the duplicate created nothing)
        r = api.get(f"{APP_ORIGIN}/api/v1/events?camera_id={camera_id}")
        assert r.status == 200, r.text()
        assert [str(e["id"]) for e in r.json()["items"]] == [event_id], r.json()
    finally:
        page.context.close()


def test_events_are_tenant_isolated_and_role_gated(stack, browser, edge, internal_api, admin_sql):
    owner, first = event_tenant(browser, edge, internal_api, "Iso")
    event_id, camera_id = first["event_id"], first["camera_id"]
    try:
        r = owner.context.request.get(f"{APP_ORIGIN}/api/v1/events/{event_id}")
        assert r.status == 200, r.text()
        tenant_id = session_json(owner)["tenant"]["id"]
    finally:
        owner.context.close()

    # a second tenant: the first tenant's event answers exactly like a missing one, and nothing reaches its bell
    other = new_page(browser, viewport=VIEWPORT)
    try:
        register(other, f"Other Events Co {secrets.token_hex(2)}", f"other-ev-{secrets.token_hex(4)}@example.com",
                 "Omar Other")
        other.goto(f"/events/{event_id}")
        expect(other.get_by_text("Event not found").first).to_be_visible()
        other.goto(f"/events/{uuid.uuid4()}")
        expect(other.get_by_text("Event not found").first).to_be_visible()
        request = other.context.request
        assert request.get(f"{APP_ORIGIN}/api/v1/events/{event_id}").status == 404
        assert request.get(f"{APP_ORIGIN}/api/v1/events/{event_id}/snapshot").status == 404
        assert request.post(f"{APP_ORIGIN}/api/v1/events/{event_id}/acknowledge", headers=H).status == 404
        with other.expect_response(lambda r: r.request.method == "GET" and "/api/v1/notifications" in r.url) as notes:
            other.goto("/events")
        assert notes.value.status == 200 and notes.value.json()["unread"] == 0, notes.value.text()
        expect(other.get_by_text("No events yet").first).to_be_visible()
        expect(notification_bell(other)).to_have_attribute("aria-label", "Notifications")
        other.goto("/notifications")
        expect(other.get_by_text("No notifications yet").first).to_be_visible()
        shot(other, "26-events-other-tenant")
    finally:
        other.context.close()

    # the first tenant's owner becomes a viewer: the event without evidence, without acknowledge/resolve, no AI card
    admin_sql("UPDATE identity.memberships SET role_key = 'viewer' WHERE tenant_id = $1", tenant_id)
    viewer = new_page(browser, viewport=VIEWPORT)
    try:
        viewer.goto(f"/events/{event_id}")
        expect(viewer).to_have_url(re.compile(r"/login\?next="))
        sign_in(viewer, first["address"])
        expect(viewer).to_have_url(re.compile(rf"/events/{event_id}$"))
        perms = session_json(viewer).get("permissions") or []
        assert "event.read" in perms and "evidence.read" not in perms and "event.ack" not in perms, perms
        main = viewer.locator("main")
        expect(main.get_by_role("heading", name="Intrusion detected", level=1)).to_be_visible()
        expect(status_badge(viewer, "Open")).to_be_visible()
        expect(main.get_by_text("No evidence access").first).to_be_visible()
        expect(main.locator('img[alt="Event snapshot"]')).to_have_count(0)
        expect(main.get_by_role("button", name="Acknowledge")).to_have_count(0)
        expect(main.get_by_role("button", name="Resolve")).to_have_count(0)
        shot(viewer, "27-event-viewer")
        request = viewer.context.request
        r = request.get(f"{APP_ORIGIN}/api/v1/events/{event_id}/snapshot")
        assert r.status == 403, r.status
        r = request.post(f"{APP_ORIGIN}/api/v1/events/{event_id}/acknowledge", headers=H)
        assert r.status == 403, r.text()
        r = request.get(f"{APP_ORIGIN}/api/v1/cameras/{camera_id}/ai")
        assert r.status == 403, r.text()

        viewer.goto(f"/cameras/{camera_id}")
        expect(viewer.get_by_role("heading", name=first["camera_name"], level=1)).to_be_visible()
        recent = card(viewer, "Recent events")
        expect(recent.locator(f'a[href="/events/{event_id}"]')).to_have_count(1)
        expect(viewer.get_by_role("heading", name="AI detection")).to_have_count(0)
        expect(viewer.get_by_role("link", name="Configure AI")).to_have_count(0)

        # the viewer still has notifications: one unread, cleared with "Mark all as read"
        bell = notification_bell(viewer)
        expect(bell).to_have_attribute("aria-label", "Notifications, 1 unread", timeout=20000)
        bell.click()
        panel = viewer.get_by_role("dialog", name="Notifications")
        expect(panel).to_be_visible()
        panel.get_by_role("button", name="Mark all as read").click()
        expect(bell).to_have_attribute("aria-label", "Notifications", timeout=20000)
        if not panel.is_visible():  # the contract does not say whether the panel stays open
            bell.click()
        expect(panel.get_by_role("button", name="Mark all as read")).to_be_disabled()
        r = request.get(f"{APP_ORIGIN}/api/v1/notifications")
        assert r.status == 200 and r.json()["unread"] == 0, r.text()
    finally:
        viewer.context.close()


def test_turning_ai_off_in_the_ui_ends_the_assignment(stack, browser, edge, internal_api):
    page = new_page(browser, viewport=VIEWPORT)
    register(page, f"Off Co {secrets.token_hex(2)}", f"off-{secrets.token_hex(4)}@example.com", "Otto Off")
    cam = add_forwarding_camera(page, edge, "Loading bay")
    camera_id = cam["camera_id"]
    zone = [[0.1, 0.1], [0.6, 0.1], [0.6, 0.7], [0.1, 0.7]]
    saved = put_ai(page, camera_id, enabled=True, module_key="restricted_zone_intrusion", confidence=0.6,
                   min_duration_ms=500, cooldown_s=30, zone=zone)
    assert saved["config_version"] == 1, saved
    main = page.locator("main")
    try:
        # 1. the page loads the stored configuration, zone included
        page.goto(f"/cameras/{camera_id}/ai")
        switch = page.get_by_role("switch", name="AI detection")
        expect(switch).to_have_attribute("aria-checked", "true")
        expect(page.get_by_label("Detection", exact=True)).to_have_value("restricted_zone_intrusion")
        expect(page.get_by_label("Confidence (%)", exact=True).first).to_have_value("60")
        expect(page.get_by_label("Minimum duration (seconds)", exact=True)).to_have_value("0.5")
        expect(page.get_by_label("Cooldown (seconds)", exact=True)).to_have_value("30")
        handles = zone_handles(page)
        expect(handles).to_have_count(4)

        # 2. the worker's lease works while the assignment stands
        item = wait_for_assignment(internal_api, camera_id)
        old_lease = item["lease"]
        status, out = post_event(internal_api, old_lease, f"e2e-{secrets.token_hex(8)}", snapshot=False)
        assert status == 201 and out["duplicate"] is False, (status, out)

        # 3. move points: drag point 3 with the pointer, nudge point 1 left with the arrow keys
        canvas = page.get_by_test_id("zone-canvas")
        canvas.evaluate("el => el.scrollIntoView({block: 'center'})")  # the whole frame in view for raw mouse input
        box = canvas.bounding_box()
        assert box and box["y"] >= 0 and box["y"] + box["height"] <= VIEWPORT["height"], box
        page.mouse.move(box["x"] + box["width"] * 0.6, box["y"] + box["height"] * 0.7)
        page.mouse.down()
        page.mouse.move(box["x"] + box["width"] * 0.7, box["y"] + box["height"] * 0.8, steps=10)
        page.mouse.up()
        expect(handles).to_have_count(4)  # a drag never adds a point
        page.locator('main [aria-label="Point 1"]').focus()
        for _ in range(3):
            page.keyboard.press("ArrowLeft")
        expect(handles).to_have_count(4)

        # 4. AI off, saved
        switch.click()
        expect(switch).to_have_attribute("aria-checked", "false")
        with page.expect_response(lambda r: r.request.method == "PUT"
                                  and r.url.endswith(f"/api/v1/cameras/{camera_id}/ai")) as put:
            page.get_by_role("button", name="Save", exact=True).click()
        assert put.value.status == 200, put.value.text()
        expect(main).to_contain_text(re.compile(r"Saved\.\s*Configuration version 2\b"))
        cfg = get_ai(page, camera_id)
        assert cfg["enabled"] is False and cfg["config_version"] == 2, cfg
        stored = cfg["zone"]
        assert isinstance(stored, list) and len(stored) == 4, stored
        assert abs(stored[2][0] - 0.7) <= 0.02 and abs(stored[2][1] - 0.8) <= 0.02, stored  # dragged
        assert stored[0][0] < 0.1 - 1e-4 and abs(stored[0][1] - 0.1) < 1e-4, stored  # moved left only
        for i in (1, 3):  # untouched
            assert abs(stored[i][0] - zone[i][0]) < 1e-6 and abs(stored[i][1] - zone[i][1]) < 1e-6, stored

        # 5. the old lease is refused, and the camera left the work list
        status, out = post_event(internal_api, old_lease, f"e2e-{secrets.token_hex(8)}", snapshot=False)
        assert status == 409 and out["code"] == "assignment_changed", (status, out)
        assert camera_id not in assigned_camera_ids(internal_api)

        # 6. the camera page says Off
        page.goto(f"/cameras/{camera_id}")
        expect(card(page, "AI detection").get_by_text("Off", exact=True)).to_be_visible()

        # 7. client validation: intrusion detection that is on needs a zone (nothing is sent without one); person
        #    detection may cover the whole frame
        page.goto(f"/cameras/{camera_id}/ai")
        switch = page.get_by_role("switch", name="AI detection")
        expect(switch).to_have_attribute("aria-checked", "false")
        expect(handles).to_have_count(4)
        puts: list[str] = []
        page.on("request", lambda r: puts.append(r.url) if r.method == "PUT" else None)
        switch.click()
        expect(switch).to_have_attribute("aria-checked", "true")
        page.get_by_role("button", name="Clear zone").click()
        expect(handles).to_have_count(0)
        save = page.get_by_role("button", name="Save", exact=True)
        if save.is_enabled():
            save.click()
        page.wait_for_timeout(1000)
        assert puts == [], puts
        expect(main).not_to_contain_text(re.compile(r"Configuration version 3\b"))
        shot(page, "28-ai-zone-required")
        assert get_ai(page, camera_id)["config_version"] == 2
        page.get_by_label("Detection", exact=True).select_option("person_detection")
        expect(main.get_by_text("Detect in the whole frame").first).to_be_visible()
    finally:
        page.context.close()


def set_visibility(page: Page, state: str) -> None:
    """Makes the page believe its tab is hidden or visible (as when the user switches tabs) and tells it so."""
    page.evaluate("""s => {
        Object.defineProperty(document, 'visibilityState', {configurable: true, get: () => s});
        Object.defineProperty(document, 'hidden', {configurable: true, get: () => s === 'hidden'});
        document.dispatchEvent(new Event('visibilitychange'));
    }""", state)


def test_events_list_stays_complete_and_current(stack, browser, edge, internal_api):
    """More than a page of events arrives while the tab is hidden: the list then shows the newest page and "Load more"
    reaches every event, none lost in between. With the Open filter, rows loaded with "Load more" leave the list when
    someone else acknowledges them. Equal occurred_at across a page boundary is neither skipped nor repeated."""
    page = new_page(browser, viewport=VIEWPORT)
    register(page, f"Feed Co {secrets.token_hex(2)}", f"feed-{secrets.token_hex(4)}@example.com", "Fay Feed")
    cam = add_forwarding_camera(page, edge, "Yard")
    camera_id = cam["camera_id"]
    put_ai(page, camera_id, enabled=True, module_key="person_detection", confidence=0.5, min_duration_ms=1000,
           cooldown_s=60, zone=None)
    lease = wait_for_assignment(internal_api, camera_id)["lease"]
    base = datetime.now(timezone.utc).replace(microsecond=250000) - timedelta(hours=5)
    api = page.context.request
    rows = page.locator('main [data-testid="event-row"]')
    load_more = page.get_by_role("button", name="Load more")

    def post_at(ts: datetime) -> str:
        status, body = internal_api.call("POST", "/internal/v1/ai/events", {
            "lease": lease, "occurred_at": ts.isoformat(), "peak_confidence": 0.7, "model_sha256": MODEL_SHA,
            "source_key": f"e2e-{secrets.token_hex(8)}", "details": {}})
        assert status == 201 and body["duplicate"] is False, (status, body.get("code") if isinstance(body, dict) else None)
        return str(body["event_id"])

    def api_ids(query: str = "") -> list[str]:
        r = api.get(f"{APP_ORIGIN}/api/v1/events?limit=200{query}")
        assert r.status == 200, r.text()
        return [str(e["id"]) for e in r.json()["items"]]

    def shown_ids() -> list[str]:
        return rows.evaluate_all("els => els.map(e => e.dataset.eventId)")

    try:
        # 1. ten events: the whole list, nothing more to load
        for i in range(10):
            post_at(base + timedelta(minutes=i))
        page.goto("/events")
        expect(rows).to_have_count(10)
        expect(load_more).to_have_count(0)

        # 2. the tab is hidden while 60 newer events arrive, in threes with the same occurred_at (the 50-row page
        #    boundary splits equal times); then the user comes back
        set_visibility(page, "hidden")
        for i in range(60):
            post_at(base + timedelta(hours=1, seconds=i // 3))
        set_visibility(page, "visible")

        # 3. within one poll the list shows the newest 50 and offers "Load more", which reaches every event once
        expect(rows).to_have_count(50, timeout=20000)
        expect(load_more).to_be_visible()
        everything = api_ids()
        assert len(everything) == 70, len(everything)
        assert shown_ids() == everything[:50]
        load_more.click()
        expect(rows).to_have_count(70)
        assert shown_ids() == everything  # in order, none missing, none twice
        expect(load_more).to_have_count(0)
        shot(page, "30-events-after-hidden-tab")

        # 4. the Open queue with a page loaded by "Load more"; someone else acknowledges a row on each page, and a new
        #    event arrives
        page.goto("/events?status=open")
        expect(rows).to_have_count(50)
        load_more.click()
        expect(rows).to_have_count(70)
        shown = shown_ids()
        gone = [shown[2], shown[-1]]
        for event_id in gone:
            r = api.post(f"{APP_ORIGIN}/api/v1/events/{event_id}/acknowledge", headers=H)
            assert r.status == 200, r.text()
        newest = post_at(datetime.now(timezone.utc))

        # 5. the next refresh checks every row: both leave the Open list, the new event is on top, the rest stays
        expect(page.locator(f'main [data-event-id="{gone[1]}"]')).to_have_count(0, timeout=20000)
        expect(rows).to_have_count(69)
        expect(page.locator(f'main [data-event-id="{gone[0]}"]')).to_have_count(0)
        assert shown_ids() == api_ids("&status=open")
        assert shown_ids()[0] == newest
    finally:
        page.context.close()


def test_zone_editor_touch_keyboard_and_exact_values(stack, browser, edge):
    """A finger drags a zone point on a phone (the page does not scroll instead); the focused point has a ring that
    shows on any background, Enter and the arrow keys announce its position, which is also its description; typed values
    place points exactly; edges that cross are refused by the form and the API; "Add point" alone makes a valid zone;
    person detection offers an optional zone, saved with its points (PUT, GET /ai and the camera page agree) and saved as
    null once cleared."""
    page = new_page(browser, viewport=VIEWPORT)
    register(page, f"Zone Co {secrets.token_hex(2)}", f"zone-{secrets.token_hex(4)}@example.com", "Zed Zone")
    cam = add_forwarding_camera(page, edge, "North fence")
    camera_id = cam["camera_id"]
    zone = [[0.1, 0.1], [0.6, 0.1], [0.6, 0.7], [0.1, 0.7]]
    put_ai(page, camera_id, enabled=True, module_key="restricted_zone_intrusion", confidence=0.6, min_duration_ms=500,
           cooldown_s=30, zone=zone)
    main = page.locator("main")
    phone = None

    def save_ok(version: int) -> None:
        with page.expect_response(lambda r: r.request.method == "PUT"
                                  and r.url.endswith(f"/api/v1/cameras/{camera_id}/ai")) as put:
            page.get_by_role("button", name="Save", exact=True).click()
        assert put.value.status == 200, put.value.text()
        expect(main).to_contain_text(re.compile(rf"Saved\.\s*Configuration version {version}\b"))

    def stored_zone_is(expected: list[list[float]]) -> None:
        stored = get_ai(page, camera_id)["zone"]
        assert stored is not None and len(stored) == len(expected), stored
        for (x, y), (ex, ey) in zip(stored, expected):
            assert abs(x - ex) < 1e-6 and abs(y - ey) < 1e-6, (stored, expected)

    try:
        # 1. a finger drags point 3 on a phone-sized touch screen (CDP touch events, as a real finger produces)
        phone = new_page(browser, storage_state=page.context.storage_state(), viewport={"width": 390, "height": 844},
                         has_touch=True, is_mobile=True, device_scale_factor=2)
        phone.goto(f"/cameras/{camera_id}/ai")
        expect(zone_handles(phone)).to_have_count(4)
        canvas = phone.get_by_test_id("zone-canvas")
        canvas.evaluate("el => el.scrollIntoView({block: 'center'})")
        phone.wait_for_timeout(300)
        box = canvas.bounding_box()
        hit = phone.locator('main [aria-label="Point 3"] circle').first.bounding_box()
        x, y = hit["x"] + hit["width"] / 2, hit["y"] + hit["height"] / 2
        scroll_before = phone.evaluate("() => window.scrollY")
        cdp = phone.context.new_cdp_session(phone)
        cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": x, "y": y}]})
        for i in range(1, 16):
            cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": [{"x": x + 2 * i, "y": y - 4 * i}]})
        cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
        phone.wait_for_timeout(500)
        want = (0.6 + 30 / box["width"], 0.7 - 60 / box["height"])
        got = (float(phone.get_by_label("x % of point 3").input_value()) / 100,
               float(phone.get_by_label("y % of point 3").input_value()) / 100)
        assert abs(got[0] - want[0]) < 0.02 and abs(got[1] - want[1]) < 0.02, (got, want)
        assert phone.evaluate("() => window.scrollY") == scroll_before, "the page scrolled instead of dragging"
        expect(zone_handles(phone)).to_have_count(4)  # a drag never adds a point
        shot(phone, "29-ai-zone-touch")
        phone.context.close()
        phone = None

        # 2. the keyboard: a two-tone focus ring, Enter tells where the point is, arrow moves are announced, and the
        #    position is the point's description
        page.goto(f"/cameras/{camera_id}/ai")
        expect(zone_handles(page)).to_have_count(4)
        p1 = page.locator('main [aria-label="Point 1"]')
        p1.focus()
        ring = page.get_by_test_id("zone-point-focus").locator("circle")
        expect(ring).to_have_count(2)
        assert ring.evaluate_all("els => els.map(e => e.getAttribute('stroke'))") == ["#ffffff", "#1c1917"]
        announcement = page.get_by_test_id("zone-announcement")
        page.keyboard.press("Enter")
        expect(announcement).to_have_text("Point 1 at x 10.0 %, y 10.0 %.")
        page.keyboard.press("ArrowRight")
        expect(announcement).to_have_text("Point 1 at x 11.0 %, y 10.0 %.")
        expect(p1).to_have_accessible_description("x 11.0 %, y 10.0 %")
        expect(page.get_by_label("x % of point 1")).to_have_value("11.0")

        # 3. typed values move a point exactly, without dragging
        page.get_by_label("x % of point 2").fill("70")
        page.get_by_label("y % of point 2").fill("15.5")
        page.keyboard.press("Tab")
        expect(page.get_by_label("x % of point 2")).to_have_value("70.0")
        expect(page.get_by_label("y % of point 2")).to_have_value("15.5")

        # 4. corners in "Z" order (edges that cross) are refused with a clear message, by the form and by the API
        puts: list[str] = []
        page.on("request", lambda r: puts.append(r.url) if r.method == "PUT" else None)
        page.get_by_label("x % of point 3").fill("10")
        page.get_by_label("x % of point 4").fill("60")
        page.get_by_role("button", name="Save", exact=True).click()
        expect(page.get_by_test_id("zone-error")).to_have_text(
            "The zone's edges cross. Place the points in order around the area.")
        page.wait_for_timeout(500)
        assert puts == [], puts
        r = page.context.request.put(f"{APP_ORIGIN}/api/v1/cameras/{camera_id}/ai", headers=H, data={
            "enabled": True, "module_key": "restricted_zone_intrusion",
            "zone": [[0.1, 0.1], [0.9, 0.1], [0.1, 0.9], [0.9, 0.9]]})
        assert r.status == 422 and r.json()["errors"][0]["field"] == "zone", r.text()
        assert "cross" in r.json()["errors"][0]["message"], r.text()
        page.get_by_label("x % of point 3").fill("60")
        page.get_by_label("x % of point 4").fill("10")
        save_ok(2)
        stored_zone_is([[0.11, 0.1], [0.7, 0.155], [0.6, 0.7], [0.1, 0.7]])

        # 5. "Add point" alone: three presses make a valid zone, each new point taking the focus for the arrow keys
        page.get_by_role("button", name="Clear zone").click()
        expect(zone_handles(page)).to_have_count(0)
        add = page.get_by_role("button", name="Add point")
        for n in (1, 2, 3):
            add.click()
            expect(page.locator(f'main [aria-label="Point {n}"]')).to_be_focused()
        expect(announcement).to_contain_text("Point 3 added at")
        save_ok(3)
        stored_zone_is([[0.5, 0.3], [0.7, 0.7], [0.3, 0.7]])

        # 6. person detection honours an optional zone (the AI worker counts only people standing inside it): the zone
        #    drawn stays offered and editable, one more point is added, and the PUT, the stored configuration and the
        #    camera page all carry the four points
        def put_sent() -> dict:
            with page.expect_request(lambda r: r.method == "PUT"
                                     and r.url.endswith(f"/api/v1/cameras/{camera_id}/ai")) as req:
                page.get_by_role("button", name="Save", exact=True).click()
            return req.value.post_data_json

        page.get_by_label("Detection", exact=True).select_option("person_detection")
        expect(zone_handles(page)).to_have_count(3)
        expect(main.get_by_text("Detect in the whole frame")).to_have_count(0)
        add.click()  # halfway along the longest edge, point 1 to point 2
        expect(zone_handles(page)).to_have_count(4)
        person_zone = [[0.5, 0.3], [0.6, 0.5], [0.7, 0.7], [0.3, 0.7]]
        sent = put_sent()
        assert sent["module_key"] == "person_detection" and len(sent["zone"] or []) == 4, sent
        for (x, y), (ex, ey) in zip(sent["zone"], person_zone):
            assert abs(x - ex) < 1e-6 and abs(y - ey) < 1e-6, sent
        expect(main).to_contain_text(re.compile(r"Saved\.\s*Configuration version 4\b"))
        cfg = get_ai(page, camera_id)
        assert cfg["module_key"] == "person_detection" and cfg["enabled"] is True and cfg["config_version"] == 4, cfg
        stored_zone_is(person_zone)
        page.goto(f"/cameras/{camera_id}")
        ai_card = card(page, "AI detection")
        expect(ai_card).to_contain_text("Person detection")
        expect(ai_card).to_contain_text("4 points")

        # 7. the stored zone comes back with person detection; clearing it saves zone null (the whole frame again)
        page.goto(f"/cameras/{camera_id}/ai")
        expect(page.get_by_label("Detection", exact=True)).to_have_value("person_detection")
        expect(zone_handles(page)).to_have_count(4)
        page.get_by_role("button", name="Clear zone").click()
        expect(zone_handles(page)).to_have_count(0)
        expect(main.get_by_text("Detect in the whole frame").first).to_be_visible()
        sent = put_sent()
        assert sent["module_key"] == "person_detection" and sent["zone"] is None, sent
        expect(main).to_contain_text(re.compile(r"Saved\.\s*Configuration version 5\b"))
        cfg = get_ai(page, camera_id)
        assert cfg["module_key"] == "person_detection" and cfg["zone"] is None and cfg["config_version"] == 5, cfg
        page.goto(f"/cameras/{camera_id}")
        ai_card = card(page, "AI detection")
        expect(ai_card).to_contain_text("Person detection")
        expect(ai_card).not_to_contain_text("points")
        expect(ai_card).to_contain_text("Whole frame")
    finally:
        if phone is not None:
            phone.context.close()
        page.context.close()


def test_polls_never_overlap_and_end_after_a_timeout(stack, browser):
    """While the API does not answer, the header bell and the events list each keep one request open (a poll is
    skipped while the previous one runs), end it after 20 s with an error, and recover by themselves once the API
    answers again. The page's clock is Playwright's fake clock, so the 30 s pass in a moment."""
    page = new_page(browser, viewport=VIEWPORT)
    register(page, f"Poll Co {secrets.token_hex(2)}", f"poll-{secrets.token_hex(4)}@example.com", "Pia Poll")
    seen = {"notifications": 0, "events": 0}

    def hold(kind: str):
        def handler(route) -> None:
            seen[kind] += 1  # never answered: the request stays open until the page gives up on it
        return handler

    try:
        page.goto("about:blank")  # no page of the app (and none of its polls) runs while the routes are set up
        page.clock.install()
        page.route(lambda url: "/api/v1/notifications" in url, hold("notifications"))
        page.route(lambda url: "/api/v1/events?" in url, hold("events"))
        page.goto("/events")
        deadline = time.time() + 15
        while time.time() < deadline and min(seen.values()) < 1:
            page.wait_for_timeout(100)
        assert seen == {"notifications": 1, "events": 1}, seen
        # from here on the page's time moves only when the test moves it
        page.clock.pause_at((page.evaluate("() => Date.now()") + 100) / 1000)

        # one poll interval (15 s) later both requests are still open: no second request was started
        page.clock.run_for(16000)
        page.wait_for_timeout(500)
        assert seen == {"notifications": 1, "events": 1}, seen

        # at 20 s both end with a timeout, which the events list shows
        page.clock.run_for(5000)
        expect(page.get_by_text("The server took too long to answer.").first).to_be_visible()
        assert seen == {"notifications": 1, "events": 1}, seen

        # the poll at 30 s asks again; the API answers now, and the list loads without a reload
        page.unroute_all(behavior="ignoreErrors")
        with page.expect_response(lambda r: "/api/v1/notifications" in r.url and r.status == 200):
            page.clock.run_for(10000)
        expect(page.get_by_text("No events yet").first).to_be_visible()
        expect(notification_bell(page)).to_have_attribute("aria-label", "Notifications")
    finally:
        page.context.close()
