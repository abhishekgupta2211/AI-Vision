"""Customer web app end to end, in Microsoft Edge against the real API and database (see conftest.py).

Covers: signed-out redirect; hostile login next= values (dot segments, encodings, backslash, tab) that must never
leave the site, signed in and after the sign-in form; a failed sign-out that keeps the user informed; registration with
the mailed link; sites; the pairing flow with a simulated edge (urllib against /edge/v1) including a wrong confirmation
code; edge online status; recorder and camera inventory; forwarding toggle (checked against /edge/v1/desired); camera
rename and detail page with the live player; delete-site with step-up re-authentication and the site_not_empty answer;
edge rename and revoke (then refused at /oauth/token); sign out and the login next= redirect; pairing with a client
clock 20 minutes fast; a second tenant that cannot see the first tenant's objects (mobile viewport, modal drawer
focus); CSRF and cookie checks through the Next proxy. Every test fails when a page raised an uncaught error
(conftest.no_page_errors).
"""
from __future__ import annotations

import datetime
import hashlib
import json
import re
import secrets
import time

import pytest
from conftest import APP_ORIGIN
from playwright.sync_api import Page, Route, expect
from web_helpers import PASSPHRASE, edge_start, new_page, register, session_json, shot, sign_in

STATE: dict = {}


def test_signed_out_user_is_sent_to_login(stack, browser):
    page = new_page(browser)
    page.goto("/dashboard")
    expect(page).to_have_url(re.compile(r"/login\?next=%2Fdashboard$"))
    expect(page.get_by_role("heading", name="Sign in")).to_be_visible()
    page.context.close()


# next= values as they would appear in a link (the query string decodes them once): each one normalises to a
# protocol-relative URL (//evil.example/...) somewhere between the query and the router unless the app checks the
# normalised result. More values are checked without a browser in test_web_units.py.
HOSTILE_NEXT = [
    "//evil.example/x",
    "/..//evil.example/x",
    "/%2e%2e//evil.example/x",  # decodes to /..//evil.example/x
    "/%252e%252e//evil.example/x",  # decodes to /%2e%2e//evil.example/x, which the URL parser reads as dot segments
    "/.//evil.example/x",
    "/..%5C/evil.example/x",  # a backslash, which browsers read as a slash
    "/%09/evil.example/x",  # a tab, which the URL parser drops
]


@pytest.fixture(scope="module")
def redirect_account(browser):
    """A tenant of its own for the redirect and sign-out checks (login is rate limited per email address)."""
    page = new_page(browser)
    address = f"redirect-{secrets.token_hex(4)}@example.com"
    register(page, f"Redirect Co {secrets.token_hex(2)}", address, "Rita Redirect")
    page.context.close()
    return address


def trap_outside(page: Page) -> list[str]:
    """Answers any request to evil.example locally (no network) and records it: a redirect there is caught, not
    followed onto the internet."""
    outside: list[str] = []

    def fulfil(route: Route) -> None:
        outside.append(route.request.url)
        route.fulfill(status=200, content_type="text/html", body="<h1>Outside the app</h1>")

    page.context.route(re.compile(r"^https?://evil\.example([/:?#]|$)"), fulfil)
    return outside


@pytest.mark.parametrize("hostile", HOSTILE_NEXT)
def test_hostile_next_never_leaves_the_site(stack, browser, redirect_account, hostile):
    page = new_page(browser)
    outside = trap_outside(page)
    # signed out: the sign-in form returns to the dashboard of this site, not to the next= target
    page.goto(f"/login?next={hostile}")
    sign_in(page, redirect_account)
    expect(page).to_have_url(f"{APP_ORIGIN}/dashboard")
    expect(page.get_by_test_id("tenant-name")).to_be_visible()
    # signed in: /login goes straight on, to the dashboard of this site
    page.goto(f"/login?next={hostile}")
    expect(page).to_have_url(f"{APP_ORIGIN}/dashboard")
    expect(page.get_by_test_id("tenant-name")).to_be_visible()
    assert outside == [], outside
    page.get_by_role("button", name="Sign out").click()
    expect(page).to_have_url(f"{APP_ORIGIN}/login")
    page.context.close()


