# Tenant isolation design

> **Status: DESIGN.** Generated on 2026-11-26 from the reviewed blueprint v2. Nothing described here is implemented or tested yet; every capability is PLANNED, SIMULATED-ONLY, HARDWARE-DEPENDENT, PROVIDER-DEPENDENT, CLOUD-DEPENDENT, DEFERRED or UNAVAILABLE until its named test passes.
> Phase(s): P1 (base), P2 (route matrix), every phase. Where this document and [DECISIONS_LOG.md](DECISIONS_LOG.md) differ, the decision log wins (D-001).

## 1. Layers

Isolation is enforced in the database and again in the application. The database layer is RLS ENABLE + FORCE on every tenant table, composite `(tenant_id, id)` keys and region-binding composite FKs (D-034, D-036). The application layer is AccessScope for site and camera scope (D-023, D-024), the outbox audience rules for realtime hints (D-026), MediaRevocation for open video and AI reads (D-028), and the route matrix tests (T-SEC-05, T-SEC-06). Media and evidence isolation rely on node-bound tickets and per-object signed access (D-150, D-220).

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

## RLS class and erasure class per table

| Table | RLS / erasure | Migration | Phase |
|---|---|---|---|
| `app.ai_camera_leases` | T+D +E | 0011; 0026 | P6 core; worker_session column P11b (0026) |
| `app.ai_camera_runtime` | T +E | 0011 | P6 core |
| `app.ai_config_revisions` | T (INSERT, SELECT; UPDATE superseded_at only)+D(SELECT, named columns) +E | 0011 | P6 core |
| `app.ai_configurations` | T+D(SELECT, named columns) +E | 0011 | P6 core |
| `app.ai_module_defaults` | T+D(SELECT, named columns) +E | 0011 | P6 core |
| `app.ai_rules` | T+D(SELECT, named columns) +E | 0011 | P6 core |
| `app.ai_zones` | T+D(SELECT, named columns) +E | 0011 | P6 core |
| `app.camera_channels` | T+D(SELECT, named columns) +E | 0008; 0024 | P3 core |
| `app.camera_daily_stats` | TR +E | 0015 | P7 completion |
| `app.camera_group_members` | T+D(SELECT, named columns) +E | 0008 | P3 core schema; UI P5 |
| `app.camera_groups` | T +E | 0008 | P3 core schema; UI P5 |
| `app.companies` | T + TP column list, +D(INSERT) +E | 0005 | P2 core |
| `app.consent_records` | T (api INSERT, UPDATE withdrawn_*) +D(INSERT) +E | 0005 | P2 core; event_evidence API P6 |
| `app.contact_points` | T +E | 0025 | P10 |
| `app.edge_commands` | T+D +E | 0007; 0014; 0022 | P3 core |
| `app.edge_device_keys` | T+D +E | 0007; 0022 | P3 core; rotation P8 |
| `app.edge_devices` | TP(column list)+D +E | 0007; 0022 | P3 core; update and retire P8 |
| `app.edge_diagnostics` | T+D(SELECT, platform.support_open_ref 0019) +E | 0007; 0022 | P3 core; coded reports P8 |
| `app.edge_log_bundles` | T+D(SELECT, platform.support_open_ref 0019) +E | 0007 | P3 core |
| `app.edge_pairing_tokens` | T+D +E | 0007; 0022 | P3 core; replacement P8 |
| `app.edge_sessions` | TP(no remote_ip)+D +E | 0007 | P3 core |
| `app.edge_state` | T +E | 0007 | P3 core |
| `app.event_actions` | T (api SELECT, INSERT; worker DELETE by retention) +E | 0012 | P6 core |
| `app.event_evidence` | T +E | 0012 | P6 core |
| `app.events` | T+D(SELECT, platform.support_open_ref 0019) +E | 0012; 0026 | P6 core |
| `app.export_jobs` | T+D +E | 0015; 0024 | P7 completion; tenant_data P8 |
| `app.idempotency_keys` | T +E | 0005 | P2 core |
| `app.notification_attempts` | TR (worker INSERT) +E | 0016 | P7 completion |
| `app.notification_cooldowns` | T +E | 0016 | P7 completion |
| `app.notification_deliveries` | T+D (incl. SELECT for platform.notify_provider_counts 0016) +E | 0016; 0025 | P7 completion |
| `app.notification_escalations` | T+D +E | 0016 | P7 completion |
| `app.notification_preferences` | T +E | 0016 | P7 completion |
| `app.notification_rule_recipients` | T +E | 0016 | P7 completion |
| `app.notification_rule_steps` | T +E | 0016 | P7 completion |
| `app.notification_rule_targets` | T +E | 0016 | P7 completion |
| `app.notification_rules` | T +E | 0016 | P7 completion |
| `app.notification_settings` | T +E | 0016 | P7 completion |
| `app.notifications` | T +E | 0013 | P7 core |
| `app.push_subscriptions` | T +E | 0023 | P9 PROVIDER-DEPENDENT (no push table in P0-P8) |
| `app.recorder_credentials` | T +E | 0008; 0014 candidate | P3 core; rotation P5 |
| `app.recorders` | TP(make, model, firmware, state only)+D +E | 0008; 0014; 0023 | P3 core; relocation P5; local facts P9 |
| `app.recording_configs` | T +E | 0024 | P10 |
| `app.recording_days` | TR +E | 0024 | P10 |
| `app.recording_segments` | TR +E | 0024 | P10 |
| `app.retention_policies` | T +E | 0010; 0015; 0016; 0024 | P6 core schema; code P7 |
| `app.site_privacy_profiles` | T +E | 0020 | P8 completion |
| `app.sites` | TP(id,tenant_id,name,status)+D +E | 0005 | P2 core |
| `app.snapshots` | T+D +E | 0010 | P6 core |
| `app.status_transitions` | T +E | 0009; 0012 FK | P4 core |
| `app.stream_assignments` | T+D +E | 0009 | P4 core; rec_mode used P7 |
| `app.stream_runtime` | TR+D +E | 0009 | P4 core |
| `app.stream_sessions` | TR+D +E | 0009 | P4 core |
| `app.streams` | T+D(SELECT, named columns) +E | 0008 | P3 core |
| `app.support_grant_cameras` | TS+D +E | 0019 | P8 completion |
| `app.support_grants` | TS+D (platform INSERT status=requested via definer; UPDATE withdrawn on own request and revoke columns) +E | 0019; 0024 | P8 completion |
| `app.support_ticket_messages` | TS (api SELECT adds visibility=public; platform SELECT, INSERT) +E | 0018 | P7 completion |
| `app.support_ticket_refs` | TS (platform SELECT id, ticket_id, kind, shared_at only)+D(SELECT, platform.support_open_ref 0019) +E | 0018 | P7 completion; open action P8 (0019) |
| `app.support_tickets` | TS (creator or support_ticket.read_all in app; platform SELECT + named UPDATE) +E | 0018 | P7 completion |
| `app.tenant_ai_modules` | T+D(SELECT, named columns) +E | 0011 | P6 core |
| `app.time_schedules` | T+D(SELECT, named columns) +E | 0008 | P3 core schema; UI P5 |
| `app.video_clips` | T+D +E | 0010 | P6 core schema; code P7 |
| `app.viewer_sessions` | T+D +E | 0009; 0019 FK | P4 core; playback use P10 |
| `audit.actor_labels` | T+D +E (delete = pseudonymisation) | 0004 | P1 core |
| `audit.anchors` | D; erasure retain (Object Lock 400 d) | 0026 | P11a |
| `audit.audit_logs` | TR+D (write only by audit.append*; audit.expire_closed_chain 0021) +E(retain until 400 d) | 0004 | P1 core |
| `audit.chain_heads` | D; erasure retain until 400 d (audit.expire_closed_chain) | 0004 | P1 core |
| `billing.billing_accounts` | T + TP (billing, owner in app) +D(SELECT, named columns; UPDATE billing_email_verified_at via billing.verify_billing_email 0017) +E(retain; company_id SET NULL) | 0014 | P5 completion |
| `billing.entitlement_overrides` | TP, api SELECT +E | 0006 | P2 core |
| `billing.invoice_lines` | TR + TP +D +E(retain) | 0017 | P7 completion |
| `billing.invoice_sequences` | D | 0017 | P7 completion |
| `billing.invoices` | TR (api SELECT only non-draft) + TP +D +E(retain) | 0017 | P7 completion |
| `billing.payments` | TR + TP +D +E(retain) | 0017 | P7 completion |
| `billing.provider_events` | D | 0025 | P10 |
| `billing.subscription_changes` | TR (api SELECT only) + TP +D (writes only via billing.quote_change, confirm_change, cancel_change [EXECUTE app_api] and apply_change [EXECUTE app_worker, app_platform]) +E | 0014 | P5 completion |
| `billing.subscription_items` | TR + TP +D +E(retain) | 0014 | P5 completion |
| `billing.subscriptions` | TR + TP +D (write only by billing.transition / apply_change) +E(retain) | 0006 | P2 core |
| `billing.usage_alerts` | T + TP +E | 0014 | P5 completion |
| `billing.usage_checkpoints` | T (worker only) +E | 0014 | P5 completion |
| `billing.usage_counters` | T + TP +D(INSERT) +E | 0006 | P2 core |
| `billing.usage_metrics` | TP (worker write) +E | 0014 | P5 completion |
| `catalog.ai_evaluations` | G (no customer data) | 0011 | P6 core |
| `catalog.ai_model_versions` | G | 0011 | P6 core |
| `catalog.ai_models` | G | 0011 | P6 core |
| `catalog.ai_module_versions` | G | 0011 | P6 core |
| `catalog.ai_modules` | G (platform write) | 0011 | P6 core |
| `catalog.edge_releases` | G (platform write) | 0022 | P8 completion |
| `catalog.features` | G | 0002 | P1 core |
| `catalog.permissions` | G | 0002 | P1 core |
| `catalog.plan_entitlements` | G | 0002 | P1 core |
| `catalog.plan_prices` | G (platform write while draft) | 0014 | P5 completion |
| `catalog.plan_versions` | G (platform write while draft) | 0002 | P1 core |
| `catalog.plans` | G (platform write) | 0002 | P1 core |
| `catalog.recorder_compatibility` | G; repository returns review_status=published to tenants | 0008; 0014; 0023 | P3 core; evidence rules P5; playback facts P9 |
| `catalog.recorder_test_runs` | G; grants to app_platform only | 0014 | P5 completion |
| `catalog.regions` | G (platform write) | 0002 | P1 core |
| `catalog.retention_caps` | G (platform write) | 0015 | P7 completion |
| `catalog.role_permissions` | G | 0002 | P1 core |
| `catalog.roles` | G | 0002 | P1 core |
| `identity.auth_tokens` | D; erasure delete via purge_step | 0003; 0017; 0020; 0021 | P1 core; billing_email_verify P7; email_change and recovery_cancel P8 |
| `identity.custom_role_permissions` | T+D(SELECT) +E | 0020 | P8 completion |
| `identity.custom_roles` | T+D(SELECT) +E | 0020 | P8 completion |
| `identity.invitations` | T+D +E | 0003; 0020 | P1 core |
| `identity.membership_camera_groups` | T+D(SELECT, INSERT, DELETE) +E | 0008 | P3 core schema; UI P5 |
| `identity.membership_cameras` | T+D(SELECT, INSERT, DELETE) +E | 0008 | P3 core schema; UI P5 |
| `identity.membership_sites` | T+D(SELECT, INSERT, DELETE) +E | 0005 | P2 core |
| `identity.memberships` | T+D +E | 0003; 0020 | P1 core |
| `identity.registration_requests` | D | 0003 | P1 core |
| `identity.sessions` | D; erasure delete via purge_step (step 1: active_tenant_id = tenant) | 0003 | P1 core |
| `identity.user_credentials` | D; erasure delete via purge_step (user without other membership) | 0003 | P1 core |
| `identity.user_recovery_codes` | D; erasure delete via purge_step (user without other membership) | 0020 | P8 completion |
| `identity.user_totp` | D; erasure delete via purge_step (user without other membership) | 0020 | P8 completion |
| `identity.users` | U (self, or member of the current tenant with m.status IN ('active','disabled'); app_api has no grant on last_login_at)+D; erasure anonymise via purge_step (no other membership) | 0003 | P1 core |
| `jobs.jobs` | D (incl. jobs.admin_list/admin_retry/admin_discard 0004, EXECUTE app_platform, no payload column); erasure delete via purge_step | 0004 | P1 core |
| `jobs.outbox` | T+D +E | 0004 | P1 core |
| `jobs.schedules` | D | 0004 | P1 core |
| `media.media_nodes` | G (worker column UPDATE; platform UPDATE state and budgets) | 0009 | P4 core; drain P8 |
| `media.revocations` | D; erasure delete via purge_step | 0009 | P4 core |
| `media.stream_stats_5m` | T (api SELECT grant, worker DML) +E | 0014 | P5 completion |
| `ops.backup_runs` | P+D | 0021 | P8 completion |
| `ops.component_heartbeats` | D (ops.heartbeat write, ops.system_health read) | 0004 | P1 core |
| `ops.error_groups` | D write by ops.error_hit; SELECT app_platform | 0021 | P8 completion |
| `ops.provider_callbacks` | D | 0025 | P10 |
| `ops.rate_limits` | D | 0004 | P1 core |
| `ops.replay_jti` | D | 0004 | P1 core |
| `platform.account_recoveries` | P+D (insert by authn.recovery_request); erasure anonymise via purge_step (claimed_email_norm, new_email_norm, ip set NULL) | 0021 | P8 completion |
| `platform.admin_credentials` | P | 0003 | P1 core |
| `platform.admin_recovery_codes` | P | 0003 | P1 core |
| `platform.admin_sessions` | P | 0003 | P1 core |
| `platform.admin_tokens` | P | 0003 | P1 core (schema); activation P2 core (WP 2.2) |
| `platform.admin_users` | P | 0003 | P1 core |
| `platform.ai_quality_daily` | P+D (counts only); erasure delete via purge_step | 0024 | P10 (DEFERRED with shadow/canary) |
| `platform.ai_rollouts` | P+D (read by jobs.ai_claim) | 0011 | P6 core (1 seeded full row + rollback-to-previous); shadow/canary DEFERRED(P10) |
| `platform.ai_workers` | P+D | 0011; 0026 lease cols | P6 core |
| `platform.cost_allocations` | P+D(DELETE, purge_step); erasure delete | 0026 | P11b |
| `platform.cost_rates` | P | 0021 | P8 completion |
| `platform.idempotency_keys` | P | 0003 | P1 core (schema); used P2 core (WP 2.2) |
| `platform.legal_documents` | G (platform write) | 0003 | P1 core (texts are drafts) |
| `platform.notification_providers` | P; worker SELECT + UPDATE(config_status,circuit_*,last_probe_*) | 0016 | P7 completion |
| `platform.replay_ledger` | P+D (appended by definers in the action transaction; copied to object storage); erasure retain | 0021 | P8 completion |
| `platform.security_incidents` | P; erasure retain (no tenant_id column; affected_tenant_ids kept 5 y, counsel) | 0026 | P11a |
| `platform.service_accounts` | P+D; region and az written only by app_platform (register bodies cannot set them) | 0003; 0009 FK; 0020 | P1 core; rotation P8 |
| `platform.settings` | P; named non-secret keys through definer | 0003 | P1 core |
| `platform.tenant_purges` | P+D; erasure retain (permanent) | 0021 | P8 completion |
| `platform.tenants` | special on id: api SELECT + UPDATE(name,timezone,policy) own row; worker SELECT; platform ALL; +D; erasure retain (tombstone) | 0003 | P1 core |

