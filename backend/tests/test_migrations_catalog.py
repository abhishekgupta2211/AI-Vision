"""Migrations from empty and catalog meta-tests (T-SEC-10, T-SCL-52, ISO-01, ISO-16 base)."""
from __future__ import annotations

import asyncpg
import pytest

from aivision_backend.db import devdb
from aivision_backend.db.migrate import discover, migrate
from aivision_contracts import permissions as P
from conftest import run

TENANT_SCHEMAS = ("app", "identity", "platform", "audit")
EXEMPT = {"platform.schema_migrations"}  # migration bookkeeping, readable by the owner only


def test_chain_applies_from_empty_and_is_idempotent(test_db):
    expected = [m.version for m in discover()]
    assert test_db["applied"] == expected
    assert run(migrate(devdb.dsn("app_migrator", test_db["name"]))) == []


def test_every_table_has_forced_rls(admin_conn):
    rows = run(admin_conn.fetch("""
        SELECT n.nspname || '.' || c.relname AS t, c.relrowsecurity AS rls, c.relforcerowsecurity AS forced
        FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE c.relkind = 'r' AND n.nspname = ANY($1::text[])""", list(TENANT_SCHEMAS)))
    assert rows, "no tables found"
    missing = [r["t"] for r in rows if r["t"] not in EXEMPT and not (r["rls"] and r["forced"])]
    assert missing == []


def test_no_runtime_role_bypasses_isolation(admin_conn):
    rows = run(admin_conn.fetch("SELECT rolname, rolsuper, rolbypassrls, rolcreaterole, rolcreatedb FROM pg_roles WHERE rolname LIKE 'app\\_%'"))
    roles = {r["rolname"]: r for r in rows}
    assert set(roles) >= {"app_owner", "app_migrator", "app_definer", "app_api", "app_worker", "app_platform", "app_backup", "app_eraser"}
    for name, r in roles.items():
        assert not r["rolsuper"] and not r["rolcreaterole"] and not r["rolcreatedb"], name
        assert r["rolbypassrls"] == (name == "app_backup"), name


def test_definer_functions_owned_by_app_definer_and_not_public(admin_conn):
    rows = run(admin_conn.fetch("""
        SELECT p.oid::regprocedure::text AS f, pg_get_userbyid(p.proowner) AS owner,
               has_function_privilege('public', p.oid, 'EXECUTE') AS public_exec,
               p.proconfig
        FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace WHERE p.prosecdef"""))
    assert len(rows) >= 15
    for r in rows:
        assert r["owner"] == "app_definer", r["f"]
        assert not r["public_exec"], r["f"]
        assert r["proconfig"] and any(c.startswith("search_path=") for c in r["proconfig"]), r["f"]


def test_no_authn_function_is_executable_by_public(admin_conn):
    """Definers and trigger functions alike: every function in schema authn has PUBLIC EXECUTE revoked (0006, 0010, 0013)."""
    rows = run(admin_conn.fetch("""
        SELECT p.oid::regprocedure::text AS f FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
        WHERE n.nspname = 'authn' AND has_function_privilege('public', p.oid, 'EXECUTE')"""))
    assert [r["f"] for r in rows] == []


@pytest.mark.parametrize("table", ["identity.user_credentials", "identity.sessions", "identity.registration_requests",
                                   "platform.rate_limits", "audit.chain_heads"])
def test_app_api_cannot_read_secret_tables(app_ctx, table):
    async def check():
        async with app_ctx["db"].tx() as conn:
            with pytest.raises(asyncpg.InsufficientPrivilegeError):
                await conn.fetch(f"SELECT * FROM {table} LIMIT 1")
    run(check())


def test_secret_columns_not_readable(app_ctx):
    async def check():
        for sql in ("SELECT secret_hash FROM app.edge_devices", "SELECT code_hash FROM app.edge_pairing_tokens",
                    "SELECT device_secret_hash FROM app.edge_pairing_tokens", "SELECT match_code_hash FROM app.edge_pairing_tokens"):
            async with app_ctx["db"].tx() as conn:  # one transaction per check: an error aborts the transaction
                with pytest.raises(asyncpg.InsufficientPrivilegeError):
                    await conn.fetch(sql)
    run(check())


@pytest.mark.parametrize("role", ["app_platform", "app_eraser", "app_backup"])
def test_other_roles_cannot_call_definer_functions(admin_conn, role):
    """app_platform may execute ONLY the platform_adm super-admin definers (0015), its sole reach into data; app_eraser
    and app_backup may execute no SECURITY DEFINER function at all."""
    rows = run(admin_conn.fetch("""SELECT p.oid::regprocedure::text AS f, n.nspname AS schema
                                   FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
                                   WHERE p.prosecdef AND has_function_privilege($1, p.oid, 'EXECUTE')""", role))
    allowed = {"platform_adm"} if role == "app_platform" else set()
    assert [r["f"] for r in rows if r["schema"] not in allowed] == []
    if role == "app_platform":
        assert rows, "app_platform must be able to call the platform_adm super-admin definer functions"


def test_app_api_cannot_delete(app_ctx):
    async def check():
        async with app_ctx["db"].tx() as conn:
            with pytest.raises(asyncpg.InsufficientPrivilegeError):
                await conn.execute("DELETE FROM app.sites")
    run(check())


def test_role_seed_matches_contracts(admin_conn):
    rows = run(admin_conn.fetch("SELECT role_key, permission_key FROM catalog.role_permissions"))
    seeded: dict[str, set] = {}
    for r in rows:
        seeded.setdefault(r["role_key"], set()).add(r["permission_key"])
    assert seeded == {k: set(v) for k, v in P.ROLE_PERMISSIONS.items()}
    levels = {r["key"]: r["level"] for r in run(admin_conn.fetch("SELECT key, level FROM catalog.permissions"))}
    assert levels == P.LEVEL


def test_home_region_is_immutable(admin_conn):
    async def check():
        tid = await admin_conn.fetchval("""INSERT INTO platform.tenants (ref, name, country, home_region)
                                           VALUES ('T-IMMUTABLE1', 'x', 'IN', 'in-mum') RETURNING id""")
        with pytest.raises(asyncpg.CheckViolationError):
            await admin_conn.execute("UPDATE platform.tenants SET home_region = 'us-east' WHERE id = $1", tid)
    run(check())
