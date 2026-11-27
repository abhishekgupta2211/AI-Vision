# Development roadmap

> **Status: DESIGN, with Phase 0 done (2026-11-27; G0-core closed, G0-full partial: docs/phases/phase-0.md).** Generated on 2026-11-26 from the reviewed blueprint v2. Nothing from P1 onward is implemented yet; every capability is PLANNED, SIMULATED-ONLY, HARDWARE-DEPENDENT, PROVIDER-DEPENDENT, CLOUD-DEPENDENT, DEFERRED or UNAVAILABLE until its named test passes.
> Phase(s): P0 (core doc), updated per gate. Where this document and [DECISIONS_LOG.md](DECISIONS_LOG.md) differ, the decision log wins (D-001).
> Core and full membership of work packages, operations, migrations and test rows is generated in docs/delivery/gates.yaml.

## 1. Critical path to M1-SIM

> Size and heavy minutes per work package, summed per gate, are in [WORKPACKAGES.md](delivery/WORKPACKAGES.md) (section 'Per-gate sums', filled at the P0 close-out on 2026-11-27): G0-core..G7-core is about 812 agent-hours and 1,327 heavy-lock minutes [E]. The owner's time-box check uses these sums.

**M1-SIM = G0-core…G7-core, plus matrix row M1-SIM.** The brief milestone is claimed only by **M1-REAL** (G9-core). G8-core is a safety regression before close-out.

**Work package order:**

1. 0.0 repo, aiv CLI and heavy lock.
2. 0.1 owner approval and bootstrap.
3. 0.3 spikes, one at a time: P0-1 (with definer-without-policy and NULL-CHECK proofs), P0-2, P0-3, P0-6 (with an rtt250 case), P0-4 (synthetic frames), and P0-8 M1 footprint on Profile M. 0.4 (P0-5) runs alongside.
4. 1.0 contract freeze.
5. 1.1 migrations 0001–0004 and backend core; 1.2 app shells and 1.3 tooling in parallel.
6. 2.1–2.3, including step-up re-auth; migrations 0005–0006.
7. 2.4 isolation harness = **G2-core**.
8. 3.1 gateway with migrations 0007–0008; 3.2 edge core and 3.3 simulators in parallel.
9. 3.4 adapters; 3.5 Setup UI and pairing UI.
10. 3.6 = **G3-core**.
11. 4.0 F0–F16 (F18/F19 only if P0-6 shows both pumps fail).
12. 4.1 agent, 4.2 streams with migration 0009, 4.3 player.
13. 4.4 edge pump.
14. 4.5 = **G4-core**. Hard gate: no P6 or P7 package starts before it.
15. 5.1–5.3 (P5-core) in parallel with 6.0 AI contracts, then 6.1 (migration 0010) and 6.2.
16. 6.3 (migrations 0011–0012), 6.4 rules and leases, 6.5 zone editor.
17. **6.5b module release evidence:** clips, labels committed before inference, evaluation rows, `aiv ai release`.
18. 6.6 = **G6-core**; G5-core closes alongside.
19. 7.1 (migration 0013) and 7.2.
20. 7.3 T-SCL-21 = **M1-SIM**.

**M1-SIM chain of evidence:** signup → verify → site → pair edge → discover or manually add recorder → sign in → enumerate → select channel → enable forwarding → live WHEP decode → draw zone → real inference on RTSP frames → event → snapshot → in-app alert.
- It runs as one Playwright + pytest run, with no seeded rows.
- The only allowed platform seed is: a published plan, published draft legal texts, imported evaluation rows and the module release.
- If the P0-8 footprint check fails, M1-SIM runs in 3 stages on one persisted DB with one run id (D-012).

**Longest-lead items:** owner download approval (0.1), P0-3/P0-6 media findings, F7 and P0-8, the G4-core fault matrix, and the detector benchmark plus WP 6.5b evaluation labels.

**Not needed for M1-SIM:** HLS, grid, clips, email, exports, sealed credentials, a second vendor adapter, invitations, MFA, support grants, recording, and billing beyond entitlements.

**Rules on the path:**
- Ready core packages are always assigned first.
- If G4-core is still red after two fix rounds, all P6 and P7 work stops.
- Any red isolation test blocks every commit.
- The browser is closed for G4, G6 and Profiles B, C and D.
- Every heavy run takes the lock.

## 2. Order after M1-SIM (gates close in number order)

1. **G1-full and G2-full** (no new migration): keyring, lint, i18n/RTL and a11y kit, CI files; invitations, password reset, suspend/reactivate UI, admin screens, settings registry, legal acceptance, banners, ScopePicker UI.
2. **G4-full**, the first value added after M1-SIM: LL-HLS ladder, 1/4/9/16 grid, stats, placement and no_capacity, residency check, suspend end to end, B1–B3.
3. **G3-full**: Dahua adapter, diagnosis codes, watchdog, build_profile, DVR input_kind, log bundles.
4. **G5-full**: migration 0014 first (usage, changes, registry evidence). Then groups, schedules, bulk actions, search, sealed credentials, relocation, reassign, local policy, compatibility, quotas, plan change and admin fleet pages. Edge replacement is in P8 (D-229).
5. **G6-full**: entry/exit and line tool, revision restore, four-level settings, AI schedules, meters, licence and jurisdiction gates, profiles. Line crossing stays planned unless its L1 gate passes.
6. **G7-full**, in this order:
   1. F17 record hot-add spike (opens WP 7.5).
   2. Ack/resolve and history.
   3. Clips and rec_mode.
   4. Migration 0015: exports, retention, reports.
   5. Migration 0016: email, preferences, rules, escalation, deliveries.
   6. Migration 0017: invoices and dunning.
   7. Migration 0018: tickets.

   Web push is P9 and PROVIDER-DEPENDENT.
7. **G8-core** as a full regression, then **G8-full**:
   - migration 0019: support grants;
   - migration 0020: roles and MFA;
   - migration 0021: purge as app_eraser with replay_ledger and restore fence; recovery, errors, costs;
   - migration 0022: edge update, key rotation, edge replacement, trust_bundle;
   - proxy support and MediaRelay CONNECT; backups; observability; deployment and CI files;
   - an acceptance run of all 20 PoC items.
8. **Stop for owner review.**
   - P9 starts when the hardware, admin PC, VM, DNS, second network and certificate exist.
   - P10 starts when provider and legal decisions exist.
   - P11a comes after G9-core and before any live revenue.
   - P11b comes last.

**Cut order if time runs out:**
1. Grafana dashboards, and load testing beyond 10 tenants.
2. Linux systemd proof.
3. Reports beyond events and uptime CSV.
4. Light-theme polish.
5. Custom roles.
6. Admin usage screens (the API stays).

A cut feature is removed from navigation, recorded by ADR and marked DESCOPED in PROJECT_STATUS.

**Never cut:** RLS and isolation tests, pairing and revocation, TLS ingest, secret handling, offline truth, audit, the live path, step-up, the real AI event and snapshot, and status honesty.

## 3. Phases (all fields)

### P0: Audit, plan, spikes

- **Objective:** Remove technical unknowns before product code: pinned toolchain on D:, spikes with recorded numbers or fallback ADRs, document set v0, decision log and work-package ledger. Nothing is implemented at the end of P0. Gap-ref legend used in every phase: S saas, E edge, M media, A ai, O ops, X secops, F frontend, C scale.
- **Core features:** git init and branch; aiv CLI and heavy lock (D-012); owner download approval; sha256-pinned bootstrap; spikes P0-1 PG/RLS/restore (+ definer-without-policy and NULL-CHECK proofs), P0-2 mock NVR loop, P0-3 RTSPS forward + hook + loopback WHEP, P0-4 detectors on synthetic frames, P0-5 Next build RAM, P0-6 throttled uplink (+ rtt250 case), P0-8 M1 footprint on Profile M; 8 core documents (README, PROJECT_STATUS, CHANGELOG, MASTER_ARCHITECTURE, DEVELOPMENT_ROADMAP, DECISIONS_LOG D-001..D-239, RISK register, WORKPACKAGES with core, size, heavy_minutes and critical columns); docs/delivery/gates.yaml; GAP_MATRIX consolidation and REVIEW_LOG; ER and cardinalities; acceptance matrix. Gaps: S B1.3; C B28.a,b,c,e, B29.b, B32.12.
- **Completion features:** P0-7 service worker under dev CA (recorded fact only; web push is PROVIDER-DEPENDENT(P9)); docs/capacity/model.py and model.json with L/E/M tags (f32 AI default); remaining documents v0, kept files and pointers (G0-full); external-needs sheet; T-SCL-55 full set; separate approval request for 4 extra CC BY 4.0 clips (about 31 MB), yolox_nano (3.7 MB) and yolox_s (35.9 MB). Gaps: C B27.a, B27.i, B27.j, B29.a, B32.13.
- **Backend:** uv workspace with six stub packages and unique import names aivision_{contracts,backend,edge,ai,media_agent,sim}. P0-1 scratch scripts prove initdb builtin C.UTF-8, bootstrap.sql roles, create_definer_function(), uuidv7(), dump and restore as app_backup. No product endpoint.
- **Frontend:** pnpm workspace skeleton only. P0-5 measures peak RAM of next build with TS 7 and Biome (fallback TS 6.0.3; standalone output only in Docker/CI if symlinks fail). P0-7 records whether a push-only service worker registers under the dev CA (fact only, no web-push decision). No pages.
- **Database:** Scratch cluster on 127.0.0.1:15432. Prove RLS FORCE, definer ownership, no-context zero rows, a definer without a policy reads 0 rows, the old recovery CHECK rejects (NULL, NULL), pg_dump and pg_restore round trip. Linear migration map 0001-0026 recorded (0001-0013 = M1-SIM chain); no migration committed.
- **Edge:** P0-3 edge MediaMTX forward over RTSPS with fingerprint, wrong fingerprint refused, TCP-only sockets proven. P0-6 throttles below bitrate, counts teardowns per minute and adds a 10 min rtt250 case (125 ms one-way + 20 ms jitter, 1 and 4 sub-streams, uplink 2x bitrate; L1, no capacity claim); result feeds the pump ADR. FFmpeg LGPL stays as audio-strip and fallback pump.
- **Media:** P0-2 alwaysAvailableFile with digest and slash paths, else FFmpeg -stream_loop. P0-3 records real hook protocol and id values (confirms critic B1: protocol is rtsp, never rtsps), hook fail-open on malformed JSON, WHEP decode in msedge on loopback ICE (fallback LAN host).
- **AI:** P0-4 loads YOLOX-Tiny 416 in OpenVINO and ONNX Runtime on synthetic frames only (B4 too, so no model sees the approved clips before labels exist), checks tensor names and first-party hash equality, records p50/p95 at 1, 2 and 4 threads. Registry benchmark cells stay 'not measured yet' until an evaluation row exists.
- **Security:** Every download pinned by bytes + sha256 and checked against the publisher asset; secret scan, licence gate, exclude-newer and minimumReleaseAge; dev CA never installed in any trust store. No AGPL package in edge or AI closure.
- **Dependencies:** Owner approval of the pinned list (about 1.1 GB) and, separately, extras not on it: clips, yolox_nano, yolox_s, and an age backup tool needed by P8. Browser closed for P0-3 to P0-5; P0-8 runs Profile M (PG, api, Caddy, 2 MediaMTX, agent, edge, mock, next start, AI at 3 fps, one msedge WHEP tile, pytest+Playwright) with nothing else open.
- **Tests:** Spike result JSON in docs/evidence/spikes and docs/evidence/ram.json; tests/repo: unique imports, edge closure, banned Next features, quoted paths, secret scan, docs present, gates.yaml vs generated lists, GAP_MATRIX dead-name check; GOV-04 (P0-8 footprint); T-SCL-55 (8-file subset G0-core, full set G0-full), T-SCL-56 (capacity model reproducible), T-SCL-63 first run.
- **Acceptance, core gate:** P0-1..P0-6 and P0-8 each pass or have a fallback ADR (P0-8 pass = frame-age p95 <= 1.0 s and >= 300 MB available over 10 min; fail = M1-SIM runs as 3 stages on one DB and one run id); aiv doctor -Strict exit 0; every pinned hash verified; 8 core documents, gates.yaml, GAP_MATRIX, REVIEW_LOG and spike ADR stubs committed; heavy lock refuses below 200 MB free or above 90 % commit and exits 75 after 480 s; guard marks a heavy run PARTIAL when available < 200 MB for > 10 s.
- **Acceptance, full gate:** P0-7 recorded as a fact; T-SCL-55 (full set) and T-SCL-56 green; 30 documents present with Status header 'designed, not implemented'; external needs list names item, phase and what it unblocks; extra-download request answered or line_crossing marked planned.
- **Limitations:** Numbers hold for this PC only. No GPU, no Docker, no cloud, no real recorder. Capacity and cost values are list prices or estimates. Spikes are throwaway code and are never shipped.
- **Deliverables:** aiv.ps1, Heavy.ps1, toolchain.lock.json, ADR 0001-0015 stubs, spike evidence, ram.json, gates.yaml, GAP_MATRIX.md, REVIEW_LOG.md, 30 documents v0, capacity model, WORKPACKAGES.md, phase-0.md report, tag phase-0-core / phase-0-full.
- **Complexity:** M. Risk is in P0-3 and P0-6 (media behaviour) and RAM pressure (P0-8), not code volume. Spikes run one at a time.

