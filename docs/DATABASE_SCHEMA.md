# Database schema

> **Status: DESIGN.** Generated on 2026-11-26 from the reviewed blueprint v2. Nothing described here is implemented or tested yet; every capability is PLANNED, SIMULATED-ONLY, HARDWARE-DEPENDENT, PROVIDER-DEPENDENT, CLOUD-DEPENDENT, DEFERRED or UNAVAILABLE until its named test passes.
> Phase(s): P1 first migrations, then per migration. Where this document and [DECISIONS_LOG.md](DECISIONS_LOG.md) differ, the decision log wins (D-001).

## 1. Scope

Target: self-hosted PostgreSQL 18.7. **144 tables** in 9 schemas (app 62, platform 20, catalog 18, identity 14, billing 14, ops 6, audit 4, media 3, jobs 3), plus `authn` (functions only). Per phase: P1 34, P2 8, P3 18, P4 7, P5 9, P6 21, P7 22, P8 14, P9 1, P10 7, P11a 2, P11b 1. The M1-SIM chain 0001-0013 creates 89 tables; the P0-P8 run builds 133. Every table belongs to exactly one RLS class in `expected_catalog.py`; an unknown relation fails the meta-test.

### 1. Column and key conventions
| Rule | Definition |
|---|---|
| STD | `tenant_id uuid NOT NULL REFERENCES platform.tenants(id)`, `id uuid NOT NULL DEFAULT uuidv7()`, `created_at`, `updated_at timestamptz NOT NULL DEFAULT now()`, `PRIMARY KEY(tenant_id,id)` |
| rv / SD | `row_version int NOT NULL DEFAULT 1` (If-Match) / `deleted_at timestamptz NULL` |
| fk(x) / fk3(x) | Composite FK `(tenant_id,x_id)` / `(tenant_id,site_id,x_id)`. An fk3 parent carries `UNIQUE(tenant_id,site_id,id)`, so a denormalised site_id cannot drift |
| ON DELETE | Default NO ACTION. A nullable FK uses `SET NULL (x_id)` with a column list. CASCADE only on pure child rows (event_actions, event_evidence, rule targets/steps/recipients, escalations, attempts, scope rows, group members, push subscriptions, custom_role_permissions). Schedules are NO ACTION: losing a privacy schedule must never mean always-on |
| Global parents | Single-column FK allowed only to `platform.tenants`, `platform.legal_documents`, `platform.admin_users`, `identity.users`, `catalog.*`, `media.media_nodes` |
| Types | timestamptz only, statuses are `text CHECK` (no enum types), money is bigint minor units + `char(3)`, uuidv7 ids, jsonb size-capped by CHECK |
| Unique keys | Lead with tenant_id. Allowlisted exceptions: users.email_norm, admin email, token hashes, pairing selector (partial), edge_devices.id, tenants.ref, support_tickets.ref, invoices(series,number), payments(provider,external_ref), billing_accounts(provider,external_customer_id), service_accounts.name, catalog natural keys |
| Indexes | Tenant-leading btree, keyset `(occurred_at DESC,id DESC)`, partial indexes for queues and expiry, one index per composite FK whose parent can be deleted. No pg_trgm or array predicates under RLS (not leakproof) |
| Secrets | No plaintext credential, sealed blob, private key or provider secret column. Allowed: hashes, kid-tagged AES-GCM ciphertext (TOTP, push auth, phone), `secret_ref` names |
| Queues | snapshots, video_clips, export_jobs, notification_deliveries and notification_escalations are their own queues (lease_owner, lease_until, attempts). No parallel jobs row |

### 2. Roles (8; no runtime superuser, no runtime BYPASSRLS)

| Role | Login | Purpose |
|---|---|---|
| `app_owner` | NOLOGIN | Owns all objects |
| `app_migrator` | LOGIN | Runs migrations through `SET ROLE app_owner` |
| `app_definer` | NOLOGIN, NOBYPASSRLS | Owns the SECURITY DEFINER functions; reaches tables only through the generated `definer_<cmd>` policies (D-221) |
| `app_api` | LOGIN | Tenant API, edge gateway |
| `app_worker` | LOGIN | Jobs, outbox relay, internal API |
| `app_platform` | LOGIN | Super Admin process, column allowlist only (D-035) |
| `app_backup` | LOGIN | Backups: BYPASSRLS, or `backup_read` SELECT policies with `--enable-row-security` (D-095) |
| `app_eraser` | LOGIN, NOBYPASSRLS | Only principal allowed to DELETE for evidence expiry, customer delete and tenant purge (`AIV_DB_ERASER_DSN`); paired with a separate S3 eraser key, while the runtime object-store key cannot delete (D-222) |

No runtime role is a member of `app_definer` or `app_owner`. Tenant context is set only through `set_config('app.tenant_id', ..., true)` in the SQLAlchemy `after_begin` hook; `app.tenant_id()` returns NULL for an empty setting so a missing context matches no row.

**Generated policies.** `DEFINER_ACCESS` is one access matrix from which the narrow `definer_<cmd>` policies are generated for every table a SECURITY DEFINER function touches (D-221). Eraser policies `erase_select` and `erase_delete TO app_eraser USING (tenant_id = (SELECT app.tenant_id()))` are generated for every table marked `+E` or `+E(retain)` (D-222). `expected_catalog.py` lists every table, policy, grant, definer function and erasure class; any unlisted object fails the meta-test.

### 3. RLS classes (ENABLE+FORCE unless G)
| Class | Policies |
|---|---|
| T | `tenant_isolation FOR ALL TO app_api,app_worker USING/WITH CHECK (tenant_id=(SELECT app.tenant_id()))`; DML narrowed by grants |
| TR | SELECT to app_api; FOR ALL to app_worker, same predicate |
| TP | T or TR plus `platform_read FOR SELECT TO app_platform USING(true)` with a **column-list** grant |
| TS | T plus named app_platform policies (3 support tables) |
| D | `definer_access` to app_definer only; runtime roles have no grant |
| +D(cmd) | Extra definer policy, narrowest command, column grants |
| U | identity.users: self, or member of the current tenant |
| P | `platform_all TO app_platform` |
| G | No RLS, allowlisted: SELECT to api/worker/platform, writes to app_platform on named tables. Drafts are filtered in the repository |
| special | platform.tenants, policy on `id` |

RLS is tenant-only. Site and camera scope = mandatory `AccessScope{mode,site_ids,channel_ids}` argument on every repository whose model has site_id or channel_id (D-022), max 500 cameras (D-023).

**app_platform column allowlist (D-035):** companies(tenant_id,id,legal_name,trade_name,country,is_default,status,contact_email,contact_phone); sites(id,tenant_id,name,status); edge_devices(id,tenant_id,site_id,status,agent_version,os,proto_version,release_seq); edge_sessions(tenant_id,device_id,connected_at,last_seen_at,disconnected_at,close_code,proto,rtt_ms; never remote_ip); recorders(id,tenant_id,manufacturer,model,firmware,reported_state,compat_id); billing tables as marked; TS tables. Camera and user counts come only from definer `platform.tenant_overview()`. Never camera names, hosts, IPs, users, events or evidence.

The `E` marker (`+E`, `+E(retain)`) records the erasure class of each tenant table (D-222).

### 4. Migrations (one linear chain, D-013/D-014)

| Id | Phase | Contents |
|---|---|---|
| 0001 | P1 core | Schemas, app.tenant_id()/user_id()/membership_id(), create_definer_function helper (generates definer_<cmd> policies and column grants from DEFINER_ACCESS, D-221), RLS class helpers (also emit erase_select/erase_delete TO app_eraser on every tenant_id table, D-222). Roles stay in infrastructure/db/bootstrap.sql (adds app_eraser) |
| 0002 | P1 core | catalog.roles, permissions(level, delegable; incl. admin.tenant.residency), role_permissions, regions(country NOT NULL, buckets jsonb incl. replicas[]), features, plans, plan_versions, plan_entitlements |
| 0003 | P1 core | platform.tenants(home_region with UNIQUE(id,home_region), residency_mode, service_profile, closure incl. status_before_closing and closure_requested_by_kind, suspend_mode CHECKs, require_mfa; no purge_hold_reason), admin_users(country), admin_credentials, admin_recovery_codes, admin_sessions(stage enroll\|mfa\|full), admin_tokens, idempotency_keys, settings, service_accounts(region, az), legal_documents; identity.users, user_credentials, sessions(stage mfa\|full, mfa_at, reauth_at), auth_tokens, registration_requests(home_region, subdivision; no password_hash or display_name), memberships(scope_mode, last_seen_at, display_name_snapshot), invitations; base authn functions |
| 0004 | P1 core | audit.audit_logs(category, correlation_id; labels outside the hash), actor_labels, chain_heads, verify_self; jobs.jobs, outbox(audience, membership_id, site_id, channel_id, required_permission, correlation_id), schedules, definers jobs.admin_list/admin_retry/admin_discard (app_platform, no payload); ops.rate_limits, replay_jti, component_heartbeats |
| 0005 | P2 core | app.companies(is_default, onboarding), sites(company_id, country, subdivision), idempotency_keys(PK tenant_id, principal_id, operation_id, key; resource_id), consent_records(subject_key, UNIQUE(tenant_id,id,kind) and (tenant_id,id,kind,site_id)); identity.membership_sites; authn.session_resolve v1 (cameras mode = empty) |
| 0006 | P2 core | billing.subscriptions, entitlement_overrides, usage_counters; billing.recompute_profile; authn.registration_complete (consumes other open requests, writes cross_border consent), invite_accept v1 |
| 0007 | P3 core | app.edge_devices(policy_mode, proto_version), edge_device_keys, edge_pairing_tokens, edge_sessions, edge_state, edge_commands, edge_diagnostics, edge_log_bundles; pairing and device functions |
| 0008 | P3 core (group, schedule and scope UI P5) | catalog.recorder_compatibility; app.time_schedules, recorders(device_uid, edge_device_id NULL), recorder_credentials, camera_channels(channel_key partial UNIQUE WHERE deleted_at IS NULL, edge_allow_*, schedule and cached-status columns, ai_config_version), camera_groups(is_access_group), camera_group_members, streams(gop_ms, has_b_frames, declared_fps); identity.membership_cameras, membership_camera_groups; session_resolve v2, invite_accept v2 |
| 0009 | P4 core | media.media_nodes(region FK, UNIQUE(id,region), az, budgets max_publishers, max_readers, max_ingress_kbps, max_egress_kbps, max_disk_gb, capacity_source), revocations; app.stream_assignments(rec_mode, est_kbps, FKs (tenant_id,region) and (node_id,region)), stream_runtime(state, quality, fps_source, kbps_60s, bitrate_state), stream_sessions(transport), viewer_sessions(mode, qoe), status_transitions; media functions |
| 0010 | P6 core (clip and retention code P7) | app.snapshots(purpose, variant, integrity, stream_signature), video_clips(claim_deadline), retention_policies. No legal_hold |
| 0011 | P6 core | catalog.ai_modules(availability, regulatory_class), ai_module_versions, ai_models, ai_model_versions, ai_evaluations; platform.ai_rollouts, ai_workers(region, last_report_seq, camera_set_hash); app.tenant_ai_modules(consent_id, consent_kind ai_use), ai_module_defaults, ai_configurations, ai_zones, ai_rules, ai_config_revisions, ai_camera_leases, ai_camera_runtime; ai_claim/renew/release |
| 0012 | P6 core | app.events, event_actions (append-only, reason_code), event_evidence |
| 0013 | P7 core (end of M1-SIM chain) | app.notifications (in-app inbox, dedupe_key, event_id, channel_id) |
| 0014 | P5 completion | billing.usage_metrics, usage_checkpoints, usage_alerts; media.stream_stats_5m; catalog.plan_prices; billing.subscription_items, subscription_changes (app_api SELECT only), billing_accounts; definers billing.quote_change, confirm_change, cancel_change, apply_change; catalog.recorder_test_runs + evidence_run_id + supported trigger; recorder relocation and identity-evidence columns, recorder.relocate in command CHECK |
| 0015 | P7 completion | app.export_jobs, camera_daily_stats; catalog.retention_caps; retention_policies pending columns |
| 0016 | P7 completion | platform.notification_providers, definer notify_provider_counts; app.notification_settings, notification_preferences, notification_rules, notification_rule_targets, notification_rule_steps, notification_rule_recipients, notification_escalations, notification_cooldowns, notification_deliveries, notification_attempts (push_subscriptions moved to 0023, P9) |
| 0017 | P7 completion | billing.invoices, invoice_lines, payments (partial uniques; manual payments tenant-keyed), invoice_sequences; auth_tokens kind billing_email_verify; definer billing.verify_billing_email (+D UPDATE billing_email_verified_at) |
| 0018 | P7 completion | app.support_tickets, support_ticket_messages, support_ticket_refs |
| 0019 | P8 completion | app.support_grants(ticket_id, cross_border consent FK with consent_kind; no channel_ids, no offered), support_grant_cameras, viewer_sessions.support_grant FK, platform.support_* definer functions incl. support_open_ref |
| 0020 | P8 completion | identity.custom_roles, custom_role_permissions, user_totp, user_recovery_codes; memberships and invitations custom_role_id; auth_tokens kinds; service_accounts rotation columns (rotate_required); app.site_privacy_profiles; invite_accept v3, session_resolve v3 |
| 0021 | P8 completion | platform.tenant_purges(counts {pre, deleted, post}), account_recoveries (two-admin CHECK), replay_ledger (renamed from erasure_ledger; kind, subject_ids), cost_rates; ops.backup_runs(restore_fence_at), error_groups; definer audit.expire_closed_chain; auth_tokens kind recovery_cancel. ai_quality_daily moved to 0024 |
| 0022 | P8 completion | catalog.edge_releases(kind binary\|trust_bundle); edge_devices update and retire columns; edge_pairing_tokens.replaces_device_id (API field replaces_edge_id, replacement P8 only, D-229); edge_device_keys rotation columns; edge_diagnostics full columns; edge_commands CHECK adds identity.rotate_key, edge.update, edge.bandwidth_test |
| 0023 | P9 | app.recorders local_recording, local_recording_at; recorder_compatibility historical_search, historical_replay, playback_notes; app.push_subscriptions (web push, PROVIDER-DEPENDENT; moved from 0016) |
| 0024 | P10 | app.recording_configs(consent_kind continuous_recording, consent FK incl. site_id), recording_segments, recording_days; support_grants.scope_recording; retention recording columns; platform.ai_quality_daily (moved from 0021, D-189) |
| 0025 | P10 | billing.provider_events; app.contact_points; ops.provider_callbacks |
| 0026 | P11a (audit.anchors, security_incidents); P11b (cost_allocations, ai_workers lease columns, partitions and segment manifests at triggers) | audit.anchors; platform.security_incidents, cost_allocations; ai_workers lease columns; events partition swap and segment manifests only when their 30M-row triggers fire |

Headers expand/contract/data are linted. Contract runs at least one release and 7 days later. No down-migration. Data changes on RLS tables only through `rls_off(table, expect_rows=)`. FKs to a later table are added by the later migration.

### 5. FK summary
- Tenancy: regions > tenants > companies > sites (NOT NULL company_id). users > memberships > membership_{sites,cameras,camera_groups}. The group scope FK includes `is_access_group=true`; custom role permissions FK to `(key,delegable=true)`.
- Edge/camera: sites > edge_devices > keys, sessions, state, commands, diagnostics, bundles. recorders.edge_device_id NULL, fk3 same site. recorders > credentials, camera_channels (fk3) > streams > assignments, runtime, sessions, stats. time_schedules < camera_channels, ai_rules, notification_rules, recording_configs.
- AI: ai_modules > module_versions; ai_models > model_versions > evaluations, rollouts. camera_channels > ai_configurations > ai_rules > (nullable) ai_zones through `(tenant_id,channel_id,zone_id)`.
- Events: camera_channels, recorders, edge_devices, ai_rules, ai_configurations, ai_zones, ai_model_versions < events > actions, evidence (> snapshots | video_clips), escalations > deliveries > attempts.
- Billing: plan_versions > subscriptions > items, changes, invoices > lines, payments. tenants > billing_accounts, usage_*.
- Support: support_tickets > messages, support_grants (NOT NULL ticket) > viewer_sessions. consent_records < support_grants, tenant_ai_modules, recording_configs.

### 6. Retention jobs (worker, per tenant, batch 500 unless stated; (p) = proposed)
| Job | Every | Rule |
|---|---|---|
| evidence.expire | 10 min | snapshots, clips: deleting > object delete (all versions) > deleted; tombstone 90 d |
| evidence.reconcile | daily | orphan objects >= 24 h; 1 % re-hash |
| events.expire | daily | evidence first, then rows; one audit row {count,through}; CHECK event_days >= greatest(snapshot_days,clip_days) |
| recordings.expire (P10) | 10 min | object then row, 1000 keys; bucket lifecycle max+7 d |
| exports.expire | hourly | object 72 h (csv/jsonl) or 7 d (bundle, range, tenant data); row 90 d |
| stream.prune | daily | stats_5m 14 d; stream and viewer sessions 90 d; status_transitions 400 d |
| usage.prune | daily | tenant/site 400 d, channel 100 d; checkpoints 24 h after closed; alerts, daily stats, recording_days 400 d; quoted/expired changes 30 d |
| notify.prune | daily | inbox, deliveries, attempts 90 d (cfg); cooldowns 7 d idle; push 180 d unused; callbacks 30 d |
| edge.prune | daily | commands 90 d (sensitive payload scrubbed on ack/expiry); diagnostics 90 d and 200 newest; bundles at expires_at, 30 d (p); pairing 30 d; revoked keys and superseded credentials 400 d |
| auth.prune | hourly | sessions 30 d after end; auth_tokens 7 d after expiry; registrations 24 h; invitations 90 d; jti at exp; idempotency 24 h |
| ai.prune | daily | revisions when superseded and older than event_days; soft-deleted zones/rules/configs with no referencing event; workers 7 d; quality 400 d; reference frames 24 h unless referenced |
| jobs.prune | hourly | succeeded 7 d; dead 90 d after resolution; outbox 24 h; heartbeats 7 d; error groups 30 d; backup_runs, provider_events 400 d |
| support.prune | daily | grants 400 d after end; closed tickets 730 d (cfg) and no grant left |
| audit | - | >= 400 d; live chains are not trimmed before the P11a checkpoint |

Effective retention = min(configured site ?? tenant, plan cap, country cap). User shortening applies after 24 h, plan clamp after 7 d notice.

### 7. Erasure order (platform.purge_step as app_eraser, resumable, counts {pre, deleted, post} in tenant_purges; D-059, D-060, D-222)
0. Guard: closing, purge_after passed, and refuse while suspend_reason = legal_order (there is no purge hold); status purging, profile closed.
1. Stop access: signed revocation notices, edge keys, media.revoke(tenant), sessions, tokens, invitations.
2. Cancel jobs, deliveries, escalations, exports; drop outbox rows.
3. Agents delete buffer and spool; wait for ack.
4. Objects: delete `t/{tid26}/` in evidence, recordings, exports and log-bundle buckets incl. versions and multipart; list must be empty.
5. Rows, child to parent: attempts, deliveries, escalations, cooldowns, rule children, rules, preferences, settings, push, phones, inbox > exports, daily stats, recording_* > evidence links, actions, status_transitions, events, clips, snapshots > AI runtime, leases, revisions, rules, zones, configs, defaults, activations > viewer/stream sessions, stats, runtime, assignments, revocations > grants, messages, tickets > scope rows, group members, groups, streams, channels, credentials, recorders > edge children, edges > retention, privacy profiles, schedules, consents > usage_*, overrides, changes > billing_accounts.company_id NULL > role permissions, memberships, custom roles > idempotency, sites, companies.
6. Users with no other membership: anonymise; delete credentials, TOTP, codes.
7. Residual scan of every tenant_id table = 0 except the allowlist: tombstone, subscriptions, subscription_items, billing_accounts, invoices, invoice_lines, payments (only if an invoice was issued), audit chain, tenant_purges, replay_ledger.
8. Tombstone, replay_ledger row + object copy, certificate into the platform chain.
9. At 400 d delete the tenant audit chain; head hash stays in the platform chain.

After any restore the service refuses to serve until replay_ledger (object copy) is replayed (D-060). Camera, site, evidence and user erasure run the matching subset and also write the ledger.

### 8. Partition and scale triggers (none earlier; no partitioned table in v1)
| Trigger | Action |
|---|---|
| events > 30M rows | RANGE on uuidv7 id, monthly, no default partition; PK kept; source_key uniqueness moves to a dedupe table; policy repeated on every partition, zero grants on partitions; detach in an autocommit block |
| recording_segments > 30M | compact to hourly manifests |
| > 200 AI lease updates/s | validity moves to ai_workers |
| > 100 client connections | PgBouncer transaction mode; LISTEN, advisory locks, migrations direct |
| outbox p95 > 2 s or > 8 API replicas | Valkey |

