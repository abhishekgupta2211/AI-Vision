-- 0010 media and internal-plane security fixes (security review 2026-11-27: AUTHZ-2/3/4, ACI-02/04, MAO-1/3). Header: expand
-- 1. Publish epoch per camera (D-019, D-149 "publish ticket 24 h + assignment epoch"). Triggers bump it whenever the
--    camera's forwarding flag changes, its recorder gets another edge (or loses it on revoke), or the tenant's status or
--    service profile changes. The compact publish ticket MACs (path, edge device, epoch) and the media agent checks it
--    against authn.media_sync, so a ticket of a revoked or replaced edge stops working at once, not after 24 h.
-- 2. Viewer sessions remember the login session that opened them. Revoking that login session (logout, session revoke)
--    ends them with 'revoked'; membership, scope and user changes end them with 'access_lost' (D-028). authn.media_sync
--    also reports unended sessions past expires_at, so the media agent kicks viewers that stopped renewing (MED-02), and
--    authn.viewer_sessions_sweep writes end_reason 'expired' for them.
-- 3. authn.session_resolve fails closed: only scope_mode 'all' means "every site"; any other mode without grants ('cameras'
--    has no grant table yet) resolves to an empty scope (AUTHZ-4).
-- 4. Events and notifications must name the camera's own site (composite foreign key; AUTHZ-1 defence in depth).

-- ---------------------------------------------------------------------------------------------------------------
-- 1. publish epoch

ALTER TABLE app.camera_channels ADD COLUMN publish_epoch integer NOT NULL DEFAULT 1 CHECK (publish_epoch >= 1);
-- runtime roles never set the epoch; only the definer-owned triggers below change it
GRANT UPDATE (publish_epoch) ON app.camera_channels TO app_definer;

-- BEFORE trigger on the camera row itself: changing forwarding_enabled moves the camera to a new epoch.
CREATE FUNCTION authn.trg_camera_publish_epoch() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
    NEW.publish_epoch := OLD.publish_epoch + 1;
    RETURN NEW;
END $$;
CREATE TRIGGER camera_channels_publish_epoch BEFORE UPDATE OF forwarding_enabled ON app.camera_channels
    FOR EACH ROW WHEN (OLD.forwarding_enabled IS DISTINCT FROM NEW.forwarding_enabled)
    EXECUTE FUNCTION authn.trg_camera_publish_epoch();

-- ---------------------------------------------------------------------------------------------------------------
-- 2. viewer sessions follow the login session, membership and user

ALTER TABLE app.viewer_sessions ADD COLUMN auth_session_id uuid;
CREATE INDEX viewer_sessions_auth_session ON app.viewer_sessions (auth_session_id) WHERE ended_at IS NULL;
CREATE INDEX viewer_sessions_open_expiry ON app.viewer_sessions (expires_at) WHERE ended_at IS NULL;
CREATE INDEX viewer_sessions_recently_ended ON app.viewer_sessions (ended_at) WHERE ended_at IS NOT NULL;
GRANT UPDATE (ended_at, end_reason) ON app.viewer_sessions TO app_definer;

-- ---------------------------------------------------------------------------------------------------------------
-- 4. events and notifications name the camera's own site

ALTER TABLE app.camera_channels ADD CONSTRAINT camera_channels_id_site UNIQUE (tenant_id, id, site_id);
ALTER TABLE app.events ADD CONSTRAINT events_camera_site
    FOREIGN KEY (tenant_id, camera_id, site_id) REFERENCES app.camera_channels (tenant_id, id, site_id);
ALTER TABLE app.notifications ADD CONSTRAINT notifications_camera_site
    FOREIGN KEY (tenant_id, camera_id, site_id) REFERENCES app.camera_channels (tenant_id, id, site_id);

-- ---------------------------------------------------------------------------------------------------------------
-- Definer-owned functions (created as app_definer, which owns every SECURITY DEFINER function; P0-1, 0006).

SET LOCAL ROLE app_definer;

CREATE FUNCTION authn.trg_recorder_publish_epoch() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
BEGIN
    UPDATE app.camera_channels SET publish_epoch = publish_epoch + 1 WHERE tenant_id = NEW.tenant_id AND recorder_id = NEW.id;
    RETURN NULL;
END $$;

CREATE FUNCTION authn.trg_tenant_publish_epoch() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
BEGIN
    UPDATE app.camera_channels SET publish_epoch = publish_epoch + 1 WHERE tenant_id = NEW.id;
    RETURN NULL;
END $$;

CREATE FUNCTION authn.trg_session_revoked_end_viewers() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
BEGIN
    UPDATE app.viewer_sessions SET ended_at = now(), end_reason = 'revoked'
     WHERE tenant_id = NEW.tenant_id AND auth_session_id = NEW.id AND ended_at IS NULL;
    RETURN NULL;
END $$;

CREATE FUNCTION authn.trg_membership_changed_end_viewers() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
BEGIN
    UPDATE app.viewer_sessions SET ended_at = now(), end_reason = 'access_lost'
     WHERE tenant_id = NEW.tenant_id AND membership_id = NEW.id AND ended_at IS NULL;
    RETURN NULL;
END $$;

CREATE FUNCTION authn.trg_membership_site_removed_end_viewers() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
BEGIN
    UPDATE app.viewer_sessions SET ended_at = now(), end_reason = 'access_lost'
     WHERE tenant_id = OLD.tenant_id AND membership_id = OLD.membership_id AND site_id = OLD.site_id AND ended_at IS NULL;
    RETURN NULL;