## Isolation acceptance rows (18)

Any red ISO row blocks every commit.

| Id | Title | Phase | Level | Here (stand-in) | Best status here | Pass criterion | Evidence artefact | Covers |
|---|---|---|---|---|---|---|---|---|
| ISO-01 | Database isolation, roles and migrations | P1 core, every migration | L1 db | yes. No stand-in | PASS-LOCAL | expected_catalog exact (relations, policies, grants, definer functions, app_platform columns); definer_<cmd> policies and column grants equal DEFINER_ACCESS, no BYPASSRLS or FOR ALL definer policy; erase_select/erase_delete TO app_eraser on every tenant_id table and every table classified delete\|anonymise\|retain; server_version_num >=180007; FORCE RLS; no context = 0 rows; pool reuse and pool_size=1 leak nothing; runtime roles no superuser, no DDL; upgrade from empty + alembic check; lint rejects drop/rename/rewrite in expand; N-1 tests on schema N; DATABASE_SCHEMA without drift | db suite report | T-SAAS-01, T-SEC-10, T-SEC-38, T-SCL-52, delivery 7.3 db tests; B19, B23 |
| ISO-02 | API /api/v1 cross-tenant matrix (all modules) | P2 core, extended each phase | L1 isolation | yes. No stand-in | PASS-LOCAL | Every operation x 5 principals (anon, tenant A, A site-scoped, A camera-scoped, device A): anon 401, role 403, B ids 404, body refs 422, tenant_id in body rejected, no B UUID or canary in any response, B checksums unchanged; unknown operation or parameter fails the run; includes AI, media, evidence, billing, support routes | route coverage table | T-SAAS-02, T-SEC-05, T-AI-08, T-MEDIA-48; B1.5, B19.16, B24 |
| ISO-03 | API /admin/v1 separation | P2 core | L1 isolation | yes. No stand-in | PASS-LOCAL | Admin URL on customer host 404, 0 admin chunks in web build, customer cookie on admin API 401 and reverse; admin session in stage enroll (only from a single-use activate or totp_reset token) reaches only TOTP enroll/confirm, stage mfa only verify and logout; login never answers enroll; each platform role 403 outside its keys; tenant canaries absent from responses | isolation report | T-FE-27, T-SEC-54; B3, B25 |
| ISO-04 | API /edge/v1 and WebSocket | P3 core | L1 isolation | yes. Stand-in: two connector processes | PASS-LOCAL | Device A with B recorder, channel, command, pairing or log ids is refused identically; tenant and site derived from the device only; foreign stream in reported or ticket_request refused; stale epoch 4409; other-site member 404 on edge views; admin fleet view has no host, channel or credential field | WS transcript, report | T-EDGE-63, test_edge_cannot_claim_tenant, test_body_tenant_id_ignored; B5, B19 |
| ISO-05 | API /internal/v1 service boundary | P1 bind core; P4 agent core; P6 AI core | L1 isolation | yes. No stand-in | PASS-LOCAL | Not routed by Caddy, loopback bind; wrong Service credential 401; node A cannot sync, claim clips or take slots of node B; worker A lease cannot renew, post events, slots or frames for B; lease token needs typ lease+jwt, aud internal, purpose = route and sub = authenticated account; stale fence 409; tenant only from lease token or assignment, never body | isolation report | test_internal_not_routed, test_ai_lease_cross_tenant, T-MEDIA-48 (agent part), T-SEC-56 (lease part), critic H2/H12; B13, B19 |
| ISO-06 | Role x scope x route matrix (tenant, site, camera) | P2 core; cameras mode P5 | L1 isolation | yes. No stand-in | PASS-LOCAL | 4 roles x 3 scope modes x every route: out-of-scope id 404 or absent incl. counts, CSV, search, summaries, SSE; cameras mode hides sites, edges, recorders, AI config, reports and gives null totals; site_manager cameras mode rejected; >500 cameras 422 scope_too_large; v1 resolver returns nothing for cameras mode before 0008; schedule or rule write with any reference out of scope 403 schedule_out_of_scope/rule_out_of_scope, site_id NULL or multi-site targets need scope all; T-level keys other than company.read and support_ticket.create need scope all (422 scope_incompatible) | matrix report | T-SCL-26, T-SEC-06, T-SAAS-10; B3.12, B19.4-5 |
| ISO-07 | Access groups and role escalation | P5; custom roles P8 | L1 isolation | yes. No stand-in | PASS-LOCAL | Non-admin edit of an access group 403; access-group create, member change and delete need user.manage and re-auth; normal group edit never changes scope; hidden members and counts not shown; admin removal kicks the open viewer <=5 s (MediaRevocation) and is audited; custom role with non-delegable permission rejected by FK; last_admin protected | isolation report | T-SAAS-11, T-EVT-07, T-EVT-08; B3, B10, B19 |
| ISO-08 | SSE, inbox, mail and escalation scope | P2 SSE core; P7 | L1 isolation | yes. Stand-in: file mail sink | PASS-LOCAL | Camera-scoped member gets no hint, inbox row, mail or delivery for another camera of the site or another tenant; a cameras-mode member receives its own member-audience hint; a scope-all member gets no other member's hint; tenant-audience payloads carry no ids; NULL channel follows site rule; scope removed before send = suppressed(scope_lost), no mail file; foreign Last-Event-ID yields resync only | isolation report | T-EVT-31, T-SEC-09, test_sse_cross_tenant, test_notification_cross_tenant; B15, B19 |
| ISO-09 | Access loss ends open video | P4 core (WHEP; HLS G4-full); AI triggers P6; later triggers P5, P8 | L1 media | yes. No stand-in | PASS-LOCAL | One test per MediaRevocation trigger (logout, session revoke, role, scope, site, group, camera disable/remove, schedule stop, device revoke, tenant block, grant revoke/expiry; AI lease lost or released, ai_enabled off, allow_ai off, ai_use withdrawn, module deactivated, worker disabled): that viewer's WHEP (HLS from G4-full) or ai read ends <=5 s with a synced agent, others continue; response media_ack pending then confirmed; API 401 at once, SSE closed <=20 s; agent partitioned during revoke: media_ack pending, UI not-confirmed after 60 s, every session kicked once the agent is stale > 900 s; with kick disabled renew is 404 and playback ends at ticket expiry | kick timings | T-SEC-03, T-SEC-07, T-SEC-08, critic H4; B19 |
| ISO-10 | Media surface inventory is closed | P4 core | L1 media | yes. No stand-in | PASS-LOCAL | MEDIA_SURFACES equals enabled listeners plus agent routes; SRT, RTMP, WHIP ingest, playback /list and /get, control API, metrics unreachable from public binds; RTSP-over-HTTP and over-WS without ticket or with wrong-tenant ticket 401 and no path; hook protocol value recorded | listener diff, hook capture | T-SEC-26, T-EDGE-57; B8, B19 |
| ISO-11 | Publish and private-read ticket matrix | P4 core to P8 | L1 media | yes. No stand-in | PASS-LOCAL | At least 40 deny cases: forged, alg none, wrong typ or aud, expired, wrong act, path tricks, other path or tenant, wrong node, old epoch, denylisted, agent stale (new view/ai >120 s, new publish >900 s, existing sessions kicked >900 s), unsynced; RTSPS publish, private RTSP AI read, support read; bytes to A = 0; malformed hook body never opens access; hook failure bucket per (ip,path) counts only malformed, unknown-kid or bad-signature tokens; 32 streams behind one IP recover <=30 s and a revoked stream retrying does not affect the others or a viewer | case table | T-MEDIA-14, T-SEC-27, T-MEDIA-50, test_media_publish_read_cross_tenant; B8, B19 |
| ISO-12 | WHEP and HLS viewer tickets, replay and IP pin | P4 core (HLS G4-full) | L1 media | yes. Stand-in: second loopback address as second IP | PASS-LOCAL | WHEP POST/PATCH/DELETE, guessed session URL, HLS playlist/segment/part with B locator, swapped ticket or foreign origin refused, bytes 0; second IP on one vs 403, pin never resets on renew, API IP may differ; third session refused; IP change opens a new audited viewer session | case table, audit rows | T-SEC-13, T-SEC-27 (viewer surfaces); B8, B19 |
| ISO-13 | Evidence URLs, thumbs and downloads | P6 core; P7 | L1 isolation | yes. Stand-in: fs store and moto | PASS-LOCAL; managed S3 AWAITING-CLOUD | fs token fails for other session, other tenant, after scope removal, after 5 min, tampered; moto presigned GET dead at 300 s; Viewer has no access call; each open mints a new URL; nosniff and CSP sandbox; view, download, delete audited; expired and partial states rendered | isolation report, audit rows | T-SEC-19, T-MEDIA-44, T-FE-28, T-SCL-44, test_evidence_url_cross_tenant; B16, B19 |
| ISO-14 | Exports: limits, scope recheck, tenant data | P7; tenant_data P8 | L1 isolation | yes. No stand-in | PASS-LOCAL | 100,001 rows = truncated; worker kill resumes without duplicates; sha256 match; 3rd parallel 409; scope reduced later excluded at run and 403 at download; tenant B 404; other session or expired URL denied; no reauth 403; formula cells escaped; tenant_data counts equal snapshot, no token/hash/key/sealed column; all admins notified | manifest, report | T-EVT-24, T-EVT-25, T-SAAS-35, T-SAAS-36; B2.17, B14, B16 |
| ISO-15 | Upload slots, object prefixes and emailed links | P3 logs core; P6 core; P7 | L1 isolation | partial. Stand-in: fs and moto | PASS-LOCAL; real S3 AWAITING-CLOUD | Evidence slot single use, issued after capture, bound to purpose, final key, exact size, sha256 checksum and If-None-Match:*; replay, B key, wrong size or wrong hash refused; log and diagnostics PUT only for own command; ObjectStore contract suite identical on fs and moto (conditional PUT + checksum required), traversal and foreign prefix rejected; invite, verify, reset, revert, cancel and admin activation links: other account, reused, expired refused without data | contract suite report | T-MEDIA-47, SEC S6 upload/mail-link surfaces; B16, B19 |
| ISO-16 | Definer coverage (DEFINER_ACCESS) | P1 core, grows each migration | L1 db | yes. No stand-in | PASS-LOCAL | Policies definer_<cmd> TO app_definer and column grants equal DEFINER_ACCESS exactly; no BYPASSRLS, no FOR ALL definer policy; every definer run against 2 seeded tenants affects > 0 rows for the right tenant and 0 for the other; P0-1 proof that a definer without a policy reads 0 rows | db suite report | TestDefinerCoverage, P0-1; D-221; B19, B23 |
| ISO-17 | Region binding by schema and claim filter | P4 core (assignments); P6 core (AI and frame claims) | L1 db | yes. Stand-in: two simulated regions | PASS-SIMULATED | Assignment whose region differs from tenant home_region or node region fails 23503; register bodies cannot set region or az; AI and frame claims across regions return empty; same az first, another az of the home_region after 30 s unclaimed | db report | T-SEC-43 (rewritten); D-036, D-099; B21 |
| ISO-18 | Two-tenant user canary | P2 core | L1 isolation | yes. No stand-in | PASS-LOCAL | User in tenants A and B: A sees no last_login_at and no B membership; removed member shows display_name_snapshot only; U policy requires m.status IN (active, disabled); custom or built-in role with T-level keys other than company.read and support_ticket.create needs scope all | isolation report | ISO-18 canary; D-030; B19 |

