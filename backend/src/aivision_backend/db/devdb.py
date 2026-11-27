"""Local development PostgreSQL 18.7 cluster (this PC only; never used for production).

Cluster  : D:\\AI Vision\\.local\\pg\\dev, 127.0.0.1:15432, scram-sha-256, superuser aiv_admin.
Secrets  : random passwords in .local/secrets/db.json (git-ignored); nothing is hard-coded or committed.
Database : 'aivision' for development; tests create and drop their own throwaway databases in the same cluster.

Usage: python -m aivision_backend.db.devdb init|start|stop|status|migrate|create-db NAME|drop-db NAME
"""
from __future__ import annotations

import asyncio
import json
import os
import secrets
import subprocess
import sys
import time
from pathlib import Path

import asyncpg

ROOT = Path(__file__).resolve().parents[4]
PG_BIN = ROOT / ".tools" / "postgresql-18.7.0" / "bin"
DATA = ROOT / ".local" / "pg" / "dev"
LOG = ROOT / ".local" / "pg" / "dev.log"
SECRETS = ROOT / ".local" / "secrets" / "db.json"
BOOTSTRAP_SQL = ROOT / "infrastructure" / "db" / "bootstrap.sql"
HOST, PORT = "127.0.0.1", int(os.environ.get("AIV_PG_PORT", "15432"))
LOGIN_ROLES = ["app_migrator", "app_api", "app_worker", "app_platform", "app_backup", "app_eraser"]
DEV_DB = "aivision"


def _exe(name: str) -> str:
    return str(PG_BIN / f"{name}.exe")


def load_secrets() -> dict[str, str]:
    return json.loads(SECRETS.read_text(encoding="utf-8"))


def dsn(role: str, database: str = DEV_DB) -> str:
    pw = load_secrets()[role]
    return f"postgresql://{role}:{pw}@{HOST}:{PORT}/{database}"


def running() -> bool:
    r = subprocess.run([_exe("pg_ctl"), "-D", str(DATA), "status"], capture_output=True, text=True)
    return r.returncode == 0


def start() -> None:
    if running():
        return
    # pg_ctl leaves postgres running in the background; it must not inherit captured pipes (P0-1 finding)
    subprocess.run([_exe("pg_ctl"), "-D", str(DATA), "-l", str(LOG), "-w", "-t", "60", "start"],
                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)


def stop() -> None:
    if running():
        subprocess.run([_exe("pg_ctl"), "-D", str(DATA), "stop", "-m", "fast"], capture_output=True, check=False)


async def _admin(database: str = "postgres") -> asyncpg.Connection:
    return await asyncpg.connect(host=HOST, port=PORT, user="aiv_admin", password=load_secrets()["aiv_admin"], database=database)


async def create_database(name: str) -> None:
    conn = await _admin()
    try:
        await conn.execute(f'CREATE DATABASE "{name}" OWNER app_owner')
        await conn.execute(f'REVOKE ALL ON DATABASE "{name}" FROM PUBLIC')
        await conn.execute(f'GRANT CONNECT ON DATABASE "{name}" TO {", ".join(LOGIN_ROLES)}')
    finally:
        await conn.close()


async def drop_database(name: str) -> None:
    if name == DEV_DB:
        raise PermissionError("refusing to drop the development database from code")
    conn = await _admin()
    try:
        await conn.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
    finally:
        await conn.close()


async def _bootstrap_roles() -> None:
    conn = await _admin()
    try:
        await conn.execute(BOOTSTRAP_SQL.read_text(encoding="utf-8"))
        pw = load_secrets()
        for role in LOGIN_ROLES:
            await conn.execute(f"ALTER ROLE {role} PASSWORD '{pw[role]}'")  # random, local, never logged (log_statement=none)
        exists = await conn.fetchval("SELECT 1 FROM pg_database WHERE datname = $1", DEV_DB)
    finally:
        await conn.close()
    if not exists:
        await create_database(DEV_DB)


def init() -> None:
    """Create the cluster if it does not exist (idempotent; never wipes an existing cluster)."""
    if not DATA.exists():
        SECRETS.parent.mkdir(parents=True, exist_ok=True)
        if not SECRETS.exists():
            SECRETS.write_text(json.dumps({"aiv_admin": secrets.token_urlsafe(24),
                                           **{r: secrets.token_urlsafe(24) for r in LOGIN_ROLES}}), encoding="utf-8")
        pwfile = DATA.parent / "dev-pw.txt"
        DATA.parent.mkdir(parents=True, exist_ok=True)
        pwfile.write_text(load_secrets()["aiv_admin"], encoding="utf-8")
        try:
            subprocess.run([_exe("initdb"), "-D", str(DATA), "-U", "aiv_admin", "--pwfile", str(pwfile), "--auth=scram-sha-256",
                            "--locale-provider=builtin", "--builtin-locale=C.UTF-8", "-E", "UTF8"],
                           capture_output=True, text=True, check=True)
        finally:
            pwfile.unlink(missing_ok=True)
        conf = DATA / "postgresql.conf"
        conf.write_text(conf.read_text(encoding="utf-8") + (
            "\n# AI Vision development settings\n"
            f"listen_addresses = '{HOST}'\nport = {PORT}\nshared_buffers = '64MB'\nmax_connections = 40\n"
            "min_wal_size = '32MB'\nmax_wal_size = '256MB'\nlog_statement = 'none'\ntimezone = 'UTC'\n"), encoding="utf-8")
    start()
    asyncio.run(_bootstrap_roles())


def main(argv: list[str]) -> int:
    cmd = argv[0] if argv else "status"
    if cmd == "init":
        init()
        print(f"dev cluster ready on {HOST}:{PORT}, database {DEV_DB}")
    elif cmd == "start":
        start(); print("started")
    elif cmd == "stop":
        stop(); print("stopped")
    elif cmd == "status":
        print("running" if running() else "stopped")
    elif cmd == "migrate":
        from aivision_backend.db.migrate import migrate
        db = argv[1] if len(argv) > 1 else DEV_DB
        print("applied:", asyncio.run(migrate(dsn("app_migrator", db))) or "nothing (up to date)")
    elif cmd == "create-db":
        asyncio.run(create_database(argv[1])); print("created", argv[1])
    elif cmd == "drop-db":
        asyncio.run(drop_database(argv[1])); print("dropped", argv[1])
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    t0 = time.time()
    rc = main(sys.argv[1:])
    sys.exit(rc)
