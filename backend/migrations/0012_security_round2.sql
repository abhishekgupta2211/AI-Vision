-- 0012 security review round 2: live and edge plane (verifier findings on 0010). Header: expand
-- 1. The tenant publish epoch moves only when the tenant's media eligibility changes, that is when the tenant moves into
--    or out of "status 'active' with service_profile full, limited or read_only" (the same rule authn.media_sync uses).
--    0010 bumped every camera of the tenant on ANY status or service_profile change, so a benign plan change such as
--    full -> limited kicked every publisher of the tenant and caused a 10-20 s outage.
-- 2. Viewer expiry grace (MED-02): authn.media_sync reports an unended viewer session for kicking only 10 s after its
--    expires_at; the renew API accepts the same 10 s (api/live.py VIEWER_EXPIRY_GRACE_S). Everything else in media_sync
--    is unchanged from 0010, including the fail-closed publish rule (forwarding on, recorder and edge present and active,
--    tenant active with an allowed profile). The sweep (60 s after expiry) is unchanged: it is already past the grace.
-- 3. app.recorders.unowned_at: when the recorder lost its edge (edge revoke, or any other update that clears
--    edge_device_id). A BEFORE trigger maintains it, so no runtime role can set it. The edge gateway lets an edge adopt
--    an unowned recorder only if that edge was paired (edge_devices.created_at) after unowned_at, so an older edge at the
--    site cannot win the adoption race when the owner revokes the recorder's edge (AUTHZ-5 item 3).
-- AUTHZ-4 'cameras' scope: unchanged on purpose (D-020/D-021 keep the mode; it already resolves to an empty scope).

-- ---------------------------------------------------------------------------------------------------------------
-- 3. recorders.unowned_at

ALTER TABLE app.recorders ADD COLUMN unowned_at timestamptz;
-- Backfill as the definer (the definer_all policy sees every tenant; app_owner itself is bound by FORCE RLS). Revoke set
-- updated_at = now() in the same statement that cleared edge_device_id, so updated_at is when the recorder lost its edge.
GRANT UPDATE (unowned_at) ON app.recorders TO app_definer;
SET LOCAL ROLE app_definer;
UPDATE app.recorders SET unowned_at = coalesce(updated_at, now()) WHERE edge_device_id IS NULL AND unowned_at IS NULL;
SET LOCAL ROLE app_owner;
REVOKE UPDATE (unowned_at) ON app.recorders FROM app_definer;

-- BEFORE trigger on the recorder row itself (not a definer: it only rewrites NEW, which needs no column privilege).
-- Losing the edge stamps the time; getting an edge clears it; an INSERT cannot pick its own value.
CREATE FUNCTION authn.trg_recorder_unowned_at() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
    IF NEW.edge_device_id IS NOT NULL THEN
        NEW.unowned_at := NULL;
    ELSIF TG_OP = 'INSERT' THEN
        NEW.unowned_at := now();
    ELSIF OLD.edge_device_id IS NOT NULL THEN
        NEW.unowned_at := now();
    ELSE
        NEW.unowned_at := OLD.unowned_at;  -- still unowned: keep the original time
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER recorders_unowned_at BEFORE INSERT OR UPDATE OF edge_device_id, unowned_at ON app.recorders
    FOR EACH ROW EXECUTE FUNCTION authn.trg_recorder_unowned_at();

-- ---------------------------------------------------------------------------------------------------------------
-- Definer-owned functions (created or replaced as app_definer, their owner; CREATE OR REPLACE keeps the 0010 ACLs).

SET LOCAL ROLE app_definer;

-- 1. bump only when media eligibility changes. The 0010 trigger tenants_publish_epoch still fires on any status or
--    service_profile change and calls this function, which now decides; the trigger is kept as it is (re-creating it
--    would need EXECUTE on this definer function for the table owner, which 0010 deliberately revoked).
CREATE OR REPLACE FUNCTION authn.trg_tenant_publish_epoch() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
BEGIN
    IF (OLD.status = 'active' AND OLD.service_profile IN ('full', 'limited', 'read_only'))
       IS DISTINCT FROM (NEW.status = 'active' AND NEW.service_profile IN ('full', 'limited', 'read_only')) THEN
        UPDATE app.camera_channels SET publish_epoch = publish_epoch + 1 WHERE tenant_id = NEW.id;
    END IF;
    RETURN NULL;
END $$;

-- 2. same signature, columns and rules as 0010; only the expiry branch waits 10 s past expires_at
CREATE OR REPLACE FUNCTION authn.media_sync(p_ended_since timestamptz)
RETURNS TABLE (r_kind text, r_tenant_id uuid, r_camera_id uuid, r_id uuid, r_edge_device_id uuid, r_epoch integer)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
    SELECT 'publish', c.tenant_id, c.id, c.recorder_id, r.edge_device_id, c.publish_epoch
    FROM app.camera_channels c
    JOIN app.recorders r ON r.tenant_id = c.tenant_id AND r.id = c.recorder_id
    JOIN app.edge_devices e ON e.tenant_id = r.tenant_id AND e.id = r.edge_device_id
    JOIN platform.tenants t ON t.id = c.tenant_id
    WHERE c.forwarding_enabled AND c.deleted_at IS NULL AND r.deleted_at IS NULL AND e.status = 'active'
      AND t.status = 'active' AND t.service_profile IN ('full', 'limited', 'read_only')
    UNION ALL
    SELECT 'viewer_ended', v.tenant_id, v.camera_id, v.id, NULL::uuid, NULL::integer
    FROM app.viewer_sessions v
    WHERE v.ended_at IS NOT NULL AND v.ended_at >= p_ended_since
    UNION ALL
    SELECT 'viewer_ended', v.tenant_id, v.camera_id, v.id, NULL::uuid, NULL::integer
    FROM app.viewer_sessions v
    WHERE v.ended_at IS NULL AND v.expires_at < now() - interval '10 seconds' AND v.expires_at >= p_ended_since
$$;

SET LOCAL ROLE app_owner;
