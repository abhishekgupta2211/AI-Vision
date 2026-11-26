# Archived design track: saas-core

> Superseded where docs/DECISIONS_LOG.md differs.

# SaaS core design: backend, database, security

Mark **[AV]** = AWAITING VALIDATION (cannot be proven on the dev machine, or not executed yet). No SQL or code below has been run.

## 0. Contradictions and additions to settle

| # | Finding | Decision used below |
|---|---|---|
| C1 | `__Host-` cookie on plain `http://localhost:8080`: Chromium's `__Host-` check appears to need a cryptographic scheme (from memory) [AV] | Cookie name is derived: `https` origin → `__Host-aiv_sid`; `http://localhost` → `aiv_sid` without Secure. Production start fails unless the origin is https. The e2e parity profile uses `https://app.localhost:8443`. |
| C2 | T6 gives the device only an ES256 **signing** key, but sealing needs ECDH | The edge generates two P-256 keys, `sign` and `enc`. Both are bound in the pairing proof of possession (PoP). |
| C3 | Immediate cookie revocation does not stop open SSE, WS or WHEP | SSE re-resolves the session every 15 s. Viewer sessions are linked to the browser session and kicked through the media denylist. WS closes on NOTIFY, with a 5 s poll as backstop. |
| C4 | The audit chain row-locks per tenant | Audit state changes and evidence access only, never heartbeats or token renewals. Viewer session **create** is audited; **renew** is not. Call audit last in the transaction. |
| C5 | Media ingest on TCP 443 and the app on TCP 443 cannot share one IP without L4 SNI routing | Use separate hostname + IP for ingest in DEPLOYMENT_GUIDE. Dev uses 8322. |
| C6 | Research suggested partitioned `events` | Not partitioned in v1: `UNIQUE(tenant_id,source_key)` and evidence FKs stay simple. Later path: RANGE partition on uuidv7 `id`, which keeps the two-column PK and FKs. Trigger: 30M rows. Only `app.health_samples` is partitioned. |
| C7 | `identity.users.email_norm`, token hashes, pairing selector and `edge_devices.id` are not tenant-leading unique keys | Documented exceptions. All are reached only through definer functions or are unguessable, and all are in the meta-test allowlist. |
| C8 | RLS cannot express site scope cheaply (array operators are not leakproof) | RLS = tenant. Site scope = a mandatory `SiteScope` in the repository layer plus an auto-enumerated matrix test. |
| C9 | A denied or failed action rolls back its own audit row | `audit_oob()` uses a separate short transaction. |
| C10 | Research used singular names | Use the brief's plural table names verbatim, so the mapping is only a schema prefix. |

---

## 1. PostgreSQL

### 1.1 Schemas, roles, bootstrap

Schemas (all owned by `app_owner`): `catalog` (global reference), `platform`, `identity`, `authn` (functions only), `app`, `media`, `billing`, `audit`, `jobs`, `ops` (also holds `alembic_version`). `REVOKE ALL ON SCHEMA public FROM PUBLIC`.

| Role | Attributes | Used by |
|---|---|---|
| app_owner | NOLOGIN | owns objects |
| app_migrator | LOGIN, member of app_owner | Alembic only; `env.py` issues `SET ROLE app_owner` |
| app_definer | NOLOGIN NOBYPASSRLS | owns SECURITY DEFINER functions. `GRANT app_definer TO app_owner WITH INHERIT FALSE, SET TRUE`. Never granted to a runtime role. |
| app_api | LOGIN | tenant API, edge API, WS gateway |
| app_worker | LOGIN | job worker and **internal API** (media agent, AI) |
| app_platform | LOGIN | super-admin process only |
| app_backup | LOGIN BYPASSRLS + `pg_read_all_data` | pg_dump only |

- Role settings: app_api `statement_timeout=15s, lock_timeout=5s, idle_in_transaction_session_timeout=30s`; app_worker 60s; every runtime role `search_path=pg_catalog`, `row_security=on`.
- Bootstrap: `infra/db/bootstrap.sql` (superuser, once). It includes `ALTER DEFAULT PRIVILEGES FOR ROLE app_owner, app_definer REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC`, with **no IN SCHEMA** (a per-schema form cannot remove the built-in default).

```sql
CREATE FUNCTION app.tenant_id() RETURNS uuid LANGUAGE sql STABLE PARALLEL SAFE
 AS $$ SELECT nullif(current_setting('app.tenant_id', true),'')::uuid $$;   -- same for app.user_id(), app.membership_id()

-- definer deploy order (avoids needing app_definer privileges afterwards)
GRANT USAGE, CREATE ON SCHEMA authn TO app_definer;         -- CREATE revoked at end of the migration
CREATE FUNCTION authn.f(...) ... SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$ fully qualified names $$;
REVOKE ALL ON FUNCTION authn.f FROM PUBLIC; GRANT EXECUTE ON FUNCTION authn.f TO app_api;
ALTER FUNCTION authn.f OWNER TO app_definer;                -- last; ACL is carried over
REVOKE CREATE ON SCHEMA authn FROM app_definer;
-- later CREATE OR REPLACE: SET LOCAL ROLE app_definer; ...; RESET ROLE; SET ROLE app_owner
```

### 1.2 RLS policy classes (every table belongs to exactly one)

| Class | RLS | Policies (exact) | Grants |
|---|---|---|---|
| **T** tenant | ENABLE+FORCE | `tenant_isolation FOR ALL TO app_api,app_worker USING (tenant_id=(SELECT app.tenant_id())) WITH CHECK (same)` | listed DML; never TRUNCATE/REFERENCES/TRIGGER |
| **TR** tenant, api read-only | ENABLE+FORCE | `tenant_read FOR SELECT TO app_api` + `tenant_isolation FOR ALL TO app_worker` | api SELECT |
| **TP** = T/TR + platform | +`platform_read FOR SELECT TO app_platform USING (true)` | | **column-list** SELECT to app_platform |
| **D** definer-only | ENABLE+FORCE | `definer_access FOR ALL TO app_definer USING(true) WITH CHECK(true)` | none to runtime roles |
| **+D** suffix | any class also needing definer access | `definer_access FOR <cmd> TO app_definer USING(true)`, narrowest command | column grants to app_definer |
| **U** user | ENABLE+FORCE | `self_or_member FOR SELECT TO app_api,app_worker USING (id=(SELECT app.user_id()) OR EXISTS (SELECT 1 FROM identity.memberships m WHERE m.user_id=users.id AND m.tenant_id=(SELECT app.tenant_id())))` | column SELECT; UPDATE of profile columns, self only |
| **P** platform | ENABLE+FORCE | `platform_all FOR ALL TO app_platform USING(true)` | app_platform only |
| **G** global reference | none (allowlisted) | none | SELECT to api/worker/platform; writes to app_platform on named tables |

### 1.3 Tables

**Conventions**
- `STD` = `tenant_id uuid NOT NULL REFERENCES platform.tenants(id)`, `id uuid NOT NULL DEFAULT uuidv7()`, `created_at/updated_at timestamptz NOT NULL DEFAULT now()`, `PRIMARY KEY (tenant_id,id)`.
- `rv` = `row_version int NOT NULL DEFAULT 1` (optimistic lock through `If-Match`).
- `SD` = `deleted_at timestamptz NULL` (soft delete).
- `fk(x)` = composite FK `(tenant_id,x_id)`; `fk3(x)` = `(tenant_id,site_id,x_id)` so the denormalised `site_id` cannot drift. Parents carry `UNIQUE(tenant_id,site_id,id)`.
- Nullable FKs use `ON DELETE SET NULL (x_id)`; all others NO ACTION. All times are timestamptz. All statuses are `text CHECK`.

**catalog (G)**

| Table | Columns / constraints |
|---|---|
| roles | key PK, scope(tenant/platform), name, description |
| permissions | key PK, scope, site_scoped bool, description |
| role_permissions | PK(role_key, permission_key), both FK |
| plans | key PK, name, is_public, sort |
| plan_versions | id PK, plan_key FK, version int, status(draft/published/retired), UNIQUE(plan_key,version) |
| plan_entitlements | PK(plan_version_id, feature_key), kind(limit/boolean/metered), int_value bigint NULL, bool_value NULL, CHECK one set (NULL limit = unlimited) |
| ai_modules | key PK, name, category, description, status(available/beta/planned/retired), version, config_schema jsonb, model jsonb{name,sha256,license}, sort |
| recorder_compatibility | id PK, manufacturer, model, firmware, adapter_key, onvif/rtsp/channel_enumeration/main_stream/sub_stream text(yes/no/partial/unknown), tested_status(supported/partial/unsupported/simulated_only/untested), validation_env(real_hardware/simulator/none), tested_at date, evidence_ref, limitations; UNIQUE(manufacturer,model,firmware); **CHECK (tested_status NOT IN ('supported','partial') OR (validation_env='real_hardware' AND tested_at IS NOT NULL AND evidence_ref IS NOT NULL))** |
| edge_releases | id PK, version UNIQUE, channel, seq bigint UNIQUE, manifest jsonb, signature bytea, status, min_supported |

