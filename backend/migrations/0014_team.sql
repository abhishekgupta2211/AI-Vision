-- 0014 company user management (team): invitations and the authn functions that manage a tenant's own memberships.
-- A company admin lists, invites, re-roles, re-scopes, disables and removes the users of their own tenant (user.read /
-- user.manage, both company_admin-only, level T). Header: expand
-- Rules carried from 0003/0010/0013:
--  * identity.* that holds secrets (sessions, credentials) is reached only through SECURITY DEFINER functions owned by
--    app_definer (EXECUTE revoked from PUBLIC, granted to app_api). Every function pins search_path and filters by the
--    caller's tenant explicitly: app_definer's definer_all policy sees every tenant, so a missing tenant filter would
--    cross the isolation boundary (the API always passes the authenticated principal's tenant id).
--  * Membership status/role/scope changes and membership_sites removals already END the member's live viewer sessions
--    through the triggers added in 0010, so re-role / re-scope / disable / remove kick that member's video with no extra
--    code here. A removal also deletes the member's auth sessions (there is no DELETE trigger, and sessions reference the
--    membership), so the row can be removed and the same email can be invited again.
--  * last_admin guard: a tenant must keep at least one active company_admin. member_update and member_remove raise P0001
--    'last_admin' (a contract error code) rather than leave the tenant with nobody who can manage it.

-- ---------------------------------------------------------------------------------------------------------------
-- Tables (owned by app_owner, like every other tenant table)

CREATE TABLE identity.invitations (
    tenant_id             uuid NOT NULL REFERENCES platform.tenants(id),
    id                    uuid NOT NULL DEFAULT uuidv7(),
    email                 text NOT NULL CHECK (length(email) BETWEEN 3 AND 254),
    email_normalized      text NOT NULL,
    role_key              text NOT NULL REFERENCES catalog.roles(key),
    scope_mode            text NOT NULL CHECK (scope_mode IN ('all', 'sites')),
    invited_by_membership uuid NOT NULL,
    token_hash            bytea NOT NULL UNIQUE,
    status                text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'accepted', 'revoked', 'expired')),
    expires_at            timestamptz NOT NULL,
    created_at            timestamptz NOT NULL DEFAULT now(),
    accepted_at           timestamptz,
    accepted_membership   uuid,
    PRIMARY KEY (tenant_id, id)
    -- invited_by_membership / accepted_membership are recorded but not foreign keys: a membership can be hard-removed
    -- (authn.member_remove) without first rewriting the invitations that mention it.
);
-- At most one pending invitation per (tenant, email): re-inviting the same address is a conflict, not a second row.
CREATE UNIQUE INDEX invitations_one_pending ON identity.invitations (tenant_id, email_normalized) WHERE status = 'pending';
CREATE INDEX invitations_by_tenant ON identity.invitations (tenant_id, created_at DESC);
SELECT platform.tenant_table('identity.invitations');
GRANT SELECT, INSERT, UPDATE ON identity.invitations TO app_definer;

CREATE TABLE identity.invitation_sites (
    tenant_id     uuid NOT NULL,
    invitation_id uuid NOT NULL,
    site_id       uuid NOT NULL,
    PRIMARY KEY (tenant_id, invitation_id, site_id),
    FOREIGN KEY (tenant_id, invitation_id) REFERENCES identity.invitations (tenant_id, id),
    FOREIGN KEY (tenant_id, site_id) REFERENCES app.sites (tenant_id, id)
);
SELECT platform.tenant_table('identity.invitation_sites');
GRANT SELECT, INSERT ON identity.invitation_sites TO app_definer;

-- Removing a membership is a hard delete, so the definer functions need DELETE on the child rows and on the membership
-- itself (0003 gave app_definer only SELECT/INSERT/UPDATE here). Re-scoping deletes the grants that were dropped.
GRANT DELETE ON identity.membership_sites TO app_definer;
GRANT DELETE ON identity.memberships TO app_definer;
GRANT DELETE ON identity.sessions TO app_definer;

