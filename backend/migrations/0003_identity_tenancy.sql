-- 0003 identity and tenancy: tenants, users, credentials, memberships, companies, sites, sessions, registration.
-- D-018, D-020, D-036, D-077, D-078, D-223. Header: expand
-- Rules: tenant tables are RLS ENABLE+FORCE with a tenant policy; identity tables that hold secrets are reachable only
-- through SECURITY DEFINER functions owned by app_definer (EXECUTE revoked from PUBLIC, granted per role).

CREATE TABLE platform.tenants (
    id              uuid PRIMARY KEY DEFAULT uuidv7(),
    ref             text NOT NULL UNIQUE CHECK (ref ~ '^T-[0-9A-Z]{10}$'),
    name            text NOT NULL CHECK (length(name) BETWEEN 1 AND 160),
    country         char(2) NOT NULL CHECK (country ~ '^[A-Z]{2}$'),
    home_region     text NOT NULL REFERENCES catalog.regions(key),
    status          text NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'suspended', 'closing', 'closed')),
    service_profile text NOT NULL DEFAULT 'full' CHECK (service_profile IN ('full', 'limited', 'paused', 'read_only', 'blocked', 'closing', 'closed')),
    created_at      timestamptz NOT NULL DEFAULT now(),
    UNIQUE (id, home_region)
);
SELECT platform.tenant_table('platform.tenants', 'id');
GRANT SELECT ON platform.tenants TO app_api, app_worker;
GRANT SELECT, INSERT, UPDATE ON platform.tenants TO app_definer;

-- D-036: home_region is immutable
CREATE FUNCTION platform.tenants_home_region_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.home_region IS DISTINCT FROM OLD.home_region THEN
        RAISE EXCEPTION 'home_region is immutable' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER tenants_home_region_immutable BEFORE UPDATE ON platform.tenants
    FOR EACH ROW EXECUTE FUNCTION platform.tenants_home_region_immutable();

CREATE TABLE identity.users (
    id               uuid PRIMARY KEY DEFAULT uuidv7(),
    email            text NOT NULL CHECK (length(email) BETWEEN 3 AND 254),
    email_normalized text NOT NULL UNIQUE,
    display_name     text NOT NULL CHECK (length(display_name) BETWEEN 1 AND 120),
    locale           text NOT NULL DEFAULT 'en',
    status           text NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'disabled')),
    created_at       timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE identity.user_credentials (
    user_id       uuid PRIMARY KEY REFERENCES identity.users(id),
    password_hash text NOT NULL,
    updated_at    timestamptz NOT NULL DEFAULT now()
);
SELECT platform.definer_only_table('identity.user_credentials');
GRANT SELECT, INSERT, UPDATE ON identity.user_credentials TO app_definer;

CREATE TABLE identity.memberships (
    tenant_id  uuid NOT NULL REFERENCES platform.tenants(id),
    id         uuid NOT NULL DEFAULT uuidv7(),
    user_id    uuid NOT NULL REFERENCES identity.users(id),
    role_key   text NOT NULL REFERENCES catalog.roles(key),
    scope_mode text NOT NULL DEFAULT 'all' CHECK (scope_mode IN ('all', 'sites', 'cameras')),
    status     text NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'disabled')),
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id),
    UNIQUE (tenant_id, user_id)
);
SELECT platform.tenant_table('identity.memberships');
GRANT SELECT ON identity.memberships TO app_api, app_worker;
GRANT SELECT, INSERT, UPDATE ON identity.memberships TO app_definer;

-- Users are global; a tenant sees only the users who are its members.
ALTER TABLE identity.users ENABLE ROW LEVEL SECURITY;
ALTER TABLE identity.users FORCE ROW LEVEL SECURITY;
CREATE POLICY members_of_tenant ON identity.users TO app_api, app_worker
    USING (id IN (SELECT m.user_id FROM identity.memberships m WHERE m.tenant_id = app.tenant_id()));
CREATE POLICY definer_all ON identity.users TO app_definer USING (true) WITH CHECK (true);
GRANT SELECT (id, email, display_name, locale, status, created_at) ON identity.users TO app_api, app_worker;
GRANT SELECT, INSERT, UPDATE ON identity.users TO app_definer;

CREATE TABLE app.companies (
    tenant_id  uuid NOT NULL REFERENCES platform.tenants(id),
    id         uuid NOT NULL DEFAULT uuidv7(),
    name       text NOT NULL CHECK (length(name) BETWEEN 1 AND 160),
    is_default boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
);
CREATE UNIQUE INDEX companies_one_default ON app.companies (tenant_id) WHERE is_default;
SELECT platform.tenant_table('app.companies');
GRANT SELECT, UPDATE (name) ON app.companies TO app_api;
GRANT SELECT ON app.companies TO app_worker;
GRANT SELECT, INSERT ON app.companies TO app_definer;