### 9. Stores outside PostgreSQL
Edge `state.db` (SQLite, AES-GCM under a DPAPI-wrapped key; crypto-erase only on signed revocation, unpair or uninstall), media agent upload journal, AI spool.db, keyring files under AIV_KEYS_DIR, `contracts/jurisdictions.yaml`, object buckets.

### 10. Brief B section 23 coverage
Each listed entity maps to one table: entitlements = catalog.features + plan_entitlements + billing.entitlement_overrides; evidence = event_evidence + snapshots + video_clips; recordings = recording_configs/segments/days (P10); delivery attempts = notification_attempts; compatibility = recorder_compatibility + recorder_test_runs; AI model versions = ai_model_versions; pairing tokens = edge_pairing_tokens. Others keep the same plural name.

## ER diagrams

### 1. Identity and tenancy

```mermaid
erDiagram
  REGIONS ||--o{ TENANTS : home_region
  REGIONS ||--o{ REGISTRATION_REQUESTS : home_region
  TENANTS ||--|{ COMPANIES : has
  COMPANIES ||--o{ SITES : owns
  USERS ||--o| USER_CREDENTIALS : password
  USERS ||--o| USER_TOTP : mfa_P8
  USERS ||--o{ USER_RECOVERY_CODES : codes_P8
  USERS ||--o{ SESSIONS : signs_in
  USERS ||--o{ AUTH_TOKENS : mail_tokens
  USERS ||--o{ MEMBERSHIPS : joins
  TENANTS ||--o{ MEMBERSHIPS : has
  TENANTS ||--o{ INVITATIONS : sends
  ROLES |o--o{ MEMBERSHIPS : built_in
  ROLES ||--o{ ROLE_PERMISSIONS : grants
  PERMISSIONS ||--o{ ROLE_PERMISSIONS : listed_in
  CUSTOM_ROLES |o--o{ MEMBERSHIPS : custom_P8
  CUSTOM_ROLES ||--o{ CUSTOM_ROLE_PERMISSIONS : grants
  PERMISSIONS ||--o{ CUSTOM_ROLE_PERMISSIONS : delegable_only
  MEMBERSHIPS ||--o{ MEMBERSHIP_SITES : sites_mode
  SITES ||--o{ MEMBERSHIP_SITES : in_scope
  MEMBERSHIPS ||--o{ MEMBERSHIP_CAMERAS : cameras_mode
  CAMERA_CHANNELS ||--o{ MEMBERSHIP_CAMERAS : in_scope
  MEMBERSHIPS ||--o{ MEMBERSHIP_CAMERA_GROUPS : cameras_mode
  CAMERA_GROUPS ||--o{ MEMBERSHIP_CAMERA_GROUPS : access_group_only
  LEGAL_DOCUMENTS ||--o{ CONSENT_RECORDS : text_version
  TENANTS ||--o{ CONSENT_RECORDS : gives
  MEMBERSHIPS ||--o{ CONSENT_RECORDS : accepted_by
  SITES ||--o| SITE_PRIVACY_PROFILES : facts_P8
  ADMIN_USERS ||--o| ADMIN_CREDENTIALS : set_at_activation
  ADMIN_USERS ||--o{ ADMIN_TOKENS : activate_reset
  ADMIN_USERS ||--o{ ADMIN_SESSIONS : signs_in
  ADMIN_USERS ||--o{ ADMIN_RECOVERY_CODES : codes
  TENANTS {
    uuid id PK
    text ref UK
    text status
    text suspend_mode
    text status_before_closing
    text service_profile
    text home_region FK
  }
  MEMBERSHIPS {
    uuid tenant_id PK
    uuid id PK
    uuid user_id FK
    text role_key FK
    uuid custom_role_id FK
    text scope_mode
    timestamptz last_seen_at
  }
  SITES {
    uuid tenant_id PK
    uuid id PK
    uuid company_id FK
    char country
    text timezone
  }
  ADMIN_TOKENS {
    uuid id PK
    text kind
    bytea token_hash UK
    uuid admin_user_id FK
    uuid approved_by FK
    timestamptz expires_at
  }
```

### 2. Billing, entitlements and usage

```mermaid
erDiagram
  PLANS ||--|{ PLAN_VERSIONS : versions
  PLAN_VERSIONS ||--o{ PLAN_ENTITLEMENTS : limits
  FEATURES ||--o{ PLAN_ENTITLEMENTS : defines
  PLAN_VERSIONS ||--o{ PLAN_PRICES : prices
  TENANTS ||--o{ SUBSCRIPTIONS : has
  PLAN_VERSIONS ||--o{ SUBSCRIPTIONS : on
  SUBSCRIPTIONS ||--o{ SUBSCRIPTION_ITEMS : addons
  FEATURES ||--o{ SUBSCRIPTION_ITEMS : component
  SUBSCRIPTIONS ||--o{ SUBSCRIPTION_CHANGES : changes_via_definers
  TENANTS ||--o{ ENTITLEMENT_OVERRIDES : overrides
  FEATURES ||--o{ ENTITLEMENT_OVERRIDES : key
  TENANTS ||--o| BILLING_ACCOUNTS : billed_to
  COMPANIES |o--o{ BILLING_ACCOUNTS : legal_entity
  SUBSCRIPTIONS ||--o{ INVOICES : bills
  INVOICES ||--|{ INVOICE_LINES : lines
  INVOICES ||--o{ PAYMENTS : paid_by
  INVOICES |o--o{ INVOICES : credit_note_of
  INVOICE_SEQUENCES ||--o{ INVOICES : numbers
  TENANTS ||--o{ USAGE_COUNTERS : live_limits
  TENANTS ||--o{ USAGE_METRICS : daily
  TENANTS ||--o{ USAGE_CHECKPOINTS : deltas
  TENANTS ||--o{ USAGE_ALERTS : thresholds
  COST_RATES ||--o{ COST_ALLOCATIONS : priced_P11b
  SUBSCRIPTIONS {
    uuid tenant_id PK
    uuid id PK
    uuid plan_version_id FK
    text status
    date period_end
    timestamptz service_stop_at
  }
  INVOICES {
    uuid tenant_id PK
    uuid id PK
    text series UK
    text number UK
    text status
    bigint total_minor
  }
  USAGE_METRICS {
    uuid tenant_id PK
    date day PK
    text meter PK
    text dim_kind PK
    uuid dim_id PK
    bigint qty
  }
```

### 3. Edge, recorder, camera and media

```mermaid
erDiagram
  SITES ||--o{ EDGE_DEVICES : hosts
  SITES ||--o{ RECORDERS : has
  SITES ||--o{ EDGE_PAIRING_TOKENS : pairs
  EDGE_DEVICES ||--|{ EDGE_DEVICE_KEYS : keys
  EDGE_DEVICES ||--o| EDGE_SESSIONS : connected
  EDGE_DEVICES ||--o| EDGE_STATE : desired_reported
  EDGE_DEVICES ||--o{ EDGE_COMMANDS : receives
  EDGE_DEVICES ||--o{ EDGE_DIAGNOSTICS : reports
  EDGE_DEVICES ||--o{ EDGE_LOG_BUNDLES : uploads
  EDGE_DEVICES |o--o{ RECORDERS : serves_same_site
  RECORDER_COMPATIBILITY |o--o{ RECORDERS : matched
  RECORDER_COMPATIBILITY ||--o{ RECORDER_TEST_RUNS : evidence
  RECORDERS ||--o{ RECORDER_CREDENTIALS : metadata_only
  RECORDERS ||--o{ CAMERA_CHANNELS : exposes
  TIME_SCHEDULES |o--o{ CAMERA_CHANNELS : forwarding_and_ai
  CAMERA_GROUPS ||--o{ CAMERA_GROUP_MEMBERS : contains
  CAMERA_CHANNELS ||--o{ CAMERA_GROUP_MEMBERS : member
  CAMERA_CHANNELS ||--|{ STREAMS : main_sub
  STREAMS ||--o| STREAM_ASSIGNMENTS : assigned
  MEDIA_NODES ||--o{ STREAM_ASSIGNMENTS : node_id_and_region
  TENANTS ||--o{ STREAM_ASSIGNMENTS : tenant_id_and_home_region
  REGIONS ||--o{ MEDIA_NODES : located
  REGIONS |o--o{ SERVICE_ACCOUNTS : agent_region
  STREAMS ||--o| STREAM_RUNTIME : now
  STREAMS ||--o{ STREAM_SESSIONS : publishes
  STREAMS ||--o{ STREAM_STATS_5M : history
  CAMERA_CHANNELS ||--o{ VIEWER_SESSIONS : viewed
  MEMBERSHIPS |o--o{ VIEWER_SESSIONS : member
  SUPPORT_GRANTS |o--o{ VIEWER_SESSIONS : support
  TENANTS ||--o{ REVOCATIONS : denylist
  CAMERA_CHANNELS ||--o{ STATUS_TRANSITIONS : history
  SERVICE_ACCOUNTS |o--o| MEDIA_NODES : agent
  RECORDERS {
    uuid tenant_id PK
    uuid id PK
    uuid site_id FK
    uuid edge_device_id FK
    text device_uid UK
    text adapter_key
  }
  CAMERA_CHANNELS {
    uuid tenant_id PK
    uuid id PK
    uuid recorder_id FK
    text channel_key UK
    timestamptz deleted_at
    bool forwarding_enabled
    bool edge_allow_forwarding
  }
  STREAM_ASSIGNMENTS {
    uuid tenant_id PK
    uuid stream_id PK
    uuid node_id FK
    text region FK
    bigint epoch
    text rec_mode
  }
  MEDIA_NODES {
    uuid id PK
    text region FK
    int max_publishers
    int max_readers
    int max_ingress_kbps
    int max_egress_kbps
    int max_disk_gb
  }
```

### 4. AI registry, configuration and runtime

```mermaid
erDiagram
  AI_MODELS ||--o{ AI_MODEL_VERSIONS : weights
  AI_MODULES ||--o{ AI_MODULE_VERSIONS : versions
  AI_MODULE_VERSIONS ||--o{ AI_EVALUATIONS : evidence
  AI_MODEL_VERSIONS ||--o{ AI_EVALUATIONS : measured
  AI_MODEL_VERSIONS ||--o{ AI_ROLLOUTS : rolled_out
  SERVICE_ACCOUNTS ||--o{ AI_WORKERS : runs_as
  REGIONS ||--o{ AI_WORKERS : region_from_account
  TENANTS ||--o{ TENANT_AI_MODULES : activates
  AI_MODULES ||--o{ TENANT_AI_MODULES : activated
  CONSENT_RECORDS ||--o{ TENANT_AI_MODULES : ai_use_kind_fk
  AI_MODULES ||--o{ AI_MODULE_DEFAULTS : tenant_site_defaults
  CAMERA_CHANNELS ||--o{ AI_CONFIGURATIONS : per_module
  CAMERA_CHANNELS ||--o{ AI_ZONES : geometry
  AI_CONFIGURATIONS ||--o{ AI_RULES : rules
  AI_ZONES |o--o{ AI_RULES : used_by
  TIME_SCHEDULES |o--o{ AI_RULES : active_when
  CAMERA_CHANNELS ||--o{ AI_CONFIG_REVISIONS : immutable_versions
  CAMERA_CHANNELS ||--o| AI_CAMERA_LEASES : leased
  AI_WORKERS |o--o{ AI_CAMERA_LEASES : holds
  CAMERA_CHANNELS ||--o| AI_CAMERA_RUNTIME : reports
  AI_MODEL_VERSIONS ||--o{ AI_QUALITY_DAILY : counts_P10
  AI_MODULES {
    text key PK
    text availability
    uuid current_version_id FK
    text regulatory_class
  }
  AI_MODULE_VERSIONS {
    uuid id PK
    text status
    uuid accuracy_evaluation_id FK
    uuid latency_evaluation_id FK
    text evaluator_key
  }
  AI_RULES {
    uuid tenant_id PK
    uuid id PK
    uuid channel_id FK
    uuid zone_id FK
    uuid schedule_id FK
    text type
    text severity
  }
```

### 5. Events, evidence, recording and export

```mermaid
erDiagram
  CAMERA_CHANNELS |o--o{ EVENTS : occurred_at
  RECORDERS |o--o{ EVENTS : source
  EDGE_DEVICES |o--o{ EVENTS : source
  AI_RULES |o--o{ EVENTS : rule_id
  AI_CONFIGURATIONS |o--o{ EVENTS : configuration
  AI_ZONES |o--o{ EVENTS : zone
  AI_MODEL_VERSIONS |o--o{ EVENTS : model
  EVENTS |o--o{ EVENTS : parent
  EVENTS ||--o{ EVENT_ACTIONS : append_only_history
  EVENTS ||--o{ EVENT_EVIDENCE : has
  SNAPSHOTS |o--o{ EVENT_EVIDENCE : image
  VIDEO_CLIPS |o--o{ EVENT_EVIDENCE : clip
  CAMERA_CHANNELS ||--o{ SNAPSHOTS : captured
  CAMERA_CHANNELS ||--o{ VIDEO_CLIPS : clipped
  MEDIA_NODES ||--o{ VIDEO_CLIPS : extracts
  SITES |o--o{ RETENTION_POLICIES : policy
  RETENTION_CAPS ||--o{ RETENTION_POLICIES : country_bound
  CAMERA_CHANNELS ||--o| RECORDING_CONFIGS : opt_in_P10
  CONSENT_RECORDS ||--o{ RECORDING_CONFIGS : continuous_recording_same_site
  TIME_SCHEDULES |o--o{ RECORDING_CONFIGS : when
  CAMERA_CHANNELS ||--o{ RECORDING_SEGMENTS : footage_P10
  CAMERA_CHANNELS ||--o{ RECORDING_DAYS : coverage_P10
  CAMERA_CHANNELS ||--o{ CAMERA_DAILY_STATS : reports
  MEMBERSHIPS ||--o{ EXPORT_JOBS : requests
  EVENTS |o--o{ STATUS_TRANSITIONS : caused
  EVENTS {
    uuid tenant_id PK
    uuid id PK
    text source_key UK
    text ref UK
    uuid rule_id FK
    uuid model_version_id FK
    bigint config_version
    timestamptz expires_at
  }
  SNAPSHOTS {
    uuid tenant_id PK
    uuid id PK
    text purpose
    text status
    bytea sha256
    timestamptz expires_at
  }
  EXPORT_JOBS {
    uuid tenant_id PK
    uuid id PK
    text kind
    text state
    jsonb scope_snapshot
  }
```

### 6. Notifications, support, audit and operations

```mermaid
erDiagram
  MEMBERSHIPS ||--o{ NOTIFICATIONS : inbox
  EVENTS |o--o{ NOTIFICATIONS : about
  TENANTS ||--o{ NOTIFICATION_SETTINGS : channel_choices
  MEMBERSHIPS ||--o{ NOTIFICATION_PREFERENCES : sets
  NOTIFICATION_RULES ||--o{ NOTIFICATION_RULE_TARGETS : targets
  NOTIFICATION_RULES ||--|{ NOTIFICATION_RULE_STEPS : steps
  NOTIFICATION_RULE_STEPS ||--o{ NOTIFICATION_RULE_RECIPIENTS : to
  NOTIFICATION_RULES ||--o{ NOTIFICATION_COOLDOWNS : tracks
  TIME_SCHEDULES |o--o{ NOTIFICATION_RULES : active_when
  EVENTS ||--o{ NOTIFICATION_ESCALATIONS : triggers
  NOTIFICATION_RULES |o--o{ NOTIFICATION_ESCALATIONS : from_rule
  NOTIFICATION_ESCALATIONS |o--o{ NOTIFICATION_DELIVERIES : creates
  NOTIFICATION_DELIVERIES ||--o{ NOTIFICATION_ATTEMPTS : logs
  NOTIFICATION_PROVIDERS |o--o{ NOTIFICATION_DELIVERIES : sent_by
  MEMBERSHIPS ||--o{ PUSH_SUBSCRIPTIONS : browsers_P9
  PUSH_SUBSCRIPTIONS |o--o{ NOTIFICATION_DELIVERIES : target_P9
  MEMBERSHIPS ||--o{ CONTACT_POINTS : phones_P10
  NOTIFICATION_PROVIDERS ||--o{ PROVIDER_CALLBACKS : receipts_P10
  TENANTS ||--o{ SUPPORT_TICKETS : opens
  SUPPORT_TICKETS ||--o{ SUPPORT_TICKET_MESSAGES : conversation
  SUPPORT_TICKETS ||--o{ SUPPORT_TICKET_REFS : shared_objects
  SUPPORT_TICKETS ||--o{ SUPPORT_GRANTS : justifies
  SUPPORT_GRANTS ||--|{ SUPPORT_GRANT_CAMERAS : cameras_1_16
  CAMERA_CHANNELS ||--o{ SUPPORT_GRANT_CAMERAS : granted
  ADMIN_USERS ||--o{ SUPPORT_GRANTS : requests
  CONSENT_RECORDS |o--o{ SUPPORT_GRANTS : cross_border_kind_fk
  TENANTS ||--o{ AUDIT_LOGS : chain
  CHAIN_HEADS ||--o{ AUDIT_LOGS : head_of
  TENANTS ||--o{ ACTOR_LABELS : labels
  ACTOR_LABELS |o--o{ AUDIT_LOGS : label_outside_hash
  AUDIT_LOGS ||--o{ ANCHORS : anchored_P11a
  TENANTS ||--o{ OUTBOX : hints
  MEMBERSHIPS |o--o{ OUTBOX : member_audience
  TENANTS |o--o{ JOBS : work
  TENANTS ||--o| TENANT_PURGES : purged_by
  TENANT_PURGES |o--o{ REPLAY_LEDGER : erasure_rows
  TENANTS |o--o{ ACCOUNT_RECOVERIES : case
  COMPONENT_HEARTBEATS ||--o{ ERROR_GROUPS : same_component
  NOTIFICATION_DELIVERIES {
    uuid tenant_id PK
    uuid id PK
    text dedupe_key UK
    text status
    timestamptz next_attempt_at
  }
  SUPPORT_GRANTS {
    uuid tenant_id PK
    uuid id PK
    uuid ticket_id FK
    text status
    text consent_kind
    timestamptz expires_at
  }
  SUPPORT_GRANT_CAMERAS {
    uuid tenant_id PK
    uuid grant_id PK
    uuid channel_id PK
    uuid site_id FK
  }
  AUDIT_LOGS {
    uuid tenant_id PK
    bigint seq PK
    text category
    bytea prev_hash
    bytea hash
  }
```

## Tables (144)

### Schema `app`

#### `app.ai_camera_leases`

- **Purpose:** Fenced camera ownership by a worker
- **Migration / phase:** 0011; 0026 / P6 core; worker_session column P11b (0026)
- **Columns:** tenant_id, channel_id, owner, worker_id, fence, config_version, model_version_ids uuid[], expires_at, last_claimed_at, release_reason; 0026: worker_session
- **Keys and indexes:** PK(tenant,channel_id); ix(expires_at)
- **RLS class / erasure:** T+D +E
- **Retention:** With channel
- **Origin:** baseline, altered

#### `app.ai_camera_runtime`

- **Purpose:** Latest worker report per camera
- **Migration / phase:** 0011 / P6 core
- **Columns:** tenant_id, channel_id, state(6), fps_actual, fps_requested, fps_scale, infer_ms, frame_age_ms, last_frame_at, last_report_at, last_error, worker, applied_config_version, model_version_ids, stats, counters jsonb{fence,seq,camera_s,frames,infer_ms,cpu_ms,gpu_ms}
- **Keys and indexes:** PK(tenant,channel_id); fillfactor 70; written only on change of state, applied_config_version or fps band, or row > 60 s old
- **RLS class / erasure:** T +E
- **Retention:** With channel
- **Origin:** baseline, altered

#### `app.ai_config_revisions`

- **Purpose:** Immutable bundle per camera config version
- **Migration / phase:** 0011 / P6 core
- **Columns:** tenant_id, channel_id, site_id, version, bundle jsonb (zones, rules, schedule specs), bundle_sha256, created_by, created_at, superseded_at
- **Keys and indexes:** PK(tenant,channel,version); fk3(channel)
- **RLS class / erasure:** T (INSERT, SELECT; UPDATE superseded_at only)+D(SELECT, named columns) +E
- **Retention:** When superseded and older than event_days
- **Origin:** Explains past events and accepts in-flight ones (D-186)

#### `app.ai_configurations`

- **Purpose:** Camera-level processing settings per module; NULL = inherit
- **Migration / phase:** 0011 / P6 core
- **Columns:** STD, SD, rv, site_id, channel_id, module_key, status(draft,active,paused,invalid), sensitivity, confidence, sampling_fps 1-10, roi_mode(auto,full), evidence_mode(none,snapshot,snapshot_clip), scene_ref, geometry_state(ok,rescaled,review,invalid), pause_reason
- **Keys and indexes:** fk3(channel); partial UNIQUE(tenant,channel,module_key) WHERE deleted_at IS NULL
- **RLS class / erasure:** T+D(SELECT, named columns) +E
- **Retention:** Soft delete; purge with last referencing event
- **Origin:** baseline, altered (rule fields moved)

