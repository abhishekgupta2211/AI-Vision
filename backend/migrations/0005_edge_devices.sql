-- 0005 edge devices, pairing, recorders and camera channels (D-019, D-122, D-129, D-134). Header: expand
-- Interim identity (no third-party crypto approved yet): the edge creates a random 256-bit device secret and sends only
-- its SHA-256 at pairing; afterwards it proves possession by presenting the secret over TLS. The cloud never stores or
-- returns the secret. P-256 proof of possession (D-134) replaces this once the cryptography package is approved.

CREATE TABLE app.edge_devices (
    tenant_id      uuid NOT NULL,
    id             uuid NOT NULL DEFAULT uuidv7(),
    site_id        uuid NOT NULL,
    name           text NOT NULL CHECK (length(name) BETWEEN 1 AND 120),
    status         text NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'revoked')),
    secret_hash    bytea NOT NULL,
    hostname       text CHECK (hostname IS NULL OR length(hostname) <= 255),
    version        text CHECK (version IS NULL OR length(version) <= 64),
    reported       jsonb NOT NULL DEFAULT '{}'::jsonb,
    created_at     timestamptz NOT NULL DEFAULT now(),
    last_seen_at   timestamptz,
    last_ip        inet,
    revoked_at     timestamptz,
    revoked_reason text,
    PRIMARY KEY (tenant_id, id),
    UNIQUE (id),
    FOREIGN KEY (tenant_id, site_id) REFERENCES app.sites (tenant_id, id)
);
SELECT platform.tenant_table('app.edge_devices');
-- secret_hash is never readable by runtime roles
GRANT SELECT (tenant_id, id, site_id, name, status, hostname, version, reported, created_at, last_seen_at, last_ip, revoked_at, revoked_reason)
    ON app.edge_devices TO app_api, app_worker;
GRANT UPDATE (name, status, revoked_at, revoked_reason, reported, version, last_seen_at, last_ip) ON app.edge_devices TO app_api;
GRANT SELECT, INSERT, UPDATE ON app.edge_devices TO app_definer;

CREATE TABLE app.edge_pairing_tokens (
    tenant_id          uuid NOT NULL,
    id                 uuid NOT NULL DEFAULT uuidv7(),
    site_id            uuid NOT NULL,
    code_hash          bytea NOT NULL,
    created_by         uuid NOT NULL,
    created_at         timestamptz NOT NULL DEFAULT now(),
    expires_at         timestamptz NOT NULL,
    status             text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'claimed', 'confirmed', 'rejected', 'cancelled')),
    device_name        text,
    device_hostname    text,
    device_version     text,
    device_secret_hash bytea,
    match_code_hash    bytea,
    confirm_failures   integer NOT NULL DEFAULT 0,
    claimed_at         timestamptz,
    claim_ip           inet,
    confirmed_at       timestamptz,
    device_id          uuid,
    PRIMARY KEY (tenant_id, id),
    UNIQUE (id),
    FOREIGN KEY (tenant_id, site_id) REFERENCES app.sites (tenant_id, id),
    FOREIGN KEY (tenant_id, created_by) REFERENCES identity.memberships (tenant_id, id)
);
CREATE UNIQUE INDEX edge_pairing_code_pending ON app.edge_pairing_tokens (code_hash) WHERE status = 'pending';
SELECT platform.tenant_table('app.edge_pairing_tokens');
GRANT SELECT (tenant_id, id, site_id, created_by, created_at, expires_at, status, device_name, device_hostname, device_version,
              confirm_failures, claimed_at, claim_ip, confirmed_at, device_id)
    ON app.edge_pairing_tokens TO app_api;
GRANT INSERT (tenant_id, site_id, code_hash, created_by, expires_at) ON app.edge_pairing_tokens TO app_api;
GRANT UPDATE (status) ON app.edge_pairing_tokens TO app_api;
GRANT SELECT, INSERT, UPDATE ON app.edge_pairing_tokens TO app_definer;

