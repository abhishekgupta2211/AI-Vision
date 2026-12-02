"""Shared browser helpers for the web end-to-end tests (Playwright sync API, Microsoft Edge)."""
from __future__ import annotations

import hashlib
import re
import secrets

from conftest import APP_ORIGIN, LOGS, read_registration_link
from playwright.sync_api import Browser, Page, expect

PASSPHRASE = "correct horse battery staple 42"  # test-only
PAGE_ERRORS: list[str] = []


def new_page(browser: Browser, **kw) -> Page:
    context = browser.new_context(base_url=APP_ORIGIN, **kw)
    context.set_default_timeout(15000)
    page = context.new_page()
    page.on("pageerror", lambda exc: PAGE_ERRORS.append(f"{page.url}: {exc}"))
    return page


def shot(page: Page, name: str) -> None:
    (LOGS / "screens").mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(LOGS / "screens" / f"{name}.png"), full_page=True)


def register(page: Page, company: str, address: str, display_name: str) -> None:
    page.goto("/register")
    expect(page.get_by_role("heading", name="Register your company")).to_be_visible()
    page.get_by_label("Company name").fill(company)
    page.get_by_label("Country").select_option("IN")
    region = page.get_by_label("Data region")
    expect(region).to_be_enabled()
    region.select_option("in-mum")
    page.get_by_label("Work email address").fill(address)
    page.get_by_role("button", name="Continue").click()
    expect(page).to_have_url(re.compile(r"/register/check-email$"))
    expect(page.get_by_text(address)).to_be_visible()

    page.goto(read_registration_link(address))
    expect(page.get_by_role("heading", name="Set up your account")).to_be_visible()
    page.get_by_label("Your name").fill(display_name)
    page.get_by_label("Password", exact=True).fill("short")
    expect(page.get_by_role("button", name="Create account")).to_be_disabled()  # strength rules block weak passwords
    page.get_by_label("Password", exact=True).fill(PASSPHRASE)
    page.get_by_label("Confirm password").fill(PASSPHRASE)
    page.get_by_role("button", name="Create account").click()
    expect(page).to_have_url(re.compile(r"/dashboard$"))
    expect(page.get_by_test_id("tenant-name")).to_have_text(company)


def sign_in(page: Page, address: str) -> None:
    expect(page.get_by_role("heading", name="Sign in")).to_be_visible()
    page.get_by_label("Email address").fill(address)
    page.get_by_label("Password").fill(PASSPHRASE)
    page.get_by_role("button", name="Sign in").click()


def session_json(page: Page) -> dict:
    return page.evaluate("fetch('/api/v1/auth/session', {credentials: 'same-origin'}).then(r => r.json())")


def edge_start(edge, code: str, name: str, secret: str | None = None) -> tuple[int, dict]:
    """POST /edge/v1/pairing/start as a simulated edge device; `secret` is the device secret (random by default)."""
    secret = secret or secrets.token_urlsafe(32)
    return edge.call("POST", "/pairing/start", {
        "code": code, "device_name": name, "hostname": name.upper().replace(" ", "-"), "version": "0.1.0",
        "device_secret_sha256": hashlib.sha256(secret.encode("utf-8")).hexdigest()})