### P1: Foundation

- **Objective:** One safe skeleton that every later phase extends: frozen shared contracts, isolated database base, four ASGI apps, jobs/outbox, audit chain, two Next shells, HTTPS-only dev profile, and tooling that makes status claims honest.
- **Core features:** aivision_contracts (ids, enums, errors, permissions, timings, envelopes, tickets and tokens with typ/aud/purpose, geometry, schedule, vectors); api_catalogue.yaml with x-core, x-reauth, x-profile and x-secret-response; migrations 0001-0004; DEFINER_ACCESS matrix generating definer policies and grants; tenant session, jobs/outbox with audience and channel_id, audit chain with actor_labels outside the hash, rate limits, heartbeats; api, platform, internal, worker apps; web and admin shells, page.meta.ts, QueryBoundary, mapApiError; Profile A; status levels and runnable_here. Gaps: X B19-06; F B25-1,2,3,4,6,16; C B26.a, B26.env.
- **Completion features:** Keyring with kid states; audit coverage map; header set; migration_lint; structured logs and request ids; CI, Dockerfile and Compose skeletons; responsive layout codes, use-intl with pseudo and RTL locales, WCAG 2.2 AA kit; doc-honesty test. Gaps: X B19-12, B19-14, B19-18, B20-09, B22-03, B22-07; F B25-5, B1-1, B25-14; C B29.c.
- **Backend:** core: settings, logging, redaction, problem+json, clock, ids, crypto keyring, SSE base. infra: jobs, outbox, event bus, locks, rate limit, object-store interface, mailer file sink, metrics. Pure-ASGI middleware; principal resolved in its own closed session before TenantSession (pool_size=1 test).
- **Frontend:** apps/web and apps/admin as separate builds; packages ui, api-client, player, zone-editor stubs; tokens for dark and light; nonce CSP, dynamic no-store shell; generated client with drift test; nav, gates and sitemap generated from page.meta.ts; a route whose API is absent is absent from the build.
- **Database:** 0001 schemas, context functions, definer helper generating definer_<cmd> policies from DEFINER_ACCESS, RLS class helpers incl. erase_select/erase_delete TO app_eraser; 0002 catalog roles, permissions, regions (country, buckets incl. replicas), features, plans; 0003 platform tenants (UNIQUE(id, home_region), status_before_closing, closure_requested_by_kind), admin_users (country), admin_tokens, settings, service accounts (region, az), legal docs, platform.idempotency_keys and identity (sessions.stage mfa|full, registration_requests without password); 0004 audit (actor_labels), jobs (admin_list/retry/discard definers), outbox (audience, membership_id), rate limits, jti, component heartbeats. Headers expand/contract/data; no down-migration.
- **Edge:** Package skeleton, CLI entry, dependency-closure test (no av, opencv, GPL). No network code yet.
- **Media:** Config templates rendered and parsed by the pinned binary: authHTTPExclude [], rtspTransports [tcp], pathDefaults record false, plain RTSP loopback/private, exact web origins; agent package skeleton. No live server behaviour claimed.
- **AI:** Package skeleton with extras openvino/ort; models.lock.json schema; denylist for biometric and AGPL packages. No inference.
- **Security:** DB roles without superuser or BYPASSRLS (app_eraser LOGIN NOBYPASSRLS added), RLS ENABLE+FORCE on every class-T table, no FOR ALL definer policy, catalog allowlist with an erasure class per table (unlisted = CI failure); internal API never in Caddy; HTTPS only in dev; CSP nonces; redaction corpus; every JWT/JWS carries typ and aud and each process loads only the key purposes it signs; secrets only by file, AIV_KEYS_DIR or DSN env; production start fails on dev-only flags.
- **Dependencies:** G0-core. All P1-P8 runtime dependencies declared in WP1.0 so lockfiles stay stable.
- **Tests:** T-SEC-10, T-SEC-38; T-FE-01, T-FE-03, T-FE-04, T-FE-44; pool reuse, owner backfill, audit verify_self, expected_catalog (definer and eraser policies compared exactly); ISO-16 TestDefinerCoverage (grows each migration); T-SCL-52, T-SCL-53, T-SCL-55; test_internal_not_routed; test_api_catalogue_drift; contract vectors pytest + vitest.
- **Acceptance, core gate:** Upgrade from empty, alembic check and catalog meta-test green; zero rows without tenant context; ISO-16: every definer affects > 0 rows for the right tenant and 0 for the other; internal API unreachable through Caddy; both apps build; T-FE-01 and T-FE-44 green; aiv up A serves both shells on https://*.localhost:8443; isolation base cannot be bypassed by any app role.
- **Acceptance, full gate:** Migration lint, keyring reload <= 30 s, header snapshot, audit map skeleton, pseudo/RTL and axe kit, CI and Compose files schema-valid (AWAITING-CI), doc test rejects an IMPLEMENTED line without a passing test id.
- **Limitations:** Docker, CI and Linux are not run here. No product feature. CSP fallback (static export with hashes) is documented only.
- **Deliverables:** contracts package with JSON Schema snapshot, migrations 0001-0004, four ASGI apps, two shells, UI kit, generated client, Profile A, repo test suite, phase-1.md.
- **Complexity:** L. Highest care: RLS/definer pattern, middleware and SSE on asyncio, contract freeze.

### P2: Tenant, company, site, user, lifecycle

- **Objective:** Isolated customer companies that can register themselves, plus the permission and service-state model every later phase enforces: tenant, default company, sites, users, AccessScope, entitlements, service_profile and a separate Super Admin.
- **Core features:** Register (home_region, subdivision, accepted_documents; no password until complete), verify, complete, default company, company admin, trial from signup.plan_version_id; login, sessions, CSRF; step-up reauth (sessions.reauth_at, /auth/reauth, admin reauth, ReauthDialog); sites (country, subdivision); AccessScope and scope_mode with matrix and scope_incompatible rule; home_region at signup; entitlements; suspend/reactivate API; admin login with TOTP, activation tokens and aiv admin bootstrap; service-account CLI; SSE hints. Gaps: S B1.1, B1.2, B1.5, B2.1-4, B2.5, B2.6-11 (state API), B3.12; O B2/B19-EVT; X B19-01 (reauth), B19-02..05, B19-11, B19-16, B21-01; F B2-1, B25-7, B25-15.
- **Completion features:** Invitations with scope, password reset, suspend/reactivate UI, admin screens (login/TOTP, tenants, admins, audit, config) moved from core, plan-version and typed-settings screens, illustrative seed plans, trial expiry, legal acceptance, jurisdictions.yaml, banners, users/scope UI. Gaps: S B2.16, B2.18, B2.19, B3.1, B3.7, B3.10, B17.3, B17.8; X B21-05, B21-08; F B3-1, B17-2, B25-11.
- **Backend:** modules identity, users, tenancy, billing(core), audit, onboarding state; platform auth, admins, tenants, plans, settings, service_accounts. register stores no password; registration_complete (after mailbox proof) sets password and display name, consumes other open requests, writes tos/dpa consent rows and a cross_border consent when region country differs; POST /auth/reauth needs TOTP or recovery code when enrolled, else password; REAUTH_OPS generated from x-reauth; admin activation and reset_totp via admin_tokens (second owner when >= 2); x-secret-response replays return 409 already_used; billing.recompute_profile is the only writer of service_profile; AccessScope is a required repository argument; GET /auth/session returns reduced effective_permissions; one SSE stream.
- **Frontend:** Web: register, complete, verify, login, reset, invite, select company, company, sites, users, ReauthDialog, banners driven by session; Web Lock SSE leader, 25 s takeover. Admin screens (login/TOTP, tenants, plans, settings, suspend dialog) are WP 2.5 (G2-full); G2-core admin is API only. Every page has loading, empty, error, stale and forbidden states.
- **Database:** 0005 companies(is_default), sites(company_id, country, subdivision), idempotency_keys PK(tenant_id, principal_id, operation_id, key), consent_records (UNIQUE(tenant_id,id,kind[,site_id])), membership_sites, session_resolve v1 (cameras mode resolves to nothing). 0006 subscriptions, entitlement_overrides, usage_counters, recompute_profile, registration_complete, invite_accept v1. memberships add last_seen_at and display_name_snapshot. Uses 0003 admin_tokens and platform.idempotency_keys. Composite FKs everywhere.
- **Edge:** None.
- **Media:** None; ticket and publish rules read service_profile from contracts so P4 needs no redesign.
- **AI:** None; module entitlement keys ai.module.<key> seeded in catalog.features.
- **Security:** Opaque sessions with __Host- cookies, X-AIV-Request + exact Origin, uniform auth responses (account-exists mail behind a uniform 202), lockout, Argon2id off-loop, 404 for foreign or out-of-scope ids, no tenant_id in bodies, admin host and cookie separate, admin TOTP enrolment only from an activation or totp_reset token, column grants for app_platform with canary, no app_api grant on users.last_login_at, suspend only by platform_owner with reauth, x-profile protect class allowed in every profile except closed.
- **Dependencies:** G1-core. Owner plan names, limits and legal texts later; production signup returns 503 until a plan is published.
- **Tests:** T-SAAS-01..06, 12, 18, 42; T-SEC-01, 04, 05, 06, 42, 53, 54, 56, 57; SCY-01 (REAUTH_OPS), SCY-06, ISO-18, TEN-04 (generated from x-profile); T-FE-02, 07, 08, 10, 27, 33, 38, 40; T-SCL-18, 26; T-SCL-23 is closed by the P5 and P7 parts. Matrix auto-enumerates every route of every ASGI app x 5 principals.
- **Acceptance, core gate:** Every existing route, path id, body ref and SSE topic denied cross-tenant and out-of-scope (404/absent); scope all and sites enforced, cameras denies; signup to first site works in the browser; a password set before verification never authenticates; every x-reauth operation returns 403 reauth_required outside 10 min; session revoke is immediate; admin activates only by single-use token; admin cannot read tenant private columns.
- **Acceptance, full gate:** Invite, reset, suspend and reactivate UI, trial end, region block and settings registry proven; admin screens; T-FE-27 app separation; both suspend modes applied to API and session (media effect proven in P4 by T-SAAS-08); no hardcoded plan literal.
- **Limitations:** Mail goes to a file sink. No payment, no real email, no MFA for tenant users until P8. Legal texts are drafts. Cameras scope has no UI until P5.
- **Deliverables:** Tenancy, identity, billing-core and platform modules, isolation matrix harness, admin app v1, jurisdictions.yaml, phase-2.md.
- **Complexity:** XL. Widest rule surface (scope x role x profile); mistakes here leak data later.

### P3: Edge Connector MVP