**platform**

| Table | Class | Columns |
|---|---|---|
| tenants | special (policy on `id`): app_api SELECT + UPDATE(name,default_timezone) own row; worker SELECT own; platform FOR ALL; definer INSERT/SELECT | id PK uuidv7, ref text UNIQUE (`T-`+8 base20), name, status(active/suspended/closing/closed), suspend_mode(read_only/blocked) NULL, suspend_reason, suspended_at, suspended_by, country char(2), default_timezone, media_region, CHECK(status='suspended' ⇔ suspend_mode NOT NULL) |
| admin_users | P | id, email_norm UNIQUE, display_name, role_key FK, status, last_login_at |
| admin_credentials | P | admin_user_id PK, password_hash, totp_secret_enc bytea, totp_confirmed_at, last_totp_step bigint, failed_count, locked_until |
| admin_recovery_codes | P | id, admin_user_id, code_hash, used_at |
| admin_sessions | P | id, token_hash UNIQUE, admin_user_id, stage(password/full), idle_expires_at, absolute_expires_at, reauth_at, revoked_at, ip, ua |
| settings | P | key PK, value jsonb, updated_by, updated_at |
| service_accounts | P+D | id PK, kind(media_agent/ai_worker), name UNIQUE, node_id NULL, token_hash, status, last_seen_at |

**identity**

| Table | Class | Columns |
|---|---|---|
| users | U+D | id PK, email_norm UNIQUE (NFKC, casefold in app; plain text so no `lower()` index), email_display, display_name, locale, status(active/disabled/deleted), email_verified_at, last_login_at |
| user_credentials | D | user_id PK, password_hash, changed_at, failed_count, last_failed_at, locked_until |
| sessions | D | id PK, token_hash bytea UNIQUE, prev_token_hash bytea NULL, prev_valid_until, user_id, active_tenant_id, active_membership_id, auth_time, last_seen_at, idle_expires_at, absolute_expires_at, rotate_required bool, revoked_at, revoke_reason, ip, ua; FK(active_tenant_id,active_membership_id)→memberships; ix(user_id) |
| auth_tokens | D | id, kind(password_reset/email_verify), token_hash UNIQUE, user_id, expires_at, used_at |
| registration_requests | D | id, email_norm, display_name, password_hash, company_name, country, timezone, token_hash UNIQUE, expires_at, consumed_at, ip |
| memberships | T+D | STD, user_id FK users, role_key FK, all_sites bool, status(active/disabled/removed), version int, UNIQUE(tenant_id,user_id), ix(user_id), **CHECK(role_key<>'company_admin' OR all_sites)** |
| membership_sites | T+D | PK(tenant_id,membership_id,site_id), fk both |
| invitations | T+D | STD, email_norm, role_key, all_sites, site_ids uuid[], token_hash UNIQUE, status(pending/accepted/revoked/expired), expires_at, invited_by fk; partial UNIQUE(tenant_id,email_norm) WHERE pending |

**app** (class T unless stated)

| Table | Columns beyond STD, keys, indexes |
|---|---|
| companies | legal_name, trade_name, address jsonb, contact_email, contact_phone, industry, rv; UNIQUE(tenant_id) |
| sites (TP+D) | name, code, address jsonb, timezone (IANA), status(active/archived), contact jsonb, rv, SD; partial UNIQUE(tenant_id,name) WHERE deleted_at IS NULL |
| camera_groups / camera_group_members | name, scope(shared/private), owner_membership_id / PK(tenant_id,group_id,channel_id) |
| edge_devices (TP+D) | site_id fk, name, status(active/revoked/retired), fingerprint, hostname, os, agent_version, capabilities jsonb, update_channel, paired_at, paired_by, revoked_at/by/reason, last_public_ip inet, status_cached, status_changed_at, rv; UNIQUE(tenant_id,site_id,id); **UNIQUE(id)** |
| edge_device_keys +D | device_id fk, purpose(sign/encrypt), jwk jsonb, thumbprint, status(active/retiring/revoked), valid_from/to; UNIQUE(tenant_id,device_id,thumbprint) |
| edge_pairing_tokens +D | site_id fk, selector char(4), verifier_hmac bytea, status(active/claimed/awaiting_confirmation/confirmed/rejected/expired/burned/cancelled), failed_attempts, expires_at, created_by, claim_sign_jwk, claim_enc_jwk, client_nonce, challenge, client_info jsonb, claim_ip, device_id NULL, confirmed_by; **partial UNIQUE(selector) WHERE status IN (active,claimed,awaiting_confirmation)** |
| edge_sessions (TP+D) | PK(tenant_id,device_id); gateway_id, connection_id, epoch bigint, connected_at, last_seen_at, disconnected_at, close_code, remote_ip, proto, rtt_ms; fillfactor 70 |
| edge_state | PK(tenant_id,device_id); desired jsonb, desired_version bigint, desired_hash, reported jsonb, reported_version, applied_desired_version, reported_at, next_command_seq bigint |
| edge_commands +D | device_id fk, seq bigint, type, payload jsonb, payload_sensitive bool, state(queued/sent/acked/running/succeeded/failed/expired/superseded/cancelled), attempts, expires_at, sent_at, acked_at, finished_at, result jsonb, error_code, created_by NULL, idempotency_key; UNIQUE(tenant_id,device_id,seq); UNIQUE(tenant_id,device_id,idempotency_key); partial ix(tenant_id,device_id,seq) WHERE state IN (queued,sent,acked,running) |
| edge_diagnostics / edge_log_bundles | device_id, command_id, result jsonb / object_key, size, sha256, expires_at |
| recorders (TP) | site_id, edge_device_id fk3, name, manufacturer, model, firmware, adapter_key(onvif/hikvision_isapi/dahua_cgi/generic_rtsp), host, http_port, rtsp_port, use_https, rtsp_template jsonb, source(discovered/manual), compat_id NULL FK, discovered_channels jsonb, discovered_at, reported_state, reported_detail jsonb, reported_at, enabled, rv, SD; partial UNIQUE(tenant_id,edge_device_id,host,rtsp_port) WHERE deleted_at IS NULL |
| recorder_credentials | recorder_id fk, version int, secret_ref (`edge://device/recorder/vN`), origin(edge_local/dashboard_sealed), username_hint (masked), sealed_kid, status(pending_delivery/stored_on_edge/verified/auth_failed/superseded/lost), verified_at; UNIQUE(tenant_id,recorder_id,version). **No secret column** |
| camera_channels | site_id, recorder_id fk3, channel_no, source_token, name, location_label, forwarding_enabled bool DEFAULT false, live_profile(sub/main) DEFAULT 'sub', ai_enabled, status_cached, status_reason, status_changed_at, last_live_at, sort_order, rv, SD; UNIQUE(tenant_id,recorder_id,channel_no) (re-enumeration revives the same id) |
| streams | site_id, channel_id fk3, profile(main/sub/third), path_key char(26), codec, width, height, fps real, bitrate_kbps int, has_b_frames NULL, gop_ms, support(ok/unsupported_codec/b_frames/unknown), desired(stopped/running), epoch bigint, probe jsonb, probed_at; UNIQUE(tenant_id,channel_id,profile), UNIQUE(tenant_id,path_key) |
| stream_assignments +D | PK(tenant_id,stream_id); node_id FK media.media_nodes, region, epoch, lease_until, state |
| stream_runtime +D | PK(tenant_id,stream_id); node_id, ready, bytes_in, kbps, readers, tracks jsonb, last_bytes_at, last_report_at, ready_since; fillfactor 70 |
| stream_sessions +D | stream_id fk, node_id, epoch, mtx_session_id, protocol, started_at, ended_at, end_reason, bytes_in; ix(tenant_id,stream_id,started_at DESC) |
| viewer_sessions +D | stream_id, channel_id, site_id, kind(member/support), membership_id NULL, browser_session_id NULL, support_grant_id NULL, node_id, issued_at, expires_at, ended_at, end_reason, client_ip; partial ix WHERE ended_at IS NULL |
| ai_configurations | site_id, channel_id fk3, module_key FK, name, enabled, status(draft/active/paused/invalid), confidence real, sampling_fps real, min_duration_ms, confirm_n, confirm_m, cooldown_s, severity(info/low/medium/high/critical), schedule jsonb, params jsonb, version int, scene_ref jsonb, rv, SD; UNIQUE(tenant_id,channel_id,module_key) |
| ai_zones | ai_configuration_id fk, name, kind(include/exclude), polygon jsonb `[[x,y]…]` 0..1, 3–32 vertices, frame_w, frame_h, enabled, sort |
| ai_camera_leases +D | PK(tenant_id,channel_id); owner, fence bigint, expires_at, last_claimed_at |
| ai_camera_runtime | PK(tenant_id,channel_id); state(idle/starting/running/no_stream/error), fps_actual real, infer_ms real, last_frame_at, last_report_at, last_error, worker |
| events | site_id, channel_id NULL fk3, ai_configuration_id NULL, zone_id NULL, module_key, event_type, source(ai/system/manual), severity, status(open/acknowledged/resolved/false_positive), title, occurred_at (clamped ≤ now()+5 s), ended_at, ts_source, confidence real, track_ref, details jsonb, config_version, source_key, evidence_status(none/pending/partial/ready/failed), ack_by/at, resolved_by/at, resolution_note, legal_hold, expires_at, rv; UNIQUE(tenant_id,source_key); ix(tenant_id,occurred_at DESC,id), (tenant_id,site_id,occurred_at DESC), (tenant_id,channel_id,occurred_at DESC), (tenant_id,status,occurred_at DESC), partial(tenant_id,expires_at) WHERE NOT legal_hold |
| event_actions | event_id fk, action(ack/resolve/reopen/false_positive/comment), membership_id, note |
| event_evidence | event_id fk, kind(snapshot/clip), snapshot_id NULL, clip_id NULL, CHECK exactly one |
| snapshots +D | site_id, channel_id fk3, origin(event/manual), status(requested/uploading/ready/failed/deleting/deleted), captured_at, bucket, object_key, thumb_key, content_type, size_bytes, sha256, width, height, requested_by, error_code, expires_at, legal_hold |
| video_clips +D | as snapshots + stream_id, node_id, req_start, req_end, actual_start, actual_ms, partial bool, run_after, lease_owner, lease_until, attempts |
| retention_policies | site_id NULL, snapshot_days, clip_days, event_days; UNIQUE NULLS NOT DISTINCT(tenant_id,site_id) |
| notifications | membership_id fk, type, severity, title, body, entity_type, entity_id, site_id, read_at; ix(tenant_id,membership_id,created_at DESC), partial unread |
| notification_channels / _rules / _deliveries | kind(email/webhook), config jsonb, secret_enc, status / event_types text[], min_severity, site_ids uuid[], channel_ids uuid[], recipients jsonb, schedule, cooldown_s / state(queued/sending/sent/failed/dead/suppressed), attempts, last_error; UNIQUE(tenant_id,dedupe_key) |
| report_runs | kind, params, format(csv), state, object_key, requested_by, expires_at |
| status_transitions | entity_type, entity_id, site_id, from_status, to_status, reason, at; ix(tenant_id,entity_type,entity_id,at DESC) |
| health_samples (partitioned RANGE(at), weekly, **no default partition**) | tenant_id, at, entity_type, entity_id, metrics jsonb; PK(tenant_id,entity_id,at); RLS+FORCE on parent **and** each partition, no grants on partitions |
| user_preferences, live_layouts | per membership jsonb |
| idempotency_keys | PK(tenant_id,principal_id,key); method, path, request_hash, status, response jsonb, expires_at |
| support_grants (T + platform policies: SELECT all; INSERT WITH CHECK status='requested'; no UPDATE except column revoke) +D | admin_user_id, reason, scope_live, scope_evidence, channel_ids uuid[], status(requested/approved/denied/revoked/expired), requested_minutes, approved_by fk, starts_at, expires_at, CHECK(expires_at<=starts_at+interval '4 h') |