-- ---------------------------------------------------------------------------------------------------------------
-- Definer-owned functions (created as app_definer, their owner; EXECUTE revoked from PUBLIC, granted to app_api).

SET LOCAL ROLE app_definer;

-- List the tenant's members (one row when p_membership is given). last_seen_at comes from identity.sessions, which
-- app_api cannot read, so this has to be a definer function rather than a plain query. is_self marks the caller.
CREATE FUNCTION authn.members_list(p_tenant uuid, p_self uuid, p_membership uuid DEFAULT NULL)
RETURNS TABLE (membership_id uuid, user_id uuid, email text, display_name text, role_key text, scope_mode text,
               site_ids uuid[], status text, is_self boolean, last_seen_at timestamptz)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
    SELECT m.id, u.id, u.email, u.display_name, m.role_key, m.scope_mode,
           coalesce((SELECT array_agg(ms.site_id ORDER BY ms.site_id) FROM identity.membership_sites ms
                     WHERE ms.tenant_id = m.tenant_id AND ms.membership_id = m.id), '{}'::uuid[]),
           m.status, (m.id = p_self),
           (SELECT max(s.last_seen_at) FROM identity.sessions s WHERE s.tenant_id = m.tenant_id AND s.membership_id = m.id)
    FROM identity.memberships m
    JOIN identity.users u ON u.id = m.user_id
    WHERE m.tenant_id = p_tenant AND (p_membership IS NULL OR m.id = p_membership)
    ORDER BY lower(u.display_name), m.id
$$;

-- Set a membership's role, scope and status, and reconcile its site grants (only the changed grants are touched, so an
-- unchanged site does not needlessly end a live view). last_admin guard: the change must not leave the tenant without an
-- active company_admin. Changing one's own membership is rejected in the API, not here.
CREATE FUNCTION authn.member_update(p_tenant uuid, p_membership uuid, p_role text, p_scope_mode text,
                                    p_site_ids uuid[], p_status text) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE
    m identity.memberships%ROWTYPE;
BEGIN
    SELECT * INTO m FROM identity.memberships WHERE tenant_id = p_tenant AND id = p_membership FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'not_found' USING ERRCODE = 'P0001';
    END IF;
    IF (m.role_key = 'company_admin' AND m.status = 'active')
       AND NOT (p_role = 'company_admin' AND p_status = 'active')
       AND (SELECT count(*) FROM identity.memberships
            WHERE tenant_id = p_tenant AND role_key = 'company_admin' AND status = 'active') <= 1 THEN
        RAISE EXCEPTION 'last_admin' USING ERRCODE = 'P0001';
    END IF;
    UPDATE identity.memberships SET role_key = p_role, scope_mode = p_scope_mode, status = p_status
     WHERE tenant_id = p_tenant AND id = p_membership;
    IF p_scope_mode = 'sites' THEN
        DELETE FROM identity.membership_sites
         WHERE tenant_id = p_tenant AND membership_id = p_membership
           AND site_id <> ALL (coalesce(p_site_ids, '{}'::uuid[]));
        INSERT INTO identity.membership_sites (tenant_id, membership_id, site_id)
            SELECT p_tenant, p_membership, s FROM unnest(coalesce(p_site_ids, '{}'::uuid[])) AS s
            WHERE NOT EXISTS (SELECT 1 FROM identity.membership_sites ms
                              WHERE ms.tenant_id = p_tenant AND ms.membership_id = p_membership AND ms.site_id = s);
    ELSE
        DELETE FROM identity.membership_sites WHERE tenant_id = p_tenant AND membership_id = p_membership;
    END IF;
END $$;

-- Remove a membership: same last_admin guard, then delete its site grants, its auth sessions (no DELETE trigger exists
-- and sessions reference the membership) and the membership. The 0010 UPDATE triggers already ended any live viewer
-- session when the caller disabled the member; a member who still holds an open viewer session cannot be hard-removed
-- (that row references the membership) and the whole delete rolls back.
CREATE FUNCTION authn.member_remove(p_tenant uuid, p_membership uuid) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE
    m identity.memberships%ROWTYPE;