- **Objective:** A trusted device on the customer LAN that pairs with the right tenant and site, finds a recorder, signs in safely, enumerates channels and tests a stream, using outbound connections only and never writing to the recorder.
- **Core features:** Pairing with match code (policy_mode=delegated only until WP 5.6), device keys, device token, WS control, desired/reported, commands; DPAPI store; target_policy; WS-Discovery + manual IP; SPI v1 with onvif, generic_rtsp, hikvision; canary and breaker; channel mapping, stream test; Setup UI; revoke; wizard; installer CapabilityNotice. Gaps: S B17.10; E B4-3, B5-1, B5-4, B5-12, B6-1, B6-2, B6-6, B6-9, B6-12, B6-14, B6-17, B7-1..4; X B19-07, B19-10, B22-01; F B2-2, B25-8, B25-9; C B26.L1.
- **Completion features:** dahua adapter; Dahua, 453 and video-loss (REC-VLOSS) simulators and DVR input_kind (moved from core); firewall map, DNS, captive-portal and clock codes; placement refusal; service page and watchdog (console host); signed build_profile; JSON logs and log bundle; edge breaker; admin edge-health base. Gaps: E B4-1, B5-3, B5-5, B5-6, B5-14, B6-3, B6-5, B6-8, B6-19, B26; X B22-04.
- **Backend:** modules edge, recorders, gateway (modules/gateway; no gateway app) in api: pairing start/prove/poll (codes x-secret-response, no replaces_edge_id until P8), confirm, oauth/token, /edge/v1/ws, desired, recorders and channels inventory, commands, diagnostics, revoke with RevocationNotice (rev+jws), offline sweeper, onboarding PATCH (edge_install completes on the first successful pairing start). Tenant and site derive from the device only; channels created with forwarding off.
- **Frontend:** Edge list/detail (status, recorders, commands, diagnostics, logs, version without update button), pairing dialog with countdown and 6-digit match, /edge/pair CapabilityNotice 'Developer build: run the connector from the workspace; installer PLANNED(P8)', wizard with server-computed steps and block codes, recorder and channel view. Setup UI on 127.0.0.1 with code from named pipe; offers only delegated policy until WP 5.6.
- **Database:** 0007 edge_devices (policy_mode), keys, pairing tokens, sessions, state, commands, diagnostics, log bundles. 0008 recorder_compatibility, time_schedules, recorders (edge_device_id nullable, device_uid), credentials metadata, camera_channels (partial UNIQUE channel_key WHERE deleted_at IS NULL), groups, streams, membership_cameras/groups, session_resolve v2, invite_accept v2; definer policies per DEFINER_ACCESS (SELECT on channels, group members, schedules, streams; SELECT/INSERT/DELETE on membership_*).
- **Edge:** core, identity, control, store, diag, recorders: per-NIC discovery sockets (same prefix and gateway MAC = same network, warn NET-DUP-PATH, prefer wired; virtual adapters ignored unless they route to the recorder), ONVIF auth order, read-only adapters, unauthenticated identity check before any credential, one canary per recorder with persisted circuit, WS reconnect full jitter cap 10 s for the first 10 min then 60 s, state.db, limits 8 recorders and host-tier streams, zero non-loopback listeners.
- **Media:** None in cloud. Simulators (core): mock NVR RTSP facade on 127.0.0.77, ISAPI, ONVIF, WSD, 401, fault proxy with rtt250 profile; Dahua, 453 and REC-VLOSS move to WP 3.7. Written by an agent that does not write adapters.
- **AI:** None.
- **Security:** P-256 proof-of-possession keys, device tokens hashed (dt+jwt, aud edge), pairing burn at 5, close code 4403 only stops streams, crypto-erase only on signed RevocationNotice (revocation key certified by an offline update key), XXE/redirect/Basic-only refused, DNS-rebinding-safe Setup UI, redaction property test, repo test that fails on any recorder write or record-control call.
- **Dependencies:** G2-core (tenant/site/session), contracts CF4 envelopes. No hardware needed at L1.
- **Tests:** T-EDGE-01..04, 16, 17, 21, 24, 25, 29, 34, 37, 43..45, 58, 60, 61, 63; T-SAAS-25; T-SEC-11; T-FE-05, 11, 43; T-SCL-04..08; T-SCL-27 L1 part; test_pair_discover_enumerate.
- **Acceptance, core gate:** pair, discover or manual, authenticate, enumerate, stream test = streaming against the mock NVR; at most one credentialed failure per recorder; wrong tenant/site and replayed codes refused; revoke closes WS and stops; silent loss shown offline <= 65 s; no non-loopback listener; PyInstaller one-folder smoke (import, DPAPI, MediaMTX child) recorded as a spike result.
- **Acceptance, full gate:** dahua passes adapter_contract_suite; diagnosis returns one primary code with owner (you, IT, us); watchdog restarts core on console host; logs rotate and redact; misconfigured placement refused; protocol transcripts replay N and N-1.
- **Limitations:** All vendors SIMULATED-ONLY. Windows service, DPAPI under a virtual account, VLAN and PoE behaviour are HARDWARE-DEPENDENT(P9). No installer (PyInstaller smoke only; installer P8), update, proxy or bandwidth test yet. Local edge policy arrives with WP 5.6.
- **Deliverables:** Edge connector dev build, Setup UI, simulators, gateway, pairing and wizard UI, adapter contract suite, phase-3.md.
- **Complexity:** XL. Protocol, lockout safety and secret handling; three agents in parallel with strict author separation.

### P4: Live video (top technical priority)

- **Objective:** Live cloud viewing from a recorder stream: outbound RTSPS ingest, node-local ticket checks, browser WHEP playback, recovery without manual action, and truthful status. Gate G4-core blocks P6 and P7.
- **Core features:** F0-F16 (F7 with 8 channels; F18/F19 only if P0-6 shows both pumps fail); media agent, tickets, epochs; edge pump (native forward with dev-CA destFingerprint, FFmpeg loopback ch_x_v); WHEP on 2 channels with GOP-aware renewal; CameraStatus; MediaRevocation with media_ack; plane separation; forwarding PATCH (moved from P5); coalesced status writes; recorder redial guard; codec probe; bitrate guard. Gaps: M B8-01, B8-03, B8-04, B8-05 (WHEP), B8-06, B8-07, B8-09, B8-10, B8-12, B8-13, B8-14, B16-05; O B10-3; X B19-05, B19-09, B19-10, B22-01; E B5-13, B6-6; F B10-3, B-RAM; C B27.g, B27.m.
- **Completion features:** LL-HLS ladder, 1/4/9/16 grid, viewer stats (4/min), placement with 5 budgets and no_capacity, MediaRelay direct only if F18/F19 chose it, N1 TCP matrix, session budgets, gateway limits, residency check, media-node page, B1-B3 slopes, suspend end to end. Gaps: M B8-05 (HLS), B8-11; E B5-10, B6-16, B26; F B10-2, B8-1; C B27.d, B27.h, B27.l, B27.n; X B21-02; S B3.4.
- **Backend:** modules streams, live, cameras(min): assignment with rec_mode and epoch, publish/view/ai tickets, viewer-sessions create/renew (return gop_ms)/delete/stats, status derivation and sweeper, MediaRevocation in the same transaction (viewer, support, publish and ai sessions; revoke responses carry media_ack), internal media API (register without region, sync long poll, status 5 s). Writes one node row plus changed or > 60 s old streams.
- **Frontend:** packages/player: WhepClient, join/renew timeout max(8 s, gop_ms + 3 s), make-before-break renewal from exp - max(90 s, 3 x timeout), no HLS fallback while ICE is connected and bytes flow, stall and last-frame overlay, IP-change re-session; single camera page; stale rule 60 s; revoke results show 'not confirmed by media node' after 60 s. Full: HlsClient, LiveGrid with deviceMemory caps, 20 s session keep, StatsPanel, bundle and web-vital budgets.
- **Database:** 0009 media_nodes (region FK, UNIQUE(id, region), az, budgets max_publishers, max_readers, max_ingress_kbps, max_egress_kbps, max_disk_gb, capacity_source), revocations; stream_assignments (rec_mode, est_kbps, FKs (tenant_id, region) to tenants and (node_id, region) to media_nodes), stream_runtime (kbps_60s, bitrate_state, fps_source), stream_sessions, viewer_sessions (playback nullability CHECK), status_transitions; definer functions for sync, revoke and expected_set with DEFINER_ACCESS policies on streams and camera_channels.
- **Edge:** MediaMTX supervisor with wrong-password self-test and byte-delta health; native forward with the dev-CA destFingerprint from signed desired state (production build refuses native forward without fingerprint); FFmpeg pump `-an -c copy` to loopback path ch_x_v, no ticket in argv; publish ticket 24 h in memory for every pump; recorder redial guard (1 s poll, non-running path deleted p99 <= 3 s, D-233); reconnect backoff by cause (transport cap 8 s plus staggered 0-3 s, admission denial cap 60 s, D-230); session_budget 4 while unmeasured, +1 per clean 10 min, cap 8 (D-129); MediaRelay only if F18/F19 ran before G4 (D-015); control loss keeps media running.
- **Media:** Agent: async hook (p50 <= 3 ms, p99 <= 10 ms; PC L1 <= 25 ms) with byte-exact expireAt, denylist, first-seen IP pin, 2 sessions per vs, kick of any non-rtspsSession publisher, 60 s reconcile, stale policy (all existing sessions kicked after 900 s stale), 12 s stalled rule; failure bucket per (ip,path) counting only malformed, unknown-kid or bad-signature tokens; codec gate with 4 s loopback probe writing gop_ms, has_b_frames and fps; bitrate guard (D-234); record stays false and explicit record paths are re-added after MediaMTX restart; the F17 record hot-add proof moves to WP 7.5.
- **AI:** Private RTSP read test with ai ticket only; no inference.
- **Security:** ES256 mt+jwt (typ, aud media) node-bound tickets in header and memory only; 40-case hook deny matrix; every media surface in MEDIA_SURFACES; tunnelled RTSP denied without ticket; plain RTSP only on private bind; region bound by composite FKs and claim filter (ISO-17); scope re-checked on every renew; MediaRevocation returns media_ack pending or confirmed.
- **Dependencies:** G3-core; F0-F16 pass or fallback ADR (F7 with 8 channels per recorder); F18/F19 only if P0-6 shows both pumps fail the recovery criterion; browser and heavy apps closed for G4 (D-012).
- **Tests:** T-MEDIA-01, 02, 04..06, 08, 09, 11 (full), 14, 16, 18, 48, 50, 51, 52; T-SEC-03, 07, 08, 13, 15, 26, 27, 43 (ISO-17); T-EDGE-14, 38, 39, 57, 59, 59b; T-EVT-02, 03; T-SAAS-08, 09; T-FE-14, 15, 17, 45; T-SCL-09, 10 (loopback), 17, 19, 20, 32..34, 57, 60..62. T-EDGE-12, 19 only if F18/F19 run before G4.
- **Acceptance, core gate:** 2 mock channels decode via WHEP in msedge (framesDecoded rising); kill-link recovery <= 30 s after restore (target 20 s, p99 over 50 cuts); revoke kicks publisher and viewers <= 5 s with media_ack confirmed; wrong-tenant, wrong-node, wrong-region and out-of-scope tickets denied; silent loss shown <= 65 s; AI/publish/view stale rules enforced; hook p99 <= 25 ms on this PC (production budget 10 ms); redial guard keeps F7 at <= 1 credentialed attempt.
- **Acceptance, full gate:** LL-HLS proven with ICE blocked; grid caps and off-screen stop; stats post bounded at 4/min; no_capacity state with 5 budgets; suspend stops and reactivate resumes <= 30 s; B1-B3 slopes stored (B3 through-MediaMTX restart), no capacity claim.
- **Limitations:** Loopback only: no NAT, no remote viewer, at most 4 real streams. One forwarded profile per camera. SRT denied, WHIP unavailable. Latency figures are L1 only and stated for GOP <= 2 s. Multi-node not claimed. MediaRelay not built unless F18/F19 ran before G4.
- **Deliverables:** Media agent, edge pump, player package, live pages, Profile B, spike and fault evidence, pump ADR, phase-4.md.
- **Complexity:** XL and the main schedule risk. Two failed fix rounds on G4-core stop all P6/P7 work.

### P5: Recorder and camera management

- **Objective:** Operate cameras: choose channels, enable forwarding, see honest status and provenance, then complete fleet operations, camera-level access, sealed credentials, compatibility registry, usage metering and plan changes.
- **Core features:** Camera list and detail with provenance, rename, forwarding toggle, reconnect, DELETE camera (clears scope rows, group members and rule targets, pauses AI, MediaRevocation; never revived), last frame and error, cameras-mode scope enforced by API, no-plaintext credential proof. Gaps: O B10-1, B10-3, B10-7, B10-8, B10-13, B2/B19-EVT; S B2.6-11, B3.12; X B19-08, B19-16, B22-01; F B10-1; E B7-3 (mapping); C B26.L1.
- **Completion features:** Groups (access groups with re-auth), location, search, bulk, schedules and rules with the shared-object scope rule (D-228), sealed credentials and rotation, relocation, reassign, local policy (enables policy_mode local), registry, compat reports, duplicate picture, uplink suitability check (D-235), usage, quotas, plan change via definers, admin overview. Edge replacement is P8 (D-229). Gaps: S B1.4, B2.12-13, B2.15, B3.2-4, B17.1,2,3,6,7, B18.1,5,6; E B4-1,2, B5-8, B6-4,10,13, B7-3,5,6, B1/B6; M B8-08, B9A-01; O B10-2,4,6,9,10,11; F B9-3, B18-1, B25-12.
- **Backend:** cameras: GET list/detail/facets, PATCH (409 uplink_insufficient, overridable and audited; 409 codec_unsupported), DELETE with scope and AI side effects, bulk <= 200, status history, schedules, forwarding override; groups; schedule and rule scope checks (403 schedule_out_of_scope / rule_out_of_scope); compat registry with supported trigger; recorders reassign, address confirm, sealing key and credentials; subscription changes via billing.quote_change, confirm_change, cancel_change; usage accounting every 5 min with checkpoints; usage.eval alerts.
- **Frontend:** CameraCardGrid and detail tabs, stream profile, GroupManager, ScheduleEditor, BulkBar, ScopePicker cameras mode, SealedCredentialForm, compat badge, three recording panels, UsageMeter, PlanCompare and change preview, admin edge, media, AI and usage pages.
- **Database:** 0014: usage_metrics, usage_checkpoints, usage_alerts, media.stream_stats_5m, plan_prices, subscription_items, subscription_changes (app_api SELECT only), billing_accounts, definers billing.quote_change, confirm_change, cancel_change, apply_change, recorder_test_runs with evidence trigger, recorder relocation columns (session_budget, max_sessions_observed), recorder.relocate in command CHECK.
- **Edge:** Inventory push, desired apply, relocate by EPR+MAC, credential candidate/verify/rollback, DEK rewrap, per-channel allow_forwarding and allow_ai (policy_mode local offered only after WP 5.6), dHash duplicate-picture check, compatibility probe report, REC-VLOSS badge data, 10 s single-flow uplink check to the assigned ingest host.
- **Media:** Republish on profile change; 5 s samples rolled to stream_stats_5m (14 d) feeding usage; rule test that local NVR facts are labelled 'Reported by recorder' and never control.
- **AI:** ai_enabled master switch and edge_policy_denied path wired; no inference yet.
- **Security:** No plaintext or sealed blob after ack in DB, logs or WAL (T-SEC-12); cameras scope <= 500 else 422; access-group create, member change and delete need user.manage and re-auth and call MediaRevocation; shared schedules and rules need every reference in scope; supported claim needs a passing L2 run on same firmware; entitlement checks on create/enable/confirm only; app_api cannot write subscription_changes.
- **Dependencies:** G4-core. P5-core (5.1-5.3) runs in parallel with 6.1-6.5; G5-core is required for the M1-SIM tag. Owner: plan names, limits, prices (otherwise illustrative). 0014 is needed by AI meters (P6-full).
- **Tests:** T-EVT-01, 04, 06..14, 16; T-SAAS-07, 10, 13..16, 26, 27, 29, 46; T-EDGE-05..07, 27, 40..42, 46..49; T-MEDIA-10, 21, 22; T-SEC-06, 07, 12; T-FE-06, 09, 12, 13, 31, 37, 39, 46; T-SCL-22, 31, 37, 38, 46, 54.
- **Acceptance, core gate:** Owner enables a channel and sees it live; every brief B section 10 field is present as value with source and as_of, or Unknown; remove and disable kick viewers and release work, remove clears scope rows and re-enumeration yields a new id with no access; cameras-scope matrix green on every route, SSE and ticket; plaintext canary scan clean.
- **Acceptance, full gate:** Search gate 10k-camera tenant p95 <= 150 ms; bulk partial failure; forwarding schedule stops with edge control down; a site manager editing a tenant-wide schedule or rule gets 403; sealed credential rotation rolls back; relocation cannot leak a password; usage exactly once; quote-upgrade-downgrade keep selection works and app_api writes to subscription_changes are denied; uplink check returns 409 uplink_insufficient with fix text; registry refuses unsupported claims.
- **Limitations:** Registry holds only simulator rows and untested badges. No hardware DVR/NVR. Historical NVR playback has no route. Billing is manual; plan prices illustrative. AI meters appear in P6. Edge replacement only in P8 (before: revoke, new pairing, reassign).
- **Deliverables:** Cameras, groups, schedules, registry, usage and subscription-change modules, admin fleet pages, sealing package, phase-5.md.
- **Complexity:** XL. Camera scope and metering are cross-cutting; many small UI surfaces.

