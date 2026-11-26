# Multi-tenant architecture

> **Status: DESIGN.** Generated on 2026-11-26 from the reviewed blueprint v2. Nothing described here is implemented or tested yet; every capability is PLANNED, SIMULATED-ONLY, HARDWARE-DEPENDENT, PROVIDER-DEPENDENT, CLOUD-DEPENDENT, DEFERRED or UNAVAILABLE until its named test passes.
> Phase(s): P2 (schema P1-P3; cameras-mode UI P5; custom roles P8). Where this document and [DECISIONS_LOG.md](DECISIONS_LOG.md) differ, the decision log wins (D-001).

## Contents

1. Design
2. Gap rows closed by this design
3. API operations
4. Data model
5. Acceptance rows
6. Decisions referenced

## 1. Design

**Status.** Design only. Schema in migrations 0001-0008 (P1-P3); cameras-mode UI in P5; custom roles in P8.

**Cardinalities and constraints**

| Parent to child | Cardinality | Enforced by |
|---|---|---|
| Platform to Tenant | 1:n | uuidv7 id, unique ref, home_region FK + immutable trigger (D-036) |
| Tenant to Company | 1:1..n (v1 exactly 1) | partial UNIQUE default company; POST company P10 (D-018) |
| Company to Site | 1:n | sites.company_id NOT NULL, composite FK |
| Site to Edge device | 1:n | edge bound to (tenant, site) for life; moving = revoke and re-pair |
| Site to Recorder | 1:n | fk3 (tenant_id, site_id, id); device_uid unique per site among non-deleted |
| Edge to Recorder | 0..1 : 0..8 | edge_device_id NULL = unassigned; one active edge, same site; reassign stops streams, epoch+1, credential superseded (D-019, D-129) |
| Recorder to Camera channel | 1:n | channel_key partial UNIQUE WHERE deleted_at IS NULL; a deleted channel is never revived (D-122) |
| Channel to Stream | 1:1..2 | main/sub; exactly one forwarded profile, default sub (D-143) |
| Edge to forwarded streams | 8/16/32 by host tier | default max_streams 16 (D-129) |
| Channel to AI configuration | 1:0..n | UNIQUE(tenant, channel, module) |
| User to Tenant | n:n | memberships UNIQUE(tenant_id, user_id) |
| Membership to scope | one mode | all, sites, or cameras (max 500 resolved, D-023) |
| Tenant to Subscription | 1 open + history | partial UNIQUE |
| Support ticket to Grant | 1:n | ticket_id NOT NULL; 1-16 cameras |

Isolation base (D-034, D-221, D-222): shared schema, composite (tenant_id, id) keys, RLS ENABLE+FORCE on every tenant table, no runtime superuser or BYPASSRLS, definer policies generated from one access matrix, separate app_eraser role. RLS is tenant-only; site and camera scope is enforced by AccessScope.

```mermaid
classDiagram
  direction LR
  class Tenant {
    ref unique
    home_region immutable
    service_profile
  }
  class Membership {
    role_key or custom_role_id
    scope_mode
  }
  class CameraChannel {
    channel_key unique per recorder
    forwarding_enabled
  }
  Platform "1" --> "0..*" Tenant
  Tenant "1" --> "1..*" Company : v1 exactly 1
  Company "1" --> "0..*" Site
  Site "1" --> "0..*" EdgeDevice
  Site "1" --> "0..*" Recorder
  EdgeDevice "0..1" --> "0..8" Recorder : serves, same site
  Recorder "1" --> "0..*" CameraChannel
  CameraChannel "1" --> "1..2" Stream : main or sub
  CameraChannel "1" --> "0..*" AiConfiguration : one per module
  User "1" --> "0..*" Membership
  Tenant "1" --> "0..*" Membership
  Membership "0..*" --> "0..*" Site : sites mode
  Membership "0..*" --> "0..500" CameraChannel : cameras mode
  Membership "0..*" --> "0..*" CameraGroup : access groups only
  CameraGroup "0..*" --> "0..*" CameraChannel
```

**Built-in roles** (levels T tenant, S site, C camera)

| Role | Scope modes | Main rights |
|---|---|---|
| company_admin | all | every T key: users, roles, billing, audit, retention, evidence.delete, tenant.export, tenant.close, support grants |
| site_manager | all, sites | site, edge, recorder, camera, AI, notification rules, exports |
| security_operator | all, sites, cameras | live, event ack/resolve, evidence read/download/capture, reports, normal groups |
| viewer | all, sites, cameras | camera.read, live.view, event.read, notification.read; no evidence.read (D-029) |