CREATE TABLE app.sites (
    tenant_id  uuid NOT NULL,
    id         uuid NOT NULL DEFAULT uuidv7(),
    company_id uuid NOT NULL,
    name       text NOT NULL CHECK (length(name) BETWEEN 1 AND 120),
    country    char(2) NOT NULL CHECK (country ~ '^[A-Z]{2}$'),
    timezone   text NOT NULL CHECK (length(timezone) BETWEEN 1 AND 64),
    address    text CHECK (address IS NULL OR length(address) <= 500),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    deleted_at timestamptz,
    PRIMARY KEY (tenant_id, id),
    FOREIGN KEY (tenant_id, company_id) REFERENCES app.companies (tenant_id, id)
);
CREATE UNIQUE INDEX sites_name_unique ON app.sites (tenant_id, lower(name)) WHERE deleted_at IS NULL;
SELECT platform.tenant_table('app.sites');
GRANT SELECT, INSERT, UPDATE (name, country, timezone, address, updated_at, deleted_at) ON app.sites TO app_api;
GRANT SELECT ON app.sites TO app_worker, app_definer;

-- Scope mode 'sites': the sites a membership may see (D-020, D-022)
CREATE TABLE identity.membership_sites (
    tenant_id     uuid NOT NULL,
    membership_id uuid NOT NULL,
    site_id       uuid NOT NULL,
    PRIMARY KEY (tenant_id, membership_id, site_id),
    FOREIGN KEY (tenant_id, membership_id) REFERENCES identity.memberships (tenant_id, id),
    FOREIGN KEY (tenant_id, site_id) REFERENCES app.sites (tenant_id, id)
);
SELECT platform.tenant_table('identity.membership_sites');
GRANT SELECT ON identity.membership_sites TO app_api, app_worker;
GRANT SELECT, INSERT ON identity.membership_sites TO app_definer;

CREATE TABLE identity.registration_requests (
    id               uuid PRIMARY KEY DEFAULT uuidv7(),
    email            text NOT NULL,
    email_normalized text NOT NULL,
    company_name     text NOT NULL CHECK (length(company_name) BETWEEN 1 AND 160),
    country          char(2) NOT NULL CHECK (country ~ '^[A-Z]{2}$'),
    home_region      text NOT NULL REFERENCES catalog.regions(key),
    token_hash       bytea NOT NULL UNIQUE,
    created_at       timestamptz NOT NULL DEFAULT now(),
    expires_at       timestamptz NOT NULL,
    consumed_at      timestamptz
);
CREATE INDEX registration_requests_email ON identity.registration_requests (email_normalized) WHERE consumed_at IS NULL;
SELECT platform.definer_only_table('identity.registration_requests');
GRANT SELECT, INSERT, UPDATE ON identity.registration_requests TO app_definer;

CREATE TABLE identity.sessions (
    id                  uuid PRIMARY KEY DEFAULT uuidv7(),
    token_hash          bytea NOT NULL UNIQUE,
    user_id             uuid NOT NULL REFERENCES identity.users(id),
    tenant_id           uuid NOT NULL,
    membership_id       uuid NOT NULL,
    created_at          timestamptz NOT NULL DEFAULT now(),
    last_seen_at        timestamptz NOT NULL DEFAULT now(),
    idle_expires_at     timestamptz NOT NULL,
    absolute_expires_at timestamptz NOT NULL,
    reauth_at           timestamptz,
    revoked_at          timestamptz,
    ip                  inet,
    user_agent          text,
    FOREIGN KEY (tenant_id, membership_id) REFERENCES identity.memberships (tenant_id, id)
);
CREATE INDEX sessions_user ON identity.sessions (user_id) WHERE revoked_at IS NULL;
SELECT platform.definer_only_table('identity.sessions');
GRANT SELECT, INSERT, UPDATE ON identity.sessions TO app_definer;

-- ---------------------------------------------------------------------------------------------------------------
-- Definer functions. Errors raised with SQLSTATE P0001 carry a contract error code as the message.

CREATE FUNCTION authn.rate_hit(p_key text, p_window_s integer, p_max integer) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE
    v_hits integer;