### P6: AI engine, zones and event ingest

- **Objective:** Real detections from the cloud media pipeline: real inference on RTSP frames, zone intrusion and presence, event with provenance and snapshot, zone editor, honest module registry. No fake module can be enabled.
- **Core features:** 12-module registry; person and intrusion; YOLOX-Tiny hash-pinned (f32); leases with typed lease tokens, takeover and 15 min offline grace; polygon editor; presets; AI status; consent gate; snapshots through checksum-bound evidence slots; ingest; object store; module release evidence (WP 6.5b: manifest, labels, evaluation rows, `aiv ai release`). Gaps: A B11.1,2,4,5,7,10,11,M1,M6; B12.1,2,3,5,6,7,9; B13.1-5,7,8,11,13; B10/11.S; M B8-02, B16-01,02,04; O B10-5, B14-1, B2/B19-EVT; F B11-1, B12-1,3,4; S B2.6-11; X B19-16.
- **Completion features:** Entry/exit, line crossing (only if its L1 gate passes), tracking requirements, camera profiles, licence lineage, revision restore, four-level settings, AI schedules, meters, worker metrics, GPU selection scaffolding, admin AI incl. rollout list and rollback-to-previous model. Shadow and canary DEFERRED(P10). Gaps: A B11.3,6,8,M12, B12.4,8, B13.6,10, B11/13.N; S B3.5, B18.2; O B10-11, B10-12; F B12-2; C B27.e.
- **Backend:** ai, events (ingest), evidence, consents modules; internal AI API (register without region, manifest, artifact, claim with region join and same-az preference, renew, release, runtime, events, frames) and POST /internal/v1/evidence/slots; PUT ai-layout with If-Match, revisions, module activate/deactivate; GET/POST consents (subject_key); evidence preview access; effective_module_status is a pure function; orphan closure job (suspended until 90 s after internal recovery); MediaRevocation on AI triggers; `aiv ai release` shares the admin release service (WP 6.5b).
- **Frontend:** Module catalog with no control on planned/unavailable cards, activation and event_evidence consent dialogs, zone editor (SVG 1000 x 1000/DAR, keyboard, undo, If-Match merge, coordinate table), rule form with schedule, AI status and benchmark 'not measured' cells; single-camera overlay; event toast via SSE. Event list waits for P7.
- **Database:** 0010 snapshots, video_clips (claim_deadline), retention_policies; 0011 module and model catalog, rollouts (one seeded full row), workers (region, last_report_seq, camera_set_hash), tenant_ai_modules (consent_kind ai_use composite FK), defaults, configurations, zones, rules, revisions, leases, runtime; 0012 events, event_actions, event_evidence. DEFINER_ACCESS policies for ai_claim. CHECK chain available to released to evaluations; no legal_hold, no biometric fields.
- **Edge:** None. Until WP 5.6 merges every edge is delegated and edge_allow_* is ignored; afterwards AI lease claim returns 409 edge_policy_denied when local permission is off.
- **Media:** ai tickets on private RTSP, reader counts within max_readers (one reserved when ai_enabled), egress budgets; no second recorder session. Optional extra AI read uses the same forwarded profile.
- **AI:** Decode (PyAV), sampler, mailbox, OpenVINO/ORT backend chosen by benchmark (f32), tracker, FSM, cooldown, dedup, resume; 20 warm-ups and golden assert; frame age drop 2 s; spool 500 MB/24 h; offline grace 15 min on transport error or 5xx, stop on 409; runtime POST 15 s (runtime row on change or 60 s); model_invalid metric; presets per model version; labels precede model output (T-AI-38).
- **Security:** Per-worker service accounts with owner-set region; lease+jwt (typ, aud internal, purpose, sub = account); event accepted on current fence before exp, advanced fence needs triggered_at <= lx+5 s; source_key dedupe, tenant never from body, non-biometric guard and denylist, evidence slots bound to checksum, size and If-None-Match at tenant-prefixed random keys, evidence URLs 5 min, jurisdiction module gate on the site row, approval blocked while hash_origin=mirror; MediaRevocation for AI readers.
- **Dependencies:** G4-core and P0-4 (P6 creates 0010-0012 itself). G5-core only for camera enable in the M1-SIM run. 0014 for AI meters. Owner: extra clips (line crossing, sealed split).
- **Tests:** T-AI-01..39, 41 (24, 37 partial), T-AI-42 with 0014, T-AI-45; T-MEDIA-03, 43, 44, 47; T-SEC-43, 47, 56, 58; T-EVT-05, 15, 17; T-SAAS-28; T-FE-16, 18..22, 41; T-SCL-12..14, 39..41, 63. T-AI-40 DEFERRED(P10).
- **Acceptance, core gate:** RTSP, edge, cloud, worker: labelled clip gives the labelled intrusion events with model sha equal to manifest, counters rising, snapshot hash match; person_detection 1.0.0 and restricted_zone_intrusion 1.0.0 released from WP 6.5b evaluation rows (INDICATIVE when N < 20); empty scene 0 and zeroed-weights worker refuses; 10 non-available modules (9 if line_crossing released) 409 on every path; wrong-tenant, wrong-region, wrong-purpose or stale lease rejected; consent missing gives evidence none.
- **Acceptance, full gate:** Line crossing released only with >= 8 GT crossings else stays planned; entry/exit vectors pass; takeover <= 35 s in the same az (cross-az claim after 30 s unclaimed), adopt window 85 s, orphan close 90 s; 20 s and 5 min internal outages lose no events; partitioned worker superseded and its events rejected; revision restore; settings sources shown; meters exactly once; INDICATIVE label when N < 20; no accuracy wording in UI.
- **Limitations:** 1-2 cameras, 2 approved clips (4 more need approval), CPU only, f32 only, no field accuracy. Fire, smoke, fall unavailable; PPE, vehicle, loitering, crowd planned (P10). Rollout shadow/canary DEFERRED(P10).
- **Deliverables:** AI engine, module/model registry, zone editor, AI and event-ingest backend, bench JSON, eval manifest, labels and evaluation rows with release evidence (WP 6.5b), phase-6.md.
- **Complexity:** XL. Real inference, fencing and geometry parity (TS and Python) are the hard parts.

### P7: Events, evidence, notifications, reports

- **Objective:** Act on detections. First package closes the M1-SIM chain (event list + in-app alert). Completion adds clips, lifecycle, exports, notification channels, retention, reports, invoices and customer support.
- **Core features:** Event list and detail with date, site, camera, module, severity, status filters; snapshot view; in-app notification with UNIQUE dedupe and SSE; outbox audience (scope, member, tenant) and scope filter at fan-out and delivery; bell and inbox; delayed flag. Gaps: O B14-2 (snapshot ref), B14-5, B15-2, B2/B19-EVT; M B16-02; F B14-1 (moved from P6), B15-1; X B19-16.
- **Completion features:** Lifecycle, history, storm, clips (F17 first), exports built by the backend worker, retention with the erasure queue, email, rules, escalation, deliveries, reports, renewal, invoices, tickets with typed refs. Web push PROVIDER-DEPENDENT(P9). Gaps: S B2.12-14,21, B3.2,8, B17.3,4,5,6; M B9B-01..04, B9C-04,11,13, B16-03; A B11.9, B13.12; O B14-2,3,4,6,7,8, B15-1,3,6-13, B25-R; X B19-13, B21-04,07, B22-04; F B15-2,3, B16-1, B25-10; C B27.n.
- **Backend:** events, notifications, evidence, exports, reports, billing(invoices, dunning), support modules; SPI NotificationProvider with in_app, email (smtp, file sink) and sms/whatsapp sandbox recording not_configured (web push PROVIDER-DEPENDENT(P9)); escalation and cooldown queues; export worker builds every kind and signs the manifest (D-068); erasure queue (app_eraser, S3 eraser key) for evidence expiry and customer delete (D-222); renewal and dunning jobs with breaker; ticket API with typed support_ticket_refs.
- **Frontend:** Events list/detail with ActionTimeline and evidence states, NotificationCenter; completion: gallery, export jobs, PreferenceMatrix (web push shown Planned), RuleEditor, DeliveryLog, reports, invoices and payments tables, tickets with shared refs. Pending channels show text, no toggle.
- **Database:** 0013 notifications (end of M1-SIM chain). 0015 export_jobs, camera_daily_stats, retention_caps, retention pending columns. 0016 providers, settings, preferences, rules, escalations, deliveries, attempts (no push table). 0017 invoices, lines, payments (partial uniques), sequences, billing_email_verify with billing.verify_billing_email. 0018 support tickets, messages, support_ticket_refs.
- **Edge:** None.
- **Media:** rec_mode buffer: F17 first (300 adds, MediaMTX kill with 300 paths restores record <= 15 s); agent hot-adds record path when a camera needs clips and re-adds all within 10 s after restart, purge on disable/revoke; clip window [max(start-pre, trig-30 s), trig+post] <= 60 s, claim_deadline = triggered_at + buffer_min - 5 min (min 4 min), partial flagged; clip upload through evidence slots; deletion through the erasure queue; ledger of downloads. The agent has no export role.
- **AI:** fp_policy, reason_code feedback and /ai/quality suggestions (never auto-applied); ai.close_orphans interplay with event end.
- **Security:** Scope rechecked at mint, redeem and send; signed URLs 5 min, one audit row per batch; member-id recipients only; outbox audience per topic; CSV formula escaping; SMTP TLS verified; secret_ref only; exports built by the backend worker in REPEATABLE READ from DB rows, every object re-hashed, manifest + ES256 JWS (manifest key purpose); erasure only by app_eraser and the S3 eraser key; cross-tenant cases for every export and delivery.
- **Dependencies:** G6-core. SMTP sender (owner, file sink until then), 0014 usage tables for invoices, billing policy approval, sender domain, plan seller data for real invoices.
- **Tests:** T-EVT-18..33, 38..42, 44..47; T-MEDIA-12, 23..25, 32, 40, 42, 46; T-SAAS-17, 19..23, 30, 31; T-SEC-09, 19, 58 (expiry erasure); T-FE-23..25, 28, 30; T-SCL-15, 16, 21, 35, 42..44, 66. T-EVT-34..37 and T-FE-26 move to P9 (web push, PROVIDER-DEPENDENT).
- **Acceptance, core gate:** T-SCL-21 (M1-SIM): signup to in-app alert in one run with no seeded tenant rows (allowed platform seed only); alert visible <= 5 s after event commit (L1); list filters and scope modes green (no existence oracle); notification and SSE isolation by camera and audience; snapshot preview audited.
- **Acceptance, full gate:** Clip duration within 1 s or flagged partial, claim_deadline per row; dedupe, cooldown, ack-stops-escalation; delivery accepted vs delivered wording; SMS/WhatsApp never show delivered; export rescoped, re-hashed and expires; expiry leaves zero object versions; uptime formula matches oracle; invoice numbering gapless; tickets private; reports honest below 90 % coverage.
- **Limitations:** Real mail, SMS and WhatsApp are PROVIDER-DEPENDENT; web push PROVIDER-DEPENDENT(P9). PDF invoices and provider payments later. Clip loss within the buffer window is possible (node_lost, buffer_expired). Continuous recording absent.
- **Deliverables:** Events, notifications, evidence, export, reports, invoicing and ticket modules, M1-SIM evidence bundle and tag m1-sim, phase-7.md.
- **Complexity:** XL by volume; core slice is S/M, completion is long.

