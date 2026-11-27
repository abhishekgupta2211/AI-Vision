-- 0007 live media: viewer sessions and the media-node sync view (D-028, D-136, D-140, D-149). Header: expand
-- Media paths are derived from the camera id with a keyed hash in the application (no table); tickets bind a path.

CREATE TABLE app.viewer_sessions (
    tenant_id     uuid NOT NULL,
    id            uuid NOT NULL DEFAULT uuidv7(),
    camera_id     uuid NOT NULL,
    site_id       uuid NOT NULL,
    membership_id uuid NOT NULL,
    created_at    timestamptz NOT NULL DEFAULT now(),
    expires_at    timestamptz NOT NULL,
    ended_at      timestamptz,
    end_reason    text CHECK (end_reason IS NULL OR end_reason IN ('closed', 'expired', 'revoked', 'access_lost', 'forwarding_off')),
    client_ip     inet,
    PRIMARY KEY (tenant_id, id),
    UNIQUE (id),
    FOREIGN KEY (tenant_id, camera_id) REFERENCES app.camera_channels (tenant_id, id),
    FOREIGN KEY (tenant_id, membership_id) REFERENCES identity.memberships (tenant_id, id)
);
CREATE INDEX viewer_sessions_open ON app.viewer_sessions (tenant_id, camera_id) WHERE ended_at IS NULL;
SELECT platform.tenant_table('app.viewer_sessions');
GRANT SELECT, INSERT, UPDATE (expires_at, ended_at, end_reason) ON app.viewer_sessions TO app_api;
GRANT SELECT ON app.viewer_sessions TO app_worker, app_definer;

-- The media agent is database-less; the internal API (app_worker) reads this cross-tenant view through a definer
-- function that returns only ids and flags: which cameras may publish, and which viewer sessions are no longer valid.
CREATE FUNCTION authn.media_sync(p_ended_since timestamptz)
RETURNS TABLE (r_kind text, r_tenant_id uuid, r_camera_id uuid, r_id uuid)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
    SELECT 'publish', c.tenant_id, c.id, c.recorder_id
    FROM app.camera_channels c
    JOIN app.recorders r ON r.tenant_id = c.tenant_id AND r.id = c.recorder_id
    JOIN app.edge_devices e ON e.tenant_id = r.tenant_id AND e.id = r.edge_device_id
    JOIN platform.tenants t ON t.id = c.tenant_id
    WHERE c.forwarding_enabled AND c.deleted_at IS NULL AND r.deleted_at IS NULL AND e.status = 'active'
      AND t.status = 'active' AND t.service_profile IN ('full', 'limited', 'read_only')
    UNION ALL
    SELECT 'viewer_ended', v.tenant_id, v.camera_id, v.id
    FROM app.viewer_sessions v
    WHERE v.ended_at IS NOT NULL AND v.ended_at >= p_ended_since
$$;

ALTER FUNCTION authn.media_sync(timestamptz) OWNER TO app_definer;
SET LOCAL ROLE app_definer;
REVOKE ALL ON FUNCTION authn.media_sync(timestamptz) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION authn.media_sync(timestamptz) TO app_worker;
SET LOCAL ROLE app_owner;
