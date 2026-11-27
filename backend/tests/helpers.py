"""Shared test flows: register a tenant end to end through the public API (no seeded rows)."""
from __future__ import annotations

import re
import secrets

from conftest import run

PASSPHRASE = "correct horse battery staple 42"  # test-only


def last_token(mailer, to: str) -> str:
    for m in reversed(mailer.sent):
        if m["to"] == to:
            found = re.search(r"token=([A-Za-z0-9_\-]+)", m["body"])
            if found:
                return found.group(1)
    raise AssertionError(f"no registration mail for {to}")


def register_tenant(make_client, mailer, *, company: str | None = None, email: str | None = None, region: str = "in-mum"):
    """Returns (client with session cookie, session json). Each tenant gets its own client IP, so the per-IP
    registration rate limit (20 per hour) is not hit by the test suite itself."""
    c = make_client(client_ip=f"10.{secrets.randbelow(250)}.{secrets.randbelow(250)}.{1 + secrets.randbelow(250)}")
    email = email or f"owner-{secrets.token_hex(4)}@example.com"
    company = company or f"Company {secrets.token_hex(3)}"
    r = run(c.post("/api/v1/auth/register", json={"email": email, "company_name": company, "country": "IN", "home_region": region}))
    assert r.status_code == 202, r.text
    token = last_token(mailer, email)
    r = run(c.post("/api/v1/auth/register/complete", json={"token": token, "password": PASSPHRASE, "display_name": "Owner"}))
    assert r.status_code == 201, r.text
    s = run(c.get("/api/v1/auth/session"))
    assert s.status_code == 200, s.text
    return c, s.json() | {"email": email, "company": company}


def create_site(c, name: str = "Head office", tz: str = "Asia/Kolkata"):
    r = run(c.post("/api/v1/sites", json={"name": name, "country": "IN", "timezone": tz}))
    assert r.status_code == 201, r.text
    return r.json()
