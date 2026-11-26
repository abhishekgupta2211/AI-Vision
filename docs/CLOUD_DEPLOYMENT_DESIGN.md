# Cloud deployment design

> **Status: DESIGN.** Generated on 2026-11-26 from the reviewed blueprint v2. Nothing described here is implemented or tested yet; every capability is PLANNED, SIMULATED-ONLY, HARDWARE-DEPENDENT, PROVIDER-DEPENDENT, CLOUD-DEPENDENT, DEFERRED or UNAVAILABLE until its named test passes.
> Phase(s): P8, P9, P11a, P11b. Where this document and [DECISIONS_LOG.md](DECISIONS_LOG.md) differ, the decision log wins (D-001).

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

## 2. Gap rows closed by this design (8)

Brief-B sections: 20. Full matrix: [GAP_MATRIX.md](delivery/GAP_MATRIX.md).

#### SEC-B20-01: Development, staging and production environments

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P1 dev; P8 deploy files; P11a staging and production
- **Capability status:** PLANNED(P1); CLOUD-DEPENDENT(P11a)
- **Gap:** Dev profiles and a VM sketch existed; staging and account separation undefined.
- **Solution:** Dev profiles on this PC (A, M) with HTTPS dev CA; AIV_ENV guard: production start fails on dev-only flags; staging has synthetic tenants only; separate accounts, keys and buckets for staging and production in P11a.
- **Where (components, DB, API, UI):** aiv.ps1 profiles, settings, infrastructure/*; no table; no API; env banner outside production
- **Acceptance tests:** T-SEC-31, SCY-05
- **External dependencies and risk:** Cloud accounts; staging cost, run on demand

#### SEC-B20-02: Cloud provider evaluation and region selection

- **Status in first plan:** MISSING
- **Phase:** P9
- **Capability status:** CLOUD-DEPENDENT(P9)
- **Gap:** No provider compared; egress cost and storage prerequisites ignored.
- **Solution:** Provider matrix with list prices; recommendation only: single flat-egress VM in an Indian region for PoC, Indian-resident provider for residency or GPU, hyperscaler for Object Lock or multi-AZ; catalog.regions; owner decides.
- **Where (components, DB, API, UI):** CLOUD_DEPLOYMENT_DESIGN; catalog.regions (country, buckets); GET /api/v1/regions; region picker at signup
- **Acceptance tests:** T-SEC-32, OPS-05
- **External dependencies and risk:** Owner decision and quotes; provider must support conditional PUT and checksum

#### SEC-B20-03: DNS, TLS certificates and reverse proxy with ingest on 443

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P8 files; P9 run
- **Capability status:** CLOUD-DEPENDENT(P9)
- **Gap:** Host list existed; no CAA/DNSSEC, ingest renewal, PROXY protocol or issuance trust gate.
- **Solution:** Hosts app., api., admin., dl., <node>-<region>.ingest/.media; CAA+DNSSEC; ACME renew at 1/3 life, alert < 25 %; MediaMTX file-watch reload; HAProxy SNI passthrough + PROXY protocol; deploy gate checks chains vs oldest edge bundle.
- **Where (components, DB, API, UI):** Caddy, HAProxy, MediaMTX; no table; no API; network sheet in NETWORKING_ARCHITECTURE
- **Acceptance tests:** T-SEC-14, T-SEC-33, T-SEC-34, T-EDGE-64
- **External dependencies and risk:** Domain and DNS control, VM; wrong proxy trust list spoofs client IPs (RK-40)

#### SEC-B20-05: API, media gateway, AI worker, PostgreSQL and object storage deployment

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P9 single VM; P11a production; P11b pools
- **Capability status:** CLOUD-DEPENDENT(P9)
- **Gap:** Compose for one VM only; no staging/production topology or placement rules.
- **Solution:** P9 single VM: HAProxy, Caddy, API, MediaMTX+agent pair, AI worker, self-hosted PG 18.7, managed S3; P11a production: stateless API x2+, media nodes by own hostname, AI in the media node's zone, PITR; P11b pools.
- **Where (components, DB, API, UI):** infrastructure/*, deployment docs; media.media_nodes, platform.ai_workers (az); no API; admin /media, /ai
- **Acceptance tests:** T-SEC-34, T-SEC-35, OPS-05
- **External dependencies and risk:** VMs, S3, managed PG >= 18.7 or risk acceptance; cross-zone AI traffic cost

#### SEC-B20-06: Load balancing and horizontal scaling of API, media, AI, jobs, notifications

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P4 placement; P8 drain; P11b fleet
- **Capability status:** CLOUD-DEPENDENT(P11b)
- **Gap:** Only 'designed later'; no signals, drain protocol, triggers or zone rules.
- **Solution:** API stateless least-conn; media nodes never behind an LB, placed by budgets and drained via PATCH (epoch+1); SKIP LOCKED workers; AI leases prefer same az, cross-az after 30 s; Valkey, PgBouncer, partitions at D-100 triggers.
- **Where (components, DB, API, UI):** assignment service, LB, workers; media.media_nodes budgets, az; PATCH /admin/v1/media-nodes/{node_id}, GET /admin/v1/capacity; admin /media
- **Acceptance tests:** T-SEC-36, T-MEDIA-20, T-SCL-74
- **External dependencies and risk:** Load rig and cloud; thresholds are estimates until L4-E

#### SEC-B20-09: CI/CD with environments, approvals, migrations and rollback

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P1 lint core; P8 files; P11a run with approvals
- **Capability status:** CLOUD-DEPENDENT(P11a)
- **Gap:** CI jobs only; no deploy, approval, expand/contract or rollback rules.
- **Solution:** Build once and sign; staging, approval, restore point, expand migration, rolling deploy, canary; migration_lint on expand/contract/data headers; contract after 1 release and 7 d; rollback = image N-1, never down-migrate.
- **Where (components, DB, API, UI):** .github/workflows, tools/migration_lint.py; migration headers; no API; no UI
- **Acceptance tests:** T-SEC-38, T-SEC-39, SCY-05
- **External dependencies and risk:** Private repo and runners; reviewer rule needs Enterprise, fallback signed tag

#### SEC-B20-10: Backup, backup encryption and verification, PITR, DR with RPO/RTO proposals

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P8 dump and restore test; P9 PITR; P11a production; P11b HA
- **Capability status:** PLANNED(P8); CLOUD-DEPENDENT(P9)
- **Gap:** Nightly dump only; no key custody, PITR, restore checks, RPO/RTO or erasure-safe restore.
- **Solution:** P8 pg_dump piped to age (2 recipients), weekly scratch restore with catalog test, audit verify and replay-ledger gate (D-060); P9 pgBackRest AES-256, 2 repos, WAL 60 s; DR-1..7 drills; RPO/RTO proposals per D-104.
- **Where (components, DB, API, UI):** infrastructure/db, internal ops API; ops.backup_runs, platform.replay_ledger; GET /admin/v1/backups, POST /internal/v1/ops/backup-runs; admin backups
- **Acceptance tests:** T-SEC-24, T-SEC-25, T-SEC-40, T-SEC-55, OPS-01
- **External dependencies and risk:** Second bucket, two key custodians; lost backup key = lost backups (RK-39)

#### SEC-B20-11: No multi-region production readiness claim until implemented and tested

- **Status in first plan:** COVERED
- **Phase:** P2 parser; P11b cells
- **Capability status:** DEFERRED(P11b)
- **Gap:** No claim made; cell model was undefined.
- **Solution:** One cell per region (DB, API, workers, media, AI, buckets, keys); v1 runs one cell, no cross-cell identity DB; pairing parser accepts a cell prefix; status cap blocks any multi-region claim until its own run passes.
- **Where (components, DB, API, UI):** docs, max_status.py; catalog.regions (cell_host); no API; no UI
- **Acceptance tests:** T-SEC-41, T-SCL-50
- **External dependencies and risk:** Second region; marketing overclaim

## 3. API operations (0)

No operation area is owned by this document; see [API_SPECIFICATION.md](API_SPECIFICATION.md).

## 4. Data model (0 tables)

No table is owned by this document; see [DATABASE_SCHEMA.md](DATABASE_SCHEMA.md).

## 5. Acceptance rows (2)

| Id | Title | Phase | Level | Here (stand-in) | Best status here | Pass criterion | Evidence artefact | Covers |
|---|---|---|---|---|---|---|---|---|
| OPS-05 | Single-VM deploy, real client IP, certificates, provider review | P9 | L3 | partial. Certificate file reload only | PARTIAL; AWAITING-CLOUD, AWAITING-NETWORK | Scan shows 443, 80, 8189, restricted 22 only; internal, MTX API, metrics, PG unreachable; M1-REAL path from a second network; API, agent, audit record the real IP, spoofed X-Forwarded-For and PROXY ignored; key-then-cert swap keeps sessions, bad pair keeps old; real ACME renewal; price and PG-minor sources re-read <=30 d before decision; deploy gate verifies api, ingest and dl chains against the oldest supported trust bundle | scan, renewal log | T-SEC-14, T-SEC-32, T-SEC-33, T-SEC-34; B20 |
| OPS-06 | PITR, failover, drain and rollback drills | P9 PITR; P11a failover and rollback; P11b drain | L3, L4 | no. Local drain logic in MED-07 | AWAITING-CLOUD | PITR loses <=5 min markers, repo unreadable without cipher, RTO measured vs 4 h proposal; PG primary kill 0 acknowledged loss, back <=15 min, chain verifies; drain gap <=15 s per stream, no claimed clip lost; node-loss rehome p95 <=120 s from kill; bad deploy rolls back N-1 <=10 min, no downgrade, no WS storm | drill reports | T-SEC-25, T-SEC-35, T-SEC-36, T-SEC-39; B20, B26.L4 |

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
- **D-100 Scale triggers** (P11b): Valkey when outbox lag p95 > 2 s or API replicas > 8. events partition at 30M rows. Segment manifests at 30M rows. Per-worker lease renewal above 200 lease updates/s. None earlier. *Why:* L12; measured triggers. *Replaces:* from scale-D15.
- **D-103 Observability stack** (P8, P11a): Code emits structured logs, /metrics and optional OTel from P1; no collectors on this PC. P11a: Prometheus, Alertmanager, OTel Collector, VictoriaLogs, Jaeger; Grafana unmodified and internal. No per-tenant metric labels. *Why:* Low RAM; Apache-2.0 tools. *Replaces:* from secops-D20.
- **D-104 RPO and RTO** (P8-P11a): Proposals only. Control DB: PC 24 h / 4 h; VM 5 min / 4 h; production 1 min / 15 min AZ, 15 min / 24 h region. Media buffer is lost. Measured in DR drills before any claim. *Why:* Brief B 20. *Replaces:* none (new).
- **D-107 Public host names** (P9): app., api., admin., dl. plus <node>-<region>.ingest.<d> and <node>-<region>.media.<d>. api exposes only /edge/v1. Firewall sheet lists *.ingest.<d> and *.media.<d>. *Why:* Single-label wildcard fits firewalls and certificates. *Replaces:* ingest-{node}., m<n>.media., ingest.<region>. variants.
- **D-136 Planes** (P4): Control, media, live playback and recorded playback use separate hosts, credentials and failure domains. Agent fails closed: new view and ai sessions are denied after 120 s stale, new publish after 900 s, unsynced = deny all. All existing sessions (publish, view, support, ai) are kicked after 900 s stale. Revocation bound = 5 s synced, 900 s unsynced, stated in UI and timings. *Why:* Brief B 8. *Replaces:* from media-D1; keeps H5.
- **D-155 Evidence integrity** (P6-P8): Evidence slots are issued after capture: POST /internal/v1/evidence/slots {lease_token,purpose,variant,size,sha256} returns one PUT with x-amz-checksum-sha256, exact Content-Length and If-None-Match:* at the final key; complete requires the store checksum = declared sha256 (integrity ok at write); fs provider does exclusive create plus hash. Export re-hashes every object; 1 % daily re-hash; mismatch alerts. Providers without conditional PUT + checksum fail the ObjectStore contract suite. No legal-admissibility claim. *Why:* Brief B 16. *Replaces:* from secops-D8; replaces self-declared integrity and reusable presigned PUT.
- **D-221 Definer access matrix** (P1): backend/tests/isolation/expected_catalog.py DEFINER_ACCESS {function: [(table, command, columns)]} is the only source. create_definer_function() generates policies definer_<cmd> TO app_definer (narrowest command, USING true) and column grants; the meta-test compares exactly. No BYPASSRLS, no FOR ALL definer policy. Each function version is listed (invite_accept v1 0006, v2 0008, v3 0020; session_resolve v1 0005, v2 0008, v3 0020). ISO-16 runs every definer against 2 seeded tenants. *Why:* NOBYPASSRLS definers would otherwise read 0 rows. *Replaces:* Closes SEC-R01; definer allowlist without policies.
- **D-222 Eraser principal** (P1 helper, P7 expiry, P8 purge): Erasure (evidence expiry, customer evidence delete, tenant purge) runs only in `worker --queue erasure` with DB role app_eraser (LOGIN, NOBYPASSRLS; AIV_DB_ERASER_DSN) and S3 eraser key (AIV_S3_ERASER_KEY_FILE: DeleteObject, DeleteObjectVersion, ListBucketVersions, AbortMultipartUpload on t/* in every bucket incl. replicas). Every tenant_id table gets erase_select and erase_delete TO app_eraser (tenant predicate) and grants; class P/D via listed definers. The runtime S3 key has no delete. expected_catalog.py classifies every table delete|anonymise|retain; unlisted = CI failure. *Why:* A definer purge could certify an erasure that did not happen; the runtime key cannot delete versions. *Replaces:* Closes SEC-R02, SEC-R03; replaces purge allowlist and runtime canary.
- **D-223 Registration** (P2): POST /auth/register takes no password or display name. Password and display name are set at /register/complete after mailbox proof. Completion consumes all other open requests for that e-mail. Existing users get an account-exists mail behind a uniform 202. home_region, subdivision and accepted_documents[{id,sha256}] are captured at register; a cross_border consent is written at completion when the region country differs from the tenant country. *Why:* Prevents account pre-hijacking; captures residency at signup. *Replaces:* Closes SEC-R06, CF-10; password at register.
- **D-224 Platform admin activation** (P2): Platform admins activate only through platform.admin_tokens (activate, totp_reset, password_reset; 24 h; single use). No admin sets another admin's password. TOTP enrolment needs stage=enroll from such a token. reset_totp revokes sessions and grants in use, notifies all owners, and needs a second owner when >= 2 active owners exist. First owner via `aiv admin bootstrap` (one-time link on console). *Why:* No password-only enrolment path. *Replaces:* Closes SEC-R07; login next:enroll.
- **D-225 Token typing and key purposes** (P3-P8): Every JWT/JWS has typ and aud: device dt+jwt aud edge; lease lease+jwt aud internal with purpose ai|frame|clip, sub=service_account_id, fence or job id; media mt+jwt aud media; manifest; probe; RevocationNotice rev+jws. Verifiers require typ, aud, purpose = route and sub = authenticated account. Keyring purposes device_token, lease, media_ticket, manifest, probe, revocation; each process loads only the purposes it signs. The revocation key certificate (120 d validity, 90 d rotation) is signed by one of the 2 pinned offline Ed25519 update keys; online keys cannot extend the chain. *Why:* Blocks cross-type replay; online keys cannot extend wipe authority. *Replaces:* Closes SEC-R13; folds the RevocationNotice key overlap.
- **D-226 Secret responses and idempotency** (P2): Operations marked x-secret-response (pairing code, service-account secret, TOTP secret, recovery codes, activation links) store only status and resource_id in the idempotency store; a replay returns 409 already_used with the id. Tenant store PK(tenant_id,principal_id,operation_id,key); platform.idempotency_keys PK(admin_user_id,operation_id,key). *Why:* The idempotency store must not keep one-time secrets. *Replaces:* Closes SEC-R21.