def test_failed_sign_out_keeps_the_user_signed_in_and_informed(stack, browser, redirect_account):
    page = new_page(browser, viewport={"width": 1280, "height": 900})
    page.goto("/dashboard")
    expect(page).to_have_url(re.compile(r"/login\?next=%2Fdashboard$"))
    sign_in(page, redirect_account)
    expect(page).to_have_url(f"{APP_ORIGIN}/dashboard")

    # the logout request fails (the API is unreachable): the app says so and stays, it does not pretend
    problem = {"type": "about:blank", "title": "Service unavailable", "status": 503, "code": "service_unavailable",
               "detail": "The service is not reachable right now. Try again in a moment."}
    page.route("**/api/v1/auth/logout",
               lambda route: route.fulfill(status=503, content_type="application/problem+json", body=json.dumps(problem)))
    page.get_by_role("button", name="Sign out").click()
    expect(page.get_by_text("You are still signed in")).to_be_visible()
    expect(page.get_by_test_id("sign-out-error")).to_contain_text("not reachable")
    expect(page).to_have_url(f"{APP_ORIGIN}/dashboard")
    assert session_json(page).get("user") is not None, "the session must still be valid"
    shot(page, "00-sign-out-failed")

    # the retry signs out for real
    page.unroute("**/api/v1/auth/logout")
    page.get_by_role("button", name="Try signing out again").click()
    expect(page).to_have_url(f"{APP_ORIGIN}/login")
    assert session_json(page).get("code") == "unauthenticated"
    page.goto("/dashboard")
    expect(page).to_have_url(re.compile(r"/login\?next=%2Fdashboard$"))
    page.context.close()


