"""PostgreSQL access with the tenant context pattern proved in P0-1.

Every unit of work is one transaction that first sets app.tenant_id / app.user_id with set_config(..., true), so the
values are transaction-local and RLS scopes every statement. A connection never carries a tenant across requests.
"""
from __future__ import annotations

import json
import uuid
from contextlib import asynccontextmanager
from typing import AsyncIterator

import asyncpg


async def _init_connection(conn: asyncpg.Connection) -> None:
    await conn.set_type_codec("jsonb", encoder=json.dumps, decoder=json.loads, schema="pg_catalog")
    await conn.set_type_codec("json", encoder=json.dumps, decoder=json.loads, schema="pg_catalog")


class Database:
    def __init__(self, dsn: str, *, min_size: int = 1, max_size: int = 8) -> None:
        self._dsn = dsn
        self._min, self._max = min_size, max_size
        self.pool: asyncpg.Pool | None = None

    async def open(self) -> None:
        if self.pool is None:
            self.pool = await asyncpg.create_pool(self._dsn, min_size=self._min, max_size=self._max, init=_init_connection,
                                                  command_timeout=30)

    async def close(self) -> None:
        if self.pool is not None:
            await self.pool.close()
            self.pool = None

    @asynccontextmanager
    async def tx(self, tenant_id: uuid.UUID | None = None, user_id: uuid.UUID | None = None) -> AsyncIterator[asyncpg.Connection]:
        assert self.pool is not None, "database not opened"
        async with self.pool.acquire() as conn:
            async with conn.transaction():
                await conn.execute("SELECT set_config('app.tenant_id', $1, true), set_config('app.user_id', $2, true)",
                                   str(tenant_id) if tenant_id else "", str(user_id) if user_id else "")
                yield conn


async def set_tenant(conn: asyncpg.Connection, tenant_id: uuid.UUID) -> None:
    """Switch the current transaction into a tenant context (used right after the tenant is created or resolved)."""
    await conn.execute("SELECT set_config('app.tenant_id', $1, true)", str(tenant_id))