#### `app.ai_module_defaults`

- **Purpose:** Tenant and site default AI parameters
- **Migration / phase:** 0011 / P6 core
- **Columns:** STD, rv, site_id NULL, module_key, params jsonb, schema_version
- **Keys and indexes:** UNIQUE NULLS NOT DISTINCT(tenant,site_id,module_key); fk(site)
- **RLS class / erasure:** T+D(SELECT, named columns) +E
- **Retention:** Hard delete = inherit
- **Origin:** Four-level settings at hundreds of cameras (D-170)

#### `app.ai_rules`

- **Purpose:** One evaluable rule; target of events.rule_id
- **Migration / phase:** 0011 / P6 core
- **Columns:** STD, SD, site_id, channel_id, ai_configuration_id, zone_id NULL, module_key, type(presence,intrusion,zone_entry,zone_exit,line_crossing), name, enabled, severity, schedule_id, min_duration_ms, confirm_n/m, cooldown_s, params, state_hash, version
- **Keys and indexes:** FK(tenant,channel,zone_id)->ai_zones; fk(configuration); FK schedule NO ACTION; CHECK presence OR zone; ix(tenant,channel) live; max 20 per camera in service
- **RLS class / erasure:** T+D(SELECT, named columns) +E
- **Retention:** Soft delete; purge with last referencing event
- **Origin:** Several rules per camera need an own id (L2, D-167)

#### `app.ai_zones`

- **Purpose:** Named polygon or line of a camera
- **Migration / phase:** 0011 / P6 core
- **Columns:** STD, SD, site_id, channel_id, name 1-60, kind(polygon,line), points jsonb 0..1, color_token zone-1..8, geometry_sha256, version, sort
- **Keys and indexes:** fk3(channel); partial UNIQUE(tenant,channel,lower(name)) live; UNIQUE(tenant,channel,id); CHECK 2-32 points, line = 2; max 10 per camera in service
- **RLS class / erasure:** T+D(SELECT, named columns) +E
- **Retention:** Soft delete; purge with last referencing event
- **Origin:** baseline, altered (camera-owned, no exclude kind)

#### `app.camera_channels`

- **Purpose:** Logical camera; camera_id = channel id
- **Migration / phase:** 0008; 0024 / P3 core
- **Columns:** STD, SD, rv, site_id, recorder_id, channel_key, channel_no NULL, input_kind, name, search_text, location_label, floor_label, forwarding_enabled=false, live_profile, ai_enabled, forwarding/ai_schedule_id, override+until, next_change_at, edge_allow_{forwarding,ai}, status/ai_status_cached, ai_config_version
- **Keys and indexes:** fk3(recorder); partial UNIQUE(tenant,recorder,channel_key) WHERE deleted_at IS NULL; UNIQUE(tenant,site,id); FK schedules NO ACTION; CHECK override<->until; ix(tenant,site,name_norm,id), (tenant,status_cached,id); partial ix(next_change_at)
- **RLS class / erasure:** T+D(SELECT, named columns) +E
- **Retention:** Soft delete only by DELETE camera (removes scope rows, group members, rule targets; pauses AI; MediaRevocation); never revived, re-enumeration of the channel_key creates a new id; a channel missing from enumeration is never auto-deleted (stream_unavailable not_found); hard delete only by tenant erasure. 0024 adds recording_status_cached
- **Origin:** baseline, altered

#### `app.camera_daily_stats`

- **Purpose:** Uptime and AI activity per camera and site-local day
- **Migration / phase:** 0015 / P7 completion
- **Columns:** tenant_id, channel_id, day, site_id, tz, eligible_s, online_s, unknown_s, downtime jsonb, interruptions, ai_running_s, frames_processed, events jsonb, suppressed, false_positive, resolved, clips, snapshots, ingest_bytes (copied from usage_metrics), computed_at
- **Keys and indexes:** PK(tenant,channel,day); fk3(channel); ix(tenant,site,day)
- **RLS class / erasure:** TR +E
- **Retention:** 400 d
- **Origin:** Reports over 366 d cannot rescan transitions and events

#### `app.camera_group_members`

- **Purpose:** Cameras of a group
- **Migration / phase:** 0008 / P3 core schema; UI P5
- **Columns:** tenant_id, group_id, channel_id, added_by, added_at
- **Keys and indexes:** PK(tenant,group,channel); fk(group) CASCADE; fk(channel); ix(tenant,channel_id)
- **RLS class / erasure:** T+D(SELECT, named columns) +E
- **Retention:** Cascade with group; removed with camera
- **Origin:** baseline

#### `app.camera_groups`

- **Purpose:** Shared groups; access groups can grant scope
- **Migration / phase:** 0008 / P3 core schema; UI P5
- **Columns:** STD, rv, name, name_norm, color, is_access_group bool DEFAULT false
- **Keys and indexes:** UNIQUE(tenant,name_norm); UNIQUE(tenant,id,is_access_group)
- **RLS class / erasure:** T +E
- **Retention:** Hard delete; 409 group_in_use
- **Origin:** baseline, altered (private groups cut)

#### `app.companies`

- **Purpose:** Legal company between tenant and site
- **Migration / phase:** 0005 / P2 core
- **Columns:** STD, rv, legal_name, trade_name, country, is_default, status(active,archived), address, contact_email, contact_phone, industry, onboarding jsonb(<2 KB: dismissed_at, skipped, site_id)
- **Keys and indexes:** partial UNIQUE(tenant) WHERE is_default; UNIQUE(tenant,legal_name)
- **RLS class / erasure:** T + TP column list, +D(INSERT) +E
- **Retention:** Archive only; default cannot be archived; purged with tenant
- **Origin:** baseline, altered (UNIQUE(tenant) dropped)

#### `app.consent_records`

- **Purpose:** One table for all legal acceptances and processing consents
- **Migration / phase:** 0005 / P2 core; event_evidence API P6
- **Columns:** STD, kind(9), site_id NULL, subject_key NULL (module key or grant id), document_id, version, sha256, accepted_by, accepted_at, withdrawn_by, withdrawn_at, ip, ua, details
- **Keys and indexes:** FK document_id; fk(site),(accepted_by); partial UNIQUE(tenant,document_id,accepted_by) legal kinds; partial UNIQUE NULLS NOT DISTINCT(tenant,kind,site,subject_key) other kinds; both WHERE withdrawn_at IS NULL; UNIQUE(tenant,id,kind) and UNIQUE(tenant,id,kind,site_id) as composite FK targets
- **RLS class / erasure:** T (api INSERT, UPDATE withdrawn_*) +D(INSERT) +E
- **Retention:** Never before tenant purge; then audit row remains 400 d
- **Origin:** Evidence, recording, support and AI gates need one versioned proof (L6, D-069)

#### `app.contact_points`

- **Purpose:** Verified phone for SMS and WhatsApp
- **Migration / phase:** 0025 / P10
- **Columns:** STD, membership_id, kind(sms,whatsapp), address_enc, address_hash, country, verified_at, otp_hash, otp_expires_at, otp_attempts, consent_version, opted_in_at, opted_out_at
- **Keys and indexes:** UNIQUE(tenant,membership,kind,address_hash); fk(membership) CASCADE
- **RLS class / erasure:** T +E
- **Retention:** Hard delete on request or membership removal
- **Origin:** Verified opt-in is required before any phone message

#### `app.edge_commands`

- **Purpose:** Sequenced commands to the edge
- **Migration / phase:** 0007; 0014; 0022 / P3 core
- **Columns:** STD, device_id, seq, type(CHECK: 11 base; 0014 +recorder.relocate; 0022 +rotate_key, update, bandwidth_test), payload, payload_sensitive, state(9), attempts, expires_at, sent/acked/finished_at, result, error_code, created_by, idempotency_key, correlation_id
- **Keys and indexes:** UNIQUE(tenant,device,seq); UNIQUE(tenant,device,idempotency_key); partial ix(tenant,device,seq) WHERE queued/sent/acked/running; fk(device)
- **RLS class / erasure:** T+D +E
- **Retention:** 90 d; sensitive payload scrubbed on ack or expiry
- **Origin:** baseline, altered

#### `app.edge_device_keys`

- **Purpose:** Device sign and encrypt public keys
- **Migration / phase:** 0007; 0022 / P3 core; rotation P8
- **Columns:** STD, device_id, purpose(sign,encrypt), jwk, thumbprint, status(active,retiring,revoked), valid_from, valid_to; 0022: rotated_from, rotation_reason(scheduled,manual,suspected)
- **Keys and indexes:** UNIQUE(tenant,device,thumbprint); partial UNIQUE(tenant,device,purpose) WHERE active
- **RLS class / erasure:** T+D +E
- **Retention:** Revoked kept 400 d
- **Origin:** baseline, altered

#### `app.edge_devices`

- **Purpose:** Edge connector identity
- **Migration / phase:** 0007; 0022 / P3 core; update and retire P8
- **Columns:** STD, rv, site_id, name, status(active,revoked,retired), policy_mode(local,delegated) NOT NULL, proto_version, fingerprint, hostname, os, agent_version, capabilities, paired_at/by, revoked_*, last_public_ip, status_cached; 0022: update_policy/window/channel, release_seq, retired_reason, replaced_by
- **Keys and indexes:** UNIQUE(id); UNIQUE(tenant,site,id); fk(site); FK(tenant,replaced_by) SET NULL(replaced_by)
- **RLS class / erasure:** TP(column list)+D +E
- **Retention:** Never hard-deleted while recorders reference it; tenant purge
- **Origin:** baseline, altered

#### `app.edge_diagnostics`

- **Purpose:** Diagnostic, bandwidth and unsupported-model reports
- **Migration / phase:** 0007; 0022 / P3 core; coded reports P8
- **Columns:** STD, device_id, command_id, result; 0022: kind(full,network,recorder,bandwidth,compat), report_schema, primary_code, codes text[], recorder_id, origin(command,local), expires_at
- **Keys and indexes:** ix(tenant,device,created_at DESC); fk(device),(recorder)
- **RLS class / erasure:** T+D(SELECT, platform.support_open_ref 0019) +E
- **Retention:** 90 d, 200 newest per device
- **Origin:** baseline, altered

#### `app.edge_log_bundles`

- **Purpose:** On-demand redacted log uploads
- **Migration / phase:** 0007 / P3 core
- **Columns:** STD, device_id, command_id, object_key, size, sha256, expires_at
- **Keys and indexes:** fk(device),(command); ix(tenant,device,created_at DESC)
- **RLS class / erasure:** T+D(SELECT, platform.support_open_ref 0019) +E
- **Retention:** Object and row at expires_at (30 d proposed)
- **Origin:** baseline

#### `app.edge_pairing_tokens`

- **Purpose:** Pairing code lifecycle
- **Migration / phase:** 0007; 0022 / P3 core; replacement P8
- **Columns:** STD, site_id, selector char(4), verifier_hmac, status(8), failed_attempts, expires_at, created_by, claim_sign_jwk, claim_enc_jwk, client_nonce, challenge, client_info, claim_ip, policy_mode, device_id, confirmed_by; 0022: replaces_device_id
- **Keys and indexes:** partial UNIQUE(selector) WHERE active/claimed/awaiting_confirmation; fk(site); 0022: fk3(replaces_device)
- **RLS class / erasure:** T+D +E
- **Retention:** 30 d after terminal state
- **Origin:** baseline, altered

#### `app.edge_sessions`

- **Purpose:** Current control connection per device
- **Migration / phase:** 0007 / P3 core
- **Columns:** tenant_id, device_id, gateway_id, connection_id, epoch, connected_at, last_seen_at, disconnected_at, close_code, remote_ip, proto, rtt_ms
- **Keys and indexes:** PK(tenant,device_id); ix(last_seen_at); fillfactor 70
- **RLS class / erasure:** TP(no remote_ip)+D +E
- **Retention:** With device
- **Origin:** baseline

#### `app.edge_state`

- **Purpose:** Desired and reported state (no secrets, no tickets)
- **Migration / phase:** 0007 / P3 core
- **Columns:** tenant_id, device_id, desired, desired_version, desired_hash, reported, reported_version, applied_desired_version, reported_at, next_command_seq
- **Keys and indexes:** PK(tenant,device_id)
- **RLS class / erasure:** T +E
- **Retention:** With device
- **Origin:** baseline

#### `app.event_actions`

- **Purpose:** Append-only operational history
- **Migration / phase:** 0012 / P6 core
- **Columns:** STD, event_id, site_id, action(16), actor_type(member,system,device,admin), actor_id, membership_id, from_status, to_status, reason_code, resolution_code, note <= 2000, details <= 4 KB
- **Keys and indexes:** fk(event) CASCADE; ix(tenant,event,created_at); CHECK false_positive => reason_code
- **RLS class / erasure:** T (api SELECT, INSERT; worker DELETE by retention) +E
- **Retention:** With event
- **Origin:** baseline, altered

#### `app.event_evidence`

- **Purpose:** Links an event to snapshots and clips
- **Migration / phase:** 0012 / P6 core
- **Columns:** STD, event_id, kind(snapshot,clip), snapshot_id, clip_id
- **Keys and indexes:** CHECK exactly one id; fk(event) CASCADE; fk(snapshot),(clip); ix(tenant,event_id)
- **RLS class / erasure:** T +E
- **Retention:** With event; link remains with the tombstone
- **Origin:** baseline

#### `app.events`

- **Purpose:** AI, system and manual events
- **Migration / phase:** 0012; 0026 / P6 core
- **Columns:** STD, rv, ref, site_id, channel/recorder/edge ids NULL, ai_configuration_id, rule_id, zone_id, module_key+version, model_version_id, event_type, source, severity, status, occurred/received/last_seen/ended_at, end_reason, confidence, counts, parent_event_id, lease_fence, config_version, source_key, expires_at
- **Keys and indexes:** UNIQUE(tenant,source_key),(tenant,ref); ix(tenant,[site|channel|rule|module],occurred_at DESC,id DESC); partial ix open / ongoing / high+critical / expires_at; CHECK ai=>model_version_id; composite FKs SET NULL(col)
- **RLS class / erasure:** T+D(SELECT, platform.support_open_ref 0019) +E
- **Retention:** event_days, evidence first; partition at 30M rows (P11b)
- **Origin:** baseline, altered

#### `app.export_jobs`

- **Purpose:** All asynchronous exports
- **Migration / phase:** 0015; 0024 / P7 completion; tenant_data P8
- **Columns:** STD, kind(7; recording_range 0024), format(csv,jsonl,zip), params, filter_hash, scope_snapshot, requested_by, state(7), progress, row_count, truncated, bucket, object_key, size, sha256, manifest jsonb (JWS), lease_owner/until, attempts, error_code, expires_at
- **Keys and indexes:** fk(requested_by); ix(tenant,requested_by,created_at DESC); partial ix(created_at) WHERE queued/running; partial UNIQUE(tenant) WHERE tenant_data queued/running
- **RLS class / erasure:** T+D +E
- **Retention:** Object 72 h or 7 d; row 90 d
- **Origin:** One queue for events, reports, audit, evidence and tenant data (L6, D-066)

#### `app.idempotency_keys`

- **Purpose:** Replay store for marked POSTs
- **Migration / phase:** 0005 / P2 core
- **Columns:** tenant_id, principal_id, operation_id, key, method, path, request_hash, status, resource_id, response NULL (always NULL for x-secret-response operations; replay returns 409 already_used + id), expires_at
- **Keys and indexes:** PK(tenant,principal_id,operation_id,key); ix(expires_at)
- **RLS class / erasure:** T +E
- **Retention:** 24 h
- **Origin:** baseline, altered (operation_id, resource_id, D-226)

#### `app.notification_attempts`

- **Purpose:** Delivery attempt log
- **Migration / phase:** 0016 / P7 completion
- **Columns:** STD, delivery_id, attempt_no, provider_key, started_at, ended_at, outcome(7), code, response_excerpt <= 500 redacted, latency_ms
- **Keys and indexes:** UNIQUE(tenant,delivery,attempt_no); fk(delivery) CASCADE
- **RLS class / erasure:** TR (worker INSERT) +E
- **Retention:** With delivery
- **Origin:** Brief 23 entity; shows unknown outcomes honestly

#### `app.notification_cooldowns`

- **Purpose:** Atomic cooldown and suppressed count
- **Migration / phase:** 0016 / P7 completion
- **Columns:** tenant_id, rule_id (zero uuid = default rule), channel_id (zero uuid = non-camera), event_type, last_fired_at, suppressed
- **Keys and indexes:** PK(tenant,rule,channel,event_type)
- **RLS class / erasure:** T +E
- **Retention:** 7 d idle
- **Origin:** Single-row upsert is race-safe without scanning deliveries

#### `app.notification_deliveries`

- **Purpose:** One send per recipient, channel and step; own queue
- **Migration / phase:** 0016; 0025 / P7 completion
- **Columns:** STD, event_id, notification_id, escalation_id, step_no, repeat_no, membership_id, channel, provider_key, push_subscription_id (P9, with push_subscriptions), contact_point_id (0025), template_key/version, locale, payload<=8KB, severity_rank, status(12), status_reason, dedupe_key, not_before, expires_at, next_attempt_at, attempts, lease, cost_micros
- **Keys and indexes:** UNIQUE(tenant,dedupe_key); partial ix(severity_rank,next_attempt_at) WHERE queued/deferred/retry_wait/sending; partial ix(provider_key,provider_message_id), (receipt_token_hash); ix(tenant,created_at DESC); SET NULL(event,escalation)
- **RLS class / erasure:** T+D (incl. SELECT for platform.notify_provider_counts 0016) +E
- **Retention:** notification_days
- **Origin:** baseline, altered

#### `app.notification_escalations`

- **Purpose:** Escalation instance and its own queue
- **Migration / phase:** 0016 / P7 completion
- **Columns:** STD, event_id, rule_id NULL, rule_name, steps_snapshot, state(active,stopped,exhausted,cancelled), next_step, next_repeat, next_run_at, stopped_by, stop_reason, lease_owner/until
- **Keys and indexes:** UNIQUE(tenant,event,rule); partial ix(next_run_at) WHERE active; fk(event) CASCADE; fk(rule) SET NULL
- **RLS class / erasure:** T+D +E
- **Retention:** With event
- **Origin:** Acknowledge must stop future steps atomically (D-207)

#### `app.notification_preferences`

- **Purpose:** Member preferences per tenant, site or camera
- **Migration / phase:** 0016 / P7 completion
- **Columns:** STD, rv, membership_id, site_id NULL, channel_id NULL, channels jsonb, quiet jsonb (ScheduleV1 + mode), timezone, locale, muted_until
- **Keys and indexes:** UNIQUE NULLS NOT DISTINCT(tenant,membership,site,channel); fk(membership) CASCADE
- **RLS class / erasure:** T +E
- **Retention:** With membership
- **Origin:** Brief 23 entity; personal quiet hours must reach the server

#### `app.notification_rule_recipients`

- **Purpose:** Roles or memberships per step, no free addresses
- **Migration / phase:** 0016 / P7 completion
- **Columns:** tenant_id, id, rule_id, step_no, role_key NULL, membership_id NULL
- **Keys and indexes:** PK(tenant,id); CHECK exactly one; fk(step),(membership) CASCADE; UNIQUE NULLS NOT DISTINCT(tenant,rule,step_no,role_key,membership)
- **RLS class / erasure:** T +E
- **Retention:** Cascade
- **Origin:** FK removes a leaver from every rule (M6)

#### `app.notification_rule_steps`

- **Purpose:** Escalation steps
- **Migration / phase:** 0016 / P7 completion
- **Columns:** tenant_id, rule_id, step_no 0..4, delay_s, min_severity, channels[], fallback_channels[], repeat_count, repeat_every_s
- **Keys and indexes:** PK(tenant,rule,step_no); fk(rule) CASCADE
- **RLS class / erasure:** T +E
- **Retention:** Cascade with rule
- **Origin:** Escalation needs ordered steps

#### `app.notification_rule_targets`

- **Purpose:** Site, group or camera targets
- **Migration / phase:** 0016 / P7 completion
- **Columns:** tenant_id, id, rule_id, site_id, group_id, channel_id
- **Keys and indexes:** PK(tenant,id); CHECK exactly one; fk all CASCADE; ix(tenant,rule_id)
- **RLS class / erasure:** T +E
- **Retention:** Cascade; DELETE camera removes its targets; last target removed disables the rule
- **Origin:** uuid arrays have no FK and break on camera removal

#### `app.notification_rules`

- **Purpose:** Match conditions of an alert rule
- **Migration / phase:** 0016 / P7 completion
- **Columns:** STD, rv, name, enabled, priority, event_types[], module_keys[], sources[], min_severity, all_targets bool, schedule_id, cooldown_s, stop_on[], created_by, invalid_reason
- **Keys and indexes:** UNIQUE(tenant,name); FK schedule NO ACTION; ix(tenant,enabled,priority); max 50 per tenant
- **RLS class / erasure:** T +E
- **Retention:** Hard delete; escalations keep rule_name
- **Origin:** baseline, altered (arrays and recipients moved out)

