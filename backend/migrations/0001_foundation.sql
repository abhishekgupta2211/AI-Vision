-- 0001 foundation: schemas, tenant context functions, RLS helper (D-034, D-221). Runs as app_owner.
-- Header: expand

CREATE SCHEMA platform;
CREATE SCHEMA identity;
CREATE SCHEMA catalog;
CREATE SCHEMA app;
CREATE SCHEMA audit;
CREATE SCHEMA authn;

GRANT USAGE ON SCHEMA platform, identity, catalog, app, audit, authn TO app_api, app_worker, app_platform, app_eraser, app_backup, app_definer;
-- app_definer must own the SECURITY DEFINER functions it is given (proved in P0-1), which needs CREATE on authn and audit.
GRANT CREATE ON SCHEMA authn, audit TO app_definer;

-- Tenant context. Set per transaction with set_config(..., true); an unset value means "no tenant": RLS returns no rows.
CREATE FUNCTION app.tenant_id() RETURNS uuid LANGUAGE sql STABLE PARALLEL SAFE
AS $$ SELECT nullif(current_setting('app.tenant_id', true), '')::uuid $$;
CREATE FUNCTION app.user_id() RETURNS uuid LANGUAGE sql STABLE PARALLEL SAFE
AS $$ SELECT nullif(current_setting('app.user_id', true), '')::uuid $$;
GRANT EXECUTE ON FUNCTION app.tenant_id(), app.user_id() TO PUBLIC;

-- Every tenant table: RLS ENABLE + FORCE, one tenant policy for the runtime roles, a definer policy for app_definer.
CREATE FUNCTION platform.tenant_table(t regclass, key text DEFAULT 'tenant_id') RETURNS void LANGUAGE plpgsql AS $$
BEGIN
    EXECUTE format('ALTER TABLE %s ENABLE ROW LEVEL SECURITY', t);
    EXECUTE format('ALTER TABLE %s FORCE ROW LEVEL SECURITY', t);
    EXECUTE format('CREATE POLICY tenant_isolation ON %s TO app_api, app_worker USING (%I = app.tenant_id()) WITH CHECK (%I = app.tenant_id())', t, key, key);
    EXECUTE format('CREATE POLICY definer_all ON %s TO app_definer USING (true) WITH CHECK (true)', t);
END $$;

-- Global tables reached only through definer functions: RLS on, policy for app_definer only.
CREATE FUNCTION platform.definer_only_table(t regclass) RETURNS void LANGUAGE plpgsql AS $$
BEGIN
    EXECUTE format('ALTER TABLE %s ENABLE ROW LEVEL SECURITY', t);
    EXECUTE format('ALTER TABLE %s FORCE ROW LEVEL SECURITY', t);
    EXECUTE format('CREATE POLICY definer_all ON %s TO app_definer USING (true) WITH CHECK (true)', t);
END $$;

CREATE TABLE platform.rate_limits (
    key         text PRIMARY KEY,
    window_start timestamptz NOT NULL,
    hits        integer NOT NULL
);
SELECT platform.definer_only_table('platform.rate_limits');
GRANT SELECT, INSERT, UPDATE ON platform.rate_limits TO app_definer;