## Decisions referenced in this document

Full text from the decision log, which is authoritative.

- **D-001 Precedence** (P0): Order: owner brief B, lead rulings L1-L17, this log, area annexes, critic section 6, earlier designs, research, original plan. Where an annex, table, endpoint list or test text differs from this log, this log wins; use the alias list. *Why:* One source of truth for the merge. *Replaces:* All area decision lists as separate authorities.
- **D-022 AccessScope** (P2): AccessScope{mode,site_ids,channel_ids}, resolved live per request, is a required argument of every repository with site_id or channel_id and of ticket issue and renew, SSE, notifications, exports and support. Out of scope = 404 or absent, also in totals. RLS stays tenant-only. *Why:* Array predicates are not leakproof in RLS; SEC EP1-EP9 tests enumerate. *Replaces:* Closes media-C13; from secops-D1, saas-D2; replaces SiteScope, CameraScope.
- **D-023 Scope size** (P5): A membership in cameras mode resolves to at most 500 cameras; more gives 422 scope_too_large. Use scope sites beyond that. *Why:* Bounded per-request set; simpler than 5,000. *Replaces:* secops cap 5,000; from saas-D2.
- **D-024 Access groups** (P5): Only camera_groups with is_access_group=true can grant scope, enforced by FK including the flag. Creating, editing or deleting their members needs user.manage and re-auth, is audited and calls MediaRevocation. SO and SM edit only normal groups. *Why:* group.manage must not widen video access. *Replaces:* Closes saas-C5, ops-C9; from saas-D3, ops-D8.
- **D-026 Outbox audience and SSE filter** (P1): jobs.outbox has audience (scope|member|tenant), membership_id (required iff member), site_id, channel_id, required_permission and correlation_id from 0004. member = that membership, or holders of the topic's named read_all permission. tenant = any active member, with a payload carrying no ids. scope = channel rule; NULL channel uses the site rule; NULL site needs scope all. Each topic declares its audience in contracts. *Why:* Prevents hints for other cameras of a site; recipients are expressible. *Replaces:* Closes ops-C7; from L3.
- **D-028 MediaRevocation** (P4, P6): One service called in the same transaction by logout, session revoke, role, scope or group change, camera disable or remove, schedule stop, device revoke, tenant profile change, grant revoke or expiry, AI lease lost or released, ai_enabled off, edge allow_ai off, ai_use consent withdrawn, module deactivated, worker disabled (ai ticket jti denylisted plus kick). Ends viewer rows and inserts media.revocations; kick <= 5 s when the agent is synced. Revoke responses return media_ack {state: pending|confirmed, nodes[]} computed from node sync_version; after 60 s unconfirmed the UI shows 'not confirmed by media node' and an alert fires. *Why:* Open video and AI reads must stop on access loss (critic H4). *Replaces:* Ticket-expiry-only revocation; name ViewerRevocation.
- **D-030 Custom roles** (P2 (scope rule), P8 (custom roles)): P8. Built from delegable permissions only, enforced by FK to (key, delegable). In cameras mode only camera-level permissions are allowed. A membership whose effective permissions hold any T-level key other than company.read and support_ticket.create must have scope_mode=all: 422 scope_incompatible at role save, invite and accept; session_resolve strips such keys otherwise. A catalog test applies the same rule to built-in roles. *Why:* Brief lists Roles as customer-managed. *Replaces:* from saas-D5, saas-D4; replaces fixed roles only.
- **D-034 DB isolation base** (P1): Shared schema, RLS ENABLE+FORCE, composite (tenant_id,id) keys, roles app_api, app_worker, app_platform, app_backup and app_eraser (D-222) without superuser, definer functions in an allowlist with generated policies (D-221), UUIDv7 ids. Meta-tests fail on any unlisted table, policy, grant or route. *Why:* Existing strong design kept. *Replaces:* none (kept).
- **D-035 Super-admin data view** (P2): app_platform sees only the column allowlist of SAAS annex 11 (adds companies, billing accounts, tickets to critic M2). Names of cameras, hosts, IPs, users, events, evidence stay hidden. expected_catalog.py must match exactly; canary test. *Why:* Super Admin must not see customer private data. *Replaces:* Closes saas-C8; from saas-D21; extends M2.
- **D-036 Home region** (P2, P4): tenants.home_region (FK catalog.regions) is chosen at registration from GET /regions, binds media, AI, evidence and backups, and is immutable in v1. Admin residency route (admin.tenant.residency, owner only) changes only residency_mode and subdivision. Moving region = export, new tenant, erase (P11b runbook). Enforced by composite FKs: stream_assignments(tenant_id,region) -> tenants(id,home_region) and (node_id,region) -> media_nodes(id,region). Service accounts carry an owner-set region (NOT NULL for media_agent and ai_worker); register bodies cannot set region; every claim joins tenant home_region = account region. *Why:* L10. *Replaces:* Closes secops-C8, secops-C14; from secops-D22; replaces media_region and 'after first site'.
- **D-095 Backup role** (P9): Where BYPASSRLS is unavailable, add backup_read SELECT policies TO app_backup and dump with --enable-row-security; the meta-test allowlists exactly those policies. *Why:* Managed master roles may lack BYPASSRLS. *Replaces:* Closes secops-C4; from secops-D10.
- **D-099 Media path network** (P4-P11b): Media nodes are addressed by own hostname and public IP, never behind an L7/L4 cloud load balancer or NAT. AI worker and its media node should share a zone; lease claim prefers the same az; after 30 s unclaimed, another az in the same home_region may claim (metric ai_cross_az_claims, cost flag). HAProxy on a single VM does SNI passthrough only. *Why:* ICE, node-bound tickets and cost. *Replaces:* from secops-D15, scale-D4.
- **D-150 Internal API** (P1): apps/internal.py on AIV_INTERNAL_PORT, loopback or private bind, role app_worker, never in Caddy. Auth 'Service <id>.<secret>' per node or worker. Tenant only from lease token or assignment, never from body. *Why:* H2, H12 kept. *Replaces:* Shared worker secret.
- **D-220 HTTP conventions** (P1): RFC 9457 errors; 404 for foreign or out-of-scope ids; 422 invalid_reference for body refs; 409 entitlement_exceeded; 412 stale If-Match; cursor paging; Idempotency-Key on marked POSTs; extra fields forbidden; no tenant_id in requests. *Why:* Critic section 6 kept. *Replaces:* 402, limit_reached.
- **D-221 Definer access matrix** (P1): backend/tests/isolation/expected_catalog.py DEFINER_ACCESS {function: [(table, command, columns)]} is the only source. create_definer_function() generates policies definer_<cmd> TO app_definer (narrowest command, USING true) and column grants; the meta-test compares exactly. No BYPASSRLS, no FOR ALL definer policy. Each function version is listed (invite_accept v1 0006, v2 0008, v3 0020; session_resolve v1 0005, v2 0008, v3 0020). ISO-16 runs every definer against 2 seeded tenants. *Why:* NOBYPASSRLS definers would otherwise read 0 rows. *Replaces:* Closes SEC-R01; definer allowlist without policies.
- **D-222 Eraser principal** (P1 helper, P7 expiry, P8 purge): Erasure (evidence expiry, customer evidence delete, tenant purge) runs only in `worker --queue erasure` with DB role app_eraser (LOGIN, NOBYPASSRLS; AIV_DB_ERASER_DSN) and S3 eraser key (AIV_S3_ERASER_KEY_FILE: DeleteObject, DeleteObjectVersion, ListBucketVersions, AbortMultipartUpload on t/* in every bucket incl. replicas). Every tenant_id table gets erase_select and erase_delete TO app_eraser (tenant predicate) and grants; class P/D via listed definers. The runtime S3 key has no delete. expected_catalog.py classifies every table delete|anonymise|retain; unlisted = CI failure. *Why:* A definer purge could certify an erasure that did not happen; the runtime key cannot delete versions. *Replaces:* Closes SEC-R02, SEC-R03; replaces purge allowlist and runtime canary.