BEGIN
    INSERT INTO platform.rate_limits AS r (key, window_start, hits) VALUES (p_key, now(), 1)
    ON CONFLICT (key) DO UPDATE SET
        hits = CASE WHEN r.window_start < now() - make_interval(secs => p_window_s) THEN 1 ELSE r.hits + 1 END,
        window_start = CASE WHEN r.window_start < now() - make_interval(secs => p_window_s) THEN now() ELSE r.window_start END
    RETURNING hits INTO v_hits;
    RETURN v_hits <= p_max;
END $$;

CREATE FUNCTION authn.email_registered(p_email_normalized text) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
    SELECT EXISTS (SELECT 1 FROM identity.users WHERE email_normalized = p_email_normalized)
$$;

CREATE FUNCTION authn.registration_create(p_email text, p_email_normalized text, p_company text, p_country text,
                                          p_region text, p_token_hash bytea, p_ttl_s integer) RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE
    v_id uuid;
BEGIN
    IF NOT EXISTS (SELECT 1 FROM catalog.regions WHERE key = p_region AND signup_enabled) THEN
        RAISE EXCEPTION 'invalid_reference' USING ERRCODE = 'P0001';
    END IF;
    INSERT INTO identity.registration_requests (email, email_normalized, company_name, country, home_region, token_hash, expires_at)
    VALUES (p_email, p_email_normalized, p_company, p_country, p_region, p_token_hash, now() + make_interval(secs => p_ttl_s))
    RETURNING id INTO v_id;
    RETURN v_id;
END $$;

CREATE FUNCTION authn.registration_complete(p_token_hash bytea, p_password_hash text, p_display_name text,
                                            p_session_hash bytea, p_idle_s integer, p_abs_s integer, p_ip inet, p_ua text)
RETURNS TABLE (r_tenant_id uuid, r_user_id uuid, r_membership_id uuid, r_session_id uuid)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE
    req identity.registration_requests%ROWTYPE;
    v_tenant uuid; v_user uuid; v_membership uuid; v_session uuid; v_ref text;
BEGIN
    SELECT * INTO req FROM identity.registration_requests WHERE token_hash = p_token_hash FOR UPDATE;
    IF NOT FOUND OR req.expires_at < now() THEN
        RAISE EXCEPTION 'token_invalid' USING ERRCODE = 'P0001';
    END IF;
    IF req.consumed_at IS NOT NULL OR EXISTS (SELECT 1 FROM identity.users WHERE email_normalized = req.email_normalized) THEN
        RAISE EXCEPTION 'already_used' USING ERRCODE = 'P0001';
    END IF;
    LOOP
        v_ref := 'T-' || upper(substr(replace(gen_random_uuid()::text, '-', ''), 1, 10));
        EXIT WHEN NOT EXISTS (SELECT 1 FROM platform.tenants WHERE ref = v_ref);
    END LOOP;
    INSERT INTO platform.tenants (ref, name, country, home_region) VALUES (v_ref, req.company_name, req.country, req.home_region)
        RETURNING id INTO v_tenant;
    INSERT INTO app.companies (tenant_id, name, is_default) VALUES (v_tenant, req.company_name, true);
    INSERT INTO identity.users (email, email_normalized, display_name) VALUES (req.email, req.email_normalized, p_display_name)
        RETURNING id INTO v_user;
    INSERT INTO identity.user_credentials (user_id, password_hash) VALUES (v_user, p_password_hash);
    INSERT INTO identity.memberships (tenant_id, user_id, role_key, scope_mode) VALUES (v_tenant, v_user, 'company_admin', 'all')
        RETURNING id INTO v_membership;
    INSERT INTO identity.sessions (token_hash, user_id, tenant_id, membership_id, idle_expires_at, absolute_expires_at, reauth_at, ip, user_agent)
    VALUES (p_session_hash, v_user, v_tenant, v_membership, now() + make_interval(secs => p_idle_s),
            now() + make_interval(secs => p_abs_s), now(), p_ip, left(p_ua, 400))
        RETURNING id INTO v_session;
    UPDATE identity.registration_requests SET consumed_at = now()
        WHERE email_normalized = req.email_normalized AND consumed_at IS NULL;
    RETURN QUERY SELECT v_tenant, v_user, v_membership, v_session;
END $$;

CREATE FUNCTION authn.login_lookup(p_email_normalized text) RETURNS TABLE (r_user_id uuid, r_password_hash text)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
    SELECT u.id, c.password_hash FROM identity.users u JOIN identity.user_credentials c ON c.user_id = u.id
    WHERE u.email_normalized = p_email_normalized AND u.status = 'active'
$$;