**media:** `media_nodes` (G; worker column UPDATE): id, region, hostname, ingest_url, whep_base, hls_base, rtsp_private_url, state(active/draining/down), last_report_at, capacity. `revocations` (D): id bigint identity PK, kind(device/stream/viewer/tenant/jti), subject text, min_epoch bigint NULL, tenant_id, expires_at.

**billing**

| Table | Class | Columns |
|---|---|---|
| subscriptions | TP, api read | STD, plan_version_id, status(trialing/active/past_due/grace/restricted/cancelled), period_start/end, trial_ends_at, grace_until, provider, external_id; partial UNIQUE(tenant_id) WHERE status<>'cancelled' |
| entitlement_overrides | TP, api read | feature_key, int_value, bool_value, reason, expires_at, admin_id |
| usage_counters | T | PK(tenant_id,meter), qty bigint |
| usage_events | T (worker INSERT) | meter, qty bigint, occurred_at, idempotency_key; UNIQUE(tenant_id,idempotency_key); purged at 35 d |
| usage_metrics | TP | PK(tenant_id,day,meter), qty bigint, peak bigint |
| billing_customers, billing_events | T / D | interface only; UNIQUE(provider,external_id) |

**audit:** `audit_logs` (TR+D): tenant_id (all-zero UUID = platform chain, no FK), seq bigint, id, created_at, actor_type(user/admin/device/service/system/anonymous), actor_id, actor_label, action, target_type, target_id, site_id, outcome(success/failure/denied), ip, ua, request_id, details jsonb (≤8 KB), prev_hash, hash; PK(tenant_id,seq); ix(tenant_id,created_at DESC),(tenant_id,action,created_at DESC). `chain_heads` (D): tenant_id PK, last_seq, last_hash. `anchors` (D): tenant_id, seq, hash, signed_at, location.

**jobs:** `jobs` (D; api/worker enqueue by function): id, tenant_id NULL, kind, payload, dedupe_key, priority, run_at, state(queued/running/succeeded/failed/dead), attempts, max_attempts, lease_until, worker, last_error; partial UNIQUE NULLS NOT DISTINCT(tenant_id,kind,dedupe_key) WHERE state IN (queued,running). `outbox` (T+D): STD, topic, site_id, required_permission, payload jsonb, relayed_at; partial ix WHERE relayed_at IS NULL. `schedules` (D). `worker_heartbeats` (D).

**ops** (UNLOGGED, D): `rate_limits`(key bytea, window_start, count), `replay_jti`(issuer, jti, expires_at).

**Brief name mapping:** identical plural names, only the schema differs. tenants→platform; users→identity; roles/permissions/ai_modules/recorder_compatibility→catalog; audit_logs→audit; subscriptions/usage_metrics→billing; all others→app.

### 1.4 Definer functions (owner app_definer unless noted)

| Function | EXECUTE | Purpose |
|---|---|---|
| authn.login_lookup(email) → user_id, hash, status, locked_until | api | ≤1 row |
| authn.login_result(user, ok, ip) | api | counters, lock |
| authn.session_create(user, hash, idle, abs, ip, ua) / session_rotate(old, new, tenant NULL) / session_revoke(hash, target NULL, scope) | api | the caller's token hash is the proof of identity |
| authn.session_resolve(hash) → user, tenant, membership, role, all_sites, site_ids[], tenant status/mode, flags | api | one round trip; touches last_seen at most every 60 s |
| authn.memberships_for(hash), sessions_list(hash) | api | |
| authn.registration_start(...), registration_complete(token_hash) | api | atomic provisioning |
| authn.reset_start(email, token_hash), reset_complete(token_hash, new_hash) | api | revokes all sessions |
| authn.invite_lookup(token_hash), invite_accept(token_hash, user NULL, hash NULL, name) | api | |
| authn.pairing_claim(selector, verifier_hmac, sign_jwk, enc_jwk, nonce, info, ip) → code, token_id, challenge | api | FOR UPDATE, +1 failure, burn at 5 |
| authn.pairing_prove(token_id, thumbprint), pairing_poll(token_id, thumbprint) | api | |
| authn.device_lookup(device) → tenant, site, status, keys | api | raises if >1 row |
| authn.jti_use(issuer, jti, exp) → bool | api | replay |
| authn.service_lookup(id) → token_hash, kind, node, status | worker | |
| media.apply_path_reports(node, jsonb) | worker | set-based update, only rows assigned to that node |
| media.claim_clips(node, n, lease), media.revocations_since(id), media.expected_set(node) | worker | |
| media.revoke(kind, subject, min_epoch, ttl) | api, worker, platform | tenant from context; platform variant takes a tenant |
| jobs.enqueue(kind, payload, dedupe, run_at, prio) | api, worker | tenant from context |
| jobs.enqueue_system(tenant, …), claim, heartbeat, complete, fail, outbox_claim, outbox_done, active_tenants(), presence_candidates(n), ai_claim, ai_renew, ai_release | worker | |
| audit.append(...), audit.append_auth(...) (platform chain, action must match `auth.%`) | api, worker | |
| audit.append_platform, audit.append_for_tenant(tenant, …) | platform | support actions |
| audit.verify(tenant, from, to) → ok, first_bad_seq | worker, platform | recompute + gapless check |
| platform.tenant_overview(), platform.support_open_stream(grant, channel, admin), platform.support_open_evidence(grant, kind, id, admin) | platform | checks the grant **row** (status, time, admin, scope), audits both chains, returns the minimal locator |
| ops.rate_hit(key, limit, window) | all runtime | |
| ops.ensure_partitions(), ops.drop_expired_partitions() | worker | **owner app_owner** (two named exceptions), no dynamic arguments |