#### `app.notification_settings`

- **Purpose:** Tenant and site channel choices
- **Migration / phase:** 0016 / P7 completion
- **Columns:** STD, rv, site_id NULL, channels jsonb, mandatory_critical, quiet_default, push_privacy(minimal,standard), email_thumbnail=false, cost_cap_minor, currency
- **Keys and indexes:** UNIQUE NULLS NOT DISTINCT(tenant,site_id)
- **RLS class / erasure:** T +E
- **Retention:** With tenant or site
- **Origin:** Replaces notification_channels without provider secrets

#### `app.notifications`

- **Purpose:** In-app inbox
- **Migration / phase:** 0013 / P7 core
- **Columns:** STD, membership_id, type, severity, title, body, entity_type, entity_id, event_id, site_id, channel_id, dedupe_key, delayed, suppressed_similar, read_at, archived_at
- **Keys and indexes:** UNIQUE(tenant,dedupe_key); ix(tenant,membership,created_at DESC); partial unread; fk(event) SET NULL
- **RLS class / erasure:** T +E
- **Retention:** notification_days (90)
- **Origin:** baseline, altered

#### `app.push_subscriptions`

- **Purpose:** Web push endpoint per membership and browser
- **Migration / phase:** 0023 / P9 PROVIDER-DEPENDENT (no push table in P0-P8)
- **Columns:** STD, membership_id, browser_session_id, endpoint <= 1024, endpoint_hash, p256dh, auth_enc, vapid_kid, ua_label, status(active,gone,disabled), last_success_at, last_failure_code
- **Keys and indexes:** UNIQUE(tenant,membership,endpoint_hash); fk(membership) CASCADE; max 10 per membership
- **RLS class / erasure:** T +E
- **Retention:** Logout, disable, 404/410 or 180 d unused
- **Origin:** Endpoint and keys per browser; nothing else can store them

#### `app.recorder_credentials`