CREATE FUNCTION authn.session_create(p_user_id uuid, p_session_hash bytea, p_idle_s integer, p_abs_s integer,
                                     p_ip inet, p_ua text, p_tenant_id uuid DEFAULT NULL)
RETURNS TABLE (r_session_id uuid, r_tenant_id uuid)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE
    m identity.memberships%ROWTYPE; v_session uuid;
BEGIN
    SELECT mm.* INTO m FROM identity.memberships mm JOIN platform.tenants t ON t.id = mm.tenant_id
    WHERE mm.user_id = p_user_id AND mm.status = 'active' AND t.status IN ('active', 'suspended')
      AND (p_tenant_id IS NULL OR mm.tenant_id = p_tenant_id)
    ORDER BY mm.created_at LIMIT 1;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'invalid_credentials' USING ERRCODE = 'P0001';
    END IF;
    INSERT INTO identity.sessions (token_hash, user_id, tenant_id, membership_id, idle_expires_at, absolute_expires_at, reauth_at, ip, user_agent)
    VALUES (p_session_hash, p_user_id, m.tenant_id, m.id, now() + make_interval(secs => p_idle_s),
            now() + make_interval(secs => p_abs_s), now(), p_ip, left(p_ua, 400))
        RETURNING id INTO v_session;
    RETURN QUERY SELECT v_session, m.tenant_id;
END $$;

CREATE FUNCTION authn.session_resolve(p_session_hash bytea, p_idle_s integer)
RETURNS TABLE (r_session_id uuid, r_user_id uuid, r_tenant_id uuid, r_membership_id uuid, r_role_key text, r_scope_mode text,
               r_reauth_at timestamptz, r_email text, r_display_name text, r_tenant_name text, r_tenant_ref text,
               r_tenant_status text, r_site_ids uuid[])
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE
    s identity.sessions%ROWTYPE;
BEGIN
    SELECT * INTO s FROM identity.sessions
    WHERE token_hash = p_session_hash AND revoked_at IS NULL AND idle_expires_at > now() AND absolute_expires_at > now();
    IF NOT FOUND THEN
        RETURN;
    END IF;
    IF s.last_seen_at < now() - interval '60 seconds' THEN  -- coalesce writes: at most one per minute per session
        UPDATE identity.sessions SET last_seen_at = now(),
               idle_expires_at = least(now() + make_interval(secs => p_idle_s), absolute_expires_at)
        WHERE id = s.id;
    END IF;
    RETURN QUERY
    SELECT s.id, u.id, t.id, m.id, m.role_key, m.scope_mode, s.reauth_at, u.email, u.display_name, t.name, t.ref, t.status,
           CASE WHEN m.scope_mode = 'sites'
                THEN coalesce((SELECT array_agg(ms.site_id) FROM identity.membership_sites ms
                               WHERE ms.tenant_id = m.tenant_id AND ms.membership_id = m.id), '{}'::uuid[])
                ELSE NULL END
    FROM identity.memberships m
    JOIN identity.users u ON u.id = m.user_id
    JOIN platform.tenants t ON t.id = m.tenant_id
    WHERE m.tenant_id = s.tenant_id AND m.id = s.membership_id AND m.status = 'active' AND u.status = 'active'
      AND t.status IN ('active', 'suspended');
END $$;

CREATE FUNCTION authn.session_revoke(p_session_hash bytea) RETURNS void
LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
    UPDATE identity.sessions SET revoked_at = now() WHERE token_hash = p_session_hash AND revoked_at IS NULL
$$;

CREATE FUNCTION authn.session_password_hash(p_session_hash bytea) RETURNS text
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
    SELECT c.password_hash FROM identity.sessions s JOIN identity.user_credentials c ON c.user_id = s.user_id
    WHERE s.token_hash = p_session_hash AND s.revoked_at IS NULL AND s.idle_expires_at > now() AND s.absolute_expires_at > now()
$$;

CREATE FUNCTION authn.session_mark_reauth(p_session_hash bytea) RETURNS timestamptz
LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
    UPDATE identity.sessions SET reauth_at = now() WHERE token_hash = p_session_hash AND revoked_at IS NULL RETURNING reauth_at
$$;

DO $$
DECLARE f text;
BEGIN
    FOR f IN SELECT p.oid::regprocedure::text FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace WHERE n.nspname = 'authn'
    LOOP
        EXECUTE format('ALTER FUNCTION %s OWNER TO app_definer', f);
        EXECUTE format('REVOKE ALL ON FUNCTION %s FROM PUBLIC', f);
        EXECUTE format('GRANT EXECUTE ON FUNCTION %s TO app_api', f);
    END LOOP;
END $$;
