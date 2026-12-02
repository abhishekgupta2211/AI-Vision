-- 0013 ACL housekeeping (security review round 2). Header: expand
-- Two authn trigger functions kept PostgreSQL's default PUBLIC EXECUTE: authn.trg_camera_publish_epoch() (0010, missing
-- from its REVOKE list) and authn.trg_recorder_unowned_at() (0012). A trigger function cannot be called outside a
-- trigger, so neither was exploitable, but every other authn function revokes PUBLIC (0006, 0010): keep the rule "no
-- authn function is executable by PUBLIC" true without exceptions (backend/tests/test_migrations_catalog.py).
-- Both functions are owned by app_owner (created before any SET LOCAL ROLE in their files), and this file runs as
-- app_owner, so the REVOKE takes effect (a non-owner's REVOKE FROM PUBLIC is a silent no-op; see 0006).
REVOKE ALL ON FUNCTION authn.trg_camera_publish_epoch(), authn.trg_recorder_unowned_at() FROM PUBLIC;