CREATE TABLE app.recorders (
    tenant_id      uuid NOT NULL,
    id             uuid NOT NULL DEFAULT uuidv7(),
    site_id        uuid NOT NULL,
    edge_device_id uuid,
    name           text NOT NULL CHECK (length(name) BETWEEN 1 AND 120),
    device_uid     text NOT NULL CHECK (length(device_uid) BETWEEN 1 AND 200),
    adapter_key    text NOT NULL CHECK (adapter_key IN ('onvif', 'hikvision', 'dahua', 'generic_rtsp', 'mock')),
    vendor         text,
    model          text,
    firmware       text,
    host           text NOT NULL CHECK (length(host) BETWEEN 1 AND 255),
    port           integer NOT NULL CHECK (port BETWEEN 1 AND 65535),
    status         text NOT NULL DEFAULT 'unknown' CHECK (status IN ('unknown', 'online', 'offline', 'auth_failed')),
    last_seen_at   timestamptz,
    created_at     timestamptz NOT NULL DEFAULT now(),
    updated_at     timestamptz NOT NULL DEFAULT now(),
    deleted_at     timestamptz,
    PRIMARY KEY (tenant_id, id),
    FOREIGN KEY (tenant_id, site_id) REFERENCES app.sites (tenant_id, id),
    FOREIGN KEY (tenant_id, edge_device_id) REFERENCES app.edge_devices (tenant_id, id)
);
CREATE UNIQUE INDEX recorders_uid_per_site ON app.recorders (tenant_id, site_id, device_uid) WHERE deleted_at IS NULL;
SELECT platform.tenant_table('app.recorders');
GRANT SELECT, INSERT, UPDATE (name, edge_device_id, vendor, model, firmware, host, port, status, last_seen_at, updated_at, deleted_at)
    ON app.recorders TO app_api;
GRANT SELECT ON app.recorders TO app_worker, app_definer;

CREATE TABLE app.camera_channels (
    tenant_id          uuid NOT NULL,
    id                 uuid NOT NULL DEFAULT uuidv7(),
    site_id            uuid NOT NULL,
    recorder_id        uuid NOT NULL,
    channel_key        text NOT NULL CHECK (length(channel_key) BETWEEN 1 AND 64),
    name               text NOT NULL CHECK (length(name) BETWEEN 1 AND 120),
    input_kind         text NOT NULL DEFAULT 'unknown' CHECK (input_kind IN ('analog', 'ip', 'unknown')),
    forwarding_enabled boolean NOT NULL DEFAULT false,
    status             text NOT NULL DEFAULT 'unknown' CHECK (status IN ('unknown', 'online', 'offline', 'stream_unavailable')),
    codec              text,
    width              integer CHECK (width IS NULL OR width BETWEEN 16 AND 16384),
    height             integer CHECK (height IS NULL OR height BETWEEN 16 AND 16384),
    fps                numeric(5,2),
    profile            text NOT NULL DEFAULT 'sub' CHECK (profile IN ('main', 'sub')),
    source_path        text CHECK (source_path IS NULL OR length(source_path) <= 255),
    last_seen_at       timestamptz,
    created_at         timestamptz NOT NULL DEFAULT now(),
    updated_at         timestamptz NOT NULL DEFAULT now(),
    deleted_at         timestamptz,
    PRIMARY KEY (tenant_id, id),
    FOREIGN KEY (tenant_id, recorder_id) REFERENCES app.recorders (tenant_id, id),
    FOREIGN KEY (tenant_id, site_id) REFERENCES app.sites (tenant_id, id)
);
CREATE UNIQUE INDEX camera_channels_key ON app.camera_channels (tenant_id, recorder_id, channel_key) WHERE deleted_at IS NULL;
SELECT platform.tenant_table('app.camera_channels');
GRANT SELECT, INSERT, UPDATE (name, input_kind, forwarding_enabled, status, codec, width, height, fps, profile, source_path,
                              last_seen_at, updated_at, deleted_at)
    ON app.camera_channels TO app_api;
GRANT SELECT ON app.camera_channels TO app_worker, app_definer;

-- ---------------------------------------------------------------------------------------------------------------
-- Edge definer functions: the edge does not know its tenant until it is paired, so claim and authentication are
-- looked up across tenants here, and every function returns only what the caller is entitled to.

CREATE FUNCTION authn.edge_pairing_claim(p_code_hash bytea, p_device_name text, p_hostname text, p_version text,
                                         p_device_secret_hash bytea, p_match_hash bytea, p_ip inet) RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE
    t app.edge_pairing_tokens%ROWTYPE;
BEGIN
    SELECT * INTO t FROM app.edge_pairing_tokens WHERE code_hash = p_code_hash AND status = 'pending' FOR UPDATE;
    IF NOT FOUND OR t.expires_at < now() THEN
        RAISE EXCEPTION 'pairing_code_invalid' USING ERRCODE = 'P0001';
    END IF;
    UPDATE app.edge_pairing_tokens
       SET status = 'claimed', device_name = left(p_device_name, 120), device_hostname = left(p_hostname, 255),
           device_version = left(p_version, 64), device_secret_hash = p_device_secret_hash, match_code_hash = p_match_hash,
           claimed_at = now(), claim_ip = p_ip
     WHERE tenant_id = t.tenant_id AND id = t.id;
    RETURN t.id;