def test_customer_journey(stack, browser, edge, admin_sql):
    page = new_page(browser, viewport={"width": 1366, "height": 900})
    company = f"Acme Retail {secrets.token_hex(2)}"
    address = f"owner-{secrets.token_hex(4)}@example.com"

    # 1. registration and first sign-in
    register(page, company, address, "Asha Owner")
    expect(page.get_by_role("heading", name="Welcome, Asha")).to_be_visible()
    expect(page.get_by_text("Get started")).to_be_visible()
    shot(page, "01-dashboard-empty")

    # 2. create a site
    page.get_by_role("navigation", name="Main").get_by_role("link", name="Sites").click()
    expect(page).to_have_url(re.compile(r"/sites$"))
    expect(page.get_by_text("No sites yet")).to_be_visible()
    page.get_by_role("button", name="Add site").first.click()
    dialog = page.get_by_role("dialog")
    expect(dialog.get_by_role("heading", name="Add a site")).to_be_visible()
    dialog.get_by_label("Site name").fill("Head office")
    dialog.get_by_label("Country").select_option("IN")
    zones = dialog.get_by_label("Time zone").locator("option").evaluate_all("els => els.map(e => e.value)")
    # Edge reports the legacy ICU name Asia/Calcutta; the app offers the current IANA name instead
    assert "Asia/Kolkata" in zones and "Asia/Calcutta" not in zones, [z for z in zones if z.startswith("Asia/K")]
    dialog.get_by_label("Time zone").select_option("Asia/Kolkata")
    dialog.get_by_label("Address (optional)").fill("1 MG Road, Bengaluru")
    dialog.get_by_role("button", name="Add site").click()
    expect(page.get_by_text("Site Head office added.")).to_be_visible()
    row = page.get_by_test_id("site-row").filter(has_text="Head office")
    expect(row).to_have_count(1)
    expect(row).to_contain_text("Asia/Kolkata")
    expect(row).to_contain_text("India")
    shot(page, "02-sites")

    # 3. site detail and the pairing flow
    row.get_by_role("link", name="Head office").click()
    expect(page).to_have_url(re.compile(r"/sites/[0-9a-f-]{36}$"))
    site_id = page.url.rsplit("/", 1)[1]
    STATE["site_id"] = site_id
    expect(page.get_by_role("heading", name="Head office")).to_be_visible()
    expect(page.get_by_text("No edge device at this site")).to_be_visible()
    page.get_by_role("link", name="Pair an edge").first.click()
    expect(page).to_have_url(re.compile(rf"/edges/pair\?site={site_id}$"))
    expect(page.get_by_label("Site")).to_have_value(site_id)
    page.get_by_role("button", name="Create pairing code").click()
    code_el = page.get_by_test_id("pairing-code")
    expect(code_el).to_be_visible()
    code = code_el.inner_text().strip()
    assert re.fullmatch(r"[0-9A-Z]{4}-[0-9A-Z]{4}", code), code
    countdown = page.get_by_test_id("pairing-countdown")
    expect(countdown).to_contain_text(re.compile(r"Expires in 1[45]:\d\d"))
    first = countdown.inner_text()
    page.wait_for_timeout(2100)
    assert countdown.inner_text() != first, "the countdown does not tick"
    shot(page, "03-pairing-code")

    # 4. the edge claims the code; the UI shows it within one poll
    secret = secrets.token_urlsafe(32)
    status, body = edge.call("POST", "/pairing/start", {
        "code": code, "device_name": "Front desk PC", "hostname": "EDGE-FRONT-01", "version": "0.1.0",
        "device_secret_sha256": hashlib.sha256(secret.encode("utf-8")).hexdigest()})
    assert status == 200, body
    pairing_id, match_code = body["pairing_id"], body["match_code"]
    assert re.fullmatch(r"\d{6}", match_code)
    expect(page.get_by_test_id("claimed-device-name")).to_have_text("Front desk PC", timeout=12000)
    expect(page.get_by_test_id("claimed-device-hostname")).to_have_text("EDGE-FRONT-01")
    expect(page.get_by_label("Confirmation code")).to_be_focused()
    shot(page, "04-pairing-claimed")

    # 5. a wrong confirmation code is refused and counted, the right one pairs the device
    wrong = "000000" if match_code != "000000" else "111111"
    page.get_by_label("Confirmation code").fill(wrong)
    page.get_by_role("button", name="Confirm pairing").click()
    expect(page.get_by_text(re.compile(r"does not match.*2 attempts left"))).to_be_visible()
    page.get_by_label("Confirmation code").fill(match_code)
    page.get_by_role("button", name="Confirm pairing").click()
    success = page.get_by_test_id("pairing-success")
    expect(success).to_be_visible()
    expect(success).to_contain_text("Front desk PC")
    shot(page, "05-pairing-success")
    status, body = edge.call("POST", "/pairing/poll", {"pairing_id": pairing_id, "device_secret": secret})
    assert status == 200 and body["status"] == "confirmed" and body["site_id"] == site_id, body
    device_id = body["device_id"]

    # 6. the edge signs in and checks in: the edge shows online
    status, body = edge.call("POST", "/oauth/token", {"device_id": device_id, "device_secret": secret})
    assert status == 200, body
    edge.token = body["access_token"]
    status, body = edge.call("POST", "/heartbeat", {"version": "0.1.0", "reported": {"recorders": 1}})
    assert status == 200, body
    page.get_by_role("link", name="View edge devices").click()
    expect(page).to_have_url(re.compile(r"/edges$"))
    edge_row = page.get_by_test_id("edge-row").filter(has_text="Front desk PC")
    expect(edge_row).to_contain_text("Online")
    expect(edge_row).to_contain_text("Head office")
    expect(edge_row).to_contain_text("EDGE-FRONT-01")
    shot(page, "06-edges-online")

    # 7. the edge reports a recorder with two channels
    status, body = edge.call("POST", "/recorders", {
        "device_uid": "mock-nvr-01", "name": "Lobby NVR", "adapter_key": "mock", "vendor": "Simulated", "model": "Mock NVR",
        "host": "127.0.0.1", "port": 8554})
    assert status == 200 and body["created"] is True, body
    recorder_id = body["id"]
    status, body = edge.call("POST", f"/recorders/{recorder_id}/channels", {"channels": [
        {"channel_key": "1", "name": "Entrance", "codec": "h264", "width": 1280, "height": 720, "fps": 25, "profile": "sub",
         "source_path": "ch1/sub"},
        {"channel_key": "2", "name": "Parking", "codec": "h264", "width": 640, "height": 360, "fps": 15, "profile": "sub",
         "source_path": "ch2/sub"}]})
    assert status == 200 and len(body["ids"]) == 2, body

    # 8. both cameras appear; forwarding is toggled on one and the edge sees it in its desired state
    page.get_by_role("navigation", name="Main").get_by_role("link", name="Cameras").click()
    expect(page).to_have_url(re.compile(r"/cameras$"))
    rows = page.get_by_test_id("camera-row")
    expect(rows).to_have_count(2)
    entrance = rows.filter(has_text="Entrance")
    parking = rows.filter(has_text="Parking")
    expect(entrance).to_contain_text("Lobby NVR")
    expect(entrance).to_contain_text("1280×720 @ 25 fps")
    expect(parking).to_contain_text("640×360 @ 15 fps")
    switch = entrance.get_by_role("switch")
    expect(switch).to_have_attribute("aria-checked", "false")
    switch.click()
    expect(switch).to_have_attribute("aria-checked", "true")  # optimistic at once
    # saved: the switch is usable again and the stored state label says On
    expect(switch).not_to_have_attribute("aria-busy", "true")
    expect(switch).to_be_enabled()
    expect(entrance.get_by_text("On", exact=True)).to_be_visible()
    status, desired = edge.call("GET", "/desired")
    assert status == 200, desired
    channels = {c["channel_key"]: c for r in desired["recorders"] for c in r["channels"]}
    assert channels["1"]["forwarding_enabled"] is True and channels["2"]["forwarding_enabled"] is False, channels
    page.reload()
    expect(page.get_by_test_id("camera-row").filter(has_text="Entrance").get_by_role("switch")).to_have_attribute(
        "aria-checked", "true")
    shot(page, "07-cameras")

    # 9. rename a camera
    page.get_by_role("button", name="Rename Parking").click()
    dialog = page.get_by_role("dialog")
    dialog.get_by_label("Name").fill("Parking gate")
    dialog.get_by_role("button", name="Save").click()
    expect(page.get_by_test_id("camera-row").filter(has_text="Parking gate")).to_have_count(1)

    # 10. camera detail page with the live player: whatever the media side answers, the page keeps working
    page.get_by_role("link", name="Entrance").click()
    expect(page).to_have_url(re.compile(r"/cameras/[0-9a-f-]{36}$"))
    STATE["camera_id"] = page.url.rsplit("/", 1)[1]
    expect(page.get_by_role("heading", name="Entrance")).to_be_visible()
    player = page.get_by_test_id("whep-player")
    expect(player).to_be_visible()
    expect(player).not_to_have_attribute("data-state", "starting", timeout=15000)
    STATE["player_state"] = player.get_attribute("data-state")
    assert STATE["player_state"] in {"connecting", "playing", "unavailable", "error", "forwarding_off"}, STATE
    expect(page.get_by_text("Lobby NVR").first).to_be_visible()
    shot(page, "08-camera-detail")

    # 11. delete the site: the password is asked again (step-up), then the API refuses because the site is not empty
    tenant_id = session_json(page)["tenant"]["id"]
    admin_sql("UPDATE identity.sessions SET reauth_at = now() - interval '1 hour' WHERE tenant_id = $1", tenant_id)
    page.goto("/sites")
    page.get_by_role("button", name="Delete Head office").click()
    page.get_by_role("button", name="Delete site").click()
    reauth = page.get_by_role("dialog", name="Confirm your password")
    expect(reauth).to_be_visible()
    reauth.get_by_label("Password").fill("not the password at all")
    reauth.get_by_role("button", name="Confirm").click()
    expect(reauth.get_by_text("The password is not correct.")).to_be_visible()
    reauth.get_by_label("Password").fill(PASSPHRASE)
    reauth.get_by_role("button", name="Confirm").click()
    expect(reauth).to_be_hidden()
    expect(page.get_by_test_id("site-not-empty")).to_have_text("Remove the edge devices and recorders of this site first.")
    expect(page.get_by_text("It still has 1 active edge device and 1 recorder.")).to_be_visible()
    shot(page, "09-site-not-empty")
    page.get_by_role("button", name="Close").click()
    expect(page.get_by_test_id("site-row").filter(has_text="Head office")).to_have_count(1)

    # 12. rename and revoke the edge (re-auth is still fresh, so no second password prompt)
    page.get_by_role("navigation", name="Main").get_by_role("link", name="Edge devices").click()
    page.get_by_role("button", name="Rename Front desk PC").click()
    dialog = page.get_by_role("dialog")
    dialog.get_by_label("Name").fill("Reception PC")
    dialog.get_by_role("button", name="Save").click()
    edge_row = page.get_by_test_id("edge-row").filter(has_text="Reception PC")
    expect(edge_row).to_have_count(1)
    page.get_by_role("button", name="Revoke Reception PC").click()
    page.get_by_role("button", name="Revoke device").click()
    expect(edge_row).to_contain_text("Revoked")
    expect(page.get_by_role("button", name="Revoke Reception PC")).to_have_count(0)
    shot(page, "10-edge-revoked")
    status, body = edge.call("POST", "/oauth/token", {"device_id": device_id, "device_secret": secret}, token="")
    assert status == 401 and body["code"] == "device_revoked", body
    status, body = edge.call("POST", "/heartbeat", {"version": "0.1.0", "reported": {}})
    assert status == 401 and body["code"] == "device_revoked", body

    # 13. dashboard counts reflect the real data
    page.get_by_role("navigation", name="Main").get_by_role("link", name="Dashboard").click()
    summary = page.get_by_role("region", name="Summary")
    expect(summary.get_by_test_id("edges-online")).to_have_text(re.compile(r"^0\s*/\s*0$"))
    expect(summary).to_contain_text("1 revoked")
    expect(summary.get_by_role("link", name=re.compile("^Cameras"))).to_contain_text("2")
    expect(summary.get_by_role("link", name=re.compile("^Forwarding"))).to_contain_text("1")
    shot(page, "11-dashboard")

    # 14. sign out; protected pages go to /login with next=, and signing in returns there
    page.get_by_role("button", name="Sign out").click()
    expect(page).to_have_url(re.compile(r"/login$"))
    page.goto("/cameras")
    expect(page).to_have_url(re.compile(r"/login\?next=%2Fcameras$"))
    page.get_by_label("Email address").fill(address)
    page.get_by_label("Password").fill("wrong password 123")
    page.get_by_role("button", name="Sign in").click()
    expect(page.get_by_text("The email or password is not correct.")).to_be_visible()
    page.get_by_label("Password").fill(PASSPHRASE)
    page.get_by_role("button", name="Sign in").click()
    expect(page).to_have_url(re.compile(r"/cameras$"))
    expect(page.get_by_test_id("camera-row")).to_have_count(2)
    page.get_by_role("button", name="Sign out").click()
    expect(page).to_have_url(re.compile(r"/login$"))
    # a hostile next= is ignored after signing in
    page.goto("/login?next=//evil.example/x")
    sign_in(page, address)
    expect(page).to_have_url(re.compile(r"/dashboard$"))
    page.get_by_role("button", name="Sign out").click()
    expect(page).to_have_url(re.compile(r"/login$"))
    page.goto("/sites")
    expect(page).to_have_url(re.compile(r"/login\?next=%2Fsites$"))
    STATE["owner"] = address
    page.context.close()