**Enforcement chain per request**
1. Opaque session cookie to `authn.session_resolve`: membership, scope_mode, site_ids, channel_ids.
2. GET /auth/session returns effective_permissions already reduced by role and scope; the UI only looks keys up (D-033).
3. The operation checks `x-permission`, `x-reauth` (re-auth within 10 min, D-078) and `x-profile` against the tenant service_profile (D-227).
4. AccessScope is a required repository argument: out of scope = 404 or absent, also in totals; body references = 422 invalid_reference (D-022).
5. RLS tenant predicate is the floor.

**Special rules**
- Access groups (D-024): only `is_access_group=true` grants scope (FK includes the flag); member edits need user.manage + re-auth, are audited and call MediaRevocation.
- Cameras mode (D-027): site, edge, recorder, AI-config and report pages are hidden; counts outside scope are null.
- Custom roles, P8 (D-030): delegable keys only; any T key other than company.read and support_ticket.create needs scope all (422 scope_incompatible).
- Every role, scope, group or camera change calls MediaRevocation in the same transaction: kick within 5 s with a synced agent (D-028).
- Platform roles: platform_owner, platform_ops, platform_support, platform_billing; keys prefixed `admin.`; residency change is owner-only (D-032). The platform reads a column allowlist: no camera names, hosts, IPs, users, events or evidence (D-035).
- Support video only through a grant: ticket, company-admin re-auth, 1-16 cameras, max 4 h, inline only, max 2 streams; no impersonation, no break-glass (D-064, D-091).

### Permission seed (built-in roles)

Levels: (T) tenant, (S) site, (C) camera. CA=company_admin, SM=site_manager (scope all|sites), SO=security_operator, V=viewer.
CA,SM,SO,V: company.read(T); site.read(S); camera.read, live.view, event.read, notification.read (C).
CA,SM,SO: support_ticket.create(T); edge.read, recorder.read (S); ai.read, camera.reconnect, event.ack, event.resolve, evidence.read, evidence.download, evidence.capture, report.read, group.manage (non-access groups), recording.read*, recording.play* (C).
CA,SM: site.update, edge.pair, edge.manage, edge.revoke, edge.restart, edge.diagnose, edge.logs, recorder.manage, recorder.credentials (S); camera.manage, ai.manage (activate/deactivate also needs scope all), event.export, report.export, notification.manage, recording.manage*, recording.export* (C).
CA only (T): company.update, site.create, site.delete, user.read, user.manage (also access groups), role.read, role.manage (P8), audit.read, usage.read, subscription.read, subscription.manage, invoice.read, support_grant.manage, support_ticket.read_all, retention.manage, evidence.delete, tenant.export, tenant.close; recording.delete* (C).
* = reserved, disabled until P10. Removed: live.view_main, evidence.hold, overview.read. Export permission by kind: events=event.export, report=report.export, audit/access_log=audit.read, evidence_index/evidence_bundle=evidence.download, recording_range=recording.export, tenant_data=tenant.export + re-auth. Consents, security policy and billing contact use company.update / subscription.manage. Custom roles (P8): any S or C key plus delegable company.read, user.read, audit.read, usage.read, subscription.read, invoice.read, support_ticket.create; V may gain evidence.read only this way.
Platform keys (prefix admin.): admin.tenant.read, admin.usage.read (owner, ops, support, billing); admin.tenant.suspend, admin.tenant.close, admin.settings.manage, admin.admins.manage, admin.audit.read, admin.cost.manage, admin.recovery.approve (owner); admin.plan.manage, admin.subscription.manage, admin.invoice.manage, admin.payment.record, admin.cost.read (owner, billing); admin.edge_health.read, admin.media.read, admin.ai_worker.read, admin.system.read (owner, ops, support); admin.capacity.read, admin.media.manage, admin.job.retry, admin.compat.manage, admin.ai_module.manage, admin.release.manage, admin.notify_provider.manage, admin.service_account.manage (owner, ops); admin.ticket.read, admin.ticket.reply, admin.grant.request, admin.grant.use, admin.recovery.handle (owner, support). ai rollout to full, plan publish and purge hold: owner with re-auth.

### Entitlement keys

catalog.features keys. Limits: companies.max, sites.max, edges.max, recorders.max, cameras.max, users.max, streams.forwarding.max, ai.cameras.max, viewers.concurrent.max, stream.kbps.max (warn only), storage.gb (evidence: snapshots + clips), retention.snapshot_days.max, retention.clip_days.max, retention.event_days.max, clip.seconds.max, export.gb.max; P10: recording.cameras.max, recording.storage.gb, retention.recording_days.max. Metered per month: egress_gb.month, ai.camera_hours.month, viewer_hours.month, notify.email.month, notify.web_push.month; P10: notify.sms.month, notify.whatsapp.month. overage_policy block_new | bill | notify_only. Boolean: ai.module.<module_key>, reports.export, notify.email, notify.web_push, roles.custom (P8); P10: recording.continuous, notify.sms, notify.whatsapp, notify.webhook. Enum: support.tier. Effective = unexpired override ?? plan value + add-on quantity. Publish fails if a required key is missing. Removed: live.main_stream. Meters (billing.usage_metrics): sites, edges, recorders, users, cameras_connected, streams_active, ingest_bytes, ingest_kbps_avg, ingest_kbps_peak, egress_bytes, viewer_seconds, ai_camera_seconds, ai_frames, ai_infer_ms, ai_cpu_ms, ai_gpu_ms (P9), storage_bytes.{snapshot,clip,export,recording P10}, events, snapshots, clips, recording_seconds (P10), notify.<channel>.