BEGIN
    SELECT * INTO m FROM identity.memberships WHERE tenant_id = p_tenant AND id = p_membership FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'not_found' USING ERRCODE = 'P0001';
    END IF;
    IF m.role_key = 'company_admin' AND m.status = 'active'
       AND (SELECT count(*) FROM identity.memberships
            WHERE tenant_id = p_tenant AND role_key = 'company_admin' AND status = 'active') <= 1 THEN
        RAISE EXCEPTION 'last_admin' USING ERRCODE = 'P0001';
    END IF;
    DELETE FROM identity.sessions WHERE tenant_id = p_tenant AND membership_id = p_membership;
    DELETE FROM identity.membership_sites WHERE tenant_id = p_tenant AND membership_id = p_membership;
    DELETE FROM identity.memberships WHERE tenant_id = p_tenant AND id = p_membership;
END $$;

-- Create an invitation. Uniform 'conflict' when the email is already a member of the tenant or already has a pending
-- invitation (the partial unique index is the backstop). The API validates the sites before calling.
CREATE FUNCTION authn.invitation_create(p_tenant uuid, p_email text, p_email_normalized text, p_role text,
                                        p_scope_mode text, p_site_ids uuid[], p_invited_by uuid, p_token_hash bytea,
                                        p_ttl_s integer) RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE
    v_id uuid;
BEGIN
    IF EXISTS (SELECT 1 FROM identity.memberships m JOIN identity.users u ON u.id = m.user_id
               WHERE m.tenant_id = p_tenant AND u.email_normalized = p_email_normalized) THEN
        RAISE EXCEPTION 'conflict' USING ERRCODE = 'P0001';
    END IF;
    IF EXISTS (SELECT 1 FROM identity.invitations
               WHERE tenant_id = p_tenant AND email_normalized = p_email_normalized AND status = 'pending') THEN
        RAISE EXCEPTION 'conflict' USING ERRCODE = 'P0001';
    END IF;
    INSERT INTO identity.invitations (tenant_id, email, email_normalized, role_key, scope_mode, invited_by_membership,
                                      token_hash, expires_at)
    VALUES (p_tenant, p_email, p_email_normalized, p_role, p_scope_mode, p_invited_by, p_token_hash,
            now() + make_interval(secs => p_ttl_s))
    RETURNING id INTO v_id;
    IF p_scope_mode = 'sites' THEN
        INSERT INTO identity.invitation_sites (tenant_id, invitation_id, site_id)
            SELECT p_tenant, v_id, s FROM unnest(coalesce(p_site_ids, '{}'::uuid[])) AS s;
    END IF;
    RETURN v_id;
END $$;

-- List a tenant's invitations, pending first. invited_by_name is the inviter's display name (if the membership remains).
CREATE FUNCTION authn.invitations_list(p_tenant uuid)
RETURNS TABLE (id uuid, email text, role_key text, scope_mode text, site_ids uuid[], status text,
               invited_by_membership uuid, invited_by_name text, created_at timestamptz, expires_at timestamptz,
               accepted_at timestamptz)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
    SELECT i.id, i.email, i.role_key, i.scope_mode,
           coalesce((SELECT array_agg(s.site_id ORDER BY s.site_id) FROM identity.invitation_sites s
                     WHERE s.tenant_id = i.tenant_id AND s.invitation_id = i.id), '{}'::uuid[]),
           i.status, i.invited_by_membership,
           (SELECT u.display_name FROM identity.memberships m JOIN identity.users u ON u.id = m.user_id
            WHERE m.tenant_id = i.tenant_id AND m.id = i.invited_by_membership),
           i.created_at, i.expires_at, i.accepted_at
    FROM identity.invitations i
    WHERE i.tenant_id = p_tenant
    ORDER BY (i.status = 'pending') DESC, i.created_at DESC
$$;