def test_pairing_cancel_reject_resume_and_expiry(stack, browser, edge, admin_sql):
    if "owner" not in STATE:
        pytest.skip("needs the tenant created by test_customer_journey")
    site_id = STATE["site_id"]
    page = new_page(browser, viewport={"width": 1280, "height": 900})
    page.goto(f"/edges/pair?site={site_id}")
    expect(page).to_have_url(re.compile(r"/login\?next="))
    sign_in(page, STATE["owner"])
    expect(page).to_have_url(re.compile(rf"/edges/pair\?site={site_id}$"))

    # cancel: the code stops working at once
    page.get_by_role("button", name="Create pairing code").click()
    code = page.get_by_test_id("pairing-code").inner_text().strip()
    page.get_by_role("button", name="Cancel pairing").click()
    expect(page.get_by_test_id("pairing-cancelled")).to_be_visible()
    status, body = edge_start(edge, code, "Late PC")
    assert status == 400 and body["code"] == "pairing_code_invalid", body

    # three wrong confirmation codes reject the pairing
    page.get_by_role("button", name="Create a new code").click()
    page.get_by_role("button", name="Create pairing code").click()
    code = page.get_by_test_id("pairing-code").inner_text().strip()
    status, body = edge_start(edge, code, "Unknown PC")
    assert status == 200, body
    wrong = "000000" if body["match_code"] != "000000" else "111111"
    expect(page.get_by_test_id("claimed-device-name")).to_have_text("Unknown PC", timeout=12000)
    for left in ("2 attempts left", "1 attempt left"):
        page.get_by_label("Confirmation code").fill(wrong)
        page.get_by_role("button", name="Confirm pairing").click()
        expect(page.get_by_text(left)).to_be_visible()
    page.get_by_label("Confirmation code").fill(wrong)
    page.get_by_role("button", name="Confirm pairing").click()
    expect(page.get_by_test_id("pairing-rejected")).to_be_visible()
    shot(page, "14-pairing-rejected")

    # a pairing can be resumed from the edge list; it expires there when its time runs out
    page.get_by_role("button", name="Create a new code").click()
    page.get_by_role("button", name="Create pairing code").click()
    expect(page.get_by_test_id("pairing-code")).to_be_visible()
    admin_sql("UPDATE app.edge_pairing_tokens SET expires_at = now() + interval '8 seconds' "
              "WHERE site_id = $1 AND status = 'pending'", site_id)
    page.goto("/edges")
    page.get_by_role("link", name="Continue").first.click()
    expect(page).to_have_url(re.compile(r"/edges/pair\?pairing=[0-9a-f-]{36}$"))
    expect(page.get_by_text("The code was shown when it was created")).to_be_visible()
    expect(page.get_by_test_id("pairing-countdown")).to_contain_text(re.compile(r"Expires in 0:0\d"))
    expect(page.get_by_test_id("pairing-expired")).to_be_visible(timeout=15000)
    shot(page, "15-pairing-expired")
    page.context.close()


