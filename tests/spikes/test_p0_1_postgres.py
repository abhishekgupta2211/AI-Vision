"""Spike P0-1: PostgreSQL 18.7 roles, RLS ENABLE+FORCE, definer policies, NULL-CHECK, uuidv7, dump/restore.

Runs a scratch cluster in .local\\pg\\p0-1 on 127.0.0.1:15432 (scram-sha-256, random passwords kept in .local).
Run: scripts\\aiv.ps1 heavy -Label P0-1 -- .local\\.venv\\Scripts\\python.exe -m pytest tests\\spikes\\test_p0_1_postgres.py -q
Writes docs\\evidence\\spikes\\P0-1.json.
"""
from __future__ import annotations

import asyncio
import json
import os
import secrets
import shutil
import subprocess
import uuid
from pathlib import Path

import asyncpg
import pytest

from evidence import ROOT, Evidence

PG = ROOT / ".tools" / "postgresql-18.7.0" / "bin"
BASE = ROOT / ".local" / "pg"
DATA = BASE / "p0-1"
LOG = BASE / "p0-1.log"
DUMP = BASE / "p0-1.dump"
SECRETS = BASE / "p0-1-secrets.json"
PORT = 15432
ROLES = ["app_migrator", "app_api", "app_worker", "app_platform", "app_backup", "app_eraser"]
TENANT_A = uuid.UUID("018f0000-0000-7000-8000-00000000000a")
TENANT_B = uuid.UUID("018f0000-0000-7000-8000-00000000000b")
EV = Evidence("P0-1", "Do PostgreSQL 18.7 roles, RLS ENABLE+FORCE, generated definer policies, NULL-safe CHECKs, uuidv7 and dump/restore behave as the isolation design requires?")


def run(*cmd: str, env: dict | None = None, check: bool = True) -> subprocess.CompletedProcess:
    e = dict(os.environ)
    if env:
        e.update(env)
    return subprocess.run([str(c) for c in cmd], capture_output=True, text=True, env=e, check=check)


def arun(coro):
    return asyncio.run(coro)


async def connect(user: str, db: str = "aiv_spike") -> asyncpg.Connection:
    return await asyncpg.connect(host="127.0.0.1", port=PORT, user=user, password=PW[user], database=db)


PW: dict[str, str] = {}


