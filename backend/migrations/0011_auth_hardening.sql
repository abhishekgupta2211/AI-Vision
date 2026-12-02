-- 0011 authentication hardening (security review 2026-11-27: ACI-08, ACI-12, ACI-06). Header: expand
-- 1. authn.registration_email(token_hash) returns the email of a usable registration link, so the API can apply the
--    "do not use your email address" password rule before it hashes the password (ACI-12). It raises the same codes as
--    authn.registration_complete (token_invalid, already_used), so an unusable link is refused before any scrypt work
--    (ACI-06). authn.registration_complete still re-checks the link under FOR UPDATE.
-- 2. authn.rate_count(key, window) reads a fixed-window counter without counting a hit, and authn.rate_clear(keys)
--    resets counters. Login counts failures per (email, address) and per email, and a successful sign-in clears them
--    (ACI-08). Rows are reset, not deleted: app_definer has no DELETE on platform.rate_limits.

-- Definer-owned functions: created as app_definer, which owns every SECURITY DEFINER function (P0-1, 0006), so the
-- ACLs below are set by the owner (a non-owner's REVOKE FROM PUBLIC is a silent no-op).
SET LOCAL ROLE app_definer;

CREATE FUNCTION authn.registration_email(p_token_hash bytea) RETURNS text
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE
    req identity.registration_requests%ROWTYPE;
BEGIN
    SELECT * INTO req FROM identity.registration_requests WHERE token_hash = p_token_hash;
    IF NOT FOUND OR req.expires_at < now() THEN
        RAISE EXCEPTION 'token_invalid' USING ERRCODE = 'P0001';
    END IF;
    IF req.consumed_at IS NOT NULL OR EXISTS (SELECT 1 FROM identity.users WHERE email_normalized = req.email_normalized) THEN
        RAISE EXCEPTION 'already_used' USING ERRCODE = 'P0001';
    END IF;
    RETURN req.email_normalized;
END $$;

CREATE FUNCTION authn.rate_count(p_key text, p_window_s integer) RETURNS integer
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
    SELECT coalesce((SELECT r.hits FROM platform.rate_limits r
                     WHERE r.key = p_key AND r.window_start >= now() - make_interval(secs => p_window_s)), 0)
$$;

CREATE FUNCTION authn.rate_clear(p_keys text[]) RETURNS void
LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
    UPDATE platform.rate_limits SET hits = 0 WHERE key = ANY (p_keys) AND hits <> 0
$$;

REVOKE ALL ON FUNCTION authn.registration_email(bytea), authn.rate_count(text, integer), authn.rate_clear(text[]) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION authn.registration_email(bytea), authn.rate_count(text, integer), authn.rate_clear(text[]) TO app_api;

SET LOCAL ROLE app_owner;
