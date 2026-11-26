# ADR 0002: Row-level security and tenant isolation

- **Status:** Accepted
- **Date:** 2026-11-26
- **Source:** decision log entries below (the log is authoritative; this ADR records them for the repository history).

## Context and decision

- **D-034 DB isolation base** (P1): Shared schema, RLS ENABLE+FORCE, composite (tenant_id,id) keys, roles app_api, app_worker, app_platform, app_backup and app_eraser (D-222) without superuser, definer functions in an allowlist with generated policies (D-221), UUIDv7 ids. Meta-tests fail on any unlisted table, policy, grant or route. *Why:* Existing strong design kept. *Replaces:* none (kept).
- **D-221 Definer access matrix** (P1): backend/tests/isolation/expected_catalog.py DEFINER_ACCESS {function: [(table, command, columns)]} is the only source. create_definer_function() generates policies definer_<cmd> TO app_definer (narrowest command, USING true) and column grants; the meta-test compares exactly. No BYPASSRLS, no FOR ALL definer policy. Each function version is listed (invite_accept v1 0006, v2 0008, v3 0020; session_resolve v1 0005, v2 0008, v3 0020). ISO-16 runs every definer against 2 seeded tenants. *Why:* NOBYPASSRLS definers would otherwise read 0 rows. *Replaces:* Closes SEC-R01; definer allowlist without policies.

## Consequences

Enforced by the tests named in the decisions and the acceptance matrix. A change needs a superseding decision and a new ADR revision.

## Spike P0-1 findings (2026-11-26, PASS-LOCAL, docs/evidence/spikes/P0-1.json)

Proved on PostgreSQL 18.7: FORCE RLS binds the table owner, no tenant context returns zero rows, cross-tenant writes are rejected, app_api cannot disable RLS, a SECURITY DEFINER function owned by app_definer reads nothing until a generated definer policy exists, the corrected CHECK rejects (NULL, NULL), uuidv7() works, and app_backup dump/restore keeps rows, policies and FORCE RLS. Two implementation requirements follow and are now in infrastructure/db/bootstrap.sql and the spike schema:

1. `GRANT app_definer TO app_owner WITH INHERIT FALSE, SET TRUE`: PostgreSQL 16+ requires SET on the target role for `ALTER FUNCTION ... OWNER TO app_definer`; INHERIT FALSE keeps app_owner from gaining app_definer's privileges or policies.
2. SECURITY DEFINER functions live in schema `authn`, where app_definer has CREATE (a new owner needs CREATE on the function's schema). app_definer gets only USAGE on data schemas, never CREATE.