### P8: Security, reliability, observability and edge lifecycle

- **Objective:** Harden and measure what exists: support grants, MFA, custom roles, export/closure, edge update and proxy, backups, fault matrix, load at PC scale, deployment files; final acceptance of the 20 PoC items with capped statuses.
- **Core features:** G8-core safety set on the release candidate: route x principal and media-surface leak matrix, MediaRevocation and denylist (incl. AI triggers and the 900 s stale bound), rate limits, secret and header checks, rotation overlap, truthful health, AC1-AC20 run with max_status caps (simulated[] caps at PASS-SIMULATED). Gaps: X B19-11, B19-16; E B6-1, B6-17; M B8-09; C B32.12, A20.
- **Completion features:** Grants (support_grant_cameras, withdraw, typed ref open), MFA, roles, closure (legal_order guard, no purge hold), tenant purge on the erasure queue with {pre, deleted, post} certificate, replay ledger and restore fence, errors, costs, edge updates (trust_bundle, update_only, N-1 state.db), edge replacement (D-229), proxy, CONNECT, F18/F19 if not run in P4, diagnosis, packaging, backup, metrics, capacity. Gaps: S B2.17a,b, B2.20, B3.6,7,9,11, B18.4; E B5-2,3,5,7,9-11,14, B6-3,5,7,8,11,15,18,20-22; M B8-08,11,15, B16-03; O B22-N; X B19-01,12,14,15,17,18, B20-01,04,07-10, B21-03..08, B22-02..07; F B17-1,3, B2-3,4, B3-2, B25-13, B22-1; C B27.a-d,f,h,k,l, A-MT10.
- **Backend:** support grants with definer checks (cameras table, cross_border derived from admin country, withdraw) and platform.support_open_ref; TOTP; custom roles with the scope_incompatible rule; privacy profiles; compliance summary; tenant purge on the erasure queue with replay_ledger; restore gate; account recovery; error_groups, cost_rates; jobs admin definers; key and service-account rotation; backup_runs; edge-releases (binary, trust_bundle), keys rotate, bandwidth-sink, deregister; edge replacement; client-reports sink.
- **Frontend:** GrantRequestCard, SupportViewingBanner, watermarked support player, security settings (MFA, sessions, policy), RoleEditor, ExportCard, ClosureWizard, access log, compat editor, admin system pages (health, errors, jobs, deliveries, capacity), support queue, /billing screens close T-FE-32.
- **Database:** 0019 support_grants (consent_kind, no channel_ids), support_grant_cameras and definer functions incl. support_open_ref; 0020 custom_roles, user_totp, recovery codes, site_privacy_profiles, rotation columns (rotate_required); 0021 tenant_purges ({pre, deleted, post}), account_recoveries, replay_ledger, cost_rates, backup_runs (restore_fence_at), error_groups, audit.expire_closed_chain; 0022 edge_releases (kind binary|trust_bundle), pairing replaces_device_id and key-rotation columns.
- **Edge:** Signed update manifest verify, A/B pointer, health gate and rollback with test key (additive N/N-1 state.db, rollback keeps the live file); trust_bundle releases and update_only mode; proxy resolution and CONNECT control; MediaRelay CONNECT; TLS inspection detection per host; replacement edge side (pending_verification); LAN/firewall/DHCP/clock diagnosis tree; key rotation; bandwidth test; operators pipe; service, PyInstaller, Inno and systemd scripts; uninstall wipe.
- **Media:** F18/F19 (8 and 16 streams) if not run in P4; F20 CONNECT relay against simulated proxy; F21 RTSP-in-WSS spike; two local nodes drain and failover functional test; quality charts (T-MEDIA-10b); QoE; rollup verification; 15-min 4-stream soak, chaos on MediaMTX/agent/hook.
- **AI:** Worker-kill and back-pressure tests, admin worker view, rollback-to-previous model; shadow, canary and ai_quality_daily DEFERRED(P10).
- **Security:** Threat model with 12 boundaries, header/CSP snapshot, rotation of every key class (revocation key certified by an offline update key), age-encrypted dump and weekly scratch restore with audit verify, replay_ledger replay and restore fence (T-SEC-55), app_eraser and S3 eraser key only in the erasure worker, SBOM and licence gate, cross-border consent derived from admin_users.country, no break-glass, migration and dependency audit.
- **Dependencies:** G2..G7-full. Owner: support policy, update-key custody, plan to add age binary and CI runner (approval), update-policy default, recovery procedure.
- **Tests:** T-SAAS-11, 32..45; T-SEC-02, 16..18, 20..24, 28..31, 37, 40, 41, 44..46, 48..52, 55, 58 (replicas); T-EDGE-08..15, 18..20, 22, 23, 28, 31, 32, 35, 36, 56, 62, 64 (T-EDGE-12, 19 only if F18/F19 run here); T-MEDIA-10b, 13, 15, 20, 45; T-EVT-48; T-FE-32, 34..37, 42; T-SCL-24, 25, 29, 45, 47..49, 51, 64, 65. T-AI-40 DEFERRED(P10).
- **Acceptance, core gate:** T-SEC-05, 06, 15, 16, 26, 27 and T-SEC-48 green on one commit; every open door is closed or labelled; isolation red blocks; AC1-AC20 emit only capped statuses (simulated[] caps PASS-SIMULATED); no hardcoded secret; D-003 statuses verified by max_status.py.
- **Acceptance, full gate:** Support grant full cycle and 5 s kick, 403 grant_inactive without an active grant; export and purge leave no residue ({pre, deleted, post} per table, zero versions and markers in primary and replica) and restore replays the ledger and applies the fence; backup restore passes catalog, audit and 50-object hash checks; update corpus rejected, rollback keeps the live state.db, update_only recovers after a trust_bundle; 1000-tenant query plans within budget; capacity page labels estimates; 10-tenant functional load green.
- **Limitations:** No Docker, CI, cloud, Windows service or signing proof here (AWAITING-CI/HARDWARE/CLOUD). Two-node test is functional, not scale. Real proxies, MITM, recorder and 72 h soak are P9. Update signing uses a test key.
- **Deliverables:** Hardening tests, deployment and CI files, edge packaging scripts, backup/restore tooling, acceptance evidence for AC1-20, capacity page, phase-8.md, RISK register update.
- **Complexity:** XL. Largest completion phase; split into six independent lanes of work.

### P9: Real hardware and remote network

- **Objective:** Replace simulation with dated evidence: real recorders (L2), real network between site and cloud (L3), single-node L4-A/B/C measurements. Nothing here can be proven on the development PC.
- **Core features:** M1-REAL (G9-core): real recorder, edge PC on another network than the VM, remote browser, real inference, event, snapshot, alert. One Hikvision- or Dahua-family and one ONVIF recorder: real discovery, sign-in, channels, main/sub, restart, session limit, two live channels; pilot VM with DNS, TLS and 443 SNI; second-network playback, outbound-only, ISP cut recovery; Windows service with autostart. WP 9.0 opportunistic smoke from G4-core. Gaps: C B26.L2, B26.L2b, B26.L3, A20; E B26; X B20-03, B20-04, B20-05.
- **Completion features:** TP-DVR, TP-NVR, VLAN and proxy labs, code signing and signed updates, Linux install, H.265 and NVR facts, NVR playback validation, PITR, provider matrix, ObjectStore contract suite on the chosen provider, site AI evaluation, L4-A/B/C, cost refresh, supported RTT/loss envelope per region (D-235), deploy gate against the oldest supported trust bundle, web push (PROVIDER-DEPENDENT: VAPID, trusted origin, push table in 0023). Gaps: E B4-1,2, B5-3, B6-7, B6-16, B6-18, B6-22; M B8-11 (WSS), B8-12, B8-14, B9A-01,02; A B13.F; X B19-15, B20-02, B20-10; C B26.L4, B27.a,d,e,i, A-P9.
- **Backend:** Region and node configuration, node hostnames <node>-<region>.ingest/media, measured capacity fields (capacity_source=measured), admin test-run upload, provider decision record. 0023 NVR facts columns only.
- **Frontend:** Compatibility evidence upload, diagnostics wording fixes from real sites, 'Reported by recorder' panel, real device and browser checks (iOS, Android, Safari, Firefox); push opt-in with pre-prompt only if web push is built.
- **Database:** 0023 recorder local_recording columns, playback notes, app.push_subscriptions (web push); compat and test-run evidence rows, ai_gpu_ms first rows. Backups on pgBackRest >= 2.60.1 with two repos and archive_timeout 60 on the VM.
- **Edge:** Signed installer (OV, RFC3161), admin PC service install, DPAPI virtual account, VLAN/dual NIC, NVR PoE isolation, DVR coax, real proxy and TLS-inspection, soak 72 h, Linux systemd run; NTLM/Negotiate/SOCKS stay DEFERRED.
- **Media:** HAProxy SNI passthrough with PROXY protocol to MediaMTX and Caddy, real ICE UDP/TCP, netem loss/RTT table, first SRT decision data, H.265 and smart-codec behaviour, WSS relay if F21 passed.
- **AI:** >= 24 consented camera-hours over >= 3 scenes, day/night split; field precision/recall with Wilson CI; threshold presets calibrated; main-stream-for-AI resolution decision input. No AI accuracy wording before this.
- **Security:** Network appliance egress rule, real client IP through HAProxy, certificate renewal drill with file-watch reload, deploy gate verifying every api, ingest and dl chain against the oldest supported trust bundle, PITR drill, pen-test scoping, two custodians for backup keys, on-call contact.
- **Dependencies:** Owner hardware + G4-core (WP 9.0, 9.1), admin Windows PC, cloud VM and domain, second network, code-signing certificate, provider choice, rented L4 hosts (list about 25 USD), consented footage; VAPID and trusted origin for web push.
- **Tests:** M1-REAL; T-SCL-01..03, 05..08, 10, 11, 17, 21 (real), 27, 28, 30, 33, 34, 70..72; T-EDGE-26, 30, 33, 50..53, 55; T-MEDIA-07, 17, 19; T-SEC-14, 25, 32..34; T-AI-43; T-EVT-34..37, T-FE-26 (web push); T-FE real-device subset.
- **Acceptance, core gate:** M1-REAL passes in one dated run (L2+L3); one real recorder passes T-SCL-01, 02, 05..08 with a dated run.json; remote browser on a second network plays live (T-SCL-11) with outbound-only edge; ISP cut recovers without manual action; service starts on boot; statuses written as PASS-REAL only with evidence.
- **Acceptance, full gate:** >= 3 recorder families dated; 72 h soak; session-limit and restart per model; L4-A/B/C results stored and caps replace estimates; T-SEC-34 single-VM deploy; certificates, PITR and proxy labs recorded; registry rows reflect exact firmware.
- **Limitations:** Only listed firmware is supported. Single region, single VM or rented hosts; no fleet or multi-region claim. GPU rates known only for hosts actually rented. No legal compliance claim.
- **Deliverables:** Hardware run evidence, M1-REAL bundle, RISK_AND_COMPATIBILITY update, signed pilot installer, measured capacity model, deployment runbook, phase-9.md.
- **Complexity:** L in code, long in lead time; depends on owner-supplied equipment.

### P10: Commercial features

