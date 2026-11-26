# Security design (including residency and compliance checklist)

> **Status: DESIGN.** Generated on 2026-11-26 from the reviewed blueprint v2. Nothing described here is implemented or tested yet; every capability is PLANNED, SIMULATED-ONLY, HARDWARE-DEPENDENT, PROVIDER-DEPENDENT, CLOUD-DEPENDENT, DEFERRED or UNAVAILABLE until its named test passes.
> Phase(s): P8 (sections from P1; compliance checklist P2). Where this document and [DECISIONS_LOG.md](DECISIONS_LOG.md) differ, the decision log wins (D-001).

## Contents

1. Design
2. Gap rows closed by this design
3. API operations
4. Data model
5. Acceptance rows
6. Decisions referenced

## 1. Design

**Status.** Design only. Every control is a design until its named test passes. RPO and RTO are proposals, measured only in DR drills. No legal compliance or certification is claimed.

**Security controls**

| Area | Design |
|---|---|
| DB isolation | RLS ENABLE+FORCE, composite keys; runtime roles app_api, app_worker, app_platform, app_eraser never superuser or BYPASSRLS (app_backup per D-095); definer policies generated from one access matrix; meta-test fails on any unlisted table, policy, grant or route (D-034, D-221) |
| Erasure | only `worker --queue erasure` as app_eraser with its own S3 delete key; the runtime key cannot delete; every table classed delete, anonymise or retain (D-222) |
| Browser sessions | opaque, __Host- cookies, HTTPS also in dev, X-AIV-Request header + exact Origin; idle 12 h, absolute 14 d; admin 15 min and 12 h (D-077) |
| Signup, admins | no password before mailbox proof (D-223); admins activate only by single-use 24 h token, TOTP enrolment only from it (D-224) |
| Step-up, MFA | re-auth within 10 min for credentials, member, role and scope changes, exports, deletes, revokes, grants, billing confirm, closure (D-078); admin TOTP P2, tenant TOTP P8, WebAuthn P10 |
| Tokens, keys | every JWT/JWS typed (dt+jwt, lease+jwt, mt+jwt, rev+jws) with aud and purpose; each process loads only keys it signs (D-225); keyring pending, active, retiring; rotation 90-180 d (D-085, D-086) |
| Secret responses | pairing codes, service secrets, TOTP secrets and recovery codes are never stored for replay; replay = 409 already_used (D-226) |
| Media, evidence | node-bound tickets, MediaRevocation in the same transaction, fail-closed agent (D-028, D-136); checksum-bound single-use upload slots (D-155) |
| Audit | per-tenant hash chain with category and correlation id; display labels outside the hash for pseudonymisation; 400 d (D-087, D-088) |
| Human access | DB login enabled by two people for max 60 min; no break-glass to video (D-091) |
| Leak tests | auto-enumerated routes of 4 apps x 5 principals; MEDIA_SURFACES diffed against MediaMTX protocols; a red isolation row blocks commits |

**Cloud deployment**

| Environment | Content | Phase |
|---|---|---|
| Dev | this PC, profiles A-D and M, *.localhost:8443, no Docker | P0-P8 |
| PoC VM | one VM: HAProxy SNI, Caddy ACME, self-hosted PG 18.7, MediaMTX + agent, CPU AI, regional bucket | P9, CLOUD-DEPENDENT |
| P11a | staging + one-region production in separate accounts; approvals, image rollback, managed secrets, PITR, alerting, pen test; after G9-core | P11a |
| P11b | fleet scale, partitions, Valkey, PgBouncer, cells, L4-D/E | P11b |

Provider: recommendation only, the owner decides per region (D-097). PostgreSQL stays self-hosted 18.7 until a managed service offers >= 18.7 (D-094). Hosts: app, api, admin, dl, <node>-<region>.ingest and .media (D-107). ACME renewal at 1/3 life left, alert below 25 % (D-093). CI/CD: build once, SBOM, scan, sign, staging, expand migration, smoke + isolation, approval, production, rolling with WS drain; contract migrations at least 1 release and 7 d later; no down-migration, roll back to image N-1 (D-014). Structured logs and /metrics from P1; collector stack P11a; no per-tenant metric labels (D-103).

**Backup and DR.** P8: pg_dump + age, weekly restore test with catalog test, audit verify and ledger replay. P9+: pgBackRest >= 2.60.1, encrypted, two repos (D-096). Restore gate before readiness (D-060): replay replay_ledger objects newer than the backup; revoke all sessions and open grants; delete auth and admin tokens; mark service accounts rotate_required; add 1,000,000 to stream epochs, edge desired_version and command seq; audit system.restored. Backups expire within 35 d.

| Data class | PoC PC | VM (P9) | Production (P11a, proposal) |
|---|---|---|---|
| Control DB + audit | 24 h / 4 h | 5 min / 4 h | 1 min / 15 min zone; 15 min / 24 h region |
| Evidence | none | 24 h / 24 h | 0 in zone; 24 h / 24 h region, opt-in |
| Media buffer, 60 min | lost | lost / 10 min | lost / 5 min |
| Edge state | re-pair, 30 min | same | same |
| Keys | offline escrow, 0 / 1 h | same | same |
| Logs | best effort | 24 h | 1 h |

**Residency.** home_region is chosen at signup and immutable in v1; media, AI, evidence and backups are bound to it by composite FKs; moving = export, new tenant, erase (D-036). One cell in v1; multi-region is not claimed (D-037). Cross-border support viewing needs a cross_border consent derived from admin country vs region country (D-065). Countries are allowed, review or blocked in jurisdictions.yaml; unresearched = blocked; UAE blocked (D-038, D-098).

**Compliance review checklist (for counsel; no claims)**

| Item | Design hook | Open question |
|---|---|---|
| GDPR | processor role, DPA, DPIA reference, retention, transfers | texts, transfer basis |
| India DPDP, CERT-In | breach clocks (72 h, 6 h), log retention, NTP | whether 180 d logs must stay in India |
| US state laws, BIPA | service-provider terms; no face or biometric features | biometric modules blocked in IL, TX, WA |
| EU AI Act | module regulatory_class, non-biometric design | classification per module |
| UK, UAE, Uganda | jurisdiction rows | UAE blocked until review |
| Consent | consent_records: tos, dpa, privacy, event_evidence, continuous_recording, cross_border, ai_use | all texts are drafts |
| Retention, deletion | min(configured, plan, country cap); purge certificate | country caps ship empty |
| Models, codecs | COCO lineage, FFmpeg, H.264/H.265 patents, audio ban | IP opinion |