## 2. Gap rows closed by this design (4)

Brief-B sections: 1. Full matrix: [GAP_MATRIX.md](delivery/GAP_MATRIX.md).

#### SAAS-B1.1+B1.5: Independent per-customer resources; no customer ever sees another's data or video

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P1 core; P2 core; extended every phase (● core gate of this phase)
- **Capability status:** PLANNED(P1); PLANNED(P2)
- **Gap:** No company, ticket, billing-ledger, export or recording tables; every new table and route must join the isolation matrix
- **Solution:** Shared schema, RLS ENABLE+FORCE, composite (tenant_id,id) FKs, NOBYPASSRLS roles; DEFINER_ACCESS-generated definer policies; expected_catalog meta-test fails on unlisted table, policy or route; matrix covers routes x principals
- **Where (components, DB, API, UI):** backend isolation suite, expected_catalog.py; app.companies, billing.*, app.support_tickets, app.export_jobs, app.recording_configs; all /api/v1 routes
- **Acceptance tests:** ISO-01, ISO-02, ISO-16, AC-18 (T-SAAS-01, T-SAAS-02, T-SCL-18)
- **External dependencies and risk:** None; a table or route missed by the allowlist would leak, so the meta-test fails closed

#### SAAS-B1.2+B1.3: Hierarchy Platform>Tenant>Company>Site>Edge>Recorder>Channel with documented cardinalities

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P0 core (docs); P2 core; P3 core (0007-0008) (● core gate of this phase)
- **Capability status:** PLANNED(P0); PLANNED(P2)
- **Gap:** companies UNIQUE(tenant_id), sites without company_id, recorder edge link not nullable; no cardinality table
- **Solution:** Tenant 1..n companies (partial unique default), sites.company_id composite FK, site 0..n edges, edge 0..8 recorders, recorders.edge_device_id nullable, same site; ER and cardinality annex; catalog test asserts each FK and UNIQUE
- **Where (components, DB, API, UI):** docs/DATABASE_SCHEMA.md ER; app.companies, sites, edge_devices, recorders, camera_channels; GET /api/v1/companies, POST /api/v1/sites
- **Acceptance tests:** TEN-01 (T-SAAS-03, T-SCL-22)
- **External dependencies and risk:** None; second company stays schema-only in v1 (POST /companies is P10)

#### SAAS-B1.4: 10 customers now, architecture scalable to 100 and 1,000+ companies

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P5 completion; P8 completion (1000-tenant volume); P11b (L4-D/E)
- **Capability status:** PLANNED(P5); CLOUD-DEPENDENT(P11b)
- **Gap:** Onboarding is data-only, but usage volume, per-tenant jobs and fleet capacity were unsized and unproven
- **Solution:** Checkpointed 5-min meters; lifecycle jobs batched 500 tenants per run; 4 running jobs per tenant; 1000-tenant EXPLAIN gates on usage and admin lists; capacity model with L/E/M tags; one cell in v1; L4-D/E fleet tests
- **Where (components, DB, API, UI):** worker, billing; billing.usage_metrics, usage_checkpoints; GET /admin/v1/usage, /admin/v1/tenants; docs/capacity/model.json; paged admin /tenants
- **Acceptance tests:** CAP-02, CAP-07 (T-SAAS-34, T-SCL-64, T-SCL-74)
- **External dependencies and risk:** Rented fleet for L4; scale is not claimed until L4-D/E pass (D-007)

#### FE-B1-1: International use: language, locale, timezone, RTL, address, number and currency formats

- **Status in first plan:** MISSING
- **Phase:** P1 completion; P2 (time display)
- **Capability status:** PLANNED(P1)
- **Gap:** Only a DateTime component with site timezone; no i18n framework, locale handling or RTL
- **Solution:** use-intl with ICU namespaces; en plus pseudo and RTL locales in tests; logical CSS; UTC on the wire, site time with offset; E.164 phones, ISO country, Intl number and currency; locale on identity.users
- **Where (components, DB, API, UI):** apps/web, apps/admin, packages/ui; identity.users.locale; PATCH /api/v1/me, GET /api/v1/public/config; all routes
- **Acceptance tests:** FEX-05 (T-FE-38, T-FE-39)
- **External dependencies and risk:** Professional translations later; retrofit cost if skipped, so built in P1

