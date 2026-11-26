# Observability and disaster recovery

> **Status: DESIGN.** Generated on 2026-11-26 from the reviewed blueprint v2. Nothing described here is implemented or tested yet; every capability is PLANNED, SIMULATED-ONLY, HARDWARE-DEPENDENT, PROVIDER-DEPENDENT, CLOUD-DEPENDENT, DEFERRED or UNAVAILABLE until its named test passes.
> Phase(s): P8, P11a. Where this document and [DECISIONS_LOG.md](DECISIONS_LOG.md) differ, the decision log wins (D-001).

## Contents

1. Design
2. Gap rows closed by this design
3. API operations
4. Data model
5. Acceptance rows
6. Decisions referenced

## 1. Design

This area has no separate narrative; its design is the set of gap-row solutions below, the operations, tables and acceptance rows listed in this document, and the decisions referenced.

## 2. Gap rows closed by this design (7)

Brief-B sections: 22. Full matrix: [GAP_MATRIX.md](delivery/GAP_MATRIX.md).

#### SEC-B22-01: Edge, recorder, camera and stream health

- **Status in first plan:** COVERED
- **Phase:** P3-P5 core (● core gate of this phase)
- **Capability status:** PLANNED(P4)
- **Gap:** None; coalesced writes and stale-as-unknown rules made explicit.
- **Solution:** Pure status derivation with reason, since and freshness; agent posts 5 s, DB writes changed or > 60 s old rows; node down only at > 60 s and failing forwards; UI shows Unknown after 60 s without SSE; status_transitions history.
- **Where (components, DB, API, UI):** domain/status.py, sweeper; stream_runtime, status_transitions; /api/v1/cameras/{id}, /edges/{id}, /cameras/{id}/status-history; StatusBadge
- **Acceptance tests:** T-SEC-48, T-EVT-02, T-EVT-03, AC-20
- **External dependencies and risk:** None; false online if a stale rule is skipped (RK-18)

#### SEC-B22-02: Media gateway, AI worker, database and storage health

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P8 completion
- **Capability status:** PLANNED(P8)
- **Gap:** Only readyz and worker heartbeats.
- **Solution:** ops.component_heartbeats for every instance; synthetic probes: hook self-test, S3 put/get on a probe prefix (lifecycle expiry), SMTP NOOP, PG; AI fresh = last_seen <= 45 s and frame_age <= 15 s; stale = unknown.
- **Where (components, DB, API, UI):** workers, agents, health aggregator; ops.component_heartbeats, platform.ai_workers; GET /admin/v1/system/health, /readyz; admin /system
- **Acceptance tests:** T-SEC-48, T-SCL-51, OPS-02
- **External dependencies and risk:** None; probe cost small; storage outage must degrade evidence only

#### OPS-B22-N: Notification delivery health and dead-letter visibility

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P7 deliveries; P8 metrics and alerts
- **Capability status:** PLANNED(P7)
- **Gap:** Only a queue-usage metric existed.
- **Solution:** Delivery metrics by channel and outcome, circuit state, oldest queued age and dead count; accepted is not delivered; tenant DeliveryLog with retry; admin provider page with counts only; alert rules on dead and lag.
- **Where (components, DB, API, UI):** worker metrics, notify engine; notification_deliveries, notification_attempts; /api/v1/notification-deliveries, /admin/v1/notification-providers
- **Acceptance tests:** T-EVT-44, T-EVT-48, NOT-04
- **External dependencies and risk:** SMTP provider; critical alert accepted but not delivered (RK-31)

#### SEC-B22-03: Structured logs, metrics, tracing, SLIs and alerts (incl. 20 monitoring)

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P1 core logs; P8 rules; P11a stack (● core gate of this phase)
- **Capability status:** PLANNED(P1); CLOUD-DEPENDENT(P11a)
- **Gap:** JSON logs and alert sketch; no SLOs, rule tests, trace path or monitoring stack.
- **Solution:** JSON logs redacted, with correlation_id from P1; /metrics without tenant labels; OTel no-op unless endpoint set; SLI table and alert rules with promtool tests (P8); P11a stack Prometheus, Alertmanager, OTel, VictoriaLogs, Jaeger.
- **Where (components, DB, API, UI):** core/logging, core/metrics, core/otel.py, infrastructure/monitoring; no table; /metrics (private bind); no UI
- **Acceptance tests:** T-SEC-37, T-SEC-49, OPS-04
- **External dependencies and risk:** Monitoring VM and on-call owner; no collectors on this PC (RAM)