## 2. Gap rows closed by this design (23)

Brief-B sections: 19, 21. Full matrix: [GAP_MATRIX.md](delivery/GAP_MATRIX.md).

#### SEC-B19-01: Authentication strengthened: step-up re-auth, admin and member MFA

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P2 core (step-up, admin TOTP); P8 member MFA (● core gate of this phase)
- **Capability status:** PLANNED(P2)
- **Gap:** Argon2id, lockout, uniform errors existed; no step-up, tenant MFA or safe admin enrolment.
- **Solution:** sessions.reauth_at + POST /auth/reauth (10 min, TOTP when enrolled, 403 reauth_required); REAUTH_OPS from x-reauth; admin TOTP only via single-use admin_tokens; member TOTP, recovery codes, require_mfa in P8; WebAuthn P10.
- **Where (components, DB, API, UI):** auth module, platform auth; identity.sessions, user_totp, platform.admin_tokens; /auth/reauth, /auth/mfa/*, /admin/v1/auth/activate; ReauthDialog
- **Acceptance tests:** T-SEC-01, T-SEC-02, T-SEC-54, SCY-01
- **External dependencies and risk:** None; lost recovery codes lock out a sole admin (audited assisted reset, RK-36)

#### SEC-B19-02: Session management and CSRF protection

- **Status in first plan:** COVERED
- **Phase:** P2 core (● core gate of this phase)
- **Capability status:** PLANNED(P2)
- **Gap:** None; stage, reauth_at and the two CSRF exemptions were added.
- **Solution:** Opaque sessions, __Host- cookies, idle 12 h / 14 d, stage mfa|full (admin enroll|mfa|full); CSRF = Sec-Fetch-Site or exact Origin + X-AIV-Request + JSON; exemptions: client-reports (header-only), billing webhooks P10.
- **Where (components, DB, API, UI):** http/csrf.py, auth module; identity.sessions, platform.admin_sessions; /auth/sessions, all unsafe routes; SessionsPage
- **Acceptance tests:** T-SEC-03, T-SEC-04, SCY-02
- **External dependencies and risk:** None; old browsers without Sec-Fetch rely on the Origin check

#### SEC-B19-04: RBAC and site-level permissions

- **Status in first plan:** COVERED
- **Phase:** P2 core (● core gate of this phase)
- **Capability status:** PLANNED(P2)
- **Gap:** None; x-permission now enforced on all four ASGI apps.
- **Solution:** Permission catalogue (noun.verb, level, delegable) with require(); AccessScope sites mode on every repository with site_id; GET /auth/session returns effective_permissions reduced; matrix test over every route and principal.
- **Where (components, DB, API, UI):** http/permissions.py, repositories; catalog.permissions, role_permissions, membership_sites; all routes; nav from page.meta
- **Acceptance tests:** T-SEC-05, ISO-06, T-SAAS-10
- **External dependencies and risk:** None; repository bypass blocked by base repo refusing models with site_id

#### SEC-B19-05: Camera-level permissions on every API, SSE, notification, export and media path

- **Status in first plan:** MISSING
- **Phase:** P2 core (scope, deny); P5 cameras mode; P7 fan-out (● core gate of this phase)
- **Capability status:** PLANNED(P2)
- **Gap:** Only tenant and site scope; lists, SSE, notifications, exports and tickets ignored camera scope.
- **Solution:** scope_mode all|sites|cameras (<=500) via AccessScope on every repo; outbox audience scope|member|tenant with channel_id; recheck at ticket renew, send and export run; scope loss calls MediaRevocation; D-228 shared objects.
- **Where (components, DB, API, UI):** session_resolve v2, repos, realtime, notify, exports; membership_cameras, membership_camera_groups, jobs.outbox; all camera routes; ScopePicker
- **Acceptance tests:** T-SEC-06..09, T-EVT-25, T-EVT-31, ISO-06, ISO-08
- **External dependencies and risk:** None; scope change mid-flight, rechecked at send and renew (RK-04)

#### SEC-B19-06: PostgreSQL RLS and composite tenant keys

- **Status in first plan:** COVERED
- **Phase:** P1 core (● core gate of this phase)
- **Capability status:** PLANNED(P1)
- **Gap:** Definers were NOBYPASSRLS without policies (zero-row failure); no eraser role.
- **Solution:** RLS ENABLE+FORCE, composite (tenant_id,id) keys, roles without superuser incl. app_eraser; definer policies and grants generated from DEFINER_ACCESS (D-221); catalog meta-test fails on unlisted table, policy, grant or route.
- **Where (components, DB, API, UI):** migration_utils, bootstrap.sql; all tenant tables; expected_catalog.py; no API
- **Acceptance tests:** T-SEC-10, ISO-01, ISO-16, T-SCL-52
- **External dependencies and risk:** PG 18.7 hosting; managed minor lag means self-host until >= 18.7 (RK-05)

#### SEC-B19-07: Device identity and pairing tokens

- **Status in first plan:** COVERED
- **Phase:** P3 core (● core gate of this phase)
- **Capability status:** PLANNED(P3)
- **Gap:** None; typed tokens and cell prefix parsing added.
- **Solution:** Pairing code 15 min, single use, burn at 5; two P-256 keys with proof of possession; 6-digit match typed in dashboard; device token by private_key_jwt as dt+jwt aud edge, 600 s; parser accepts optional cell prefix.
- **Where (components, DB, API, UI):** edge identity, pairing module; app.edge_pairing_tokens, edge_device_keys; /edge/v1/pairing/*, /edge/v1/oauth/token; pairing dialog
- **Acceptance tests:** T-SEC-11, T-EDGE-21, T-SEC-56, AC-04
- **External dependencies and risk:** None; user may type a code for the wrong device (hostname, fingerprint shown)

#### SEC-B19-08: Recorder credential encryption

- **Status in first plan:** COVERED
- **Phase:** P3 core; P5 sealed entry and rotation (● core gate of this phase)
- **Capability status:** PLANNED(P3)
- **Gap:** None; plaintext canary scan of DB, logs and WAL added.
- **Solution:** Edge vault AES-GCM under a DPAPI-wrapped key; core entry in the edge Setup UI; dashboard entry sealed in browser (ECIES P-256) in P5; cloud keeps only version and masked hint; rotation via candidate plus canary (D-120).
- **Where (components, DB, API, UI):** edge vault, web sealing; recorder_credentials (no secret column); PUT /api/v1/recorders/{id}/credentials, sealing-key; SealedCredentialForm
- **Acceptance tests:** T-SEC-12, EDG-02, T-EDGE-27
- **External dependencies and risk:** Windows DPAPI under a service account; key loss means re-entry

#### SEC-B19-09: Media authentication and short-lived playback tickets

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P4 core (● core gate of this phase)
- **Capability status:** PLANNED(P4)
- **Gap:** Client-IP rule broke dual-stack and CGNAT; client IP lost behind HAProxy; fixed join timeout.
- **Solution:** ES256 mt+jwt, aud media, node-bound: view and support 12 min, ai 6 h, publish 24 h, memory only; agent pins first-seen IP per viewer session; renew rechecks permission, scope, entitlement and returns gop_ms; hook p99 <= 10 ms.
- **Where (components, DB, API, UI):** live service, media agent hook, Caddy, HAProxy; viewer_sessions; /api/v1/cameras/{id}/viewer-sessions, /viewer-sessions/{id}/renew; player
- **Acceptance tests:** T-SEC-13, T-SEC-14, T-MEDIA-14, ISO-11, ISO-12
- **External dependencies and risk:** VM for HAProxy path; first-use IP pin allows theft in the seconds before first use

#### SEC-B19-10: Device revocation

- **Status in first plan:** COVERED
- **Phase:** P3 core notice; P4 core media kick (● core gate of this phase)
- **Capability status:** PLANNED(P4)
- **Gap:** None; signed notice chain and stale-agent bound made explicit.
- **Solution:** Revoke ends WS and media in one transaction via MediaRevocation; crypto-erase only on rev+jws RevocationNotice whose key cert is signed by an offline update key; kick <= 5 s synced, 900 s unsynced; media_ack pending|confirmed.
- **Where (components, DB, API, UI):** gateway, media agent, edge; media.revocations, edge_device_keys; POST /api/v1/edges/{edge_id}/revoke, GET /edge/v1/jwks; RevokeDialog
- **Acceptance tests:** T-SEC-15, T-EDGE-24, AC-19, ISO-09
- **External dependencies and risk:** None; offline edge keeps local data until reconnect; 900 s bound while agent unsynced

#### SEC-B19-11: Rate limits

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P2 core; P4 media; P8 full table (● core gate of this phase)
- **Capability status:** PLANNED(P2)
- **Gap:** No limits for MFA, reauth, renew, export, SSE or L4; per-IP caps smaller than one edge.
- **Solution:** DB counters (ops.rate_limits) for security kinds only, in-process token bucket for general API, viewer create 120/min; HAProxy per IP 300 conn/10 s and 1,000 concurrent; hook bucket counts only bad tokens; 429 + Retry-After.
- **Where (components, DB, API, UI):** http/ratelimit.py, HAProxy, media hook; ops.rate_limits; all routes (rl column); RateLimitedState
- **Acceptance tests:** T-SEC-16, T-MEDIA-50, SCY-02
- **External dependencies and risk:** None; per-process buckets approximate with N workers

#### SEC-B19-12: Audit logging coverage

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P1 core chain; P8 coverage; P11a anchors (● core gate of this phase)
- **Capability status:** PLANNED(P1)
- **Gap:** Chain designed; no coverage map, access category, correlation id or pseudonymisation.
- **Solution:** Hash-chained audit_logs with category and correlation_id; display labels in audit.actor_labels outside the hash (erasure deletes labels); AUDIT_REQUIRED map test; support actions in both chains; Object Lock anchors P11a; 400 d.
- **Where (components, DB, API, UI):** audit module; audit.audit_logs, actor_labels, chain_heads, anchors (P11a); /api/v1/audit-logs(/verify), /admin/v1/audit-logs; AuditLogPage
- **Acceptance tests:** T-SEC-17, SCY-03
- **External dependencies and risk:** Object Lock bucket; a DBA can rewrite the chain until anchors exist (RK-38)

#### SEC-B19-14: Secret rotation, key management and secrets management (incl. 20 secrets)

- **Status in first plan:** MISSING
- **Phase:** P1 core keyring; P8 rotation; P11a managed store (● core gate of this phase)
- **Capability status:** PLANNED(P1)
- **Gap:** Secrets listed only; no kid states, overlap, ages, emergency path or secret store.
- **Solution:** Keyring AIV_KEYS_DIR/<purpose>/<kid> pending|active|retiring, reload <= 30 s; each process loads only purposes it signs; ages per D-086; service secrets dual hash; secrets by file only; SOPS+age P8, KMS or OpenBao P11a.
- **Where (components, DB, API, UI):** security/keyring.py, aiv keys CLI, agent JWKS sync; platform.service_accounts; GET /admin/v1/keys, /admin/v1/service-accounts/{id}/rotate
- **Acceptance tests:** T-SEC-21, T-SEC-22, T-SEC-23, T-SEC-56, SCY-04
- **External dependencies and risk:** KMS or OpenBao (P11a); emergency ticket-key drop reconnects every edge at once

#### SEC-B19-16: Test every API and media access path for cross-tenant leakage

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P2 core, extended every phase to P8 (● core gate of this phase)
- **Capability status:** PLANNED(P2)
- **Gap:** API matrix only; media surfaces, evidence, upload, export and camera-scoped principal missing.
- **Solution:** Matrix auto-enumerates every route of 4 ASGI apps x 5 principals (404, byte-identical); MEDIA_SURFACES diffed against MediaMTX protocols and agent routes, byte counter 0; ISO-01..18 incl. definer, region and user canaries.
- **Where (components, DB, API, UI):** tests/isolation, tests/media; all tenant tables and buckets; every /api, /edge, /internal, /admin route; WHEP, HLS, RTSP
- **Acceptance tests:** T-SEC-05, T-SEC-06, T-SEC-26, T-SEC-27, T-MEDIA-48, ISO-01..18
- **External dependencies and risk:** None; suite time on this PC, split under 8 min (RK-04)

#### SEC-B19-17: Super Admin video support access separately authorised, time-limited, audited

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P8 completion
- **Capability status:** PLANNED(P8)
- **Gap:** Grant flow existed; no ticket link, camera rows, cross-border rule, approval UI or live banner.
- **Solution:** Grant needs ticket and company-admin [R]; 1-16 rows in support_grant_cameras, max 4 h, 2 streams, narrowing only; cross_border derived from admin_users.country needs consent; no grant = 403 grant_inactive; both audit chains.
- **Where (components, DB, API, UI):** support module, platform definers; app.support_grants, support_grant_cameras; /support-grants*, /admin/v1/support-grants*; /settings/support-access
- **Acceptance tests:** T-SAAS-32, T-SAAS-33, T-SEC-28, T-SCL-25, T-FE-36
- **External dependencies and risk:** Owner support policy; staff misuse of an approved grant (RK-37)

#### SEC-B19-18: Threat model, security headers and supply chain

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P1 core headers; P8 full; P11a pen test (● core gate of this phase)
- **Capability status:** PLANNED(P1)
- **Gap:** Controls scattered; no STRIDE table, exact header set, CSP reporting or SBOM gate.
- **Solution:** STRIDE table over 12 trust boundaries; exact nonce CSP, HSTS and Permissions-Policy with snapshot test; CSP reports to POST /api/v1/client-reports; SBOM and licence gate in CI; pinned hashes; independent pen test P11a.
- **Where (components, DB, API, UI):** Caddy, Next proxy, CI; no table; POST /api/v1/client-reports; nonce CSP in both apps; SECURITY_DESIGN
- **Acceptance tests:** T-SEC-29, T-SEC-30, SCY-05
- **External dependencies and risk:** Pen-test vendor; strict CSP may break Next dev (dev profile relaxes eval only)

#### SEC-B21-01: Customer country and cloud processing region

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P2 core (● core gate of this phase)
- **Capability status:** PLANNED(P2)
- **Gap:** Country captured; region undecided at signup and site country missing.
- **Solution:** Register takes country, subdivision and home_region from GET /regions; sites.country NOT NULL and subdivision drive module gate, retention caps and hints; jurisdictions.yaml allowed|review|blocked; 422 country_blocked.
- **Where (components, DB, API, UI):** tenancy, onboarding; identity.registration_requests, platform.tenants, app.sites; POST /api/v1/auth/register, GET /api/v1/regions; /register
- **Acceptance tests:** T-SAAS-04, T-SEC-42, TEN-02
- **External dependencies and risk:** Counsel per country; unresearched countries blocked at self-signup

#### SEC-B21-02: Data residency binding of media, AI, evidence and backups

- **Status in first plan:** MISSING
- **Phase:** P2 core FKs; P4 core claim filter; P6 AI; P11b cells (● core gate of this phase)
- **Capability status:** PLANNED(P4); CLOUD-DEPENDENT(P11b)
- **Gap:** No binding between tenant region, media node, AI worker, buckets and backups.
- **Solution:** home_region immutable; composite FKs stream_assignments(tenant_id,region)->tenants(id,home_region) and (node_id,region)->media_nodes; service account region owner-set; claims join home_region; buckets and backups per region.
- **Where (components, DB, API, UI):** assignment, AI claim, ObjectStore; platform.tenants, stream_assignments, media_nodes, service_accounts; /internal/v1/ai/leases/claim; region shown
- **Acceptance tests:** ISO-17, T-SEC-44, MED-09, T-SCL-50
- **External dependencies and risk:** Region-local providers; moving region = export, new tenant, erase (runbook)

#### SEC-B21-03: Cross-border video transfer rules

- **Status in first plan:** MISSING
- **Phase:** P2 signup consent; P8 support; P10 geo-fence
- **Capability status:** PLANNED(P8)
- **Gap:** No rule for access or processing outside the home country.
- **Solution:** Signup writes cross_border consent when region country differs from tenant country; grant definer derives cross_border from admin_users.country and needs consent kind cross_border; tenant viewing abroad logged; geo-fence P10.
- **Where (components, DB, API, UI):** registration_complete, support definers; app.consent_records, support_grants, admin_users.country; /register/complete, /support-grants/{id}/approve
- **Acceptance tests:** T-SEC-44, T-SEC-28, T-SAAS-32
- **External dependencies and risk:** Counsel review of transfer basis; admin country is owner-set, not proof

#### SEC-B21-04: Retention and deletion: country caps, user and tenant erasure

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P7 caps; P8 erasure and closure
- **Capability status:** PLANNED(P7)
- **Gap:** Event retention only; no country caps, erasure proof or restore-safe deletion.
- **Solution:** Effective retention = min(configured, plan cap, country cap) from catalog.retention_caps; erasure by app_eraser with {pre, deleted, post} counts; certificate only if post=0; replay_ledger; replicas up to 35 d disclosed.
- **Where (components, DB, API, UI):** worker erasure queue, platform.purge_step; catalog.retention_caps, tenant_purges, replay_ledger; GET,PUT /admin/v1/retention-caps, /company/closure
- **Acceptance tests:** T-MEDIA-32, T-SEC-45, T-SAAS-37, T-SAAS-38, TEN-06
- **External dependencies and risk:** Counsel caps; false erasure certificate if a table is missed (RK-46)

#### SEC-B21-05: Consent, notices and legal acceptance

- **Status in first plan:** MISSING
- **Phase:** P2 legal acceptance; P6 core event_evidence; P8 privacy profile (● core gate of this phase)
- **Capability status:** PLANNED(P2)
- **Gap:** No consent record, document versioning or evidence and AI gates.
- **Solution:** app.consent_records (tos, dpa, privacy, aup, event_evidence, continuous_recording, support_access, cross_border, ai_use) with doc sha256; register checks accepted_documents (409 document_changed); event_evidence gates evidence.
- **Where (components, DB, API, UI):** consent service; app.consent_records, platform.legal_documents, site_privacy_profiles; /api/v1/consents(/withdraw), /legal/documents; ConsentDialog
- **Acceptance tests:** T-MEDIA-42, T-SEC-46, EVD-04
- **External dependencies and risk:** Counsel-approved texts (drafts only); withdrawal must stop evidence <= 60 s

#### SEC-B21-06: Access logs

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P8 completion
- **Capability status:** PLANNED(P8)
- **Gap:** Audit existed; no access category, customer view or export.
- **Solution:** Audit category access for evidence views, downloads, exports, support grant use and logins (no separate table); GET /api/v1/access-logs with filters; export kind access_log; support grant access log for company admins.
- **Where (components, DB, API, UI):** audit module; audit.audit_logs (category access); /api/v1/access-logs, /support-grants/{id}/access-log, /exports; /audit access tab
- **Acceptance tests:** T-SEC-18, SCY-03
- **External dependencies and risk:** Counsel on ip/ua retention inside the chain for 400 d

#### SEC-B21-07: Evidence export and customer data ownership

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P7 exports; P8 tenant_data
- **Capability status:** PLANNED(P8)
- **Gap:** CSV exports only; no tenant data export, ownership statement or blocked-profile rule.
- **Solution:** export_jobs kind tenant_data (full|metadata|evidence) with [R]: 1 running and 1 full per 7 d, file 7 d, signed manifest; scope rechecked at run and download; company admins may export in blocked and closing profiles (D-227).
- **Where (components, DB, API, UI):** worker export queue; app.export_jobs; POST /api/v1/exports, /exports/{id}/access; /settings/data, /exports
- **Acceptance tests:** T-SAAS-35, T-SAAS-36, ISO-14
- **External dependencies and risk:** Legal retention text; large exports on small hosts, size-capped

#### SEC-B21-08: Compliance review checklist: GDPR, DPDP, US states and other jurisdictions

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P2 file; P8 pages
- **Capability status:** PLANNED(P2)
- **Gap:** Named laws only; no generated checklist, summary view or claim guard.
- **Solution:** SECURITY_DESIGN section 'Data residency and compliance checklist (not legal advice)' generated from jurisdictions.yaml (GDPR, UK, DPDP, CERT-In, EU AI Act, US states, UAE, Uganda); compliance summary page; UAE blocked; no claim.
- **Where (components, DB, API, UI):** contracts/jurisdictions.yaml, docs; no table; GET /api/v1/compliance/summary, /admin/v1/compliance/jurisdictions; /settings/company
- **Acceptance tests:** T-SEC-47, T-SCL-55
- **External dependencies and risk:** Counsel review per country; legal facts incomplete (RK-38)

## 3. API operations (3)

Areas: audit. ● = core. Full fields are in [API_SPECIFICATION.md](API_SPECIFICATION.md).

| Operation | Permission | Phase | Core | Summary |
|---|---|---|---|---|
| `GET /api/v1/access-logs` | audit.read | P8 |  | Who viewed live, recordings, evidence |
| `GET /api/v1/audit-logs` | audit.read | P2 |  | Tenant audit chain |
| `GET /api/v1/audit-logs/verify` | audit.read | P2 |  | Verify own chain |

## 4. Data model (4 tables)

Full columns, keys and policies are in [DATABASE_SCHEMA.md](DATABASE_SCHEMA.md).

| Table | Migration | Phase | Purpose | RLS / erasure |
|---|---|---|---|---|
| `audit.actor_labels` | 0004 | P1 core | Display label per actor, kept outside the hash chain | T+D +E (delete = pseudonymisation) |
| `audit.anchors` | 0026 | P11a | Off-DB proof of chain heads | D; erasure retain (Object Lock 400 d) |
| `audit.audit_logs` | 0004 | P1 core | Hash-chained security trail per tenant and platform | TR+D (write only by audit.append*; audit.expire_closed_chain 0021) +E(retain until 400 d) |
| `audit.chain_heads` | 0004 | P1 core | Locked head of each chain | D; erasure retain until 400 d (audit.expire_closed_chain) |

## 5. Acceptance rows (7)

| Id | Title | Phase | Level | Here (stand-in) | Best status here | Pass criterion | Evidence artefact | Covers |
|---|---|---|---|---|---|---|---|---|
| SCY-01 | Step-up re-auth and MFA | P2 core (G2-core) reauth and admin TOTP; tenant MFA P8 | L1 integration | yes. No stand-in | PASS-LOCAL | REAUTH_OPS generated from x-reauth and equal to OpenAPI; every operation writing memberships, membership_* rows, role assignments or access-group members carries x-reauth (test fails otherwise); each returns 403 reauth_required when >600 s; reauth needs TOTP or recovery code when enrolled, password otherwise; DELETE totp needs {code}; mfa-stage session reaches only verify/logout; code replay rejected; 5 failures lock 15 min; recovery code single use; require_mfa blocks un-enrolled at next login | report | T-SEC-01, T-SEC-02; B19 |
| SCY-02 | CSRF, headers, CSP, rate limits | P2 CSRF core; P8 | L1 integration, e2e | yes. No stand-in | PASS-LOCAL | Missing or foreign Origin, missing X-AIV-Request, form content type 403 on 100 % of unsafe routes except the two exemptions (billing webhooks P10, header-only /client-reports that never reads the session); exact header set on app, admin, api, media, evidence; 0 CSP violations, framing blocked; each limit row trips at +1 with 429 and Retry-After; general bucket writes 0 ops.rate_limits; proxy IP never bucketed | header snapshot | T-SEC-04, T-SEC-16, T-SEC-29; B19 |
| SCY-03 | Audit coverage and access log | P2 core chain; full P8 | L1 integration | yes. No stand-in | PASS-LOCAL | Every unsafe operation maps to an action and writes exactly one row with category and correlation_id, unmapped fails; chain verifies, tamper detected; live, clip, download, export, support open appear with actor, camera, time, IP; other tenants see none | coverage map | T-SEC-17, T-SEC-18; B16, B19, B21 |
| SCY-04 | Key, data-key and service-secret rotation | P8 completion | L1 media, db | yes. Stand-in: 2 live mock streams | PASS-LOCAL | pending, active, retiring with 0 publisher drops, old-kid ticket refused after retirement, activation blocked until every node acked; rewrap leaves 0 old kid, resumes; service secret overlap then 401, emergency fails old at once | rotation log | T-SEC-21, T-SEC-22, T-SEC-23; B19.14, B20 |
| SCY-05 | Supply chain, environment guard, deployment files | P1 scan core; P8; staging P11a | L1 static; L3 | partial. No Docker or CI here | PARTIAL; AWAITING-CI | Secret scan 0 in repo and images; locks frozen and hashed; SBOM; no AGPL/GPL shipped; staging/prod refuse dev flags, file mail, auto-verify, http origins, fingerprints, default secrets; Compose and HAProxy schema-valid; CI compose healthy; staging smoke of M1-SIM (P11a) | SBOM, scan report | T-SEC-30, T-SEC-31, T-SCL-48; B19.18, B20 |
| SCY-06 | Registration pre-hijack and admin activation | P2 core | L1 integration | yes. Stand-in: file mail sink | PASS-LOCAL | A password set before mailbox verification never authenticates; completion consumes other open requests; an existing e-mail gets an account-exists mail behind a uniform 202. Admin activates only by a single-use 24 h token; stage enroll reaches only TOTP enroll/confirm; login never answers enroll; reset_totp revokes sessions and grants in use, notifies all owners and needs a second owner when >= 2 active owners exist | report, audit rows | T-SEC-53, T-SEC-54; D-223, D-224; B2, B3, B19 |
| SCY-07 | Token typing and secret-response store | P2-P6 core | L1 security | yes. No stand-in | PASS-LOCAL | Cross-type replay for every token pair (device, lease ai/frame/clip, media, manifest, probe, revocation) rejected by typ, aud, purpose or sub; each process loads only the key purposes it signs. No idempotency response contains code, secret, ticket, url or token keys; a replay of an x-secret-response operation returns 409 already_used with the id; a canary pairing code is absent from pg_dump | replay matrix, pg_dump scan | T-SEC-56, T-SEC-57; D-225, D-226; B19 |

## Decisions referenced in this document

Full text from the decision log, which is authoritative.

- **D-001 Precedence** (P0): Order: owner brief B, lead rulings L1-L17, this log, area annexes, critic section 6, earlier designs, research, original plan. Where an annex, table, endpoint list or test text differs from this log, this log wins; use the alias list. *Why:* One source of truth for the merge. *Replaces:* All area decision lists as separate authorities.
- **D-014 Migration policy** (P1): Headers expand, contract or data with lint. Contract runs at least 1 release and 7 d later. No down-migration; roll back image N-1. Gate = upgrade from empty, alembic check, catalog meta-test. Definer functions only via create_definer_function(). *Why:* Rolling deploy; downgrade proves little. *Replaces:* Closes secops-C9; from secops-D18; replaces CI up/down.
- **D-028 MediaRevocation** (P4, P6): One service called in the same transaction by logout, session revoke, role, scope or group change, camera disable or remove, schedule stop, device revoke, tenant profile change, grant revoke or expiry, AI lease lost or released, ai_enabled off, edge allow_ai off, ai_use consent withdrawn, module deactivated, worker disabled (ai ticket jti denylisted plus kick). Ends viewer rows and inserts media.revocations; kick <= 5 s when the agent is synced. Revoke responses return media_ack {state: pending|confirmed, nodes[]} computed from node sync_version; after 60 s unconfirmed the UI shows 'not confirmed by media node' and an alert fires. *Why:* Open video and AI reads must stop on access loss (critic H4). *Replaces:* Ticket-expiry-only revocation; name ViewerRevocation.
- **D-034 DB isolation base** (P1): Shared schema, RLS ENABLE+FORCE, composite (tenant_id,id) keys, roles app_api, app_worker, app_platform, app_backup and app_eraser (D-222) without superuser, definer functions in an allowlist with generated policies (D-221), UUIDv7 ids. Meta-tests fail on any unlisted table, policy, grant or route. *Why:* Existing strong design kept. *Replaces:* none (kept).
- **D-036 Home region** (P2, P4): tenants.home_region (FK catalog.regions) is chosen at registration from GET /regions, binds media, AI, evidence and backups, and is immutable in v1. Admin residency route (admin.tenant.residency, owner only) changes only residency_mode and subdivision. Moving region = export, new tenant, erase (P11b runbook). Enforced by composite FKs: stream_assignments(tenant_id,region) -> tenants(id,home_region) and (node_id,region) -> media_nodes(id,region). Service accounts carry an owner-set region (NOT NULL for media_agent and ai_worker); register bodies cannot set region; every claim joins tenant home_region = account region. *Why:* L10. *Replaces:* Closes secops-C8, secops-C14; from secops-D22; replaces media_region and 'after first site'.
- **D-037 Cells** (P2, P11b): A cell = DB, API, workers, media, AI, buckets and keys in one region. v1 has one cell; no cross-cell identity DB. Pairing parser accepts an optional cell prefix now; signed mapping file in P11b. Multi-region is not claimed. *Why:* Keeps data in region and avoids later protocol break. *Replaces:* from secops-D22, secops-D25.
- **D-038 Jurisdictions** (P2): contracts/jurisdictions.yaml (versioned file, not a table): allowed, review or blocked per country. Unreviewed = review; not researched = self-signup blocked. No compliance claim without counsel. *Why:* Reviewable in git; brief B 21. *Replaces:* from secops-D23.
- **D-060 Replay ledger and restore gate** (P8): platform.replay_ledger (kinds erasure, device_revoke, user_disable, session_revoke_all, credential_reset, grant_revoke, service_account_revoke, consent_withdraw) is appended in the same transaction as the action and copied to object storage. Restore gate before readiness: replay all ledger objects newer than the backup; revoke all browser and admin sessions and open support grants; delete auth_tokens and admin_tokens; mark every service account rotate_required; add 1,000,000 to every stream epoch, edge desired_version and next_command_seq; append audit system.restored linking the restored head and backup id. *Why:* Backups would resurrect deleted data and revoked access. *Replaces:* from secops-D12; platform.erasure_ledger renamed.
- **D-065 Cross-border access** (P8, P10): Tenant users viewing from abroad are allowed and logged. cross_border is derived by the grant definer from admin_users.country (owner-set, NOT NULL) versus catalog.regions.country of the tenant home_region, never from the request; when true, approval needs a consent_records row of kind cross_border with subject_key = grant id. Tenant geo-fence is P10; counsel flag. *Why:* Customer decides own access. *Replaces:* Closes secops-C13.
- **D-077 Browser sessions** (P2): Opaque server session, cookies __Host-aiv_sid and __Host-aiv_adm, HTTPS only also in dev, header X-AIV-Request: 1, exact Origin check. ES256 JWT only for devices, leases and media tickets. Idle 12 h, absolute 14 d; admin 15 min / 12 h. identity.sessions.stage IN (mfa, full); platform.admin_sessions.stage IN (enroll, mfa, full), and enroll exists only from an activation or totp_reset token. *Why:* Immediate revocation. *Replaces:* A C1 insecure cookie path.
- **D-078 Step-up** (P2): sessions.reauth_at plus POST /auth/reauth (and admin /auth/reauth); window 10 min; 403 reauth_required; P2 core. Reauth requires TOTP or a recovery code when enrolled, else the password. Needed for: credentials, MFA disable ({code}), invitations create and resend, role, scope and access-group create, member change and delete, all exports, evidence delete, retention change, site delete, edge revoke and replacement, grant approval, billing confirm, closure, security policy. REAUTH_OPS is generated from x-reauth, and a test fails if any operation writing memberships, membership_* rows, role assignments or access-group members lacks it. *Why:* Limits a stolen session. *Replaces:* Closes frontend-C6; from secops-D6.
- **D-085 Keyring** (P1): AIV_KEYS_DIR/<purpose>/<kid> with keyring.json states pending, active, retiring; reload <= 30 s; JWKS derived; ciphertext carries kid. *Why:* Rotation without downtime or key table. *Replaces:* from secops-D4; replaces single *_KEY_FILE settings.
- **D-086 Rotation ages** (P8): Media, device, lease tickets, evidence HMAC, PG, service, S3 keys 90 d; data key, pepper, SMTP, agent secret 180 d; backup keys 1 y; update Ed25519 two pinned offline keys; edge keys 180 d (D-119). Service secrets keep previous hash 24 h. *Why:* SEC S3 table; edge value from EDGE. *Replaces:* SEC 'edge keys 2 y, re-pair'.
- **D-087 Audit vs history** (P1): Audit = security trail for config, export, evidence access and support. event_actions = append-only operational history. No event comment text in audit details. Audit is hash-chained with category and correlation_id; verify via audit.verify_self. *Why:* No duplicate logs. *Replaces:* Closes ops-C14; from ops-D9.
- **D-088 Audit retention** (P8): Security and audit logs 400 d. Display labels live in audit.actor_labels outside the hash; the chain hashes actor_id, action, target, ip, ua and details. Erasure deletes label rows (pseudonymisation). audit.expire_closed_chain deletes a chain after retention and keeps its head hash in the platform chain. Counsel confirms ip/ua retention. *Why:* Hash chains cannot be edited; log-law minimums. *Replaces:* Closes saas-C11, secops-C10; from secops-D26.
- **D-091 Human DB access** (P9): Only through a disabled login enabled by two people for <= 60 min, alerting and logged. There is no break-glass path to customer video. *Why:* Separates ops emergency from video access. *Replaces:* from secops-D27, saas-D20.
- **D-093 Certificates** (P9): ACME with renewal at 1/3 remaining life and alert below 25 % life. MediaMTX reload by file watch (key, then cert, atomic rename). VM proof pending. *Why:* Certificate lifetimes shrink to 45 d. *Replaces:* Closes secops-C6; from secops-D17; replaces < 14 d alert.
- **D-094 PostgreSQL hosting** (P9): Self-hosted 18.7 for PoC and staging. Managed service only when its minor is >= 18.7 or a written risk acceptance exists. *Why:* L12; RLS fix is in 18.7. *Replaces:* Closes secops-C3; from secops-D9.
- **D-095 Backup role** (P9): Where BYPASSRLS is unavailable, add backup_read SELECT policies TO app_backup and dump with --enable-row-security; the meta-test allowlists exactly those policies. *Why:* Managed master roles may lack BYPASSRLS. *Replaces:* Closes secops-C4; from secops-D10.
- **D-096 Backups** (P8-P9): P8: pg_dump plus age, weekly restore test into scratch with catalog test, audit verify and ledger replay. P9+: pgBackRest >= 2.60.1, encrypted, two repos, archive_timeout 60. *Why:* PITR gives the RPO proposal. *Replaces:* from secops-D11.
- **D-097 Cloud provider** (P9): Recommendation only, owner decides: single VM at a flat-egress Indian region for PoC; Indian-resident provider if residency or GPU needs it; hyperscaler if Object Lock or multi-AZ needed. Chosen per tenant region; do not assume one provider. *Why:* Egress is a top cost lever. *Replaces:* Closes scale-C9; from secops-D13.
- **D-098 UAE** (P11b): Signup blocked for UAE until counsel and provider review. No single region is used as the sole region there. *Why:* Transfer and storage rules unresolved. *Replaces:* from secops-D14.
- **D-103 Observability stack** (P8, P11a): Code emits structured logs, /metrics and optional OTel from P1; no collectors on this PC. P11a: Prometheus, Alertmanager, OTel Collector, VictoriaLogs, Jaeger; Grafana unmodified and internal. No per-tenant metric labels. *Why:* Low RAM; Apache-2.0 tools. *Replaces:* from secops-D20.
- **D-107 Public host names** (P9): app., api., admin., dl. plus <node>-<region>.ingest.<d> and <node>-<region>.media.<d>. api exposes only /edge/v1. Firewall sheet lists *.ingest.<d> and *.media.<d>. *Why:* Single-label wildcard fits firewalls and certificates. *Replaces:* ingest-{node}., m<n>.media., ingest.<region>. variants.
- **D-120 Recorder credential rotation** (P5): New version is candidate; one canary verifies it before the old one is erased; a failure keeps the old one and counts in the lockout budget. *Why:* Avoids outage and lockout on typos. *Replaces:* from edge-D12.
- **D-136 Planes** (P4): Control, media, live playback and recorded playback use separate hosts, credentials and failure domains. Agent fails closed: new view and ai sessions are denied after 120 s stale, new publish after 900 s, unsynced = deny all. All existing sessions (publish, view, support, ai) are kicked after 900 s stale. Revocation bound = 5 s synced, 900 s unsynced, stated in UI and timings. *Why:* Brief B 8. *Replaces:* from media-D1; keeps H5.
- **D-155 Evidence integrity** (P6-P8): Evidence slots are issued after capture: POST /internal/v1/evidence/slots {lease_token,purpose,variant,size,sha256} returns one PUT with x-amz-checksum-sha256, exact Content-Length and If-None-Match:* at the final key; complete requires the store checksum = declared sha256 (integrity ok at write); fs provider does exclusive create plus hash. Export re-hashes every object; 1 % daily re-hash; mismatch alerts. Providers without conditional PUT + checksum fail the ObjectStore contract suite. No legal-admissibility claim. *Why:* Brief B 16. *Replaces:* from secops-D8; replaces self-declared integrity and reusable presigned PUT.
- **D-221 Definer access matrix** (P1): backend/tests/isolation/expected_catalog.py DEFINER_ACCESS {function: [(table, command, columns)]} is the only source. create_definer_function() generates policies definer_<cmd> TO app_definer (narrowest command, USING true) and column grants; the meta-test compares exactly. No BYPASSRLS, no FOR ALL definer policy. Each function version is listed (invite_accept v1 0006, v2 0008, v3 0020; session_resolve v1 0005, v2 0008, v3 0020). ISO-16 runs every definer against 2 seeded tenants. *Why:* NOBYPASSRLS definers would otherwise read 0 rows. *Replaces:* Closes SEC-R01; definer allowlist without policies.
- **D-222 Eraser principal** (P1 helper, P7 expiry, P8 purge): Erasure (evidence expiry, customer evidence delete, tenant purge) runs only in `worker --queue erasure` with DB role app_eraser (LOGIN, NOBYPASSRLS; AIV_DB_ERASER_DSN) and S3 eraser key (AIV_S3_ERASER_KEY_FILE: DeleteObject, DeleteObjectVersion, ListBucketVersions, AbortMultipartUpload on t/* in every bucket incl. replicas). Every tenant_id table gets erase_select and erase_delete TO app_eraser (tenant predicate) and grants; class P/D via listed definers. The runtime S3 key has no delete. expected_catalog.py classifies every table delete|anonymise|retain; unlisted = CI failure. *Why:* A definer purge could certify an erasure that did not happen; the runtime key cannot delete versions. *Replaces:* Closes SEC-R02, SEC-R03; replaces purge allowlist and runtime canary.
- **D-223 Registration** (P2): POST /auth/register takes no password or display name. Password and display name are set at /register/complete after mailbox proof. Completion consumes all other open requests for that e-mail. Existing users get an account-exists mail behind a uniform 202. home_region, subdivision and accepted_documents[{id,sha256}] are captured at register; a cross_border consent is written at completion when the region country differs from the tenant country. *Why:* Prevents account pre-hijacking; captures residency at signup. *Replaces:* Closes SEC-R06, CF-10; password at register.
- **D-224 Platform admin activation** (P2): Platform admins activate only through platform.admin_tokens (activate, totp_reset, password_reset; 24 h; single use). No admin sets another admin's password. TOTP enrolment needs stage=enroll from such a token. reset_totp revokes sessions and grants in use, notifies all owners, and needs a second owner when >= 2 active owners exist. First owner via `aiv admin bootstrap` (one-time link on console). *Why:* No password-only enrolment path. *Replaces:* Closes SEC-R07; login next:enroll.
- **D-225 Token typing and key purposes** (P3-P8): Every JWT/JWS has typ and aud: device dt+jwt aud edge; lease lease+jwt aud internal with purpose ai|frame|clip, sub=service_account_id, fence or job id; media mt+jwt aud media; manifest; probe; RevocationNotice rev+jws. Verifiers require typ, aud, purpose = route and sub = authenticated account. Keyring purposes device_token, lease, media_ticket, manifest, probe, revocation; each process loads only the purposes it signs. The revocation key certificate (120 d validity, 90 d rotation) is signed by one of the 2 pinned offline Ed25519 update keys; online keys cannot extend the chain. *Why:* Blocks cross-type replay; online keys cannot extend wipe authority. *Replaces:* Closes SEC-R13; folds the RevocationNotice key overlap.
- **D-226 Secret responses and idempotency** (P2): Operations marked x-secret-response (pairing code, service-account secret, TOTP secret, recovery codes, activation links) store only status and resource_id in the idempotency store; a replay returns 409 already_used with the id. Tenant store PK(tenant_id,principal_id,operation_id,key); platform.idempotency_keys PK(admin_user_id,operation_id,key). *Why:* The idempotency store must not keep one-time secrets. *Replaces:* Closes SEC-R21.
- **D-227 Profile classes** (P2): Every operation carries x-profile create|edit|operate|protect|read. protect (disable or remove user, narrow scope, revoke session, edge or grant, deny grant, withdraw consent, forwarding or AI off, password, MFA, logout) is allowed in every profile except closed, and only for company admins in blocked and closing. limited denies create. Company admins may export in blocked and closing. TEN-04 is generated from x-profile. *Why:* Protective actions must work in restricted profiles. *Replaces:* Closes SEC-R16; owner export-release endpoint rejected.
- **D-228 Shared tenant objects** (P5): Writing or deleting a schedule or notification rule requires every current reference and target to be in the caller's AccessScope (403 schedule_out_of_scope / rule_out_of_scope). site_id NULL, all_targets or multi-site targets need scope all. used_by and targets outside scope are hidden (null). A site-bound schedule may be referenced only by objects of that site (422 invalid_reference). *Why:* Site-scoped managers must not edit tenant-wide objects. *Replaces:* Closes SEC-R10.
