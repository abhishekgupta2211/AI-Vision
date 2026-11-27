-- 0008 AI configuration, events and in-app notifications (AI-B11/B12/B13 core subset, OPS-B14, OPS-B15-2). Header: expand
-- Events are written by the AI worker through the internal API (app_worker, inside the tenant context taken from a
-- signed lease, never from a request body). Snapshots live in the object store; rows keep the key and SHA-256.

CREATE TABLE app.ai_configurations (
    tenant_id       uuid NOT NULL,
    camera_id       uuid NOT NULL,
    site_id         uuid NOT NULL,
    enabled         boolean NOT NULL DEFAULT false,
    module_key      text NOT NULL DEFAULT 'restricted_zone_intrusion' CHECK (module_key IN ('person_detection', 'restricted_zone_intrusion')),
    confidence      numeric(3,2) NOT NULL DEFAULT 0.50 CHECK (confidence BETWEEN 0.10 AND 0.95),
    min_duration_ms integer NOT NULL DEFAULT 1000 CHECK (min_duration_ms BETWEEN 0 AND 60000),
    cooldown_s      integer NOT NULL DEFAULT 60 CHECK (cooldown_s BETWEEN 5 AND 3600),
    zone            jsonb,
    config_version  bigint NOT NULL DEFAULT 1,
    updated_at      timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, camera_id),
    FOREIGN KEY (tenant_id, camera_id) REFERENCES app.camera_channels (tenant_id, id),
    CHECK (module_key <> 'restricted_zone_intrusion' OR zone IS NOT NULL OR NOT enabled)
);
SELECT platform.tenant_table('app.ai_configurations');
GRANT SELECT, INSERT, UPDATE ON app.ai_configurations TO app_api;
GRANT SELECT ON app.ai_configurations TO app_worker, app_definer;

CREATE TABLE app.events (
    tenant_id       uuid NOT NULL,
    id              uuid NOT NULL DEFAULT uuidv7(),
    site_id         uuid NOT NULL,
    camera_id       uuid NOT NULL,
    type            text NOT NULL CHECK (type IN ('person_detected', 'zone_intrusion')),
    severity        text NOT NULL DEFAULT 'medium' CHECK (severity IN ('info', 'low', 'medium', 'high', 'critical')),
    status          text NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'acknowledged', 'resolved')),
    occurred_at     timestamptz NOT NULL,
    peak_confidence numeric(4,3) CHECK (peak_confidence BETWEEN 0 AND 1),
    model_sha256    text NOT NULL CHECK (model_sha256 ~ '^[0-9a-f]{64}$'),
    config_version  bigint NOT NULL,
    source_key      text NOT NULL CHECK (length(source_key) BETWEEN 8 AND 200),
    snapshot_key    text,
    snapshot_sha256 bytea,
    details         jsonb NOT NULL DEFAULT '{}'::jsonb,
    acknowledged_at timestamptz,
    acknowledged_by uuid,
    resolved_at     timestamptz,
    created_at      timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id),
    UNIQUE (tenant_id, source_key),
    FOREIGN KEY (tenant_id, camera_id) REFERENCES app.camera_channels (tenant_id, id),
    FOREIGN KEY (tenant_id, site_id) REFERENCES app.sites (tenant_id, id)
);
CREATE INDEX events_recent ON app.events (tenant_id, occurred_at DESC, id DESC);
SELECT platform.tenant_table('app.events');
GRANT SELECT, UPDATE (status, acknowledged_at, acknowledged_by, resolved_at) ON app.events TO app_api;
GRANT SELECT, INSERT ON app.events TO app_worker;

CREATE TABLE app.notifications (
    tenant_id  uuid NOT NULL,
    id         uuid NOT NULL DEFAULT uuidv7(),
    site_id    uuid NOT NULL,
    camera_id  uuid,
    event_id   uuid,
    title      text NOT NULL CHECK (length(title) BETWEEN 1 AND 200),
    body       text NOT NULL DEFAULT '' CHECK (length(body) <= 1000),
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id),
    UNIQUE (tenant_id, event_id),
    FOREIGN KEY (tenant_id, event_id) REFERENCES app.events (tenant_id, id)
);
CREATE INDEX notifications_recent ON app.notifications (tenant_id, created_at DESC);
SELECT platform.tenant_table('app.notifications');
GRANT SELECT ON app.notifications TO app_api;
GRANT SELECT, INSERT ON app.notifications TO app_worker;

CREATE TABLE app.notification_reads (
    tenant_id       uuid NOT NULL,
    notification_id uuid NOT NULL,
    membership_id   uuid NOT NULL,
    read_at         timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, notification_id, membership_id),
    FOREIGN KEY (tenant_id, notification_id) REFERENCES app.notifications (tenant_id, id),
    FOREIGN KEY (tenant_id, membership_id) REFERENCES identity.memberships (tenant_id, id)
);
SELECT platform.tenant_table('app.notification_reads');
GRANT SELECT, INSERT ON app.notification_reads TO app_api;

-- Work list for AI workers: cameras with AI on, forwarding on and an active edge, across tenants (ids and settings only).
CREATE FUNCTION authn.ai_assignments()
RETURNS TABLE (r_tenant_id uuid, r_camera_id uuid, r_site_id uuid, r_module_key text, r_confidence numeric, r_min_duration_ms integer,
               r_cooldown_s integer, r_zone jsonb, r_config_version bigint)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
    SELECT a.tenant_id, a.camera_id, a.site_id, a.module_key, a.confidence, a.min_duration_ms, a.cooldown_s, a.zone, a.config_version
    FROM app.ai_configurations a
    JOIN app.camera_channels c ON c.tenant_id = a.tenant_id AND c.id = a.camera_id
    JOIN app.recorders r ON r.tenant_id = c.tenant_id AND r.id = c.recorder_id
    JOIN app.edge_devices e ON e.tenant_id = r.tenant_id AND e.id = r.edge_device_id
    JOIN platform.tenants t ON t.id = a.tenant_id
    WHERE a.enabled AND c.forwarding_enabled AND c.deleted_at IS NULL AND r.deleted_at IS NULL AND e.status = 'active'
      AND t.status = 'active' AND t.service_profile IN ('full', 'limited', 'read_only')
$$;

ALTER FUNCTION authn.ai_assignments() OWNER TO app_definer;
SET LOCAL ROLE app_definer;
REVOKE ALL ON FUNCTION authn.ai_assignments() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION authn.ai_assignments() TO app_worker;
SET LOCAL ROLE app_owner;