#### SEC-B22-04: Reconnection and circuit breakers

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P3 edge WS; P4 core media; P8 breakers (● core gate of this phase)
- **Capability status:** PLANNED(P4)
- **Gap:** Recorder circuit and WS backoff only; one 60 s cap broke the 30 s recovery gate; no SMTP or store breaker.
- **Solution:** Backoff by cause: transport cap 8 s plus staggered retry on network change, admission denial cap 60 s, WS 10 s then 60 s; redial guard deletes dead paths <= 3 s; one Breaker class for SMTP, object store and providers.
- **Where (components, DB, API, UI):** edge pump, edge WS client, cloud supervisor, core/breaker.py; no table; no API; degraded banner
- **Acceptance tests:** T-MEDIA-05, T-EDGE-38, T-SEC-50, T-MEDIA-50
- **External dependencies and risk:** Real recorders; MediaMTX source retry can lock out a recorder (RK-51)

#### SEC-B22-05: Job retries and dead-letter handling

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P8 completion
- **Capability status:** PLANNED(P8)
- **Gap:** Dead state existed; no inspection, retry, discard or alert.
- **Solution:** jobs.jobs keeps error_class, dead_at and resolution; admin list, retry and discard only via definers jobs.admin_list, admin_retry, admin_discard (no payload), audited; DeadJobs alert; handlers idempotent; AI spool poison rule.
- **Where (components, DB, API, UI):** jobs runtime, platform app; jobs.jobs; GET /admin/v1/system/jobs, POST /admin/v1/system/jobs/{job_id}/{retry|discard}; admin /system jobs
- **Acceptance tests:** T-SEC-51, OPS-03
- **External dependencies and risk:** None; retrying a non-idempotent job (handlers must be idempotent)

#### SEC-B22-07: Incident diagnostics, correlation ids and client error reporting

- **Status in first plan:** MISSING
- **Phase:** P1 ids; P8 lookup and client reports; P11a incidents
- **Capability status:** PLANNED(P8)
- **Gap:** request_id on API only; no cross-component trace, client error reports or incident record.
- **Solution:** request_id and correlation_id carried through API, outbox, jobs, agents; correlation lookup API; ops.error_groups; POST /api/v1/client-reports (header-only CSRF, insert-only); error cards show request id; incident record P11a.
- **Where (components, DB, API, UI):** middleware, jobs, agents, api-client; ops.error_groups, platform.security_incidents (P11a); /admin/v1/diagnostics/correlation/{request_id}
- **Acceptance tests:** T-SEC-52, T-FE-42, T-SAAS-41, OPS-04
- **External dependencies and risk:** None; diagnostics must never expose video or credentials

## 3. API operations (29)

Areas: admin-system, internal-ops, system. ● = core. Full fields are in [API_SPECIFICATION.md](API_SPECIFICATION.md).

