-- 0015 super admin (platform operator console): admin identities, credentials+TOTP, opaque sessions, single-use tokens,
-- a platform audit log, and the SECURITY DEFINER surface the app_platform role reaches them through (D-035, D-044, P2).
-- Header: expand
--
-- Strict separation from tenants. The Super Admin process logs in as app_platform, which has USAGE on the schemas but
-- NO table grants and is RLS-bound (0001, bootstrap.sql), so it can touch nothing directly. Every capability is a
-- SECURITY DEFINER function in the new schema platform_adm, owned by app_definer (which holds the definer_all RLS policy
-- on every table), with EXECUTE granted only to app_platform. The read functions SELECT a fixed column allowlist of
-- platform.tenants plus aggregate counts (D-035): never a camera name, recorder host/IP, tenant user email, event
-- content or snapshot. The admin tables themselves are definer-only (platform.definer_only_table): RLS on, a policy for
-- app_definer alone, grants to app_definer only.
--
-- Suspension (D-044) is one UPDATE of platform.tenants here; the existing status/service_profile trigger (0010,
-- tenants_publish_epoch) bumps every camera's publish epoch, which tears viewers down, so this file adds no kick code.

-- ---------------------------------------------------------------------------------------------------------------
-- Schema for the admin definer surface. app_definer creates the functions (needs CREATE); app_platform calls them.

CREATE SCHEMA platform_adm;
GRANT USAGE ON SCHEMA platform_adm TO app_platform, app_definer;
GRANT CREATE ON SCHEMA platform_adm TO app_definer;

-- app_definer reads events for the overview counts (snapshots, last 24 h); it had no grant on app.events before.
GRANT SELECT ON app.events TO app_definer;

-- ---------------------------------------------------------------------------------------------------------------
-- Tables (all definer-only: reached only through the functions below).

CREATE TABLE platform.admin_users (
    id               uuid PRIMARY KEY DEFAULT uuidv7(),
    email            text NOT NULL CHECK (length(email) BETWEEN 3 AND 254),
    email_normalized text NOT NULL UNIQUE,
    display_name     text NOT NULL CHECK (length(display_name) BETWEEN 1 AND 120),
    status           text NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'disabled')),
    created_at       timestamptz NOT NULL DEFAULT now()
);
SELECT platform.definer_only_table('platform.admin_users');
GRANT SELECT, INSERT, UPDATE ON platform.admin_users TO app_definer;

CREATE TABLE platform.admin_credentials (
    admin_user_id uuid PRIMARY KEY REFERENCES platform.admin_users(id),
    password_hash text NOT NULL,
    totp_secret   bytea,
    created_at    timestamptz NOT NULL DEFAULT now(),
    updated_at    timestamptz NOT NULL DEFAULT now()
);
SELECT platform.definer_only_table('platform.admin_credentials');
GRANT SELECT, INSERT, UPDATE ON platform.admin_credentials TO app_definer;

CREATE TABLE platform.admin_sessions (
    id                  uuid PRIMARY KEY DEFAULT uuidv7(),
    token_hash          bytea NOT NULL UNIQUE,
    admin_user_id       uuid NOT NULL REFERENCES platform.admin_users(id),
    stage               text NOT NULL DEFAULT 'full' CHECK (stage IN ('enroll', 'full')),
    created_at          timestamptz NOT NULL DEFAULT now(),
    last_seen_at        timestamptz NOT NULL DEFAULT now(),
    idle_expires_at     timestamptz NOT NULL,
    absolute_expires_at timestamptz NOT NULL,
    reauth_at           timestamptz,
    revoked_at          timestamptz,
    ip                  inet,
    user_agent          text
);
CREATE INDEX admin_sessions_user ON platform.admin_sessions (admin_user_id) WHERE revoked_at IS NULL;
SELECT platform.definer_only_table('platform.admin_sessions');
GRANT SELECT, INSERT, UPDATE ON platform.admin_sessions TO app_definer;