- **Objective:** Sellable extras on designed integration points, each off by default: continuous cloud recording, payment provider, SMS/WhatsApp, API email, further AI modules, GPU decode path and on-demand forwarding.
- **Core features:** Continuous recording: per-camera enable (default off), plan and consent gate, schedules, 60 s fMP4 segments, storage estimate, quota behaviour, health and gaps, auto-delete, timeline VOD, search, export, usage, NVR vs cloud distinction. Gaps: M B8-03 (recorded plane), B9B-03 (rebuild), B9C-01..13; S B18.3; O B10-6; F B9-1, B9-2; C B27.f.
- **Completion features:** Payment provider with hosted checkout and webhook inbox, real invoices PDF, API email with bounces, SMS and WhatsApp, contact points, optional webhook channel, WebAuthn, tenant geo-fence, NVR historical playback per model, loitering/crowd/vehicle/PPE modules, NVDEC batching, on-demand forwarding, company add, AI shadow and canary rollout with shadow-reports and ai_quality_daily (needs >= 20 real cameras). Gaps: S B17.9; A B11.M8-9, M2,3,7,11, M4,5,10, B13.9; O B15-3,4,5; M B9A-02; C B27.e, B28.d.
- **Backend:** recordings (upload-slots, complete, timeline, days, search, playback sessions, clips, export ranges built in the backend worker with pure-Python fmp4.py); billing webhook /api/v1/webhooks/billing/{provider} with raw-body signature, inbox and re-fetch (one of two CSRF exemptions, with header-only client-reports); provider adapters; OTP and opt-out; HistoricalPlayback SPI.
- **Frontend:** /recordings timeline with tracks, gaps, retention shading and sync, /settings/recording, estimate and quota meters, invoices and checkout redirect, contact-point OTP, module cards when released. /recordings absent without entitlement.
- **Database:** 0024 recording_configs (consent_kind continuous_recording, composite consent FK incl. site_id), recording_segments, recording_days, grant scope_recording, retention recording columns, platform.ai_quality_daily; 0025 provider_events, contact_points, provider_callbacks; plan price items and payments rows for real money.
- **Edge:** On-demand publish and main/sub switch option (data-driven), NVR historical retrieval behind evidence; no recorder write.
- **Media:** Agent segmenter (MediaMTX fMP4 60 s), signed PUT per object, 24 h spool, idempotent (stream, run, seq), VOD playlist with byte ranges and discontinuity per file, 60 s segment URLs rechecked against session, scope and window; clip rebuild from segments.
- **AI:** Per-module candidates (crowd, loitering, vehicle first; PPE after consented data) released only with evaluation rows; bf16/int8 only as own evaluated variants; NVDEC + batched inference path; motion gate; optional cross-module schedules; shadow and canary rollouts with counts-only ai_quality_daily. Fire, smoke, fall remain unavailable.
- **Security:** Webhook signature over raw body, replay inbox, export audit, recording access through viewer_sessions.mode=playback with revocation, secrets by file/env only, consent kind continuous_recording and withdrawal <= 60 s, WebAuthn for admins and members.
- **Dependencies:** G9-core for build and sandbox; G11a-core before live payment keys, real SMS/WhatsApp sends and paid continuous recording (D-237); managed S3 buckets per region, payment, SMS (DLT, 10DLC), WhatsApp accounts, legal sign-off on recording notices and retention caps, owner prices.
- **Tests:** T-MEDIA-26..31, 33..39, 41, 49; T-FE-29; T-SAAS-24; T-EVT-43; T-SCL-36, 45; T-AI-40; T-AI per-module; webhook, OTP and callback negative tests; provider sandbox runs.
- **Acceptance, core gate:** Recording on for one camera by explicit, consented, paid choice (paid only after G11a-core); quota never exceeded by more than 1 segment; 80/95/110 % behaviour and delete_oldest never below 24 h; timeline and playback authorised per segment; billing failure never stops local CCTV; segment index exactly once.
- **Acceptance, full gate:** Payment sandbox pass with duplicate/unordered webhooks; SMS/WhatsApp in sandbox with callback replay and bad-signature refused; each extra AI module has own gate; NVDEC measured on rented GPU; on-demand forwarding saves measured bandwidth.
- **Limitations:** Every commercial integration is PROVIDER-DEPENDENT and stays labelled until credentials exist; live money, real sends and paid recording wait for G11a-core. No scale claim. 24 h soak and object-store soak need cloud hosts. Attribute search deferred.
- **Deliverables:** Recording subsystem, payment and messaging adapters, extra modules with evidence, priced SKUs from measured cost, RECORDING_ARCHITECTURE as-built, phase-10.md.
- **Complexity:** XL, mostly in recording and provider work; each adapter ships separately.

### P11a: Staging and one-region production baseline

- **Objective:** Before any live revenue: staging and one-region production with separate accounts, deploy with approvals and image rollback, managed secrets, PITR, alerting and an independent pen test. Depends on G9-core.
- **Core features:** Isolated staging and production accounts, rolling deploy with approvals and image rollback, managed secrets (KMS or OpenBao), PITR, monitoring and alerting stack, DR runbook with drill, audit anchors with Object Lock, security incident record, independent pen test. Gaps: X B20-01, B20-05, B20-06, B20-07, B20-08, B20-09, B20-10, B19-12; C B27.g.
- **Completion features:** HA PostgreSQL failover drill, login-pair DB credential rotation (app_api_a/b), key rotation drills, signed images and SBOM, two-person DB login drill, update rings and cohort rollout, status page and incident banner.
- **Backend:** Migration job in the pipeline, deploy health gates, security incident record with regulator clocks, login-pair rotation app_api_a/b.
- **Frontend:** Status page and incident banner; no multi-region control.
- **Database:** 0026 audit.anchors, security_incidents; PITR to the RPO proposal; managed PG >= 18.7 or self-host.
- **Edge:** Production dl host and signed releases only; update rings, cohort rollout and release hold-back.
- **Media:** Production media node per region with its own public hostname; no load balancer or NAT in the media path.
- **AI:** Production AI workers with owner-set region; no GPU pool claim.
- **Security:** Independent pen test, secrets in KMS or OpenBao, CI OIDC, signed images and SBOM, key and DB credential rotation drills, Object Lock audit anchors, two-person DB login drill, backup in the same jurisdiction.
- **Dependencies:** G9-core; staging and production accounts, managed PG >= 18.7 or self-host, provider contract, pen-test vendor, counsel decisions.
- **Tests:** T-SCL-48, 49; T-SEC-35, 39, 41; SCY-05 (staging), OPS-06 (PITR, failover, rollback); DR-1..4, DR-6, DR-7 runbooks.
- **Acceptance, core gate:** Staging deploy and rollback rehearsal; PITR restore within the proposed RPO/RTO; secrets from managed store; audit anchor verified off-DB; deploy rolls forward expand/contract; no cross-tenant finding in pen test. Live payment keys, real SMS/WhatsApp sends and paid recording are enabled only after this gate.
- **Acceptance, full gate:** HA failover inside the proposed RTO; credential rotation drills recorded; RPO/RTO measured and documented.
- **Limitations:** One region; no fleet, multi-region or S1000 claim. Compliance stays 'designed, pending counsel'. UAE and unresearched countries blocked.
- **Deliverables:** Staging and production IaC/compose/runbooks, DR evidence, updated CLOUD_DEPLOYMENT_DESIGN and OBSERVABILITY_AND_DISASTER_RECOVERY as-built, phase-11a.md.
- **Complexity:** L-XL. Cloud operations and 24/7 readiness; needs people beyond agents.

### P11b: Fleet scale, partitions and cells

- **Objective:** Prove scale on the production baseline and prepare cells for more regions without claiming multi-region readiness.
- **Core features:** Two-node media and AI pools, drains and rehome by epoch++ (p95 <= 120 s from node kill, <= 30 s from down decision), L4-D/E fleet tests, PgBouncer, Valkey, partitions and lease-per-worker at their documented triggers. Gaps: C A-scale, B26.L4 (D-E).
- **Completion features:** Read replicas, second-region cell (signed mapping file), SRT and TURNS if data says so, cost attribution of shared pools, tenant region-move runbook, bandwidth sink beside each ingest region. Gaps: M B8-11 (SRT), B8-15; X B20-11, B21-02; C B28.d, A-P9, A-MT10.
- **Backend:** Multi-replica API with least-conn, drain and rehome by epoch++, advisory locks, region routing hooks for cells, cost_allocations.
- **Frontend:** Region-aware links, admin capacity and drain pages with measured values; no multi-region control.
- **Database:** 0026 cost_allocations, ai_workers lease columns, events partitions at 30M rows, segment manifests at 30M rows; PgBouncer transaction mode over 100 client connections with LISTEN and migrations direct.
- **Edge:** Bandwidth sink beside each ingest region; optional cell prefix parser already shipped in P3.
- **Media:** Node drain and failover with measured rehome p95 <= 120 s from node kill (<= 30 s from down decision), per-node public hostnames, AZ affinity, maxReaders via read replicas, SRT listener only if enabled after data, CDN for recordings optional.
- **AI:** GPU pool with batched inference, AZ-aware claims (same az first, cross-az after 30 s), worker autoscale on queue age, T-AI-44 throughput; fenced lease-per-worker at the 200/s trigger.
- **Security:** Isolation suite during load, hourly chaos, privacy-legal sign-off per new country, backups in the same jurisdiction per cell.
- **Dependencies:** G11a-core, P9/P10 evidence, budget for L4 (about 250 USD list), counsel decisions.
- **Tests:** T-SCL-50, 73, 74; T-SEC-36; T-AI-44; T-MEDIA-20 scaled; L4-D/E campaign; DR-5; chaos hourly; isolation suite during load.
- **Acceptance, core gate:** Node loss rehomed p95 <= 120 s from node kill and <= 30 s from the down decision; drain moves all streams with gap <= 15 s; PgBouncer, Valkey and partitions only when their triggers fire, each with its own test.
- **Acceptance, full gate:** S100 profile (100 tenants, 1,000 streams, 500 AI cameras) runs 72 h at 30 % headroom; second region stays labelled not-ready unless its own run passes; S1000 not claimed.
- **Limitations:** No multi-region or S1000 claim without its own run. Costs are measured only for hosts used.
- **Deliverables:** Scale report, SLO dashboards, updated SCALABILITY_PLAN as-built, phase-11b.md.
- **Complexity:** XL. Real infrastructure budget; needs people beyond agents.

## 4. Work packages

Full table with owned paths, gate commands and state: [WORKPACKAGES.md](delivery/WORKPACKAGES.md).