## 3. API operations (28)

Areas: company, groups, me, sites, users. ● = core. Full fields are in [API_SPECIFICATION.md](API_SPECIFICATION.md).

| Operation | Permission | Phase | Core | Summary |
|---|---|---|---|---|
| `GET /api/v1/companies` | company.read | P2 |  | List companies (v1: one) |
| `POST /api/v1/companies` | company.update | P10 |  | Add company |
| `GET,PATCH /api/v1/company` | company.read \| company.update | P2 |  | Default company profile; region read-only |
| `GET,POST,DELETE /api/v1/company/closure` | tenant.close | P8 |  | Closure status, request, cancel in cooling-off. POST 409 wrong_state while suspend_reason is security_abuse or legal_order; DELETE only for tenant-initiated closure, returns to status_before_closing [x-profile protect] |
| `GET /api/v1/compliance/summary` | company.read | P8 |  | Region, residency, subprocessors, missing items; no verdict |
| `GET,POST /api/v1/consents` | company.read \| company.update | P6 | ● | List and accept consent texts (legal kinds P2) |
| `POST /api/v1/consents/{consent_id}/withdraw` | company.update | P6 | ● | Withdraw; stops dependent evidence <= 60 s; ai_use withdrawal calls MediaRevocation [x-profile protect] |
| `GET,PUT /api/v1/security/policy` | company.read \| company.update | P8 |  | Tenant security policy |
| `GET,POST /api/v1/camera-groups` | camera.read \| group.manage (access group: user.manage) | P5 |  | List (in-scope members only); create |
| `PATCH,DELETE /api/v1/camera-groups/{group_id}` | group.manage (access group: user.manage) | P5 |  | Rename or delete |
| `PUT /api/v1/camera-groups/{group_id}/members` | group.manage (access group: user.manage) | P5 |  | Replace members; access group revokes viewers |
| `PATCH /api/v1/me` | @session | P2 |  | Own profile |
| `POST /api/v1/me/email-change` | @session | P8 |  | Start email change |
| `POST /api/v1/me/email-change/{confirm\|revert}` | @public | P8 |  | Confirm on new mail or revert <= 72 h |
| `DELETE /api/v1/me/memberships/{membership_id}` | @session | P2 |  | Leave company (added) [x-profile protect] |
| `GET,POST /api/v1/sites` | site.read \| site.create | P2 | ● | List; create in default company (country prefilled from tenant) |
| `GET,PATCH,DELETE /api/v1/sites/{site_id}` | site.read \| site.update \| site.delete | P2 | ● | Detail, edit, delete when empty |
| `GET,PUT /api/v1/sites/{site_id}/privacy-profile` | site.read \| site.update | P8 |  | Site privacy profile |
| `GET,POST /api/v1/invitations` | user.read \| user.manage | P2 |  | List; invite with role and scope; a company_admin invite notifies all other company admins |
| `DELETE /api/v1/invitations/{invitation_id}` | user.manage | P2 |  | Revoke invitation |
| `POST /api/v1/invitations/{invitation_id}/resend` | user.manage | P2 |  | Resend (max 3/day) |
| `GET /api/v1/roles` | role.read | P2 |  | Built-in and custom roles, delegable set |
| `POST /api/v1/roles` | role.manage | P8 |  | Create custom role |
| `PATCH,DELETE /api/v1/roles/{role_id}` | role.manage | P8 |  | Edit or delete; rotates member sessions |
| `GET /api/v1/users` | user.read | P2 |  | Members with role and scope summary |
| `GET,PATCH,DELETE /api/v1/users/{membership_id}` | user.read \| user.manage | P2 | ● | Detail, role or status change, remove; kicks viewers [x-profile: disable and DELETE protect] |
| `GET /api/v1/users/{membership_id}/effective-access` | user.read | P5 |  | Resolved permissions and cameras |
| `GET,PUT /api/v1/users/{membership_id}/scope` | user.read \| user.manage | P2 | ● | Read or replace scope (cameras mode enabled P5) [x-profile: narrowing protect] |

## 4. Data model (17 tables)

Full columns, keys and policies are in [DATABASE_SCHEMA.md](DATABASE_SCHEMA.md).

