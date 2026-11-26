-- Technobren AI Vision: database roles (D-034, D-095, D-221, D-222; docs/DATABASE_SCHEMA.md section 2).
-- Run once per cluster as a superuser. Contains no secrets: LOGIN roles get passwords separately from local
-- secret storage (never committed). No runtime role is SUPERUSER, and only app_backup may bypass RLS.

DO $$
DECLARE
    r record;
BEGIN
    FOR r IN SELECT * FROM (VALUES
        -- name,          login, bypassrls, purpose
        ('app_owner',     false, false, 'owns all schema objects'),
        ('app_migrator',  true,  false, 'runs migrations through SET ROLE app_owner'),
        ('app_definer',   false, false, 'owns SECURITY DEFINER functions; reaches tables only via definer_<cmd> policies'),
        ('app_api',       true,  false, 'tenant API and edge gateway'),
        ('app_worker',    true,  false, 'jobs, outbox relay, internal API'),
        ('app_platform',  true,  false, 'Super Admin process (column allowlist)'),
        ('app_backup',    true,  true,  'pg_dump/pg_restore (D-095 BYPASSRLS option)'),
        ('app_eraser',    true,  false, 'only role allowed to DELETE for expiry, customer delete and purge (D-222)')
    ) AS t(name, login, bypass, purpose)
    LOOP
        IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r.name) THEN
            EXECUTE format('CREATE ROLE %I %s NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION %s',
                           r.name, CASE WHEN r.login THEN 'LOGIN' ELSE 'NOLOGIN' END,
                           CASE WHEN r.bypass THEN 'BYPASSRLS' ELSE 'NOBYPASSRLS' END);
        END IF;
        EXECUTE format('COMMENT ON ROLE %I IS %L', r.name, r.purpose);
    END LOOP;
END
$$;

-- app_migrator acts as app_owner only by explicit SET ROLE (NOINHERIT above).
GRANT app_owner TO app_migrator;
-- Migrations (as app_owner) must be able to make app_definer the owner of SECURITY DEFINER functions.
-- PostgreSQL 16+ requires the SET option for ALTER ... OWNER TO; INHERIT FALSE means app_owner gains none of
-- app_definer's privileges or policies (proved in spike P0-1).
GRANT app_definer TO app_owner WITH INHERIT FALSE, SET TRUE;