```sql
-- audit.append core
v_t := app.tenant_id(); IF v_t IS NULL THEN RAISE EXCEPTION 'no tenant' USING ERRCODE='42501'; END IF;
SELECT last_seq,last_hash INTO v_seq,v_prev FROM audit.chain_heads WHERE tenant_id=v_t FOR UPDATE;
v_seq:=v_seq+1; v_ts:=clock_timestamp();
v_hash:=sha256(v_prev||convert_to(jsonb_build_object('t',v_t,'s',v_seq,'at',to_char(v_ts AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.US"Z"'),'a',p_action /* all fields */)::text,'UTF8'));
-- jobs.claim core
WITH q AS MATERIALIZED (SELECT id FROM jobs.jobs WHERE kind=ANY(p_kinds) AND attempts<max_attempts AND run_at<=now()
  AND (state='queued' OR (state='running' AND lease_until<now())) ORDER BY priority,run_at FOR UPDATE SKIP LOCKED LIMIT p_n)
UPDATE jobs.jobs j SET state='running',attempts=attempts+1,worker=p_worker,lease_until=now()+p_lease FROM q WHERE j.id=q.id RETURNING ...;
-- complete/fail only WHERE id=$1 AND worker=$2 AND attempts=$3; expired with attempts>=max -> 'dead'
```

### 1.5 Tenant context, migrations, backup

- **Session classes** (`app/db/session.py`)
  - `TenantSession`: `after_begin` runs `SELECT set_config('app.tenant_id',:t,true), …user_id, …membership_id`; raises if tenant is missing.
  - `SystemSession`: no tenant context (RLS returns 0 rows), used only for `authn.*`, `ops.*`, `jobs.claim`.
  - API: `Db = Annotated[AsyncSession, Depends(tenant_session, scope='function')]`.
  - SSE and WS: short `async with tenant_tx(tid)` blocks only.
- **Workers:** `job = claim()` → `async with tenant_tx(job.tenant_id)` → assert `app.tenant_id()` is not null → handler (asserts rowcounts) → `jobs.complete` in the **same** transaction.
- **Data migrations:** `app/db/migration_utils.py: rls_off(op,'app.x')` = `NO FORCE` → run → `SET CONSTRAINTS ALL IMMEDIATE` → `FORCE`, one transaction, mandatory `expect_rows=`. CI greps migrations for UPDATE/INSERT/DELETE on RLS tables outside the helper.
- **Partition detach:** inside `autocommit_block`.
- **Backup:** `infra/db/backup.(ps1|sh)`: `pg_dump -Fc` as app_backup. pg_dump emits FORCE pre-data and ENABLE/policies post-data, so a full restore works [AV: proven by `test_backup_restore`]. A managed provider without BYPASSRLS uses physical snapshots.
- **Revisions:** 0001 schemas/helpers, 0002 catalog, 0003 platform+identity+authn, 0004 audit+jobs+ops, 0005 companies+sites+membership_sites, 0006 billing, 0007 edge, 0008 recorders+cameras+streams, 0009 media, 0010 ai, 0011 events+evidence, 0012 notifications+reports, 0013 support+admin.

---

## 2. Permissions

CA = company_admin, SM = site_manager, SO = security_operator, V = viewer. **(t)** = tenant-level; the rest are site-scoped.

| Permission | CA | SM | SO | V |
|---|---|---|---|---|
| company.read (t) | x | x | x | x |
| company.update, user.read, user.manage, audit.read, usage.read, subscription.read, subscription.manage, support_grant.manage, retention.manage, site.create, site.delete, evidence.delete, evidence.hold (t) | x | | | |
| site.read, camera.read, live.view, event.read, evidence.read, notification.read | x | x | x | x |
| site.update, edge.pair, edge.manage (rename/update/transfer), edge.revoke, edge.restart, edge.diagnose, edge.logs, recorder.manage, recorder.credentials, camera.manage, ai.manage, event.export, report.export, notification.manage | x | x | | |
| edge.read, recorder.read, ai.read, live.view_main, camera.reconnect, event.ack, event.resolve, evidence.download, evidence.capture, report.read, group.manage | x | x | x | |

Platform roles: `platform_owner` (all), `platform_ops` (admin.tenant.read, edge_health.read, compat.manage, ai_module.manage, usage.read), `platform_support` (tenant.read, edge_health.read, support_grant.request, support_grant.use), `platform_billing` (tenant.read, subscription.manage, usage.read). Only owner gets tenant.suspend, config.manage, admin.manage, platform_audit.read.

**Enforcement**
- `require(perm)` returns a dependency giving `Principal(user_id, tenant_id, membership_id, role, permissions: frozenset, scope: SiteScope, session_id)`. It also writes `openapi_extra={'x-permission': perm}`; a route without it or a `@public` marker fails a test.
- `SiteScope(all: bool, ids: frozenset)`: `.where(col)` adds `col = ANY(:ids)`; `.assert_in(site_id)` raises NotFound. `SiteRepository.get/list` take `scope` as a **required** positional argument; the plain repository base refuses models that have `site_id`.
- Lists from scoped members are filtered silently. NULL-site rows (tenant events) are visible only to all-site members.
- Role and site set are read live on every request, so changes apply at once. A membership change sets `sessions.rotate_required`.
- Last-admin guard: lock the tenant row, count active CAs, 409 `last_admin`. A user cannot change their own role.
- Never read tenant_id from request or body. Pydantic models use `extra='forbid'`, and a test asserts no request model has a `tenant_id` field.

**Check order and codes**
1. No or bad session → 401
2. Tenant blocked → 403 `tenant_suspended`
3. Role lacks the permission → 403 `permission_denied`
4. Object missing, other tenant, or out of site scope → **404** (identical body)
5. Body reference id not visible → 422 `invalid_reference`
6. State → 409
7. Read-only or restricted → 403 `tenant_read_only` / 409 `entitlement_exceeded`
8. Stale `If-Match` → 412

---

## 3. API

Conventions: `/api/v1`, JSON, RFC 9457 errors `{type,title,status,code,detail,request_id,errors[]}`. Cursor paging `?limit=50(≤200)&cursor=` → `{items,next_cursor}`. `Idempotency-Key` accepted on every POST marked **I** (stored in the same transaction, 24 h; a different body hash → 409). `ETag`=row_version on rv resources. Times are RFC 3339 Z.

### 3.1 Tenant API