END $$;

CREATE FUNCTION authn.trg_user_disabled_end_viewers() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
BEGIN
    UPDATE app.viewer_sessions v SET ended_at = now(), end_reason = 'access_lost'
      FROM identity.memberships m
     WHERE m.user_id = NEW.id AND v.tenant_id = m.tenant_id AND v.membership_id = m.id AND v.ended_at IS NULL;
    RETURN NULL;
END $$;

-- Media-node sync: publish rows now carry the assigned edge device and the publish epoch; viewer rows include sessions
-- past expires_at that nobody ended (renewal stopped), within the same window as ended ones.
DROP FUNCTION authn.media_sync(timestamptz);
CREATE FUNCTION authn.media_sync(p_ended_since timestamptz)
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
    WHERE v.ended_at IS NULL AND v.expires_at < now() AND v.expires_at >= p_ended_since
$$;

-- Writes end_reason 'expired' for sessions that stopped renewing (ended_at = the expiry time, so the media sync window
-- treats a swept row exactly like an unswept one). Called by the internal API at most once a minute.
CREATE FUNCTION authn.viewer_sessions_sweep() RETURNS integer
LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
    WITH swept AS (
        UPDATE app.viewer_sessions SET ended_at = expires_at, end_reason = 'expired'
         WHERE ended_at IS NULL AND expires_at < now() - interval '60 seconds'
        RETURNING 1)
    SELECT count(*)::integer FROM swept
$$;

-- AUTHZ-4: fail closed. Same signature and columns as 0003; only the scope expression changes.
CREATE OR REPLACE FUNCTION authn.session_resolve(p_session_hash bytea, p_idle_s integer)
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
           CASE WHEN m.scope_mode = 'all' THEN NULL
                WHEN m.scope_mode = 'sites'
                THEN coalesce((SELECT array_agg(ms.site_id) FROM identity.membership_sites ms
                               WHERE ms.tenant_id = m.tenant_id AND ms.membership_id = m.id), '{}'::uuid[])
                ELSE '{}'::uuid[] END  -- 'cameras' (no grant table yet) and any unknown mode: no site at all
    FROM identity.memberships m
    JOIN identity.users u ON u.id = m.user_id
    JOIN platform.tenants t ON t.id = m.tenant_id
    WHERE m.tenant_id = s.tenant_id AND m.id = s.membership_id AND m.status = 'active' AND u.status = 'active'
      AND t.status IN ('active', 'suspended');
END $$;

SET LOCAL ROLE app_owner;

-- Triggers are created by the table owner (EXECUTE on the function is checked now, while PUBLIC still has it).
CREATE TRIGGER recorders_publish_epoch AFTER UPDATE OF edge_device_id ON app.recorders
    FOR EACH ROW WHEN (OLD.edge_device_id IS DISTINCT FROM NEW.edge_device_id)
    EXECUTE FUNCTION authn.trg_recorder_publish_epoch();
CREATE TRIGGER tenants_publish_epoch AFTER UPDATE OF status, service_profile ON platform.tenants
    FOR EACH ROW WHEN (OLD.status IS DISTINCT FROM NEW.status OR OLD.service_profile IS DISTINCT FROM NEW.service_profile)
    EXECUTE FUNCTION authn.trg_tenant_publish_epoch();
CREATE TRIGGER sessions_end_viewers AFTER UPDATE OF revoked_at ON identity.sessions
    FOR EACH ROW WHEN (OLD.revoked_at IS NULL AND NEW.revoked_at IS NOT NULL)
    EXECUTE FUNCTION authn.trg_session_revoked_end_viewers();
CREATE TRIGGER memberships_end_viewers AFTER UPDATE OF status, role_key, scope_mode ON identity.memberships
    FOR EACH ROW WHEN (OLD.status IS DISTINCT FROM NEW.status OR OLD.role_key IS DISTINCT FROM NEW.role_key
                       OR OLD.scope_mode IS DISTINCT FROM NEW.scope_mode)
    EXECUTE FUNCTION authn.trg_membership_changed_end_viewers();
CREATE TRIGGER membership_sites_end_viewers AFTER DELETE ON identity.membership_sites
    FOR EACH ROW EXECUTE FUNCTION authn.trg_membership_site_removed_end_viewers();
CREATE TRIGGER users_end_viewers AFTER UPDATE OF status ON identity.users
    FOR EACH ROW WHEN (OLD.status = 'active' AND NEW.status <> 'active')
    EXECUTE FUNCTION authn.trg_user_disabled_end_viewers();

-- ACLs as the owner (a non-owner's REVOKE FROM PUBLIC is a silent no-op; see 0006).
SET LOCAL ROLE app_definer;
REVOKE ALL ON FUNCTION authn.trg_recorder_publish_epoch(), authn.trg_tenant_publish_epoch(), authn.trg_session_revoked_end_viewers(),
                       authn.trg_membership_changed_end_viewers(), authn.trg_membership_site_removed_end_viewers(),
                       authn.trg_user_disabled_end_viewers(), authn.media_sync(timestamptz), authn.viewer_sessions_sweep() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION authn.media_sync(timestamptz), authn.viewer_sessions_sweep() TO app_worker;
SET LOCAL ROLE app_owner;