@pytest.fixture(scope="session", autouse=True)
def cluster():
    BASE.mkdir(parents=True, exist_ok=True)
    if DATA.exists():
        run(PG / "pg_ctl.exe", "-D", DATA, "stop", "-m", "fast", check=False)
        shutil.rmtree(DATA)
    PW.update({"aiv_admin": secrets.token_urlsafe(24), **{r: secrets.token_urlsafe(24) for r in ROLES}})
    SECRETS.write_text(json.dumps(PW), encoding="utf-8")  # .local is git-ignored
    pwfile = BASE / "p0-1-pw.txt"
    pwfile.write_text(PW["aiv_admin"], encoding="utf-8")
    r = run(PG / "initdb.exe", "-D", DATA, "-U", "aiv_admin", "--pwfile", pwfile, "--auth=scram-sha-256",
            "--locale-provider=builtin", "--builtin-locale=C.UTF-8", "-E", "UTF8")
    pwfile.unlink()
    conf = DATA / "postgresql.conf"
    conf.write_text(conf.read_text(encoding="utf-8") + "\n# Phase 0 spike settings\nlisten_addresses = '127.0.0.1'\nport = 15432\n"
                    "shared_buffers = '64MB'\nmax_connections = 20\nmin_wal_size = '32MB'\nmax_wal_size = '128MB'\n", encoding="utf-8")
    # pg_ctl start leaves postgres running in the background; on Windows it would inherit captured pipes and the call
    # would never return, so start it with no pipes (server output goes to the -l log file)
    subprocess.run([str(PG / "pg_ctl.exe"), "-D", str(DATA), "-l", str(LOG), "-w", "-t", "60", "start"],
                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
    EV.doc["env"]["postgres"] = run(PG / "postgres.exe", "--version").stdout.strip()
    EV.doc["env"]["initdb"] = "initdb " + EV.doc["env"]["postgres"].split()[-1]  # the banner line names the Windows account; never record it
    try:
        yield
    finally:
        run(PG / "pg_ctl.exe", "-D", DATA, "stop", "-m", "fast", check=False)
        size = sum(p.stat().st_size for p in DATA.rglob("*") if p.is_file())
        EV.doc["measurements"]["data_dir_mb"] = round(size / 1e6, 1)
        EV.doc["measurements"]["dump_bytes"] = DUMP.stat().st_size if DUMP.exists() else None
        EV.doc["simulated"] = []
        EV.doc["notes"] = "Scratch cluster only; passwords random and kept in git-ignored .local; server stopped after the run."
        path = EV.write("PASS-LOCAL", "PostgreSQL 18.7 enforces the tenant isolation design on this PC: RLS ENABLE+FORCE binds even the owner, "
                        "no tenant context returns zero rows, definer functions see nothing without a generated policy, the corrected CHECK rejects (NULL, NULL), "
                        "uuidv7 works and app_backup dump/restore round-trips.")
        print(f"evidence -> {path}")


def test_setup_roles_and_schema():
    async def go():
        su = await connect("aiv_admin", "postgres")
        await su.execute("CREATE DATABASE aiv_spike")
        await su.close()
        su = await connect("aiv_admin")
        await su.execute((ROOT / "infrastructure" / "db" / "bootstrap.sql").read_text(encoding="utf-8"))
        for r in ROLES:
            await su.execute(await su.fetchval("SELECT format('ALTER ROLE %I PASSWORD %L', $1::text, $2::text)", r, PW[r]))
        await su.execute("GRANT CREATE, CONNECT ON DATABASE aiv_spike TO app_owner; REVOKE CREATE ON SCHEMA public FROM PUBLIC;")
        roles = await su.fetch("SELECT rolname, rolsuper, rolbypassrls, rolcanlogin FROM pg_roles WHERE rolname LIKE 'app\\_%' ORDER BY 1")
        loc = await su.fetchrow("SELECT datlocprovider, datlocale FROM pg_database WHERE datname = current_database()")
        await su.close()
        # schema built by app_migrator acting as app_owner
        m = await connect("app_migrator")
        await m.execute("""
SET ROLE app_owner;
CREATE SCHEMA app;
CREATE FUNCTION app.tenant_id() RETURNS uuid LANGUAGE sql STABLE AS $$ SELECT nullif(current_setting('app.tenant_id', true), '')::uuid $$;
CREATE TABLE app.cameras (tenant_id uuid NOT NULL, id uuid NOT NULL DEFAULT uuidv7(), name text NOT NULL, PRIMARY KEY (tenant_id, id));
ALTER TABLE app.cameras ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.cameras FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON app.cameras FOR ALL TO app_api, app_worker, app_owner
    USING (tenant_id = (SELECT app.tenant_id())) WITH CHECK (tenant_id = (SELECT app.tenant_id()));
GRANT USAGE ON SCHEMA app TO app_api, app_worker, app_definer, app_backup;
GRANT SELECT, INSERT, UPDATE ON app.cameras TO app_api, app_worker;
GRANT SELECT ON app.cameras TO app_definer, app_backup;
CREATE SCHEMA authn;  -- definer functions only (docs/DATABASE_SCHEMA.md); app_definer may create here and nowhere else
GRANT USAGE, CREATE ON SCHEMA authn TO app_definer;
GRANT USAGE ON SCHEMA authn TO app_api;
CREATE FUNCTION authn.count_cameras_definer() RETURNS bigint LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, app
    AS $$ SELECT count(*) FROM app.cameras $$;
ALTER FUNCTION authn.count_cameras_definer() OWNER TO app_definer;
REVOKE ALL ON FUNCTION authn.count_cameras_definer() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION authn.count_cameras_definer() TO app_api;
CREATE TABLE app.recoveries_naive (id uuid PRIMARY KEY DEFAULT uuidv7(), approver_1 uuid, approver_2 uuid, CHECK (approver_1 <> approver_2));
CREATE TABLE app.recoveries_fixed (id uuid PRIMARY KEY DEFAULT uuidv7(), approver_1 uuid, approver_2 uuid,
    CHECK (approver_1 IS NOT NULL AND approver_2 IS NOT NULL AND approver_1 <> approver_2));
GRANT SELECT ON ALL TABLES IN SCHEMA app TO app_backup;  -- backup role reads every table (D-095)
""")
        await m.close()
        return roles, loc
    roles, loc = arun(go())
    runtime_bad = [r["rolname"] for r in roles if r["rolsuper"] or (r["rolbypassrls"] and r["rolname"] != "app_backup")]
    assert EV.proof("8 roles created, no runtime superuser, only app_backup bypasses RLS",
                    len(roles) == 8 and not runtime_bad, json.dumps([dict(r) for r in roles]))
    assert EV.proof("database uses builtin C.UTF-8 locale provider", loc["datlocprovider"] in ("b", b"b") and loc["datlocale"] == "C.UTF-8", str(dict(loc)))


def test_force_rls_binds_owner_and_no_context_is_empty():
    async def go():
        m = await connect("app_migrator")
        await m.execute("SET ROLE app_owner")
        for t, names in ((TENANT_A, ["a-cam-1", "a-cam-2"]), (TENANT_B, ["b-cam-1"])):
            async with m.transaction():
                await m.execute("SELECT set_config('app.tenant_id', $1, true)", str(t))
                for n in names:
                    await m.execute("INSERT INTO app.cameras (tenant_id, name) VALUES ($1, $2)", t, n)
        no_ctx = await m.fetchval("SELECT count(*) FROM app.cameras")
        async with m.transaction():
            await m.execute("SELECT set_config('app.tenant_id', $1, true)", str(TENANT_A))
            owner_a = await m.fetchval("SELECT count(*) FROM app.cameras")
        cross = None
        try:
            async with m.transaction():
                await m.execute("SELECT set_config('app.tenant_id', $1, true)", str(TENANT_A))
                await m.execute("INSERT INTO app.cameras (tenant_id, name) VALUES ($1, 'x')", TENANT_B)
        except asyncpg.exceptions.InsufficientPrivilegeError as e:
            cross = type(e).__name__
        await m.close()
        return no_ctx, owner_a, cross
    no_ctx, owner_a, cross = arun(go())
    assert EV.proof("FORCE RLS binds the table owner: no context sees 0 rows", no_ctx == 0, f"owner without context: {no_ctx} rows")
    assert EV.proof("owner with tenant A context sees only tenant A rows", owner_a == 2, f"{owner_a} rows")
    assert EV.proof("cross-tenant insert rejected by WITH CHECK", cross is not None, str(cross))


def test_app_api_isolation_and_transaction_local_context():
    async def go():
        c = await connect("app_api")
        none = await c.fetchval("SELECT count(*) FROM app.cameras")
        async with c.transaction():
            await c.execute("SELECT set_config('app.tenant_id', $1, true)", str(TENANT_B))
            b = await c.fetch("SELECT name FROM app.cameras")
        after = await c.fetchval("SELECT count(*) FROM app.cameras")
        bypass = None
        try:
            await c.execute("SET row_security = off")
            await c.fetchval("SELECT count(*) FROM app.cameras")
        except asyncpg.PostgresError as e:
            bypass = type(e).__name__
        await c.close()
        return none, [r["name"] for r in b], after, bypass
    none, b, after, bypass = arun(go())
    assert EV.proof("app_api without context sees 0 rows", none == 0, f"{none}")
    assert EV.proof("app_api with tenant B context sees only tenant B rows", b == ["b-cam-1"], f"{b}")
    assert EV.proof("set_config(..., true) is transaction-local", after == 0, f"after commit: {after} rows")
    assert EV.proof("app_api cannot switch RLS off", bypass is not None, f"row_security=off -> {bypass}")


def test_definer_without_policy_reads_zero_then_generated_policy_allows():
    async def go():
        c = await connect("app_api")
        async with c.transaction():
            await c.execute("SELECT set_config('app.tenant_id', $1, true)", str(TENANT_A))
            before = await c.fetchval("SELECT authn.count_cameras_definer()")
        m = await connect("app_migrator")
        await m.execute("SET ROLE app_owner; CREATE POLICY definer_select ON app.cameras FOR SELECT TO app_definer USING (true);")
        await m.close()
        async with c.transaction():
            await c.execute("SELECT set_config('app.tenant_id', $1, true)", str(TENANT_A))
            after = await c.fetchval("SELECT authn.count_cameras_definer()")
        await c.close()
        return before, after
    before, after = arun(go())
    assert EV.proof("SECURITY DEFINER function owned by app_definer (NOBYPASSRLS) reads 0 rows without a definer policy", before == 0, f"{before}")
    assert EV.proof("after the generated definer_select policy it reads the rows it is meant to (all 3)", after == 3, f"{after}")


def test_null_safe_check():
    async def go():
        m = await connect("app_migrator")
        await m.execute("SET ROLE app_owner")
        await m.execute("INSERT INTO app.recoveries_naive (approver_1, approver_2) VALUES (NULL, NULL)")
        naive = await m.fetchval("SELECT count(*) FROM app.recoveries_naive")
        fixed = None
        try:
            await m.execute("INSERT INTO app.recoveries_fixed (approver_1, approver_2) VALUES (NULL, NULL)")
        except asyncpg.exceptions.CheckViolationError as e:
            fixed = type(e).__name__
        await m.close()
        return naive, fixed
    naive, fixed = arun(go())
    assert EV.proof("naive CHECK (a <> b) accepts (NULL, NULL): the flaw the review found", naive == 1, f"rows {naive}")
    assert EV.proof("corrected CHECK rejects (NULL, NULL)", fixed == "CheckViolationError", f"{fixed}")


def test_uuidv7():
    async def go():
        c = await connect("app_api")
        rows = await c.fetch("SELECT uuidv7() AS u FROM generate_series(1, 2000)")
        ver = await c.fetchval("SELECT uuid_extract_version(uuidv7())")
        ts = await c.fetchval("SELECT extract(epoch FROM now() - uuid_extract_timestamp(uuidv7()))")
        await c.close()
        return [r["u"] for r in rows], ver, ts
    us, ver, ts = arun(go())
    assert EV.proof("uuidv7() is version 7, time-based and monotonic within a session",
                    ver == 7 and us == sorted(us) and len(set(us)) == 2000 and abs(float(ts)) < 5, f"version {ver}, 2000 unique sorted values, timestamp skew {float(ts):.3f} s")


def test_backup_dump_and_restore_round_trip():
    env_b = {"PGPASSWORD": PW["app_backup"]}
    r = run(PG / "pg_dump.exe", "-h", "127.0.0.1", "-p", PORT, "-U", "app_backup", "-Fc", "-f", DUMP, "aiv_spike", env=env_b, check=False)
    denied = run(PG / "pg_dump.exe", "-h", "127.0.0.1", "-p", PORT, "-U", "app_api", "-Fc", "-f", BASE / "p0-1-denied.dump", "aiv_spike",
                 env={"PGPASSWORD": PW["app_api"]}, check=False)
    (BASE / "p0-1-denied.dump").unlink(missing_ok=True)

    async def mk():
        su = await connect("aiv_admin", "postgres")
        await su.execute("CREATE DATABASE aiv_restore")
        await su.close()
    arun(mk())
    rr = run(PG / "pg_restore.exe", "-h", "127.0.0.1", "-p", PORT, "-U", "aiv_admin", "-d", "aiv_restore", DUMP, env={"PGPASSWORD": PW["aiv_admin"]}, check=False)

    async def counts():
        out = {}
        for db in ("aiv_spike", "aiv_restore"):
            c = await connect("app_backup", db)
            out[db] = await c.fetchval("SELECT (SELECT count(*) FROM app.cameras) * 1000 + (SELECT count(*) FROM app.recoveries_naive)")
            out[db + "_policies"] = await c.fetchval("SELECT count(*) FROM pg_policies WHERE schemaname = 'app'")
            out[db + "_force"] = await c.fetchval("SELECT relforcerowsecurity FROM pg_class WHERE oid = 'app.cameras'::regclass")
            await c.close()
        return out
    c = arun(counts())
    assert EV.proof("app_backup (BYPASSRLS, D-095) can pg_dump -Fc", r.returncode == 0 and DUMP.exists(), (r.stderr or "ok").strip()[:200])
    assert EV.proof("app_api cannot dump RLS-protected data", denied.returncode != 0, (denied.stderr or "").strip().splitlines()[-1][:200] if denied.stderr else "")
    assert EV.proof("pg_restore round trip keeps rows, policies and FORCE RLS",
                    rr.returncode == 0 and c["aiv_spike"] == c["aiv_restore"] and c["aiv_spike_policies"] == c["aiv_restore_policies"] and c["aiv_restore_force"] is True,
                    json.dumps(c))