| Operation | Permission | Phase | Core | Summary |
|---|---|---|---|---|
| `GET,POST /admin/v1/admins` | admin.admins.manage | P2 | ● | List; create platform admin; activation link by mail (D-224) |
| `PATCH,DELETE /admin/v1/admins/{admin_id}` | admin.admins.manage | P2 | ● | Role, country (owner), disable, reset TOTP, remove; ends grants in use. reset_totp revokes sessions and grants, issues totp_reset token, notifies all owners |
| `POST /admin/v1/admins/{admin_id}/reset-approve` | admin.admins.manage (owner, not the requester) | P2 | ● | A second owner approves a pending reset_totp; issues the totp_reset token |
| `GET /admin/v1/audit-logs` | admin.audit.read | P2 |  | Platform chain |
| `GET /admin/v1/audit-logs/verify` | admin.audit.read | P2 |  | Verify platform or tenant chain (result only) |
| `GET /admin/v1/backups` | admin.system.read | P8 |  | Backup and restore-test history |
| `GET /admin/v1/compliance/jurisdictions` | admin.tenant.read | P8 |  | Jurisdiction file with review status |
| `GET /admin/v1/diagnostics/correlation/{request_id}` | admin.audit.read | P8 |  | Metadata trail of one id |
| `GET /admin/v1/keys` | admin.service_account.manage | P8 |  | Key metadata; never private material |
| `GET,POST /admin/v1/legal-documents` | admin.settings.manage | P8 |  | List; add draft text (added; P2 seeds by CLI) |
| `POST /admin/v1/legal-documents/{document_id}/publish` | admin.settings.manage | P8 |  | Publish; older acceptances become outdated (added) |
| `GET /admin/v1/notification-providers` | admin.notify_provider.manage | P7 |  | Registry, status, circuit, dead counts |
| `GET,PATCH /admin/v1/notification-providers/{provider_key}` | admin.notify_provider.manage | P7 |  | Enable, priority, caps; no secrets |
| `POST /admin/v1/notification-providers/{provider_key}/probe` | admin.notify_provider.manage | P7 |  | Connectivity check |
| `GET,PUT /admin/v1/retention-caps` | admin.settings.manage | P7 |  | Country caps with review evidence |
| `GET /admin/v1/service-accounts` | admin.service_account.manage | P4 |  | List service accounts (CLI does the same from P1) |
| `POST /admin/v1/service-accounts` | admin.service_account.manage | P8 |  | Create over HTTP; core path is CLI `aiv service-account create --kind --region` |
| `PATCH /admin/v1/service-accounts/{service_account_id}` | admin.service_account.manage | P4 |  | Disable or enable; denylist worker, node; HTTP is full, CLI is the core path |
| `POST /admin/v1/service-accounts/{service_account_id}/rotate` | admin.service_account.manage | P8 |  | New secret once; old valid 24 h (emergency 0) |
| `GET /admin/v1/settings` | admin.settings.manage | P2 |  | Typed registry with consumer |
| `PUT /admin/v1/settings/{setting_key}` | admin.settings.manage | P2 |  | Set value |
| `GET /admin/v1/system/errors` | admin.system.read | P8 |  | Error groups |
| `GET /admin/v1/system/health` | admin.system.read | P8 |  | Component health; stale = unknown |
| `GET /admin/v1/system/jobs` | admin.system.read | P8 |  | Dead-letter list via jobs.admin_list definer (no payload column) |
| `POST /admin/v1/system/jobs/{job_id}/{retry\|discard}` | admin.job.retry | P8 |  | Requeue or discard dead job via jobs.admin_retry / jobs.admin_discard |
| `POST /admin/v1/uploads` | admin.compat.manage \| admin.release.manage by kind | P5 |  | Create upload slot (added) |
| `PUT /admin/v1/uploads/{token}` | one-time token + admin session | P5 |  | fs provider target (S3 presigned otherwise) (added) |
| `POST /internal/v1/ops/backup-runs` | @service ops | P8 |  | Backup tool reports a run |
| `GET /{healthz\|readyz\|metrics}` | loopback or private bind | P1 | ● | Every app: process, dependencies, Prometheus; never routed by Caddy |

## 4. Data model (9 tables)

Full columns, keys and policies are in [DATABASE_SCHEMA.md](DATABASE_SCHEMA.md).

| Table | Migration | Phase | Purpose | RLS / erasure |
|---|---|---|---|---|
| `jobs.jobs` | 0004 | P1 core | Job queue with dead letters | D (incl. jobs.admin_list/admin_retry/admin_discard 0004, EXECUTE app_platform, no payload column); erasure delete via purge_step |
| `jobs.outbox` | 0004 | P1 core | Transactional hints for SSE and fan-out | T+D +E |
| `jobs.schedules` | 0004 | P1 core | Internal periodic job definitions, not customer schedules | D |
| `ops.backup_runs` | 0021 | P8 completion | Backup and restore-test evidence | P+D |
| `ops.component_heartbeats` | 0004 | P1 core | Single process and dependency health source | D (ops.heartbeat write, ops.system_health read) |
| `ops.error_groups` | 0021 | P8 completion | Grouped system errors for Super Admin | D write by ops.error_hit; SELECT app_platform |
| `ops.provider_callbacks` | 0025 | P10 | Replay-safe notification callbacks | D |
| `ops.rate_limits` | 0004 | P1 core | Counters for security-sensitive kinds only | D |
| `ops.replay_jti` | 0004 | P1 core | Single-use JWT ids | D |

