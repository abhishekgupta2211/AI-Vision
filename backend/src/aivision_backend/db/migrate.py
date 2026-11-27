"""SQL migration runner (one linear chain, no down-migrations; D-013, D-014).

Applies backend/migrations/NNNN_*.sql in order as app_migrator with SET ROLE app_owner, each file in its own
transaction, and records version, name and SHA-256 in platform.schema_migrations. An applied file whose checksum has
changed stops the run: published migrations are never edited.

(Alembic is the design's tool; it is not in the approved dependency set, so this small runner stands in for it.)
"""
from __future__ import annotations

import asyncio
import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

import asyncpg

MIGRATIONS = Path(__file__).resolve().parents[3] / "migrations"
NAME = re.compile(r"^(\d{4})_([a-z0-9_]+)\.sql$")


@dataclass(frozen=True)
class Migration:
    version: str
    name: str
    path: Path

    @property
    def sql(self) -> str:
        return self.path.read_text(encoding="utf-8")

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def discover(directory: Path = MIGRATIONS) -> list[Migration]:
    found = []
    for p in sorted(directory.glob("*.sql")):
        m = NAME.match(p.name)
        if not m:
            raise ValueError(f"bad migration file name: {p.name}")
        found.append(Migration(m[1], m[2], p))
    versions = [m.version for m in found]
    if versions != [f"{i:04d}" for i in range(1, len(found) + 1)]:
        raise ValueError(f"migration chain must be 0001..{len(found):04d} without gaps: {versions}")
    return found


async def applied(conn: asyncpg.Connection) -> dict[str, str]:
    exists = await conn.fetchval("SELECT to_regclass('platform.schema_migrations') IS NOT NULL")
    if not exists:
        return {}
    return {r["version"]: r["sha256"] for r in await conn.fetch("SELECT version, sha256 FROM platform.schema_migrations")}


async def migrate(dsn: str, *, target: str | None = None) -> list[str]:
    """Apply pending migrations; return the versions applied. dsn is for the app_migrator role."""
    conn = await asyncpg.connect(dsn)
    done: list[str] = []
    try:
        await conn.execute("SET ROLE app_owner")
        have = await applied(conn)
        for m in discover():
            if target and m.version > target:
                break
            if m.version in have:
                if have[m.version] != m.sha256:
                    raise RuntimeError(f"migration {m.version}_{m.name} changed after it was applied")
                continue
            async with conn.transaction():
                await conn.execute(m.sql)
                if m.version == "0001":
                    await conn.execute("""CREATE TABLE platform.schema_migrations (
                        version text PRIMARY KEY, name text NOT NULL, sha256 text NOT NULL, applied_at timestamptz NOT NULL DEFAULT now())""")
                await conn.execute("INSERT INTO platform.schema_migrations (version, name, sha256) VALUES ($1, $2, $3)",
                                   m.version, m.name, m.sha256)
            done.append(m.version)
    finally:
        await conn.close()
    return done


def main() -> None:
    import os
    import sys

    dsn = os.environ.get("AIV_DB_MIGRATOR_DSN")
    if not dsn:
        sys.exit("AIV_DB_MIGRATOR_DSN is not set (scripts/py/devdb.py exports it from .local/secrets)")
    print("applied:", asyncio.run(migrate(dsn)) or "nothing (up to date)")


if __name__ == "__main__":
    main()
