"""Create (once) a development Super Admin and record its credentials locally.

Bootstraps an admin through the platform_adm definer surface exactly as the app would: admin_bootstrap issues a single-use
activation token, admin_activate sets a generated strong password, and admin_totp_set enrols a TOTP secret (so the admin
logs in with password + TOTP). The email, password and TOTP secret (base32) are written to .local/secrets/admin.json,
which is git-ignored (the whole .local tree is). Only the email is printed; the password and secret are never printed.

Idempotent: if an admin with the target email already exists, nothing is created and the script exits 0.

Run: PYTHONPATH="contracts/src;backend/src" .local/.venv/Scripts/python.exe scripts/py/gen_admin.py
Env: AIV_ADMIN_EMAIL (default superadmin@technobren.local), AIV_DB_NAME (default the dev database).
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT / "contracts" / "src", ROOT / "backend" / "src"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import asyncpg  # noqa: E402

from aivision_backend.core import security, totp  # noqa: E402
from aivision_backend.db import devdb  # noqa: E402

ADMIN_JSON = ROOT / ".local" / "secrets" / "admin.json"
ACTIVATE_TTL_S = 24 * 3600
DISPLAY_NAME = "Platform Operator"


def _strong_password() -> str:
    while True:
        pw = security.new_token(18)
        if security.password_problem(pw) is None:
            return pw


async def _gen(email: str, db: str) -> bool:
    """Returns True when a new admin was created, False when one already existed."""
    email_normalized = security.normalize_email(email)
    if email_normalized is None:
        raise SystemExit(f"AIV_ADMIN_EMAIL is not a valid email address: {email!r}")
    conn = await asyncpg.connect(devdb.dsn("app_platform", db))
    try:
        activate_token = security.new_token()
        try:
            admin_id = await conn.fetchval("SELECT platform_adm.admin_bootstrap($1, $2, $3, $4, $5)",
                                           email, email_normalized, DISPLAY_NAME,
                                           security.token_hash(activate_token), ACTIVATE_TTL_S)
        except asyncpg.UniqueViolationError:
            return False
        password = _strong_password()
        await conn.fetchval("SELECT platform_adm.admin_activate($1, $2, $3)",
                            security.token_hash(activate_token), security.hash_password(password), DISPLAY_NAME)
        secret = totp.generate_secret()
        await conn.execute("SELECT platform_adm.admin_totp_set($1, $2)", admin_id, secret)
    finally:
        await conn.close()
    ADMIN_JSON.parent.mkdir(parents=True, exist_ok=True)
    ADMIN_JSON.write_text(json.dumps({"email": email, "password": password,
                                      "totp_secret_base32": totp.b32encode(secret)}, indent=2), encoding="utf-8")
    return True


def main() -> int:
    email = os.environ.get("AIV_ADMIN_EMAIL", "superadmin@technobren.local")
    db = os.environ.get("AIV_DB_NAME", devdb.DEV_DB)
    created = asyncio.run(_gen(email, db))
    if created:
        print(f"created Super Admin {email}; credentials are in .local/secrets/admin.json (git-ignored)")
    else:
        print(f"Super Admin {email} already exists; nothing changed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
