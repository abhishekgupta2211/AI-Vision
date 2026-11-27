"""Audit trail: appends to the per-tenant hash chain through the audit.append definer function (0004)."""
from __future__ import annotations

import ipaddress
import uuid

import asyncpg


def ip_or_none(host: str | None):
    try:
        return ipaddress.ip_address(host) if host else None
    except ValueError:
        return None


async def record(conn: asyncpg.Connection, *, tenant_id: uuid.UUID | None, actor_kind: str, actor_id: uuid.UUID | None,
                 action: str, target_type: str | None = None, target_id: uuid.UUID | None = None,
                 details: dict | None = None, ip: str | None = None) -> int:
    return await conn.fetchval("SELECT audit.append($1, $2, $3, $4, $5, $6, $7, $8)", tenant_id, actor_kind, actor_id, action,
                               target_type, target_id, details or {}, ip_or_none(ip))