-- Revoke a pending invitation. Returns NULL when there is no such invitation for the tenant (API: 404), 'not_pending'
-- when it exists but is not pending (API: 409), 'revoked' on success.
CREATE FUNCTION authn.invitation_revoke(p_tenant uuid, p_id uuid) RETURNS text
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE
    v_status text;
BEGIN
    SELECT status INTO v_status FROM identity.invitations WHERE tenant_id = p_tenant AND id = p_id FOR UPDATE;
    IF NOT FOUND THEN
        RETURN NULL;
    END IF;
    IF v_status <> 'pending' THEN
        RETURN 'not_pending';
    END IF;
    UPDATE identity.invitations SET status = 'revoked' WHERE tenant_id = p_tenant AND id = p_id;
    RETURN 'revoked';
END $$;

-- Give a pending invitation a fresh token and expiry. Returns ('not_found' | 'not_pending', NULL, NULL) or
-- ('ok', email, role_key) so the API can mail the new link.
CREATE FUNCTION authn.invitation_resend(p_tenant uuid, p_id uuid, p_token_hash bytea, p_ttl_s integer)
RETURNS TABLE (r_result text, r_email text, r_role_key text)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE
    inv identity.invitations%ROWTYPE;
BEGIN
    SELECT * INTO inv FROM identity.invitations WHERE tenant_id = p_tenant AND id = p_id FOR UPDATE;
    IF NOT FOUND THEN
        RETURN QUERY SELECT 'not_found'::text, NULL::text, NULL::text;
        RETURN;
    END IF;
    IF inv.status <> 'pending' THEN
        RETURN QUERY SELECT 'not_pending'::text, NULL::text, NULL::text;
        RETURN;
    END IF;
    UPDATE identity.invitations SET token_hash = p_token_hash, expires_at = now() + make_interval(secs => p_ttl_s)
     WHERE tenant_id = p_tenant AND id = p_id;
    RETURN QUERY SELECT 'ok'::text, inv.email, inv.role_key;
END $$;

-- Public lookup by token hash (the accept-invite page, before sign-in). Raises token_invalid for a missing, expired,
-- revoked or expired-status invite and already_used once accepted, so nothing can be enumerated. needs_account is true
-- when no user yet exists for the invited email.
CREATE FUNCTION authn.invitation_lookup(p_token_hash bytea)
RETURNS TABLE (r_email text, r_company_name text, r_role_key text, r_needs_account boolean)
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE
    inv identity.invitations%ROWTYPE;
BEGIN
    SELECT * INTO inv FROM identity.invitations WHERE token_hash = p_token_hash;
    IF NOT FOUND OR inv.expires_at < now() THEN
        RAISE EXCEPTION 'token_invalid' USING ERRCODE = 'P0001';
    END IF;
    IF inv.status = 'accepted' THEN
        RAISE EXCEPTION 'already_used' USING ERRCODE = 'P0001';
    END IF;
    IF inv.status <> 'pending' THEN
        RAISE EXCEPTION 'token_invalid' USING ERRCODE = 'P0001';
    END IF;
    RETURN QUERY
    SELECT inv.email, t.name, inv.role_key,
           NOT EXISTS (SELECT 1 FROM identity.users WHERE email_normalized = inv.email_normalized)
    FROM platform.tenants t WHERE t.id = inv.tenant_id;
END $$;

-- Consume a pending unexpired invitation (FOR UPDATE). Creates the user and credentials when none exists (password hash
-- and display name required and supplied by the API) or reuses the existing user; adds the membership and its site
-- grants; marks the invitation accepted; opens a session. Mirrors authn.registration_complete. Replay -> already_used.
CREATE FUNCTION authn.invitation_accept(p_token_hash bytea, p_password_hash text, p_display_name text,
                                        p_session_hash bytea, p_idle_s integer, p_abs_s integer, p_ip inet, p_ua text)
RETURNS TABLE (r_tenant_id uuid, r_user_id uuid, r_membership_id uuid, r_session_id uuid)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE
    inv identity.invitations%ROWTYPE;
    v_user uuid; v_membership uuid; v_session uuid;