- **Purpose:** Credential metadata only, no secret column
- **Migration / phase:** 0008; 0014 candidate / P3 core; rotation P5
- **Columns:** STD, recorder_id, version, secret_ref(edge://...), origin(edge_local,dashboard_sealed), username_hint, sealed_kid, status(pending_delivery,stored_on_edge,candidate,verified,auth_failed,superseded,lost,needs_reentry), verified_at, verified_device_uid, rotated_at
- **Keys and indexes:** UNIQUE(tenant,recorder,version); partial UNIQUE(tenant,recorder) WHERE verified
- **RLS class / erasure:** T +E
- **Retention:** Superseded 400 d
- **Origin:** baseline, altered

#### `app.recorders`

- **Purpose:** DVR or NVR at a site
- **Migration / phase:** 0008; 0014; 0023 / P3 core; relocation P5; local facts P9
- **Columns:** STD, SD, rv, site_id, edge_device_id NULL, name, make/model/firmware, adapter_key(4), host inet, http/rtsp_port, use_https, rtsp_template, device_uid, compat_id, reported_state/detail/at, enabled; 0014: identity_evidence, recorder_kind, address_mode, pending_host/evidence, session_budget (4 while unmeasured, cap 8), max_sessions_observed NULL, compat_match, clock_offset_s
- **Keys and indexes:** fk3(edge) same site; UNIQUE(tenant,site,id); partial UNIQUE(tenant,site,device_uid) live rows; partial UNIQUE(tenant,edge,host,rtsp_port) WHERE live AND uid NULL or manual:%; FK compat_id
- **RLS class / erasure:** TP(make, model, firmware, state only)+D +E
- **Retention:** Soft delete; hard delete 30 d later if no event references it, or tenant purge. 0023 adds local_recording(_at)
- **Origin:** baseline, altered

#### `app.recording_configs`

- **Purpose:** Continuous recording settings per camera, off by default
- **Migration / phase:** 0024 / P10
- **Columns:** tenant_id, channel_id, site_id, rv, enabled=false, schedule_id, retention_days, over_quota_policy(delete_oldest,stop_new), consent_id, consent_kind NOT NULL CHECK(consent_kind='continuous_recording'), ack_estimate_gb, enabled_by/at, disabled_at/reason, last_segment_end, backlog_s, pending_retention_days, pending_effective_at
- **Keys and indexes:** PK(tenant,channel); fk3(channel); FK(tenant,consent_id,consent_kind,site_id)->consent_records(tenant,id,kind,site_id); FK schedule NO ACTION
- **RLS class / erasure:** T +E
- **Retention:** With channel; footage follows retention
- **Origin:** Opt-in, consent and quota policy per camera (D-156)

#### `app.recording_days`

- **Purpose:** Coverage calendar, gaps and usage
- **Migration / phase:** 0024 / P10
- **Columns:** tenant_id, channel_id, day, site_id, expected_s, recorded_s, bytes, segments, gaps, longest_gap_s, gap_reasons
- **Keys and indexes:** PK(tenant,channel,day); fk3(channel)
- **RLS class / erasure:** TR +E
- **Retention:** 400 d
- **Origin:** Calendar must not scan 43,200 segment rows per camera-month

#### `app.recording_segments`

- **Purpose:** Index of cloud recording files
- **Migration / phase:** 0024 / P10
- **Columns:** STD, site_id, channel_id, stream_id, node_id, run_id, seq, start_at, duration_ms, bytes, init_len, frag_index bytea, codec, w, h, clock_source, bucket, object_key, sha256(32), torn, state(uploading,ready,deleting,missing), expires_at
- **Keys and indexes:** UNIQUE(tenant,stream,run_id,seq); ix(tenant,channel,start_at); partial ix(tenant,expires_at) WHERE ready; fk3(channel)
- **RLS class / erasure:** TR +E
- **Retention:** Object then row; hourly manifests at 30M rows
- **Origin:** Playlist, expiry and idempotent upload need one row per file (D-158)

#### `app.retention_policies`

- **Purpose:** Tenant and site retention; defaults are computed
- **Migration / phase:** 0010; 0015; 0016; 0024 / P6 core schema; code P7
- **Columns:** STD, site_id NULL, snapshot_days, clip_days, event_days; 0015: pending jsonb, pending_effective_at; 0016: notification_days=90; 0024: recording_days
- **Keys and indexes:** UNIQUE NULLS NOT DISTINCT(tenant,site_id); CHECK event_days >= greatest(snapshot_days,clip_days)
- **RLS class / erasure:** T +E
- **Retention:** With site or tenant
- **Origin:** baseline, altered

#### `app.site_privacy_profiles`

- **Purpose:** Per-site lawful basis and notice facts
- **Migration / phase:** 0020 / P8 completion
- **Columns:** STD, rv, site_id, purposes[], lawful_basis, notice_posted_on, dpia_ref, worker_area, public_area, critical_infrastructure, attested_by, attested_at
- **Keys and indexes:** UNIQUE(tenant,site_id); fk(site),(attested_by)
- **RLS class / erasure:** T +E
- **Retention:** With site; history in audit
- **Origin:** Site-specific legal facts drive module and recording warnings (brief 21)

#### `app.sites`

- **Purpose:** Physical site of one company; its country and subdivision drive module gate, retention caps and privacy hints
- **Migration / phase:** 0005 / P2 core
- **Columns:** STD, rv, SD, company_id NOT NULL, name, code, address, country char(2) NOT NULL (prefilled from tenant), subdivision NULL, timezone (IANA), status(active,archived), contact jsonb
- **Keys and indexes:** fk(company); ix(tenant,company_id); partial UNIQUE(tenant,name) WHERE deleted_at IS NULL
- **RLS class / erasure:** TP(id,tenant_id,name,status)+D +E
- **Retention:** Soft delete; 409 while active edges or recorders
- **Origin:** baseline, altered

#### `app.snapshots`

- **Purpose:** Images; row is its own capture queue
- **Migration / phase:** 0010 / P6 core
- **Columns:** STD, site_id, channel_id, purpose(event,manual,zone_reference), variant(clean,overlay), group_id, status(6), captured_at, stream_signature, bucket, object_key, thumb_key, size, sha256, w, h, requested_by, lease_owner/until, attempts, integrity, verified_at, deleted_at/by, error_code, expires_at
- **Keys and indexes:** fk3(channel); ix(tenant,channel,captured_at DESC); partial ix(created_at) WHERE requested; partial ix(tenant,expires_at) WHERE ready
- **RLS class / erasure:** T+D +E
- **Retention:** expires_at; tombstone 90 d; zone_reference 24 h unless referenced
- **Origin:** baseline, altered (purpose replaces origin, no legal_hold)

#### `app.status_transitions`

- **Purpose:** History of stream, AI, recording, edge and recorder status
- **Migration / phase:** 0009; 0012 FK / P4 core
- **Columns:** STD, entity_type, entity_id, site_id, channel_id NULL, dimension(stream,ai,recording,edge,recorder), from_status, to_status, reason, effective_at, event_id NULL
- **Keys and indexes:** ix(tenant,entity_type,entity_id,dimension,effective_at DESC); event_id FK SET NULL added 0012
- **RLS class / erasure:** T +E
- **Retention:** 400 d
- **Origin:** baseline, altered (channel_id for camera scope)

#### `app.stream_assignments`

- **Purpose:** Where a stream publishes; the only stream epoch
- **Migration / phase:** 0009 / P4 core; rec_mode used P7
- **Columns:** tenant_id, stream_id, node_id, region, epoch, state, enabled, pending_reason, rec_mode(off,buffer,continuous), est_kbps
- **Keys and indexes:** PK(tenant,stream_id); fk(stream); FK(tenant_id,region)->platform.tenants(id,home_region); FK(node_id,region)->media_nodes(id,region) (mismatch = 23503); ix(node_id)
- **RLS class / erasure:** T+D +E
- **Retention:** With stream
- **Origin:** baseline, altered (lease_until dropped)

#### `app.stream_runtime`

- **Purpose:** Latest cloud-measured stream facts
- **Migration / phase:** 0009 / P4 core
- **Columns:** tenant_id, stream_id, node_id, state(flowing,stalled,absent), state_changed_at, ready_since, bytes_in, kbps, kbps_ewma, kbps_60s, bitrate_state, readers, codec, w, h, h264_profile, fps + fps_source, gop_ms, rtp_lost_pct, jitter_ms, quality + reason, last_bytes_at, last_report_at
- **Keys and indexes:** PK(tenant,stream_id); fillfactor 70; write on state change or row > 60 s old
- **RLS class / erasure:** TR+D +E
- **Retention:** With stream
- **Origin:** baseline, altered

#### `app.stream_sessions`

- **Purpose:** Publish session history; proves node ownership
- **Migration / phase:** 0009 / P4 core
- **Columns:** STD, stream_id, node_id, epoch, mtx_session_id, transport(tcp,ws_tunnel,http_tunnel,srt,other), proxy_kind(none,connect,wss), started_at, ended_at, end_reason, bytes_in, rtp_lost, interruptions
- **Keys and indexes:** fk(stream); ix(tenant,stream,started_at DESC)
- **RLS class / erasure:** TR+D +E
- **Retention:** 90 d
- **Origin:** baseline, altered

#### `app.streams`

- **Purpose:** Profile of a camera and its stable media path
- **Migration / phase:** 0008 / P3 core
- **Columns:** STD, site_id, channel_id, profile(main,sub), path_key char(26), codec, width, height, declared_fps + fps_source (probe), declared_bitrate_kbps, gop_ms, has_b_frames (gop_ms, has_b_frames, fps written by the cloud agent loopback probe), encrypted, support(7), codec_policy, srt_enabled=false, probe, probed_at
- **Keys and indexes:** fk3(channel); UNIQUE(tenant,channel,profile); UNIQUE(tenant,path_key), never reused
- **RLS class / erasure:** T+D(SELECT, named columns) +E
- **Retention:** With channel
- **Origin:** baseline, altered (epoch and desired dropped)

#### `app.support_grant_cameras`

- **Purpose:** Cameras of a support grant (1-16)
- **Migration / phase:** 0019 / P8 completion
- **Columns:** tenant_id, grant_id, site_id, channel_id, created_at
- **Keys and indexes:** PK(tenant_id,grant_id,channel_id); fk(grant) CASCADE; fk3(channel); 1-16 rows enforced in the grant definer
- **RLS class / erasure:** TS+D +E
- **Retention:** Cascade with grant (400 d after end)
- **Origin:** Replaces support_grants.channel_ids uuid[]; arrays carry no FK

#### `app.support_grants`

- **Purpose:** Time-boxed, approved video and evidence access
- **Migration / phase:** 0019; 0024 / P8 completion
- **Columns:** STD, ticket_id, admin_user_id, initiated_by, reason, scope_live, scope_evidence, evidence_from/to, requested_minutes, status(requested,approved,denied,withdrawn,revoked,expired), request_expires_at, approved_by, approver_reauth_at, starts_at, expires_at, admin_country (set by definer from admin_users.country), cross_border (definer-derived), cross_border_consent_id, consent_kind NOT NULL CHECK(consent_kind='cross_border'), revoked_*; scope_recording (0024)
- **Keys and indexes:** fk(ticket) NOT NULL; FK(tenant,cross_border_consent_id,consent_kind)->consent_records(tenant,id,kind); fk(approved_by); CHECK <= 4 h; CHECK live OR evidence; CHECK cross_border approved => consent; ix(status,expires_at); cameras in support_grant_cameras (1-16, checked by definer)
- **RLS class / erasure:** TS+D (platform INSERT status=requested via definer; UPDATE withdrawn on own request and revoke columns) +E
- **Retention:** 400 d after end
- **Origin:** baseline, altered

#### `app.support_ticket_messages`

- **Purpose:** Conversation; shared objects are typed rows in support_ticket_refs
- **Migration / phase:** 0018 / P7 completion
- **Columns:** STD, ticket_id, author_kind(member,admin,system), membership_id, admin_user_id, visibility(public,internal), body <= 8000
- **Keys and indexes:** fk(ticket); ix(tenant,ticket,id)
- **RLS class / erasure:** TS (api SELECT adds visibility=public; platform SELECT, INSERT) +E
- **Retention:** With ticket
- **Origin:** Internal notes must be hidden by policy, not by UI

#### `app.support_ticket_refs`

- **Purpose:** Objects a member shares on a ticket; opened only by platform.support_open_ref
- **Migration / phase:** 0018 / P7 completion; open action P8 (0019)
- **Columns:** tenant_id, id, ticket_id, kind(log_bundle,diagnostic,camera,event,export), object_id, shared_by, shared_at
- **Keys and indexes:** PK(tenant_id,id); fk(ticket) CASCADE; ix(tenant_id,ticket_id); per-kind tenant permission: log_bundle edge.logs, diagnostic edge.read, camera camera.read, event event.read
- **RLS class / erasure:** TS (platform SELECT id, ticket_id, kind, shared_at only)+D(SELECT, platform.support_open_ref 0019) +E
- **Retention:** With ticket
- **Origin:** Typed refs with per-kind permission instead of untyped message refs (SEC-R22)

#### `app.support_tickets`

- **Purpose:** Customer support requests
- **Migration / phase:** 0018 / P7 completion
- **Columns:** STD, rv, ref S-8, category(8), priority(p1..p4), subject, status(open,waiting_support,waiting_customer,resolved,closed), site_id, requester_membership_id, requester_name/email, assigned_admin_id, first_response_at, resolved_at, closed_at
- **Keys and indexes:** UNIQUE(ref); ix(tenant,status,updated_at DESC); ix(status,priority,created_at); fk(site),(requester)
- **RLS class / erasure:** TS (creator or support_ticket.read_all in app; platform SELECT + named UPDATE) +E
- **Retention:** Closed > 730 d (cfg) and no grant; tenant purge
- **Origin:** Brief 23 entity; grants must hang on a ticket (D-063)

#### `app.tenant_ai_modules`

- **Purpose:** Tenant activation of a module
- **Migration / phase:** 0011 / P6 core
- **Columns:** STD, rv, module_key, state(active,paused), pause_reason, consent_id, consent_kind NOT NULL CHECK(consent_kind='ai_use'), activated_by, activated_at
- **Keys and indexes:** UNIQUE(tenant,module_key); FK(tenant,consent_id,consent_kind)->consent_records(tenant,id,kind); fk(activated_by); FK module_key; withdrawn_at re-checked in the same transaction
- **RLS class / erasure:** T+D(SELECT, named columns) +E
- **Retention:** Kept paused; purged with tenant
- **Origin:** Activation is tenant-wide and needs its own consent link (D-185)

#### `app.time_schedules`

- **Purpose:** Reusable ScheduleV1 for forwarding, AI, rules and recording
- **Migration / phase:** 0008 / P3 core schema; UI P5
- **Columns:** STD, rv, site_id NULL, name, spec jsonb (ScheduleV1 <= 16 KB), spec_hash
- **Keys and indexes:** UNIQUE(tenant,name); fk(site)
- **RLS class / erasure:** T+D(SELECT, named columns) +E
- **Retention:** 409 schedule_in_use while referenced (FK NO ACTION)
- **Origin:** One schedule serves many cameras and rules (L6, D-072)

#### `app.video_clips`

- **Purpose:** Event and saved clips; row is its own queue
- **Migration / phase:** 0010 / P6 core schema; code P7
- **Columns:** STD, site_id, channel_id, stream_id, node_id, origin(event,manual), source(buffer,recording), status(7), fail_reason (incl. buffer_expired), req_start/end, actual_start/ms, partial, gaps, run_after, claim_deadline NOT NULL (triggered_at + buffer_min - 5 min, min 4 min), lease_owner/until, attempts, bucket, object_key, sha256, size, integrity, verified_at, deleted_at, expires_at
- **Keys and indexes:** fk3(channel); FK node_id; partial ix(node_id,run_after) WHERE pending; partial ix(tenant,expires_at) WHERE ready/partial
- **RLS class / erasure:** T+D +E
- **Retention:** expires_at; tombstone 90 d
- **Origin:** baseline, altered

#### `app.viewer_sessions`

- **Purpose:** Live and recorded playback sessions; single revocation path
- **Migration / phase:** 0009; 0019 FK / P4 core; playback use P10
- **Columns:** STD, mode(live,playback), kind(member,support), channel_id, site_id, stream_id/node_id NULL only playback, membership_id, browser_session_id, support_grant_id, issued_at, expires_at, ended_at, end_reason, client_ip, bytes_out, qoe, window_start/end (P10 use)
- **Keys and indexes:** CHECK playback <=> stream/node NULL allowed; fk3(channel); partial ix(tenant,channel) and (tenant,membership) WHERE ended_at IS NULL; FK support_grant 0019
- **RLS class / erasure:** T+D +E
- **Retention:** 90 d
- **Origin:** baseline, altered

### Schema `audit`

#### `audit.actor_labels`

- **Purpose:** Display label per actor, kept outside the hash chain
- **Migration / phase:** 0004 / P1 core
- **Columns:** tenant_id, actor_kind, actor_id, label, updated_at
- **Keys and indexes:** PK(tenant_id,actor_kind,actor_id)
- **RLS class / erasure:** T+D +E (delete = pseudonymisation)
- **Retention:** Deleted at tenant purge or user erasure; otherwise kept with the chain
- **Origin:** Erasure must pseudonymise the audit trail without breaking the hash chain (D-088)

#### `audit.anchors`

- **Purpose:** Off-DB proof of chain heads
- **Migration / phase:** 0026 / P11a
- **Columns:** tenant_id, seq, hash, signature, kid, object_key, anchored_at
- **Keys and indexes:** PK(tenant,seq)
- **RLS class / erasure:** D; erasure retain (Object Lock 400 d)
- **Retention:** Object Lock 400 d
- **Origin:** baseline, restored at P11a only (D-089)

#### `audit.audit_logs`

- **Purpose:** Hash-chained security trail per tenant and platform
- **Migration / phase:** 0004 / P1 core
- **Columns:** tenant_id (zero uuid = platform), seq, id, created_at, category(auth,access,change,security,system), actor_type/id, action, target_type/id, site_id, outcome, ip, ua, request_id, correlation_id, details<=8KB, prev_hash, hash (input excludes labels; covers actor_id, action, target, ip, ua, details)
- **Keys and indexes:** PK(tenant,seq); ix(tenant,created_at DESC), (tenant,action,created_at DESC), (tenant,category,created_at DESC)
- **RLS class / erasure:** TR+D (write only by audit.append*; audit.expire_closed_chain 0021) +E(retain until 400 d)
- **Retention:** >= 400 d; closed tenant chain deleted at 400 d by audit.expire_closed_chain (0021), head hash kept in platform chain; checkpoint P11a
- **Origin:** baseline, altered (category, correlation; display labels moved to audit.actor_labels, D-088)

#### `audit.chain_heads`

- **Purpose:** Locked head of each chain
- **Migration / phase:** 0004 / P1 core
- **Columns:** tenant_id PK, last_seq, last_hash
- **Keys and indexes:** PK(tenant_id)
- **RLS class / erasure:** D; erasure retain until 400 d (audit.expire_closed_chain)
- **Retention:** With chain
- **Origin:** baseline

### Schema `billing`

#### `billing.billing_accounts`

- **Purpose:** Invoice recipient and provider link
- **Migration / phase:** 0014 / P5 completion
- **Columns:** tenant_id PK, company_id, legal_name, billing_email + verified_at, address, country, tax_ids, currency, payment_terms_days, provider=manual, external_customer_id, usage_alerts jsonb{thresholds,membership_ids}, rv
- **Keys and indexes:** PK(tenant); fk(company) SET NULL; UNIQUE(provider,external_customer_id)
- **RLS class / erasure:** T + TP (billing, owner in app) +D(SELECT, named columns; UPDATE billing_email_verified_at via billing.verify_billing_email 0017) +E(retain; company_id SET NULL)
- **Retention:** Kept with invoices after purge (legal cfg)
- **Origin:** Replaces billing_customers; verified billing contact (D-052)

#### `billing.entitlement_overrides`

- **Purpose:** Per-tenant override of a feature
- **Migration / phase:** 0006 / P2 core
- **Columns:** STD, feature_key, int_value, bool_value, text_value, reason, expires_at, admin_id
- **Keys and indexes:** FK features; UNIQUE(tenant,feature_key), replaced on write
- **RLS class / erasure:** TP, api SELECT +E
- **Retention:** Purged with tenant
- **Origin:** baseline

#### `billing.invoice_lines`

- **Purpose:** Line items
- **Migration / phase:** 0017 / P7 completion
- **Columns:** STD, invoice_id, kind(6), description, meter, quantity numeric(18,4), unit_amount_minor, amount_minor, period_start/end, sort
- **Keys and indexes:** fk(invoice); ix(tenant,invoice_id)
- **RLS class / erasure:** TR + TP +D +E(retain)
- **Retention:** As invoices
- **Origin:** Explainable proration and usage lines

#### `billing.invoice_sequences`

- **Purpose:** Gapless number per series and fiscal year
- **Migration / phase:** 0017 / P7 completion
- **Columns:** series, fiscal_year, next_no, prefix
- **Keys and indexes:** PK(series,fiscal_year); row-locked in billing.issue_invoice
- **RLS class / erasure:** D
- **Retention:** Never
- **Origin:** PG sequences leave gaps on rollback

#### `billing.invoices`

- **Purpose:** Invoices and credit notes
- **Migration / phase:** 0017 / P7 completion
- **Columns:** STD, rv, subscription_id, kind(invoice,credit_note), ref_invoice_id, series, number<=16, status(5), currency, period_start/end, subtotal/tax/total/paid_minor bigint, issued/due/paid_at, seller, buyer, tax_lines jsonb, pdf_key, provider, external_id
- **Keys and indexes:** UNIQUE(series,number); partial UNIQUE(tenant,subscription,period_start,kind) invoice and not void; CHECK total=subtotal+tax; ix(status,due_at)
- **RLS class / erasure:** TR (api SELECT only non-draft) + TP +D +E(retain)
- **Retention:** Never by purge; billing.record_retention_years (legal)
- **Origin:** Own ledger is required before any provider (D-048, D-050)

#### `billing.payments`

- **Purpose:** Payment history (manual now, provider P10)
- **Migration / phase:** 0017 / P7 completion
- **Columns:** STD, invoice_id, provider, method(bank_transfer,card,upi,cheque,other), external_ref, amount_minor > 0, currency, status(5), failure_code, received_at, recorded_by_admin, note
- **Keys and indexes:** fk(invoice); partial UNIQUE(provider,external_ref) WHERE provider<>'manual'; partial UNIQUE(tenant,provider,method,external_ref) WHERE provider='manual'; ix(tenant,received_at DESC)
- **RLS class / erasure:** TR + TP +D +E(retain)
- **Retention:** As invoices
- **Origin:** Partial payments and refunds are many per invoice

#### `billing.provider_events`

- **Purpose:** Payment webhook inbox
- **Migration / phase:** 0025 / P10
- **Columns:** id, provider, external_event_id, type, object_ref, payload redacted, received_at, processed_at, attempts, outcome, error
- **Keys and indexes:** UNIQUE(provider,external_event_id); partial ix WHERE processed_at IS NULL
- **RLS class / erasure:** D
- **Retention:** 400 d
- **Origin:** Duplicate and unordered webhooks (D-049)

#### `billing.subscription_changes`

- **Purpose:** Quotes and scheduled plan changes
- **Migration / phase:** 0014 / P5 completion
- **Columns:** STD, subscription_id, kind(8; tenant kinds upgrade, downgrade, interval, quantity, cancel, resume; activate and admin_adjust platform only), from/to_plan_version_id, to_interval, items, quote jsonb (server-built from plan_prices), quote_expires_at, keep jsonb, impact jsonb, status(8), effective_at, requested_by, decided_by_admin, decided_at
- **Keys and indexes:** partial UNIQUE(tenant) WHERE pending_approval/pending_payment/scheduled; ix(status,effective_at); fk(subscription)
- **RLS class / erasure:** TR (api SELECT only) + TP +D (writes only via billing.quote_change, confirm_change, cancel_change [EXECUTE app_api] and apply_change [EXECUTE app_worker, app_platform]) +E
- **Retention:** Quoted and expired 30 d, others kept until purge
- **Origin:** Preview, approval and period-end downgrade need durable state (D-046)

#### `billing.subscription_items`

- **Purpose:** Licensed add-on quantities
- **Migration / phase:** 0014 / P5 completion
- **Columns:** STD, subscription_id, component_key, quantity > 0, effective_from, effective_to
- **Keys and indexes:** partial UNIQUE(tenant,subscription,component_key) WHERE effective_to IS NULL; FK features
- **RLS class / erasure:** TR + TP +D +E(retain)
- **Retention:** With subscription
- **Origin:** Effective limit = plan + add-ons, with dated history

#### `billing.subscriptions`

- **Purpose:** Subscription state machine
- **Migration / phase:** 0006 / P2 core
- **Columns:** STD, rv, plan_version_id, status(7), interval, currency, anchor_date, period_start/end, trial_ends_at, past_due_at, grace_until, restricted_at, service_stop_at/by, cancel_at_period_end, auto_renew, dunning_paused_until/reason, status_reason, provider, external_id
- **Keys and indexes:** partial UNIQUE(tenant) WHERE status<>cancelled; ix(status,period_end); FK plan_version_id
- **RLS class / erasure:** TR + TP +D (write only by billing.transition / apply_change) +E(retain)
- **Retention:** Kept with billing records after purge
- **Origin:** baseline, altered

#### `billing.usage_alerts`

- **Purpose:** Threshold alert dedupe and history
- **Migration / phase:** 0014 / P5 completion
- **Columns:** tenant_id, feature_key, period_start, threshold, value, limit_value, fired_at
- **Keys and indexes:** PK(tenant,feature_key,period_start,threshold)
- **RLS class / erasure:** T + TP +E
- **Retention:** 400 d
- **Origin:** Once per period; inbox dedupe expires after 90 d

#### `billing.usage_checkpoints`

- **Purpose:** Exactly-once delta of cumulative counters
- **Migration / phase:** 0014 / P5 completion
- **Columns:** tenant_id, source_key (in:, out:, ai:), counter, accounted_at, closed
- **Keys and indexes:** PK(tenant,source_key); fillfactor 70
- **RLS class / erasure:** T (worker only) +E
- **Retention:** 24 h after closed
- **Origin:** Counter resets and retries would double count (D-053)

#### `billing.usage_counters`

- **Purpose:** Locked live counters for limits
- **Migration / phase:** 0006 / P2 core
- **Columns:** tenant_id, meter, qty, recounted_at
- **Keys and indexes:** PK(tenant,meter)
- **RLS class / erasure:** T + TP +D(INSERT) +E
- **Retention:** Purged with tenant
- **Origin:** baseline, altered

#### `billing.usage_metrics`

- **Purpose:** Daily dimensioned usage
- **Migration / phase:** 0014 / P5 completion
- **Columns:** tenant_id, day, meter, dim_kind(tenant,site,channel), dim_id, qty, peak, updated_at
- **Keys and indexes:** PK(tenant,day,meter,dim_kind,dim_id); ix(day,meter,dim_kind) INCLUDE(tenant_id,qty,peak)
- **RLS class / erasure:** TP (worker write) +E
- **Retention:** tenant, site 400 d; channel 100 d
- **Origin:** baseline, altered (dims added)

### Schema `catalog`

#### `catalog.ai_evaluations`

- **Purpose:** Latency, accuracy and field results
- **Migration / phase:** 0011 / P6 core
- **Columns:** id, kind(latency,accuracy,field), module_version_id NULL, model_version_id, dataset_key, dataset_manifest_sha256, validation_level(L1-L4), host, runtime, metrics jsonb, sample_n, indicative, evidence_ref, git_commit, started/finished_at, created_by
- **Keys and indexes:** FK both versions; ix(module_version_id,kind,finished_at DESC); CHECK non-latency => manifest and module version
- **RLS class / erasure:** G (no customer data)
- **Retention:** Append-only
- **Origin:** No benchmark or availability claim without a measured row (D-188)

#### `catalog.ai_model_versions`

- **Purpose:** Immutable weights pinned by sha256
- **Migration / phase:** 0011 / P6 core
- **Columns:** id, model_key, version, format(onnx), sha256, size_bytes, input_w/h, batch(fixed1,dynamic), io_contract, artifact_key, hash_origin(first_party,mirror,self_built), status(registered,approved,blocked,retired), approved_by/at
- **Keys and indexes:** UNIQUE(model_key,version); UNIQUE(sha256); CHECK approved => hash_origin<>mirror
- **RLS class / erasure:** G
- **Retention:** Retired while any event references it
- **Origin:** Events and rollouts need a stable model version id (brief 23)

#### `catalog.ai_models`

- **Purpose:** Model family, licence and dataset lineage
- **Migration / phase:** 0011 / P6 core
- **Columns:** key PK, task(detect,keypoint), capabilities, class_map, code_license, weights_license, dataset_lineage jsonb, source_url, commercial_review(pending,accepted,rejected), review_note, reviewed_by/at
- **Keys and indexes:** PK(key); CHECK lineage not empty; task CHECK blocks embedding models
- **RLS class / erasure:** G
- **Retention:** Never deleted
- **Origin:** Licence and lineage are per model family, not per weights file

#### `catalog.ai_module_versions`

- **Purpose:** Versioned behaviour, schema and evidence links of a module
- **Migration / phase:** 0011 / P6 core
- **Columns:** id, module_key, version, status(draft,validated,released,deprecated,withdrawn), evaluator_key, engine_min_version, config_schema + version, requirements, operating_points, fp_policy, supported_profiles, accuracy_evaluation_id, latency_evaluation_id, released_at/by
- **Keys and indexes:** UNIQUE(module_key,version); CHECK released => both evaluation ids and evaluator_key NOT NULL
- **RLS class / erasure:** G
- **Retention:** Never deleted; withdrawn
- **Origin:** Release gate needs a versioned row with evidence FKs (D-166)

#### `catalog.ai_modules`

- **Purpose:** 12 customer modules and global availability
- **Migration / phase:** 0011 / P6 core
- **Columns:** key PK, name, category, description, availability(planned,unavailable,available), unavailable_reason, planned_phase, current_version_id, capabilities text[], rule_types text[], limitations, regulatory_class(4), restricted_jurisdictions text[], sort, rv
- **Keys and indexes:** FK current_version_id deferrable; CHECK available => current_version_id; CHECK unavailable => reason
- **RLS class / erasure:** G (platform write)
- **Retention:** Never deleted; changes audited
- **Origin:** baseline, altered (status, model, config_schema moved)

#### `catalog.edge_releases`

- **Purpose:** Signed edge releases and root trust bundles, channels and cohorts
- **Migration / phase:** 0022 / P8 completion
- **Columns:** id, kind(binary,trust_bundle), os, arch, version, seq bigint, channel(pilot,beta,stable), status(draft,published,paused,withdrawn), manifest, signature, artifact_key, size, sha256, publisher, proto_min/max, state_schema, min_supported_seq, rollout jsonb, pilot_expires_at, signed
- **Keys and indexes:** UNIQUE(os,arch,version); UNIQUE(os,arch,seq); CHECK kind IN ('binary','trust_bundle'); CHECK(channel<>stable OR (signed AND publisher NOT NULL))
- **RLS class / erasure:** G (platform write)
- **Retention:** Withdrawn, never deleted
- **Origin:** baseline, altered (moved from 0002 to P8)

#### `catalog.features`

- **Purpose:** Typed entitlement key registry
- **Migration / phase:** 0002 / P1 core
- **Columns:** key PK, kind(limit,boolean,metered,enum), unit, meter NULL, period(none,month), required bool, default_overage(block_new,bill,notify_only), phase, description
- **Keys and indexes:** PK(key)
- **RLS class / erasure:** G
- **Retention:** Migration-managed
- **Origin:** One validated list for plan editor, overrides and enforcement (D-057)

#### `catalog.permissions`

- **Purpose:** Permission registry; platform keys use prefix admin.
- **Migration / phase:** 0002 / P1 core
- **Columns:** key PK, scope(tenant,platform), level(tenant,site,camera), delegable bool NOT NULL, description
- **Keys and indexes:** PK(key); UNIQUE(key,delegable) as FK target of custom roles
- **RLS class / erasure:** G
- **Retention:** Migration-managed
- **Origin:** baseline, altered (level replaces site_scoped)

#### `catalog.plan_entitlements`

- **Purpose:** Plan values per feature
- **Migration / phase:** 0002 / P1 core
- **Columns:** plan_version_id, feature_key, int_value NULL (= unlimited), bool_value, text_value, overage_policy NULL
- **Keys and indexes:** PK(plan_version_id,feature_key); FK features; CHECK num_nonnulls(values) <= 1; immutable after publish
- **RLS class / erasure:** G
- **Retention:** With draft version only
- **Origin:** baseline, altered (kind moved to features)

#### `catalog.plan_prices`

- **Purpose:** Configurable price per component, interval and currency
- **Migration / phase:** 0014 / P5 completion
- **Columns:** id, plan_version_id, component_key, pricing_model(flat,per_unit_licensed,per_unit_metered), interval(month,year), currency char(3), unit_amount_minor >= 0, included_qty, meter
- **Keys and indexes:** UNIQUE(plan_version_id,component_key,interval,currency); immutable after publish
- **RLS class / erasure:** G (platform write while draft)
- **Retention:** Never once published
- **Origin:** Brief forbids hardcoded prices; one version has many prices

#### `catalog.plan_versions`

- **Purpose:** Immutable plan version
- **Migration / phase:** 0002 / P1 core
- **Columns:** id, plan_key, version int, status(draft,published,retired), trial_days, trial_end_action(expire,restrict), illustrative bool, published_at/by
- **Keys and indexes:** UNIQUE(plan_key,version); trigger: immutable after publish; FK plan_key
- **RLS class / erasure:** G (platform write while draft)
- **Retention:** Never deleted once referenced
- **Origin:** baseline, altered

#### `catalog.plans`

- **Purpose:** Commercial plan family
- **Migration / phase:** 0002 / P1 core
- **Columns:** key PK, name, is_public, sort
- **Keys and indexes:** PK(key)
- **RLS class / erasure:** G (platform write)
- **Retention:** Never deleted once referenced
- **Origin:** baseline

#### `catalog.recorder_compatibility`

- **Purpose:** Registry per manufacturer, model and firmware
- **Migration / phase:** 0008; 0014; 0023 / P3 core; evidence rules P5; playback facts P9
- **Columns:** id, manufacturer, model, firmware, adapter_key, recorder_kind, onvif/rtsp/main/sub/enumeration yes-no, tested_status(5), validation_env, tested_at, evidence_ref, limitations, auth_behaviour, stream_profiles, poe_isolated; 0014: validation_level, evidence_run_id, review_status, superseded_by; 0023: historical_*
- **Keys and indexes:** UNIQUE(manufacturer,model,firmware); CHECK supported/partial => real_hardware + tested_at + evidence; 0014: FK evidence_run_id, CHECK level IN (L2,L3), trigger validate_support (same firmware, all mandatory steps pass)
- **RLS class / erasure:** G; repository returns review_status=published to tenants
- **Retention:** Never deleted; superseded
- **Origin:** baseline, altered

#### `catalog.recorder_test_runs`

- **Purpose:** Append-only evidence behind every support claim
- **Migration / phase:** 0014 / P5 completion
- **Columns:** id, compat_id, procedure(TP-SIM,TP-DVR,TP-NVR,TP-REMOTE), procedure_version, level(L1,L2,L3), firmware, agent_version, adapter_version, steps jsonb, outcome(pass,partial,fail), evidence_key, evidence_sha256, tester, run_at, created_by admin
- **Keys and indexes:** FK compat_id; ix(compat_id,run_at DESC); trigger forbids UPDATE and DELETE
- **RLS class / erasure:** G; grants to app_platform only
- **Retention:** Product life
- **Origin:** The supported status must reference a real passing run (D-125)

#### `catalog.regions`

- **Purpose:** Region and cell that binds tenants, media nodes and buckets
- **Migration / phase:** 0002 / P1 core
- **Columns:** key PK, display_name, country char(2) NOT NULL (cross-border derivation), status(planned,active,closed), cell_host, buckets jsonb{evidence,recordings,exports,logs,artifacts,replicas[]}, sort
- **Keys and indexes:** PK(key); CHECK buckets keys = {evidence,recordings,exports,logs,artifacts,replicas}
- **RLS class / erasure:** G (platform write)
- **Retention:** Never deleted; status closed
- **Origin:** home_region and node placement need one FK-checked region value (D-036)

#### `catalog.retention_caps`

- **Purpose:** Country limits per data class; ships empty
- **Migration / phase:** 0015 / P7 completion
- **Columns:** id, country char(2), data_class(snapshot,clip,event,recording,export), min_days, max_days, source_note, reviewed_by, reviewed_at, active
- **Keys and indexes:** partial UNIQUE(country,data_class) WHERE active
- **RLS class / erasure:** G (platform write)
- **Retention:** Deactivate only
- **Origin:** Reviewed legal caps must bound every retention setting (D-154)

#### `catalog.role_permissions`

- **Purpose:** Role to permission matrix
- **Migration / phase:** 0002 / P1 core
- **Columns:** role_key, permission_key
- **Keys and indexes:** PK(role_key,permission_key); FK both
- **RLS class / erasure:** G
- **Retention:** Migration-managed
- **Origin:** baseline

#### `catalog.roles`

- **Purpose:** Built-in tenant and platform roles
- **Migration / phase:** 0002 / P1 core
- **Columns:** key PK, scope(tenant,platform), name, description
- **Keys and indexes:** PK(key)
- **RLS class / erasure:** G
- **Retention:** Migration-managed
- **Origin:** baseline

### Schema `identity`

#### `identity.auth_tokens`

- **Purpose:** Single-use mail tokens
- **Migration / phase:** 0003; 0017; 0020; 0021 / P1 core; billing_email_verify P7; email_change and recovery_cancel P8
- **Columns:** id, kind(password_reset,email_verify; 0017: billing_email_verify; 0020: email_change, email_change_revert; 0021: recovery_cancel), token_hash, user_id, payload jsonb NULL, expires_at, used_at
- **Keys and indexes:** UNIQUE(token_hash); ix(user_id)
- **RLS class / erasure:** D; erasure delete via purge_step
- **Retention:** 7 d after expiry; all rows deleted by the restore gate
- **Origin:** baseline, altered

#### `identity.custom_role_permissions`

- **Purpose:** Delegable permissions of a custom role
- **Migration / phase:** 0020 / P8 completion
- **Columns:** tenant_id, role_id, permission_key, delegable bool DEFAULT true CHECK(delegable)
- **Keys and indexes:** PK(tenant,role,permission_key); FK(permission_key,delegable)->catalog.permissions; fk(role) CASCADE
- **RLS class / erasure:** T+D(SELECT) +E
- **Retention:** Cascade with role
- **Origin:** FK makes non-delegable grants impossible

#### `identity.custom_roles`

- **Purpose:** Customer-defined roles
- **Migration / phase:** 0020 / P8 completion
- **Columns:** STD, rv, name, description
- **Keys and indexes:** UNIQUE(tenant,name)
- **RLS class / erasure:** T+D(SELECT) +E
- **Retention:** Hard delete; 409 while assigned
- **Origin:** Brief lists roles as customer-managed (D-030)

#### `identity.invitations`

- **Purpose:** Invite with full scope
- **Migration / phase:** 0003; 0020 / P1 core
- **Columns:** STD, email_norm, role_key, scope_mode, site_ids uuid[], camera_ids uuid[], group_ids uuid[], token_hash, status(pending,accepted,revoked,expired), expires_at, invited_by, resend_count, last_sent_at; 0020: custom_role_id
- **Keys and indexes:** UNIQUE(token_hash); partial UNIQUE(tenant,email_norm) WHERE pending; fk(invited_by)
- **RLS class / erasure:** T+D +E
- **Retention:** Expired removed after 90 d
- **Origin:** baseline, altered

#### `identity.membership_camera_groups`

- **Purpose:** Access-group allow-list
- **Migration / phase:** 0008 / P3 core schema; UI P5
- **Columns:** tenant_id, membership_id, group_id, is_access_group bool DEFAULT true CHECK(is_access_group)
- **Keys and indexes:** PK(tenant,membership,group); FK(tenant,group_id,is_access_group)->camera_groups; fk(membership) CASCADE; ix(tenant,group_id)
- **RLS class / erasure:** T+D(SELECT, INSERT, DELETE) +E
- **Retention:** Cascade with membership; group delete blocked while used
- **Origin:** FK with the flag stops an ordinary group from granting access (D-024)

#### `identity.membership_cameras`

- **Purpose:** Direct camera allow-list for scope_mode cameras
- **Migration / phase:** 0008 / P3 core schema; UI P5
- **Columns:** tenant_id, membership_id, site_id, channel_id, created_at, created_by
- **Keys and indexes:** PK(tenant,membership,channel); fk(membership) CASCADE; fk3(channel); ix(tenant,channel_id)
- **RLS class / erasure:** T+D(SELECT, INSERT, DELETE) +E
- **Retention:** Cascade with membership; deleted in the DELETE camera transaction; tenant purge
- **Origin:** Camera-level scope is a brief requirement (L3); arrays cannot carry FKs

#### `identity.membership_sites`

- **Purpose:** Site allow-list for scope_mode sites
- **Migration / phase:** 0005 / P2 core
- **Columns:** tenant_id, membership_id, site_id
- **Keys and indexes:** PK(tenant,membership,site); fk both CASCADE; ix(tenant,site_id)
- **RLS class / erasure:** T+D(SELECT, INSERT, DELETE) +E
- **Retention:** Cascade with membership or site purge
- **Origin:** baseline

#### `identity.memberships`

- **Purpose:** User in tenant with role and scope mode
- **Migration / phase:** 0003; 0020 / P1 core
- **Columns:** STD, user_id, role_key, custom_role_id NULL (0020), scope_mode(all,sites,cameras) DEFAULT sites, status(active,disabled,removed), version, last_seen_at NULL, display_name_snapshot NULL (written at removal)
- **Keys and indexes:** UNIQUE(tenant,user_id); ix(user_id); CHECK company_admin => all; CHECK site_manager => not cameras; 0020: role_key NULL allowed, CHECK exactly one role, FK(tenant,custom_role_id)
- **RLS class / erasure:** T+D +E
- **Retention:** Status removed; row purged with tenant
- **Origin:** baseline, altered (scope_mode replaces all_sites)

#### `identity.registration_requests`

- **Purpose:** Pending signup before any tenant exists; password and display name are set only at /register/complete (D-223)
- **Migration / phase:** 0003 / P1 core
- **Columns:** id, email_norm, company_name, country, subdivision NULL, home_region NOT NULL, timezone, contact_phone, accepted_document_ids uuid[] (request sends sha256 per id; must equal legal_documents.sha256, else 409 document_changed), token_hash, expires_at, consumed_at, resend_count, ip
- **Keys and indexes:** UNIQUE(token_hash); FK home_region->catalog.regions; partial ix(email_norm) WHERE consumed_at IS NULL (completion consumes every open row of that e-mail)
- **RLS class / erasure:** D
- **Retention:** 24 h after expiry or use
- **Origin:** baseline, altered

#### `identity.sessions`

- **Purpose:** Opaque browser sessions with step-up state
- **Migration / phase:** 0003 / P1 core
- **Columns:** id, token_hash, prev_token_hash, prev_valid_until, user_id, active_tenant_id, active_membership_id, stage(mfa,full), mfa_at, reauth_at, auth_time, last_seen_at, idle/absolute_expires_at, rotate_required, revoked_at, revoke_reason, ip, ua
- **Keys and indexes:** UNIQUE(token_hash); FK(active_tenant_id,active_membership_id)->memberships; ix(user_id)
- **RLS class / erasure:** D; erasure delete via purge_step (step 1: active_tenant_id = tenant)
- **Retention:** 30 d after end
- **Origin:** baseline, altered

#### `identity.user_credentials`

- **Purpose:** Password hash and lockout
- **Migration / phase:** 0003 / P1 core
- **Columns:** user_id PK, password_hash, changed_at, failed_count, last_failed_at, locked_until
- **Keys and indexes:** PK/FK users
- **RLS class / erasure:** D; erasure delete via purge_step (user without other membership)
- **Retention:** With user
- **Origin:** baseline

#### `identity.user_recovery_codes`

- **Purpose:** Hashed MFA recovery codes (10)
- **Migration / phase:** 0020 / P8 completion
- **Columns:** id, user_id, code_hash, used_at
- **Keys and indexes:** UNIQUE(user_id,code_hash)
- **RLS class / erasure:** D; erasure delete via purge_step (user without other membership)
- **Retention:** Replaced on regenerate
- **Origin:** Single-use state per code

#### `identity.user_totp`

- **Purpose:** Tenant user second factor
- **Migration / phase:** 0020 / P8 completion
- **Columns:** user_id PK, secret_enc, kid, confirmed_at, last_step, failed_count, locked_until
- **Keys and indexes:** PK/FK users
- **RLS class / erasure:** D; erasure delete via purge_step (user without other membership)
- **Retention:** Deleted on disable or with user
- **Origin:** Tenant MFA (D-079) needs replay state apart from the password row

#### `identity.users`

- **Purpose:** Global person identity
- **Migration / phase:** 0003 / P1 core
- **Columns:** id, email_norm, email_display, display_name, locale, status(active,disabled,deleted), email_verified_at, last_login_at
- **Keys and indexes:** UNIQUE(email_norm)
- **RLS class / erasure:** U (self, or member of the current tenant with m.status IN ('active','disabled'); app_api has no grant on last_login_at)+D; erasure anonymise via purge_step (no other membership)
- **Retention:** Anonymised when the last membership is purged
- **Origin:** baseline

### Schema `jobs`

#### `jobs.jobs`

- **Purpose:** Job queue with dead letters
- **Migration / phase:** 0004 / P1 core
- **Columns:** id, tenant_id NULL, kind, payload, dedupe_key, priority, run_at, state(queued,running,succeeded,failed,dead), attempts, max_attempts, lease_until, worker, last_error, error_class, correlation_id, dead_at, resolved_at/by, resolution(retried,discarded)
- **Keys and indexes:** partial UNIQUE NULLS NOT DISTINCT(tenant,kind,dedupe_key) WHERE queued/running; partial ix(priority,run_at); partial ix(dead_at) unresolved
- **RLS class / erasure:** D (incl. jobs.admin_list/admin_retry/admin_discard 0004, EXECUTE app_platform, no payload column); erasure delete via purge_step
- **Retention:** Succeeded 7 d; dead 90 d after resolution
- **Origin:** baseline, altered

#### `jobs.outbox`

- **Purpose:** Transactional hints for SSE and fan-out
- **Migration / phase:** 0004 / P1 core
- **Columns:** STD, audience(scope,member,tenant) NOT NULL, membership_id NULL, topic, site_id, channel_id, required_permission, payload, correlation_id, relayed_at
- **Keys and indexes:** CHECK((audience='member') = (membership_id IS NOT NULL)); partial ix(created_at) WHERE relayed_at IS NULL; no FK on channel_id or membership_id (transient)
- **RLS class / erasure:** T+D +E
- **Retention:** 24 h
- **Origin:** baseline, altered (channel_id D-026; audience and membership_id SEC-R14)

#### `jobs.schedules`

- **Purpose:** Internal periodic job definitions, not customer schedules
- **Migration / phase:** 0004 / P1 core
- **Columns:** key PK, kind, interval_s or cron, payload, enabled, next_run_at, last_run_at
- **Keys and indexes:** PK(key); ix(next_run_at)
- **RLS class / erasure:** D
- **Retention:** Config
- **Origin:** baseline

### Schema `media`

#### `media.media_nodes`

- **Purpose:** Media node, placement budget and drain state
- **Migration / phase:** 0009 / P4 core; drain P8
- **Columns:** id, region FK, az, hostname, ingest_url, whep_base, hls_base, rtsp_private_url, state(5), instance_id, versions, sync_version, jwks_version, max_publishers, max_readers (WHEP+HLS+AI; replaces max_whep), max_ingress_kbps, max_egress_kbps, max_disk_gb, assigned_*, capacity_source, capacity_ref, load jsonb, last_report_at, drain_requested_at/by, retired_at
- **Keys and indexes:** PK(id); UNIQUE(id,region) as composite FK target; ix(region,state); CHECK measured => capacity_ref
- **RLS class / erasure:** G (worker column UPDATE; platform UPDATE state and budgets)
- **Retention:** Never deleted; retired
- **Origin:** baseline, altered

#### `media.revocations`

- **Purpose:** Denylist feed for agents
- **Migration / phase:** 0009 / P4 core
- **Columns:** id bigint identity PK, kind(device,stream,viewer,session,tenant,worker,jti), subject, min_epoch, tenant_id, expires_at
- **Keys and indexes:** PK(id) as cursor; ix(expires_at)
- **RLS class / erasure:** D; erasure delete via purge_step
- **Retention:** Deleted after expires_at
- **Origin:** baseline

#### `media.stream_stats_5m`

- **Purpose:** Only media statistics table; quality history and metering source
- **Migration / phase:** 0014 / P5 completion
- **Columns:** tenant_id, stream_id, bucket, node_id, channel_id, site_id, bytes_in, bytes_out, kbps_avg/min/max, ready_s, interruptions, readers_max, lost_pct, gap_ms_max, edge_in_kbps, edge_out_kbps
- **Keys and indexes:** PK(tenant,stream,bucket,node_id); fk(stream); ix(tenant,bucket)
- **RLS class / erasure:** T (api SELECT grant, worker DML) +E
- **Retention:** 14 d, after roll-up
- **Origin:** Replaces health_samples and usage_events with one table (L6, D-147)

### Schema `ops`

#### `ops.backup_runs`

- **Purpose:** Backup and restore-test evidence
- **Migration / phase:** 0021 / P8 completion
- **Columns:** id, region, kind(6), status(running,ok,failed), started_at, finished_at, bytes, sha256, location_hash, key_ref, checks, error, restore_fence_at
- **Keys and indexes:** ix(kind,finished_at DESC)
- **RLS class / erasure:** P+D
- **Retention:** 400 d
- **Origin:** Backup age alert and DR claims need recorded runs

#### `ops.component_heartbeats`

- **Purpose:** Single process and dependency health source
- **Migration / phase:** 0004 / P1 core
- **Columns:** component, instance, region, version, status(ok,degraded,failed), detail, metrics, reported_at
- **Keys and indexes:** PK(component,instance); ix(reported_at)
- **RLS class / erasure:** D (ops.heartbeat write, ops.system_health read)
- **Retention:** Silent 7 d removed
- **Origin:** Replaces jobs.worker_heartbeats and covers every process (D-076)

#### `ops.error_groups`

- **Purpose:** Grouped system errors for Super Admin
- **Migration / phase:** 0021 / P8 completion
- **Columns:** fingerprint bytea PK, app, kind(http,job,ws,agent,worker), route, exc_type, count, first_seen, last_seen, last_request_id, muted_until
- **Keys and indexes:** PK(fingerprint); ix(last_seen DESC)
- **RLS class / erasure:** D write by ops.error_hit; SELECT app_platform
- **Retention:** 30 d after last_seen
- **Origin:** Admin errors view without a log collector on this PC (D-017)

#### `ops.provider_callbacks`

- **Purpose:** Replay-safe notification callbacks
- **Migration / phase:** 0025 / P10
- **Columns:** id, provider_key, external_event_id, received_at, signature_ok, status_mapped, provider_message_id, processed_at, body_redacted
- **Keys and indexes:** UNIQUE(provider_key,external_event_id)
- **RLS class / erasure:** D
- **Retention:** 30 d
- **Origin:** Delivered status needs a signed, deduplicated callback

#### `ops.rate_limits`

- **Purpose:** Counters for security-sensitive kinds only
- **Migration / phase:** 0004 / P1 core
- **Columns:** key bytea (HMAC), window_start, count
- **Keys and indexes:** PK(key,window_start); UNLOGGED
- **RLS class / erasure:** D
- **Retention:** After window
- **Origin:** baseline

#### `ops.replay_jti`

- **Purpose:** Single-use JWT ids
- **Migration / phase:** 0004 / P1 core
- **Columns:** issuer, jti, expires_at
- **Keys and indexes:** PK(issuer,jti); ix(expires_at); UNLOGGED
- **RLS class / erasure:** D
- **Retention:** At expires_at
- **Origin:** baseline

### Schema `platform`

#### `platform.account_recoveries`

- **Purpose:** Lost-admin recovery case
- **Migration / phase:** 0021 / P8 completion
- **Columns:** id, tenant_id NULL, claimed_company, claimed_email_norm, new_email_norm, status(8), evidence_note, handled_by, approved_by, cooling_until, cancel_token_hash, ip, created_at
- **Keys and indexes:** CHECK(approved_by IS NULL OR (handled_by IS NOT NULL AND approved_by <> handled_by)); ix(status,created_at)
- **RLS class / erasure:** P+D (insert by authn.recovery_request); erasure anonymise via purge_step (claimed_email_norm, new_email_norm, ip set NULL)
- **Retention:** 400 d
- **Origin:** Tenant may be unknown, so a tenant-scoped ticket cannot hold it (D-061)

#### `platform.admin_credentials`

- **Purpose:** Admin password and TOTP; set only through admin_tokens (activate, password_reset), never by another admin
- **Migration / phase:** 0003 / P1 core
- **Columns:** admin_user_id PK, password_hash, totp_secret_enc, totp_confirmed_at, last_totp_step, failed_count, locked_until
- **Keys and indexes:** PK/FK admin_user_id
- **RLS class / erasure:** P
- **Retention:** With admin
- **Origin:** baseline

#### `platform.admin_recovery_codes`

- **Purpose:** Hashed admin MFA recovery codes
- **Migration / phase:** 0003 / P1 core
- **Columns:** id, admin_user_id, code_hash, used_at
- **Keys and indexes:** FK; UNIQUE(admin_user_id,code_hash)
- **RLS class / erasure:** P
- **Retention:** Replaced on regenerate
- **Origin:** baseline

#### `platform.admin_sessions`

- **Purpose:** Admin browser sessions
- **Migration / phase:** 0003 / P1 core
- **Columns:** id, token_hash, admin_user_id, stage(enroll,mfa,full; enroll only from an activate or totp_reset token and allows only TOTP enroll/confirm), idle_expires_at, absolute_expires_at, reauth_at, revoked_at, ip, ua
- **Keys and indexes:** UNIQUE(token_hash); ix(admin_user_id)
- **RLS class / erasure:** P
- **Retention:** 30 d after end
- **Origin:** baseline

#### `platform.admin_tokens`

- **Purpose:** Single-use admin activation, TOTP-reset and password-reset tokens
- **Migration / phase:** 0003 / P1 core (schema); activation P2 core (WP 2.2)
- **Columns:** id, kind(activate,totp_reset,password_reset), token_hash, admin_user_id, created_by NULL, approved_by NULL, expires_at (24 h), used_at
- **Keys and indexes:** UNIQUE(token_hash); FK admin_user_id, created_by, approved_by -> admin_users; CHECK(approved_by IS NULL OR approved_by<>created_by); ix(admin_user_id)
- **RLS class / erasure:** P
- **Retention:** 7 d after expiry or use; all rows deleted by the restore gate
- **Origin:** Admins activate and re-enrol TOTP only via a mailed single-use token, never password-only (D-224)

#### `platform.admin_users`

- **Purpose:** Platform administrators
- **Migration / phase:** 0003 / P1 core
- **Columns:** id, email_norm, display_name, role_key, country char(2) NOT NULL (owner-set; grant definer derives cross_border from it), status, last_login_at
- **Keys and indexes:** UNIQUE(email_norm); FK catalog.roles
- **RLS class / erasure:** P
- **Retention:** Disabled, never deleted (audit subject)
- **Origin:** baseline

#### `platform.ai_quality_daily`

- **Purpose:** Counts per module and model version for canary gates
- **Migration / phase:** 0024 / P10 (DEFERRED with shadow/canary)
- **Columns:** day, tenant_id, module_key, module_version, model_version_id, events, false_positives, fp_by_reason, camera_seconds
- **Keys and indexes:** PK(day,tenant_id,module_key,module_version,model_version_id)
- **RLS class / erasure:** P+D (counts only); erasure delete via purge_step
- **Retention:** 400 d
- **Origin:** Platform may not read events; gates need counts (D-189)

#### `platform.ai_rollouts`

- **Purpose:** Which model version serves a capability
- **Migration / phase:** 0011 / P6 core (1 seeded full row + rollback-to-previous); shadow/canary DEFERRED(P10)
- **Columns:** id, capability, from/to_model_version_id, stage(draft,shadow,canary,full,superseded,rolled_back), percent 0..100, selector, gates, observations, stage_changed_at, changed_by, rollback_reason
- **Keys and indexes:** partial UNIQUE(capability) WHERE full; partial UNIQUE(capability) WHERE shadow or canary; FK model versions
- **RLS class / erasure:** P+D (read by jobs.ai_claim)
- **Retention:** Kept as history
- **Origin:** Rollback must be one row change resolved at lease claim (D-182)

#### `platform.ai_workers`

- **Purpose:** Worker inventory, capacity and lease liveness
- **Migration / phase:** 0011; 0026 lease cols / P6 core
- **Columns:** id, service_account_id, region NOT NULL FK (copied from the account), host, az, engine_version, backend, device, precision, capacity_units, used_units, fps_scale, models_ready uuid[], modules text[], state(starting,active,draining,model_invalid,lost), registered_at, last_seen_at, last_report_seq, camera_set_hash, stats
- **Keys and indexes:** FK service_account_id; FK region->catalog.regions; ix(state,last_seen_at)
- **RLS class / erasure:** P+D
- **Retention:** 7 d after last_seen_at
- **Origin:** Admission and Super Admin health need per-worker capacity; component_heartbeats has none

#### `platform.cost_allocations`

- **Purpose:** Closed monthly shared-pool allocation
- **Migration / phase:** 0026 / P11b
- **Columns:** tenant_id (zero uuid = idle), month, pool_key, driver_meter, driver_qty, share, amount_micros, basis, closed_at
- **Keys and indexes:** PK(month,pool_key,tenant_id)
- **RLS class / erasure:** P+D(DELETE, purge_step); erasure delete
- **Retention:** Kept
- **Origin:** Closed months must not change when rates change

#### `platform.cost_rates`

- **Purpose:** Dated unit costs
- **Migration / phase:** 0021 / P8 completion
- **Columns:** id, resource_key, unit, rate_micros, currency, effective_from, effective_to, basis(invoice,list_price,estimate), note, entered_by
- **Keys and indexes:** UNIQUE(resource_key,currency,effective_from)
- **RLS class / erasure:** P
- **Retention:** Kept
- **Origin:** Cost per tenant needs dated rates; missing rate shows as missing (D-056)

#### `platform.idempotency_keys`

- **Purpose:** Replay store for marked admin POSTs
- **Migration / phase:** 0003 / P1 core (schema); used P2 core (WP 2.2)
- **Columns:** admin_user_id, operation_id, key, request_hash, status, resource_id, response NULL (always NULL for x-secret-response operations), expires_at
- **Keys and indexes:** PK(admin_user_id,operation_id,key); ix(expires_at)
- **RLS class / erasure:** P
- **Retention:** 24 h
- **Origin:** Admin operations need idempotency without storing one-time secrets (D-226)

#### `platform.legal_documents`

- **Purpose:** Versioned legal and consent texts
- **Migration / phase:** 0003 / P1 core (texts are drafts)
- **Columns:** id, kind(tos,dpa,privacy,aup,subprocessors,event_evidence,continuous_recording,support_access,cross_border,ai_use), locale, version, body_key, sha256, status(draft,published,retired), effective_at
- **Keys and indexes:** UNIQUE(kind,locale,version)
- **RLS class / erasure:** G (platform write)
- **Retention:** Never deleted
- **Origin:** Consent must point to an exact text version and hash (D-069)

#### `platform.notification_providers`

- **Purpose:** Provider registry, status, priority and circuit; never secrets
- **Migration / phase:** 0016 / P7 completion
- **Columns:** key PK, channel, adapter, enabled, priority, regions, config, secret_refs jsonb (names), config_status(ready,not_configured,disabled,not_implemented), circuit_state/until, rate_per_s, unit_cost_micros, currency, last_probe_at/result
- **Keys and indexes:** PK(key); CHECK secret_refs match env:AIV_*_FILE or sm:
- **RLS class / erasure:** P; worker SELECT + UPDATE(config_status,circuit_*,last_probe_*)
- **Retention:** Config
- **Origin:** Honest channel availability without tenant-stored secrets (D-201)

#### `platform.replay_ledger`

- **Purpose:** Erasures and security-state changes replayed by the restore gate before readiness
- **Migration / phase:** 0021 / P8 completion
- **Columns:** id, kind(erasure,device_revoke,user_disable,session_revoke_all,credential_reset,grant_revoke,service_account_revoke,consent_withdraw), tenant_id NULL (no FK), scope(tenant,company,site,camera,evidence,user) NULL, subject_ids uuid[], completed_at, object_copy_key
- **Keys and indexes:** ix(completed_at)
- **RLS class / erasure:** P+D (appended by definers in the action transaction; copied to object storage); erasure retain
- **Retention:** Until every older backup expired + 30 d
- **Origin:** A restore would resurrect deleted data and revoked access; one ledger covers both (D-060)

#### `platform.security_incidents`

- **Purpose:** Incident record with regulator clocks
- **Migration / phase:** 0026 / P11a
- **Columns:** id, severity, status, aware_at, summary, affected_tenant_ids uuid[], certin_due_at, dpdp_due_at, gdpr_due_at, notified, closed_at
- **Keys and indexes:** ix(status,aware_at)
- **RLS class / erasure:** P; erasure retain (no tenant_id column; affected_tenant_ids kept 5 y, counsel)
- **Retention:** 5 y (counsel)
- **Origin:** Deadline clocks need a durable record in production operations

#### `platform.service_accounts`

- **Purpose:** One account per media agent, AI worker or ops job
- **Migration / phase:** 0003; 0009 FK; 0020 / P1 core; rotation P8
- **Columns:** id, kind(media_agent,ai_worker; ops 0020), name, region NULL FK, az NULL, node_id NULL, token_hash, status, last_seen_at; 0020: prev_token_hash, prev_valid_until, rotated_at, rotate_required bool
- **Keys and indexes:** UNIQUE(name); FK region->catalog.regions; CHECK(kind='ops' OR region IS NOT NULL); FK node_id->media_nodes added 0009
- **RLS class / erasure:** P+D; region and az written only by app_platform (register bodies cannot set them)
- **Retention:** Revoked kept 400 d
- **Origin:** baseline, altered

#### `platform.settings`

- **Purpose:** Typed allowlisted settings, each with a consumer
- **Migration / phase:** 0003 / P1 core
- **Columns:** key PK, value jsonb, updated_by, updated_at
- **Keys and indexes:** PK(key); unknown key = 422 in app
- **RLS class / erasure:** P; named non-secret keys through definer
- **Retention:** n/a
- **Origin:** baseline

#### `platform.tenant_purges`

- **Purpose:** Resumable purge steps and certificate
- **Migration / phase:** 0021 / P8 completion
- **Columns:** tenant_id PK (no FK), tenant_ref, requested_by_kind, step, state(pending,running,done,failed,held; held = step 0 refused while suspend_reason = legal_order, no purge hold), counts jsonb{table:{pre,deleted,post}}, residual, started_at, finished_at, certificate (issued only if deleted=pre and post=0 for every table)
- **Keys and indexes:** PK(tenant_id)
- **RLS class / erasure:** P+D; erasure retain (permanent)
- **Retention:** Permanent
- **Origin:** A purge spans hours and stores; it needs crash-safe steps (D-059)

#### `platform.tenants`

- **Purpose:** Isolation and billing boundary, lifecycle and one derived service profile
- **Migration / phase:** 0003 / P1 core
- **Columns:** id uuidv7 PK, ref, name, status(5), suspend_mode/reason_code/note (orthogonal to closure; only platform_owner clears), suspended_at/by, service_profile(7) + _at, closure_mode, closure_requested_by_kind(tenant,platform) NULL, status_before_closing NULL, closing_at, purge_after, country, subdivision, home_region, residency_mode, default_timezone, require_mfa, session_idle_max_s
- **Keys and indexes:** UNIQUE(ref); UNIQUE(id,home_region) as composite FK target; FK home_region->catalog.regions + immutable trigger; CHECK(suspend_mode IS NULL OR status IN ('suspended','closing','purging')); CHECK(status<>'suspended' OR suspend_mode IS NOT NULL); CHECK closing => purge_after; partial ix(purge_after) WHERE closing (no hold clause)
- **RLS class / erasure:** special on id: api SELECT + UPDATE(name,timezone,policy) own row; worker SELECT; platform ALL; +D; erasure retain (tombstone)
- **Retention:** Tombstone kept (id, ref, country, closed_at)
- **Origin:** baseline, altered (purge_hold_reason dropped, CF-19)

## Rejected tables (not to be created)

- app.health_samples and weekly partitions -> media.stream_stats_5m + status_transitions (L6)
- billing.usage_events -> usage_checkpoints + usage_metrics (D-053)
- billing.billing_customers -> billing.billing_accounts
- billing.billing_events -> billing.provider_events (P10 only)
- app.stream_stats_5m -> media.stream_stats_5m (D-147)
- app.data_exports and app.report_runs -> app.export_jobs (D-066)
- app.legal_acceptances, tenants.terms_*, tenant_ai_modules.attestation, support_grants.cross_border_ack_* -> app.consent_records (D-069)
- app.notification_channels (with secret_enc) -> platform.notification_providers + app.notification_settings (D-201)
- app.user_preferences and app.live_layouts -> localStorage, URL state, users.locale (D-214)
- jobs.worker_heartbeats -> ops.component_heartbeats; lease liveness on platform.ai_workers (D-076)
- stream_state_history -> app.status_transitions (D-071)
- ai_tasks, frame-task table, clip jobs table -> snapshots and video_clips rows are their own queues
- app.schedules, schedule jsonb on cameras, rules and recording configs -> app.time_schedules
- Playback session table -> viewer_sessions.mode=playback (D-159)
- Access-log table -> audit.audit_logs category access
- Unsupported-model report table -> edge_diagnostics kind=compat (D-126)
- Bandwidth-test result table -> edge_diagnostics kind=bandwidth
- Edge update history table -> edge_commands + edge_devices.release_seq + audit
- Location and floor tables -> location_label, floor_label text (D-196)
- Jurisdiction table -> contracts/jurisdictions.yaml (D-038)
- Key and rotation tables -> keyring files under AIV_KEYS_DIR (D-085)
- Generic evidence table -> event_evidence + snapshots + video_clips
- Separate entitlements table -> features + plan_entitlements + entitlement_overrides
- Pending-retention table -> retention_policies.pending jsonb
- Usage alert settings table -> billing_accounts.usage_alerts jsonb
- Per-viewer QoE sample table -> aggregates in viewer_sessions.qoe
- legal_hold columns and indexes, evidence hold (D-074)
- camera_groups.scope and owner_membership_id, private groups (D-025)
- streams.epoch, streams.desired, profile third; stream_assignments.lease_until and record bool
- ai_configurations.enabled, name, params; ai_zones.ai_configuration_id, rules[], direction, colour hex, kind exclude
- snapshots.origin -> purpose; viewer_sessions.playback_bytes -> bytes_out; media_nodes.capacity jsonb -> typed budgets; drain_started_at -> drain_requested_at
- retention_policies.export_days (fixed by D-067); site_privacy_profiles.retention_cap_days (one retention source)
- camera_channels.online_status_cached (pure function of status_cached); recording_configs.status_* (held by camera_channels + status_transitions)
- events.count, last_update_at, model_sha256 -> occurrence_count, last_seen_at, model_version_id + details.provenance
- platform.cells and cross-cell identity DB (D-037); tenant geo-fence table (P10)
- ops.ensure_partitions / drop_expired_partitions functions until a partition trigger fires

## Gap rows for brief section 23 (12)

#### DB-B23.01: Tenants, companies and sites

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P1-P2 core (● core gate of this phase)
- **Capability status:** PLANNED(P2)
- **Gap:** Company level implicit; no home region, service profile or site country.
- **Solution:** platform.tenants (home_region immutable, service_profile, suspend_mode orthogonal to closure); app.companies with partial unique default; app.sites with company_id NOT NULL composite FK, country, subdivision, timezone.
- **Where (components, DB, API, UI):** migrations 0003, 0005; platform.tenants, app.companies, app.sites; /api/v1/company, /sites; /settings/company, /sites
- **Acceptance tests:** T-SAAS-03, T-SCL-22, TEN-01
- **External dependencies and risk:** None; second company untested until P10

#### DB-B23.02: Users, roles, permissions, memberships and invitations

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P1-P3 core; P8 custom roles (● core gate of this phase)
- **Capability status:** PLANNED(P2)
- **Gap:** Site scope only; no camera scope tables, delegable flag or custom roles.
- **Solution:** identity.users; memberships (scope_mode, status); invitations; catalog.roles, permissions (level, delegable), role_permissions; membership_sites, _cameras, _camera_groups (access-group FK); custom_roles P8.
- **Where (components, DB, API, UI):** migrations 0002, 0003, 0005, 0008, 0020; identity.*, catalog.roles/permissions; /api/v1/users, /invitations, /roles; /users, /roles
- **Acceptance tests:** T-SAAS-10, T-SAAS-11, ISO-06, ISO-07, ISO-18
- **External dependencies and risk:** None; role escalation through custom roles (FK to delegable keys)

#### DB-B23.03: Plans, subscriptions, entitlements and usage metrics

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P1-P2 core; P5 and P7 completion (● core gate of this phase)
- **Capability status:** PLANNED(P2)
- **Gap:** Subscription and entitlements only; billing, prices, usage and invoices cut.
- **Solution:** catalog.features, plans, plan_versions, plan_entitlements, plan_prices; billing.subscriptions, subscription_items, subscription_changes, entitlement_overrides, usage_counters, usage_metrics, usage_checkpoints, usage_alerts.
- **Where (components, DB, API, UI):** migrations 0002, 0006, 0014, 0017; catalog.*, billing.* incl. invoices and payments; /api/v1/subscription*, /usage/*; /billing
- **Acceptance tests:** T-SAAS-12, T-SAAS-13, T-SAAS-27, T-SAAS-46
- **External dependencies and risk:** None; usage write load at scale (batched statements)

#### DB-B23.04: Edge devices, pairing tokens, recorders, compatibility, channels, streams, sessions

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P3-P4 core; P5 completion (● core gate of this phase)
- **Capability status:** PLANNED(P3)
- **Gap:** UNIQUE(edge,host,port) recorders; no channel_key rule, test runs or region-bound assignments.
- **Solution:** edge_devices, keys, pairing tokens; recorders device_uid per site, nullable edge; channel_key partial UNIQUE on live rows (no revival); stream_assignments region FKs; stream and viewer sessions; recorder_test_runs append-only.
- **Where (components, DB, API, UI):** migrations 0007-0009, 0014; app.edge_*, recorders, camera_channels, streams, stream_*, viewer_sessions, catalog.recorder_*; edge and camera routes
- **Acceptance tests:** T-EDGE-60, T-EDGE-47, T-EVT-01, T-SEC-07, ISO-17
- **External dependencies and risk:** None; recorder serial change on swap creates new cameras

#### DB-B23.05: AI modules, model versions, configurations, zones and rules

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P6 core (● core gate of this phase)
- **Capability status:** PLANNED(P6)
- **Gap:** One config per camera, rule_id = configuration id, no versions or revisions.
- **Solution:** catalog.ai_modules, ai_module_versions, ai_models, ai_model_versions, ai_evaluations; app.ai_configurations, ai_zones, ai_rules, immutable ai_config_revisions, leases, runtime; tenant_ai_modules with ai_use consent FK.
- **Where (components, DB, API, UI):** migration 0011; catalog.ai_*, app.ai_*, platform.ai_workers, ai_rollouts; /api/v1/ai/*, /cameras/{id}/ai-layout; /ai, /cameras/[id]/ai
- **Acceptance tests:** T-AI-01, T-AI-17, T-AI-19, T-AI-20, AIM-01, AIM-07
- **External dependencies and risk:** None; seed and worker evaluator drift (contract test)

#### DB-B23.06: Events, evidence, snapshots, video clips, recordings and retention policies

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P6 core; P7 completion; P10 recordings (● core gate of this phase)
- **Capability status:** PLANNED(P6); DEFERRED(P10)
- **Gap:** Events and snapshots existed; no rule link, evidence link table, recordings or caps.
- **Solution:** app.events (source_key unique, rule_id -> ai_rules), append-only event_actions, event_evidence links, snapshots and video_clips as own queues; retention_policies + catalog.retention_caps; recording_configs, segments, days in P10.
- **Where (components, DB, API, UI):** migrations 0010, 0012, 0015, 0024; app.events, snapshots, video_clips, retention_policies, recording_*; /events, /evidence, /recordings
- **Acceptance tests:** T-EVT-17, T-EVT-18, T-MEDIA-43, EVN-01, RCD-03
- **External dependencies and risk:** None; events table growth (partition at 30M rows, P11b)

#### DB-B23.07: Notifications, notification preferences and delivery attempts

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P7 core inbox; P7 completion engine; P9 push (● core gate of this phase)
- **Capability status:** PLANNED(P7)
- **Gap:** Inbox and email adapter only; no preferences, rules, escalation or attempt log.
- **Solution:** app.notifications inbox (0013, end of M1 chain); 0016 settings, preferences, rules with targets, steps, recipients, escalations and deliveries as own queues, attempts; platform.notification_providers by secret_ref; push table P9.
- **Where (components, DB, API, UI):** migrations 0013, 0016, P9; app.notification_*, platform.notification_providers; /api/v1/notifications, /notification-*; /notifications
- **Acceptance tests:** T-EVT-30, T-EVT-38, T-EVT-44, NOT-03, NOT-04
- **External dependencies and risk:** None; alert fatigue (cooldown, storm guard)

#### DB-B23.08: Support tickets and support grants

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P7 tickets; P8 grants and ref open
- **Capability status:** PLANNED(P7)
- **Gap:** Grants only; no tickets, typed refs or camera rows (array without FK).
- **Solution:** app.support_tickets, support_ticket_messages (visibility), support_ticket_refs (typed, per-kind permission) in 0018; support_grants (ticket NOT NULL, cross_border consent FK) and support_grant_cameras (1-16) in 0019; TS policies.
- **Where (components, DB, API, UI):** migrations 0018, 0019; app.support_*; /api/v1/support-tickets, /support-grants, /admin/v1/support-*; /support
- **Acceptance tests:** T-SAAS-30, T-SAAS-31, T-SAAS-32, ADM-03, ADM-04
- **External dependencies and risk:** Support staffing; secrets pasted into tickets (warning, no upload)

#### DB-B23.09: Relationships, foreign keys, indexes and unique constraints

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P0 design; P1 core (● core gate of this phase)
- **Capability status:** PLANNED(P1)
- **Gap:** Keys existed without composite rule, ON DELETE policy or ER coverage.
- **Solution:** STD PK (tenant_id,id); composite fk/fk3 FKs; ON DELETE NO ACTION default, CASCADE only for pure children, schedules NO ACTION; tenant-leading uniques with allowlist; keyset indexes; no pg_trgm under RLS; 6 ER diagrams.
- **Where (components, DB, API, UI):** migration_utils, expected_catalog.py; all tables; no API; DATABASE_SCHEMA.md generated
- **Acceptance tests:** T-SCL-52, ISO-01, TEN-01
- **External dependencies and risk:** None; site_id drift prevented by fk3 parents

#### DB-B23.10: Migrations

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P0 map; P1 core tooling (● core gate of this phase)
- **Capability status:** PLANNED(P1)
- **Gap:** 0001-0014 in critic order; no expand/contract lint or numbering rule.
- **Solution:** One linear chain 0001-0026 (0001-0013 = M1 chain); expand, contract or data headers linted; contract at least 1 release and 7 d later; no down-migration; gate = upgrade from empty, alembic check, catalog meta-test.
- **Where (components, DB, API, UI):** backend/migrations, tools/migration_lint.py; all tables; no API; no UI
- **Acceptance tests:** T-SEC-38, T-SCL-52, ISO-01
- **External dependencies and risk:** None; packages landing out of order need renumbering before commit

#### DB-B23.11: Deletion behaviour and data retention

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P1 helper; P7 expiry; P8 purge (● core gate of this phase)
- **Capability status:** PLANNED(P1)
- **Gap:** No erasure class per table, eraser principal, purge order or retention schedule.
- **Solution:** Each table classed delete|anonymise|retain in expected_catalog.py (unlisted = CI failure); erase_select/erase_delete TO app_eraser; soft delete for sites, recorders, channels; per-table retention jobs; purge child to parent.
- **Where (components, DB, API, UI):** RLS helpers, worker prune and erasure jobs; all tenant tables, tenant_purges, replay_ledger; /company/closure; no UI
- **Acceptance tests:** TEN-06, T-SAAS-38, T-SCL-24
- **External dependencies and risk:** None; wrong retention or mass deletion (RK-22)

#### DB-B23.12: No unnecessary tables without a clear use case

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P0
- **Capability status:** PLANNED(P0)
- **Gap:** Original carried redundant stores for usage, health samples, exports and preferences.
- **Solution:** 13 tables removed (D-075) and 36 rejected designs mapped to replacements; each new table states why_new; dead-name check fails on rejected names in GAP_MATRIX and API catalogue.
- **Where (components, DB, API, UI):** DATABASE_SCHEMA rejected list, tests/repo; db rejected list; api catalogue; no UI
- **Acceptance tests:** T-SCL-52, GAP_MATRIX dead-name check
- **External dependencies and risk:** None; a later feature may need a table, added by its own migration

## Decisions referenced in this document

Full text from the decision log, which is authoritative.

- **D-001 Precedence** (P0): Order: owner brief B, lead rulings L1-L17, this log, area annexes, critic section 6, earlier designs, research, original plan. Where an annex, table, endpoint list or test text differs from this log, this log wins; use the alias list. *Why:* One source of truth for the merge. *Replaces:* All area decision lists as separate authorities.
- **D-013 Migration numbering** (P0): One linear chain 0001-0026 (see map). 0001-0013 are the M1-SIM chain. Support moves from 0014 to 0018/0019; exports and daily stats are 0015; push_subscriptions in 0023 (P9) and ai_quality_daily in 0024 (P10). If packages land in another order, renumber before commit, never after. *Why:* Nothing is committed yet; build order = core first. *Replaces:* Closes saas-C12, ops-C2; replaces critic 0001-0014 list.
- **D-014 Migration policy** (P1): Headers expand, contract or data with lint. Contract runs at least 1 release and 7 d later. No down-migration; roll back image N-1. Gate = upgrade from empty, alembic check, catalog meta-test. Definer functions only via create_definer_function(). *Why:* Rolling deploy; downgrade proves little. *Replaces:* Closes secops-C9; from secops-D18; replaces CI up/down.
- **D-017 Cross-area ownership** (P4-P8): ops.error_groups is created once in P8. Media node state, drain and AI runtime counters belong to MEDIA and AI. SAAS and admin screens only read them. *Why:* No duplicate services. *Replaces:* Closes saas-C13.
- **D-022 AccessScope** (P2): AccessScope{mode,site_ids,channel_ids}, resolved live per request, is a required argument of every repository with site_id or channel_id and of ticket issue and renew, SSE, notifications, exports and support. Out of scope = 404 or absent, also in totals. RLS stays tenant-only. *Why:* Array predicates are not leakproof in RLS; SEC EP1-EP9 tests enumerate. *Replaces:* Closes media-C13; from secops-D1, saas-D2; replaces SiteScope, CameraScope.
- **D-023 Scope size** (P5): A membership in cameras mode resolves to at most 500 cameras; more gives 422 scope_too_large. Use scope sites beyond that. *Why:* Bounded per-request set; simpler than 5,000. *Replaces:* secops cap 5,000; from saas-D2.
- **D-024 Access groups** (P5): Only camera_groups with is_access_group=true can grant scope, enforced by FK including the flag. Creating, editing or deleting their members needs user.manage and re-auth, is audited and calls MediaRevocation. SO and SM edit only normal groups. *Why:* group.manage must not widen video access. *Replaces:* Closes saas-C5, ops-C9; from saas-D3, ops-D8.
- **D-025 Camera groups** (P5): Groups are shared and may span sites; private groups and owner_membership_id are dropped. Members outside the caller's scope are hidden and editing returns 403 group_out_of_scope. *Why:* Simplest model that fits brief B 10. *Replaces:* A camera_groups.scope.
- **D-026 Outbox audience and SSE filter** (P1): jobs.outbox has audience (scope|member|tenant), membership_id (required iff member), site_id, channel_id, required_permission and correlation_id from 0004. member = that membership, or holders of the topic's named read_all permission. tenant = any active member, with a payload carrying no ids. scope = channel rule; NULL channel uses the site rule; NULL site needs scope all. Each topic declares its audience in contracts. *Why:* Prevents hints for other cameras of a site; recipients are expressible. *Replaces:* Closes ops-C7; from L3.
- **D-030 Custom roles** (P2 (scope rule), P8 (custom roles)): P8. Built from delegable permissions only, enforced by FK to (key, delegable). In cameras mode only camera-level permissions are allowed. A membership whose effective permissions hold any T-level key other than company.read and support_ticket.create must have scope_mode=all: 422 scope_incompatible at role save, invite and accept; session_resolve strips such keys otherwise. A catalog test applies the same rule to built-in roles. *Why:* Brief lists Roles as customer-managed. *Replaces:* from saas-D5, saas-D4; replaces fixed roles only.
- **D-035 Super-admin data view** (P2): app_platform sees only the column allowlist of SAAS annex 11 (adds companies, billing accounts, tickets to critic M2). Names of cameras, hosts, IPs, users, events, evidence stay hidden. expected_catalog.py must match exactly; canary test. *Why:* Super Admin must not see customer private data. *Replaces:* Closes saas-C8; from saas-D21; extends M2.
- **D-036 Home region** (P2, P4): tenants.home_region (FK catalog.regions) is chosen at registration from GET /regions, binds media, AI, evidence and backups, and is immutable in v1. Admin residency route (admin.tenant.residency, owner only) changes only residency_mode and subdivision. Moving region = export, new tenant, erase (P11b runbook). Enforced by composite FKs: stream_assignments(tenant_id,region) -> tenants(id,home_region) and (node_id,region) -> media_nodes(id,region). Service accounts carry an owner-set region (NOT NULL for media_agent and ai_worker); register bodies cannot set region; every claim joins tenant home_region = account region. *Why:* L10. *Replaces:* Closes secops-C8, secops-C14; from secops-D22; replaces media_region and 'after first site'.
- **D-037 Cells** (P2, P11b): A cell = DB, API, workers, media, AI, buckets and keys in one region. v1 has one cell; no cross-cell identity DB. Pairing parser accepts an optional cell prefix now; signed mapping file in P11b. Multi-region is not claimed. *Why:* Keeps data in region and avoids later protocol break. *Replaces:* from secops-D22, secops-D25.
- **D-038 Jurisdictions** (P2): contracts/jurisdictions.yaml (versioned file, not a table): allowed, review or blocked per country. Unreviewed = review; not researched = self-signup blocked. No compliance claim without counsel. *Why:* Reviewable in git; brief B 21. *Replaces:* from secops-D23.
- **D-046 Plan change** (P5): Preview (quote 15 min) then confirm. Upgrade now, downgrade at period end with a keep selection; excess is disabled, not deleted. Result pending_approval, scheduled or applied. Paths /subscription/changes(/preview). P5. app_api has SELECT only on subscription_changes. Writes go through definers billing.quote_change, confirm_change, cancel_change (EXECUTE app_api) and apply_change (EXECUTE app_worker, app_platform), which recompute quotes from plan_prices and accept only public, published, non-retired targets. Tenant kinds: upgrade, downgrade, interval, quantity, cancel, resume. *Why:* Brief B 2 and 17. *Replaces:* Closes saas-C3, frontend-C9; from saas-D11, frontend-D20; reverses M15 cut.
- **D-048 Billing source** (P5-P10): Own DB owns plans, subscriptions, invoices and usage. BillingProvider SPI with ManualBillingProvider and invoice ledger in P5-P8; real provider with hosted checkout P10. No card data ever. *Why:* L14; provider independence. *Replaces:* from saas-D13; replaces billing_customers, billing_events.
- **D-049 CSRF exemptions** (P8, P10): Two exemptions only: billing webhooks (P10, full: /api/v1/webhooks/billing/*, signature over raw body, unique event id inbox, re-fetch before applying) and /api/v1/client-reports (header-only, never reads the session, insert-only); asserted by test (T-SEC-04). *Why:* Duplicates and unordered delivery are normal. *Replaces:* Closes saas-C10; from saas-D14.
- **D-050 Invoices** (P7): draft, issued, paid, void, uncollectible; kind invoice or credit_note. Number assigned at issue from a locked gapless sequence per series and fiscal year, max 16 chars. Tax lines typed by admin; no tax-compliance claim. *Why:* Fits a CGST-shaped rule; adviser must confirm. *Replaces:* from saas-D15.
- **D-052 Billing contact mail** (P7): Mail to non-members is allowed only to a verified billing_email and only for billing documents. *Why:* Keeps M6 intent. *Replaces:* Closes saas-C7; from saas-D25; narrow exception to M6.
- **D-053 Metering** (P5): Every 5 min one transaction reads agent counters, advances usage_checkpoints and writes media.stream_stats_5m and daily usage_metrics (tenant, site, channel dims). No usage_events. billing_accounts replaces billing_customers; provider_events only P10. *Why:* Exactly once, few rows; stats table feeds usage (L6). *Replaces:* Closes saas-C4; from saas-D16; replaces usage.media_window.
- **D-056 Cost attribution** (P8, P11b): Direct cost by dated cost_rates in P8; shared pools and unallocated idle in P11b. Missing rate = 'no rate configured'. *Why:* Honest until real invoices exist. *Replaces:* from saas-D19.
- **D-057 Entitlement keys** (P2): catalog.features is the typed list (see entitlements). live.main_stream and live.view_main are removed. notify.<channel> and notify.<channel>.month replace notifications.* and notify.<ch>.monthly.max. storage.gb = evidence; recording.storage.gb = P10. *Why:* One key per concept. *Replaces:* Closes saas-C14.
- **D-059 Export and closure** (P8): /company/closure with typed ref and re-auth, immediate or at period end, 30 d cooling-off (min 7). Cancel returns to status_before_closing; a tenant may cancel only tenant-initiated closures. No purge hold; purge step 0 refuses while suspend_reason = legal_order. Purge (resumable) runs as app_eraser (D-222) and records {pre, deleted, post} per table; certificate only if deleted = pre and post = 0 everywhere. Tenant export = export_jobs kind tenant_data. Closure P8. *Why:* Brief B 2.17. *Replaces:* from saas-D23; reverses M15 cut of tenant close.
- **D-060 Replay ledger and restore gate** (P8): platform.replay_ledger (kinds erasure, device_revoke, user_disable, session_revoke_all, credential_reset, grant_revoke, service_account_revoke, consent_withdraw) is appended in the same transaction as the action and copied to object storage. Restore gate before readiness: replay all ledger objects newer than the backup; revoke all browser and admin sessions and open support grants; delete auth_tokens and admin_tokens; mark every service account rotate_required; add 1,000,000 to every stream epoch, edge desired_version and next_command_seq; append audit system.restored linking the restored head and backup id. *Why:* Backups would resurrect deleted data and revoked access. *Replaces:* from secops-D12; platform.erasure_ledger renamed.
- **D-061 Account recovery** (P8): Uniform 202, ticket, out-of-band check, two different admins, 72 h cooling with cancel link to all company admins, then an invitation; never a session. *Why:* Prevents takeover through support. *Replaces:* from saas-D24.
- **D-063 Support tickets** (P7): One app.support_tickets with messages, P7. Text plus references the customer explicitly shares (app.support_ticket_refs, 0018); opening a ref is P8 (0019) and needs the per-kind tenant permission; no file upload. Paths /support-tickets (tenant and admin); permissions support_ticket.*. *Why:* Covers need without an upload surface. *Replaces:* from saas-D22; replaces /support/tickets.
- **D-066 Export table** (P7): One app.export_jobs for events, report, audit, access_log, evidence_index, evidence_bundle, recording_range and tenant_data. states include partial. app.data_exports and report_runs are not created. Path /api/v1/exports; permission by kind. *Why:* L6. *Replaces:* Closes ops-C4, media-C11; from ops-D11; replaces data_exports, /events/export, /reports POST.
- **D-067 Export limits** (P7): 2 running per tenant, 5 per hour per member; rows <= 100k, 100 MB, 366 d; tenant_data 1 running and 1 full per 7 d with re-auth. Files: 72 h for csv/jsonl, 7 d for bundles, ranges and tenant data. Scope rechecked at run and download. *Why:* Three areas gave different limits. *Replaces:* ops 10/day, media 10/h, saas 15 min URL.
- **D-069 Consent records** (P2): One app.consent_records (0005): kind, site_id, document_id, version, sha256, accepted and withdrawn fields. Replaces legal_acceptances, tenants.terms_*, ai attestation json and grant ack columns, which reference consent_id. platform.legal_documents holds texts. consent_records has UNIQUE(tenant_id,id,kind) and UNIQUE(tenant_id,id,kind,site_id). Referencing tables carry a fixed consent_kind (CHECK) and FK on (tenant_id, consent_id, consent_kind[, site_id]). Services re-check withdrawn_at in the same transaction. POST /consents takes subject_key. *Why:* L6. *Replaces:* Closes saas-C15, secops-C12; from media-D21.
- **D-071 Status history** (P4): Only app.status_transitions (dimension, effective_at, event_id). effective_at is the time of last evidence. No stream_state_history. *Why:* L6. *Replaces:* Closes ops-C11.
- **D-072 Schedules table** (P5): app.time_schedules with ScheduleV1; API path /schedules. jobs.schedules stays the internal cron table. One evaluator in contracts with a TypeScript port; used for forwarding, AI, rules, quiet hours and P10 recording. *Why:* L6; avoids name clash. *Replaces:* Closes ops-C12; from ops-D5; replaces schedule inside AI config only.
- **D-074 Legal hold** (P6): legal_hold columns, indexes, evidence.hold permission and hold endpoints are dropped everywhere. Footage is preserved by Save clip or export. *Why:* L6; brief B does not require hold. *Replaces:* Closes media-C12, ops-C10; from media-D16.
- **D-075 Removed tables** (P1): Not created: health_samples, usage_events, billing_customers, billing_events, report_runs, data_exports, legal_acceptances, notification_channels, user_preferences, live_layouts, worker_heartbeats, stream_state_history, ai_tasks. *Why:* L6; no table without a use case. *Replaces:* from ops-D13, frontend-D11, secops-D21.
- **D-076 Component heartbeats** (P1): ops.component_heartbeats is the single process-health source. AI worker lease state lives on platform.ai_workers. Stale = unknown, never green. *Why:* One health source. *Replaces:* from secops-D21; replaces jobs.worker_heartbeats.
- **D-079 MFA** (P2, P8): Admin TOTP in P2. Tenant-user TOTP with recovery codes and require_mfa policy in P8. WebAuthn P10. *Why:* Video access is sensitive; brief B 19. *Replaces:* from secops-D5.
- **D-085 Keyring** (P1): AIV_KEYS_DIR/<purpose>/<kid> with keyring.json states pending, active, retiring; reload <= 30 s; JWKS derived; ciphertext carries kid. *Why:* Rotation without downtime or key table. *Replaces:* from secops-D4; replaces single *_KEY_FILE settings.
- **D-088 Audit retention** (P8): Security and audit logs 400 d. Display labels live in audit.actor_labels outside the hash; the chain hashes actor_id, action, target, ip, ua and details. Erasure deletes label rows (pseudonymisation). audit.expire_closed_chain deletes a chain after retention and keeps its head hash in the platform chain. Counsel confirms ip/ua retention. *Why:* Hash chains cannot be edited; log-law minimums. *Replaces:* Closes saas-C11, secops-C10; from secops-D26.
- **D-089 Audit anchors** (P11a): audit.anchors with Object Lock restored at P11a only. P0-P10 keep chain plus verifier job. *Why:* Off-DB proof needs real Object Lock. *Replaces:* Closes secops-C5; from secops-D7; moves critic cut to P11a.
- **D-095 Backup role** (P9): Where BYPASSRLS is unavailable, add backup_read SELECT policies TO app_backup and dump with --enable-row-security; the meta-test allowlists exactly those policies. *Why:* Managed master roles may lack BYPASSRLS. *Replaces:* Closes secops-C4; from secops-D10.
- **D-125 Compatibility registry** (P5): Keep five tested_status values plus validation_level and append-only recorder_test_runs. supported needs a passing L2 run on the same firmware (trigger); a newer failed run downgrades. Other firmware shows 'untested firmware'. *Why:* No unsupported claims. *Replaces:* Closes edge-C6; from edge-D17.
- **D-126 Unsupported model reports** (P5): edge_diagnostics kind=compat, downloadable or attached to a support ticket on explicit click; no host, user or secret; serial hashed. No new table. *Why:* Reuse existing entities. *Replaces:* from edge-D18.
- **D-147 Media stats table** (P5): media.stream_stats_5m (class T, 14 d) is the only media statistics table; it holds quality and bytes and feeds usage. health_samples and usage_events stay cut. *Why:* L6. *Replaces:* Closes media-C2; from media-D8; replaces app.stream_stats_5m.
- **D-154 Retention** (P7): min(configured, plan cap, country cap). User shortening takes effect after 24 h with preview; plan clamp after 7 d notice. Country caps ship empty. event_days >= max(snapshot, clip). Defaults computed, not inserted. *Why:* Safe deletion; no unreviewed legal numbers. *Replaces:* from media-D20.
- **D-156 Continuous recording** (P10): Design and integration points now, build P10, off by default per camera. No stub routes, meters or controls before P10; Recording tab shows Planned. Permissions and entitlement keys reserved in contracts only. *Why:* Brief B 9.C without fake controls. *Replaces:* Closes media-C3, media-C10; from media-D25.
- **D-158 Segment storage and index** (P10): Files byte-identical, one row per file UNIQUE(stream,run,seq); VOD playlist uses EXT-X-MAP and byte ranges with discontinuity per file; tfdt rebase is the fallback. *Why:* Hash equals recorder output; idempotent. *Replaces:* from media-D11, media-D12.
- **D-159 Recorded playback** (P10): viewer_sessions.mode=playback; relative playlist URIs; each segment rechecks session, scope and window, then 302 to a 60 s URL. Window <= 2 h. Object search DEFERRED. *Why:* Revocable; no duplicate table. *Replaces:* from media-D13, media-D14.
- **D-166 Evidence-gated modules** (P6): available needs a released version; released needs an accuracy row, a latency row and a worker evaluator of that name, by CHECK and contract test. Planned and unavailable cards have no controls; API 409 module_not_available. Release evidence for G6-core comes from WP 6.5b: `aiv ai release` calls the same service as POST /admin/v1/ai-module-versions/{module_version_id}/release; the admin UI follows in 6.9. *Why:* Fake modules impossible. *Replaces:* from ai-D2.
- **D-167 AI rules** (P6): app.ai_rules exists. events.rule_id references ai_rules.id; events.ai_configuration_id stays as a second column. Zones and lines belong to the camera; a rule points to a zone. *Why:* L2; brief needs several rules per camera. *Replaces:* Closes ai-C1, ops-C1; from ai-D3; replaces M11 rule_id mapping.
- **D-170 Four-level settings** (P6): Effective value: module default, tenant, site (ai_module_defaults), camera (NULL column = inherit), then rule params. API returns value with source and can delete an override. *Why:* Operable at hundreds of cameras. *Replaces:* from ops-D7.
- **D-182 Model rollout** (P6, P10): platform.ai_rollouts: draft, shadow, canary, full, superseded, rolled_back, resolved in ai_claim. P6 has one seeded full rollout row plus rollback-to-previous-model; shadow and canary DEFERRED(P10) until >= 20 real cameras. *Why:* Brief B 13. *Replaces:* from ai-D13.
- **D-185 Module activation** (P6): Activate and deactivate need ai.manage and scope all. Attestation is a consent_records row of kind ai_use referenced by tenant_ai_modules.consent_id. *Why:* Activation is tenant-wide; L6. *Replaces:* Closes ai-C12; replaces attestation jsonb.
- **D-186 Events from old config** (P6): Accepted if the config revision exists and triggered_at <= superseded_at + 30 s, else 422. Lease-token rule: event accepted if token.fence = current fence and now < token exp (24 h); if the fence advanced, triggered_at <= lx + 5 s. Event detail draws zones of that revision. *Why:* In-flight events must not be lost or misdrawn. *Replaces:* Closes ai-C6; extends H2.
- **D-188 Benchmarks** (P6-P9): Every registry benchmark cell stays 'not measured yet' until an ai_evaluations row exists. GPU values are HARDWARE/CLOUD-DEPENDENT. N < 20 is labelled INDICATIVE; no accuracy wording in UI before P9. *Why:* No GPU here; no unsupported claims. *Replaces:* Closes ai-C9.
- **D-189 Canary quality data** (P10): DEFERRED(P10). Per-tenant worker job writes counts-only platform.ai_quality_daily (P10 migration 0024, not 0021). Platform sees no event rows or images. *Why:* Keeps app_platform allowlist. *Replaces:* Closes ai-C10.
- **D-196 Location and search** (P5): location_label and floor_label text with facets, no location table. Search is bounded LIKE with leakproof predicates; no pg_trgm under RLS. Gate: 10k-camera tenant p95 <= 150 ms. *Why:* textlike is not leakproof. *Replaces:* from ops-D3, ops-D4.
- **D-201 Notification providers** (P7): platform.notification_providers with secret_ref names only; secrets only from env or secret files; DB and admin API never accept a secret. Tenant choices live in notification_settings. notification_channels is not created. *Why:* Credentials outside source and DB (L7). *Replaces:* Closes ops-C6; from ops-D13.
- **D-207 Escalation and cooldown** (P7): Escalation row is its own queue with steps snapshotted at start; ack, resolve or false-positive stops it in the same transaction. Cooldown keyed (rule, camera, event_type). Recipients intersect scope and event.read at fan-out and at delivery. *Why:* Crash and race safe. *Replaces:* from ops-D18, ops-D12.
- **D-214 UI preferences and language** (P1): Theme, density, time display and last layout in localStorage; locale on identity.users. Locale not in URL. Ship en plus pseudo locales; translations later. Charts (Recharts) only in billing and reports, lazy. *Why:* No preference tables. *Replaces:* from frontend-D11, frontend-D12, frontend-D22.
- **D-221 Definer access matrix** (P1): backend/tests/isolation/expected_catalog.py DEFINER_ACCESS {function: [(table, command, columns)]} is the only source. create_definer_function() generates policies definer_<cmd> TO app_definer (narrowest command, USING true) and column grants; the meta-test compares exactly. No BYPASSRLS, no FOR ALL definer policy. Each function version is listed (invite_accept v1 0006, v2 0008, v3 0020; session_resolve v1 0005, v2 0008, v3 0020). ISO-16 runs every definer against 2 seeded tenants. *Why:* NOBYPASSRLS definers would otherwise read 0 rows. *Replaces:* Closes SEC-R01; definer allowlist without policies.
- **D-222 Eraser principal** (P1 helper, P7 expiry, P8 purge): Erasure (evidence expiry, customer evidence delete, tenant purge) runs only in `worker --queue erasure` with DB role app_eraser (LOGIN, NOBYPASSRLS; AIV_DB_ERASER_DSN) and S3 eraser key (AIV_S3_ERASER_KEY_FILE: DeleteObject, DeleteObjectVersion, ListBucketVersions, AbortMultipartUpload on t/* in every bucket incl. replicas). Every tenant_id table gets erase_select and erase_delete TO app_eraser (tenant predicate) and grants; class P/D via listed definers. The runtime S3 key has no delete. expected_catalog.py classifies every table delete|anonymise|retain; unlisted = CI failure. *Why:* A definer purge could certify an erasure that did not happen; the runtime key cannot delete versions. *Replaces:* Closes SEC-R02, SEC-R03; replaces purge allowlist and runtime canary.
- **D-223 Registration** (P2): POST /auth/register takes no password or display name. Password and display name are set at /register/complete after mailbox proof. Completion consumes all other open requests for that e-mail. Existing users get an account-exists mail behind a uniform 202. home_region, subdivision and accepted_documents[{id,sha256}] are captured at register; a cross_border consent is written at completion when the region country differs from the tenant country. *Why:* Prevents account pre-hijacking; captures residency at signup. *Replaces:* Closes SEC-R06, CF-10; password at register.
- **D-224 Platform admin activation** (P2): Platform admins activate only through platform.admin_tokens (activate, totp_reset, password_reset; 24 h; single use). No admin sets another admin's password. TOTP enrolment needs stage=enroll from such a token. reset_totp revokes sessions and grants in use, notifies all owners, and needs a second owner when >= 2 active owners exist. First owner via `aiv admin bootstrap` (one-time link on console). *Why:* No password-only enrolment path. *Replaces:* Closes SEC-R07; login next:enroll.
- **D-226 Secret responses and idempotency** (P2): Operations marked x-secret-response (pairing code, service-account secret, TOTP secret, recovery codes, activation links) store only status and resource_id in the idempotency store; a replay returns 409 already_used with the id. Tenant store PK(tenant_id,principal_id,operation_id,key); platform.idempotency_keys PK(admin_user_id,operation_id,key). *Why:* The idempotency store must not keep one-time secrets. *Replaces:* Closes SEC-R21.
- **D-229 Edge replacement** (P8): P8 only. Code creation and confirm with replaces_edge_id need edge.pair + edge.revoke + recorder.manage, [R] and the typed old edge name. Recorders move as pending_verification; the old device is revoked (signed notice) only after the new edge verifies credentials on >= 1 recorder; company admins notified. Before P8: revoke, new pairing, reassign. *Why:* Replacement must not bypass revoke, recorder.manage and step-up. *Replaces:* Closes SEC-R09; replaces_edge_id in the P5 API.