END $$;

-- Called from the dashboard inside the tenant context. Returns a result word instead of raising, so the failure
-- counter survives (a raise would roll it back).
CREATE FUNCTION authn.edge_pairing_confirm(p_pairing_id uuid, p_match_hash bytea, p_device_name text)
RETURNS TABLE (r_result text, r_device_id uuid)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE
    t app.edge_pairing_tokens%ROWTYPE; v_device uuid;
BEGIN
    SELECT * INTO t FROM app.edge_pairing_tokens
    WHERE id = p_pairing_id AND tenant_id = app.tenant_id() FOR UPDATE;
    IF NOT FOUND THEN
        RETURN QUERY SELECT 'not_found'::text, NULL::uuid; RETURN;
    END IF;
    IF t.status <> 'claimed' OR t.expires_at < now() - interval '1 hour' THEN
        RETURN QUERY SELECT 'invalid'::text, NULL::uuid; RETURN;
    END IF;
    IF t.match_code_hash IS DISTINCT FROM p_match_hash THEN
        UPDATE app.edge_pairing_tokens SET confirm_failures = confirm_failures + 1,
               status = CASE WHEN confirm_failures + 1 >= 3 THEN 'rejected' ELSE status END
         WHERE tenant_id = t.tenant_id AND id = t.id;
        RETURN QUERY SELECT CASE WHEN t.confirm_failures + 1 >= 3 THEN 'rejected' ELSE 'mismatch' END, NULL::uuid; RETURN;
    END IF;
    INSERT INTO app.edge_devices (tenant_id, site_id, name, secret_hash, hostname, version)
    VALUES (t.tenant_id, t.site_id, coalesce(nullif(p_device_name, ''), t.device_name, 'Edge'), t.device_secret_hash,
            t.device_hostname, t.device_version)
    RETURNING id INTO v_device;
    UPDATE app.edge_pairing_tokens SET status = 'confirmed', confirmed_at = now(), device_id = v_device
     WHERE tenant_id = t.tenant_id AND id = t.id;
    RETURN QUERY SELECT 'ok'::text, v_device;
END $$;

CREATE FUNCTION authn.edge_pairing_poll(p_pairing_id uuid, p_device_secret_hash bytea)
RETURNS TABLE (r_status text, r_device_id uuid, r_tenant_id uuid, r_site_id uuid)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
    SELECT status, device_id, CASE WHEN status = 'confirmed' THEN tenant_id END, CASE WHEN status = 'confirmed' THEN site_id END
    FROM app.edge_pairing_tokens WHERE id = p_pairing_id AND device_secret_hash = p_device_secret_hash
$$;

CREATE FUNCTION authn.edge_device_auth(p_device_id uuid, p_secret_hash bytea, p_ip inet)
RETURNS TABLE (r_tenant_id uuid, r_site_id uuid, r_status text)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE
    d app.edge_devices%ROWTYPE;
BEGIN
    SELECT * INTO d FROM app.edge_devices WHERE id = p_device_id AND secret_hash = p_secret_hash;
    IF NOT FOUND THEN
        RETURN;
    END IF;
    IF d.status = 'active' THEN
        UPDATE app.edge_devices SET last_seen_at = now(), last_ip = p_ip WHERE tenant_id = d.tenant_id AND id = d.id;
    END IF;
    RETURN QUERY SELECT d.tenant_id, d.site_id, d.status;
END $$;

CREATE FUNCTION authn.edge_device_status(p_device_id uuid) RETURNS TABLE (r_tenant_id uuid, r_site_id uuid, r_status text)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
    SELECT tenant_id, site_id, status FROM app.edge_devices WHERE id = p_device_id
$$;

DO $$
DECLARE f text;
BEGIN
    FOR f IN SELECT p.oid::regprocedure::text FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
             WHERE n.nspname = 'authn' AND p.proname LIKE 'edge\_%'
    LOOP
        EXECUTE format('ALTER FUNCTION %s OWNER TO app_definer', f);
        EXECUTE format('REVOKE ALL ON FUNCTION %s FROM PUBLIC', f);
        EXECUTE format('GRANT EXECUTE ON FUNCTION %s TO app_api', f);
    END LOOP;
END $$;