BEGIN
    SELECT * INTO inv FROM identity.invitations WHERE token_hash = p_token_hash FOR UPDATE;
    IF NOT FOUND OR inv.expires_at < now() THEN
        RAISE EXCEPTION 'token_invalid' USING ERRCODE = 'P0001';
    END IF;
    IF inv.status = 'accepted' THEN
        RAISE EXCEPTION 'already_used' USING ERRCODE = 'P0001';
    END IF;
    IF inv.status <> 'pending' THEN
        RAISE EXCEPTION 'token_invalid' USING ERRCODE = 'P0001';
    END IF;
    SELECT id INTO v_user FROM identity.users WHERE email_normalized = inv.email_normalized;
    IF v_user IS NULL THEN
        IF p_password_hash IS NULL OR p_display_name IS NULL THEN
            RAISE EXCEPTION 'token_invalid' USING ERRCODE = 'P0001';  -- needs an account but none was built for it
        END IF;
        INSERT INTO identity.users (email, email_normalized, display_name)
            VALUES (inv.email, inv.email_normalized, p_display_name) RETURNING id INTO v_user;
        INSERT INTO identity.user_credentials (user_id, password_hash) VALUES (v_user, p_password_hash);
    END IF;
    INSERT INTO identity.memberships (tenant_id, user_id, role_key, scope_mode)
        VALUES (inv.tenant_id, v_user, inv.role_key, inv.scope_mode) RETURNING id INTO v_membership;
    IF inv.scope_mode = 'sites' THEN
        INSERT INTO identity.membership_sites (tenant_id, membership_id, site_id)
            SELECT inv.tenant_id, v_membership, s.site_id FROM identity.invitation_sites s
            WHERE s.tenant_id = inv.tenant_id AND s.invitation_id = inv.id;
    END IF;
    INSERT INTO identity.sessions (token_hash, user_id, tenant_id, membership_id, idle_expires_at, absolute_expires_at,
                                   reauth_at, ip, user_agent)
    VALUES (p_session_hash, v_user, inv.tenant_id, v_membership, now() + make_interval(secs => p_idle_s),
            now() + make_interval(secs => p_abs_s), now(), p_ip, left(p_ua, 400))
        RETURNING id INTO v_session;
    UPDATE identity.invitations SET status = 'accepted', accepted_at = now(), accepted_membership = v_membership
     WHERE tenant_id = inv.tenant_id AND id = inv.id;
    RETURN QUERY SELECT inv.tenant_id, v_user, v_membership, v_session;
END $$;

-- ACLs set by the owner (app_definer): no authn function is executable by PUBLIC; app_api may call these.
REVOKE ALL ON FUNCTION
    authn.members_list(uuid, uuid, uuid),
    authn.member_update(uuid, uuid, text, text, uuid[], text),
    authn.member_remove(uuid, uuid),
    authn.invitation_create(uuid, text, text, text, text, uuid[], uuid, bytea, integer),
    authn.invitations_list(uuid),
    authn.invitation_revoke(uuid, uuid),
    authn.invitation_resend(uuid, uuid, bytea, integer),
    authn.invitation_lookup(bytea),
    authn.invitation_accept(bytea, text, text, bytea, integer, integer, inet, text)
    FROM PUBLIC;
GRANT EXECUTE ON FUNCTION
    authn.members_list(uuid, uuid, uuid),
    authn.member_update(uuid, uuid, text, text, uuid[], text),
    authn.member_remove(uuid, uuid),
    authn.invitation_create(uuid, text, text, text, text, uuid[], uuid, bytea, integer),
    authn.invitations_list(uuid),
    authn.invitation_revoke(uuid, uuid),
    authn.invitation_resend(uuid, uuid, bytea, integer),
    authn.invitation_lookup(bytea),
    authn.invitation_accept(bytea, text, text, bytea, integer, integer, inet, text)
    TO app_api;

SET LOCAL ROLE app_owner;
