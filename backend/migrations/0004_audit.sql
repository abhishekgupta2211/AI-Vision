-- 0004 audit: per-tenant hash-chained audit log (D-087, SEC-B19-12). Header: expand
-- Rows are appended only through audit.append (SECURITY DEFINER); runtime roles may read their own tenant's rows.
-- Platform-level events use the all-zero tenant id as their chain key.

CREATE TABLE audit.chain_heads (
    chain_key uuid PRIMARY KEY,
    seq       bigint NOT NULL,
    head_hash bytea NOT NULL
);
SELECT platform.definer_only_table('audit.chain_heads');
GRANT SELECT, INSERT, UPDATE ON audit.chain_heads TO app_definer;

CREATE TABLE audit.audit_logs (
    tenant_id   uuid NOT NULL,
    seq         bigint NOT NULL,
    id          uuid NOT NULL DEFAULT uuidv7(),
    at          timestamptz NOT NULL,
    actor_kind  text NOT NULL CHECK (actor_kind IN ('user', 'device', 'system', 'admin')),
    actor_id    uuid,
    action      text NOT NULL CHECK (action ~ '^[a-z_]+\.[a-z_.]+$'),
    target_type text,
    target_id   uuid,
    details     jsonb NOT NULL DEFAULT '{}'::jsonb,
    ip          inet,
    prev_hash   bytea NOT NULL,
    hash        bytea NOT NULL,
    PRIMARY KEY (tenant_id, seq)
);
SELECT platform.tenant_table('audit.audit_logs');
GRANT SELECT ON audit.audit_logs TO app_api, app_worker;
GRANT SELECT, INSERT ON audit.audit_logs TO app_definer;

CREATE FUNCTION audit.row_hash(p_prev bytea, p_tenant uuid, p_seq bigint, p_at timestamptz, p_kind text, p_actor uuid,
                               p_action text, p_ttype text, p_tid uuid, p_details jsonb) RETURNS bytea
LANGUAGE sql IMMUTABLE SET search_path = pg_catalog, pg_temp AS $$
    SELECT sha256(p_prev || convert_to(concat_ws('|', p_tenant::text, p_seq::text,
        to_char(p_at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US'), p_kind, coalesce(p_actor::text, ''), p_action,
        coalesce(p_ttype, ''), coalesce(p_tid::text, ''), p_details::text), 'UTF8'))
$$;

CREATE FUNCTION audit.append(p_tenant uuid, p_kind text, p_actor uuid, p_action text, p_ttype text, p_tid uuid,
                             p_details jsonb, p_ip inet) RETURNS bigint
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE
    v_key uuid := coalesce(p_tenant, '00000000-0000-0000-0000-000000000000'::uuid);
    v_seq bigint; v_prev bytea; v_at timestamptz := clock_timestamp(); v_hash bytea;
BEGIN
    -- A tenant chain is written only inside that tenant's context; the platform chain (zero key) only without a tenant.
    IF (v_key <> '00000000-0000-0000-0000-000000000000'::uuid AND app.tenant_id() IS DISTINCT FROM v_key)
       OR (v_key = '00000000-0000-0000-0000-000000000000'::uuid AND app.tenant_id() IS NOT NULL) THEN
        RAISE EXCEPTION 'forbidden' USING ERRCODE = 'P0001';
    END IF;
    INSERT INTO audit.chain_heads (chain_key, seq, head_hash) VALUES (v_key, 0, '\x'::bytea) ON CONFLICT (chain_key) DO NOTHING;
    SELECT seq, head_hash INTO v_seq, v_prev FROM audit.chain_heads WHERE chain_key = v_key FOR UPDATE;
    v_seq := v_seq + 1;
    v_hash := audit.row_hash(v_prev, v_key, v_seq, v_at, p_kind, p_actor, p_action, p_ttype, p_tid, coalesce(p_details, '{}'::jsonb));
    INSERT INTO audit.audit_logs (tenant_id, seq, at, actor_kind, actor_id, action, target_type, target_id, details, ip, prev_hash, hash)
    VALUES (v_key, v_seq, v_at, p_kind, p_actor, p_action, p_ttype, p_tid, coalesce(p_details, '{}'::jsonb), p_ip, v_prev, v_hash);
    UPDATE audit.chain_heads SET seq = v_seq, head_hash = v_hash WHERE chain_key = v_key;
    RETURN v_seq;
END $$;

CREATE FUNCTION audit.verify(p_tenant uuid) RETURNS TABLE (r_ok boolean, r_checked bigint, r_first_bad bigint)
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE
    r audit.audit_logs%ROWTYPE; v_prev bytea := '\x'::bytea; v_n bigint := 0;
BEGIN
    IF app.tenant_id() IS NOT NULL AND app.tenant_id() <> p_tenant THEN
        RAISE EXCEPTION 'forbidden' USING ERRCODE = 'P0001';
    END IF;
    FOR r IN SELECT * FROM audit.audit_logs WHERE tenant_id = p_tenant ORDER BY seq LOOP
        v_n := v_n + 1;
        IF r.seq <> v_n OR r.prev_hash <> v_prev
           OR r.hash <> audit.row_hash(r.prev_hash, r.tenant_id, r.seq, r.at, r.actor_kind, r.actor_id, r.action, r.target_type, r.target_id, r.details) THEN
            RETURN QUERY SELECT false, v_n, r.seq;
            RETURN;
        END IF;
        v_prev := r.hash;
    END LOOP;
    RETURN QUERY SELECT true, v_n, NULL::bigint;
END $$;

ALTER FUNCTION audit.append(uuid, text, uuid, text, text, uuid, jsonb, inet) OWNER TO app_definer;
ALTER FUNCTION audit.verify(uuid) OWNER TO app_definer;
REVOKE ALL ON FUNCTION audit.append(uuid, text, uuid, text, text, uuid, jsonb, inet), audit.verify(uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION audit.append(uuid, text, uuid, text, text, uuid, jsonb, inet), audit.verify(uuid) TO app_api, app_worker;