| WP | Phase | Goal | Depends on |
|---|---|---|---|
| 0.0 | P0 core | Repo skeleton, git init, branch, aiv CLI, heavy lock, uv/pnpm workspace files | none |
| 0.1 | P0 core | Owner download approval, bootstrap with sha256, toolchain lock and manifest | 0.0 |
| 0.2 | P0 core (8 docs, gates.yaml, GAP_MATRIX, REVIEW_LOG); rest G0-full | Documents v0: 8 core in G0-core (README, PROJECT_STATUS, CHANGELOG, MASTER_ARCHITECTURE, DEVELOPMENT_ROADMAP, DECISIONS_LOG D-001..D-239, RISK register, WORKPACKAGES), the rest (30 + DEPLOYMENT_GUIDE, TROUBLESHOOTING + 3 pointers) G0-full; ADR stubs; docs/delivery/gates.yaml; GAP_MATRIX consolidation (unique <area>-<ref> ids, aliases, phase/core from gates.yaml, dead-name check) and REVIEW_LOG before owner approval; acceptance matrix; A + ORC | 0.0 |
| 0.3 | P0 core | Spikes P0-1 (+ definer-without-policy and NULL-CHECK proofs), P0-2, P0-3, P0-6 (+ rtt250 case), P0-4 (synthetic frames only), P0-8 M1 footprint on Profile M, one at a time; spike JSON and ADRs; C | 0.1 |
| 0.4 | P0 core | P0-5 Next build RAM (core); P0-7 service worker under dev CA, recorded fact only (full); B | 0.1 |
| 0.5 | P0 full | Capacity model (f32 AI default, bf16 sensitivity row, 5 node budgets, L/E/M tags), external needs sheet, extra-download request; A | 0.2 |
| 1.0 | P1 core | Contract freeze: ids, enums, errors, permissions, entitlements, timings, envelopes, typed tickets and tokens (typ, aud, purpose), schedule, geometry vectors (incl. GOP 10.0 s boundary); api_catalogue.yaml with x-core, x-reauth, x-profile and x-secret-response; all P1-P8 deps and lockfiles; ORC | G0-core |
| 1.1 | P1 core | Migrations 0001-0004, backend core and infra, RLS base, DEFINER_ACCESS generator, eraser policies and app_eraser role, erasure class per table, jobs/outbox (audience), audit (actor_labels), catalog meta-tests and ISO-16; A | 1.0 |
| 1.2 | P1 core | Two Next shells, tokens, ui kit, api-client codegen, page registry, QueryBoundary, mapApiError; B | 1.0 |
| 1.3 | P1 core | Profiles and certs, Caddy dev, repo tests, package skeletons for edge, agent, AI, simulators, Stack fixture; C | 1.0 |
| 1.4 | P1 full | Keyring, migration_lint, request ids, header set, audit coverage map, metrics hooks; A | 1.1 |
| 1.5 | P1 full | i18n pseudo/RTL, responsive codes, axe harness, CI and Docker/Compose skeletons; B (frontend), C (CI files) | 1.2, 1.3 |
| 2.1 | P2 core | Migrations 0005-0006, identity, users, sessions, registration without password (D-223), registration_complete, session_resolve v1, RBAC, AccessScope, step-up reauth API (sessions.reauth_at, /auth/reauth, TOTP when enrolled), REAUTH_OPS from x-reauth, x-profile gate, x-secret-response idempotency, SSE with outbox audience; A | 1.1 |
| 2.2 | P2 core | Tenancy, companies, sites (country, subdivision), entitlements, recompute_profile, home_region at signup, suspend/reactivate API, platform auth with TOTP, admin reauth, admin_tokens activation and reset_totp with second-owner approval, `aiv admin bootstrap`, platform idempotency, service-account CLI with region, tenant read; C | 1.1, needs 2.1 migrations merged first |
| 2.3 | P2 core | Web auth (register, complete, verify, login), sites, company, session, SSE leader, ReauthDialog; admin UI moves to 2.5; B | 2.1 contract |
| 2.4 | P2 core | Isolation matrix harness over all ASGI routes and AccessScope modes; ISO-18 two-tenant user canary; TEN-04 generated from x-profile; ORC | 2.1, 2.2 |
| 2.5 | P2 full | Invitations, reset, suspend/reactivate UI, settings registry, plan versions, legal acceptance; admin screens (login/TOTP, tenants, admins, audit, config); A and C, then B screens | 2.4 |
| 3.1 | P3 core | Migrations 0007-0008, edge gateway WS (modules/gateway), pairing (policy_mode delegated only until 5.6; no replaces_edge_id before P8), device tokens (dt+jwt), commands, desired/reported state, recorders and channels API (partial UNIQUE channel_key), revoke with signed RevocationNotice; A | G2-core |
| 3.2 | P3 core | Edge core, identity, control client, DPAPI store, target policy, diag codes, logs, WS backoff by cause; acceptance adds the PyInstaller one-folder smoke (import, DPAPI, MediaMTX child) recorded as a spike result; C | 1.0 |
| 3.3 | P3 core | Simulators: mock NVR facade, ISAPI, ONVIF, WSD, 401, fault proxy (incl. rtt250 profile, which must realise 125 +- 10 ms one-way under in-order release: P0-6 finding, owner decision C-2); Dahua, 453 and video-loss move to 3.7; B (not the adapter author) | 1.0 |
| 3.4 | P3 core | Adapters SPI, onvif, hikvision, generic_rtsp, WS-Discovery, canary, breaker, stream test; C | 3.2, 3.3 |
| 3.5 | P3 core | Setup UI (policy_mode delegated only until 5.6), pairing dialog, onboarding wizard, /edge/pair CapabilityNotice (installer PLANNED(P8)), recorder/channel views; B | 3.1, 3.2, 3.3 |
| 3.6 | P3 core | Integration test_pair_discover_enumerate and offline truth; ORC | 3.1-3.5 |
| 3.7 | P3 full | dahua adapter; Dahua, 453 and video-loss simulators (moved from 3.3; simulator author is not the adapter author); diagnosis codes, watchdog, build_profile, DVR simulation, log bundle, edge-health admin; C, A, B by module | 3.6 |
| 4.0 | P4 core | Entry spikes F0-F16 with ADRs (pump; F7 with 8 channels per recorder); F18/F19 only if P0-6 shows both native forward and FFmpeg fail the G4 recovery criterion; needs owner decisions C-4 (native forward UDP binds) and C-5 (the two mediamtx.exe firewall rules) first; C | G3-core |
| 4.1 | P4 core | Media agent: async hook (p99 <= 10 ms, PC 25 ms; ADR 0004 hook contract: deny with 401/403 and never 2xx for anything not allowed, token = password, protocol not used to tell RTSPS from RTSP, correlate id with the API's conns and sessions, revoke by kick + deny), typed tickets, deny matrix, per-(ip,path) failure bucket, reconcile, kick and 900 s stale kick, status with coalesced writes, codec gate with 4 s loopback probe, bitrate guard, record path re-add on MediaMTX restart; C | 4.0, 1.0 |
| 4.2 | P4 core | Migration 0009, streams, live, cameras(min), assignments with region FKs, tickets issuer, MediaRevocation with media_ack, status derivation, forwarding PATCH, viewer sessions returning gop_ms; A | G3-core |
| 4.3 | P4 core | Player package (WHEP, GOP-aware join/renew timeout max(8 s, gop_ms + 3 s), make-before-break renewal, stale), single-camera live page; B | 1.2, 4.2 contract |
| 4.4 | P4 core | Edge MediaMTX supervisor, native forward with dev-CA destFingerprint (P0-3a conditions, ADR 0004 fallback accepted as C-1: edge udpMaxPayloadSize >= largest RTP packet + 10, logLevel info wherever credentials are real), FFmpeg loopback ch_x_v pump, publish tickets in memory, redial guard (D-233), backoff by cause (D-230), byte-delta health; MediaRelay only per spike; C | 4.1 |
| 4.5 | P4 core | G4-core end-to-end: AC-02, AC-09, AC-10, AC-17 (incl. the exact rtt250 case re-measured on the chosen pump: owner decision C-2), AC-18, AC-19, AC-20, ISO-09..ISO-12 (WHEP), ISO-17, MED-01, MED-02 (WHEP), MED-05; fault matrix, revoke, wrong-tenant, offline truth; MED-08 not in G4-core; ORC | 4.1-4.4 |
| 4.6 | P4 full | HLS ladder, grid, stats panel, budgets; B | 4.5 |
| 4.7 | P4 full | Placement with 5 budgets at 70 % (failover fill to 90 %), stats endpoint, media-node read, residency check, suspend end to end; A | 4.5 |
| 4.8 | P4 full | Codec fixtures, session budget (D-129), multi-recorder isolation, benches B1-B3 (B3 through-MediaMTX restart); C | 4.5 |
| 5.1 | P5 core | Camera read model with provenance, PATCH, DELETE side effects (scope rows, group members, rule targets, AI pause, MediaRevocation; new id on re-enumeration), scope enforcement, plaintext scan; A | G4-core |
| 5.2 | P5 core | Cameras list/detail, forwarding UI, live links; B | 5.1 contract |
| 5.3 | P5 core | Edge desired apply, inventory push, secret-at-rest and WAL canary; C | G4-core |
| 5.4 | P5 full | 0014, usage metering and checkpoints, alerts, quotas, subscription changes and preview via definers (quote, confirm, cancel, apply); A | G5-core, M1-SIM tag |
| 5.5 | P5 full | Groups (access groups with re-auth), schedules and rules with the shared-object scope rule (D-228), override, bulk, search, compat registry, reassign, sealed credentials cloud side, uplink suitability check (D-235); A then C | 5.4 migration merged |
| 5.6 | P5 full | Edge sealing, rotation, relocation, local policy (enables policy_mode local), duplicate picture, probe report, single-flow uplink probe; C (replacement moves to 8.3) | 5.3 |
| 5.7 | P5 full | Screens: groups, schedules, bulk, cameras scope, sealed form, compat, usage, plan change, admin fleet pages; B | 5.4, 5.5 contracts |
| 6.0 | P6 core | AI contracts: geometry vectors, rule schemas, lease+jwt (aud internal, purpose, sub), evidence slot schema, module registry enums; ORC | G4-core |
| 6.1 | P6 core | 0010 object store (conditional PUT + checksum contract suite), evidence slots, snapshots, retention tables, versioned evidence erasure in worker --queue erasure (app_eraser, S3 eraser key), evidence preview access, consents API with subject_key; A | 6.0 |
| 6.2 | P6 core | Detector backends, model registry pull, decode, benchmark harness; C | 6.0, P0-4 |
| 6.3 | P6 core | 0011-0012 AI module catalog, configs, rules, leases (keep-alive, offline grace, 85 s adopt window, cross-az after 30 s), claims joined to home_region, AI definer policies, internal AI API, event ingest; A (after 6.1) | 6.1 |
| 6.4 | P6 core | Tracker, rule FSM, sampler, pipeline, lease client, spool, event and snapshot emit; C | 6.2, 6.3 contract |
| 6.5 | P6 core | zone-editor package, AI config, module catalog, consent dialogs; B | 6.0, 6.3 contract |
| 6.5b | P6 core | Module release evidence: dev/sealed/negative manifest, labels by agent B (no inference; label hash committed before inference), accuracy and latency ai_evaluations rows for person_detection 1.0.0 and restricted_zone_intrusion 1.0.0 (INDICATIVE when N < 20), `aiv ai release` through the admin release service; C + A | 6.2, 6.3 |
| 6.6 | P6 core | Real-inference acceptance T-AI-25/26, AIM-09a and G6-core; ORC | 6.1-6.5, 6.5b |
| 6.7 | P6 full | Entry/exit/line evaluators and AIM-09b, GPU selection, profiles, metrics, sealed-split eval; C | 6.6 |
| 6.8 | P6 full | Defaults/effective settings, revisions, AI meters, admin modules, licence and jurisdiction gates; A | 6.6, 5.4 |
| 6.9 | P6 full | Line tool, revisions UI, defaults UI, admin AI pages incl. module release UI; B | 6.8 contract |
| 7.1 | P7 core | 0013, event list/detail API, in-app notifications, SSE fan-out with audience (scope, member, tenant) and camera scope; A | G6-core |
| 7.2 | P7 core | Events list/detail UI, bell, inbox; B | 7.1 contract |
| 7.3 | P7 core | M1-SIM run T-SCL-21 (staged per D-012 if P0-8 failed), evidence bundle, tag m1-sim; ORC | 7.1, 7.2, G4-core..G6-core, G5-core |
| 7.4 | P7 full | Event lifecycle, history, storm, 0015 exports (sole owner: backend worker builds every kind and signs the manifest), retention with the erasure queue (app_eraser, S3 eraser key) for expiry and customer delete, reports; A | 7.3 |
| 7.5 | P7 full | F17 first (300 adds, MediaMTX kill with 300 paths), then clips: rec_mode buffer, extract, per-row claim_deadline, purge, media clip API; C | 7.3 |
| 7.6 | P7 full | 0016 notification SPI, email, rules, escalation, deliveries; web push PROVIDER-DEPENDENT(P9); A after 7.4 | 7.4 |
| 7.7 | P7 full | 0017-0018 invoices (manual payments tenant-keyed), billing_email_verify, dunning, tickets with typed refs, renewal jobs; A (after 7.6) | 7.6, 5.4 |
| 7.8 | P7 full | Screens: gallery, exports, preferences (web push shown Planned), rules, delivery log, reports, invoices, tickets with shared refs; B | 7.4, 7.6, 7.7 contracts |
| 8.0 | P8 core | Safety regression on release candidate, AC1-20 capped by max_status.py (simulated[] caps PASS-SIMULATED); ORC | G7-full |
| 8.1 | P8 full | 0019-0020 grants (support_grant_cameras, withdraw, cross_border derived, support_open_ref), MFA, custom roles (scope_incompatible), privacy profile, compliance, access log, edge replacement API (D-229); A | G7-full |
| 8.2 | P8 full | 0021 tenant_data export, tenant purge on the erasure queue with classification certificate {pre, deleted, post}, replay_ledger, restore fence, recovery, error groups, costs; A after 8.1 | 8.1 |
| 8.3 | P8 full | 0022 edge releases (binary, trust_bundle), key rotation, update A/B with N-1 state.db golden test, update_only mode, proxy CONNECT and relay, replacement edge side, diagnosis tree, bandwidth, service/installer scripts; C (A supplies API) | G7-full |
| 8.4 | P8 full | Fault/chaos, two local nodes, F18/F19 (8 and 16 streams) if not run in P4, F20/F21, soak, load B5/B6, 1000-tenant plans; AI shadow/canary DEFERRED(P10); C | 8.3 for relay |
| 8.5 | P8 full | Screens: grants, MFA, roles, export/closure, access log, admin system/support, capacity, billing close-out; B | 8.1, 8.2 contracts |
| 8.6 | P8 full | Backup with restore drill incl. T-SEC-55 restore fence, key rotation CLI, metrics/alerts, SBOM and licence gate, deployment, HAProxy and CI files; C/ORC | 8.1, 8.2 |
| 8.7 | P8 full | Final docs, PROJECT_STATUS, risk register, GAP_MATRIX and REVIEW_LOG refresh, 20-item evidence, owner review pack; ORC | 8.0-8.6 |
| 9.0 | P9 | Opportunistic smoke whenever hardware or a VM exists: AC-01, AC-05..AC-08, AC-11 once, run.json | G4-core + owner hardware or VM |
| 9.1 | P9 | Recorder lab runs TP-DVR, TP-NVR, session and restart evidence, compat rows; recorder side of M1-REAL | owner hardware + G4-core |
| 9.2 | P9 | Pilot VM, DNS, TLS, HAProxy, remote playback, netem, service install, signing, L4-A/B/C, site AI evaluation, M1-REAL run with 9.1, RTT/loss envelope per region, deploy gate against the oldest trust bundle | VM, domain, second network, certificate; 9.1 recorder for M1-REAL |
| 10.1 | P10 | Continuous recording backend, agent segmenter, timeline, quota (0024); A + C | G9-core, consent texts, buckets; paid recording only after G11a-core |
| 10.2 | P10 | Payment provider, SMS, WhatsApp, API email, webhooks (0025) | G9-core, provider credentials; live keys and real sends only after G11a-core |
| 10.3 | P10 | Extra AI modules, NVDEC path, motion gate, on-demand forwarding, AI shadow/canary rollout with ai_quality_daily (0024) | data, GPU host, >= 20 real cameras for shadow/canary |
| 11.1a | P11a | Staging and one-region production baseline: separate accounts, IaC, deploy with approvals and image rollback, managed secrets, PITR, alerting, audit anchors and incidents (0026), pen test; SCY-05 and OPS-06 (PITR, failover, rollback) | G9-core, accounts, pen-test vendor |
| 11.1b | P11b | Fleet scale: two-node media and AI pools, drains and rehome, PgBouncer, Valkey, partitions and lease-per-worker at triggers (0026), read replicas, cells, L4-D/E | G11a-core, budget |

## 5. Gap rows for brief section 28 (5)

#### SCALE-B28.a: Preserve Phases 0-8, extend to P9-P11b, 15 fields per phase

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P0 (● core gate of this phase)
- **Capability status:** PLANNED(P0)
- **Gap:** Phases 0-8 kept but listed builds and gates only; P9+ one line; P11 single phase.
- **Solution:** P0-P8 kept; P9 real hardware, P10 commercial, P11a staging and one-region production baseline before revenue, P11b fleet scale; each phase has all 15 fields; docs/phases/phase-N.md template headings checked by test.
- **Where (components, DB, API, UI):** DEVELOPMENT_ROADMAP, docs/phases; no table; no API; no UI
- **Acceptance tests:** T-SCL-55
- **External dependencies and risk:** None; scope may exceed the owner time box (sizes summed per gate, RK-03)

#### SCALE-B28.c: Keep the first complete connectivity milestone as the highest priority

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P0 (● core gate of this phase)
- **Capability status:** PLANNED(P0)
- **Gap:** Only phase order; all of P2/P3 would precede video and gates had no core/full split.
- **Solution:** Gn-core/Gn-full from api_catalogue x-core and gates.yaml (generated lists, mismatch test); no completion package while a core one is ready; isolation, revocation, TLS, secrets, step-up, truthful status always core.
- **Where (components, DB, API, UI):** docs/delivery/gates.yaml, contracts/api_catalogue.yaml, WORKPACKAGES.md; no table; no API; no UI
- **Acceptance tests:** gates.yaml repo test, T-SCL-21
- **External dependencies and risk:** None; core slices skipping tests (never-deferred set)

#### ORC-B28.f: Milestone chain signup to alert proven: M1-SIM locally, M1-REAL with hardware

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** G7-core (M1-SIM); G9-core (M1-REAL) (● core gate of this phase)
- **Capability status:** SIMULATED-ONLY(P7); HARDWARE-DEPENDENT(P9)
- **Gap:** Event, snapshot and alert sat in P7 and nothing separated a simulated chain from the brief's real one.
- **Solution:** M1-SIM = G0-core..G7-core + row M1-SIM (mock recorder, loopback; never called the brief milestone), staged on one DB if P0-8 fails; M1-REAL in G9-core: real recorder, edge on another network, remote browser, real inference, alert.
- **Where (components, DB, API, UI):** tests/acceptance, docs/evidence (M1-SIM, M1-REAL bundles); seeded rows limited per D-006; whole stack; whole customer app
- **Acceptance tests:** T-SCL-21, M1-SIM, M1-REAL, GOV-04
- **External dependencies and risk:** Owner hardware and VM for M1-REAL; RAM forces staged runs (RK-53)

#### SCALE-B28.d: Expensive features scheduled later with designed integration points

- **Status in first plan:** MISSING
- **Phase:** P10; P11a/P11b
- **Capability status:** DEFERRED(P10)
- **Gap:** Recording and payment were cut without phases or hooks.
- **Solution:** Integration points frozen: rec_mode and record path, reserved meters, recording tables 0024, payment SPI and webhook inbox, SMS/WhatsApp SPI sandbox; UI shows Planned with no control; live money and paid recording need G11a-core.
- **Where (components, DB, API, UI):** contracts, media agent, infra/billing, notify SPI; migrations 0024, 0025; P10 routes; nav Planned
- **Acceptance tests:** T-SCL-36, T-SCL-45, T-SCL-48
- **External dependencies and risk:** Providers and pricing; redesign avoided only if contracts stay frozen

#### SCALE-B28.e: Execution fits the 7.8 GB development PC

- **Status in first plan:** COVERED
- **Phase:** P0 core (● core gate of this phase)
- **Capability status:** PLANNED(P0)
- **Gap:** None; footprint now measured (P0-8) with a staged fallback.
- **Solution:** One heavy job at a time; guard warns below 700 MB, refuses below 200 MB or 90 % commit; P0-8 runs Profile M 10 min (frame-age p95 <= 1.0 s, >= 300 MB free); fail = M1-SIM in 3 stages on one DB and run id.
- **Where (components, DB, API, UI):** scripts/aiv.ps1, Heavy.ps1, profiles; no table; no API; browser closed for G4/G6
- **Acceptance tests:** GOV-04, aiv doctor
- **External dependencies and risk:** Optional 16 GB RAM upgrade; thrash below 200 MB (refuse, RK-02)

## Decisions referenced in this document

Full text from the decision log, which is authoritative.

- **D-001 Precedence** (P0): Order: owner brief B, lead rulings L1-L17, this log, area annexes, critic section 6, earlier designs, research, original plan. Where an annex, table, endpoint list or test text differs from this log, this log wins; use the alias list. *Why:* One source of truth for the merge. *Replaces:* All area decision lists as separate authorities.
- **D-003 Status words** (P0): Nothing is implemented. Capability status and test result are two vocabularies (see vocab). A test result never raises a capability above its validation-level cap; max_status.py enforces it. IMPLEMENTED lines must cite a passing test id. *Why:* No unsupported claims (L17). *Replaces:* Closes secops-C11; from scale-D13.
- **D-006 M1 chain** (P6-P7): Signup, site, edge, recorder, live, playback, AI, event, snapshot, alert. Events table, ingest and snapshot are P6 core. Event list plus in-app alert is the first P7 package (core). An SSE event.created toast may appear in P6. M1-SIM uses a mock recorder and loopback node and is never called the brief milestone. Allowed platform seed: published plan, published draft legal texts, imported evaluation rows and module release (WP 6.5b). *Why:* L4; brief B highest priority. *Replaces:* Closes ops-C3, frontend-C12; from media-D25.
- **D-012 Local RAM guard** (P0): One heavy job at a time. Guard warns below 700 MB free, refuses below 200 MB or above 90 % commit. Lock wait max 480 s then exit 75. Suites under 8 min or run in background. Owner closes the browser for G4, G6 and Profiles C/D. P0-8 measures Profile M (M1 union: PG, api, Caddy, 2 MediaMTX, agent, edge, mock, next start, AI at 3 fps, msedge 1 WHEP tile, pytest+Playwright) for 10 min. Pass = frame-age p95 <= 1.0 s and >= 300 MB available. The guard samples every 2 s during heavy runs; available < 200 MB for > 10 s marks the run PARTIAL. If P0-8 fails, M1-SIM runs as 3 stages on one persisted DB and one run id: (a) signup to live with browser, (b) AI chain with browser closed, (c) alert list with browser. *Why:* PC has 7.8 GB RAM (critic B4). *Replaces:* Delivery RAM floor.
- **D-015 Spike ids** (P0-P8): P0-1..P0-6 as critic (P0-1 adds the definer-without-policy and NULL-CHECK proofs); P0-7 = service worker under dev CA, recorded fact only; P0-8 = M1 footprint (G0-core). F0-F16 = P4 entry gate before G4-core; F7 uses 8 channels per recorder. F17 = record hot-add, first task of WP 7.5 (before G7-full). F18/F19 run before G4-core only if P0-6 shows both native forward and FFmpeg pump fail the G4 recovery criterion; otherwise in P8 with F20/F21. Names: F18 relay direct, F19 relay shaped, F20 CONNECT, F21 RTSP in WSS. *Why:* EDGE and MEDIA reused F17-F18 for different spikes. *Replaces:* EDGE F17-F20 and MEDIA F17-F18 numbering.
- **D-068 Export execution** (P7 (recording_range P10)): All export kinds (csv, jsonl, evidence_bundle, tenant_data; recording_range in P10) run in the backend worker: streaming stdlib zipfile from ObjectStore, every object re-hashed; manifest built from DB rows and audited hashes and signed by the worker with the manifest key purpose (ES256 JWS). The media agent has no export role. fmp4.py is pure Python, shared via contracts. No PyAV in backend. *Why:* One export path; manifest built from DB rows. *Replaces:* Closes media-C9; from media-D17, secops-D8; replaces Ed25519 signature and agent-built bundles.
- **D-129 Edge limits** (P3): 8 recorders; 8/16/32 streams by host tier, default max_streams 16; per recorder session_budget = 4 while max_sessions_observed is NULL, +1 after each clean 10 min run without 453, cap 8; editable by recorder.manage with a warning. All estimates until measured. *Why:* Protects recorder and uplink. *Replaces:* from edge-D21.
- **D-222 Eraser principal** (P1 helper, P7 expiry, P8 purge): Erasure (evidence expiry, customer evidence delete, tenant purge) runs only in `worker --queue erasure` with DB role app_eraser (LOGIN, NOBYPASSRLS; AIV_DB_ERASER_DSN) and S3 eraser key (AIV_S3_ERASER_KEY_FILE: DeleteObject, DeleteObjectVersion, ListBucketVersions, AbortMultipartUpload on t/* in every bucket incl. replicas). Every tenant_id table gets erase_select and erase_delete TO app_eraser (tenant predicate) and grants; class P/D via listed definers. The runtime S3 key has no delete. expected_catalog.py classifies every table delete|anonymise|retain; unlisted = CI failure. *Why:* A definer purge could certify an erasure that did not happen; the runtime key cannot delete versions. *Replaces:* Closes SEC-R02, SEC-R03; replaces purge allowlist and runtime canary.
- **D-223 Registration** (P2): POST /auth/register takes no password or display name. Password and display name are set at /register/complete after mailbox proof. Completion consumes all other open requests for that e-mail. Existing users get an account-exists mail behind a uniform 202. home_region, subdivision and accepted_documents[{id,sha256}] are captured at register; a cross_border consent is written at completion when the region country differs from the tenant country. *Why:* Prevents account pre-hijacking; captures residency at signup. *Replaces:* Closes SEC-R06, CF-10; password at register.
- **D-228 Shared tenant objects** (P5): Writing or deleting a schedule or notification rule requires every current reference and target to be in the caller's AccessScope (403 schedule_out_of_scope / rule_out_of_scope). site_id NULL, all_targets or multi-site targets need scope all. used_by and targets outside scope are hidden (null). A site-bound schedule may be referenced only by objects of that site (422 invalid_reference). *Why:* Site-scoped managers must not edit tenant-wide objects. *Replaces:* Closes SEC-R10.
- **D-229 Edge replacement** (P8): P8 only. Code creation and confirm with replaces_edge_id need edge.pair + edge.revoke + recorder.manage, [R] and the typed old edge name. Recorders move as pending_verification; the old device is revoked (signed notice) only after the new edge verifies credentials on >= 1 recorder; company admins notified. Before P8: revoke, new pairing, reassign. *Why:* Replacement must not bypass revoke, recorder.manage and step-up. *Replaces:* Closes SEC-R09; replaces_edge_id in the P5 API.
- **D-230 Reconnect backoff by cause** (P4): Destination transport failure: full jitter, base 1 s, cap 8 s, plus an immediate staggered 0-3 s retry on NotifyIpInterfaceChange, WS welcome or a successful 2 s TCP probe to ingest:443. Admission denial (401, ticket_denied): cap 60 s. WS: cap 10 s for the first 10 min of loss, then 60 s; 1012/4429 use the server delay. *Why:* A single 60 s cap cannot meet the 30 s recovery gate. *Replaces:* Closes review MED-10; single 1-60 s backoff.
- **D-233 Recorder source redial guard** (P4): In LIVE the supervisor polls MediaMTX every 1 s and deletes any path not running (p99 <= 3 s, before the 5 s source retry). If one path of a recorder drops, its other non-running paths are dropped in the same batch, then 1 unauthenticated identity check and 1 canary. F7 gate: 8 channels, <= 1 credentialed attempt. If F7 fails on the minimum host, a loopback SourceGate refusing ungranted redials becomes mandatory. *Why:* MediaMTX source auto-retry can lock out a recorder. *Replaces:* Closes review MED-02.
- **D-234 Bitrate guard** (P4): 60 s average kbps per stream. > 1.5x est_kbps for 5 min: update est_kbps, degraded(bitrate_high), no live re-placement. > plan stream.kbps.max for 15 min: customer alert + over_limit usage; stream keeps running. > AIV_MTX_HARD_KBPS (default 8,000) or node ingress > 90 %: only the streams furthest above their estimate go to unsupported(bitrate) and the edge stops them. *Why:* One flooding stream must not starve other tenants. *Replaces:* Closes review MED-19.
- **D-235 Uplink suitability** (P5, P9): P5-full onboarding runs a 10 s single TLS flow to the assigned ingest host; enabling forwarding returns 409 uplink_insufficient (overridable, audited) when single-flow p10 < 1.5x stream kbps, with fix text to lower the recorder sub-stream bitrate. A supported RTT/loss envelope per region is published after P9. *Why:* Long-haul customers need a remedy before P11b. *Replaces:* Closes review MED-21; SRT move to P10 rejected.
- **D-237 Production baseline before revenue** (P10, P11a, P11b): P11a = staging + one-region production baseline (separate accounts, deploy with approvals and image rollback, managed secrets, PITR, alerting, pen test), depends on G9-core. P11b = fleet scale, partitions, Valkey, PgBouncer, cells, L4-D/E. P10 may be built and sandbox-tested after G9-core; live payment keys, real SMS/WhatsApp sends and paid continuous recording need G11a-core. *Why:* No real money before staging and production safety. *Replaces:* Closes CF-08; single P11 phase.
- **D-239 Module release path** (P6): WP 6.5b (P6 core) produces the dev/sealed/negative manifest, labels (by agent B, who runs no inference; label hash committed before inference), accuracy and latency ai_evaluations rows for person_detection 1.0.0 and restricted_zone_intrusion 1.0.0, and the release through `aiv ai release`. Results with N < 20 are INDICATIVE. P0-4/B4 use synthetic frames only. *Why:* Release evidence must exist before G6-core. *Replaces:* Closes CF-01; release evidence after G6-core.