def test_pairing_with_a_fast_client_clock(stack, browser):
    """Expiry times are server times: with the browser clock 20 minutes fast a fresh code neither expires at once nor
    disappears from the edge list (the app measures time from the API's Date header, see lib/clock.ts)."""
    if "owner" not in STATE:
        pytest.skip("needs the tenant created by test_customer_journey")
    site_id = STATE["site_id"]
    page = new_page(browser, viewport={"width": 1280, "height": 900})
    page.clock.install(time=datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(minutes=20))
    page.goto(f"/edges/pair?site={site_id}")
    expect(page).to_have_url(re.compile(r"/login\?next="))
    skew_ms = page.evaluate("Date.now()") - time.time() * 1000
    assert 19 * 60_000 < skew_ms < 21 * 60_000, skew_ms  # the page really runs 20 minutes ahead
    sign_in(page, STATE["owner"])
    expect(page).to_have_url(re.compile(rf"/edges/pair\?site={site_id}$"))

    page.get_by_role("button", name="Create pairing code").click()
    expect(page.get_by_test_id("pairing-code")).to_be_visible()
    countdown = page.get_by_test_id("pairing-countdown")
    expect(countdown).to_contain_text(re.compile(r"Expires in 1[45]:\d\d"))
    first = countdown.inner_text()
    page.wait_for_timeout(2100)
    assert countdown.inner_text() != first, "the countdown does not tick"
    expect(page.get_by_test_id("pairing-expired")).to_have_count(0)

    # the edge list still shows it in progress, and it resumes with the right time left
    page.goto("/edges")
    page.get_by_role("link", name="Continue").first.click()
    expect(page).to_have_url(re.compile(r"/edges/pair\?pairing=[0-9a-f-]{36}$"))
    expect(page.get_by_test_id("pairing-countdown")).to_contain_text(re.compile(r"Expires in 1[45]:\d\d"))
    shot(page, "15b-pairing-fast-clock")
    page.get_by_role("button", name="Cancel pairing").click()
    expect(page.get_by_test_id("pairing-cancelled")).to_be_visible()
    page.context.close()