| Table | Migration | Phase | Purpose | RLS / erasure |
|---|---|---|---|---|
| `app.companies` | 0005 | P2 core | Legal company between tenant and site | T + TP column list, +D(INSERT) +E |
| `app.consent_records` | 0005 | P2 core; event_evidence API P6 | One table for all legal acceptances and processing consents | T (api INSERT, UPDATE withdrawn_*) +D(INSERT) +E |
| `app.idempotency_keys` | 0005 | P2 core | Replay store for marked POSTs | T +E |
| `app.sites` | 0005 | P2 core | Physical site of one company; its country and subdivision drive module gate, retention caps and privacy hints | TP(id,tenant_id,name,status)+D +E |
| `identity.auth_tokens` | 0003; 0017; 0020; 0021 | P1 core; billing_email_verify P7; email_change and recovery_cancel P8 | Single-use mail tokens | D; erasure delete via purge_step |
| `identity.custom_role_permissions` | 0020 | P8 completion | Delegable permissions of a custom role | T+D(SELECT) +E |
| `identity.custom_roles` | 0020 | P8 completion | Customer-defined roles | T+D(SELECT) +E |
| `identity.invitations` | 0003; 0020 | P1 core | Invite with full scope | T+D +E |
| `identity.membership_sites` | 0005 | P2 core | Site allow-list for scope_mode sites | T+D(SELECT, INSERT, DELETE) +E |
| `identity.memberships` | 0003; 0020 | P1 core | User in tenant with role and scope mode | T+D +E |
| `identity.registration_requests` | 0003 | P1 core | Pending signup before any tenant exists; password and display name are set only at /register/complete (D-223) | D |
| `identity.sessions` | 0003 | P1 core | Opaque browser sessions with step-up state | D; erasure delete via purge_step (step 1: active_tenant_id = tenant) |
| `identity.user_credentials` | 0003 | P1 core | Password hash and lockout | D; erasure delete via purge_step (user without other membership) |
| `identity.user_recovery_codes` | 0020 | P8 completion | Hashed MFA recovery codes (10) | D; erasure delete via purge_step (user without other membership) |
| `identity.user_totp` | 0020 | P8 completion | Tenant user second factor | D; erasure delete via purge_step (user without other membership) |
| `identity.users` | 0003 | P1 core | Global person identity | U (self, or member of the current tenant with m.status IN ('active','disabled'); app_api has no grant on last_login_at)+D; erasure anonymise via purge_step (no other membership) |
| `platform.idempotency_keys` | 0003 | P1 core (schema); used P2 core (WP 2.2) | Replay store for marked admin POSTs | P |

## 5. Acceptance rows (7)

| Id | Title | Phase | Level | Here (stand-in) | Best status here | Pass criterion | Evidence artefact | Covers |
|---|---|---|---|---|---|---|---|---|
| TEN-01 | Hierarchy cardinality and constraints | P2 core; P5 | L1 db | yes. No stand-in | PASS-LOCAL | Second default company, cross-tenant company_id, recorder on another site's edge, second active edge of a recorder and each broken composite FK of Platform>Tenant>Company>Site>Edge>Recorder>Channel rejected (23505/23503) | db report | T-SAAS-03, T-SCL-22; B1 |
| TEN-02 | Registration, verification, login, reset, region choice | P2 core | L1 | yes. Stand-in: file mail sink | PASS-LOCAL; real mail AWAITING-OWNER | Register takes home_region (from GET /regions), subdivision and accepted_documents with sha256 (409 document_changed) and no password; existing and new email identical 202 and timing within 100 ms p95, an existing email gets an account-exists mail; 6th per hour 429; password and display name set only at complete after mailbox proof; completion consumes other open requests and a password set before verification never authenticates; fault at each insert leaves 0 rows; success creates tenant, default company, admin, trial, counters, chain head and a cross_border consent when region country differs; blocked country 403, later region change refused; next=//evil goes to /overview; messages uniform | timing CSV, Playwright trace | T-SAAS-04, T-SAAS-05, T-SEC-42, T-SEC-53, T-FE-08; B2.1-4, B2.18, B21 |
| TEN-03 | Onboarding derived from data and resumable | P2 API; P3 core page; P5 | L1 e2e | yes. Stand-in: mock NVR | PASS-SIMULATED | Closing the browser at each of 12 steps reopens the same step; deleting a site returns its step to todo; each block code shows its fix; forward_live not done before a decoded frame; no progress stored | Playwright trace | T-SAAS-07, T-FE-09; B2.6-11 |
| TEN-04 | Suspend, reactivate and service-profile matrix | P2 core (API; suspend UI G2-full); media effects P4 | L1 e2e | yes. Stand-in: mock NVR recording counter | PASS-SIMULATED | Matrix generated from x-profile: 7 profiles x every operation class; protect (disable or remove user, narrow scope, revoke session, edge or grant, deny grant, withdraw consent, forwarding or AI off, password, MFA, logout) allowed in every profile except closed, only for company admins in blocked and closing; limited denies create; company admins may export in blocked and closing; blocked: viewers kicked <=5 s, publish stopped <=10 s, control WS stays; reactivate live <=30 s; nonpayment without notice 409; AI and forwarding run in limited; mock recorder counter rises in every profile | matrix JSON | T-SAAS-08, T-SAAS-09; B2.16, B17.3, B17.10 |
| TEN-05 | Company, site, user and lifecycle screens | P2 sites core; P5 scope picker; P8 full | L1 e2e-ui | yes. Stand-in: mock NVR | PASS-LOCAL | Site delete with active edge 409 list; timezone change lists schedules; invite saves all, sites, cameras and preview equals what the user sees; seat limit and last_admin messages; Playwright register, onboard, upgrade, ticket, grant, export, closure, cancel with loading, empty, error states | Playwright trace | T-FE-10, T-FE-31, T-SAAS-45; B2, B3.10, B25.7 |
| TEN-06 | Closure, cooling-off and purge | P8 completion | L1 integration | yes. Stand-in: versioned moto with replica bucket | PASS-LOCAL | Typed ref + reauth; a tenant cancels only a tenant-initiated closure and returns to status_before_closing; tenant closure refused (409 wrong_state) while suspended for security_abuse or legal_order; legal_order on a closing tenant cancels the closure; purge step 0 refuses while legal_order holds (no purge hold); at_period_end waits; edges stay paired until purge; purge runs as app_eraser with >= 1 seeded row in every tenant table for 2 tenants: counts {pre, deleted, post} per table, certificate only if deleted = pre and post = 0; object versions and delete markers zero in primary and replica buckets; tenant B checksum unchanged; kill at each step resumes; residual = tombstone, invoices, payments, audit chain (retain classes) | purge ledger, residual scan | T-SAAS-37, T-SAAS-38, T-SAAS-08, T-SCL-24, T-FE-34; B2.17, B21 |
| TEN-07 | Account recovery and email change | P8 completion | L1 integration | yes. Stand-in: fake clock, file mail | PASS-LOCAL | Same admin cannot handle and approve, approval without a handler rejected by CHECK; cancel token stops; nothing before 72 h; result is an invitation, never a session; old-address revert within 72 h restores and revokes all sessions | audit rows | T-SAAS-40, T-SAAS-44; B2.20 |