CREATE TABLE platform.admin_tokens (
    id            uuid PRIMARY KEY DEFAULT uuidv7(),
    kind          text NOT NULL CHECK (kind IN ('activate', 'password_reset', 'totp_reset')),
    token_hash    bytea NOT NULL UNIQUE,
    admin_user_id uuid NOT NULL REFERENCES platform.admin_users(id),
    expires_at    timestamptz NOT NULL,
    consumed_at   timestamptz,
    created_at    timestamptz NOT NULL DEFAULT now()
);
SELECT platform.definer_only_table('platform.admin_tokens');
GRANT SELECT, INSERT, UPDATE ON platform.admin_tokens TO app_definer;

CREATE TABLE platform.admin_audit (
    id               uuid PRIMARY KEY DEFAULT uuidv7(),
    admin_user_id    uuid NOT NULL REFERENCES platform.admin_users(id),
    action           text NOT NULL CHECK (length(action) BETWEEN 1 AND 80),
    target_tenant_id uuid,
    details          jsonb NOT NULL DEFAULT '{}'::jsonb,
    ip               inet,
    created_at       timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX admin_audit_recent ON platform.admin_audit (created_at DESC);
CREATE INDEX admin_audit_tenant ON platform.admin_audit (target_tenant_id) WHERE target_tenant_id IS NOT NULL;
SELECT platform.definer_only_table('platform.admin_audit');
GRANT SELECT, INSERT ON platform.admin_audit TO app_definer;

-- ---------------------------------------------------------------------------------------------------------------
-- SECURITY DEFINER functions. Created as app_definer (the owner of every definer function; P0-1, 0006), so the ACLs at
-- the end are set by the owner (a non-owner's REVOKE FROM PUBLIC is a silent no-op). Errors raised with SQLSTATE P0001
-- carry a contract error code as the message (same convention as authn.*).

SET LOCAL ROLE app_definer;

-- Rate limiting for the admin login, on the shared fixed-window table. Callers prefix keys with 'adm:'.
CREATE FUNCTION platform_adm.admin_rate_hit(p_key text, p_window_s integer, p_max integer) RETURNS boolean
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

-- Create an admin and a single-use activation token (the caller passes the token_hash and TTL; the raw token is theirs).
CREATE FUNCTION platform_adm.admin_bootstrap(p_email text, p_email_normalized text, p_display_name text,
                                             p_token_hash bytea, p_ttl_s integer) RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE
    v_id uuid;
BEGIN
    INSERT INTO platform.admin_users (email, email_normalized, display_name)
    VALUES (p_email, p_email_normalized, p_display_name) RETURNING id INTO v_id;
    INSERT INTO platform.admin_tokens (kind, token_hash, admin_user_id, expires_at)
    VALUES ('activate', p_token_hash, v_id, now() + make_interval(secs => p_ttl_s));
    RETURN v_id;
END $$;

-- Consume an activation token and set the password. Idempotent on the credential row (re-activation replaces the hash).
CREATE FUNCTION platform_adm.admin_activate(p_token_hash bytea, p_password_hash text, p_display_name text) RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE
    tok platform.admin_tokens%ROWTYPE;
BEGIN
    SELECT * INTO tok FROM platform.admin_tokens WHERE token_hash = p_token_hash AND kind = 'activate' FOR UPDATE;
    IF NOT FOUND OR tok.expires_at < now() THEN
        RAISE EXCEPTION 'token_invalid' USING ERRCODE = 'P0001';
    END IF;
    IF tok.consumed_at IS NOT NULL THEN
        RAISE EXCEPTION 'already_used' USING ERRCODE = 'P0001';
    END IF;
    INSERT INTO platform.admin_credentials (admin_user_id, password_hash) VALUES (tok.admin_user_id, p_password_hash)
    ON CONFLICT (admin_user_id) DO UPDATE SET password_hash = EXCLUDED.password_hash, updated_at = now();
    UPDATE platform.admin_users SET display_name = coalesce(nullif(p_display_name, ''), display_name)
        WHERE id = tok.admin_user_id;
    UPDATE platform.admin_tokens SET consumed_at = now() WHERE id = tok.id;
    RETURN tok.admin_user_id;
END $$;

-- Store (or replace) the pending TOTP secret during enrolment.
CREATE FUNCTION platform_adm.admin_totp_set(p_admin_user_id uuid, p_totp_secret bytea) RETURNS void
LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
    UPDATE platform.admin_credentials SET totp_secret = p_totp_secret, updated_at = now() WHERE admin_user_id = p_admin_user_id
$$;

-- The TOTP secret of the admin behind a live session (confirm reads it to verify the first code).
CREATE FUNCTION platform_adm.admin_totp_secret_for_session(p_session_hash bytea)
RETURNS TABLE (r_admin_user_id uuid, r_totp_secret bytea)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
    SELECT c.admin_user_id, c.totp_secret
    FROM platform.admin_sessions s JOIN platform.admin_credentials c ON c.admin_user_id = s.admin_user_id
    WHERE s.token_hash = p_session_hash AND s.revoked_at IS NULL AND s.idle_expires_at > now() AND s.absolute_expires_at > now()
$$;

-- Promote an enrol-stage session to full (after the first TOTP code verifies) and mark it freshly re-authenticated.
CREATE FUNCTION platform_adm.admin_session_mark_full(p_session_hash bytea) RETURNS void
LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
    UPDATE platform.admin_sessions SET stage = 'full', reauth_at = now()
     WHERE token_hash = p_session_hash AND revoked_at IS NULL
$$;

-- Password and TOTP material for a login attempt (NULL password when the admin has not activated yet).
CREATE FUNCTION platform_adm.admin_login_lookup(p_email_normalized text)
RETURNS TABLE (r_admin_user_id uuid, r_password_hash text, r_totp_secret bytea, r_status text)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
    SELECT u.id, c.password_hash, c.totp_secret, u.status
    FROM platform.admin_users u LEFT JOIN platform.admin_credentials c ON c.admin_user_id = u.id
    WHERE u.email_normalized = p_email_normalized
$$;

CREATE FUNCTION platform_adm.admin_session_create(p_admin_user_id uuid, p_session_hash bytea, p_stage text,
                                                  p_idle_s integer, p_abs_s integer, p_ip inet, p_ua text) RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE
    v_status text; v_id uuid;
BEGIN
    SELECT status INTO v_status FROM platform.admin_users WHERE id = p_admin_user_id;
    IF v_status IS DISTINCT FROM 'active' THEN
        RAISE EXCEPTION 'invalid_credentials' USING ERRCODE = 'P0001';
    END IF;
    INSERT INTO platform.admin_sessions (token_hash, admin_user_id, stage, idle_expires_at, absolute_expires_at, reauth_at, ip, user_agent)
    VALUES (p_session_hash, p_admin_user_id, p_stage, now() + make_interval(secs => p_idle_s),
            now() + make_interval(secs => p_abs_s), now(), p_ip, left(p_ua, 400))
        RETURNING id INTO v_id;
    RETURN v_id;
END $$;

CREATE FUNCTION platform_adm.admin_session_resolve(p_session_hash bytea, p_idle_s integer)
RETURNS TABLE (r_session_id uuid, r_admin_user_id uuid, r_stage text, r_reauth_at timestamptz,
               r_email text, r_display_name text, r_status text, r_totp_enabled boolean)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE
    s platform.admin_sessions%ROWTYPE;
BEGIN
    SELECT * INTO s FROM platform.admin_sessions
    WHERE token_hash = p_session_hash AND revoked_at IS NULL AND idle_expires_at > now() AND absolute_expires_at > now();
    IF NOT FOUND THEN
        RETURN;
    END IF;
    IF s.last_seen_at < now() - interval '60 seconds' THEN  -- coalesce writes: at most one per minute per session
        UPDATE platform.admin_sessions SET last_seen_at = now(),
               idle_expires_at = least(now() + make_interval(secs => p_idle_s), absolute_expires_at)
        WHERE id = s.id;
    END IF;
    RETURN QUERY
    SELECT s.id, u.id, s.stage, s.reauth_at, u.email, u.display_name, u.status, (c.totp_secret IS NOT NULL)
    FROM platform.admin_users u LEFT JOIN platform.admin_credentials c ON c.admin_user_id = u.id
    WHERE u.id = s.admin_user_id AND u.status = 'active';
END $$;

CREATE FUNCTION platform_adm.admin_session_revoke(p_session_hash bytea) RETURNS void
LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
    UPDATE platform.admin_sessions SET revoked_at = now() WHERE token_hash = p_session_hash AND revoked_at IS NULL
$$;

CREATE FUNCTION platform_adm.admin_session_mark_reauth(p_session_hash bytea) RETURNS timestamptz
LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
    UPDATE platform.admin_sessions SET reauth_at = now()
     WHERE token_hash = p_session_hash AND revoked_at IS NULL AND stage = 'full' RETURNING reauth_at
$$;

CREATE FUNCTION platform_adm.admin_session_password_hash(p_session_hash bytea) RETURNS text
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
    SELECT c.password_hash FROM platform.admin_sessions s JOIN platform.admin_credentials c ON c.admin_user_id = s.admin_user_id
    WHERE s.token_hash = p_session_hash AND s.revoked_at IS NULL AND s.idle_expires_at > now() AND s.absolute_expires_at > now()
$$;

-- ---------------------------------------------------------------------------------------------------------------
-- Platform read surface: aggregate counts and the per-tenant column allowlist (D-035). NUMBERS and allowlisted tenant
-- columns only. Deliberately NOT selected: camera names, recorder hosts/ports/IPs, tenant user emails, event content,
-- snapshot bytes or keys.

CREATE FUNCTION platform_adm.admin_overview()
RETURNS TABLE (r_tenants_total bigint, r_tenants_active bigint, r_tenants_suspended bigint, r_tenants_closing_closed bigint,
               r_sites bigint, r_cameras bigint, r_edges_total bigint, r_edges_online bigint,
               r_users bigint, r_events_24h bigint, r_snapshots bigint)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
    SELECT
        (SELECT count(*) FROM platform.tenants),
        (SELECT count(*) FROM platform.tenants WHERE status = 'active'),
        (SELECT count(*) FROM platform.tenants WHERE status = 'suspended'),
        (SELECT count(*) FROM platform.tenants WHERE status IN ('closing', 'closed')),
        (SELECT count(*) FROM app.sites WHERE deleted_at IS NULL),
        (SELECT count(*) FROM app.camera_channels WHERE deleted_at IS NULL),
        (SELECT count(*) FROM app.edge_devices),
        (SELECT count(*) FROM app.edge_devices
            WHERE status = 'active' AND last_seen_at IS NOT NULL AND last_seen_at >= now() - make_interval(secs => 65)),
        (SELECT count(*) FROM identity.memberships),
        (SELECT count(*) FROM app.events WHERE occurred_at >= now() - interval '24 hours'),
        (SELECT count(*) FROM app.events WHERE snapshot_key IS NOT NULL)
$$;

CREATE FUNCTION platform_adm.admin_tenant_list()
RETURNS TABLE (r_id uuid, r_ref text, r_name text, r_country text, r_home_region text, r_status text, r_service_profile text,
               r_created_at timestamptz, r_site_count bigint, r_camera_count bigint, r_edge_count bigint, r_user_count bigint)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
    SELECT t.id, t.ref, t.name, t.country::text, t.home_region, t.status, t.service_profile, t.created_at,
           (SELECT count(*) FROM app.sites s WHERE s.tenant_id = t.id AND s.deleted_at IS NULL),
           (SELECT count(*) FROM app.camera_channels c WHERE c.tenant_id = t.id AND c.deleted_at IS NULL),
           (SELECT count(*) FROM app.edge_devices e WHERE e.tenant_id = t.id),
           (SELECT count(*) FROM identity.memberships m WHERE m.tenant_id = t.id)
    FROM platform.tenants t
    ORDER BY t.created_at
$$;

CREATE FUNCTION platform_adm.admin_tenant_get(p_tenant_id uuid)
RETURNS TABLE (r_id uuid, r_ref text, r_name text, r_country text, r_home_region text, r_status text, r_service_profile text,
               r_created_at timestamptz, r_site_count bigint, r_camera_count bigint, r_edge_count bigint, r_user_count bigint,
               r_event_count_24h bigint)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
    SELECT t.id, t.ref, t.name, t.country::text, t.home_region, t.status, t.service_profile, t.created_at,
           (SELECT count(*) FROM app.sites s WHERE s.tenant_id = t.id AND s.deleted_at IS NULL),
           (SELECT count(*) FROM app.camera_channels c WHERE c.tenant_id = t.id AND c.deleted_at IS NULL),
           (SELECT count(*) FROM app.edge_devices e WHERE e.tenant_id = t.id),
           (SELECT count(*) FROM identity.memberships m WHERE m.tenant_id = t.id),
           (SELECT count(*) FROM app.events ev WHERE ev.tenant_id = t.id AND ev.occurred_at >= now() - interval '24 hours')
    FROM platform.tenants t
    WHERE t.id = p_tenant_id
$$;

-- Suspend/activate (D-044). Validates the status+profile combo, writes one UPDATE (its trigger bumps publish epochs and
-- tears down viewers) and one platform audit row. Returns the new state.
CREATE FUNCTION platform_adm.admin_tenant_set_status(p_tenant_id uuid, p_new_status text, p_new_service_profile text,
                                                     p_reason text, p_admin_user_id uuid, p_ip inet)
RETURNS TABLE (r_status text, r_service_profile text)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE
    v_old platform.tenants%ROWTYPE; v_action text;
BEGIN
    IF NOT ((p_new_status = 'suspended' AND p_new_service_profile IN ('read_only', 'blocked'))
         OR (p_new_status = 'active' AND p_new_service_profile = 'full')) THEN
        RAISE EXCEPTION 'validation_failed' USING ERRCODE = 'P0001';
    END IF;
    SELECT * INTO v_old FROM platform.tenants WHERE id = p_tenant_id FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'not_found' USING ERRCODE = 'P0001';
    END IF;
    IF v_old.status NOT IN ('active', 'suspended') THEN  -- closing/closed lifecycle is handled elsewhere
        RAISE EXCEPTION 'conflict' USING ERRCODE = 'P0001';
    END IF;
    UPDATE platform.tenants SET status = p_new_status, service_profile = p_new_service_profile WHERE id = p_tenant_id;
    v_action := CASE WHEN p_new_status = 'suspended' THEN 'tenant.suspended' ELSE 'tenant.activated' END;
    INSERT INTO platform.admin_audit (admin_user_id, action, target_tenant_id, details, ip)
    VALUES (p_admin_user_id, v_action, p_tenant_id,
            jsonb_build_object('reason', p_reason, 'from_status', v_old.status, 'to_status', p_new_status,
                               'from_service_profile', v_old.service_profile, 'to_service_profile', p_new_service_profile), p_ip);
    RETURN QUERY SELECT p_new_status, p_new_service_profile;
END $$;

-- ---------------------------------------------------------------------------------------------------------------
-- ACLs, set by the owner (app_definer): no PUBLIC, EXECUTE for the Super Admin process role only.
DO $$
DECLARE f text;
BEGIN
    FOR f IN SELECT p.oid::regprocedure::text FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
             WHERE n.nspname = 'platform_adm'
    LOOP
        EXECUTE format('REVOKE ALL ON FUNCTION %s FROM PUBLIC', f);
        EXECUTE format('GRANT EXECUTE ON FUNCTION %s TO app_platform', f);
    END LOOP;
END $$;

SET LOCAL ROLE app_owner;