| Method + path | Permission | Summary |
|---|---|---|
| POST /auth/register · /auth/register/complete | public | 202 uniform · {token}→200 |
| POST /auth/login · /auth/logout · GET /auth/session | public / session | {user, memberships, active, permissions, tenant_state, csrf header name} |
| POST /auth/switch-tenant | session | {tenant_id}; rotates the session |
| POST /auth/password/forgot · /reset · /change | public / session | 202 · 204 · 204 |
| GET /auth/sessions · DELETE /auth/sessions/{session_id} · POST /auth/sessions/revoke-others | session | |
| POST /auth/invitations/lookup · /accept | public | token in body only |
| GET,PATCH /me · GET,PUT /me/preferences · GET,PUT /me/live-layouts | session | |
| GET /overview | site.read | counts derived on read (edges/cameras by status, open events, storage, usage) |
| GET,PATCH /company | company.* | |
| GET,POST(I) /sites · GET,PATCH,DELETE /sites/{site_id} | site.* | delete → 409 unless no active edges |
| GET /edges · GET,PATCH /edges/{edge_id} | edge.read / manage | |
| POST(I) /sites/{site_id}/edge-pairing-codes | edge.pair | 201 {pairing_id, code (once), expires_at} |
| GET /edge-pairings · GET /edge-pairings/{pairing_id} · POST …/confirm {match_code} · …/reject · …/cancel | edge.pair | shows hostname, IP, fingerprint, 6-digit code |
| POST /edges/{edge_id}/revoke {reason} · /transfer {to_edge_id} · /update | edge.revoke / manage | |
| POST(I) /edges/{edge_id}/commands {type,params} · GET list · GET /edges/{edge_id}/commands/{command_id} | per type | 202 {command_id}; type→permission map |
| POST(I) /edges/{edge_id}/discovery · /diagnostics · /logs · GET diagnostics, logs · POST /edges/{edge_id}/logs/{bundle_id}/access | edge.diagnose / logs | |
| GET /edges/{edge_id}/sealing-key | recorder.credentials | {kid, jwk, fingerprint} |
| GET,POST(I) /recorders · GET,PATCH,DELETE /recorders/{recorder_id} | recorder.* | |
| PUT /recorders/{recorder_id}/credentials | recorder.credentials | sealed envelope only; plaintext shape → 422 |
| POST(I) /recorders/{recorder_id}/test · /enumerate · GET …/channels · POST(I) …/channels/register | recorder.manage / camera.manage | register creates channels with forwarding off |
| GET /compatibility | recorder.read | |
| GET /cameras · GET,PATCH,DELETE /cameras/{camera_id} | camera.* | PATCH name, live_profile, ai_enabled |
| POST /cameras/{camera_id}/forwarding {enabled} · POST(I) /stream-test · /reconnect · GET /health · GET /streams | camera.manage / reconnect / read | |
| GET,POST /camera-groups · PATCH,DELETE /camera-groups/{group_id} · PUT …/members | group.manage | |
| POST /cameras/{camera_id}/viewer-sessions {profile} | live.view (main: live.view_main) | {viewer_session_id, token, expires_at, whep_url, hls_url, codec, status}; 409 `stream_not_live` + reason |
| POST /viewer-sessions/{viewer_session_id}/renew · DELETE | owner of session | new token, same id |
| GET /ai/modules · /ai/status · /ai/configurations · GET,PATCH,DELETE /ai/configurations/{ai_config_id} | ai.read / manage | |
| POST(I) /cameras/{camera_id}/ai-configurations · PUT /ai/configurations/{ai_config_id}/zones · POST …/activate · …/pause | ai.manage | planned module → 409 `module_not_available` |
| GET /events · /events/summary · /events/{event_id} · POST …/acknowledge · resolve · false-positive · reopen · comments · POST /events/bulk-acknowledge | event.* | |
| POST(I) /cameras/{camera_id}/snapshots | evidence.capture | 202, polled |
| GET /evidence (kind, site, camera, from, to) · GET /evidence/{evidence_kind}/{evidence_id} | evidence.read | |
| POST /evidence/{evidence_kind}/{evidence_id}/access {disposition} | read (inline) / download (attachment) | {url, expires_at}; audited |
| GET /evidence/content/{token} | token + same session | filesystem provider only; Range support |
| DELETE /evidence/{evidence_kind}/{evidence_id} · POST …/hold · …/release | evidence.delete / hold | |
| GET,PUT /retention-policies | retention.manage | clamped to plan maximum |
| GET /users · PATCH,DELETE /users/{membership_id} · GET /roles · GET,POST(I) /invitations · DELETE,POST /invitations/{invitation_id}(/resend) | user.* | |
| GET /notifications · POST /notifications/read · CRUD /notification-channels/{channel_id} (+/test) · CRUD /notification-rules/{rule_id} · GET /notification-deliveries | notification.* | |
| GET,POST(I) /reports · GET /reports/{report_id} · POST …/access · POST /events/export | report.* / event.export | |
| GET /audit-logs · GET /audit-logs/verify · POST /audit-logs/export | audit.read | |
| GET /usage · /usage/metrics · /subscription · /plans · POST /subscription/change-request | usage/subscription.* | change-request records intent; no payment |
| GET /support-grants · POST /support-grants/{grant_id}/approve · deny · revoke | support_grant.manage | |
| GET /realtime/stream | session | **SSE** |

**Realtime = SSE.** One-way, cookie-authenticated same-origin, plain HTTP through Caddy (`flush_interval -1`).
- Events: `{id, topic, entity, site_id}` invalidation hints only; the client refetches.
- Source: `jobs.outbox` under RLS, filtered by SiteScope and `required_permission`.
- Cursor = created_at with a 10 s overlap and a 2,000-id LRU dedupe (uuidv7 is not commit-ordered). Wake by NOTIFY `rt`, plus 3 s poll.
- 15 s keep-alive re-resolves the session; on revoke it emits `session_ended` and closes. Max age 30 min. Max 5 per user; the browser shares one via BroadcastChannel leader.

### 3.2 Edge API (`/edge/v1`, role app_api)

| Path | Auth | Summary |
|---|---|---|
| POST /pairing/start {code, sign_jwk, enc_jwk, client_nonce, host info} | code | {pairing_id, challenge, match_code}; uniform `invalid_code` |
| POST /pairing/prove | ES256 over SHA-256(challenge‖client_nonce‖selector‖tp(sign)‖tp(enc)) | awaiting_confirmation |
| POST /pairing/poll | signed request | pending / rejected / {device_id, issuer, control_url, site name} |
| POST /oauth/token | private_key_jwt (aud=issuer, exp≤60 s, jti single-use, ±120 s skew) | 600 s ES256 token; 401 includes server_time |
| WS /control (subprotocol `edge.v1.json`) | Bearer at handshake | control plane |
| POST /bandwidth-sink | Bearer | ≤25 MB, 1 per 10 min |
| PUT /log-bundles/{command_id} | Bearer, command owned by device | gzip ≤1 MiB |
| GET /updates/manifest | Bearer | signed manifest |

### 3.3 Internal API (`/internal/v1`, separate port, role app_worker, `Authorization: Service <id>.<secret>`)

| Path | Summary |
|---|---|
| POST /media/nodes/register · POST /media/nodes/report | report every 5 s: paths[{path, ready, bytes_in, bytes_out, readers, tracks, session_id}] → apply_path_reports |
| GET /media/revocations?after&wait=25 | long poll; agent start loads all, **fail closed** until loaded |
| GET /media/expected · GET /media/jwks | 60 s reconciliation set; ticket public keys |
| POST /media/clips/claim · /media/clips/{id}/upload-url · /complete · /fail | node-bound; complete carries actual_start, actual_ms, sha256 |
| POST /ai/leases/claim · /renew · /release | returns **lease_token** (ES256: tid, channel, fence, cfg version, 60 s), config, private RTSP URL, read ticket |
| POST /ai/runtime · POST /ai/events | tenant and channel come **only** from lease_token; stale fence → 409; duplicate source_key → 200 {duplicate:true}; returns snapshot upload slot |
| POST /frame-tasks/claim · /complete | manual snapshots (AI engine decodes); no claimer in 30 s → `failed: no_frame_source` |
| PUT /evidence/uploads/{token} | filesystem provider; S3 uses presigned PUT |

Denylist staleness at the agent: >120 s denies new reads, >900 s denies new publishes.

**Media ticket (ES256):** `iss, aud="media:"+node_id, sub, typ(pub|view|ai|support), tid, sid, path, act(publish|read), proto[], epoch, iat, exp, jti`. Publish 24 h (denylist + epoch for revocation, rotated by the edge at 70 % with jitter, no expireAt). View 15 min (expireAt). AI 15 min. Deny `srt` always in v1. Regex path `^t/[0-9a-hjkmnp-tv-z]{26}/s/[0-9a-hjkmnp-tv-z]{26}$`.

### 3.4 Super-admin API (`/admin/v1`, own process, port, cookie, role)