## Decisions referenced in this document

Full text from the decision log, which is authoritative.

- **D-001 Precedence** (P0): Order: owner brief B, lead rulings L1-L17, this log, area annexes, critic section 6, earlier designs, research, original plan. Where an annex, table, endpoint list or test text differs from this log, this log wins; use the alias list. *Why:* One source of truth for the merge. *Replaces:* All area decision lists as separate authorities.
- **D-007 Scale phases** (P9, P11b): L4-A/B/C single-node benchmarks run in P9 on rented hosts; L4-D/E fleet tests run in P11b. They stay CLOUD-DEPENDENT and no local script may write their PASS status. *Why:* P10 pricing needs measured unit cost; no payment in this run. *Replaces:* Closes scale-C3, scale-C12; from scale-D11.
- **D-018 Company level** (P2): Tenant has 1..n companies; partial unique default; sites.company_id NOT NULL composite FK. Registration creates one default company. v1 UI and API expose one; POST company is P10. *Why:* Brief hierarchy without later re-key. *Replaces:* Closes saas-C1; from saas-D1; replaces companies UNIQUE(tenant_id).
- **D-019 Recorder to edge** (P3): recorders.edge_device_id is nullable; at most one active edge, same site only. Reassign stops streams, bumps epoch, sets credentials superseded and needs a new sealed credential; audited. *Why:* Sealing is per device; unassigned recorders must be representable. *Replaces:* Closes saas-C6; from edge-D14.
- **D-022 AccessScope** (P2): AccessScope{mode,site_ids,channel_ids}, resolved live per request, is a required argument of every repository with site_id or channel_id and of ticket issue and renew, SSE, notifications, exports and support. Out of scope = 404 or absent, also in totals. RLS stays tenant-only. *Why:* Array predicates are not leakproof in RLS; SEC EP1-EP9 tests enumerate. *Replaces:* Closes media-C13; from secops-D1, saas-D2; replaces SiteScope, CameraScope.
- **D-023 Scope size** (P5): A membership in cameras mode resolves to at most 500 cameras; more gives 422 scope_too_large. Use scope sites beyond that. *Why:* Bounded per-request set; simpler than 5,000. *Replaces:* secops cap 5,000; from saas-D2.
- **D-024 Access groups** (P5): Only camera_groups with is_access_group=true can grant scope, enforced by FK including the flag. Creating, editing or deleting their members needs user.manage and re-auth, is audited and calls MediaRevocation. SO and SM edit only normal groups. *Why:* group.manage must not widen video access. *Replaces:* Closes saas-C5, ops-C9; from saas-D3, ops-D8.
- **D-027 Cameras-mode visibility** (P5): Cameras mode hides sites, edge, recorder, AI config and report pages; only id, name and timezone of owning sites are shown; events without a camera are hidden; counts outside scope are null, not 0. *Why:* No topology leak, no misleading zero. *Replaces:* from frontend-D3.
- **D-028 MediaRevocation** (P4, P6): One service called in the same transaction by logout, session revoke, role, scope or group change, camera disable or remove, schedule stop, device revoke, tenant profile change, grant revoke or expiry, AI lease lost or released, ai_enabled off, edge allow_ai off, ai_use consent withdrawn, module deactivated, worker disabled (ai ticket jti denylisted plus kick). Ends viewer rows and inserts media.revocations; kick <= 5 s when the agent is synced. Revoke responses return media_ack {state: pending|confirmed, nodes[]} computed from node sync_version; after 60 s unconfirmed the UI shows 'not confirmed by media node' and an alert fires. *Why:* Open video and AI reads must stop on access loss (critic H4). *Replaces:* Ticket-expiry-only revocation; name ViewerRevocation.
- **D-029 Viewer role** (P2): Viewer has no evidence.read. Event detail shows a 'No evidence access' placeholder. A custom role (P8) may add evidence.read. *Why:* L8, critic M21. *Replaces:* Closes saas-C9, frontend-C10.
- **D-030 Custom roles** (P2 (scope rule), P8 (custom roles)): P8. Built from delegable permissions only, enforced by FK to (key, delegable). In cameras mode only camera-level permissions are allowed. A membership whose effective permissions hold any T-level key other than company.read and support_ticket.create must have scope_mode=all: 422 scope_incompatible at role save, invite and accept; session_resolve strips such keys otherwise. A catalog test applies the same rule to built-in roles. *Why:* Brief lists Roles as customer-managed. *Replaces:* from saas-D5, saas-D4; replaces fixed roles only.
- **D-032 Platform permission keys** (P2): All platform keys use prefix admin. because catalog.permissions.key is the primary key and audit.read, usage.read and subscription.manage exist at tenant level. admin.tenant.residency (platform_owner only) gates PUT /admin/v1/tenants/{id}/residency. *Why:* Avoids key collision. *Replaces:* Unprefixed saas keys, platform.*, config.manage, admin.manage.
- **D-033 Permissions in browser** (P2): GET /auth/session returns effective_permissions already reduced by role and scope mode. The client only looks keys up; nav and gates never recompute. *Why:* UI cannot disagree with API. *Replaces:* from frontend-D2; replaces GET /me.
- **D-034 DB isolation base** (P1): Shared schema, RLS ENABLE+FORCE, composite (tenant_id,id) keys, roles app_api, app_worker, app_platform, app_backup and app_eraser (D-222) without superuser, definer functions in an allowlist with generated policies (D-221), UUIDv7 ids. Meta-tests fail on any unlisted table, policy, grant or route. *Why:* Existing strong design kept. *Replaces:* none (kept).
- **D-035 Super-admin data view** (P2): app_platform sees only the column allowlist of SAAS annex 11 (adds companies, billing accounts, tickets to critic M2). Names of cameras, hosts, IPs, users, events, evidence stay hidden. expected_catalog.py must match exactly; canary test. *Why:* Super Admin must not see customer private data. *Replaces:* Closes saas-C8; from saas-D21; extends M2.
- **D-036 Home region** (P2, P4): tenants.home_region (FK catalog.regions) is chosen at registration from GET /regions, binds media, AI, evidence and backups, and is immutable in v1. Admin residency route (admin.tenant.residency, owner only) changes only residency_mode and subdivision. Moving region = export, new tenant, erase (P11b runbook). Enforced by composite FKs: stream_assignments(tenant_id,region) -> tenants(id,home_region) and (node_id,region) -> media_nodes(id,region). Service accounts carry an owner-set region (NOT NULL for media_agent and ai_worker); register bodies cannot set region; every claim joins tenant home_region = account region. *Why:* L10. *Replaces:* Closes secops-C8, secops-C14; from secops-D22; replaces media_region and 'after first site'.
- **D-064 Support grants** (P8): P8. Grant needs ticket, company-admin re-auth, cameras in app.support_grant_cameras (fk3, 1-16 rows), narrowing only, max 4 h, inline only, max 2 streams, ticket TTL = view TTL capped at grant end. Status requested (admin), approved, denied, withdrawn (admin cancels own request), revoked, expired; a company admin may create an approved grant directly; no offered state. Admin stream without an active grant = 403 grant_inactive. No impersonation. Both audit chains. scope_recording added P10. *Why:* Explicit, limited, audited access. *Replaces:* from saas-D20, frontend-D21; one support_grants table (L6).
- **D-078 Step-up** (P2): sessions.reauth_at plus POST /auth/reauth (and admin /auth/reauth); window 10 min; 403 reauth_required; P2 core. Reauth requires TOTP or a recovery code when enrolled, else the password. Needed for: credentials, MFA disable ({code}), invitations create and resend, role, scope and access-group create, member change and delete, all exports, evidence delete, retention change, site delete, edge revoke and replacement, grant approval, billing confirm, closure, security policy. REAUTH_OPS is generated from x-reauth, and a test fails if any operation writing memberships, membership_* rows, role assignments or access-group members lacks it. *Why:* Limits a stolen session. *Replaces:* Closes frontend-C6; from secops-D6.
- **D-091 Human DB access** (P9): Only through a disabled login enabled by two people for <= 60 min, alerting and logged. There is no break-glass path to customer video. *Why:* Separates ops emergency from video access. *Replaces:* from secops-D27, saas-D20.
- **D-122 Recorder uniqueness** (P3, P5): device_uid unique per site among non-deleted recorders; host uniqueness applies only to manual uid. channel_key unique per recorder; channel_no is display only. A channel missing from enumeration becomes stream_unavailable(not_found) and is never auto-deleted. A user-deleted channel is never revived: re-enumeration of its channel_key creates a new id (partial UNIQUE WHERE deleted_at IS NULL) with forwarding and AI off and no scope rows. DELETE camera removes membership_cameras, group members and rule targets, pauses AI configurations (geometry_state=invalid) and calls MediaRevocation in one transaction. *Why:* IP swaps must be representable. *Replaces:* Closes edge-C3; from edge-D14; replaces UNIQUE(edge,host,port).
- **D-129 Edge limits** (P3): 8 recorders; 8/16/32 streams by host tier, default max_streams 16; per recorder session_budget = 4 while max_sessions_observed is NULL, +1 after each clean 10 min run without 453, cap 8; editable by recorder.manage with a warning. All estimates until measured. *Why:* Protects recorder and uplink. *Replaces:* from edge-D21.
- **D-143 One forwarded profile** (P4): Exactly one profile per camera (live_profile, default sub), used for live, AI and recording, stated in UI. A second forward is DEFERRED(P11b). Main-stream forwarding for AI is a priced option decided after P9 footage. *Why:* Bandwidth and recorder sessions (H13). *Replaces:* Closes media-C6, scale-C8; from media-D15.
- **D-221 Definer access matrix** (P1): backend/tests/isolation/expected_catalog.py DEFINER_ACCESS {function: [(table, command, columns)]} is the only source. create_definer_function() generates policies definer_<cmd> TO app_definer (narrowest command, USING true) and column grants; the meta-test compares exactly. No BYPASSRLS, no FOR ALL definer policy. Each function version is listed (invite_accept v1 0006, v2 0008, v3 0020; session_resolve v1 0005, v2 0008, v3 0020). ISO-16 runs every definer against 2 seeded tenants. *Why:* NOBYPASSRLS definers would otherwise read 0 rows. *Replaces:* Closes SEC-R01; definer allowlist without policies.
- **D-222 Eraser principal** (P1 helper, P7 expiry, P8 purge): Erasure (evidence expiry, customer evidence delete, tenant purge) runs only in `worker --queue erasure` with DB role app_eraser (LOGIN, NOBYPASSRLS; AIV_DB_ERASER_DSN) and S3 eraser key (AIV_S3_ERASER_KEY_FILE: DeleteObject, DeleteObjectVersion, ListBucketVersions, AbortMultipartUpload on t/* in every bucket incl. replicas). Every tenant_id table gets erase_select and erase_delete TO app_eraser (tenant predicate) and grants; class P/D via listed definers. The runtime S3 key has no delete. expected_catalog.py classifies every table delete|anonymise|retain; unlisted = CI failure. *Why:* A definer purge could certify an erasure that did not happen; the runtime key cannot delete versions. *Replaces:* Closes SEC-R02, SEC-R03; replaces purge allowlist and runtime canary.
- **D-223 Registration** (P2): POST /auth/register takes no password or display name. Password and display name are set at /register/complete after mailbox proof. Completion consumes all other open requests for that e-mail. Existing users get an account-exists mail behind a uniform 202. home_region, subdivision and accepted_documents[{id,sha256}] are captured at register; a cross_border consent is written at completion when the region country differs from the tenant country. *Why:* Prevents account pre-hijacking; captures residency at signup. *Replaces:* Closes SEC-R06, CF-10; password at register.
- **D-227 Profile classes** (P2): Every operation carries x-profile create|edit|operate|protect|read. protect (disable or remove user, narrow scope, revoke session, edge or grant, deny grant, withdraw consent, forwarding or AI off, password, MFA, logout) is allowed in every profile except closed, and only for company admins in blocked and closing. limited denies create. Company admins may export in blocked and closing. TEN-04 is generated from x-profile. *Why:* Protective actions must work in restricted profiles. *Replaces:* Closes SEC-R16; owner export-release endpoint rejected.