def test_second_tenant_is_isolated_on_mobile(stack, browser):
    if "site_id" not in STATE or "camera_id" not in STATE:
        pytest.skip("needs the objects created by test_customer_journey")
    page = new_page(browser, viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
    register(page, f"Other Co {secrets.token_hex(2)}", f"other-{secrets.token_hex(4)}@example.com", "Ola Other")
    # mobile navigation: the drawer is modal (focus moves in, stays in, the page behind is inert, Escape closes it and
    # focus returns to the menu button), then it navigates and closes
    expect(page.get_by_role("navigation", name="Main")).to_be_hidden()
    open_button = page.get_by_role("button", name="Open menu")
    open_button.click()
    menu = page.get_by_role("dialog", name="Menu")
    expect(menu).to_be_visible()
    expect(menu.get_by_role("button", name="Close menu")).to_be_focused()
    in_drawer = "() => !!document.activeElement && !!document.activeElement.closest('#mobile-menu')"
    for key in ["Tab"] * 10 + ["Shift+Tab"] * 3:
        page.keyboard.press(key)
        assert page.evaluate(in_drawer), f"focus left the open drawer after {key}"
    assert page.evaluate("() => !!document.querySelector('main').closest('[inert]')"), "the page behind is not inert"
    page.keyboard.press("Escape")
    expect(menu).to_be_hidden()
    expect(open_button).to_be_focused()
    assert page.evaluate("() => !document.querySelector('main').closest('[inert]')"), "the page stays inert"
    open_button.click()
    expect(menu).to_be_visible()
    menu.get_by_role("link", name="Sites").click()
    expect(page).to_have_url(re.compile(r"/sites$"))
    expect(menu).to_be_hidden()
    expect(page.get_by_text("No sites yet")).to_be_visible()
    shot(page, "12-mobile-sites")
    # the first tenant's objects answer exactly like missing ones
    page.goto(f"/sites/{STATE['site_id']}")
    expect(page.get_by_text("Site not found")).to_be_visible()
    page.goto(f"/cameras/{STATE['camera_id']}")
    expect(page.get_by_text("Camera not found")).to_be_visible()
    page.goto("/cameras")
    expect(page.get_by_text("No cameras yet")).to_be_visible()
    page.goto("/edges")
    expect(page.get_by_text("No edge devices yet")).to_be_visible()
    shot(page, "13-mobile-isolated")
    STATE["tenant_b_page"] = page


def test_csrf_cookie_and_headers_through_the_proxy(stack, browser):
    page: Page | None = STATE.get("tenant_b_page")
    if page is None:
        pytest.skip("needs the signed-in second tenant")
    context = page.context
    cookies = {c["name"]: c for c in context.cookies(APP_ORIGIN)}
    sid = cookies.get("__Host-aiv_sid")
    assert sid is not None, cookies.keys()
    assert sid["httpOnly"] and sid["secure"] and sid["sameSite"] == "Lax" and sid["path"] == "/", sid

    site = {"name": "CSRF probe", "country": "IN", "timezone": "UTC"}
    r = context.request.post(f"{APP_ORIGIN}/api/v1/sites", data=site)
    assert r.status == 403 and r.json()["code"] == "csrf_failed", r.text()
    r = context.request.post(f"{APP_ORIGIN}/api/v1/sites", data=site,
                             headers={"X-AIV-Request": "1", "Origin": "http://evil.example"})
    assert r.status == 403 and r.json()["code"] == "csrf_failed", r.text()
    r = context.request.post(f"{APP_ORIGIN}/api/v1/sites", data=site, headers={"X-AIV-Request": "1", "Origin": APP_ORIGIN})
    assert r.status == 201, r.text()
    assert r.headers["content-type"].startswith("application/json")

    anon = page.context.browser.new_context(base_url=APP_ORIGIN)
    try:
        r = anon.request.get(f"{APP_ORIGIN}/api/v1/sites")
        assert r.status == 401 and r.json()["code"] == "unauthenticated", r.text()
        assert r.headers["content-type"].startswith("application/problem+json")
        r = anon.request.get(f"{APP_ORIGIN}/login")
        assert r.status == 200
        assert r.headers.get("x-frame-options") == "DENY" and r.headers.get("x-content-type-options") == "nosniff"
        assert "x-powered-by" not in r.headers
    finally:
        anon.close()
        context.close()