auth: POST /auth/login → stage=password; POST /auth/totp (or /totp/enroll, /totp/confirm) → full; POST /auth/reauth; logout; sessions. GET /tenants, /tenants/{id}; POST /tenants/{id}/suspend {mode,reason} · /activate · /close; GET,PUT /tenants/{id}/subscription; GET,POST,DELETE /tenants/{id}/entitlement-overrides; GET /tenants/{id}/usage; GET /edge-health; GET,POST,PATCH /compatibility; GET,PATCH /ai-modules; GET,POST /plans and /plans/{key}/versions (+/publish); GET,PUT /settings; GET /audit-logs, /audit-logs/verify; POST,GET /support-grants; POST /support-grants/{id}/stream · /evidence (reauth ≤10 min); CRUD /admins; CRUD /service-accounts; GET /media-nodes; GET /system/health. No route returns camera video, events or evidence without a grant.

---

## 4. Auth flows

| Flow | Steps |
|---|---|
| Register | Validate; HIBP-style bundled blocklist; hash; `registration_start` stores the request only (no user, no tenant). Always 202. Existing email → "account exists" mail. `complete` in one transaction: user, credential, tenant, company, CA membership, trial subscription, usage_counters, audit chain head, default retention and notification rule. |
| Email stance (no SMTP) | `AIV_EMAIL_PROVIDER=file` writes `.eml` to `var/mail`; `smtp` implemented and tested against a local fake; real delivery [AV]. `AIV_EMAIL_VERIFICATION=required` default; `auto` is dev-only (completes immediately; weakens anti-enumeration, documented). Production start refuses `file` or `auto`. |
| Login | Rate check → lookup → Argon2 verify (dummy hash if unknown, semaphore 3) → result → rehash if needed → new session. Delay after 5 failures, 15 min lock at 10. One message for every failure. One active membership → auto-selected. |
| Session | token 32 bytes, SHA-256 stored. Idle 12 h, absolute 14 d (configurable); admin 15 min / 12 h. Rotation on login, tenant switch, password change, rotate_required. The previous hash stays valid 30 s for concurrent requests. |
| Switch tenant | Membership must be active; new token; ends viewer sessions of the old tenant. |
| Reset | 256-bit, 30 min, single use, uniform 202; success revokes all sessions and notifies by mail. Change requires the current password and revokes others. |
| Invite | 7 d token bound to email_norm. Existing user must be logged in as that email; new user sets a password. Entitlement `users.max` is checked at invite **and** accept. site_ids revalidated at accept. |
| Admin TOTP | pyotp, secret AES-GCM encrypted, ±1 step, `last_totp_step` replay block, 10 recovery codes (80 bit, hashed). Enrolment forced at first login. First admin via `python -m app.cli admin create`. IP allowlist setting. |

- Passwords: min 15, max 128, no composition rules, NFC.
- **CSRF** (unsafe methods): `Sec-Fetch-Site: same-origin`, else exact `Origin`; neither → 403; plus `X-AIV-Request: 1` and `application/json` (uploads excepted). Login and register included. No CORS on the API.

| Rate limit | Value |
|---|---|
| login | 10/5 min per email-HMAC, 30/5 min per IP |
| register / forgot | 5/h per IP, 3/h per email |
| pairing start | 10/h per IP, 200/h global alarm |
| token endpoint | 12/min per device |
| viewer session | 60/min per member |
| evidence access | 120/min per member |
| general API | 600/min per member |
| commands | 30/min per device |

Key = HMAC(kind‖subject). 429 with Retry-After. Volumetric limits belong at the proxy. `X-Forwarded-For` only from `AIV_TRUSTED_PROXIES`.

---

## 5. Control plane

**Envelope:** `{v:1,type,id,seq,epoch,ts,corr?,payload}`; frames ≤256 KiB; Pydantic discriminated union in `packages/contracts`.
Edge→cloud: hello, heartbeat, reported, ack, result, ticket_request, log_hint. Cloud→edge: welcome, desired, command, ticket_grant, reconnect, error.

**Desired** (no secrets, no tickets):
```json
{"schema":1,"version":42,"device_id":"…","site":{"id":"…","timezone":"Asia/Kolkata"},
 "settings":{"heartbeat_s":15,"report_min_interval_s":5,"max_streams":16,"uplink_cap_kbps":null,"log_level":"info"},
 "recorders":[{"id":"…","enabled":true,"adapter":"hikvision_isapi","host":"192.168.1.20","http_port":80,"rtsp_port":554,"https":false,"rtsp_template":null,"credential":{"id":"…","version":3}}],
 "streams":[{"id":"…","channel_id":"…","recorder_id":"…","channel_no":1,"source_token":null,"profile":"sub","desired":"running","stop_reason":null,"path":"t/…/s/…","epoch":7,"restart_nonce":0,"ingest":{"node_id":"…","url":"rtsps://host:443","tls_fingerprint":null}}]}
```
**Reported** (ages, never edge wall-clock):
```json
{"schema":1,"version":118,"applied_desired_version":42,
 "agent":{"version":"0.1.0","os":"…","uptime_s":1,"media_engine":{"version":"1.21.4","up":true}},
 "host":{"cpu_pct":1,"mem_pct":1,"disk_free_mb":1,"clock_offset_ms":0},
 "recorders":[{"id":"…","state":"ok|unknown|network_unreachable|auth_failed|unsupported|error","auth_circuit":{"open":false,"retry_in_s":null},"device":{"manufacturer":"","model":"","firmware":""},"credential":{"id":"…","version":3,"state":"stored|missing"}}],
 "streams":[{"id":"…","epoch":7,"source":"idle|connecting|streaming|stalled|auth_failed|stream_unavailable|network_unreachable|unsupported","forward":"idle|connecting|forwarding|stalled|rejected","in_kbps":0,"out_kbps":0,"fps":0,"codec":"h264","state_age_s":3,"error":{"code":"","message":""},"retry_in_s":null,"interruptions_1h":0,"ticket_expires_in_s":80000}]}
```
`DesiredStateBuilder` rebuilds from tables in the mutating transaction (row lock on edge_state) and bumps the version only if the hash changes.

**Gateway**
1. Verify JWT → `device_lookup` (active) → `epoch+1`, new connection_id (supersedes the old socket: 4409) → hello within 10 s → welcome {epoch, server_time, desired_version} → send desired if newer → resend unacked commands by seq (window 8).
2. Every frame must carry the current epoch. Resend after 10 s unacked until expires_at.
3. Sensitive payloads are scrubbed to `{"scrubbed":true}` on ack or expiry.
4. LISTEN `gw_<id>` + 5 s poll. Max socket age 6 h → `reconnect` with 0–60 s jitter.

Close codes: 4401 auth, 4403 revoked, 4408 re-auth, 4409 superseded, 4413 too big, 4426 upgrade, 4429 slow down, 1012 drain.

Commands (TTL): discovery.start 60 s, recorder.probe 60, recorder.set_credentials 300, recorder.enumerate 90, recorder.forget 300, stream.test 60, stream.reconnect 30, edge.restart 120, edge.run_diagnostics 120, edge.collect_logs 120, edge.update 900, identity.rotate_key 300, edge.wipe 300. Start/stop is desired state, not a command.

**Credential sealing (chosen):** browser WebCrypto ECIES v1 = ephemeral P-256 ECDH → HKDF-SHA256 → AES-256-GCM, AAD `aiv-seal-v1|tenant|site|device|recorder|credential|version|kid`. The cloud only relays ciphertext, so a database leak or curious operator cannot read it. Limit: a malicious cloud could substitute the public key, so the fingerprint is shown on both UIs. Primary path stays entering the password in the edge UI.

### 5.1 Status derivation (`app/domain/status.py`, pure; server clock only; evaluated on every read)

Constants: HB 15, ONLINE 40, OFFLINE 75, DISC_GRACE 20, REPORT_FRESH 90, NODE_FRESH 20, BYTES_FRESH 12, START_GRACE 45 (seconds).

- **edge:** revoked → `revoked`; no session row → `never_connected`; disconnected_at set: age ≤20 `reconnecting`, else `offline`; last_seen age ≤40 `online`, ≤75 `unstable`, else `offline`.
- **recorder:** edge not online/unstable → `unknown(edge_offline)`; report age >90 → `unknown(stale)`; else the reported state.
- **media:** no assignment → `none`; node report age >20 → `unknown`; ready and last_bytes age ≤12 → `receiving`; ready → `stalled`; else `absent`. `last_bytes_at` moves only when bytes_in **increased**.

Camera, first match wins:

| # | Condition | Status (reason) |
|---|---|---|
| 1 | deleted | removed |
| 2 | tenant blocked | suspended |
| 3 | forwarding off | disabled |
| 4 | stream.support not ok/unknown | unsupported(codec / b_frames) |
| 5 | media receiving and (edge not online, ≥3 interruptions/10 min, or kbps <25 % of probe) | degraded(reason) |
| 6 | media receiving | **live** |
| 7 | media unknown | unknown(media_node_unreachable) |
| 8 | edge never_connected | pending |
| 9 | edge offline/reconnecting | edge_offline |
| 10 | recorder auth_failed / network_unreachable / unsupported | same name |
| 11 | source auth_failed / stream_unavailable / network_unreachable / unsupported | same name |
| 12 | desired newer than applied, or enabled ≤45 s ago | connecting |
| 13 | source streaming, media absent/stalled | degraded(not_reaching_cloud) |
| 14 | otherwise | offline(reason) |

`live` therefore requires fresh cloud-side byte evidence and is never inferred from edge claims.

**Stream-test mapping:** DESCRIBE ok → Connected; cloud receiving → Streaming; 401-after-credentials/403 → Authentication Failed; 404/453/503/timeout after connect → Stream Unavailable; no adapter or codec → Unsupported Recorder; TCP failure → Network Unreachable.

**Sweeper** (5 s, advisory-lock leader): writes status_cached, status_transitions, outbox. Notifications after 120 s debounce (edge or camera) plus recovery notice. List filters use status_cached (≤10 s lag); values shown are always derived.

### 5.2 Edge revocation

1. One transaction: device→revoked, keys→revoked, queued commands cancelled, epoch+1 on its streams, desired emptied, `media.revoke(device)` + per-stream min_epoch, credentials→lost, audit, outbox.
2. Relay NOTIFY → gateway sends 4403 (≤5 s by poll backstop).
3. Agent long poll returns → kicks publisher and readers, updates denylist.
4. Token endpoint → 401 `device_revoked`; outstanding 10 min tokens fail because every use checks device status.
5. Agent 60 s reconciliation kicks any session not in the expected set or lacking expiresAt (viewers).
6. The edge on 4403 stops the media engine, wipes DEK and state, and shows "Revoked".

Targets: control ≤5 s, media ≤5 s, hard bound 60 s.

---

## 6. Subscription, entitlements, usage

Effective value = unexpired override ?? plan_version value (cached 60 s, bust on outbox). Keys: limits `sites.max, edges.max, recorders.max, cameras.max, streams.forwarding.max, ai.cameras.max, users.max, viewers.concurrent.max, storage.gb, retention.snapshot_days.max, retention.clip_days.max, clip.seconds.max`; booleans `ai.module.<key>, reports.export, notifications.email, notifications.webhook, live.main_stream, recording.continuous` (false everywhere; not implemented).

`EntitlementService.reserve(meter,n)`: `SELECT … FOR UPDATE` on usage_counters in the caller's transaction, compare, increment; release on delete.

**Enforcement points:** create site, pairing confirm, recorder create, channel register, forwarding enable, AI activate, invite + accept, viewer session (rejects only the **new** viewer), retention PUT, export, channel create. Never on reconnect, heartbeat, ticket renewal, event ingest or clip upload. Over-limit after a downgrade: existing resources keep running, banner, only new ones blocked. Storage over quota: newest evidence still stored to 120 %, then oldest non-held is expired early with a notification.

| Capability | trialing/active | past_due, grace (14 d) | restricted | suspended read_only | suspended blocked | closing |
|---|---|---|---|---|---|---|
| login | yes | yes + banner | yes + banner | yes | CA only | CA only |
| forwarding, AI, events | yes | yes | **yes** | yes | stopped (desired stopped, edge control stays connected) | stopped |
| live view | yes | yes | yes | yes | no | no |
| evidence read/download | yes | yes | yes | yes | CA only | CA export |
| new resources | yes | yes | no | no | no | no |
| config edits | yes | yes | disable/delete only | no | no | no |

Transitions into suspended are only by an admin action, never by a billing job. Billing jobs can reach at most `restricted`. The provider is `ManualBillingProvider`; Stripe/Razorpay are interface only.

**Meters:** sites, edges, recorders, cameras, streams_forwarding(+peak), stream_seconds, ingest_bytes, egress_bytes, ai_camera_seconds, events, snapshots, clips, storage_bytes, users, viewer_seconds, recording_seconds (0, disabled). **Jobs:** `usage.gauges` hourly, `usage.media_window` 5 min (idempotency `node:stream:window`), `usage.rollup_daily`, `usage.recount` nightly (repairs counter drift, logs the difference).

---

## 7. Jobs, notifications, events, evidence, reports

| Job kind | Schedule/trigger |
|---|---|
| outbox.relay (loop 500 ms: NOTIFY coalesced 100 ms in its own transaction, enqueues notification jobs) | continuous |
| presence.sweep 5 s · commands.expire 10 s · assignments.reassign 30 s | interval |
| notify.dispatch, notify.deliver (retry 30 s·2^n, 6 tries, dead) | event |
| evidence.expire (batch 500 per tenant: mark deleting → delete object → deleted) · evidence.reconcile daily (orphans ≥24 h) | per tenant |
| events.expire · audit.verify · audit.anchor daily (signed head file; Object Lock bucket [AV]) | per tenant |
| report.generate · usage.* · billing.lifecycle · partitions.ensure/drop · cleanup.(sessions, idempotency, jti, rate_limits, outbox 24 h) | interval |

Max 4 running jobs per tenant in `claim`. Backoff full jitter, max_attempts 5 by default.

- **Notifications:** in-app, email (file, SMTP) and webhook are **implemented**. SMS, WhatsApp and push are Protocol only and not shown in the UI. Webhook: HMAC-SHA256 over `ts.body`, https only, DNS resolved then pinned, private/loopback/link-local/metadata ranges blocked, no redirects, 5 s, 64 KB.
- **Event ingest:** verify lease fence → validate config version and zone → clamp time → insert ON CONFLICT (tenant_id,source_key) DO NOTHING → snapshot row + upload slot → video_clips row (`run_after = ended + post_roll + 3 s`) → outbox. `evidence_status` is recomputed on each completion; clip shorter than 90 % of the request → `partial`.
- **ObjectStore Protocol:** `presign_put, presign_get, put, get_range, head, delete, list_prefix`. Key = `t/<tenant26>/ev/<yyyy>/<mm>/<random26>.<ext>`; every call takes tenant_id and asserts the prefix. FilesystemStore signs HMAC tokens bound to tenant, key, disposition, session and exp. Snapshot URLs 5 min, clips 15 min. Completion verifies size, sha256 and magic bytes.
- **Reports** (CSV + JSON, no PDF): events_summary, events_detail, camera_uptime (from status_transitions), edge_availability, ai_activity, user_activity. CSV cells starting `= + - @` are escaped. Seeded/simulated data is flagged.

---

## 8. Configuration, layout, operations

**Env (`AIV_`):** ENV, PUBLIC_ORIGIN, ADMIN_ORIGIN, EDGE_PUBLIC_URL, TRUSTED_PROXIES, API_HOST/PORT, INTERNAL_HOST/PORT, ADMIN_HOST/PORT, DB_API_DSN, DB_WORKER_DSN, DB_PLATFORM_DSN, DB_MIGRATOR_DSN, DB_POOL_SIZE, DB_MAX_OVERFLOW, SESSION_IDLE_S, SESSION_ABSOLUTE_S, ADMIN_SESSION_IDLE_S, ADMIN_SESSION_ABSOLUTE_S, ADMIN_IP_ALLOWLIST, ARGON2_M/T/P/CONCURRENCY, PASSWORD_MIN, EMAIL_VERIFICATION, EMAIL_PROVIDER, EMAIL_FROM, SMTP_HOST/PORT/USER/PASSWORD_FILE/TLS, MAIL_DIR, TOKEN_ISSUER, DEVICE_TOKEN_KEY_FILE, MEDIA_TICKET_KEY_FILE, LEASE_TOKEN_KEY_FILE, DATA_KEY_FILE (AES-GCM envelope), PAIRING_PEPPER_FILE, RATE_HMAC_KEY_FILE, PUBLISH_TICKET_TTL_S, VIEWER_TICKET_TTL_S, OBJECT_STORE(fs|s3), FS_ROOT, S3_ENDPOINT/REGION/BUCKET/KEY_FILE/SECRET_FILE, EVIDENCE_URL_TTL_S, CLIP_PRE_S, CLIP_POST_S, HEARTBEAT_S, EDGE_ONLINE_S, EDGE_OFFLINE_S, WS_MAX_BYTES, WS_MAX_CONNECTIONS, GATEWAY_ID, LOG_LEVEL, METRICS_ENABLED, WORKER_CONCURRENCY. Secrets come only from `*_FILE` or DSN env. `Settings` (pydantic-settings) fails fast on production with dev values.