## 5. Acceptance rows (4)

| Id | Title | Phase | Level | Here (stand-in) | Best status here | Pass criterion | Evidence artefact | Covers |
|---|---|---|---|---|---|---|---|---|
| OPS-01 | Encrypted backup, restore rehearsal, erasure replay | P8 completion | L1 db | yes. Stand-in: local disk as offsite | PASS-LOCAL; offsite AWAITING-CLOUD | age file unreadable without key; scratch restore passes counts, catalog meta-test, audit verify, 50-object hash; restore gate before readiness replays every replay_ledger object newer than the backup (0 resurrected rows and objects), revokes all browser and admin sessions and open grants, deletes auth and admin tokens, marks service accounts rotate_required and adds 1,000,000 to stream epochs, edge desired_version and next_command_seq; revoked device, disabled user and withdrawn consent stay denied while the edge accepts new desired state and commands; system.restored audit row; duration and restore_fence_at stored in backup_runs | backup_runs row | T-SEC-24, T-SEC-40, T-SEC-55, T-SAAS-39, T-SCL-49; B19.15, B20, B22 |
| OPS-02 | Health truth, alerts, provider outage view | P8 completion | L1 fault | partial. promtool in CI | PARTIAL; AWAITING-CI | Each killed component (edge, recorder, camera, stream, node, AI, DB, storage, notify) leaves ok within its freshness limit and shows unknown or failed; every rule has fire and no-fire test; provider circuit opens <=60 s, admin page shows it, queue drains, expired not sent | kill matrix | T-SEC-48, T-SEC-49, T-SCL-51, T-EVT-48; B22 |
| OPS-03 | Breakers, dead letters, fault matrix, 15-min soak | P8 completion | L1 fault | yes. Stand-in: fault proxy | PASS-SIMULATED | SMTP and object-store breakers open, half-open, close while ingest continues; poison job dead at max, redacted, retry/discard audited; throttle, blackhole, RST, half-open, API/PG/MediaMTX/agent/connector kill, recorder off, 453, 5 min skew, ticket expiry, duplicate connector, malformed hook each end in the tabled state; 4 streams 15 min no leak | fault report | T-SEC-50, T-SEC-51, delivery 7.4, F15 (reduced); B22 |
| OPS-04 | Logs, metrics, correlation, client reports | P1 core logs; P8 | L1 | yes. No stand-in | PASS-LOCAL | Canary secrets never logged; no tenant or camera metric labels; request_id on each line; OTel off adds no thread; one stream-test id found in API log, command, edge log, result, audit, diagnostics; client error arrives once with route template, no ids or query; CSP report accepted | trail JSON | T-SEC-37, T-SEC-52, T-FE-42; B22 |

## Decisions referenced in this document

Full text from the decision log, which is authoritative.

- **D-001 Precedence** (P0): Order: owner brief B, lead rulings L1-L17, this log, area annexes, critic section 6, earlier designs, research, original plan. Where an annex, table, endpoint list or test text differs from this log, this log wins; use the alias list. *Why:* One source of truth for the merge. *Replaces:* All area decision lists as separate authorities.
- **D-224 Platform admin activation** (P2): Platform admins activate only through platform.admin_tokens (activate, totp_reset, password_reset; 24 h; single use). No admin sets another admin's password. TOTP enrolment needs stage=enroll from such a token. reset_totp revokes sessions and grants in use, notifies all owners, and needs a second owner when >= 2 active owners exist. First owner via `aiv admin bootstrap` (one-time link on console). *Why:* No password-only enrolment path. *Replaces:* Closes SEC-R07; login next:enroll.