```
backend/app/
  entrypoints/  tenant.py internal.py admin.py worker.py dev.py   # dev: api + internal + worker in one process
  core/         settings.py logging.py redaction.py errors.py problem.py ids.py(b32) clock.py crypto.py metrics.py pagination.py
  db/           base.py session.py roles.py migration_utils.py models/{catalog,platform,identity,sites,edge,recorder,stream,ai,event,evidence,notify,billing,audit,jobs}.py
  http/         middleware.py csrf.py cookies.py ratelimit.py idempotency.py principal.py permissions.py deps.py
  security/     passwords.py sessions.py totp.py device_auth.py media_tickets.py lease_tokens.py service_auth.py
  domain/       status.py entitlements.py permissions_catalog.py event_rules.py schedule.py
  modules/<name>/{router,schemas,service,repo}.py   # auth company sites edges pairing recorders cameras live ai events evidence users notifications reports audit usage support realtime overview
  edge_api/     pairing.py token.py updates.py sink.py
  gateway/      ws.py connection.py registry.py commands.py desired_state.py reported_state.py
  internal_api/ media.py ai.py evidence.py
  admin/        auth.py tenants.py plans.py compat.py modules.py support.py audit.py settings.py
  infra/        jobqueue.py eventbus.py locks.py objectstore/{base,fs,s3}.py mail/{base,file,smtp}.py webhook.py billing/{base,manual}.py
  workers/      runner.py scheduler.py outbox.py handlers/*.py
  cli.py        # admin create, service-account create, seed-demo, mail tail, keys generate, audit verify
backend/alembic/  backend/tests/{unit,integration,isolation,scale}/
```
Rules: routers have no SQL; services own transactions and audit; repos need tenant + scope; files ≤400 lines. Windows: no asyncio subprocess in the API. Pin exact versions.

- **Logging:** structlog JSON with request_id, tenant_id, actor. The redaction processor drops keys matching `(pass|secret|token|authorization|cookie|code|jwk|dsn|totp)`, and regexes strip `rtsps?://[^@\s]+@`, JWTs, `Bearer …`, pairing codes, signed-URL queries. Bodies are never logged.
- **Health:** `/healthz` (process), `/readyz` (DB, migration head, key files, object store write probe); `/metrics` on the internal port only.
- **Metrics:** http_requests_total, http_duration, db_pool_in_use, jobs_queued/dead, outbox_lag_s, notify_queue_usage, ws_connections, ws_supersedes, command_latency, edge_online, stream_receiving, hook_denies, evidence_failures, audit_verify_failures, rls_context_missing. No per-tenant labels.

---

## 9. Isolation test plan (`backend/tests/isolation/`)

DB fixture: session-scope migrated template, per-worker `CREATE DATABASE … TEMPLATE`, `fsync=off`. All connections assert `NOT rolsuper AND NOT rolbypassrls`. Superuser is used only for seeding and checksums.

| Class | Tests |
|---|---|
| TestCatalogAllowlist | every relation in the 10 schemas is listed in `expected_catalog.py` (class per table; unknown → fail); class T/TR/TP/D/U/P have RLS+FORCE; **exact** `pg_policies` rows; no policy `USING(true)` to app_api/app_worker; partitions: RLS+FORCE, zero grants; no matviews (relkind m); views `security_invoker` true/on/1; no TRUNCATE/REFERENCES/TRIGGER grants; exact column grants for app_platform; FKs between tenant tables start with tenant_id; unique indexes lead with tenant_id except the allowlist; no enum types; no timestamp-without-tz; SET NULL FKs use a column list; no app column name matching `password|secret|token` outside the allowlist |
| TestFunctions | all prosecdef: owner in allowlist, search_path pinned, `has_function_privilege('public',oid,'EXECUTE')` false for **every** function, exact EXECUTE grants; app.* helpers not definer |
| TestRoles | no super/bypass on runtime roles; `pg_auth_members`: no runtime role is (transitively) a member of app_definer/app_owner/app_migrator; app_definer has no CREATE |
| TestRlsBehaviour | parametrised over all T tables: A reads 0 of B; insert with B id → 42501; update/delete B → 0 rows; no context → 0 rows; cross-tenant composite FK → 23503; GUC is '' after tx (regression); rollback-to-savepoint keeps context |
| TestPoolReuse | pool_size=1: A, B, exception, cancellation, no-context sequence; 200 interleaved tasks on a pool of 3 |
| TestOwnerBackfill | plain owner UPDATE affects 0 rows; `rls_off` affects N and FORCE is restored; failure restores FORCE |
| TestBackupRestore | pg_dump as app_backup, restore, row counts + policies equal; dump as app_owner fails |
| TestDefinerAbuse | app_api cannot enumerate users, devices, sessions; audit tenant cannot be chosen; media.apply_path_reports ignores paths of other nodes |
| TestAuditChain | gapless under 20 concurrent writers; tamper/delete (as superuser) detected; UPDATE/DELETE denied to app roles |
| TestSupportGrant | no grant, expired, revoked, other admin, out-of-scope channel → denied; success writes both chains; app_platform has no SELECT on events/snapshots/video_clips |

**API matrix (`test_api_matrix.py`)**
- Iterate `app.routes` for tenant, edge, internal and admin apps. `PARAM_FACTORY[param]` returns tenant B's id; an unknown parameter **fails the test**, so new routes must register. `BODY_FACTORY[operation_id]` gives a valid body.
- Assertions per route: anonymous → 401 unless `@public`; missing `x-permission` → fail; each role without the permission → 403; A with B's path ids → 404 (a 422 counts as failure); A with own path ids and B's ids injected into each `*_id(s)` body field → 422 `invalid_reference`; same-tenant member without the site → 404; list responses contain none of B's UUIDs or canary strings (`CANARY_B_*` in every B text column); B's table checksums unchanged before/after; unsafe methods without CSRF headers → 403.
- `test_no_tenant_id_in_requests` over OpenAPI.

**Other:** `TestSse` (no B events; closes ≤20 s after revoke; site filter), `TestGateway` (device A frames naming B's streams/commands are ignored; stale epoch; revoked → 4403; duplicate command result), `TestPairing` (burn at 5, expiry, reuse, wrong site scope, no use before confirm, concurrent claim = 1 winner), `TestEntitlements` (20 concurrent creates at the limit; restricted tenant keeps streaming; billing job never suspends).

**Media tickets (`tests/isolation/test_media_tickets.py`, agent in-process):** A's ticket on B's path; publish↔read swap; wrong node aud; old epoch; denylisted device/viewer/tenant; `alg=none`/HS256/wrong kid; expired; path prefix/`..`/trailing slash/upper case; srt protocol; empty creds → 401; OPTIONS (id null) then POST both accepted; expireAt matches `^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$`; agent without a loaded denylist denies all. Live MediaMTX versions are marked `@media`.

**Evidence:** B's signed token or presigned URL replayed under A; token from another session; tampered key; traversal; expired.

**Scale (`-m scale`, opt-in, set-based `generate_series`, one DB, then ANALYZE):**

| Tier | Data | Purpose |
|---|---|---|
| 10 | full API-created fidelity | functional matrix |
| 100 | 2 sites, 2 edges, 16 cameras, 500 events each = 50k events | Locust 1 process, 20 users, regression only |
| 1000 | 2/2/8 and 500 events each = 500k events, 1M audit/outbox mix, ≈0.5 GB | EXPLAIN only |

EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) **as app_api with context** for every list endpoint query plus session_resolve, jobs.claim, presence_candidates, ai_claim: no Seq Scan on tables >10k rows, expected index name, shared buffers <300 per page, InitPlan executed once, timestamptz binds only. Skewed case: one tenant with 100k events. Real 1000-tenant concurrency, throughput numbers, managed-Postgres behaviour and Object Lock anchoring are [AV].

**Build order:** 0001–0004 + TestCatalogAllowlist/Roles/Functions/RlsBehaviour first (phase 1), API matrix harness with the first router (phase 2), gateway + pairing (3), media tickets + status (4), then each module must extend the factories.

### Critical Files for Implementation
- D:\AI Vision\infra\db\bootstrap.sql
- D:\AI Vision\backend\app\db\session.py
- D:\AI Vision\backend\app\http\principal.py
- D:\AI Vision\backend\app\domain\status.py
- D:\AI Vision\backend\tests\isolation\expected_catalog.py
