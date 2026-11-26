# Gap matrix (all brief-B requirements)

> **Status: DESIGN.** Generated on 2026-11-26 from the reviewed blueprint v2. Nothing described here is implemented or tested yet; every capability is PLANNED, SIMULATED-ONLY, HARDWARE-DEPENDENT, PROVIDER-DEPENDENT, CLOUD-DEPENDENT, DEFERRED or UNAVAILABLE until its named test passes.
> Phase(s): P0 (generated), updated every gate. Where this document and [DECISIONS_LOG.md](../DECISIONS_LOG.md) differ, the decision log wins (D-001).

## Summary

273 rows over 32 brief-B sections. Status in the first plan: 29 covered, 175 partially covered, 62 missing, 7 deferred. Every row has a solution, phase, acceptance tests and capability status. ● = the row belongs to the core gate (Gn-core) of the phase named; core rows in P0-P7 form the M1-SIM path, and isolation, revocation, TLS, secrets, step-up and truthful status are always core. Core rows in P9-P11b are core for that later phase only.

**Identifier namespaces.** `SEC-Rnn`, `CF-nn` and `review MED-nn` are adversarial-review finding ids (see docs/delivery/REVIEW_LOG.md). Acceptance rows use `MED-01`..`MED-09`, `ISO-nn`, `AC-nn` and the other prefixes in docs/delivery/ACCEPTANCE_MATRIX.md. In *Replaces* clauses of the decision log, `MED-nn` always means the review finding.

| Section | Covered | Partial | Missing | Deferred | Note | Design document |
|---|---|---|---|---|---|---|
| 1 Multi-client architecture | 0 | 3 | 1 | 0 | Isolation base and hierarchy are core in P1-P2 and i18n is P1 completion; growth beyond 10 tenants stays CLOUD-DEPENDENT until L4-D/E in P11b. | [MULTI_TENANT_ARCHITECTURE.md](../MULTI_TENANT_ARCHITECTURE.md) |
| 2 Customer lifecycle | 0 | 5 | 5 | 0 | Signup to live is core in P2-P6, with the password set only at /register/complete; renewal, plan change, export, closure, recovery and tickets are P5-P8 completion. | [CUSTOMER_LIFECYCLE.md](../CUSTOMER_LIFECYCLE.md) |
| 3 Super Admin and customer admin | 0 | 8 | 1 | 0 | Admin API, token activation, data boundary and camera-level scope are core from P2; admin screens come later; support video only through P8 grants; the two-app split is carried by FE-B25-1. | [SUPER_ADMIN_DESIGN.md](../SUPER_ADMIN_DESIGN.md) |
| 4 Recorder integration scope | 1 | 1 | 1 | 0 | Recorder-only scope is core in P3; DVR video loss is simulated in WP 3.7; coax and PoE behaviour is HARDWARE-DEPENDENT(P9). | [EDGE_CONNECTOR_DESIGN.md](../EDGE_CONNECTOR_DESIGN.md) |
| 5 Customer networking | 1 | 5 | 5 | 0 | Outbound-only stance, target policy, WSD and plane split are core; proxy, TLS inspection, VLAN and DHCP land in P5-P8; long-haul row EDGE-B5-15 added from review MED-21 and CF-16. | [NETWORKING_ARCHITECTURE.md](../NETWORKING_ARCHITECTURE.md) |
| 6 Edge Connector | 1 | 13 | 2 | 0 | Identity, pairing, revocation, credential store and version negotiation are core in P3; service, installer, updates, uninstall and Linux are P8; code signing is PROVIDER-DEPENDENT(P9). | [EDGE_CONNECTOR_DESIGN.md](../EDGE_CONNECTOR_DESIGN.md) |
| 7 Recorder discovery and compatibility | 1 | 3 | 0 | 0 | Discovery, adapter SPI and channel mapping are core in P3 (Dahua in WP 3.7); evidence registry in P5; no vendor is marked supported before an L2 run in P9. | [RECORDER_COMPATIBILITY.md](../RECORDER_COMPATIBILITY.md) |
| 8 Live streaming | 3 | 6 | 1 | 0 | WHEP, renewal, codec gate, recovery, bitrate guard and L1 latency are G4-core; HLS, grid, placement and tunnels follow in P4-P9; SRT is DEFERRED(P11b). | [MEDIA_STREAMING_DESIGN.md](../MEDIA_STREAMING_DESIGN.md) |
| 9 Recording management | 1 | 4 | 6 | 1 | Recorder stays read-only from P3; event clips are P7 with backend-worker export; continuous recording is P10 core, off by default, paid use only after G11a-core. | [RECORDING_ARCHITECTURE.md](../RECORDING_ARCHITECTURE.md) |
| 10 Camera management | 2 | 5 | 3 | 0 | Identity, status dimensions, AI status, edit/remove and camera views are core in P4-P6; search, bulk, schedules and settings inheritance are completion. | [RECORDER_COMPATIBILITY.md](../RECORDER_COMPATIBILITY.md) |
| 11 AI module registry | 0 | 8 | 3 | 2 | Evidence-gated 12-module registry is core in P6; only person and intrusion are released via WP 6.5b; line crossing is gated; the rest are DEFERRED(P10) or UNAVAILABLE. | [AI_MODULE_REGISTRY.md](../AI_MODULE_REGISTRY.md) |
| 12 Zone and rule editor | 1 | 4 | 2 | 0 | Polygon editor, normalised geometry, atomic layout save and revisions are core in P6; entry, exit and line tools are P6 completion. | [ZONE_EDITOR_DESIGN.md](../ZONE_EDITOR_DESIGN.md) |
| 13 AI processing pipeline | 0 | 9 | 2 | 0 | Real-inference pipeline, sampling, leases, fencing and labelled accuracy run are core in P6; GPU and metrics are completion; shadow/canary DEFERRED(P10); field accuracy P9. | [AI_PROCESSING_DESIGN.md](../AI_PROCESSING_DESIGN.md) |
| 14 Event management | 1 | 5 | 0 | 0 | Event record and ingest are P6 core and the filtered list is P7 core; ack/resolve, history, export and storm guard are P7 completion. | [EVENT_AND_NOTIFICATION_DESIGN.md](../EVENT_AND_NOTIFICATION_DESIGN.md) |
| 15 Notifications | 1 | 5 | 2 | 1 | In-app alert is P7 core; email is P7 completion with real delivery PROVIDER-DEPENDENT; SMS/WhatsApp PROVIDER-DEPENDENT(P10); web push PROVIDER-DEPENDENT(P9). | [EVENT_AND_NOTIFICATION_DESIGN.md](../EVENT_AND_NOTIFICATION_DESIGN.md) |
| 16 Evidence management | 3 | 3 | 1 | 1 | MEDIA-B16-05 merged into SEC-B19-16 and SEC-B19-13 into MEDIA-B16-02; uploads via evidence slots (D-155), exports only in the backend worker (D-068); gallery UI is FE-B16-1. | [EVIDENCE_STORAGE_DESIGN.md](../EVIDENCE_STORAGE_DESIGN.md) |
| 17 Subscription and billing | 0 | 6 | 2 | 1 | B17.2, B17.5 and FE-B17-1/2/3 merged; plan changes via definers (D-046), invoices P7, provider SPI P10 with live keys only after G11a-core (D-237); local CCTV never stopped (D-045). | [SUBSCRIPTION_AND_USAGE_DESIGN.md](../SUBSCRIPTION_AND_USAGE_DESIGN.md) |
| 18 Usage and cost management | 0 | 3 | 2 | 1 | FE-B18-1 merged into SAAS-B18.1; AI meters P6, GPU meter CLOUD-DEPENDENT, cost pools P11b; recording usage DEFERRED(P10). | [SUBSCRIPTION_AND_USAGE_DESIGN.md](../SUBSCRIPTION_AND_USAGE_DESIGN.md) |
| 19 Security architecture | 6 | 7 | 2 | 0 | B19-02/03 merged; B19-13 moved to MEDIA-B16-02, B19-15 to SEC-B20-10; FE-B3-2, OPS-B2/B19-EVT and SEC-B20-08 merged in; step-up, MediaRevocation and secrets always core. | [SECURITY_DESIGN.md](../SECURITY_DESIGN.md) |
| 20 Cloud infrastructure and deployment | 1 | 6 | 1 | 0 | B20-03/04 merged; B20-07 merged into SEC-B22-03, B20-08 into SEC-B19-14, SCALE-A-scale into B20-06; production baseline P11a before revenue, fleet P11b; no multi-region claim. | [CLOUD_DEPLOYMENT_DESIGN.md](../CLOUD_DEPLOYMENT_DESIGN.md) |
| 21 Data residency and compliance | 0 | 5 | 3 | 0 | Residency bound by composite region FKs (D-036, ISO-17); cross-border derived from admin country plus consent (D-065); checklist generated from jurisdictions.yaml, no legal claim. | [SECURITY_DESIGN.md](../SECURITY_DESIGN.md) |
| 22 Reliability and observability | 1 | 5 | 1 | 0 | SEC-B22-06 merged into SEC-B20-10, SEC-B20-07 into B22-03, FE-B22-1 into B22-07; stale health = unknown; dead jobs only via definers without payload. | [OBSERVABILITY_AND_DISASTER_RECOVERY.md](../OBSERVABILITY_AND_DISASTER_RECOVERY.md) |
| 23 Database architecture | 0 | 12 | 0 | 0 | Rows added per CF-12 (no area covered B23); audit logs see SEC-B19-12, RLS see SEC-B19-06; recordings tables DEFERRED(P10); definer matrix D-221 and eraser classes D-222. | [DATABASE_SCHEMA.md](../DATABASE_SCHEMA.md) |
| 24 API specifications | 0 | 7 | 0 | 0 | Rows added per CF-12; api_catalogue.yaml is the single source; per-endpoint limits, audit and leak tests sit in SEC-B19-11, B19-12, B19-16; ORC-B32.10 merged into API-B24.01. | [API_SPECIFICATION.md](../API_SPECIFICATION.md) |
| 25 Frontend applications | 1 | 18 | 3 | 0 | FE rows merged per page (B25-3, B25-9, B10-3, B8-1, B12-x, B15-x, B9-2/3, B2-3, B25-15/16, B-RAM); subscription and usage pages sit in sections 17/18; FE-B1-1 i18n stays in section 1. | [FRONTEND_ARCHITECTURE.md](../FRONTEND_ARCHITECTURE.md) |
| 26 Four levels of validation | 1 | 4 | 1 | 0 | EDGE-B26 and B26.L2b merged into L2, SCALE-A-P9 and A-MT10 into L4; status caps per D-238; M1-REAL (G9-core) is the first L2+L3 proof. | [TESTING_STRATEGY.md](../TESTING_STRATEGY.md) |
| 27 Scalability targets | 1 | 2 | 7 | 0 | B27.b/j merged into B27.a, B27.m into B27.g, B27.n into B27.f; all figures regenerated by model.py with f32 default and stay estimates until L4-A/B/C. | [SCALABILITY_PLAN.md](../SCALABILITY_PLAN.md) |
| 28 Revised phases 0-8 | 1 | 3 | 1 | 0 | B28.b and ORC-B32.11 merged into B28.a; new ORC-B28.f separates M1-SIM (G7-core) from the brief milestone M1-REAL (G9-core); P11 split into P11a/P11b (D-237). | [DEVELOPMENT_ROADMAP.md](../DEVELOPMENT_ROADMAP.md) |
| 29 Project documentation | 1 | 2 | 0 | 0 | 8 core documents at G0-core, rest at G0-full; CF-11 adds GAP_MATRIX, REVIEW_LOG, external-needs and runbooks; the B32 status-per-feature rule is merged into B29.c. | [README.md](../README.md) |
| 30 Gap analysis | 0 | 0 | 1 | 0 | Row added per CF-12; ORC-B32.2 merged; matrix generated in WP 0.2 with dead-name check before owner approval. | [GAP_MATRIX.md](GAP_MATRIX.md) |
| 31 Adversarial review | 0 | 0 | 2 | 0 | Rows added per CF-12; three reviews resolved into D-221..D-239 with 18 owned open items and residual risks. | [REVIEW_LOG.md](REVIEW_LOG.md) |
| 32 Final deliverables | 0 | 8 | 1 | 0 | Items 2, 10, 11 merged into ORC-B30.1, API-B24.01 and SCALE-B28.a; items 5, 7, 8 grouped into B32.3 and B32.6; SCALE-A20 merged into B32.12. | [GAP_MATRIX.md](GAP_MATRIX.md) |

## B1 Multi-client architecture

#### SAAS-B1.1+B1.5: Independent per-customer resources; no customer ever sees another's data or video

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P1 core; P2 core; extended every phase (● core gate of this phase)
- **Capability status:** PLANNED(P1); PLANNED(P2)
- **Gap:** No company, ticket, billing-ledger, export or recording tables; every new table and route must join the isolation matrix
- **Solution:** Shared schema, RLS ENABLE+FORCE, composite (tenant_id,id) FKs, NOBYPASSRLS roles; DEFINER_ACCESS-generated definer policies; expected_catalog meta-test fails on unlisted table, policy or route; matrix covers routes x principals
- **Where (components, DB, API, UI):** backend isolation suite, expected_catalog.py; app.companies, billing.*, app.support_tickets, app.export_jobs, app.recording_configs; all /api/v1 routes
- **Acceptance tests:** ISO-01, ISO-02, ISO-16, AC-18 (T-SAAS-01, T-SAAS-02, T-SCL-18)
- **External dependencies and risk:** None; a table or route missed by the allowlist would leak, so the meta-test fails closed
- **Documented in:** [MULTI_TENANT_ARCHITECTURE.md](../MULTI_TENANT_ARCHITECTURE.md)

#### SAAS-B1.2+B1.3: Hierarchy Platform>Tenant>Company>Site>Edge>Recorder>Channel with documented cardinalities

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P0 core (docs); P2 core; P3 core (0007-0008) (● core gate of this phase)
- **Capability status:** PLANNED(P0); PLANNED(P2)
- **Gap:** companies UNIQUE(tenant_id), sites without company_id, recorder edge link not nullable; no cardinality table
- **Solution:** Tenant 1..n companies (partial unique default), sites.company_id composite FK, site 0..n edges, edge 0..8 recorders, recorders.edge_device_id nullable, same site; ER and cardinality annex; catalog test asserts each FK and UNIQUE
- **Where (components, DB, API, UI):** docs/DATABASE_SCHEMA.md ER; app.companies, sites, edge_devices, recorders, camera_channels; GET /api/v1/companies, POST /api/v1/sites
- **Acceptance tests:** TEN-01 (T-SAAS-03, T-SCL-22)
- **External dependencies and risk:** None; second company stays schema-only in v1 (POST /companies is P10)
- **Documented in:** [MULTI_TENANT_ARCHITECTURE.md](../MULTI_TENANT_ARCHITECTURE.md)

#### SAAS-B1.4: 10 customers now, architecture scalable to 100 and 1,000+ companies

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P5 completion; P8 completion (1000-tenant volume); P11b (L4-D/E)
- **Capability status:** PLANNED(P5); CLOUD-DEPENDENT(P11b)
- **Gap:** Onboarding is data-only, but usage volume, per-tenant jobs and fleet capacity were unsized and unproven
- **Solution:** Checkpointed 5-min meters; lifecycle jobs batched 500 tenants per run; 4 running jobs per tenant; 1000-tenant EXPLAIN gates on usage and admin lists; capacity model with L/E/M tags; one cell in v1; L4-D/E fleet tests
- **Where (components, DB, API, UI):** worker, billing; billing.usage_metrics, usage_checkpoints; GET /admin/v1/usage, /admin/v1/tenants; docs/capacity/model.json; paged admin /tenants
- **Acceptance tests:** CAP-02, CAP-07 (T-SAAS-34, T-SCL-64, T-SCL-74)
- **External dependencies and risk:** Rented fleet for L4; scale is not claimed until L4-D/E pass (D-007)
- **Documented in:** [MULTI_TENANT_ARCHITECTURE.md](../MULTI_TENANT_ARCHITECTURE.md)

#### FE-B1-1: International use: language, locale, timezone, RTL, address, number and currency formats

- **Status in first plan:** MISSING
- **Phase:** P1 completion; P2 (time display)
- **Capability status:** PLANNED(P1)
- **Gap:** Only a DateTime component with site timezone; no i18n framework, locale handling or RTL
- **Solution:** use-intl with ICU namespaces; en plus pseudo and RTL locales in tests; logical CSS; UTC on the wire, site time with offset; E.164 phones, ISO country, Intl number and currency; locale on identity.users
- **Where (components, DB, API, UI):** apps/web, apps/admin, packages/ui; identity.users.locale; PATCH /api/v1/me, GET /api/v1/public/config; all routes
- **Acceptance tests:** FEX-05 (T-FE-38, T-FE-39)
- **External dependencies and risk:** Professional translations later; retrofit cost if skipped, so built in P1
- **Documented in:** [MULTI_TENANT_ARCHITECTURE.md](../MULTI_TENANT_ARCHITECTURE.md)

## B2 Customer lifecycle

#### SAAS-B2.1-4+B2.18: Registration, email verification, company and company-admin creation, password reset

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P2 core (register, complete, login); P2 completion (reset, resend) (● core gate of this phase)
- **Capability status:** PLANNED(P2)
- **Gap:** Password set before mailbox proof (pre-hijack); no region, subdivision, document hashes, resend or default company
- **Solution:** POST /auth/register stores request only (home_region, subdivision, accepted_documents sha256), uniform 202; /register/complete sets password and name, atomically creates tenant, default company, CA, trial, consents
- **Where (components, DB, API, UI):** auth module; identity.registration_requests, auth_tokens, app.companies, consent_records; /api/v1/auth/register{,/complete,/resend}, /auth/password/*; /register
- **Acceptance tests:** TEN-02, SCY-06 (T-SAAS-04, T-SAAS-05, T-SEC-53, T-FE-08)
- **External dependencies and risk:** SMTP sender for real mail (file sink locally); signup abuse limited by IP and e-mail rate limits
- **Documented in:** [CUSTOMER_LIFECYCLE.md](../CUSTOMER_LIFECYCLE.md)

#### SAAS-B2.5: Trial or subscription activation

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P2 core (trial at signup); P2 completion (expiry, notices) (● core gate of this phase)
- **Capability status:** PLANNED(P2)
- **Gap:** trial_ends_at existed; default plan source, end behaviour, notices, extension and activation undefined
- **Solution:** Trial from setting signup.plan_version_id (503 signup_unavailable if none published); plan_versions.trial_days; T-7/-3/-1 notices; 7 d grace then expired; admin activates or extends via subscription PATCH; recompute_profile
- **Where (components, DB, API, UI):** billing module, lifecycle job; billing.subscriptions, catalog.plan_versions, platform.settings; GET /api/v1/subscription, PATCH /admin/v1/tenants/{id}/subscription
- **Acceptance tests:** BIL-03 (T-SAAS-06, T-SAAS-18)
- **External dependencies and risk:** Owner plan limits and trial days; trial stop surprises users, so dates are shown at signup
- **Documented in:** [CUSTOMER_LIFECYCLE.md](../CUSTOMER_LIFECYCLE.md)

#### SAAS-B2.6-11+B2.12-13: Journey steps 6-13: site, edge, recorder, channels, AI, live, alerts, evidence, usage

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P2 core (state API); P3 core (wizard); P5-P7 (later steps) (● core gate of this phase)
- **Capability status:** SIMULATED-ONLY(P3); HARDWARE-DEPENDENT(P9)
- **Gap:** Wizard existed; no resume state, per-step block reasons, entitlement blocks or usage step
- **Solution:** GET /onboarding/state computes steps[{key,status,blocked_by,href}] from rows only; PATCH stores dismissed, skipped, site_id; live step needs status live plus a decoded frame; edge_install completes on first pairing start
- **Where (components, DB, API, UI):** onboarding service; app.companies.onboarding; GET /api/v1/onboarding/state, PATCH /api/v1/onboarding; /onboarding stepper
- **Acceptance tests:** TEN-03, BIL-06 (T-SAAS-07, T-FE-09, T-SAAS-27)
- **External dependencies and risk:** None; state must compute in < 100 ms from counts only
- **Documented in:** [CUSTOMER_LIFECYCLE.md](../CUSTOMER_LIFECYCLE.md)

#### SAAS-B2.14+B2.15: Subscription renewal, upgrade and downgrade

- **Status in first plan:** MISSING
- **Phase:** P5 completion (changes); P7 completion (renewal, invoice)
- **Capability status:** PLANNED(P5); PLANNED(P7)
- **Gap:** No period rollover, renewal notices or invoice trigger; the change-request flow was cut by the critic
- **Solution:** 15-min quote via billing.quote_change from plan_prices; confirm and cancel definers; apply_change by worker; upgrade now, downgrade at period end with keep selection (disable, never delete); period rolls 00:05 UTC, then invoice
- **Where (components, DB, API, UI):** billing module, worker; billing.subscription_changes (app_api SELECT only), subscription_items, invoices; /api/v1/subscription/changes(/preview); /billing
- **Acceptance tests:** BIL-02, BIL-03 (T-SAAS-14, T-SAAS-16, T-SAAS-19, T-SAAS-46)
- **External dependencies and risk:** Owner prices; renewal double run blocked by idempotency on (subscription, period_start)
- **Documented in:** [CUSTOMER_LIFECYCLE.md](../CUSTOMER_LIFECYCLE.md)

#### SAAS-B2.16: Suspension and reactivation

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P2 core (API); P2 completion (UI); P4 core (media effect) (● core gate of this phase)
- **Capability status:** PLANNED(P2)
- **Gap:** Modes existed; no notice rule, service_profile, closure interplay, protective-action rule or epoch bump
- **Solution:** platform_owner only, re-auth, typed ref, reason; suspend_mode orthogonal to closure; recompute_profile writes service_profile; x-profile protect still allowed; reactivate bumps stream epochs, rebuilds desired; NVR never touched
- **Where (components, DB, API, UI):** platform app, billing.recompute_profile, desired builder; platform.tenants; POST /admin/v1/tenants/{id}/suspend, /reactivate; ServiceStateBanner
- **Acceptance tests:** TEN-04 (T-SAAS-08, T-SAAS-09)
- **External dependencies and risk:** None; suspending the wrong tenant is prevented by typed ref plus re-auth
- **Documented in:** [CUSTOMER_LIFECYCLE.md](../CUSTOMER_LIFECYCLE.md)

#### SAAS-B2.17a: Customer data export

- **Status in first plan:** MISSING
- **Phase:** P7 completion (export_jobs); P8 completion (tenant_data)
- **Capability status:** PLANNED(P8)
- **Gap:** Only CSV reports existed; no full tenant export, manifest or download control
- **Solution:** export_jobs kind tenant_data in the backend worker: streaming zip from ObjectStore, each object re-hashed, ES256 JWS manifest from DB rows; re-auth; 1 running and 1 full per 7 d; 7 d file; scope rechecked; all CAs notified
- **Where (components, DB, API, UI):** exports module, worker, ObjectStore; app.export_jobs; POST /api/v1/exports {kind:tenant_data}, /exports/{id}/access; /settings/data
- **Acceptance tests:** ISO-14 (T-SAAS-35, T-SAAS-36)
- **External dependencies and risk:** None; exfiltration by a hijacked CA limited by re-auth, notices and rate
- **Documented in:** [CUSTOMER_LIFECYCLE.md](../CUSTOMER_LIFECYCLE.md)

#### SAAS-B2.17b: Account deletion (company closure and purge)

- **Status in first plan:** MISSING
- **Phase:** P8 completion
- **Capability status:** PLANNED(P8)
- **Gap:** Close endpoint was cut; no cooling-off, purge, residual check, certificate or restore safety
- **Solution:** /company/closure with typed ref and re-auth, 30 d cooling-off (min 7), cancel to status_before_closing; resumable purge as app_eraser with S3 eraser key, {pre,deleted,post} per table, certificate only if clean; replay_ledger
- **Where (components, DB, API, UI):** worker --queue erasure, platform app; platform.tenant_purges, replay_ledger; /api/v1/company/closure, POST /admin/v1/tenants/{id}/closure; /settings/data
- **Acceptance tests:** TEN-06, OPS-01 (T-SAAS-37, T-SAAS-38, T-SEC-55, T-FE-34)
- **External dependencies and risk:** Counsel on legal retention periods; irreversible, so cooling-off and the legal_order guard apply
- **Documented in:** [CUSTOMER_LIFECYCLE.md](../CUSTOMER_LIFECYCLE.md)

#### SAAS-B2.19: Invitation workflows

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P2 completion
- **Capability status:** PLANNED(P2)
- **Gap:** Invite carried sites only: no camera scope, resend limit, re-auth or scope compatibility check
- **Solution:** Invite with role or custom role and scope{mode,site_ids,camera_ids,group_ids}; re-auth; resend 3/day; scope revalidated at accept (422 scope_incompatible); a company_admin invite notifies all other CAs
- **Where (components, DB, API, UI):** users module; identity.invitations; /api/v1/invitations, /invitations/{id}/resend, /auth/invitations/{lookup|accept}; InviteDialog, ScopePicker, /accept-invite
- **Acceptance tests:** ISO-06, TEN-05 (T-SAAS-10, T-FE-31)
- **External dependencies and risk:** SMTP for real mail; stale scope at accept drops invalid ids, empty scope = 409
- **Documented in:** [CUSTOMER_LIFECYCLE.md](../CUSTOMER_LIFECYCLE.md)

#### SAAS-B2.20: Account recovery when the last company admin loses access

- **Status in first plan:** MISSING
- **Phase:** P8 completion
- **Capability status:** PLANNED(P8)
- **Gap:** No path when the only company admin loses credentials or mailbox
- **Solution:** Uniform 202 opens a case; out-of-band check; two different platform admins (CHECK approved_by<>handled_by); 72 h cooling with cancel link to all CAs; result is an invitation, never a session
- **Where (components, DB, API, UI):** auth, platform app; platform.account_recoveries; /api/v1/auth/account-recovery(/cancel), /admin/v1/recoveries; /recover-account, admin /recoveries
- **Acceptance tests:** TEN-07 (T-SAAS-40)
- **External dependencies and risk:** Owner identity-check procedure; social engineering countered by two persons, cooling and notices
- **Documented in:** [CUSTOMER_LIFECYCLE.md](../CUSTOMER_LIFECYCLE.md)

#### SAAS-B2.21: Customer support requests (tickets)

- **Status in first plan:** MISSING
- **Phase:** P7 completion; P8 completion (open refs)
- **Capability status:** PLANNED(P7)
- **Gap:** Only video grants existed; no ticket, conversation or shared-diagnostics model
- **Solution:** support_tickets with public/internal messages; refs the customer explicitly shares (support_ticket_refs) with per-kind permission; no file upload; e-mail on reply; refs opened only via support_open_ref (P8)
- **Where (components, DB, API, UI):** support module; app.support_tickets, support_ticket_messages, support_ticket_refs; /api/v1/support-tickets*; /support, /support/new, /support/[id]
- **Acceptance tests:** ADM-03 (T-SAAS-30, T-SAAS-31, T-FE-35)
- **External dependencies and risk:** Support staffing and SMTP; secrets pasted in text get a pattern warning
- **Documented in:** [CUSTOMER_LIFECYCLE.md](../CUSTOMER_LIFECYCLE.md)

## B3 Super Admin and customer admin

#### SAAS-B3.1: Super Admin: view all customer companies, activate and suspend customers

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P2 core (API, TOTP, activation); P2 completion (admin screens) (● core gate of this phase)
- **Capability status:** PLANNED(P2)
- **Gap:** List and suspend existed; no companies, service profile, counts or notice rules; admin enrolment unsafe
- **Solution:** tenant_overview definer returns tenant, companies, profile and counts within the D-035 column allowlist; suspend rules per D-044; admins activate only via single-use admin_tokens plus TOTP (aiv admin bootstrap)
- **Where (components, DB, API, UI):** platform app; platform.tenants, admin_users, admin_tokens; GET /admin/v1/tenants*, POST /admin/v1/auth/activate; admin /tenants
- **Acceptance tests:** ADM-01, TEN-04, SCY-06 (T-SAAS-29, T-SAAS-08, T-SEC-54)
- **External dependencies and risk:** None; admin UI runs only in profile F to save RAM
- **Documented in:** [SUPER_ADMIN_DESIGN.md](../SUPER_ADMIN_DESIGN.md)

#### SAAS-B3.2: Super Admin: manage subscriptions and plans

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P2 completion (plans); P5 completion (prices, changes); P7 completion (invoices)
- **Capability status:** PLANNED(P5); PROVIDER-DEPENDENT(P10)
- **Gap:** Plan CRUD existed; no immutable versions, prices, intervals, change decisions, invoices or dunning
- **Solution:** Plan versions immutable after publish (publish fails if a required key is missing); plan_prices per interval; subscription-change decisions; manual invoices and payments (ManualBillingProvider); dunning worklist with breaker
- **Where (components, DB, API, UI):** platform app, billing; catalog.plans, plan_versions, plan_prices; billing.invoices, payments; /admin/v1/{plans,subscription-changes,invoices,dunning}
- **Acceptance tests:** BIL-02, BIL-04 (T-SAAS-13, T-SAAS-21, T-SAAS-22)
- **External dependencies and risk:** Owner prices and tax adviser; a mis-published plan is prevented by immutable versions
- **Documented in:** [SUPER_ADMIN_DESIGN.md](../SUPER_ADMIN_DESIGN.md)

#### SAAS-B3.3+B3.4: Super Admin: platform usage, camera and recorder totals, edge, media and AI health

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P3-P6 completion (edge, nodes, usage, workers); P8 completion (drain)
- **Capability status:** PLANNED(P5)
- **Gap:** Per-tenant usage only; no totals, ranking, node drain or AI worker view
- **Solution:** /admin/v1/overview and /usage?group=tenant&meter&top with as_of; edge-health from edge_sessions; media-nodes list P4, drain and budget PATCH P8 with re-auth; ai-workers from platform.ai_workers; column-limited
- **Where (components, DB, API, UI):** platform app; billing.usage_metrics, app.edge_sessions, media.media_nodes, platform.ai_workers; /admin/v1/{overview,usage,edge-health,media-nodes,ai-workers}
- **Acceptance tests:** ADM-02, MED-07 (T-SAAS-28, T-SAAS-29, T-MEDIA-20, T-AI-31)
- **External dependencies and risk:** None; values lag up to 5 min and show as_of
- **Documented in:** [SUPER_ADMIN_DESIGN.md](../SUPER_ADMIN_DESIGN.md)

#### SAAS-B3.5: Super Admin: manage AI module availability and the compatibility registry

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P5 completion (compatibility); P6 core (module API, CLI release); P6 completion (admin UI) (● core gate of this phase)
- **Capability status:** PLANNED(P6)
- **Gap:** Global module status only; no evidence-gated release, tenant override or compatibility evidence workflow
- **Solution:** availability planned|unavailable|available; release needs accuracy and latency rows plus evaluator (aiv ai release = admin API); ai.module.<key> overrides; global disable pauses configs; compatibility CRUD with test-runs
- **Where (components, DB, API, UI):** platform aimodules, compat; catalog.ai_modules, ai_module_versions, recorder_compatibility, recorder_test_runs; /admin/v1/ai-modules, /admin/v1/compatibility; admin /ai
- **Acceptance tests:** AIM-01, REC-03 (T-AI-03, T-SAAS-12, T-EDGE-47)
- **External dependencies and risk:** None; a global disable stops detections, so the confirm dialog shows the affected count
- **Documented in:** [SUPER_ADMIN_DESIGN.md](../SUPER_ADMIN_DESIGN.md)

#### SAAS-B3.6+B3.7: Super Admin: system errors, platform audit logs and global settings

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P2 completion (settings, audit); P8 completion (errors, jobs)
- **Capability status:** PLANNED(P2); PLANNED(P8)
- **Gap:** Only /system/health; settings allowlist lacked lifecycle keys and validation
- **Solution:** ops.error_groups by fingerprint (class, route template, count, last request_id; no bodies) plus dead jobs via jobs.admin_list; typed settings registry, unknown key 422, old/new audited; platform audit chain
- **Where (components, DB, API, UI):** platform app, logging; ops.error_groups, platform.settings, audit.audit_logs; /admin/v1/system/{errors,jobs}, /settings, /audit-logs; admin /system, /config, /audit
- **Acceptance tests:** ADM-02, SCY-03 (T-SAAS-41, T-SAAS-42, T-SEC-17)
- **External dependencies and risk:** None; PII avoided by storing exception class names and route templates only
- **Documented in:** [SUPER_ADMIN_DESIGN.md](../SUPER_ADMIN_DESIGN.md)

#### SAAS-B3.8: Super Admin: manage support requests

- **Status in first plan:** MISSING
- **Phase:** P7 completion; P8 completion (open refs)
- **Capability status:** PLANNED(P7)
- **Gap:** No queue, assignment, internal notes or status model
- **Solution:** Admin queue with assignment, internal notes (visibility column under RLS), canned status, SLA timer by support.tier; shared refs open only through support_open_ref with the per-kind tenant permission (P8)
- **Where (components, DB, API, UI):** platform app; app.support_tickets, support_ticket_messages, support_ticket_refs; /admin/v1/support-tickets*; admin support pages
- **Acceptance tests:** ADM-03 (T-SAAS-30, T-SAAS-31)
- **External dependencies and risk:** Owner SLA values; internal notes kept private by the visibility policy
- **Documented in:** [SUPER_ADMIN_DESIGN.md](../SUPER_ADMIN_DESIGN.md)

#### SAAS-B3.9: No unrestricted Super Admin video access; support viewing explicit, time-limited, audited

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P2 core (data boundary); P8 completion (grants) (● core gate of this phase)
- **Capability status:** PLANNED(P2); PLANNED(P8)
- **Gap:** Grant existed; no ticket link, narrowing, CA re-auth, camera FK table, cross-border rule or live banner
- **Solution:** Column allowlist; no admin stream without active grant (403 grant_inactive); grant per ticket, 1-16 cameras in support_grant_cameras, <= 4 h, 2 streams, CA re-auth, cross-border consent, kick <= 5 s, both audit chains
- **Where (components, DB, API, UI):** platform app, media agent; app.support_grants, support_grant_cameras, consent_records; /api/v1/support-grants*, /admin/v1/support-grants*; /settings/support-access
- **Acceptance tests:** ADM-01, ADM-04 (T-SAAS-29, T-SAAS-32, T-SEC-28, T-FE-36)
- **External dependencies and risk:** Owner support policy; staff screen capture cannot be prevented, covered by policy and audit
- **Documented in:** [SUPER_ADMIN_DESIGN.md](../SUPER_ADMIN_DESIGN.md)

#### SAAS-B3.10+B3.11: Customer Admin manages own company, sites, users, roles, devices, AI, events, billing

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P2-P7 completion (pages); P8 completion (custom roles)
- **Capability status:** PLANNED(P2); PLANNED(P8)
- **Gap:** Subscription, usage and role management incomplete; only four fixed roles
- **Solution:** Every page bound to a permission via page.meta.ts; custom roles from delegable permissions only (FK to key,delegable), built-ins immutable, T-level keys need scope all (422 scope_incompatible), feature roles.custom
- **Where (components, DB, API, UI):** apps/web, users module; identity.custom_roles, custom_role_permissions; /api/v1/roles*, /users*; /company, /sites, /users, /roles, /billing, /usage
- **Acceptance tests:** TEN-05, ISO-07 (T-SAAS-45, T-FE-10, T-SAAS-11)
- **External dependencies and risk:** None; escalation blocked by the delegable FK and a catalog test on built-in roles
- **Documented in:** [SUPER_ADMIN_DESIGN.md](../SUPER_ADMIN_DESIGN.md)

#### SAAS-B3.12: Permissions at tenant, site and camera level on every API, list, SSE, alert and export

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P2 core (modes, matrix); P5 core (cameras mode); P6-P7 core (SSE, alerts) (● core gate of this phase)
- **Capability status:** PLANNED(P2); PLANNED(P5)
- **Gap:** Tenant and site scope only; outbox had no camera or recipient; no camera filter in lists, SSE or exports
- **Solution:** scope_mode all|sites|cameras; AccessScope required in every repository, ticket, SSE, notification and export; access groups via FK on is_access_group; outbox audience and channel_id; scope change calls MediaRevocation
- **Where (components, DB, API, UI):** principal, repositories, SSE, notify; identity.membership_*, app.camera_groups, jobs.outbox; GET,PUT /api/v1/users/{id}/scope; ScopePicker, /users
- **Acceptance tests:** ISO-06, ISO-08, ISO-09 (T-SCL-26, T-SEC-06, T-EVT-31, T-SEC-07)
- **External dependencies and risk:** None; a missed filter leaks, so the matrix adds a camera-scoped actor to every route
- **Documented in:** [SUPER_ADMIN_DESIGN.md](../SUPER_ADMIN_DESIGN.md)

## B4 Recorder integration scope

#### EDGE-B4-1: DVR: analog coax cameras read through the network channel streams the DVR exposes

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P3 completion (WP 3.7 sim); P5 completion (UI); P9 (hardware)
- **Capability status:** SIMULATED-ONLY(P3); HARDWARE-DEPENDENT(P9)
- **Gap:** Analog inputs enumerated, but no input type, video-loss state or coax test procedure
- **Solution:** camera_channels.input_kind analog|ip; vendor video-loss status maps to stream_unavailable(video_loss), REC-VLOSS simulator; channel badge Analog/IP; TP-DVR 12-step procedure on a real DVR
- **Where (components, DB, API, UI):** edge recorders/*, status derivation, simulators; app.camera_channels.input_kind; POST /edge/v1/recorders/{id}/channels; /cameras/[id] badge
- **Acceptance tests:** AC-07, REC-04 (T-EDGE-45, T-EDGE-50)
- **External dependencies and risk:** Real DVR plus coax camera; some DVRs send a no-video image with valid bytes
- **Documented in:** [EDGE_CONNECTOR_DESIGN.md](../EDGE_CONNECTOR_DESIGN.md)

#### EDGE-B4-2: NVR: Ethernet/PoE cameras, possibly isolated PoE network; test each recorder model

- **Status in first plan:** MISSING
- **Phase:** P5 completion (registry); P9 (validation)
- **Capability status:** HARDWARE-DEPENDENT(P9)
- **Gap:** No statement of PoE isolation behaviour, per-model test or rule against direct camera access
- **Solution:** Read only the NVR LAN interface, never route or bridge to PoE ports (target_policy); TP-NVR procedure stored per model in recorder_test_runs; registry poe_isolated flag; wizard help text
- **Where (components, DB, API, UI):** target_policy, compat registry; catalog.recorder_compatibility.poe_isolated, recorder_test_runs; /admin/v1/compatibility/{id}/test-runs
- **Acceptance tests:** REC-04, REC-03 (T-EDGE-51, T-EDGE-47)
- **External dependencies and risk:** Real NVR with PoE ports; some models cap proxied sub-streams or sessions
- **Documented in:** [EDGE_CONNECTOR_DESIGN.md](../EDGE_CONNECTOR_DESIGN.md)

#### EDGE-B4-3: Standalone Wi-Fi camera integration is not first-release scope

- **Status in first plan:** COVERED
- **Phase:** P3 core (● core gate of this phase)
- **Capability status:** PLANNED(P3)
- **Gap:** Not stated as a product rule; an ONVIF camera could still connect as a 1-channel recorder
- **Solution:** Adapters require a recorder entity; wizard text says recorders only; no camera-direct flow; such a device shows as untested
- **Where (components, DB, API, UI):** edge recorders; recorder wizard copy
- **Acceptance tests:** REC-01 (T-EDGE-43)
- **External dependencies and risk:** None
- **Documented in:** [EDGE_CONNECTOR_DESIGN.md](../EDGE_CONNECTOR_DESIGN.md)

## B5 Customer networking

#### EDGE-B5-1+B5-4: Private LAN addressing, NAT, outbound-only edge; no port forwarding; cloud never dials NVR

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P3 core; P9 (NAT at L3) (● core gate of this phase)
- **Capability status:** PLANNED(P3); CLOUD-DEPENDENT(P9)
- **Gap:** Private-IP guard existed for probes only; no routed-subnet rule, endpoint list or NAT idle-timeout handling
- **Solution:** Edge opens only outbound TCP 443 to api, ingest and dl hosts; zero non-loopback listeners, no UPnP; target_policy on every dial (IP literal, connected subnet or local CIDR); WS ping 20 s; cloud has no recorder dialer
- **Where (components, DB, API, UI):** edge net/ifaces, target_policy, control; recorders.host as data only; GET /edge/v1/net/probe; Setup App Network page and printable network sheet
- **Acceptance tests:** NET-01, NET-05 (T-EDGE-01, T-EDGE-02, T-EDGE-58, T-EDGE-52)
- **External dependencies and risk:** Second network and cloud VM for L3; NATs with < 20 s idle timeout reconnect often
- **Documented in:** [NETWORKING_ARCHITECTURE.md](../NETWORKING_ARCHITECTURE.md)

#### EDGE-B5-2: Ethernet and Wi-Fi handling on the edge PC

- **Status in first plan:** MISSING
- **Phase:** P8 completion
- **Capability status:** PLANNED(P8); HARDWARE-DEPENDENT(P9)
- **Gap:** No interface type, link-quality rule or Wi-Fi client-isolation diagnosis
- **Solution:** IfType detection, recorder RTT/loss sampling, NET-WIFI and LAN-ISOLATED codes, Ethernet recommended in the wizard; same LAN on wired plus Wi-Fi warns NET-DUP-PATH and prefers wired
- **Where (components, DB, API, UI):** edge net/ifaces, diagnostics/tree; app.edge_state reported.net; Edge detail Network card, Setup App
- **Acceptance tests:** NET-02 (T-EDGE-18, T-EDGE-09)
- **External dependencies and risk:** Wi-Fi site for L2; virtual adapters misreport type and are ignored unless they route
- **Documented in:** [NETWORKING_ARCHITECTURE.md](../NETWORKING_ARCHITECTURE.md)

#### EDGE-B5-3: Subnets, VLANs, network isolation and dual-NIC edge placements

- **Status in first plan:** MISSING
- **Phase:** P3 completion (policy); P8 completion (checks); P9 (site)
- **Capability status:** PLANNED(P8); HARDWARE-DEPENDENT(P9)
- **Gap:** No supported placements, route checks or overlap handling
- **Solution:** Placements PA camera VLAN, PB routed VLAN with ACL and manual IP, PC dual NIC without routing; GetBestRoute2 pins iface_guid; refuse only unprovable overlaps holding the recorder IP; IP forwarding, ICS, bridge off
- **Where (components, DB, API, UI):** edge net/ifaces, target_policy; edge-local recorder.iface_guid; Setup App placement helper; docs/NETWORKING_ARCHITECTURE.md
- **Acceptance tests:** NET-02 (T-EDGE-04, T-EDGE-09)
- **External dependencies and risk:** Managed switch or VLAN lab; MediaMTX cannot bind a source address, so OS routing decides
- **Documented in:** [NETWORKING_ARCHITECTURE.md](../NETWORKING_ARCHITECTURE.md)

#### EDGE-B5-5+B5-14: Firewall requirements and network failure diagnosis with customer-readable messages

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P3 completion (map, core codes); P8 completion (reader, full tree)
- **Capability status:** PLANNED(P3); PLANNED(P8)
- **Gap:** Ports known per service, but no customer table, firewall reader, error map or ordered decision tree
- **Solution:** Customer endpoint table; read-only INetFwPolicy2 reader and Winsock error map; ordered tree yields one primary code with message, fix and owner (you/IT/us); same JSON in Setup App and dashboard
- **Where (components, DB, API, UI):** edge diagnostics/{tree,codes,firewall}; app.edge_diagnostics primary_code, codes; POST /api/v1/edges/{id}/commands (edge.diagnostics); DiagnosticsReport
- **Acceptance tests:** NET-02, NET-05 (T-EDGE-16, T-EDGE-17, T-EDGE-18, T-EDGE-55)
- **External dependencies and risk:** Firewall lab for L3; third-party firewalls are only inferable from errors
- **Documented in:** [NETWORKING_ARCHITECTURE.md](../NETWORKING_ARCHITECTURE.md)

#### EDGE-B5-6: DNS design for edge connectivity

- **Status in first plan:** MISSING
- **Phase:** P3 completion
- **Capability status:** PLANNED(P3)
- **Gap:** No resolver behaviour, private-answer or hijack handling
- **Solution:** OS resolver, A/AAAA happy-eyeballs, private-answer and captive-portal detection, NET-DNS codes, no DoH; failures feed the diagnosis tree
- **Where (components, DB, API, UI):** edge net/probe, diagnostics; GET /edge/v1/net/probe; Diagnostics rows
- **Acceptance tests:** NET-02 (T-EDGE-18)
- **External dependencies and risk:** None; split-horizon DNS needs customer IT action
- **Documented in:** [NETWORKING_ARCHITECTURE.md](../NETWORKING_ARCHITECTURE.md)

#### EDGE-B5-7+B5-8: DHCP: edge PC lease change and recorder address change

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P5 completion (recorder); P8 completion (edge PC)
- **Capability status:** SIMULATED-ONLY(P5); HARDWARE-DEPENDENT(P9)
- **Gap:** No interface-change handling; device_uid existed, but no relocation algorithm and host uniqueness broke on IP swap
- **Solution:** NotifyIpInterfaceChange plus 10 s poll rebinds discovery and redials; recorder relocation by EPR+MAC evidence, address_mode follow_uid|confirm|fixed, canary and serial check; host unique only for manual uid
- **Where (components, DB, API, UI):** edge net/relocate, recorders/manager; app.recorders address_mode, pending_host; POST /edge/v1/recorders/{id}/address, /api/v1/recorders/{id}/address/confirm
- **Acceptance tests:** NET-02, EDG-07 (T-EDGE-08, T-EDGE-05, T-EDGE-06, T-EDGE-07)
- **External dependencies and risk:** Real recorder for L2; LAN spoofing of EPR/MAC limited by digest-only auth plus serial check
- **Documented in:** [NETWORKING_ARCHITECTURE.md](../NETWORKING_ARCHITECTURE.md)

#### EDGE-B5-9+B5-10: Proxy support for control and media paths

- **Status in first plan:** MISSING
- **Phase:** P4 (F18/F19 only if P0-6 fails); P8 completion (control, CONNECT, F20/F21); P9 (WSS)
- **Capability status:** SIMULATED-ONLY(P8); PLANNED(P9); DEFERRED(P9)
- **Gap:** No proxy config; library auto-proxy unhandled in a service; MediaMTX forward has no proxy option
- **Solution:** Control: direct, system (WinHTTP machine + PAC) or manual, explicit proxy per client, Basic only. Media: MediaRelay loopback with direct, HTTP CONNECT or RTSP-in-WSS upstream, verified chain and host
- **Where (components, DB, API, UI):** edge net/proxy, net/relay, pump; HAProxy SNI passthrough; local PUT /api/network/proxy; Setup App Network+Proxy page; stream 'via proxy' badge
- **Acceptance tests:** NET-03, NET-04, MED-08 (T-EDGE-10, T-EDGE-11, T-EDGE-13, T-EDGE-15)
- **External dependencies and risk:** Corporate proxy for L3; NTLM, Negotiate and SOCKS DEFERRED(P9); relay CPU unmeasured
- **Documented in:** [NETWORKING_ARCHITECTURE.md](../NETWORKING_ARCHITECTURE.md)

#### EDGE-B5-11: TLS-inspection handling

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P8 completion; P9 (issuance gate, L3)
- **Capability status:** SIMULATED-ONLY(P8); HARDWARE-DEPENDENT(P9)
- **Gap:** OS-store trust flagged by research; no detection, blocking policy, update path or message
- **Solution:** Chain valid only in OS store = inspected: blocked; local audited Accept switch allows control, media then needs WSS; inspected or unknown_root = update_only (scope=update token); root bundle ships as signed trust_bundle
- **Where (components, DB, API, UI):** edge net/tlsmode, pairing, relay; edge_state reported.net.tls_mode, catalog.edge_releases kind trust_bundle; GET /edge/v1/updates/manifest; Setup App warning
- **Acceptance tests:** NET-03 (T-EDGE-14, T-EDGE-64)
- **External dependencies and risk:** Inspecting proxy for L3; if accepted, the inspector sees tokens, tickets and video
- **Documented in:** [NETWORKING_ARCHITECTURE.md](../NETWORKING_ARCHITECTURE.md)

#### EDGE-B5-12: Multicast discovery behaviour and fallbacks

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P3 core (WSD in G3-core) (● core gate of this phase)
- **Capability status:** SIMULATED-ONLY(P3); HARDWARE-DEPENDENT(P9)
- **Gap:** WS-Discovery designed; firewall reply window, VLAN limits and sweep fallback missing
- **Solution:** Per-NIC ephemeral sockets, probes at 0 and 1 s, unicast probe, manual IP always offered, opt-in same-/24 sweep, installer LocalSubnet rule; 'Not found? Enter IP'
- **Where (components, DB, API, UI):** edge discovery/ws_discovery; command discovery.start via /api/v1/edges/{id}/commands; Setup App Discovery page
- **Acceptance tests:** AC-05 (T-EDGE-03, T-EDGE-04)
- **External dependencies and risk:** None; public-profile firewall may drop replies, so manual IP stays first-class
- **Documented in:** [NETWORKING_ARCHITECTURE.md](../NETWORKING_ARCHITECTURE.md)

#### EDGE-B5-13: Separate control and media communication paths

- **Status in first plan:** COVERED
- **Phase:** P4 core (● core gate of this phase)
- **Capability status:** PLANNED(P4)
- **Gap:** Independence rules were implicit
- **Solution:** Different host, socket and credential per plane; control loss keeps media running; independent backoff by cause (D-230); edge shows control and media state separately
- **Where (components, DB, API, UI):** edge control, pump; GET /edge/v1/ws, RTSPS ingest; Edge detail
- **Acceptance tests:** MED-01 (T-EDGE-59, T-MEDIA-02)
- **External dependencies and risk:** None; a shared uplink still couples them
- **Documented in:** [NETWORKING_ARCHITECTURE.md](../NETWORKING_ARCHITECTURE.md)

#### EDGE-B5-15: Customer in USA, cloud in another region: long-haul RTT, loss and uplink suitability

- **Status in first plan:** MISSING
- **Phase:** P0 core (rtt250); P5 completion (uplink check); P9 (envelope) (● core gate of this phase)
- **Capability status:** PLANNED(P5); CLOUD-DEPENDENT(P9)
- **Gap:** No area row; no long-RTT evidence before P9 and no remedy for long-haul uplinks (critic MED-21, CF-16)
- **Solution:** Fault-proxy rtt250 (125 ms one-way + 20 ms jitter) in P0-6 and AC-17; 10 s single-TLS-flow check to the ingest host; 409 uplink_insufficient if p10 < 1.5x kbps (audited override); per-region envelope after P9
- **Where (components, DB, API, UI):** edge onboarding, fault proxy; PATCH /api/v1/cameras/{id} (uplink_override); onboarding forwarding step; docs/NETWORKING_ARCHITECTURE.md
- **Acceptance tests:** GOV-01, AC-17, NET-05 (T-SCL-17, T-MEDIA-19)
- **External dependencies and risk:** Remote site and cloud VM; TCP goodput at high RTT unproven until P9 (RK-54)
- **Documented in:** [NETWORKING_ARCHITECTURE.md](../NETWORKING_ARCHITECTURE.md)

## B6 Edge Connector

#### EDGE-B6-1+B6-8: Setup App and Background Service as separate components; IPC, privileges, secure config

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P3 core (console UI, profile); P8 core and completion (launcher, ACL, services) (● core gate of this phase)
- **Capability status:** PLANNED(P3); HARDWARE-DEPENDENT(P9)
- **Gap:** Setup UI lived in the service with no launcher, operator ACL, updater split or protected build profile
- **Solution:** edge-setup.exe unprivileged launcher; Setup UI served by the service on 127.0.0.1 with 60 s code via named pipe (Administrators, operators.json); core as NT SERVICE virtual account; signed build_profile; ProgramData ACL check
- **Where (components, DB, API, UI):** edge host/, setup_ui/, setup_launcher/, updater/, config.py; local POST /api/session; Setup App pages
- **Acceptance tests:** EDG-01, EDG-09 (T-EDGE-28, T-EDGE-29, T-EDGE-62)
- **External dependencies and risk:** Admin PC or VM for service install; local administrators can always tamper
- **Documented in:** [EDGE_CONNECTOR_DESIGN.md](../EDGE_CONNECTOR_DESIGN.md)

#### EDGE-B6-2+B6-3: Setup App: pair, discover, add, test, enumerate, select; diagnostics and service status

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P3 core (flows); P3 completion (console service page); P8 completion (service) (● core gate of this phase)
- **Capability status:** SIMULATED-ONLY(P3); HARDWARE-DEPENDENT(P9)
- **Gap:** Setup flows designed; no service state (account, start type, last exit, version, pointer) or restart verb
- **Solution:** Local flows kept: pair, discover, manual add, credentials entered locally, test, enumerate, select channels and profile; GET /api/service from host pipe and restart_core verb on the Welcome/Service page
- **Where (components, DB, API, UI):** edge setup_ui, host pipe; local /api/*, GET /api/service, POST /api/service/restart; /edge/v1/recorders*; Setup App
- **Acceptance tests:** AC-05, AC-08, EDG-09 (T-EDGE-29, T-EDGE-60, T-EDGE-28)
- **External dependencies and risk:** Admin PC for real service status
- **Documented in:** [EDGE_CONNECTOR_DESIGN.md](../EDGE_CONNECTOR_DESIGN.md)

#### EDGE-B6-4: Setup App: configure forwarding and AI permissions

- **Status in first plan:** MISSING
- **Phase:** P5 completion (WP 5.6)
- **Capability status:** PLANNED(P5)
- **Gap:** Only a cloud-side forwarding switch existed; customer could not restrict at the edge
- **Solution:** Per-channel allow_forwarding and allow_ai held at edge, mirrored and enforced both sides (409 edge_policy_denied); policy_mode local or delegated chosen at pairing; until WP 5.6 only delegated is accepted
- **Where (components, DB, API, UI):** edge state, reconciler, cameras service, AI leases; app.camera_channels edge_allow_*, app.edge_devices.policy_mode; POST /edge/v1/recorders/{id}/channels
- **Acceptance tests:** CAM-03 (T-EDGE-40)
- **External dependencies and risk:** None; adds onboarding friction, so delegated mode is offered
- **Documented in:** [EDGE_CONNECTOR_DESIGN.md](../EDGE_CONNECTOR_DESIGN.md)

#### EDGE-B6-5: Windows service: install, auto-start, continuous run, safe restart, automatic recovery

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P3 completion (console host); P8 completion; P9 (service proof)
- **Capability status:** SIMULATED-ONLY(P8); HARDWARE-DEPENDENT(P9)
- **Gap:** Scripts only; watchdog, sleep prevention, SCM recovery and reboot behaviour unspecified
- **Solution:** Delayed-auto service, SCM recovery 5/30/60 s, host watchdog (30 s silence restarts core), Job Object, ES_SYSTEM_REQUIRED, graceful stop 20 s; console supervisor stand-in before P8
- **Where (components, DB, API, UI):** edge host/, installer; Setup App Service page
- **Acceptance tests:** AC-03, EDG-10 (T-EDGE-61, T-EDGE-30)
- **External dependencies and risk:** Admin Windows VM or PC; failure flag takes effect only after next system start
- **Documented in:** [EDGE_CONNECTOR_DESIGN.md](../EDGE_CONNECTOR_DESIGN.md)

#### EDGE-B6-6: Service: device auth, recorder connect, RTSP read, forward, heartbeat, commands, reconnect

- **Status in first plan:** COVERED
- **Phase:** P3 core; P4 core (● core gate of this phase)
- **Capability status:** SIMULATED-ONLY(P3); HARDWARE-DEPENDENT(P9)
- **Gap:** None in design; recorder redial lockout and audio handling added by review
- **Solution:** Kept; LIVE supervisor deletes non-running paths before the MediaMTX 5 s retry (D-233); FFmpeg strips audio to loopback ch_x_v; publish ticket 24 h in memory, never in argv; backoff by cause
- **Where (components, DB, API, UI):** edge core, control client, pump, recorders/supervisor; GET /edge/v1/ws, /edge/v1/desired
- **Acceptance tests:** AC-08, MED-01, EDG-08 (T-EDGE-60, T-EDGE-59b, T-EDGE-38)
- **External dependencies and risk:** None; F7 failure on the minimum host makes the loopback SourceGate mandatory
- **Documented in:** [EDGE_CONNECTOR_DESIGN.md](../EDGE_CONNECTOR_DESIGN.md)

#### EDGE-B6-7+B6-21: Signed installer and official HTTPS distribution; chat apps only for a controlled pilot

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P3 (CapabilityNotice only); P8 completion (build, policy); P9 (signing)
- **Capability status:** PLANNED(P8); PROVIDER-DEPENDENT(P9)
- **Gap:** Scripts only; no unsigned-build policy, pilot expiry or download verification
- **Solution:** PyInstaller onedir + Inno Setup, every PE signed (OV SHA-256 + RFC 3161); unsigned builds refuse the production issuer; pilot builds expire in 30 d, tenant-limited, hash shown; production only from the dl host
- **Where (components, DB, API, UI):** packaging/, CI signing job; catalog.edge_releases channel, publisher; GET /api/v1/edge-installer (P8); Edge > Add connector download card
- **Acceptance tests:** EDG-05, EDG-10 (T-EDGE-56, T-EDGE-33)
- **External dependencies and risk:** OV code-signing certificate and dl host; SmartScreen reputation takes time even when signed
- **Documented in:** [EDGE_CONNECTOR_DESIGN.md](../EDGE_CONNECTOR_DESIGN.md)

#### EDGE-B6-9+B6-10: Encrypted recorder credentials and credential rotation

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P3 core (store); P5 completion (sealed entry, rotation) (● core gate of this phase)
- **Capability status:** PLANNED(P3); HARDWARE-DEPENDENT(P9)
- **Gap:** DPAPI under virtual account unproven; new password replaced old before verification; DEK never rotated
- **Solution:** DPAPI store (LOCAL_MACHINE+entropy fallback by lab test); cloud keeps version and masked hint only; candidate verified by one canary before old is erased; DEK rewrap every 180 d; browser-sealed entry (P5)
- **Where (components, DB, API, UI):** edge identity/secret_store, recorders/auth_circuit; app.recorder_credentials (no secret); PUT /api/v1/recorders/{id}/credentials, GET /api/v1/edges/{id}/sealing-key
- **Acceptance tests:** EDG-01, EDG-02, EDG-10 (T-EDGE-25, T-EDGE-27, T-SEC-12, T-EDGE-26)
- **External dependencies and risk:** Admin PC for virtual-account DPAPI; DPAPI loss means passwords are re-entered
- **Documented in:** [EDGE_CONNECTOR_DESIGN.md](../EDGE_CONNECTOR_DESIGN.md)

#### EDGE-B6-11+B6-12: Device identity, pairing expiry and device key rotation

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P3 core (identity, expiry); P8 completion (rotation) (● core gate of this phase)
- **Capability status:** PLANNED(P3); PLANNED(P8)
- **Gap:** Identity and expiry designed; key rotation was cut by the critic
- **Solution:** Two P-256 keys, dt+jwt device token via private_key_jwt; pairing code 15 min, single use, burn at 5, 6-digit match; key rotation every 180 d or on demand with dual proof and 24 h retiring overlap
- **Where (components, DB, API, UI):** edge identity/keys, pairing; app.edge_device_keys, edge_pairing_tokens; /edge/v1/pairing/{start,prove,poll}, /edge/v1/keys/rotate
- **Acceptance tests:** AC-04, EDG-03 (T-EDGE-21, T-SEC-11, T-EDGE-22)
- **External dependencies and risk:** None; a stolen old key inside the overlap is covered by revoke
- **Documented in:** [EDGE_CONNECTOR_DESIGN.md](../EDGE_CONNECTOR_DESIGN.md)

#### EDGE-B6-13+B1/B6: Re-pair, hardware replacement and recorder reassignment between edges

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P5 completion (reassign); P8 completion (replacement)
- **Capability status:** PLANNED(P5); PLANNED(P8)
- **Gap:** Re-pair wiped state; camera identity, recorder ownership transfer and replacement permissions undefined
- **Solution:** Before P8: revoke + new pairing + reassign (epoch+1, credentials superseded, 409 recorder_owned_by_other_edge). P8: replaces_edge_id needs edge.pair, edge.revoke, recorder.manage, re-auth, typed name; old revoked after verify
- **Where (components, DB, API, UI):** pairing, recorders service; app.recorders.edge_device_id NULL, edge_pairing_tokens; /api/v1/recorders/{id}/reassign, /api/v1/sites/{id}/edge-pairing-codes
- **Acceptance tests:** EDG-06 (T-EDGE-23, T-EDGE-41, T-EDGE-42)
- **External dependencies and risk:** None; credentials must be re-entered; epoch blocks double publish
- **Documented in:** [EDGE_CONNECTOR_DESIGN.md](../EDGE_CONNECTOR_DESIGN.md)

#### EDGE-B6-14: Device revocation and local wipe

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P3 core (notice); P4 core (media kick) (● core gate of this phase)
- **Capability status:** PLANNED(P3); PLANNED(P4)
- **Gap:** A forged 401 or 4403 (e.g. from an inspecting proxy) could wipe a site
- **Solution:** Crypto-erase only on rev+jws RevocationNotice bound to device_id and jkt (key certified by an offline update key) or local unpair; bare 401/4403 only stops streams; revoke calls MediaRevocation, kick <= 5 s
- **Where (components, DB, API, UI):** edge control client, backend revoke; app.edge_devices revoked_*, media.revocations; POST /api/v1/edges/{id}/revoke; Revoke dialog
- **Acceptance tests:** AC-19, ISO-09 (T-EDGE-24, T-SEC-15, T-SEC-07)
- **External dependencies and risk:** None; an offline edge wipes only at next contact
- **Documented in:** [EDGE_CONNECTOR_DESIGN.md](../EDGE_CONNECTOR_DESIGN.md)

#### EDGE-B6-15: Upload bandwidth test and network diagnostics

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P5 completion (ingest check); P8 completion (bandwidth test)
- **Capability status:** PLANNED(P8); CLOUD-DEPENDENT(P9)
- **Gap:** Bandwidth command cut; no channel budget, cap handling or region caveat
- **Solution:** edge.bandwidth_test: two POSTs sharing test_id, 10 s or 25 MB, once per 10 min, p50/p10/RTT inflation, channel formula, states it measures the API region; plus the P5 single-flow ingest check (D-235)
- **Where (components, DB, API, UI):** edge diagnostics/bandwidth; app.edge_diagnostics kind=bandwidth; POST /edge/v1/bandwidth-sink; Edge detail 'about N channels'
- **Acceptance tests:** NET-02 (T-EDGE-20)
- **External dependencies and risk:** Real uplink for L3; measures the API region, not the ingest node, until P11b
- **Documented in:** [EDGE_CONNECTOR_DESIGN.md](../EDGE_CONNECTOR_DESIGN.md)

#### EDGE-B6-16: Multiple recorders and channels per edge with limits

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P3-P4 completion; P9 (scale)
- **Capability status:** PLANNED(P4); HARDWARE-DEPENDENT(P9)
- **Gap:** Per-stream supervisors existed; no host tiers, per-recorder session budget or isolation
- **Solution:** 8 recorders; 8/16/32 streams by host tier (default 16); session_budget 4 while unmeasured, +1 per clean 10 min run, cap 8; per-recorder breaker; admission by priority then age; all estimates until measured
- **Where (components, DB, API, UI):** edge recorders/manager, supervisor, entitlements; app.recorders.session_budget; desired.settings.max_streams; Edge detail capacity bar
- **Acceptance tests:** EDG-08 (T-EDGE-38, T-EDGE-39)
- **External dependencies and risk:** Bigger PC and real recorders; numbers are estimates until measured
- **Documented in:** [EDGE_CONNECTOR_DESIGN.md](../EDGE_CONNECTOR_DESIGN.md)

#### EDGE-B6-17+B6-18: Edge-cloud version compatibility, signed updates and rollback

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P3 core (negotiate); P8 core (transcripts); P8 completion (updates); P9 (signing) (● core gate of this phase)
- **Capability status:** PLANNED(P3); SIMULATED-ONLY(P8); PROVIDER-DEPENDENT(P9)
- **Gap:** N/N-1 rule only; A/B runtime, promotion, admin release API and privileged updater were cut
- **Solution:** Cloud accepts N and N-1 (180 d notice), frozen bootstrap API, update_only mode, golden transcripts; Ed25519-signed manifest, A/B pointer, health gate, rollback keeps live state.db (additive N/N-1 migrations)
- **Where (components, DB, API, UI):** contracts, gateway, update/, updater/; catalog.edge_releases, edge_devices.proto_version; GET /edge/v1/updates/manifest, /admin/v1/edge-releases
- **Acceptance tests:** EDG-04, EDG-05 (T-EDGE-34, T-EDGE-35, T-EDGE-31, T-EDGE-32)
- **External dependencies and risk:** Offline Ed25519 key custody and signing certificate; a bad updater release needs installer rerun
- **Documented in:** [EDGE_CONNECTOR_DESIGN.md](../EDGE_CONNECTOR_DESIGN.md)

#### EDGE-B6-19: Structured edge logging

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P3 completion
- **Capability status:** PLANNED(P3)
- **Gap:** Redaction designed; rotation, Event Log ids, field schema and upload consent missing
- **Solution:** JSON-lines schema, 10 MB x 10 files, 14 d, Windows Event Log ids 1000-1099, redaction property test; bundle uploaded only on command or customer click
- **Where (components, DB, API, UI):** edge logs/; app.edge_log_bundles; PUT /edge/v1/log-bundles/{command_id}, GET /api/v1/edges/{id}/logs; Logs page
- **Acceptance tests:** EDG-09 (T-EDGE-37)
- **External dependencies and risk:** None material
- **Documented in:** [EDGE_CONNECTOR_DESIGN.md](../EDGE_CONNECTOR_DESIGN.md)

#### EDGE-B6-20: Customer-controlled uninstall

- **Status in first plan:** MISSING
- **Phase:** P8 completion; P9 (install proof)
- **Capability status:** PLANNED(P8); HARDWARE-DEPENDENT(P9)
- **Gap:** No uninstall, deregister or keep/wipe choice
- **Solution:** Offline-safe uninstaller with keep/wipe choice, crypto-erase DEK first, deregister, remove firewall rules and services; offline removal shows offline until an admin retires it
- **Where (components, DB, API, UI):** installer.iss, cli unpair; app.edge_devices status retired, retired_reason; POST /edge/v1/device/deregister; Edge list 'Removed locally'
- **Acceptance tests:** EDG-09 (T-EDGE-36)
- **External dependencies and risk:** Admin VM for install and uninstall proof
- **Documented in:** [EDGE_CONNECTOR_DESIGN.md](../EDGE_CONNECTOR_DESIGN.md)

#### EDGE-B6-22: Linux edge support as a planned capability

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P8 completion (unit tests); P9 (install)
- **Capability status:** PLANNED(P8); HARDWARE-DEPENDENT(P9)
- **Gap:** Unit tests and keyfile only; no service unit, package or credential store
- **Solution:** Hardened systemd unit, .deb, LoadCredentialEncrypted, netlink watcher, same update manifest with os=linux; download card shows Planned
- **Where (components, DB, API, UI):** edge platform/linux, packaging/linux; app.edge_devices.os; same edge APIs; download card
- **Acceptance tests:** EDG-10 (T-EDGE-53)
- **External dependencies and risk:** Linux box or CI; two platforms double the support load
- **Documented in:** [EDGE_CONNECTOR_DESIGN.md](../EDGE_CONNECTOR_DESIGN.md)

## B7 Recorder discovery and compatibility

#### EDGE-B7-1+B7-4: ONVIF discovery, manual IP, ONVIF auth, profiles, RTSP acquisition, stream test, main/sub

- **Status in first plan:** COVERED
- **Phase:** P3 core; P9 (L2) (● core gate of this phase)
- **Capability status:** SIMULATED-ONLY(P3); HARDWARE-DEPENDENT(P9)
- **Gap:** None in design; vendor behaviour unproven on hardware
- **Solution:** Kept: discovery, ONVIF auth order, unauthenticated identity check before any credential, one canary per recorder with auth circuit, profile enumeration, stream.test, one forwarded profile per camera (live_profile, default sub)
- **Where (components, DB, API, UI):** edge discovery, recorders/onvif, rtsp/canary; commands discovery.start, recorder.probe, recorder.enumerate, stream.test; recorder wizard
- **Acceptance tests:** AC-05, AC-06, AC-08 (T-EDGE-03, T-EDGE-44, T-EDGE-60)
- **External dependencies and risk:** Hardware for L2; vendor SOAP quirks
- **Documented in:** [RECORDER_COMPATIBILITY.md](../RECORDER_COMPATIBILITY.md)

#### EDGE-B7-2: Extensible vendor adapters: generic ONVIF/RTSP, Hikvision, Dahua

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P3 core (onvif, generic, hikvision); P3 completion (dahua); P9 (L2) (● core gate of this phase)
- **Capability status:** SIMULATED-ONLY(P3); HARDWARE-DEPENDENT(P9)
- **Gap:** Protocol only; no versioned SPI, capability flags, conformance suite or loading rule
- **Solution:** Keys onvif, hikvision, dahua, generic_rtsp; SPI v1 with caps(), identity(), clock(); in-tree signed adapters only, each passing adapter_contract_suite; read-only verbs by repo test; dahua plus simulator in WP 3.7
- **Where (components, DB, API, UI):** edge recorders/base, registry, simulators; catalog.recorder_compatibility.adapter_key; adapter badge on recorder page
- **Acceptance tests:** REC-01, REC-02 (T-EDGE-43, T-SAAS-25)
- **External dependencies and risk:** Real recorders for claims; adapters first validated only against own simulator
- **Documented in:** [RECORDER_COMPATIBILITY.md](../RECORDER_COMPATIBILITY.md)

#### EDGE-B7-3: Channel mapping

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P3 core (mapping); P5 completion (duplicate check) (● core gate of this phase)
- **Capability status:** SIMULATED-ONLY(P3)
- **Gap:** Duplicate-image and shared SourceToken risk noted, not designed; deleted channels could revive
- **Solution:** channel_key unique per recorder (partial UNIQUE WHERE deleted_at IS NULL), channel_no display only; missing channel = stream_unavailable(not_found), never auto-deleted; snapshot dHash <= 4 flags same picture
- **Where (components, DB, API, UI):** edge recorders/*, setup_ui; app.camera_channels.channel_key; POST /edge/v1/recorders/{id}/channels; channel picker thumbnails
- **Acceptance tests:** AC-07 (T-EDGE-45, T-EDGE-46)
- **External dependencies and risk:** None; dark scenes look alike, so the check only warns
- **Documented in:** [RECORDER_COMPATIBILITY.md](../RECORDER_COMPATIBILITY.md)

#### EDGE-B7-5+B7-6: Compatibility registry with evidence, validation status and unsupported-model diagnostics

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P5 completion; P9 (L2 evidence)
- **Capability status:** PLANNED(P5); HARDWARE-DEPENDENT(P9)
- **Gap:** No auth behaviour, stream profiles, evidence runs, firmware retest rule or customer-readable reports
- **Solution:** Five tested_status values plus validation_level; append-only recorder_test_runs; trigger: supported needs a passing L2 run on the same firmware; CompatProbeReport with reason codes, redacted, opt-in attach to a ticket
- **Where (components, DB, API, UI):** platform compat, diagnostics/report; catalog.recorder_compatibility, recorder_test_runs, edge_diagnostics kind=compat; /admin/v1/compatibility*, /api/v1/compatibility
- **Acceptance tests:** REC-03 (T-EDGE-47, T-EDGE-48, T-EDGE-49, T-SCL-31)
- **External dependencies and risk:** Real hardware; firmware variety keeps coverage sparse
- **Documented in:** [RECORDER_COMPATIBILITY.md](../RECORDER_COMPATIBILITY.md)

## B8 Live streaming

#### MEDIA-B8-01+B8-02+B8-03: End-to-end CCTV-to-browser flow with separate control, media and playback planes

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P4 core; P6 core (AI path); P10 core (recorded plane) (● core gate of this phase)
- **Capability status:** PLANNED(P4)
- **Gap:** Flow existed as sequences; no per-hop plane contract, isolation tests or recorded-playback plane
- **Solution:** Plane table (host, protocol, auth, owner, failure effect, timing) per hop; separate hosts, credentials, failure domains; agent fails closed (view and ai 120 s, publish 900 s stale); AI reads private RTSP with ai ticket
- **Where (components, DB, API, UI):** edge, MediaMTX, media agent, API, player; app.viewer_sessions.mode; docs/MEDIA_STREAMING_DESIGN.md; camera Health tab
- **Acceptance tests:** MED-01, AC-12 (T-MEDIA-01, T-MEDIA-02, T-MEDIA-03, T-SCL-32)
- **External dependencies and risk:** Public hosts at P9; a shared uplink couples the planes
- **Documented in:** [MEDIA_STREAMING_DESIGN.md](../MEDIA_STREAMING_DESIGN.md)

#### MEDIA-B8-04+B8-13: Media plane: stream authentication, health, reconnection and interruption recovery

- **Status in first plan:** COVERED
- **Phase:** P4 core (● core gate of this phase)
- **Capability status:** PLANNED(P4)
- **Gap:** Transport not recorded per session; a single 60 s backoff could not meet the 30 s recovery gate
- **Solution:** Tickets, epochs and supervisor FSM kept; stream_sessions.transport; backoff by cause (transport cap 8 s plus staggered 0-3 s on network change, denial cap 60 s); recovery <= 30 s after link restore
- **Where (components, DB, API, UI):** edge pump, media agent; app.stream_sessions.transport, status_transitions; POST /internal/v1/media/nodes/{id}/status; Health tab
- **Acceptance tests:** AC-09, AC-17 (T-MEDIA-04, T-MEDIA-05, T-EDGE-59b)
- **External dependencies and risk:** Real ISP cut proof at P9; shared uplink congestion
- **Documented in:** [MEDIA_STREAMING_DESIGN.md](../MEDIA_STREAMING_DESIGN.md)

#### MEDIA-B8-05+B8-06: Browser playback: WebRTC/WHEP, HLS/LL-HLS fallback and playback token renewal

- **Status in first plan:** COVERED
- **Phase:** P4 core (WHEP, renewal); P4 completion (HLS); P9 (remote NAT) (● core gate of this phase)
- **Capability status:** PLANNED(P4); CLOUD-DEPENDENT(P9)
- **Gap:** Fixed 8 s join timeout shorter than the supported GOP
- **Solution:** Ladder UDP > ICE-TCP > LL-HLS; view ticket 12 min, make-before-break renewal from exp - max(90 s, 3x timeout), timeout max(8 s, gop_ms + 3 s); no HLS fallback while bytes flow; RBAC rechecked on renew
- **Where (components, DB, API, UI):** packages/player, MediaMTX, API; app.viewer_sessions; POST /api/v1/cameras/{id}/viewer-sessions, /viewer-sessions/{id}/renew; /live/[id]
- **Acceptance tests:** MED-02, ISO-12 (T-MEDIA-06, T-MEDIA-07, T-MEDIA-08, T-SEC-13)
- **External dependencies and risk:** Remote network for NAT proof; restrictive networks fall back to HLS
- **Documented in:** [MEDIA_STREAMING_DESIGN.md](../MEDIA_STREAMING_DESIGN.md)

#### MEDIA-B8-07: Multiple concurrent viewers

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P4 core (caps); P4 completion (fan-out); P9 (L4-A) (● core gate of this phase)
- **Capability status:** PLANNED(P4); CLOUD-DEPENDENT(P9)
- **Gap:** Per-path and per-ticket caps existed; no node egress admission, reader budget or fan-out test
- **Solution:** maxReaders 64 per path, 2 media sessions per viewer session; placement checks max_readers (WHEP+HLS+AI) and max_egress_kbps at 70 %; 409 media_capacity; plan viewers.concurrent.max; read replicas P11b
- **Where (components, DB, API, UI):** API, media agent; media.media_nodes max_readers, max_egress_kbps; POST /api/v1/cameras/{id}/viewer-sessions; limit error card
- **Acceptance tests:** MED-03, CAP-03 (T-MEDIA-09, T-FE-15, T-SCL-70)
- **External dependencies and risk:** Rented host for L4-A; more viewers of one camera unsupported until read replicas
- **Documented in:** [MEDIA_STREAMING_DESIGN.md](../MEDIA_STREAMING_DESIGN.md)

#### MEDIA-B8-08: Stream quality monitoring

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P4 core (guard); P4 completion (viewer stats); P5 completion (rollup); P8 completion (chart) (● core gate of this phase)
- **Capability status:** PLANNED(P4); PLANNED(P5)
- **Gap:** Live counters only; no history, grade, viewer QoE or bitrate guard
- **Solution:** Agent 5 s samples with kbps_60s and bitrate guard (1.5x estimate for 5 min = degraded; hard 8,000 kbps); stream_stats_5m rollup 14 d; good/fair/poor rules; viewer stats every 30 s (4/min) into qoe aggregates
- **Where (components, DB, API, UI):** media agent quality.py, player stats.ts; media.stream_stats_5m, app.stream_runtime, viewer_sessions.qoe; /viewer-sessions/{id}/stats, /cameras/{id}/stream-quality
- **Acceptance tests:** MED-04 (T-MEDIA-10, T-MEDIA-10b, T-MEDIA-11, T-MEDIA-52, T-FE-17)
- **External dependencies and risk:** None; fps is labelled by source because MediaMTX does not measure it
- **Documented in:** [MEDIA_STREAMING_DESIGN.md](../MEDIA_STREAMING_DESIGN.md)

#### MEDIA-B8-09+B8-10: Keep MediaMTX unless tests show it insufficient; validate RTSPS ingest and authentication

- **Status in first plan:** COVERED
- **Phase:** P4 core; P8 core (leak matrix) (● core gate of this phase)
- **Capability status:** PLANNED(P4)
- **Gap:** Spikes needed for record hot-add and tunnels; hook budget was 50x too loose; per-IP limits too small
- **Solution:** MediaMTX 1.21.4 kept; F0-F16 P4 entry gate; RTSPS TCP 443 only, plain RTSP publishers kicked <= 5 s; hook p99 <= 10 ms; per-IP 300 conn/10 s; F17 hot-add at WP 7.5; F18-F21 per D-015
- **Where (components, DB, API, UI):** MediaMTX, media agent hook, edge pump, HAProxy; GET /internal/v1/media/nodes/{id}/sync; docs/adr pump ADR
- **Acceptance tests:** GOV-01, AC-09, ISO-11 (T-MEDIA-14, T-SEC-27, T-MEDIA-50)
- **External dependencies and risk:** None; MediaMTX is replaced only if spikes fail (pump ADR)
- **Documented in:** [MEDIA_STREAMING_DESIGN.md](../MEDIA_STREAMING_DESIGN.md)

#### MEDIA-B8-11: TCP and firewall compatibility; no single protocol for every network

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P4 completion (N1); P8 completion (N2 spike); P9 (N3); P11b (SRT)
- **Capability status:** SIMULATED-ONLY(P8); CLOUD-DEPENDENT(P9); DEFERRED(P11b)
- **Gap:** Proxy-only and TLS-inspected networks had no design; SRT had no switch rule
- **Solution:** Matrix N1 direct RTSPS 443, N2 CONNECT relay (F20), N3 RTSP-in-WSS (F21 spike P8, build P9), SRT only per stream after P9 data, WHIP ingest UNAVAILABLE; same ticket rules on tunnels
- **Where (components, DB, API, UI):** edge net/relay, media agent hook; app.streams.srt_enabled, stream_sessions.transport; desired-state stream settings; Setup UI Network page
- **Acceptance tests:** NET-04, NET-05 (T-MEDIA-13, T-MEDIA-15, T-EDGE-13)
- **External dependencies and risk:** Corporate proxy and TLS-inspection site; proxies may rewrite WSS headers
- **Documented in:** [MEDIA_STREAMING_DESIGN.md](../MEDIA_STREAMING_DESIGN.md)

#### MEDIA-B8-12: Codec compatibility: H.264, H.265, B-frames, GOP, encrypted streams, audio

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P4 core; P9 (H.265, real recorders) (● core gate of this phase)
- **Capability status:** PLANNED(P4); HARDWARE-DEPENDENT(P9)
- **Gap:** H.264 gate only; no GOP thresholds, B-frame or encryption detection, probe producer or audio rule
- **Solution:** H.264 without B-frames; agent 4 s loopback probe writes gop_ms, has_b_frames, fps; GOP <= 2 s ok, 2-4 warn, 4-10 degraded, > 10 unsupported; 409 codec_unsupported; audio stripped; H.265, encrypted reported
- **Where (components, DB, API, UI):** media agent probe, contracts/media NAL parser, player codec.ts; app.streams gop_ms, has_b_frames, codec_policy; viewer-sessions; codec badges
- **Acceptance tests:** MED-05 (T-MEDIA-16, T-MEDIA-17, T-MEDIA-51, T-SCL-33)
- **External dependencies and risk:** Real recorders and HEVC browsers; record_ai_only and GPU transcode later (P9, P11b)
- **Documented in:** [MEDIA_STREAMING_DESIGN.md](../MEDIA_STREAMING_DESIGN.md)

#### MEDIA-B8-14: Latency and packet-loss validation

- **Status in first plan:** MISSING
- **Phase:** P4 core (L1); P9 (L3) (● core gate of this phase)
- **Capability status:** PLANNED(P4); CLOUD-DEPENDENT(P9)
- **Gap:** No measurement method or pass numbers
- **Solution:** Epoch-ms bit-block channel decoded on a player canvas gives glass-to-glass latency; shaper for rate, latency and rtt250; netem loss matrix on a Linux VM at P9; targets stated only for GOP <= 2 s
- **Where (components, DB, API, UI):** simulators, player harness, shaper; tests/e2e_live harness page
- **Acceptance tests:** MED-06, NET-05 (T-MEDIA-18, T-MEDIA-19, T-SCL-34)
- **External dependencies and risk:** Linux VM with netem and a remote site; loopback numbers are not WAN numbers
- **Documented in:** [MEDIA_STREAMING_DESIGN.md](../MEDIA_STREAMING_DESIGN.md)

#### MEDIA-B8-15: Media node model: placement, capacity, drain and failover

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P4 completion (placement); P8 completion (drain); P11b (multi-node)
- **Capability status:** PLANNED(P4); CLOUD-DEPENDENT(P11b)
- **Gap:** Assignment and epoch existed; placement budgets, drain and down rule undefined
- **Solution:** Node FSM registering/active/draining/down/retired; down only if report > 60 s and edge forwards fail; placement checks 5 budgets at 70 % (rehome 90 %); pending(no_capacity); rehome p95 <= 120 s
- **Where (components, DB, API, UI):** media agent, API assignments job; media.media_nodes, app.stream_assignments; GET,PATCH /admin/v1/media-nodes, /admin/v1/capacity; admin /media
- **Acceptance tests:** MED-07 (T-MEDIA-20, T-SCL-57)
- **External dependencies and risk:** Multi-node cloud; failover proven only in P11b
- **Documented in:** [MEDIA_STREAMING_DESIGN.md](../MEDIA_STREAMING_DESIGN.md)

## B9 Recording management

#### MEDIA-B9A-01: Customer recorder keeps local recording; never claim control of its schedule

- **Status in first plan:** MISSING
- **Phase:** P3 core (read-only test); P5 completion (labels); P9 (reported facts) (● core gate of this phase)
- **Capability status:** PLANNED(P3); HARDWARE-DEPENDENT(P9)
- **Gap:** No wording rule or enforcement of read-only recorder access
- **Solution:** Read-only adapters with a verb-allowlist repo test; no billing, suspension or revocation touches the NVR; local recording shown 'Reported by recorder' or 'not reported'; status recorder_managed_not_reported
- **Where (components, DB, API, UI):** edge adapters; app.recorders local_recording(_at) (0023); GET /api/v1/recorders/{id}; RecorderStorageCard, /cameras/[id]
- **Acceptance tests:** REC-02 (T-SAAS-25, T-MEDIA-21, T-EVT-06)
- **External dependencies and risk:** Real NVR for reported facts; customers may assume we control the NVR schedule
- **Documented in:** [RECORDING_ARCHITECTURE.md](../RECORDING_ARCHITECTURE.md)

#### MEDIA-B9A-02: Historical playback from the recorder is separate and validated per model

- **Status in first plan:** MISSING
- **Phase:** P5 completion (labels); P9 (validate); P10 completion (build)
- **Capability status:** UNAVAILABLE; HARDWARE-DEPENDENT(P9); DEFERRED(P10)
- **Gap:** Not in the plan; UI never distinguished recorder recording, cloud recording and recorder playback
- **Solution:** HistoricalPlayback SPI designed (ONVIF Profile G, ISAPI, Dahua); no route or command until per-model L2 evidence; camera page shows three labelled panels, On-recorder tab UNAVAILABLE
- **Where (components, DB, API, UI):** edge recorders/playback (future); catalog.recorder_compatibility historical_*; GET /api/v1/compatibility; /cameras/[id]
- **Acceptance tests:** RCD-01 (T-MEDIA-22, T-SCL-37, T-FE-29)
- **External dependencies and risk:** Real recorders per model; vendor playback APIs vary widely
- **Documented in:** [RECORDING_ARCHITECTURE.md](../RECORDING_ARCHITECTURE.md)

#### MEDIA-B9B-01+B9B-03: Rolling video buffer and event-clip durability

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P7 completion (F17, buffer); P10 core (rebuild from segments) (● core gate of this phase)
- **Capability status:** PLANNED(P7); DEFERRED(P10)
- **Gap:** Every stream buffered 1 h regardless of need or consent; node loss had no state or recovery
- **Solution:** pathDefaults.record=false; agent hot-adds record path only for rec_mode buffer/continuous (F17), re-adds <= 10 s after restart; 60 min buffer; claim_deadline = trigger + buffer - 5 min, else buffer_expired; node_lost
- **Where (components, DB, API, UI):** media agent pathconf.py, MediaMTX, sweeper; app.stream_assignments.rec_mode, video_clips claim_deadline, fail_reason; GET /internal/v1/media/nodes/{id}/sync
- **Acceptance tests:** EVD-01, AC-15, RCD-06 (T-MEDIA-12, T-MEDIA-23, T-MEDIA-25, T-MEDIA-26)
- **External dependencies and risk:** None; clips inside the window are lost on node loss until P10 rebuild
- **Documented in:** [RECORDING_ARCHITECTURE.md](../RECORDING_ARCHITECTURE.md)

#### MEDIA-B9B-02+B9B-04: Event clip: pre/post-event capture, object storage, link to event, camera, site, tenant

- **Status in first plan:** COVERED
- **Phase:** P7 completion
- **Capability status:** PLANNED(P7)
- **Gap:** Upload integrity was self-declared and upload URLs reusable
- **Solution:** Window [max(start-pre, trigger-30 s), trigger+post] <= 60 s, pre 5, post 15; lease-only claim; POST /internal/v1/evidence/slots gives one PUT bound to sha256 checksum; composite FKs and event_evidence link
- **Where (components, DB, API, UI):** media agent clips.py, ObjectStore; app.video_clips, event_evidence; /internal/v1/media/clips/claim, /clips/{id}/complete, /internal/v1/evidence/slots
- **Acceptance tests:** AC-15, EVD-05 (T-MEDIA-24, T-SEC-58)
- **External dependencies and risk:** S3 provider with conditional PUT and checksum for production
- **Documented in:** [RECORDING_ARCHITECTURE.md](../RECORDING_ARCHITECTURE.md)

#### MEDIA-B9C-01+B9C-13: Optional continuous cloud recording per camera, off by default and consent-gated

- **Status in first plan:** DEFERRED
- **Phase:** P6 core (event_evidence consent); P10 core (● core gate of this phase)
- **Capability status:** PLANNED(P6, consent gate); DEFERRED(P10)
- **Gap:** Plan cut it; no consent record, preconditions or enable flow
- **Solution:** recording_configs enabled=false; PUT needs entitlement recording.continuous, site continuous_recording consent (composite FK), forwarding on, acknowledged estimate; withdrawal stops <= 60 s; paid use needs G11a-core
- **Where (components, DB, API, UI):** API, media agent; app.recording_configs, consent_records; GET,PUT /api/v1/cameras/{id}/recording, /api/v1/consents; RecordingConfigForm
- **Acceptance tests:** RCD-02, EVD-04 (T-MEDIA-27, T-MEDIA-28, T-MEDIA-42)
- **External dependencies and risk:** Managed S3, owner pricing and legal texts; withdrawal must stop recording fast
- **Documented in:** [RECORDING_ARCHITECTURE.md](../RECORDING_ARCHITECTURE.md)

#### MEDIA-B9C-02+B9C-07: Recording segment pipeline, recording health and gap reporting

- **Status in first plan:** MISSING
- **Phase:** P10 core (● core gate of this phase)
- **Capability status:** DEFERRED(P10)
- **Gap:** No segmenter, storage pipeline, health status or gap detection
- **Solution:** MediaMTX fMP4 60 s files uploaded by the agent via per-object signed URLs (no store credentials), idempotent on stream+run+seq, 24 h spool; recording status with reasons; gaps by run/seq; recording_days coverage
- **Where (components, DB, API, UI):** media agent recording/*; app.recording_segments, recording_days, camera_channels.recording_status_cached; /internal/v1/media/recordings/{upload-slots,complete}
- **Acceptance tests:** RCD-03 (T-MEDIA-29, T-MEDIA-30, T-MEDIA-35)
- **External dependencies and risk:** S3 for production; an object-store outage relies on the 24 h spool
- **Documented in:** [RECORDING_ARCHITECTURE.md](../RECORDING_ARCHITECTURE.md)

#### MEDIA-B9C-03: Continuous recording schedules

- **Status in first plan:** MISSING
- **Phase:** P10 core (● core gate of this phase)
- **Capability status:** DEFERRED(P10)
- **Gap:** No recording schedule model
- **Solution:** time_schedules (ScheduleV1, one evaluator) in site timezone; backend expands 24 h of UTC windows into agent sync rec.windows; whole-file rounding <= 60 s; DST vectors
- **Where (components, DB, API, UI):** API schedule.py, media agent windows.py; app.time_schedules, recording_configs.schedule_id; PUT /api/v1/cameras/{id}/recording; shared schedule editor
- **Acceptance tests:** RCD-03 (T-MEDIA-31)
- **External dependencies and risk:** None; DST handled by site-timezone tests
- **Documented in:** [RECORDING_ARCHITECTURE.md](../RECORDING_ARCHITECTURE.md)

#### MEDIA-B9C-04+B9C-08: Retention settings with plan and legal caps, and automatic deletion

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P7 completion (evidence); P10 core (recordings) (● core gate of this phase)
- **Capability status:** PLANNED(P7); DEFERRED(P10)
- **Gap:** Snapshot and clip days only; no recording class, caps, safe shortening or segment expiry
- **Solution:** Effective = min(configured, plan cap, country cap); shortening after 24 h with preview; expiry in 1000-key batches by app_eraser with the S3 eraser key over all buckets incl. replicas; lifecycle safety net
- **Where (components, DB, API, UI):** retention service, worker --queue erasure; app.retention_policies, catalog.retention_caps, recording_segments; /api/v1/retention-policies, /admin/v1/retention-caps
- **Acceptance tests:** EVD-02, RCD-04 (T-MEDIA-32, T-MEDIA-36, T-EVT-28)
- **External dependencies and risk:** Counsel on country caps (ship empty); provider version deletion support
- **Documented in:** [RECORDING_ARCHITECTURE.md](../RECORDING_ARCHITECTURE.md)

#### MEDIA-B9C-05+B9C-06: Storage estimation and storage quota with over-quota behaviour

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P10 core (● core gate of this phase)
- **Capability status:** DEFERRED(P10)
- **Gap:** No estimate formula; evidence quota only, no recording quota or over-quota policy
- **Solution:** GB/day = kbps x 0.0108 x hours/24 x 1.01 from measured p50 (else probe, else default), acknowledged; separate recording quota, 80/95 % warn, delete_oldest (>= 24 h kept) or stop_new, 110 % hard stop
- **Where (components, DB, API, UI):** API, worker storage.enforce; media.stream_stats_5m, billing.usage_counters, recording_configs.over_quota_policy; POST /api/v1/recording/estimate; usage bar
- **Acceptance tests:** RCD-04 (T-MEDIA-33, T-MEDIA-34)
- **External dependencies and risk:** None; VBR scenes exceed the estimate, so p95 is shown too
- **Documented in:** [RECORDING_ARCHITECTURE.md](../RECORDING_ARCHITECTURE.md)

#### MEDIA-B9C-09+B9C-10: Playback timeline and historical search by time and event

- **Status in first plan:** MISSING
- **Phase:** P10 core (● core gate of this phase)
- **Capability status:** DEFERRED(P10)
- **Gap:** No timeline, recorded-playback authorisation or search
- **Solution:** Timeline API and VOD playlist with EXT-X-MAP byte ranges; viewer_sessions.mode=playback; each segment rechecks session, scope and window, then 302 to a 60 s URL; window <= 2 h; event search with coverage
- **Where (components, DB, API, UI):** API, hls.js player; app.recording_segments, viewer_sessions; /api/v1/cameras/{id}/recordings/timeline, /playback-sessions, /recordings/search; /recordings
- **Acceptance tests:** RCD-05 (T-MEDIA-37, T-MEDIA-38, T-MEDIA-39, T-FE-29)
- **External dependencies and risk:** S3 CORS; DST and gap rendering errors
- **Documented in:** [RECORDING_ARCHITECTURE.md](../RECORDING_ARCHITECTURE.md)

#### MEDIA-B9C-11: Video export of event clips and recording ranges

- **Status in first plan:** MISSING
- **Phase:** P7 completion (bundles); P10 core (ranges) (● core gate of this phase)
- **Capability status:** PLANNED(P7); DEFERRED(P10)
- **Gap:** Not designed; the first design put bundle building on the media agent
- **Solution:** All export kinds run in the backend worker: streaming zip from ObjectStore, every object re-hashed, ES256 JWS manifest from DB rows; evidence_bundle P7, recording_range P10 with pure-Python fmp4.py; 7 d files
- **Where (components, DB, API, UI):** exports module, worker, ObjectStore; app.export_jobs; POST /api/v1/exports, /exports/{id}/access; ExportDialog, /exports
- **Acceptance tests:** EVD-03, RCD-06 (T-MEDIA-40, T-SEC-20)
- **External dependencies and risk:** None; worker CPU and disk bounded by 2 running exports per tenant
- **Documented in:** [RECORDING_ARCHITECTURE.md](../RECORDING_ARCHITECTURE.md)

#### MEDIA-B9C-12: Recording usage tracking and pricing implications

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P10 core (● core gate of this phase)
- **Capability status:** DEFERRED(P10)
- **Gap:** Recording meter removed; cost model absent
- **Solution:** Meters recording_seconds, storage_bytes.recording, upload and playback bytes, export minutes; cost table with dated sources; meters absent (n/a) before P10; prices only after L4 data
- **Where (components, DB, API, UI):** worker usage jobs; billing.usage_metrics, media.stream_stats_5m; GET /api/v1/usage/metrics, /admin/v1/usage; /usage
- **Acceptance tests:** RCD-04 (T-MEDIA-41)
- **External dependencies and risk:** Owner pricing; provider list prices change
- **Documented in:** [RECORDING_ARCHITECTURE.md](../RECORDING_ARCHITECTURE.md)

## B10 Camera management

#### OPS-B10-1+B10-2: Stable camera ID, customer name, site, recorder, channel number, group, location

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P5 core (identity); P5 completion (groups, labels) (● core gate of this phase)
- **Capability status:** PLANNED(P5)
- **Gap:** Recorder-side and customer names were one field; no floor label; deleted channels could revive
- **Solution:** UUIDv7 id; channel_key identity, a re-enumerated deleted channel gets a new id; user name editable, recorder name kept; shared groups across sites; location_label and floor_label text with facets
- **Where (components, DB, API, UI):** cameras module; app.camera_channels, camera_groups, camera_group_members; GET /api/v1/cameras/{id}, /cameras/facets, /camera-groups; /cameras/[id], /camera-groups
- **Acceptance tests:** CAM-01, ISO-07 (T-EVT-01, T-EVT-07, T-EVT-08)
- **External dependencies and risk:** None; a recorder serial change on swap creates new cameras
- **Documented in:** [RECORDER_COMPATIBILITY.md](../RECORDER_COMPATIBILITY.md)

#### OPS-B10-3+B10-7: Online/offline status, stream status, last successful frame and last error

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P4 core (derive); P5 core (UI) (● core gate of this phase)
- **Capability status:** PLANNED(P4); PLANNED(P5)
- **Gap:** No separate online dimension, per-value freshness, frame kind or layered last-error record
- **Solution:** Independent online and stream (CameraStatus) dimensions; online only from fresh cloud bytes; any status older than 60 s shows Unknown; last frame from stream_runtime and AI frame age; last error from status_transitions
- **Where (components, DB, API, UI):** domain/status.py, sweeper; camera_channels.status_cached, stream_runtime.last_bytes_at, status_transitions; GET /api/v1/cameras, /cameras/{id}/status-history
- **Acceptance tests:** AC-20, CAM-01, FEX-03 (T-EVT-02, T-EVT-03, T-EVT-04, T-FE-05)
- **External dependencies and risk:** None; cached filters lag up to 10 s; bytes are not frames and are labelled so
- **Documented in:** [RECORDER_COMPATIBILITY.md](../RECORDER_COMPATIBILITY.md)

#### OPS-B10-4: Resolution, codec, FPS, bitrate and main/sub-stream per camera

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P4 core (probe); P5 completion (display)
- **Capability status:** PLANNED(P5); HARDWARE-DEPENDENT(P9)
- **Gap:** No rule for declared vs measured values; MediaMTX reports no fps
- **Solution:** Every value {value,source,as_of,stale}; ranking cloud probe, AI decode, edge probe; fps null when unmeasured; agent loopback probe writes fps and gop_ms; kbps_60s from agent; live_profile shown
- **Where (components, DB, API, UI):** media agent, AI worker, edge canary; app.streams declared_*, stream_runtime; GET /api/v1/cameras/{id}; SourceBadge
- **Acceptance tests:** CAM-01 (T-EVT-04, T-SCL-38)
- **External dependencies and risk:** Real recorder for declared values; VUI fps is often wrong on real devices
- **Documented in:** [RECORDER_COMPATIBILITY.md](../RECORDER_COMPATIBILITY.md)

#### OPS-B10-5+AI-B10/11.S: Honest AI status per camera

- **Status in first plan:** MISSING
- **Phase:** P6 core (● core gate of this phase)
- **Capability status:** PLANNED(P6)
- **Gap:** Only idle/starting/running/no_stream/error; no rule order or freshness
- **Solution:** Ordered derivation not_enabled, blocked(reason), scheduled_off, waiting_stream, waiting_capacity, starting, running, degraded, error, unknown(stale_report); fresh = worker last_seen <= 45 s and frame_age <= 15 s
- **Where (components, DB, API, UI):** domain/status.py, AI leases; app.ai_camera_runtime, camera_channels.ai_status_cached; GET /api/v1/ai/status, /cameras/{id}/ai; AiStatusChip
- **Acceptance tests:** AC-20, AIM-10 (T-EVT-05, T-AI-29, T-AI-31)
- **External dependencies and risk:** None; worker silence must show unknown, not error
- **Documented in:** [RECORDER_COMPATIBILITY.md](../RECORDER_COMPATIBILITY.md)

#### OPS-B10-6: Recording status per camera

- **Status in first plan:** MISSING
- **Phase:** P5 completion (static); P10 core (continuous) (● core gate of this phase)
- **Capability status:** PLANNED(P5); DEFERRED(P10)
- **Gap:** No status model separating recorder, event-clip and continuous recording
- **Solution:** recording{local=recorder_managed_not_reported, event_clips on|off, cloud_continuous}; continuous shows not enabled until P10, then the recording status vocabulary with reasons
- **Where (components, DB, API, UI):** status service; camera_channels.recording_status_cached (0024); GET /api/v1/cameras/{id}; RecordingStatusCard
- **Acceptance tests:** REC-02 (T-EVT-06)
- **External dependencies and risk:** None; 'not enabled' could be read as NVR not recording, so text is explicit
- **Documented in:** [RECORDER_COMPATIBILITY.md](../RECORDER_COMPATIBILITY.md)

#### OPS-B10-8: Rename, forwarding and AI on/off, stream profile, reconnect, remove

- **Status in first plan:** COVERED
- **Phase:** P4 core (PATCH, reconnect); P5 core (DELETE) (● core gate of this phase)
- **Capability status:** PLANNED(P4); PLANNED(P5)
- **Gap:** Remove side effects on scope rows, AI, rule targets and open video unlisted; removed cameras could revive
- **Solution:** One PATCH edit path (forwarding or AI off kicks via MediaRevocation, media_ack); DELETE in one transaction clears scope rows, group members, rule targets, pauses AI (geometry invalid); never revived
- **Where (components, DB, API, UI):** cameras, ai, media services; app.camera_channels, membership_cameras; PATCH,DELETE /api/v1/cameras/{id}, POST /cameras/{id}/{stream-test|reconnect}
- **Acceptance tests:** CAM-03, ISO-09 (T-EVT-09, T-EVT-01, T-SEC-07)
- **External dependencies and risk:** None; evidence of a removed camera stays until retention
- **Documented in:** [RECORDER_COMPATIBILITY.md](../RECORDER_COMPATIBILITY.md)

#### OPS-B10-9+B10-10: Camera search, filters and bulk operations

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P5 completion
- **Capability status:** PLANNED(P5)
- **Gap:** List named without filter contract, cursor rules or RLS-safe indexes; no bulk actions
- **Solution:** URL filter contract, keyset cursor, tenant/site btrees, bounded LIKE with leakproof predicates (no pg_trgm under RLS); POST /cameras/bulk <= 200 ids, per-item savepoint result, staggered reconnects, typed confirm
- **Where (components, DB, API, UI):** cameras repo and service; camera_channels search_text, name_norm; GET /api/v1/cameras, /cameras/facets, POST /cameras/bulk; CameraFilterBar, BulkActionBar
- **Acceptance tests:** CAM-02 (T-EVT-10, T-EVT-11, T-EVT-12, T-FE-13)
- **External dependencies and risk:** None; tenants above 10k cameras need a search service later
- **Documented in:** [RECORDER_COMPATIBILITY.md](../RECORDER_COMPATIBILITY.md)

#### OPS-B10-11: Camera schedules for forwarding and AI

- **Status in first plan:** MISSING
- **Phase:** P5 completion (forwarding); P6 completion (AI)
- **Capability status:** PLANNED(P5)
- **Gap:** Schedules existed only inside AI configuration; no shared object or scope rule
- **Solution:** app.time_schedules with ScheduleV1 evaluator (TS port); 10 s tick; cloud enforces stop by assignment, epoch and kick even if control is down; override <= 24 h; writes need all references in scope (403 schedule_out_of_scope)
- **Where (components, DB, API, UI):** schedule.py, DesiredStateBuilder, media agent; app.time_schedules, camera_channels forwarding/ai_schedule_id; /api/v1/schedules, PUT /cameras/{id}/schedules
- **Acceptance tests:** CAM-04 (T-EVT-13, T-EVT-14, T-FE-21, T-SEC-06)
- **External dependencies and risk:** None; wrong site timezone mitigated by showing the next change in site time
- **Documented in:** [RECORDER_COMPATIBILITY.md](../RECORDER_COMPATIBILITY.md)

#### OPS-B10-12: Camera-specific AI settings

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P6 completion
- **Capability status:** PLANNED(P6)
- **Gap:** One config per camera and module; no tenant or site defaults, inheritance or reset
- **Solution:** Four-level effective value: module default, tenant, site (ai_module_defaults), camera (NULL = inherit), then rule params; API returns value and source per field and can delete an override
- **Where (components, DB, API, UI):** ai module, worker lease config; app.ai_module_defaults, ai_configurations; /api/v1/ai/module-defaults/{key}, /cameras/{id}/ai-effective/{key}; /cameras/[id]/ai
- **Acceptance tests:** AIM-07 (T-EVT-15)
- **External dependencies and risk:** None; a default change affects many cameras, so the preview shows the count
- **Documented in:** [RECORDER_COMPATIBILITY.md](../RECORDER_COMPATIBILITY.md)

#### OPS-B10-13: Responsive camera grid and detailed single-camera view

- **Status in first plan:** COVERED
- **Phase:** P4 core (single view); P4 completion (grid); P5 core (camera pages) (● core gate of this phase)
- **Capability status:** SIMULATED-ONLY(P4); PLANNED(P5)
- **Gap:** Detail lacked a fact sheet with sources; live grid had no device-adaptive limits
- **Solution:** Single-camera live view with stats, overlay, snapshot and events rail; LiveGrid 1/4/9/16 capped by deviceMemory with auto-reduce on dropped frames; /cameras card grid and tabbed detail
- **Where (components, DB, API, UI):** apps/web, packages/player; GET /api/v1/cameras/{id}, viewer-sessions; /live, /live/[id], /cameras, /cameras/[id]
- **Acceptance tests:** CAM-05, MED-03 (T-EVT-16, T-FE-16, T-FE-14, T-FE-15)
- **External dependencies and risk:** None; low client RAM caps the grid (gate uses 4 tiles)
- **Documented in:** [RECORDER_COMPATIBILITY.md](../RECORDER_COMPATIBILITY.md)

## B11 AI module registry

#### AI-B11.1+B11.11: AI module registry of 12 modules; unreleased ones Planned/Unavailable, no fake controls

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P6 core (● core gate of this phase)
- **Capability status:** PLANNED(P6)
- **Gap:** Ten other keys, three status vocabularies, no versions; DB could mark a module available without evidence
- **Solution:** 12 canonical keys seeded; availability planned|unavailable|available; available needs a released version with accuracy and latency rows and evaluator (CHECK); cards without controls; 409 module_not_available on every write
- **Where (components, DB, API, UI):** catalog, backend modules/ai, worker registry; catalog.ai_modules, ai_module_versions; GET /api/v1/ai/modules, /admin/v1/ai-modules; /ai ModuleCatalog
- **Acceptance tests:** AIM-01 (T-AI-01, T-AI-02, T-AI-03, T-AI-06, T-FE-18)
- **External dependencies and risk:** None; users expect 12 modules, card text states why each is unavailable
- **Documented in:** [AI_MODULE_REGISTRY.md](../AI_MODULE_REGISTRY.md)

#### AI-B11.2: Model and model version per module

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P6 core (● core gate of this phase)
- **Capability status:** PLANNED(P6)
- **Gap:** models.lock.json only; no DB record, so events could not reference a model version
- **Solution:** ai_models and ai_model_versions with sha256, format, input; YOLOX-Tiny 416 pinned f32; approve blocked while hash_origin=mirror; worker pulls manifest and artifact by sha256; events store model_version_id
- **Where (components, DB, API, UI):** catalog, ObjectStore, worker model_store; catalog.ai_models, ai_model_versions; /internal/v1/ai/models/manifest, /artifact; admin model versions
- **Acceptance tests:** AIM-02 (T-AI-04, T-AI-34)
- **External dependencies and risk:** First-party download to re-hash; upstream publishes no hash
- **Documented in:** [AI_MODULE_REGISTRY.md](../AI_MODULE_REGISTRY.md)

#### AI-B11.3: Licensing per module incl. code, weights and dataset lineage

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P6 completion
- **Capability status:** PLANNED(P6)
- **Gap:** Licences researched but not stored or gated in the product
- **Solution:** code_license, weights_license, dataset_lineage[], commercial_review on ai_models; approve blocked unless complete; CI dependency blocklist and SBOM gate
- **Where (components, DB, API, UI):** catalog, admin, CI; catalog.ai_models; POST /admin/v1/ai-model-versions/{id}/approve; admin lineage panel
- **Acceptance tests:** AIM-03 (T-AI-05)
- **External dependencies and risk:** Counsel opinion on COCO-trained weights; unsettled law stays a residual risk
- **Documented in:** [AI_MODULE_REGISTRY.md](../AI_MODULE_REGISTRY.md)

#### AI-B11.4+B11.6: Input, resolution, FPS, CPU/GPU and tracking requirements per module

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P6 core (requirements); P6 completion (tracking) (● core gate of this phase)
- **Capability status:** PLANNED(P6)
- **Gap:** Only general detector notes; modules did not declare their tracking needs
- **Solution:** requirements jsonb on module version: min_fps, rec_fps, input, min_person_h, compute, tracking none|short|long_continuity; enforced at layout save and lease admission; long_continuity refused on tracker v1
- **Where (components, DB, API, UI):** catalog, backend ai validation, worker admission; catalog.ai_module_versions.requirements; GET /api/v1/ai/modules/{key}; ModuleRequirements
- **Acceptance tests:** AIM-01 (T-AI-01, T-AI-09, T-AI-29)
- **External dependencies and risk:** None; values are starting points until benchmarked
- **Documented in:** [AI_MODULE_REGISTRY.md](../AI_MODULE_REGISTRY.md)

#### AI-B11.5: Configuration, confidence threshold and event rules per module

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P6 core (● core gate of this phase)
- **Capability status:** PLANNED(P6)
- **Gap:** Only RestrictedZoneConfigV1; a raw threshold is not portable across models
- **Solution:** Versioned JSON Schema per rule type; presets high/balanced/strict mapped by operating_points per model version, 'uncalibrated' until evaluated; numeric override flagged on model change; editor offers only ui_capabilities
- **Where (components, DB, API, UI):** contracts, backend ai, web RulePanel; ai_module_versions.config_schema, operating_points; GET /api/v1/ai/modules/{key}, PUT /cameras/{id}/ai-layout
- **Acceptance tests:** AIM-04 (T-AI-09)
- **External dependencies and risk:** None; presets stay labelled uncalibrated until evaluation
- **Documented in:** [AI_MODULE_REGISTRY.md](../AI_MODULE_REGISTRY.md)

#### AI-B11.7: Performance benchmarks per module

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P6 core (WP 6.5b); P9 (L4-B GPU) (● core gate of this phase)
- **Capability status:** PLANNED(P6); CLOUD-DEPENDENT(P9)
- **Gap:** One benchmark script; no stored result, sustained or multi-stream run
- **Solution:** Benchmark protocol; ai_evaluations kind latency produced in WP 6.5b; release requires it; cells show 'not measured yet' until a row exists; f32 34.2 ms pinned in the capacity model; GPU rows at L4-B
- **Where (components, DB, API, UI):** ai-engine bench, catalog; catalog.ai_evaluations; GET,POST /admin/v1/ai-evaluations; admin evaluation table; docs/capacity/model.json
- **Acceptance tests:** CAP-01, CAP-04 (T-AI-36, T-AI-03, T-SCL-71)
- **External dependencies and risk:** Rented GPU host for L4-B; laptop throttling, so a sustained run is included
- **Documented in:** [AI_MODULE_REGISTRY.md](../AI_MODULE_REGISTRY.md)

#### AI-B11.8: Supported camera profiles per module

- **Status in first plan:** MISSING
- **Phase:** P6 completion
- **Capability status:** PLANNED(P6); HARDWARE-DEPENDENT(P9)
- **Gap:** Heuristics existed in research only
- **Solution:** Profiles V1/V2 in supported_profiles; worker accumulates person-height median, source fps and frame age; suitability ok/warn/unsupported with reasons shown in the zone editor
- **Where (components, DB, API, UI):** worker stats, backend ai; ai_module_versions.supported_profiles, ai_camera_runtime.stats; GET /api/v1/cameras/{id}/ai; SuitabilityBadge
- **Acceptance tests:** AIM-04 (T-AI-13)
- **External dependencies and risk:** Real cameras for L2; thresholds heuristic until field data
- **Documented in:** [AI_MODULE_REGISTRY.md](../AI_MODULE_REGISTRY.md)

#### AI-B11.9+B13.12: False-positive handling per module and feedback from event status

- **Status in first plan:** MISSING
- **Phase:** P6 completion (fp_policy); P7 completion (reason codes); P10 (quality view)
- **Capability status:** PLANNED(P7); DEFERRED(P10)
- **Gap:** No per-module policy or reason codes; false_positive status had no use
- **Solution:** fp_policy per module version; false_positive needs reason_code on event_actions (422 reason_required); counts drive suggestions never auto-applied; ai_quality_daily and GET /ai/quality DEFERRED(P10)
- **Where (components, DB, API, UI):** backend events and ai; ai_module_versions.fp_policy, app.event_actions.reason_code; POST /api/v1/events/{id}/false-positive; FalsePositiveDialog
- **Acceptance tests:** EVN-01 (T-AI-39)
- **External dependencies and risk:** None; low counts give weak hints, so a minimum n applies
- **Documented in:** [AI_MODULE_REGISTRY.md](../AI_MODULE_REGISTRY.md)

#### AI-B11.10: Module enablement per platform, plan and tenant

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P6 core (● core gate of this phase)
- **Capability status:** PLANNED(P6)
- **Gap:** Entitlement key existed; no tenant activation or acceptable-use attestation
- **Solution:** Order: platform availability, plan entitlement ai.module.<key>, tenant activation (ai.manage, scope all, ai_use consent row), camera; downgrade pauses, never deletes; deactivation calls MediaRevocation
- **Where (components, DB, API, UI):** backend ai, billing entitlements; app.tenant_ai_modules, consent_records; POST /api/v1/ai/modules/{key}/{activate|deactivate}; ActivateModuleDialog
- **Acceptance tests:** AIM-03 (T-AI-06, T-AI-07)
- **External dependencies and risk:** None; attestation is evidence, not enforcement of lawful use
- **Documented in:** [AI_MODULE_REGISTRY.md](../AI_MODULE_REGISTRY.md)

#### AI-B11.M1+B11.M6: Initial tested modules: Person Detection and Restricted Zone Intrusion

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P6 core (● core gate of this phase)
- **Capability status:** SIMULATED-ONLY(P6); HARDWARE-DEPENDENT(P9)
- **Gap:** Detector existed but not as modules with own rule, version or release evidence
- **Solution:** person_detection 1.0.0 (presence, zone optional) and restricted_zone_intrusion 1.0.0 share inference; released in WP 6.5b via aiv ai release with labelled accuracy and latency rows (INDICATIVE when N < 20)
- **Where (components, DB, API, UI):** worker rules, contracts, aimodules service; catalog.ai_module_versions, ai_evaluations, app.ai_rules; PUT /api/v1/cameras/{id}/ai-layout
- **Acceptance tests:** AC-12, AIM-09a (T-AI-25, T-AI-26, T-AI-27, T-AI-37)
- **External dependencies and risk:** Approved CC clips only; COCO recall is weak on small or occluded people
- **Documented in:** [AI_MODULE_REGISTRY.md](../AI_MODULE_REGISTRY.md)

#### AI-B11.M12: Line Crossing module

- **Status in first plan:** MISSING
- **Phase:** P6 completion
- **Capability status:** SIMULATED-ONLY(P6)
- **Gap:** Planned-only and 409 in the plan; no line geometry or release gate
- **Solution:** Line zone kind with direction on ai_rules; side-of-line algorithm with shared vectors; line_crossing 1.0.0 released only after its own L1 gate (>= 8 ground-truth crossings), else it stays planned
- **Where (components, DB, API, UI):** worker rules, zone-editor, contracts; app.ai_zones kind=line, ai_rules; PUT /api/v1/cameras/{id}/ai-layout; LineTool
- **Acceptance tests:** AIM-09b, AIM-08 (T-AI-23, T-AI-21, T-AI-14)
- **External dependencies and risk:** Owner approval of an extra clip; missed crossings at 3 FPS, 5 FPS recommended
- **Documented in:** [AI_MODULE_REGISTRY.md](../AI_MODULE_REGISTRY.md)

#### AI-B11.M2,3,7,8,9,11: Helmet, vest, vehicle, PPE, crowd and loitering modules

- **Status in first plan:** DEFERRED
- **Phase:** P10 completion
- **Capability status:** DEFERRED(P10)
- **Gap:** No licence-clean PPE weights, labelled evaluation, long-continuity tracker or count ground truth
- **Solution:** Registry rows planned with candidates, datasets and rules recorded; evaluator interfaces ready; vehicle first (same weights), PPE after fine-tune on CC0/CC BY plus consented data; release only through the evidence gate
- **Where (components, DB, API, UI):** registry, worker rules, future training CI; catalog.ai_modules (planned); Planned cards on /ai
- **Acceptance tests:** AIM-01 (T-AI-02, T-AI-05)
- **External dependencies and risk:** GPU training, labelled clips and consented site images; dataset provenance
- **Documented in:** [AI_MODULE_REGISTRY.md](../AI_MODULE_REGISTRY.md)

#### AI-B11.M4,5,10: Fire, smoke and fall detection modules

- **Status in first plan:** DEFERRED
- **Phase:** P10 completion (review only)
- **Capability status:** UNAVAILABLE
- **Gap:** Life-safety implication; no validated model
- **Solution:** Marked unavailable with reason; candidates recorded (fall: YOLOX-Pose tiny); assistive-only after independent validation and legal review; no controls or detections
- **Where (components, DB, API, UI):** registry; catalog.ai_modules (unavailable); Unavailable cards on /ai
- **Acceptance tests:** AIM-01 (T-AI-02)
- **External dependencies and risk:** Independent validation and legal review; liability if marketed as an alarm system
- **Documented in:** [AI_MODULE_REGISTRY.md](../AI_MODULE_REGISTRY.md)

## B12 Zone and rule editor

#### AI-B12.1+B12.3: Zone editor: polygon draw, edit, delete, multiple zones, rename, colour, camera-specific

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P6 core (● core gate of this phase)
- **Capability status:** PLANNED(P6)
- **Gap:** Polygon tool only; zones hung under one config per module; no colour tokens, zone list, undo or conflict handling
- **Solution:** Zones belong to the camera, rules reference zones; SVG editor with vertex table, keyboard, undo 100, color_token zone-1..8 with dash patterns; 10 zones, 20 rules, 3-32 points; If-Match merge dialog
- **Where (components, DB, API, UI):** packages/zone-editor, backend ai; app.ai_zones, ai_rules; GET /api/v1/cameras/{id}/ai, PUT /cameras/{id}/ai-layout; /cameras/[id]/ai
- **Acceptance tests:** AIM-04 (T-AI-09, T-AI-10, T-AI-13, T-FE-19)
- **External dependencies and risk:** None; colour never carries meaning alone (label and dash required)
- **Documented in:** [ZONE_EDITOR_DESIGN.md](../ZONE_EDITOR_DESIGN.md)

#### AI-B12.2: Editor drawn over camera video

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P6 core (● core gate of this phase)
- **Capability status:** SIMULATED-ONLY(P6)
- **Gap:** Snapshot backdrop only; no live video or sample-aspect handling
- **Solution:** VideoBackdrop live or still; container aspect = DAR, SVG viewBox 1000 x 1000/DAR; reference frame (snapshot purpose zone_reference) stored on every save
- **Where (components, DB, API, UI):** zone-editor, player, snapshots; app.snapshots, ai_configurations.scene_ref; POST /api/v1/cameras/{id}/snapshots; VideoBackdrop
- **Acceptance tests:** AIM-05 (T-AI-12)
- **External dependencies and risk:** None; overlay alignment checked by a test-pattern pixel test
- **Documented in:** [ZONE_EDITOR_DESIGN.md](../ZONE_EDITOR_DESIGN.md)

#### AI-B12.4+FE-B12-2: Entry, exit and line-crossing rules with line tool and direction

- **Status in first plan:** MISSING
- **Phase:** P6 completion
- **Capability status:** SIMULATED-ONLY(P6)
- **Gap:** No entry/exit semantics, line geometry, direction rule or UI
- **Solution:** Rule types zone_entry/zone_exit on the zone FSM (observed outside first); two-point line, side s=(x2-x1)(qy-y1)-(y2-y1)(qx-x1), direction a_to_b|b_to_a|both, arrow and flip key; offered only if ui_capabilities lists it
- **Where (components, DB, API, UI):** worker rules, contracts, zone-editor LineTool; app.ai_rules type, params.direction; PUT /api/v1/cameras/{id}/ai-layout; RulePanel
- **Acceptance tests:** AIM-08, AIM-09b (T-AI-22, T-AI-24, T-FE-20)
- **External dependencies and risk:** Extra approved clips; doors inside a polygon need the documented option
- **Documented in:** [ZONE_EDITOR_DESIGN.md](../ZONE_EDITOR_DESIGN.md)

#### AI-B12.5: Restricted-zone rule with schedule, cooldown, minimum duration, multi-frame confirmation

- **Status in first plan:** COVERED
- **Phase:** P6 core (rule params); P6 completion (schedules) (● core gate of this phase)
- **Capability status:** PLANNED(P6)
- **Gap:** Per-rule scope and schedule editor detail missing
- **Solution:** ai_rules carry severity, schedule_id, min_duration, confirm_n/m, cooldown; RuleForm from JSON Schema ranges; WeekScheduleEditor 7x48 cells with site-timezone label and next-change preview
- **Where (components, DB, API, UI):** worker, contracts, web; app.ai_rules, time_schedules; PUT /api/v1/cameras/{id}/ai-layout; RuleForm, WeekScheduleEditor
- **Acceptance tests:** AIM-04, AIM-08 (T-AI-09, T-AI-25, T-FE-21)
- **External dependencies and risk:** None; DST confusion mitigated by next-change preview
- **Documented in:** [ZONE_EDITOR_DESIGN.md](../ZONE_EDITOR_DESIGN.md)

#### AI-B12.6: Normalised coordinates that survive resolution change

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P6 core (● core gate of this phase)
- **Capability status:** SIMULATED-ONLY(P6)
- **Gap:** 0..1 polygon only; distances anisotropic; aspect, SAR and stream change unhandled
- **Solution:** Points 0..1 of the coded frame, 5 decimals; distances in (x*DAR, y); stream_signature compare: identical ok, <= 2 % DAR rescaled, > 2 % review banner, rotation or channel change invalid; geometry-confirm
- **Where (components, DB, API, UI):** contracts geometry, worker, backend; ai_configurations.scene_ref, geometry_state; POST /api/v1/cameras/{id}/ai/geometry-confirm; GeometryBanner
- **Acceptance tests:** AIM-05, AIM-06 (T-AI-11, T-AI-15, T-AI-16, T-FE-22)
- **External dependencies and risk:** Real sub-streams for L2; crop vs squeeze unknowable without a user check
- **Documented in:** [ZONE_EDITOR_DESIGN.md](../ZONE_EDITOR_DESIGN.md)

#### AI-B12.7+B12.9: Documented frontend-to-backend-to-worker zone path with validation

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P6 core (● core gate of this phase)
- **Capability status:** PLANNED(P6)
- **Gap:** Renew carried config; no atomic save, revision, apply acknowledgement or full error list
- **Solution:** PUT ai-layout with If-Match writes config_version and revision atomically; renew delta to the worker; applied_config_version shown pending/applied (<= 12 s); RFC 9457 422 codes; shared TS/Python vectors
- **Where (components, DB, API, UI):** web, backend, internal API, worker; ai_config_revisions, ai_camera_runtime.applied_config_version; PUT /api/v1/cameras/{id}/ai-layout, /internal/v1/ai/leases/renew
- **Acceptance tests:** AIM-07, AIM-04 (T-AI-17, T-AI-18, T-AI-09, T-AI-11)
- **External dependencies and risk:** None; apply delay up to 12 s is shown to the user
- **Documented in:** [ZONE_EDITOR_DESIGN.md](../ZONE_EDITOR_DESIGN.md)

#### AI-B12.8: Zone versioning so past events stay explainable

- **Status in first plan:** MISSING
- **Phase:** P6 core (revisions, event view); P6 completion (list, restore) (● core gate of this phase)
- **Capability status:** PLANNED(P6)
- **Gap:** Editing a zone changed the meaning of old events
- **Solution:** Immutable ai_config_revisions; event keeps config_version and its detail draws that revision; old-config events accepted until superseded_at + 30 s; restore creates a new version
- **Where (components, DB, API, UI):** backend ai and events, web; app.ai_config_revisions, events.config_version; GET /api/v1/cameras/{id}/ai/revisions[/{version}], POST .../restore
- **Acceptance tests:** AIM-07 (T-AI-19, T-AI-20)
- **External dependencies and risk:** None; revisions are purged after event retention
- **Documented in:** [ZONE_EDITOR_DESIGN.md](../ZONE_EDITOR_DESIGN.md)

## B13 AI processing pipeline

#### AI-B13.1+B13.13: AI pipeline from ingest to notification, with real inference in final acceptance

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P6 core (● core gate of this phase)
- **Capability status:** SIMULATED-ONLY(P6); HARDWARE-DEPENDENT(P9)
- **Gap:** Stages designed; no guard against a fake detector in final acceptance
- **Solution:** Full RTSP > edge > cloud > worker path; provenance (model sha, counters) on every event; fake detector only in tests/support; empty-scene control 0 events, zeroed-weights worker refuses; result.json inference=real
- **Where (components, DB, API, UI):** ai-engine, backend, media agent; events.model_version_id, details.provenance; POST /internal/v1/ai/events; EventDetail provenance panel
- **Acceptance tests:** AC-12 (T-SCL-12, T-AI-25, T-AI-26, T-MEDIA-03)
- **External dependencies and risk:** None; the source stays a licensed clip, so status caps at PASS-SIMULATED
- **Documented in:** [AI_PROCESSING_DESIGN.md](../AI_PROCESSING_DESIGN.md)

#### AI-B13.2+B13.3: Processing FPS, frame sampling, queues, back-pressure and frame dropping

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P6 core (● core gate of this phase)
- **Capability status:** PLANNED(P6)
- **Gap:** Fixed default 3 fps; no stale-age drop or load-shed policy
- **Solution:** Camera fps = max of active configs (1-10), module min, capacity clamp; capture-time token sampler; mailbox drops frames older than 2 s; shed lowers to module min, then releases the newest lease (waiting_capacity)
- **Where (components, DB, API, UI):** worker sampler, mailbox; ai_configurations.sampling_fps, ai_camera_runtime fps_actual, state; POST /internal/v1/ai/runtime; AiStatusChip
- **Acceptance tests:** AIM-10 (T-AI-28, T-AI-29, T-AI-30)
- **External dependencies and risk:** None; asymmetric recover rate avoids oscillation
- **Documented in:** [AI_PROCESSING_DESIGN.md](../AI_PROCESSING_DESIGN.md)

#### AI-B13.4: Worker concurrency and horizontal scaling

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P6 core; P11b (worker-level lease) (● core gate of this phase)
- **Capability status:** PLANNED(P6); CLOUD-DEPENDENT(P11b)
- **Gap:** Single-worker design; no worker inventory, fairness or drain
- **Solution:** platform.ai_workers with capacity, devices, models_ready, state; fair sticky claim joined on tenant home_region = worker region, same az first, other az after 30 s; per-camera leases with batch renew; worker lease above 200/s
- **Where (components, DB, API, UI):** worker, internal API, admin; platform.ai_workers, app.ai_camera_leases; POST /internal/v1/ai/workers/register, /leases/claim; /admin/v1/ai-workers
- **Acceptance tests:** AIM-11, ISO-17, CAP-04 (T-AI-30, T-AI-31, T-AI-44)
- **External dependencies and risk:** Multi-node hosts for L4; multi-worker scale not claimed until P11b
- **Documented in:** [AI_PROCESSING_DESIGN.md](../AI_PROCESSING_DESIGN.md)

#### AI-B13.5: Model loading and warm-up

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P6 core (● core gate of this phase)
- **Capability status:** PLANNED(P6)
- **Gap:** Hash check only; no compile, warm-up or golden check
- **Solution:** sha256 check on every start, compile, 20 warm-ups, golden detection assert; failure gives no leases, state model_invalid and a metric
- **Where (components, DB, API, UI):** worker model_store; platform.ai_workers models_ready, state; GET /internal/v1/ai/models/manifest; admin worker detail
- **Acceptance tests:** AIM-02 (T-AI-04, T-AI-34)
- **External dependencies and risk:** None; cold-start time is measured
- **Documented in:** [AI_PROCESSING_DESIGN.md](../AI_PROCESSING_DESIGN.md)

#### AI-B13.6: GPU/CPU selection and batching

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P6 completion; P9 (L4-B); P10 (variants)
- **Capability status:** PLANNED(P6); CLOUD-DEPENDENT(P9)
- **Gap:** Config flag only; precision defaults differ per host
- **Solution:** Measured auto-select between OpenVINO and ORT, precision pinned f32; bf16/int8 only as separately evaluated variants (P10); GPU batch 4-8 with 15 ms wait; no CPU-before-GPU order or GPU purchase before L4-B
- **Where (components, DB, API, UI):** worker detect/factory; catalog.ai_evaluations runtime; admin worker detail; docs/capacity/model.json
- **Acceptance tests:** AIM-02, CAP-04 (T-AI-35, T-AI-34, T-AI-44)
- **External dependencies and risk:** Rented GPU host; bf16 on AMX hosts changes scores
- **Documented in:** [AI_PROCESSING_DESIGN.md](../AI_PROCESSING_DESIGN.md)

#### AI-B13.7: Event deduplication and cooldown

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P6 core (● core gate of this phase)
- **Capability status:** PLANNED(P6)
- **Gap:** Cooldown kept in memory and lost on worker takeover
- **Solution:** Claim returns resume[] restoring cooldown and adopting the open event; source_key unique, same rule +-5 s merge, engine merge gap, cooldown; storm guard 60/h per camera and rule
- **Where (components, DB, API, UI):** worker, jobs ai_claim; app.events source_key, rule_id; POST /internal/v1/ai/leases/claim
- **Acceptance tests:** AIM-11 (T-AI-31)
- **External dependencies and risk:** None material
- **Documented in:** [AI_PROCESSING_DESIGN.md](../AI_PROCESSING_DESIGN.md)

#### AI-B13.8: Worker failure handling and fencing

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P6 core (● core gate of this phase)
- **Capability status:** PLANNED(P6)
- **Gap:** Open events never closed when a worker died; an internal API outage stopped all AI within 30 s
- **Solution:** Lease TTL 30 s, renew 10 s; fence on events (advanced fence: triggered_at <= lx + 5 s); offline grace 15 min on 5xx; 45 s exclusive renewal after recovery; adopt 85 s; orphans close at 90 s as worker_lost
- **Where (components, DB, API, UI):** worker, jobs ai.close_orphans; events.end_reason, lease_fence; PATCH /internal/v1/ai/events/{id}, /internal/v1/ai/leases/renew; EventDetail
- **Acceptance tests:** AIM-11 (T-AI-31, T-AI-32, T-AI-33, T-AI-45)
- **External dependencies and risk:** None; a crash leaves a detection gap of up to 35 s, documented
- **Documented in:** [AI_PROCESSING_DESIGN.md](../AI_PROCESSING_DESIGN.md)

#### AI-B13.9: Model update strategy

- **Status in first plan:** MISSING
- **Phase:** P6 completion (rollback); P10 (shadow, canary)
- **Capability status:** PLANNED(P6); DEFERRED(P10)
- **Gap:** No rollout or rollback model
- **Solution:** platform.ai_rollouts resolved in ai_claim; P6 has one seeded full row plus rollback-to-previous (workers pick it up on next renew); shadow and canary with gates and auto-rollback DEFERRED(P10) until >= 20 real cameras
- **Where (components, DB, API, UI):** platform, internal API, worker; platform.ai_rollouts; GET /admin/v1/ai-rollouts, POST /admin/v1/ai-rollouts/{id}/rollback
- **Acceptance tests:** AIM-12 (T-AI-40)
- **External dependencies and risk:** Real cameras for canary evidence; two model sessions need extra RAM
- **Documented in:** [AI_PROCESSING_DESIGN.md](../AI_PROCESSING_DESIGN.md)

#### AI-B13.10: AI processing metrics and per-tenant usage

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P6 completion
- **Capability status:** PLANNED(P6)
- **Gap:** Worker metrics listed; only ai_camera_seconds per tenant
- **Solution:** Prometheus metric set; meters ai_camera_seconds, ai_frames, ai_infer_ms, ai_cpu_ms, ai_gpu_ms with (lease,seq) idempotency; runtime row written only on change or 60 s; GPU meter n/a without source
- **Where (components, DB, API, UI):** worker, usage jobs; billing.usage_metrics, ai_camera_runtime.counters; POST /internal/v1/ai/runtime, GET /admin/v1/usage; /usage
- **Acceptance tests:** BIL-06 (T-AI-42, T-SAAS-28)
- **External dependencies and risk:** None; shared batch time is attributed proportionally
- **Documented in:** [AI_PROCESSING_DESIGN.md](../AI_PROCESSING_DESIGN.md)

#### AI-B13.11+B13.F: Accuracy evaluation on labelled clips and on real cameras

- **Status in first plan:** MISSING
- **Phase:** P6 core (WP 6.5b); P9 (field) (● core gate of this phase)
- **Capability status:** SIMULATED-ONLY(P6); HARDWARE-DEPENDENT(P9)
- **Gap:** Golden regression only; no labels, precision/recall, false-alarm rate or field protocol
- **Solution:** WP 6.5b: blind labels by agent B (hash committed before inference), dev/sealed split, event and box P/R with Wilson CI, FA/h, INDICATIVE if N < 20; field run >= 24 camera-hours, >= 3 scenes, consent (L2)
- **Where (components, DB, API, UI):** ai-engine eval, docs/evidence/eval; catalog.ai_evaluations kind accuracy, validation_level; POST /admin/v1/ai-evaluations
- **Acceptance tests:** AIM-09a, AIM-13 (T-AI-37, T-AI-38, T-AI-43)
- **External dependencies and risk:** Extra CC BY clips and consented field footage; small N gives wide intervals
- **Documented in:** [AI_PROCESSING_DESIGN.md](../AI_PROCESSING_DESIGN.md)

#### AI-B11/13.N: Non-biometric AI policy

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P6 completion
- **Capability status:** PLANNED(P6)
- **Gap:** Written posture only; nothing enforced in schema or CI
- **Solution:** Model task CHECK (detect, keypoint), no embedding fields, dependency denylist, track ids unlinkable across cameras, no person search; regulatory_class per module; ai_use attestation with critical-infrastructure flag
- **Where (components, DB, API, UI):** catalog, contracts, CI, web; catalog.ai_models.task, ai_modules.regulatory_class, consent_records kind ai_use; POST /api/v1/ai/modules/{key}/activate
- **Acceptance tests:** AIM-03 (T-AI-41, T-AI-07)
- **External dependencies and risk:** Legal review; customer use can change the legal category
- **Documented in:** [AI_PROCESSING_DESIGN.md](../AI_PROCESSING_DESIGN.md)

## B14 Event management

#### OPS-B14-1+B14-2: Event record: tenant, site, camera, recorder, module, rule, type, severity, time, refs

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P6 core (fields, snapshot); P7 core (list refs); P7 completion (clips) (● core gate of this phase)
- **Capability status:** PLANNED(P6); PLANNED(P7)
- **Gap:** recorder_id, rule_id, module and model version and name snapshots missing; list needed a join for evidence
- **Solution:** events carry ref, site, channel, recorder, edge, rule_id (ai_rules), zone, module_key+version, model_version_id, type, severity, confidence, track ref, lease_fence, config_version; evidence via event_evidence, evidence_status
- **Where (components, DB, API, UI):** events ingest, ai-engine; app.events, event_evidence, snapshots, video_clips; POST /internal/v1/ai/events, GET /api/v1/events/{id}; EventDetail
- **Acceptance tests:** AC-13, AC-14, EVN-01 (T-EVT-17, T-EVT-18, T-SCL-13)
- **External dependencies and risk:** None; evidence expiry must update evidence_status and refs
- **Documented in:** [EVENT_AND_NOTIFICATION_DESIGN.md](../EVENT_AND_NOTIFICATION_DESIGN.md)

#### OPS-B14-3+B14-4: Event status, acknowledgement, resolution information and event history

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P7 completion
- **Capability status:** PLANNED(P7)
- **Gap:** Statuses and ack fields existed; no transition table, concurrency, resolution codes or full history
- **Solution:** State machine with If-Match (412 on race), idempotent repeats, resolution_code, reopen rule, system auto-resolve; append-only event_actions for lifecycle, evidence, escalation and export (no UPDATE/DELETE grant)
- **Where (components, DB, API, UI):** events service; app.events, event_actions; POST /api/v1/events/{id}/{acknowledge|resolve|reopen}, GET /events/{id}/history; AckResolveDialog, ActionTimeline
- **Acceptance tests:** EVN-01 (T-EVT-19, T-EVT-20, T-EVT-21)
- **External dependencies and risk:** None; two operators at once get 412 and the UI refetches
- **Documented in:** [EVENT_AND_NOTIFICATION_DESIGN.md](../EVENT_AND_NOTIFICATION_DESIGN.md)

#### OPS-B14-5: Event search with date, site, camera, module and severity filters

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P7 core (list, filters) (● core gate of this phase)
- **Capability status:** PLANNED(P7)
- **Gap:** Endpoint named; filters, limits, indexes and camera scope not defined
- **Solution:** Keyset paging, default 24 h, max 400 d, capped totals, leakproof predicates, AccessScope filter (no existence oracle); EXPLAIN tests as app_api; URL filters and virtual rows in the list UI
- **Where (components, DB, API, UI):** events repo, AccessScope; app.events indexes; GET /api/v1/events, /events/summary; /events, /events/[id] EventFilterBar
- **Acceptance tests:** EVN-02 (T-EVT-22, T-EVT-23, T-SCL-42, T-FE-23)
- **External dependencies and risk:** None; tenants above 30M rows need partitioning (P11b)
- **Documented in:** [EVENT_AND_NOTIFICATION_DESIGN.md](../EVENT_AND_NOTIFICATION_DESIGN.md)

#### OPS-B14-6: Event export

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P7 completion
- **Capability status:** PLANNED(P7)
- **Gap:** Synchronous CSV stream; no async job, JSON, limits or scope recheck
- **Solution:** export_jobs kind events (csv/jsonl) in the backend worker; 2 running per tenant, 5/h per member, <= 100k rows; signed manifest; scope resolved at run and at download; 72 h expiry; re-auth
- **Where (components, DB, API, UI):** exports module, worker, ObjectStore; app.export_jobs; POST /api/v1/exports {kind:events}, /exports/{id}/access; ExportDialog, /exports
- **Acceptance tests:** ISO-14 (T-EVT-24, T-EVT-25)
- **External dependencies and risk:** None; exports leave the platform, so each is audited
- **Documented in:** [EVENT_AND_NOTIFICATION_DESIGN.md](../EVENT_AND_NOTIFICATION_DESIGN.md)

#### OPS-B14-7: Event deduplication, storm protection and outage correlation

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P7 completion
- **Capability status:** PLANNED(P7)
- **Gap:** source_key and same-rule window existed; no storm guard or outage correlation
- **Solution:** Storm guard 60 events/h per camera and rule with suppressed_count and one event_storm notice; edge or recorder root cause is one parent event, cameras are children without own alerts; debounce 120 s
- **Where (components, DB, API, UI):** events ingest, status sweeper; app.events suppressed_count, parent_event_id; POST /internal/v1/ai/events; child count in event list
- **Acceptance tests:** EVN-03 (T-EVT-26, T-EVT-27)
- **External dependencies and risk:** None; the guard could hide a second incident, so count and notice are shown
- **Documented in:** [EVENT_AND_NOTIFICATION_DESIGN.md](../EVENT_AND_NOTIFICATION_DESIGN.md)

#### OPS-B14-8: Event retention

- **Status in first plan:** COVERED
- **Phase:** P7 completion
- **Capability status:** PLANNED(P7)
- **Gap:** event_days could be shorter than evidence days; no deletion summary
- **Solution:** event_days >= max(snapshot, clip days); evidence deleted first in batches by app_eraser; audit summary per run
- **Where (components, DB, API, UI):** retention job; app.retention_policies, events.expires_at; PUT /api/v1/retention-policies; /settings/retention
- **Acceptance tests:** EVD-02 (T-EVT-28)
- **External dependencies and risk:** Owner retention defaults per country
- **Documented in:** [EVENT_AND_NOTIFICATION_DESIGN.md](../EVENT_AND_NOTIFICATION_DESIGN.md)

## B15 Notifications

#### OPS-B15-1+B15-12: Provider-independent notification adapters; credentials outside source control

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P7 completion
- **Capability status:** PLANNED(P7)
- **Gap:** Protocol named without contract or status; SMTP env names only, no pending state in UI or API
- **Solution:** NotificationProvider SPI with typed SendResult and contract suite; platform.notification_providers holds secret_ref names only (secrets from env or files); config_status, 409 channel_unavailable, no toggle when pending
- **Where (components, DB, API, UI):** infra/notify, settings registry; platform.notification_providers; GET /api/v1/notification-channels, /admin/v1/notification-providers; ChannelAvailabilityCard
- **Acceptance tests:** NOT-01, NOT-02 (T-EVT-29, T-EVT-33)
- **External dependencies and risk:** Provider credentials per channel; provider quirks outside the SPI covered by a caps object
- **Documented in:** [EVENT_AND_NOTIFICATION_DESIGN.md](../EVENT_AND_NOTIFICATION_DESIGN.md)

#### OPS-B15-2+FE-B15-1: In-app notification channel and live alerts

- **Status in first plan:** COVERED
- **Phase:** P7 core (● core gate of this phase)
- **Capability status:** PLANNED(P7)
- **Gap:** No per-member dedupe, delayed flag, camera scope in SSE, badge or deep-link landing
- **Solution:** notifications UNIQUE(tenant,event,member,type) committed with event fan-out; outbox audience and channel_id filter SSE; bell with unread count, coalesced toasts; /n/[id] landing; Delayed after 900 s; alert <= 5 s
- **Where (components, DB, API, UI):** notifications, realtime; app.notifications, jobs.outbox; GET /api/v1/notifications, POST /notifications/read, GET /realtime/stream; TopBar bell, /notifications
- **Acceptance tests:** AC-16, ISO-08 (T-EVT-30, T-EVT-31, T-FE-24)
- **External dependencies and risk:** None; alert storms limited to one toast per 5 s plus a counter
- **Documented in:** [EVENT_AND_NOTIFICATION_DESIGN.md](../EVENT_AND_NOTIFICATION_DESIGN.md)

#### OPS-B15-3: Email notification channel

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P7 completion; P10 completion (API provider)
- **Capability status:** PLANNED(P7); PROVIDER-DEPENDENT(P7)
- **Gap:** File and SMTP sinks only; no bounce model, caps or template rules
- **Solution:** File sink in dev; stdlib smtplib adapter (4 threads, TLS verified) reporting accepted, never delivered; login link and no image by default; API provider adapter with bounce callback in P10
- **Where (components, DB, API, UI):** infra/notify/email_*; app.notification_deliveries, notification_attempts; POST /api/v1/notification-channels/{channel}/test; DeliveryLogTable
- **Acceptance tests:** NOT-01, NOT-06 (T-EVT-32)
- **External dependencies and risk:** SMTP account and sender domain with SPF/DKIM/DMARC; SMTP gives no delivery proof
- **Documented in:** [EVENT_AND_NOTIFICATION_DESIGN.md](../EVENT_AND_NOTIFICATION_DESIGN.md)

#### OPS-B15-4+B15-5: SMS and WhatsApp notification channels

- **Status in first plan:** DEFERRED
- **Phase:** P10 completion
- **Capability status:** PROVIDER-DEPENDENT(P10)
- **Gap:** No contact verification, opt-in, template or signed-callback design
- **Solution:** SPI plus sandbox adapter recording not_configured, never delivered; contact_points with OTP and opt-out; template mapping; signed callbacks; caps 0 by default; UI 'Pending: provider not configured'; real sends need G11a-core
- **Where (components, DB, API, UI):** infra/notify/sms_*, whatsapp; app.contact_points, ops.provider_callbacks; /api/v1/me/contact-points, /hooks/v1/notify/{provider_key}
- **Acceptance tests:** NOT-07, NOT-02 (T-EVT-43, T-EVT-33)
- **External dependencies and risk:** SMS and WhatsApp accounts, DLT/10DLC registration, approved templates; cost abuse
- **Documented in:** [EVENT_AND_NOTIFICATION_DESIGN.md](../EVENT_AND_NOTIFICATION_DESIGN.md)

#### OPS-B15-6+FE-B15-3: Web push notification channel

- **Status in first plan:** MISSING
- **Phase:** P9
- **Capability status:** PROVIDER-DEPENDENT(P9)
- **Gap:** Protocol only; not in the UI; cannot be proven under the dev CA on this PC
- **Solution:** Designed in-house (RFC 8030/8291/8292, own VAPID key, push-only service worker, generic payload, endpoint host allowlist); no push table, endpoint or worker in P0-P8; preference matrix shows Planned
- **Where (components, DB, API, UI):** infra/notify/webpush (P9); app.push_subscriptions (P9); /api/v1/push/{config,subscriptions,receipts} (P9); WebPushCard (P9)
- **Acceptance tests:** NOT-05, NOT-06 (T-EVT-34, T-EVT-35, T-EVT-36, T-FE-26)
- **External dependencies and risk:** Browser vendor push service and trusted origin; iOS only as a Home Screen app
- **Documented in:** [EVENT_AND_NOTIFICATION_DESIGN.md](../EVENT_AND_NOTIFICATION_DESIGN.md)

#### OPS-B15-7+B15-8+B15-13: Customer, site and camera notification preferences and rules, incl. quiet hours

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P7 completion
- **Capability status:** PLANNED(P7)
- **Gap:** Member preferences had been cut; rule site/camera arrays had no FK; no quiet hours or cost caps
- **Solution:** notification_settings (tenant, site) and member notification_preferences with mandatory critical and quiet hours (ScheduleV1); rule targets with composite FKs; writes need targets in scope (rule_out_of_scope); caps under lock
- **Where (components, DB, API, UI):** app.notification_settings, notification_preferences, notification_rules, notification_rule_targets; /api/v1/notification-settings, /me/notification-preferences
- **Acceptance tests:** NOT-03, NOT-04 (T-EVT-38, T-EVT-39, T-EVT-45, T-FE-25)
- **External dependencies and risk:** None; misconfigured quiet hours mitigated by a preview of who is notified
- **Documented in:** [EVENT_AND_NOTIFICATION_DESIGN.md](../EVENT_AND_NOTIFICATION_DESIGN.md)

#### OPS-B15-9: Severity-based escalation

- **Status in first plan:** MISSING
- **Phase:** P7 completion
- **Capability status:** PLANNED(P7)
- **Gap:** No escalation state or steps
- **Solution:** Steps per rule (wait, target, channel) snapshotted at start; notification_escalations is its own queue; ack, resolve or false-positive stops it in the same transaction; recipients intersect scope and event.read
- **Where (components, DB, API, UI):** notifications engine; app.notification_rule_steps, notification_rule_recipients, notification_escalations; /api/v1/notification-rules, /events/{id}/escalations
- **Acceptance tests:** NOT-03 (T-EVT-40, T-EVT-41)
- **External dependencies and risk:** None; a send may follow an ack by up to 10 s
- **Documented in:** [EVENT_AND_NOTIFICATION_DESIGN.md](../EVENT_AND_NOTIFICATION_DESIGN.md)

#### OPS-B15-10: Notification cooldown and duplicate prevention

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P7 completion
- **Capability status:** PLANNED(P7)
- **Gap:** cooldown_s and dedupe_key columns without algorithm
- **Solution:** Cooldown keyed (rule, camera, event_type) by atomic conditional upsert; content dedupe key without rule id, so overlapping rules send once; '+N similar' shown
- **Where (components, DB, API, UI):** notifications engine; app.notification_cooldowns, notification_deliveries UNIQUE dedupe_key
- **Acceptance tests:** NOT-04 (T-EVT-42)
- **External dependencies and risk:** None; cooldown hides repeats, so the count is displayed
- **Documented in:** [EVENT_AND_NOTIFICATION_DESIGN.md](../EVENT_AND_NOTIFICATION_DESIGN.md)

#### OPS-B15-11: Retry, delivery status and failed-delivery handling

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P7 completion
- **Capability status:** PLANNED(P7)
- **Gap:** Retry 6x and states existed; no attempts table, expiry, unknown outcome, dead list or fallback
- **Solution:** Delivery FSM (accepted is not delivered); attempts table; per-channel expiry (email 6 tries, expires 6 h); unknown outcome retried only on idempotent channels; provider circuit; fallback channel; dead list with retry
- **Where (components, DB, API, UI):** notify worker; app.notification_deliveries, notification_attempts; GET /api/v1/notification-deliveries, POST /notification-deliveries/{id}/retry; DeliveryLogTable
- **Acceptance tests:** NOT-04 (T-EVT-44, T-EVT-29)
- **External dependencies and risk:** None; duplicate e-mail after a crash limited by a stable Message-ID
- **Documented in:** [EVENT_AND_NOTIFICATION_DESIGN.md](../EVENT_AND_NOTIFICATION_DESIGN.md)

## B16 Evidence management

#### MEDIA-B16-01: Snapshot capture

- **Status in first plan:** COVERED
- **Phase:** P6 core (● core gate of this phase)
- **Capability status:** PLANNED(P6)
- **Gap:** None in scope; revised upload path binds checksum and size (SEC-R12).
- **Solution:** AI worker writes clean, overlay, thumb at event time; manual and reference frames via frames/claim; each object one checksum-bound PUT from /internal/v1/evidence/slots (D-155); event_evidence consent gate (D-070).
- **Where (components, DB, API, UI):** AI worker, internal API; app.snapshots, event_evidence; /internal/v1/ai/frames/*, /internal/v1/evidence/slots, /api/v1/cameras/{camera_id}/snapshots; /events/[id]
- **Acceptance tests:** T-MEDIA-43, T-SCL-14 (AC-14), T-SEC-58 (EVD-05)
- **External dependencies and risk:** None locally; S3 provider must support conditional PUT and checksum (open item, P9)
- **Documented in:** [EVIDENCE_STORAGE_DESIGN.md](../EVIDENCE_STORAGE_DESIGN.md)

#### MEDIA-B16-06: Event clips stored as evidence

- **Status in first plan:** COVERED
- **Phase:** P7 completion (F17 opens WP 7.5)
- **Capability status:** PLANNED(P7)
- **Gap:** Covered in P7; buffer scope, per-row deadline and verified upload were undefined.
- **Solution:** Media agent cuts [max(start-pre, trigger-30 s), trigger+post] <= 60 s from buffer; claim at trigger+post+4 s; claim_deadline per row; lease 120 s x 3; short = partial with gaps; upload via evidence slots, checksum verified.
- **Where (components, DB, API, UI):** media agent, worker sweeper; app.video_clips, event_evidence; /internal/v1/media/clips/{claim,complete,fail}, /internal/v1/evidence/slots; /events/[id]
- **Acceptance tests:** T-MEDIA-24, T-MEDIA-25, T-SCL-15 (AC-15), EVD-01
- **External dependencies and risk:** None locally; media node loss inside the buffer window loses the clip (node_lost)
- **Documented in:** [EVIDENCE_STORAGE_DESIGN.md](../EVIDENCE_STORAGE_DESIGN.md)

#### MEDIA-B16-09: Optional continuous recording as an evidence source

- **Status in first plan:** DEFERRED
- **Phase:** P10 (paid use needs G11a-core)
- **Capability status:** DEFERRED(P10)
- **Gap:** Original plan cut it; brief needs design and integration points now.
- **Solution:** Off by default per camera; recording_configs with continuous_recording consent per site; 60 s fMP4 segments uploaded by the agent via signed slots; playback via viewer_sessions mode=playback; no stub routes before P10 (D-156).
- **Where (components, DB, API, UI):** media agent, worker; app.recording_configs, recording_segments, recording_days; /api/v1/cameras/{camera_id}/recording, playback-sessions; /recordings
- **Acceptance tests:** T-MEDIA-27..31, RCD-02, RCD-03
- **External dependencies and risk:** Object storage and pricing; storage cost may exceed price (RK-21)
- **Documented in:** [EVIDENCE_STORAGE_DESIGN.md](../EVIDENCE_STORAGE_DESIGN.md)

#### MEDIA-B16-02: Secure preview and signed download access (incl. 19 secure evidence access)

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P6 core preview; P7 batch and download (● core gate of this phase)
- **Capability status:** PLANNED(P6)
- **Gap:** TTL conflict 5 vs 15 min; scope checked only at mint; no batch thumbs, bulk-view alert or download permission.
- **Solution:** 5 min URLs minted per open with tenant and camera scope rechecked at mint and fs redeem; access-batch <= 100 thumbs, one audit row; download needs evidence.download; nosniff, CSP sandbox; > 500 views/day alerts company admins.
- **Where (components, DB, API, UI):** evidence module, ObjectStore; audit_logs; /api/v1/evidence/{kind}/{id}/access, /evidence/access-batch, /evidence/content/{token}; EvidenceViewer
- **Acceptance tests:** T-MEDIA-44, T-SEC-19, ISO-13
- **External dependencies and risk:** S3; presigned GET not session-bound for 5 min (accepted residual RK-23)
- **Documented in:** [EVIDENCE_STORAGE_DESIGN.md](../EVIDENCE_STORAGE_DESIGN.md)

#### MEDIA-B16-03: Evidence retention and deletion

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P7 completion; replicas P8
- **Capability status:** PLANNED(P7)
- **Gap:** Expiry named; no versioned delete, eraser principal, tombstones or retention change rules.
- **Solution:** evidence.expire (10 min) sets deleting; worker --queue erasure (app_eraser, S3 eraser key) removes all versions, tombstone 90 d; retention min(configured, plan cap, country cap), shortening in 24 h; DELETE needs [R] and reason.
- **Where (components, DB, API, UI):** worker (erasure queue), ObjectStore; snapshots, video_clips, retention_policies; DELETE /api/v1/evidence/{kind}/{id}, /retention-policies; /evidence
- **Acceptance tests:** T-MEDIA-32, T-MEDIA-46, T-EVT-28, EVD-02, T-SEC-58
- **External dependencies and risk:** S3 versioning; provider replicas may keep deleted objects up to 35 d (disclosed)
- **Documented in:** [EVIDENCE_STORAGE_DESIGN.md](../EVIDENCE_STORAGE_DESIGN.md)

#### MEDIA-B16-07: Evidence export

- **Status in first plan:** MISSING
- **Phase:** P7 completion
- **Capability status:** PLANNED(P7)
- **Gap:** Only CSV export existed; no evidence bundle, manifest or integrity proof; agent-built bundles rejected.
- **Solution:** export_jobs kind evidence_bundle built only by the backend worker: streaming zipfile from ObjectStore, every object re-hashed, manifest from DB rows signed ES256 JWS (manifest key); [I,R]; limits D-067; file 7 d; scope rechecked.
- **Where (components, DB, API, UI):** worker export queue; app.export_jobs; POST /api/v1/exports, /exports/{export_id}/access; /exports, /evidence
- **Acceptance tests:** T-MEDIA-40, T-SEC-20, EVD-03, ISO-14
- **External dependencies and risk:** None; large bundles strain PC RAM, so the zip is streamed
- **Documented in:** [EVIDENCE_STORAGE_DESIGN.md](../EVIDENCE_STORAGE_DESIGN.md)

#### MEDIA-B16-08: Evidence audit trail and integrity

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P6 core hash; P7 audit; P8 re-hash (● core gate of this phase)
- **Capability status:** PLANNED(P6)
- **Gap:** Access audit existed; integrity was self-declared and never re-verified.
- **Solution:** sha256 declared at slot issue; complete requires store checksum = declared (integrity ok); hash written to audit at ready; every preview, download and export audited; 1 % daily re-hash with mismatch alert; verify action P8.
- **Where (components, DB, API, UI):** evidence module, worker reconcile job; snapshots, video_clips integrity columns, audit.audit_logs; POST /api/v1/evidence/{kind}/{id}/verify
- **Acceptance tests:** T-MEDIA-45, T-SEC-17, T-SEC-58
- **External dependencies and risk:** None; no legal-admissibility claim; DB/object divergence found only by re-hash
- **Documented in:** [EVIDENCE_STORAGE_DESIGN.md](../EVIDENCE_STORAGE_DESIGN.md)

#### MEDIA-B16-04: Object storage abstraction: local filesystem in dev, S3-compatible in production

- **Status in first plan:** COVERED
- **Phase:** P6 core (● core gate of this phase)
- **Capability status:** PLANNED(P6)
- **Gap:** None for the abstraction; bucket classes, replicas and delete rights were missing.
- **Solution:** One ObjectStore contract for fs (exclusive create, hash) and S3; buckets per class and region incl. replicas (D-152); tenant-first random keys with prefix assert; runtime key has no delete; providers without conditional PUT fail.
- **Where (components, DB, API, UI):** infra/objectstore; catalog.regions.buckets; bucket and object_key columns; PUT /internal/v1/evidence/uploads/{token} (fs)
- **Acceptance tests:** T-MEDIA-47, ISO-15
- **External dependencies and risk:** Managed S3 with conditional PUT and checksum; provider choice open until P9
- **Documented in:** [EVIDENCE_STORAGE_DESIGN.md](../EVIDENCE_STORAGE_DESIGN.md)

## B17 Subscription and billing

#### SAAS-B17.1: Pricing dimensions and monthly/annual plans without hardcoded prices

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P5 completion
- **Capability status:** PLANNED(P5)
- **Gap:** Limits existed; no price model, interval, currency or proration rule.
- **Solution:** catalog.plan_prices per plan version: component bound to a feature or meter, flat, per_unit_licensed or per_unit_metered, interval month|year, currency; immutable after publish; UTC-day proration in integer minor units (D-047).
- **Where (components, DB, API, UI):** billing module; catalog.features, plan_prices, billing.subscriptions, subscription_items; GET /api/v1/plans, /admin/v1/plans/*; /billing PlanCompare
- **Acceptance tests:** T-SAAS-13, T-SAAS-14, T-SAAS-19, BIL-02
- **External dependencies and risk:** Owner prices and currencies; tiered pricing not in v1 (new pricing_model later)
- **Documented in:** [SUBSCRIPTION_AND_USAGE_DESIGN.md](../SUBSCRIPTION_AND_USAGE_DESIGN.md)

#### SAAS-B17.3: Trial, expiry, suspension, grace periods and restriction policy

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P2 core (trial, suspend API, banners); P5 expiry; P7 dunning (● core gate of this phase)
- **Capability status:** PLANNED(P2)
- **Gap:** States partly defined; expiry, grace dates, single enforcement column and UI banners missing.
- **Solution:** States trialing..cancelled feed service_profile (only billing.recompute_profile writes); non-payment caps at restricted (D0, D+7, D+21); expiry after trial +7 d or period-end cancel; suspend by platform_owner with [R]; banners.
- **Where (components, DB, API, UI):** billing worker, recompute_profile; billing.subscriptions, platform.tenants; /api/v1/subscription, /admin/v1/tenants/{id}/suspend; BannerStack
- **Acceptance tests:** T-SAAS-06, T-SAAS-08, T-SAAS-17, T-SAAS-18, T-FE-33, TEN-04
- **External dependencies and risk:** Owner billing policy; a dunning run could restrict many tenants (breaker, RK-34)
- **Documented in:** [SUBSCRIPTION_AND_USAGE_DESIGN.md](../SUBSCRIPTION_AND_USAGE_DESIGN.md)

#### FE-B17-1: Upgrade, downgrade and renewal: change engine and subscription screens

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P5 completion
- **Capability status:** PLANNED(P5)
- **Gap:** Plan view only; change flow, renewal and keep-selection rules were cut.
- **Solution:** Quote (15 min) via billing.quote_change from plan_prices, then confirm_change; upgrade now, downgrade at period end with keep selection, excess disabled; app_api SELECT only; worker renews at period_end when auto_renew.
- **Where (components, DB, API, UI):** billing definers quote/confirm/cancel/apply_change; billing.subscription_changes; /api/v1/subscription/changes(/preview); /billing
- **Acceptance tests:** T-SAAS-14, T-SAAS-15, T-SAAS-16, T-SAAS-19, T-SAAS-46, T-FE-32
- **External dependencies and risk:** Owner plan limits; user expects instant change, so pending/scheduled/applied is shown
- **Documented in:** [SUBSCRIPTION_AND_USAGE_DESIGN.md](../SUBSCRIPTION_AND_USAGE_DESIGN.md)

#### SAAS-B17.4: Invoices and payment history

- **Status in first plan:** MISSING
- **Phase:** P7 completion
- **Capability status:** PLANNED(P7)
- **Gap:** No invoice, credit note, payment record or screen.
- **Solution:** billing.invoices and invoice_lines with gapless number per series at issue; credit notes; HTML view P7, PDF P10; payments recorded by platform_billing with unique reference; mail only to verified billing_email; no pay button.
- **Where (components, DB, API, UI):** billing module; billing.invoices, invoice_lines, invoice_sequences, payments; /api/v1/invoices, /payments, /admin/v1/invoices/*; /billing tabs
- **Acceptance tests:** T-SAAS-20, T-SAAS-21, T-SAAS-22, T-FE-32, BIL-04
- **External dependencies and risk:** Seller entity, invoice series, tax adviser; no tax-compliance claim (RK-35)
- **Documented in:** [SUBSCRIPTION_AND_USAGE_DESIGN.md](../SUBSCRIPTION_AND_USAGE_DESIGN.md)

#### SAAS-B17.6: Usage alerts

- **Status in first plan:** MISSING
- **Phase:** P5 in-app; P7 email
- **Capability status:** PLANNED(P5)
- **Gap:** No threshold evaluation, dedupe or recipient rule.
- **Solution:** usage.eval every 15 min compares usage with limits at configurable thresholds (1-5, default 70/90/100 %) in billing_accounts.usage_alerts; fires once per threshold per period (billing.usage_alerts); in-app P5, email P7.
- **Where (components, DB, API, UI):** worker usage.eval, notifications; billing.usage_alerts, billing_accounts; GET,PUT /api/v1/usage/alert-settings; QuotaBanner, /billing usage
- **Acceptance tests:** T-SAAS-26, BIL-07
- **External dependencies and risk:** SMTP for email; alert noise, limited to once per threshold per period
- **Documented in:** [SUBSCRIPTION_AND_USAGE_DESIGN.md](../SUBSCRIPTION_AND_USAGE_DESIGN.md)

#### SAAS-B17.7: Over-limit handling

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P2 core (create checks); P5 overage and downgrade (● core gate of this phase)
- **Capability status:** PLANNED(P2)
- **Gap:** Create-time block only; downgrade, override expiry and metered overage undefined.
- **Solution:** Entitlements checked only on create, enable, invite, accept, confirm and export; never on reconnect, renew, ingest or clip upload; over limit keeps running, blocks new with 409 entitlement_exceeded; overage_policy per feature.
- **Where (components, DB, API, UI):** entitlements service; plan_entitlements.overage_policy, entitlement_overrides, usage_counters; 409 on create routes; QuotaBanner
- **Acceptance tests:** T-SAAS-12, T-SAAS-16, BIL-01
- **External dependencies and risk:** None; tenants may run over limit; admin worklist, CA always keeps one viewer
- **Documented in:** [SUBSCRIPTION_AND_USAGE_DESIGN.md](../SUBSCRIPTION_AND_USAGE_DESIGN.md)

#### SAAS-B17.8: Illustrative Starter, Business, Enterprise; no hardcoded prices or limits

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P2 core (● core gate of this phase)
- **Capability status:** PLANNED(P2)
- **Gap:** No seed policy or guard against plan literals in code.
- **Solution:** Dev seed rows flagged illustrative without prices; signup uses setting signup.plan_version_id, none published = 503 signup_unavailable; plan versions immutable after publish (trigger); repo test rejects plan literals in code.
- **Where (components, DB, API, UI):** seed, platform plans; catalog.plans, plan_versions, plan_entitlements; /admin/v1/plans/*, platform.settings; label Illustrative
- **Acceptance tests:** T-SAAS-13, T-SAAS-06
- **External dependencies and risk:** Owner plan shapes and limits; production signup returns 503 until a plan is published
- **Documented in:** [SUBSCRIPTION_AND_USAGE_DESIGN.md](../SUBSCRIPTION_AND_USAGE_DESIGN.md)

#### SAAS-B17.9: Payment provider abstraction; real payment integration deferred

- **Status in first plan:** DEFERRED
- **Phase:** P10 (sandbox after G9-core; live after G11a-core)
- **Capability status:** PROVIDER-DEPENDENT(P10)
- **Gap:** Interface named only; no SPI contract, webhook rules or release gate.
- **Solution:** BillingProvider SPI with ManualBillingProvider (P5-P8), no card data; P10 hosted checkout and /webhooks/billing/{provider}: raw-body signature, unique event id inbox, re-fetch; sandbox after G9-core, live keys need G11a-core.
- **Where (components, DB, API, UI):** infra/billing SPI; billing.billing_accounts, provider_events (P10); POST /api/v1/invoices/{id}/checkout, /api/v1/webhooks/billing/{provider}
- **Acceptance tests:** T-SAAS-23, T-SAAS-24, BIL-05
- **External dependencies and risk:** Provider account and keys; webhook forgery or replay (signature, inbox, re-fetch)
- **Documented in:** [SUBSCRIPTION_AND_USAGE_DESIGN.md](../SUBSCRIPTION_AND_USAGE_DESIGN.md)

#### SAAS-B17.10: Billing failure never terminates customer local CCTV recording

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P3 core; L2 proof P9 (● core gate of this phase)
- **Capability status:** PLANNED(P3); HARDWARE-DEPENDENT(P9)
- **Gap:** Stated for streams; recorder writes and record-control calls were not blocked.
- **Solution:** Recorder adapters read-only; repo test fails on any recorder write or record-control call; billing and suspension only change desired forwarding; service_profile matrix test; edge text 'Your recorder keeps recording.'
- **Where (components, DB, API, UI):** edge recorder adapters, billing; no table; desired state only; edge Setup UI and dashboard text
- **Acceptance tests:** T-SAAS-09, T-SAAS-25, REC-02
- **External dependencies and risk:** Real NVR for L2; vendor side effects unknown until hardware (RK-11)
- **Documented in:** [SUBSCRIPTION_AND_USAGE_DESIGN.md](../SUBSCRIPTION_AND_USAGE_DESIGN.md)

## B18 Usage and cost management

#### SAAS-B18.1: Track cameras, streams, bandwidth, storage, clips, users, edges, sites per tenant

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P5 completion
- **Capability status:** PLANNED(P5)
- **Gap:** Meters named; formulas, exactly-once rule, dimensions and screen missing.
- **Solution:** Every 5 min one transaction reads agent counters, advances usage_checkpoints and writes media.stream_stats_5m and daily usage_metrics (tenant, site, channel dims); live counts in usage_counters; UsageMeter and 30-day chart.
- **Where (components, DB, API, UI):** worker metering, media agent; usage_checkpoints, usage_metrics, usage_counters, media.stream_stats_5m; /api/v1/usage/summary, /usage/metrics; /billing
- **Acceptance tests:** T-SAAS-27, T-SAAS-28, T-FE-32, BIL-06
- **External dependencies and risk:** None; counter resets handled per session key; drift shows last recount time
- **Documented in:** [SUBSCRIPTION_AND_USAGE_DESIGN.md](../SUBSCRIPTION_AND_USAGE_DESIGN.md)

#### SAAS-B18.2: Stream bitrate, AI processing time and GPU usage

- **Status in first plan:** MISSING
- **Phase:** P5 bitrate; P6 AI meters; GPU P10
- **Capability status:** PLANNED(P6); CLOUD-DEPENDENT(P10)
- **Gap:** Only ai_camera_seconds named; no bitrate, compute or GPU meter.
- **Solution:** Agent kbps_60s gives ingest avg and peak; /internal/v1/ai/runtime carries cumulative ai_camera_seconds, ai_frames, ai_infer_ms, ai_cpu_ms, ai_gpu_ms per lease and seq; GPU batch time split by frames; absent meter shows n/a.
- **Where (components, DB, API, UI):** media agent, AI engine, worker; usage_metrics, stream_runtime.kbps_60s; POST /internal/v1/ai/runtime; /billing usage, admin /usage
- **Acceptance tests:** T-SAAS-28, T-AI-42, BIL-06
- **External dependencies and risk:** GPU host for ai_gpu_ms; shared-batch GPU time is an allocation, labelled so
- **Documented in:** [SUBSCRIPTION_AND_USAGE_DESIGN.md](../SUBSCRIPTION_AND_USAGE_DESIGN.md)

#### SAAS-B18.3: Continuous recording usage

- **Status in first plan:** DEFERRED
- **Phase:** P10
- **Capability status:** DEFERRED(P10)
- **Gap:** Meter omitted with the cut feature.
- **Solution:** recording_seconds and storage_bytes.recording reserved in contracts; rows written only once P10 recording exists (no fake zero); recording.storage.gb quota uses measured bytes; estimate before enable.
- **Where (components, DB, API, UI):** media agent, worker; billing.usage_metrics, recording_days; /api/v1/usage/metrics, POST /api/v1/recording/estimate (P10)
- **Acceptance tests:** T-SAAS-28, T-MEDIA-33, T-MEDIA-41
- **External dependencies and risk:** Cloud storage pricing; cost growth controlled by quota and estimate
- **Documented in:** [SUBSCRIPTION_AND_USAGE_DESIGN.md](../SUBSCRIPTION_AND_USAGE_DESIGN.md)

#### SAAS-B18.4: Cost attribution per customer

- **Status in first plan:** MISSING
- **Phase:** P8 direct; P11b shared pools
- **Capability status:** PLANNED(P8)
- **Gap:** No cost model per customer.
- **Solution:** platform.cost_rates (dated, basis invoice|list_price|estimate) x meters = direct cost (P8); missing rate shows 'no rate configured'; shared pools and idle via platform.cost_allocations in P11b; basis label on every figure.
- **Where (components, DB, API, UI):** platform app; platform.cost_rates, cost_allocations (P11b), usage_metrics; GET,POST /admin/v1/cost-rates, GET /admin/v1/costs; admin /usage
- **Acceptance tests:** T-SAAS-43, BIL-06
- **External dependencies and risk:** Provider invoices for rates; estimates read as actual cost (RK-35)
- **Documented in:** [SUBSCRIPTION_AND_USAGE_DESIGN.md](../SUBSCRIPTION_AND_USAGE_DESIGN.md)

#### SAAS-B18.5: Configurable quotas

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P2 limits; P5 metered quotas
- **Capability status:** PLANNED(P5)
- **Gap:** Limits only; metered quotas, overage policy and override expiry missing.
- **Solution:** Typed catalog.features; plan_entitlements int, bool or text plus overage_policy; metered features with a monthly period (notify.<channel>.month); per-tenant entitlement_overrides with expiry by admin; GET /entitlements.
- **Where (components, DB, API, UI):** entitlements service; catalog.features, plan_entitlements, billing.entitlement_overrides; /api/v1/entitlements, /admin/v1/tenants/{id}/entitlement-overrides
- **Acceptance tests:** T-SAAS-12, T-SAAS-26, BIL-01
- **External dependencies and risk:** Owner limits; blocking viewing in an incident (CA keeps one viewer)
- **Documented in:** [SUBSCRIPTION_AND_USAGE_DESIGN.md](../SUBSCRIPTION_AND_USAGE_DESIGN.md)

#### SAAS-B18.6: Platform admins identify which customer consumes which resources

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P5 completion
- **Capability status:** PLANNED(P5)
- **Gap:** Per-tenant page only; no top-N, drill-down or anomaly view.
- **Solution:** GET /admin/v1/usage ranks tenants per meter (storage_bytes, ingest, AI time) with drill to site and channel ids, never names (D-035); anomaly rule and CSV; camera and user counts only via platform.tenant_overview().
- **Where (components, DB, API, UI):** platform app; usage_metrics, column allowlist; GET /admin/v1/usage, /admin/v1/overview; admin /usage, /overview
- **Acceptance tests:** T-SAAS-28, T-SAAS-29, ADM-01
- **External dependencies and risk:** None; camera names hidden by design, so ids are shown
- **Documented in:** [SUBSCRIPTION_AND_USAGE_DESIGN.md](../SUBSCRIPTION_AND_USAGE_DESIGN.md)

## B19 Security architecture

#### SEC-B19-01: Authentication strengthened: step-up re-auth, admin and member MFA

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P2 core (step-up, admin TOTP); P8 member MFA (● core gate of this phase)
- **Capability status:** PLANNED(P2)
- **Gap:** Argon2id, lockout, uniform errors existed; no step-up, tenant MFA or safe admin enrolment.
- **Solution:** sessions.reauth_at + POST /auth/reauth (10 min, TOTP when enrolled, 403 reauth_required); REAUTH_OPS from x-reauth; admin TOTP only via single-use admin_tokens; member TOTP, recovery codes, require_mfa in P8; WebAuthn P10.
- **Where (components, DB, API, UI):** auth module, platform auth; identity.sessions, user_totp, platform.admin_tokens; /auth/reauth, /auth/mfa/*, /admin/v1/auth/activate; ReauthDialog
- **Acceptance tests:** T-SEC-01, T-SEC-02, T-SEC-54, SCY-01
- **External dependencies and risk:** None; lost recovery codes lock out a sole admin (audited assisted reset, RK-36)
- **Documented in:** [SECURITY_DESIGN.md](../SECURITY_DESIGN.md)

#### SEC-B19-02: Session management and CSRF protection

- **Status in first plan:** COVERED
- **Phase:** P2 core (● core gate of this phase)
- **Capability status:** PLANNED(P2)
- **Gap:** None; stage, reauth_at and the two CSRF exemptions were added.
- **Solution:** Opaque sessions, __Host- cookies, idle 12 h / 14 d, stage mfa|full (admin enroll|mfa|full); CSRF = Sec-Fetch-Site or exact Origin + X-AIV-Request + JSON; exemptions: client-reports (header-only), billing webhooks P10.
- **Where (components, DB, API, UI):** http/csrf.py, auth module; identity.sessions, platform.admin_sessions; /auth/sessions, all unsafe routes; SessionsPage
- **Acceptance tests:** T-SEC-03, T-SEC-04, SCY-02
- **External dependencies and risk:** None; old browsers without Sec-Fetch rely on the Origin check
- **Documented in:** [SECURITY_DESIGN.md](../SECURITY_DESIGN.md)

#### SEC-B19-04: RBAC and site-level permissions

- **Status in first plan:** COVERED
- **Phase:** P2 core (● core gate of this phase)
- **Capability status:** PLANNED(P2)
- **Gap:** None; x-permission now enforced on all four ASGI apps.
- **Solution:** Permission catalogue (noun.verb, level, delegable) with require(); AccessScope sites mode on every repository with site_id; GET /auth/session returns effective_permissions reduced; matrix test over every route and principal.
- **Where (components, DB, API, UI):** http/permissions.py, repositories; catalog.permissions, role_permissions, membership_sites; all routes; nav from page.meta
- **Acceptance tests:** T-SEC-05, ISO-06, T-SAAS-10
- **External dependencies and risk:** None; repository bypass blocked by base repo refusing models with site_id
- **Documented in:** [SECURITY_DESIGN.md](../SECURITY_DESIGN.md)

#### SEC-B19-05: Camera-level permissions on every API, SSE, notification, export and media path

- **Status in first plan:** MISSING
- **Phase:** P2 core (scope, deny); P5 cameras mode; P7 fan-out (● core gate of this phase)
- **Capability status:** PLANNED(P2)
- **Gap:** Only tenant and site scope; lists, SSE, notifications, exports and tickets ignored camera scope.
- **Solution:** scope_mode all|sites|cameras (<=500) via AccessScope on every repo; outbox audience scope|member|tenant with channel_id; recheck at ticket renew, send and export run; scope loss calls MediaRevocation; D-228 shared objects.
- **Where (components, DB, API, UI):** session_resolve v2, repos, realtime, notify, exports; membership_cameras, membership_camera_groups, jobs.outbox; all camera routes; ScopePicker
- **Acceptance tests:** T-SEC-06..09, T-EVT-25, T-EVT-31, ISO-06, ISO-08
- **External dependencies and risk:** None; scope change mid-flight, rechecked at send and renew (RK-04)
- **Documented in:** [SECURITY_DESIGN.md](../SECURITY_DESIGN.md)

#### SEC-B19-06: PostgreSQL RLS and composite tenant keys

- **Status in first plan:** COVERED
- **Phase:** P1 core (● core gate of this phase)
- **Capability status:** PLANNED(P1)
- **Gap:** Definers were NOBYPASSRLS without policies (zero-row failure); no eraser role.
- **Solution:** RLS ENABLE+FORCE, composite (tenant_id,id) keys, roles without superuser incl. app_eraser; definer policies and grants generated from DEFINER_ACCESS (D-221); catalog meta-test fails on unlisted table, policy, grant or route.
- **Where (components, DB, API, UI):** migration_utils, bootstrap.sql; all tenant tables; expected_catalog.py; no API
- **Acceptance tests:** T-SEC-10, ISO-01, ISO-16, T-SCL-52
- **External dependencies and risk:** PG 18.7 hosting; managed minor lag means self-host until >= 18.7 (RK-05)
- **Documented in:** [SECURITY_DESIGN.md](../SECURITY_DESIGN.md)

#### SEC-B19-07: Device identity and pairing tokens

- **Status in first plan:** COVERED
- **Phase:** P3 core (● core gate of this phase)
- **Capability status:** PLANNED(P3)
- **Gap:** None; typed tokens and cell prefix parsing added.
- **Solution:** Pairing code 15 min, single use, burn at 5; two P-256 keys with proof of possession; 6-digit match typed in dashboard; device token by private_key_jwt as dt+jwt aud edge, 600 s; parser accepts optional cell prefix.
- **Where (components, DB, API, UI):** edge identity, pairing module; app.edge_pairing_tokens, edge_device_keys; /edge/v1/pairing/*, /edge/v1/oauth/token; pairing dialog
- **Acceptance tests:** T-SEC-11, T-EDGE-21, T-SEC-56, AC-04
- **External dependencies and risk:** None; user may type a code for the wrong device (hostname, fingerprint shown)
- **Documented in:** [SECURITY_DESIGN.md](../SECURITY_DESIGN.md)

#### SEC-B19-08: Recorder credential encryption

- **Status in first plan:** COVERED
- **Phase:** P3 core; P5 sealed entry and rotation (● core gate of this phase)
- **Capability status:** PLANNED(P3)
- **Gap:** None; plaintext canary scan of DB, logs and WAL added.
- **Solution:** Edge vault AES-GCM under a DPAPI-wrapped key; core entry in the edge Setup UI; dashboard entry sealed in browser (ECIES P-256) in P5; cloud keeps only version and masked hint; rotation via candidate plus canary (D-120).
- **Where (components, DB, API, UI):** edge vault, web sealing; recorder_credentials (no secret column); PUT /api/v1/recorders/{id}/credentials, sealing-key; SealedCredentialForm
- **Acceptance tests:** T-SEC-12, EDG-02, T-EDGE-27
- **External dependencies and risk:** Windows DPAPI under a service account; key loss means re-entry
- **Documented in:** [SECURITY_DESIGN.md](../SECURITY_DESIGN.md)

#### SEC-B19-09: Media authentication and short-lived playback tickets

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P4 core (● core gate of this phase)
- **Capability status:** PLANNED(P4)
- **Gap:** Client-IP rule broke dual-stack and CGNAT; client IP lost behind HAProxy; fixed join timeout.
- **Solution:** ES256 mt+jwt, aud media, node-bound: view and support 12 min, ai 6 h, publish 24 h, memory only; agent pins first-seen IP per viewer session; renew rechecks permission, scope, entitlement and returns gop_ms; hook p99 <= 10 ms.
- **Where (components, DB, API, UI):** live service, media agent hook, Caddy, HAProxy; viewer_sessions; /api/v1/cameras/{id}/viewer-sessions, /viewer-sessions/{id}/renew; player
- **Acceptance tests:** T-SEC-13, T-SEC-14, T-MEDIA-14, ISO-11, ISO-12
- **External dependencies and risk:** VM for HAProxy path; first-use IP pin allows theft in the seconds before first use
- **Documented in:** [SECURITY_DESIGN.md](../SECURITY_DESIGN.md)

#### SEC-B19-10: Device revocation

- **Status in first plan:** COVERED
- **Phase:** P3 core notice; P4 core media kick (● core gate of this phase)
- **Capability status:** PLANNED(P4)
- **Gap:** None; signed notice chain and stale-agent bound made explicit.
- **Solution:** Revoke ends WS and media in one transaction via MediaRevocation; crypto-erase only on rev+jws RevocationNotice whose key cert is signed by an offline update key; kick <= 5 s synced, 900 s unsynced; media_ack pending|confirmed.
- **Where (components, DB, API, UI):** gateway, media agent, edge; media.revocations, edge_device_keys; POST /api/v1/edges/{edge_id}/revoke, GET /edge/v1/jwks; RevokeDialog
- **Acceptance tests:** T-SEC-15, T-EDGE-24, AC-19, ISO-09
- **External dependencies and risk:** None; offline edge keeps local data until reconnect; 900 s bound while agent unsynced
- **Documented in:** [SECURITY_DESIGN.md](../SECURITY_DESIGN.md)

#### SEC-B19-11: Rate limits

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P2 core; P4 media; P8 full table (● core gate of this phase)
- **Capability status:** PLANNED(P2)
- **Gap:** No limits for MFA, reauth, renew, export, SSE or L4; per-IP caps smaller than one edge.
- **Solution:** DB counters (ops.rate_limits) for security kinds only, in-process token bucket for general API, viewer create 120/min; HAProxy per IP 300 conn/10 s and 1,000 concurrent; hook bucket counts only bad tokens; 429 + Retry-After.
- **Where (components, DB, API, UI):** http/ratelimit.py, HAProxy, media hook; ops.rate_limits; all routes (rl column); RateLimitedState
- **Acceptance tests:** T-SEC-16, T-MEDIA-50, SCY-02
- **External dependencies and risk:** None; per-process buckets approximate with N workers
- **Documented in:** [SECURITY_DESIGN.md](../SECURITY_DESIGN.md)

#### SEC-B19-12: Audit logging coverage

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P1 core chain; P8 coverage; P11a anchors (● core gate of this phase)
- **Capability status:** PLANNED(P1)
- **Gap:** Chain designed; no coverage map, access category, correlation id or pseudonymisation.
- **Solution:** Hash-chained audit_logs with category and correlation_id; display labels in audit.actor_labels outside the hash (erasure deletes labels); AUDIT_REQUIRED map test; support actions in both chains; Object Lock anchors P11a; 400 d.
- **Where (components, DB, API, UI):** audit module; audit.audit_logs, actor_labels, chain_heads, anchors (P11a); /api/v1/audit-logs(/verify), /admin/v1/audit-logs; AuditLogPage
- **Acceptance tests:** T-SEC-17, SCY-03
- **External dependencies and risk:** Object Lock bucket; a DBA can rewrite the chain until anchors exist (RK-38)
- **Documented in:** [SECURITY_DESIGN.md](../SECURITY_DESIGN.md)

#### SEC-B19-14: Secret rotation, key management and secrets management (incl. 20 secrets)

- **Status in first plan:** MISSING
- **Phase:** P1 core keyring; P8 rotation; P11a managed store (● core gate of this phase)
- **Capability status:** PLANNED(P1)
- **Gap:** Secrets listed only; no kid states, overlap, ages, emergency path or secret store.
- **Solution:** Keyring AIV_KEYS_DIR/<purpose>/<kid> pending|active|retiring, reload <= 30 s; each process loads only purposes it signs; ages per D-086; service secrets dual hash; secrets by file only; SOPS+age P8, KMS or OpenBao P11a.
- **Where (components, DB, API, UI):** security/keyring.py, aiv keys CLI, agent JWKS sync; platform.service_accounts; GET /admin/v1/keys, /admin/v1/service-accounts/{id}/rotate
- **Acceptance tests:** T-SEC-21, T-SEC-22, T-SEC-23, T-SEC-56, SCY-04
- **External dependencies and risk:** KMS or OpenBao (P11a); emergency ticket-key drop reconnects every edge at once
- **Documented in:** [SECURITY_DESIGN.md](../SECURITY_DESIGN.md)

#### SEC-B19-16: Test every API and media access path for cross-tenant leakage

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P2 core, extended every phase to P8 (● core gate of this phase)
- **Capability status:** PLANNED(P2)
- **Gap:** API matrix only; media surfaces, evidence, upload, export and camera-scoped principal missing.
- **Solution:** Matrix auto-enumerates every route of 4 ASGI apps x 5 principals (404, byte-identical); MEDIA_SURFACES diffed against MediaMTX protocols and agent routes, byte counter 0; ISO-01..18 incl. definer, region and user canaries.
- **Where (components, DB, API, UI):** tests/isolation, tests/media; all tenant tables and buckets; every /api, /edge, /internal, /admin route; WHEP, HLS, RTSP
- **Acceptance tests:** T-SEC-05, T-SEC-06, T-SEC-26, T-SEC-27, T-MEDIA-48, ISO-01..18
- **External dependencies and risk:** None; suite time on this PC, split under 8 min (RK-04)
- **Documented in:** [SECURITY_DESIGN.md](../SECURITY_DESIGN.md)

#### SEC-B19-17: Super Admin video support access separately authorised, time-limited, audited

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P8 completion
- **Capability status:** PLANNED(P8)
- **Gap:** Grant flow existed; no ticket link, camera rows, cross-border rule, approval UI or live banner.
- **Solution:** Grant needs ticket and company-admin [R]; 1-16 rows in support_grant_cameras, max 4 h, 2 streams, narrowing only; cross_border derived from admin_users.country needs consent; no grant = 403 grant_inactive; both audit chains.
- **Where (components, DB, API, UI):** support module, platform definers; app.support_grants, support_grant_cameras; /support-grants*, /admin/v1/support-grants*; /settings/support-access
- **Acceptance tests:** T-SAAS-32, T-SAAS-33, T-SEC-28, T-SCL-25, T-FE-36
- **External dependencies and risk:** Owner support policy; staff misuse of an approved grant (RK-37)
- **Documented in:** [SECURITY_DESIGN.md](../SECURITY_DESIGN.md)

#### SEC-B19-18: Threat model, security headers and supply chain

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P1 core headers; P8 full; P11a pen test (● core gate of this phase)
- **Capability status:** PLANNED(P1)
- **Gap:** Controls scattered; no STRIDE table, exact header set, CSP reporting or SBOM gate.
- **Solution:** STRIDE table over 12 trust boundaries; exact nonce CSP, HSTS and Permissions-Policy with snapshot test; CSP reports to POST /api/v1/client-reports; SBOM and licence gate in CI; pinned hashes; independent pen test P11a.
- **Where (components, DB, API, UI):** Caddy, Next proxy, CI; no table; POST /api/v1/client-reports; nonce CSP in both apps; SECURITY_DESIGN
- **Acceptance tests:** T-SEC-29, T-SEC-30, SCY-05
- **External dependencies and risk:** Pen-test vendor; strict CSP may break Next dev (dev profile relaxes eval only)
- **Documented in:** [SECURITY_DESIGN.md](../SECURITY_DESIGN.md)

## B20 Cloud infrastructure and deployment

#### SEC-B20-01: Development, staging and production environments

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P1 dev; P8 deploy files; P11a staging and production
- **Capability status:** PLANNED(P1); CLOUD-DEPENDENT(P11a)
- **Gap:** Dev profiles and a VM sketch existed; staging and account separation undefined.
- **Solution:** Dev profiles on this PC (A, M) with HTTPS dev CA; AIV_ENV guard: production start fails on dev-only flags; staging has synthetic tenants only; separate accounts, keys and buckets for staging and production in P11a.
- **Where (components, DB, API, UI):** aiv.ps1 profiles, settings, infrastructure/*; no table; no API; env banner outside production
- **Acceptance tests:** T-SEC-31, SCY-05
- **External dependencies and risk:** Cloud accounts; staging cost, run on demand
- **Documented in:** [CLOUD_DEPLOYMENT_DESIGN.md](../CLOUD_DEPLOYMENT_DESIGN.md)

#### SEC-B20-02: Cloud provider evaluation and region selection

- **Status in first plan:** MISSING
- **Phase:** P9
- **Capability status:** CLOUD-DEPENDENT(P9)
- **Gap:** No provider compared; egress cost and storage prerequisites ignored.
- **Solution:** Provider matrix with list prices; recommendation only: single flat-egress VM in an Indian region for PoC, Indian-resident provider for residency or GPU, hyperscaler for Object Lock or multi-AZ; catalog.regions; owner decides.
- **Where (components, DB, API, UI):** CLOUD_DEPLOYMENT_DESIGN; catalog.regions (country, buckets); GET /api/v1/regions; region picker at signup
- **Acceptance tests:** T-SEC-32, OPS-05
- **External dependencies and risk:** Owner decision and quotes; provider must support conditional PUT and checksum
- **Documented in:** [CLOUD_DEPLOYMENT_DESIGN.md](../CLOUD_DEPLOYMENT_DESIGN.md)

#### SEC-B20-03: DNS, TLS certificates and reverse proxy with ingest on 443

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P8 files; P9 run
- **Capability status:** CLOUD-DEPENDENT(P9)
- **Gap:** Host list existed; no CAA/DNSSEC, ingest renewal, PROXY protocol or issuance trust gate.
- **Solution:** Hosts app., api., admin., dl., <node>-<region>.ingest/.media; CAA+DNSSEC; ACME renew at 1/3 life, alert < 25 %; MediaMTX file-watch reload; HAProxy SNI passthrough + PROXY protocol; deploy gate checks chains vs oldest edge bundle.
- **Where (components, DB, API, UI):** Caddy, HAProxy, MediaMTX; no table; no API; network sheet in NETWORKING_ARCHITECTURE
- **Acceptance tests:** T-SEC-14, T-SEC-33, T-SEC-34, T-EDGE-64
- **External dependencies and risk:** Domain and DNS control, VM; wrong proxy trust list spoofs client IPs (RK-40)
- **Documented in:** [CLOUD_DEPLOYMENT_DESIGN.md](../CLOUD_DEPLOYMENT_DESIGN.md)

#### SEC-B20-05: API, media gateway, AI worker, PostgreSQL and object storage deployment

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P9 single VM; P11a production; P11b pools
- **Capability status:** CLOUD-DEPENDENT(P9)
- **Gap:** Compose for one VM only; no staging/production topology or placement rules.
- **Solution:** P9 single VM: HAProxy, Caddy, API, MediaMTX+agent pair, AI worker, self-hosted PG 18.7, managed S3; P11a production: stateless API x2+, media nodes by own hostname, AI in the media node's zone, PITR; P11b pools.
- **Where (components, DB, API, UI):** infrastructure/*, deployment docs; media.media_nodes, platform.ai_workers (az); no API; admin /media, /ai
- **Acceptance tests:** T-SEC-34, T-SEC-35, OPS-05
- **External dependencies and risk:** VMs, S3, managed PG >= 18.7 or risk acceptance; cross-zone AI traffic cost
- **Documented in:** [CLOUD_DEPLOYMENT_DESIGN.md](../CLOUD_DEPLOYMENT_DESIGN.md)

#### SEC-B20-06: Load balancing and horizontal scaling of API, media, AI, jobs, notifications

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P4 placement; P8 drain; P11b fleet
- **Capability status:** CLOUD-DEPENDENT(P11b)
- **Gap:** Only 'designed later'; no signals, drain protocol, triggers or zone rules.
- **Solution:** API stateless least-conn; media nodes never behind an LB, placed by budgets and drained via PATCH (epoch+1); SKIP LOCKED workers; AI leases prefer same az, cross-az after 30 s; Valkey, PgBouncer, partitions at D-100 triggers.
- **Where (components, DB, API, UI):** assignment service, LB, workers; media.media_nodes budgets, az; PATCH /admin/v1/media-nodes/{node_id}, GET /admin/v1/capacity; admin /media
- **Acceptance tests:** T-SEC-36, T-MEDIA-20, T-SCL-74
- **External dependencies and risk:** Load rig and cloud; thresholds are estimates until L4-E
- **Documented in:** [CLOUD_DEPLOYMENT_DESIGN.md](../CLOUD_DEPLOYMENT_DESIGN.md)

#### SEC-B20-09: CI/CD with environments, approvals, migrations and rollback

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P1 lint core; P8 files; P11a run with approvals
- **Capability status:** CLOUD-DEPENDENT(P11a)
- **Gap:** CI jobs only; no deploy, approval, expand/contract or rollback rules.
- **Solution:** Build once and sign; staging, approval, restore point, expand migration, rolling deploy, canary; migration_lint on expand/contract/data headers; contract after 1 release and 7 d; rollback = image N-1, never down-migrate.
- **Where (components, DB, API, UI):** .github/workflows, tools/migration_lint.py; migration headers; no API; no UI
- **Acceptance tests:** T-SEC-38, T-SEC-39, SCY-05
- **External dependencies and risk:** Private repo and runners; reviewer rule needs Enterprise, fallback signed tag
- **Documented in:** [CLOUD_DEPLOYMENT_DESIGN.md](../CLOUD_DEPLOYMENT_DESIGN.md)

#### SEC-B20-10: Backup, backup encryption and verification, PITR, DR with RPO/RTO proposals

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P8 dump and restore test; P9 PITR; P11a production; P11b HA
- **Capability status:** PLANNED(P8); CLOUD-DEPENDENT(P9)
- **Gap:** Nightly dump only; no key custody, PITR, restore checks, RPO/RTO or erasure-safe restore.
- **Solution:** P8 pg_dump piped to age (2 recipients), weekly scratch restore with catalog test, audit verify and replay-ledger gate (D-060); P9 pgBackRest AES-256, 2 repos, WAL 60 s; DR-1..7 drills; RPO/RTO proposals per D-104.
- **Where (components, DB, API, UI):** infrastructure/db, internal ops API; ops.backup_runs, platform.replay_ledger; GET /admin/v1/backups, POST /internal/v1/ops/backup-runs; admin backups
- **Acceptance tests:** T-SEC-24, T-SEC-25, T-SEC-40, T-SEC-55, OPS-01
- **External dependencies and risk:** Second bucket, two key custodians; lost backup key = lost backups (RK-39)
- **Documented in:** [CLOUD_DEPLOYMENT_DESIGN.md](../CLOUD_DEPLOYMENT_DESIGN.md)

#### SEC-B20-11: No multi-region production readiness claim until implemented and tested

- **Status in first plan:** COVERED
- **Phase:** P2 parser; P11b cells
- **Capability status:** DEFERRED(P11b)
- **Gap:** No claim made; cell model was undefined.
- **Solution:** One cell per region (DB, API, workers, media, AI, buckets, keys); v1 runs one cell, no cross-cell identity DB; pairing parser accepts a cell prefix; status cap blocks any multi-region claim until its own run passes.
- **Where (components, DB, API, UI):** docs, max_status.py; catalog.regions (cell_host); no API; no UI
- **Acceptance tests:** T-SEC-41, T-SCL-50
- **External dependencies and risk:** Second region; marketing overclaim
- **Documented in:** [CLOUD_DEPLOYMENT_DESIGN.md](../CLOUD_DEPLOYMENT_DESIGN.md)

## B21 Data residency and compliance

#### SEC-B21-01: Customer country and cloud processing region

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P2 core (● core gate of this phase)
- **Capability status:** PLANNED(P2)
- **Gap:** Country captured; region undecided at signup and site country missing.
- **Solution:** Register takes country, subdivision and home_region from GET /regions; sites.country NOT NULL and subdivision drive module gate, retention caps and hints; jurisdictions.yaml allowed|review|blocked; 422 country_blocked.
- **Where (components, DB, API, UI):** tenancy, onboarding; identity.registration_requests, platform.tenants, app.sites; POST /api/v1/auth/register, GET /api/v1/regions; /register
- **Acceptance tests:** T-SAAS-04, T-SEC-42, TEN-02
- **External dependencies and risk:** Counsel per country; unresearched countries blocked at self-signup
- **Documented in:** [SECURITY_DESIGN.md](../SECURITY_DESIGN.md)

#### SEC-B21-02: Data residency binding of media, AI, evidence and backups

- **Status in first plan:** MISSING
- **Phase:** P2 core FKs; P4 core claim filter; P6 AI; P11b cells (● core gate of this phase)
- **Capability status:** PLANNED(P4); CLOUD-DEPENDENT(P11b)
- **Gap:** No binding between tenant region, media node, AI worker, buckets and backups.
- **Solution:** home_region immutable; composite FKs stream_assignments(tenant_id,region)->tenants(id,home_region) and (node_id,region)->media_nodes; service account region owner-set; claims join home_region; buckets and backups per region.
- **Where (components, DB, API, UI):** assignment, AI claim, ObjectStore; platform.tenants, stream_assignments, media_nodes, service_accounts; /internal/v1/ai/leases/claim; region shown
- **Acceptance tests:** ISO-17, T-SEC-44, MED-09, T-SCL-50
- **External dependencies and risk:** Region-local providers; moving region = export, new tenant, erase (runbook)
- **Documented in:** [SECURITY_DESIGN.md](../SECURITY_DESIGN.md)

#### SEC-B21-03: Cross-border video transfer rules

- **Status in first plan:** MISSING
- **Phase:** P2 signup consent; P8 support; P10 geo-fence
- **Capability status:** PLANNED(P8)
- **Gap:** No rule for access or processing outside the home country.
- **Solution:** Signup writes cross_border consent when region country differs from tenant country; grant definer derives cross_border from admin_users.country and needs consent kind cross_border; tenant viewing abroad logged; geo-fence P10.
- **Where (components, DB, API, UI):** registration_complete, support definers; app.consent_records, support_grants, admin_users.country; /register/complete, /support-grants/{id}/approve
- **Acceptance tests:** T-SEC-44, T-SEC-28, T-SAAS-32
- **External dependencies and risk:** Counsel review of transfer basis; admin country is owner-set, not proof
- **Documented in:** [SECURITY_DESIGN.md](../SECURITY_DESIGN.md)

#### SEC-B21-04: Retention and deletion: country caps, user and tenant erasure

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P7 caps; P8 erasure and closure
- **Capability status:** PLANNED(P7)
- **Gap:** Event retention only; no country caps, erasure proof or restore-safe deletion.
- **Solution:** Effective retention = min(configured, plan cap, country cap) from catalog.retention_caps; erasure by app_eraser with {pre, deleted, post} counts; certificate only if post=0; replay_ledger; replicas up to 35 d disclosed.
- **Where (components, DB, API, UI):** worker erasure queue, platform.purge_step; catalog.retention_caps, tenant_purges, replay_ledger; GET,PUT /admin/v1/retention-caps, /company/closure
- **Acceptance tests:** T-MEDIA-32, T-SEC-45, T-SAAS-37, T-SAAS-38, TEN-06
- **External dependencies and risk:** Counsel caps; false erasure certificate if a table is missed (RK-46)
- **Documented in:** [SECURITY_DESIGN.md](../SECURITY_DESIGN.md)

#### SEC-B21-05: Consent, notices and legal acceptance

- **Status in first plan:** MISSING
- **Phase:** P2 legal acceptance; P6 core event_evidence; P8 privacy profile (● core gate of this phase)
- **Capability status:** PLANNED(P2)
- **Gap:** No consent record, document versioning or evidence and AI gates.
- **Solution:** app.consent_records (tos, dpa, privacy, aup, event_evidence, continuous_recording, support_access, cross_border, ai_use) with doc sha256; register checks accepted_documents (409 document_changed); event_evidence gates evidence.
- **Where (components, DB, API, UI):** consent service; app.consent_records, platform.legal_documents, site_privacy_profiles; /api/v1/consents(/withdraw), /legal/documents; ConsentDialog
- **Acceptance tests:** T-MEDIA-42, T-SEC-46, EVD-04
- **External dependencies and risk:** Counsel-approved texts (drafts only); withdrawal must stop evidence <= 60 s
- **Documented in:** [SECURITY_DESIGN.md](../SECURITY_DESIGN.md)

#### SEC-B21-06: Access logs

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P8 completion
- **Capability status:** PLANNED(P8)
- **Gap:** Audit existed; no access category, customer view or export.
- **Solution:** Audit category access for evidence views, downloads, exports, support grant use and logins (no separate table); GET /api/v1/access-logs with filters; export kind access_log; support grant access log for company admins.
- **Where (components, DB, API, UI):** audit module; audit.audit_logs (category access); /api/v1/access-logs, /support-grants/{id}/access-log, /exports; /audit access tab
- **Acceptance tests:** T-SEC-18, SCY-03
- **External dependencies and risk:** Counsel on ip/ua retention inside the chain for 400 d
- **Documented in:** [SECURITY_DESIGN.md](../SECURITY_DESIGN.md)

#### SEC-B21-07: Evidence export and customer data ownership

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P7 exports; P8 tenant_data
- **Capability status:** PLANNED(P8)
- **Gap:** CSV exports only; no tenant data export, ownership statement or blocked-profile rule.
- **Solution:** export_jobs kind tenant_data (full|metadata|evidence) with [R]: 1 running and 1 full per 7 d, file 7 d, signed manifest; scope rechecked at run and download; company admins may export in blocked and closing profiles (D-227).
- **Where (components, DB, API, UI):** worker export queue; app.export_jobs; POST /api/v1/exports, /exports/{id}/access; /settings/data, /exports
- **Acceptance tests:** T-SAAS-35, T-SAAS-36, ISO-14
- **External dependencies and risk:** Legal retention text; large exports on small hosts, size-capped
- **Documented in:** [SECURITY_DESIGN.md](../SECURITY_DESIGN.md)

#### SEC-B21-08: Compliance review checklist: GDPR, DPDP, US states and other jurisdictions

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P2 file; P8 pages
- **Capability status:** PLANNED(P2)
- **Gap:** Named laws only; no generated checklist, summary view or claim guard.
- **Solution:** SECURITY_DESIGN section 'Data residency and compliance checklist (not legal advice)' generated from jurisdictions.yaml (GDPR, UK, DPDP, CERT-In, EU AI Act, US states, UAE, Uganda); compliance summary page; UAE blocked; no claim.
- **Where (components, DB, API, UI):** contracts/jurisdictions.yaml, docs; no table; GET /api/v1/compliance/summary, /admin/v1/compliance/jurisdictions; /settings/company
- **Acceptance tests:** T-SEC-47, T-SCL-55
- **External dependencies and risk:** Counsel review per country; legal facts incomplete (RK-38)
- **Documented in:** [SECURITY_DESIGN.md](../SECURITY_DESIGN.md)

## B22 Reliability and observability

#### SEC-B22-01: Edge, recorder, camera and stream health

- **Status in first plan:** COVERED
- **Phase:** P3-P5 core (● core gate of this phase)
- **Capability status:** PLANNED(P4)
- **Gap:** None; coalesced writes and stale-as-unknown rules made explicit.
- **Solution:** Pure status derivation with reason, since and freshness; agent posts 5 s, DB writes changed or > 60 s old rows; node down only at > 60 s and failing forwards; UI shows Unknown after 60 s without SSE; status_transitions history.
- **Where (components, DB, API, UI):** domain/status.py, sweeper; stream_runtime, status_transitions; /api/v1/cameras/{id}, /edges/{id}, /cameras/{id}/status-history; StatusBadge
- **Acceptance tests:** T-SEC-48, T-EVT-02, T-EVT-03, AC-20
- **External dependencies and risk:** None; false online if a stale rule is skipped (RK-18)
- **Documented in:** [OBSERVABILITY_AND_DISASTER_RECOVERY.md](../OBSERVABILITY_AND_DISASTER_RECOVERY.md)

#### SEC-B22-02: Media gateway, AI worker, database and storage health

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P8 completion
- **Capability status:** PLANNED(P8)
- **Gap:** Only readyz and worker heartbeats.
- **Solution:** ops.component_heartbeats for every instance; synthetic probes: hook self-test, S3 put/get on a probe prefix (lifecycle expiry), SMTP NOOP, PG; AI fresh = last_seen <= 45 s and frame_age <= 15 s; stale = unknown.
- **Where (components, DB, API, UI):** workers, agents, health aggregator; ops.component_heartbeats, platform.ai_workers; GET /admin/v1/system/health, /readyz; admin /system
- **Acceptance tests:** T-SEC-48, T-SCL-51, OPS-02
- **External dependencies and risk:** None; probe cost small; storage outage must degrade evidence only
- **Documented in:** [OBSERVABILITY_AND_DISASTER_RECOVERY.md](../OBSERVABILITY_AND_DISASTER_RECOVERY.md)

#### OPS-B22-N: Notification delivery health and dead-letter visibility

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P7 deliveries; P8 metrics and alerts
- **Capability status:** PLANNED(P7)
- **Gap:** Only a queue-usage metric existed.
- **Solution:** Delivery metrics by channel and outcome, circuit state, oldest queued age and dead count; accepted is not delivered; tenant DeliveryLog with retry; admin provider page with counts only; alert rules on dead and lag.
- **Where (components, DB, API, UI):** worker metrics, notify engine; notification_deliveries, notification_attempts; /api/v1/notification-deliveries, /admin/v1/notification-providers
- **Acceptance tests:** T-EVT-44, T-EVT-48, NOT-04
- **External dependencies and risk:** SMTP provider; critical alert accepted but not delivered (RK-31)
- **Documented in:** [OBSERVABILITY_AND_DISASTER_RECOVERY.md](../OBSERVABILITY_AND_DISASTER_RECOVERY.md)

#### SEC-B22-03: Structured logs, metrics, tracing, SLIs and alerts (incl. 20 monitoring)

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P1 core logs; P8 rules; P11a stack (● core gate of this phase)
- **Capability status:** PLANNED(P1); CLOUD-DEPENDENT(P11a)
- **Gap:** JSON logs and alert sketch; no SLOs, rule tests, trace path or monitoring stack.
- **Solution:** JSON logs redacted, with correlation_id from P1; /metrics without tenant labels; OTel no-op unless endpoint set; SLI table and alert rules with promtool tests (P8); P11a stack Prometheus, Alertmanager, OTel, VictoriaLogs, Jaeger.
- **Where (components, DB, API, UI):** core/logging, core/metrics, core/otel.py, infrastructure/monitoring; no table; /metrics (private bind); no UI
- **Acceptance tests:** T-SEC-37, T-SEC-49, OPS-04
- **External dependencies and risk:** Monitoring VM and on-call owner; no collectors on this PC (RAM)
- **Documented in:** [OBSERVABILITY_AND_DISASTER_RECOVERY.md](../OBSERVABILITY_AND_DISASTER_RECOVERY.md)

#### SEC-B22-04: Reconnection and circuit breakers

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P3 edge WS; P4 core media; P8 breakers (● core gate of this phase)
- **Capability status:** PLANNED(P4)
- **Gap:** Recorder circuit and WS backoff only; one 60 s cap broke the 30 s recovery gate; no SMTP or store breaker.
- **Solution:** Backoff by cause: transport cap 8 s plus staggered retry on network change, admission denial cap 60 s, WS 10 s then 60 s; redial guard deletes dead paths <= 3 s; one Breaker class for SMTP, object store and providers.
- **Where (components, DB, API, UI):** edge pump, edge WS client, cloud supervisor, core/breaker.py; no table; no API; degraded banner
- **Acceptance tests:** T-MEDIA-05, T-EDGE-38, T-SEC-50, T-MEDIA-50
- **External dependencies and risk:** Real recorders; MediaMTX source retry can lock out a recorder (RK-51)
- **Documented in:** [OBSERVABILITY_AND_DISASTER_RECOVERY.md](../OBSERVABILITY_AND_DISASTER_RECOVERY.md)

#### SEC-B22-05: Job retries and dead-letter handling

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P8 completion
- **Capability status:** PLANNED(P8)
- **Gap:** Dead state existed; no inspection, retry, discard or alert.
- **Solution:** jobs.jobs keeps error_class, dead_at and resolution; admin list, retry and discard only via definers jobs.admin_list, admin_retry, admin_discard (no payload), audited; DeadJobs alert; handlers idempotent; AI spool poison rule.
- **Where (components, DB, API, UI):** jobs runtime, platform app; jobs.jobs; GET /admin/v1/system/jobs, POST /admin/v1/system/jobs/{job_id}/{retry|discard}; admin /system jobs
- **Acceptance tests:** T-SEC-51, OPS-03
- **External dependencies and risk:** None; retrying a non-idempotent job (handlers must be idempotent)
- **Documented in:** [OBSERVABILITY_AND_DISASTER_RECOVERY.md](../OBSERVABILITY_AND_DISASTER_RECOVERY.md)

#### SEC-B22-07: Incident diagnostics, correlation ids and client error reporting

- **Status in first plan:** MISSING
- **Phase:** P1 ids; P8 lookup and client reports; P11a incidents
- **Capability status:** PLANNED(P8)
- **Gap:** request_id on API only; no cross-component trace, client error reports or incident record.
- **Solution:** request_id and correlation_id carried through API, outbox, jobs, agents; correlation lookup API; ops.error_groups; POST /api/v1/client-reports (header-only CSRF, insert-only); error cards show request id; incident record P11a.
- **Where (components, DB, API, UI):** middleware, jobs, agents, api-client; ops.error_groups, platform.security_incidents (P11a); /admin/v1/diagnostics/correlation/{request_id}
- **Acceptance tests:** T-SEC-52, T-FE-42, T-SAAS-41, OPS-04
- **External dependencies and risk:** None; diagnostics must never expose video or credentials
- **Documented in:** [OBSERVABILITY_AND_DISASTER_RECOVERY.md](../OBSERVABILITY_AND_DISASTER_RECOVERY.md)

## B23 Database architecture

#### DB-B23.01: Tenants, companies and sites

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P1-P2 core (● core gate of this phase)
- **Capability status:** PLANNED(P2)
- **Gap:** Company level implicit; no home region, service profile or site country.
- **Solution:** platform.tenants (home_region immutable, service_profile, suspend_mode orthogonal to closure); app.companies with partial unique default; app.sites with company_id NOT NULL composite FK, country, subdivision, timezone.
- **Where (components, DB, API, UI):** migrations 0003, 0005; platform.tenants, app.companies, app.sites; /api/v1/company, /sites; /settings/company, /sites
- **Acceptance tests:** T-SAAS-03, T-SCL-22, TEN-01
- **External dependencies and risk:** None; second company untested until P10
- **Documented in:** [DATABASE_SCHEMA.md](../DATABASE_SCHEMA.md)

#### DB-B23.02: Users, roles, permissions, memberships and invitations

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P1-P3 core; P8 custom roles (● core gate of this phase)
- **Capability status:** PLANNED(P2)
- **Gap:** Site scope only; no camera scope tables, delegable flag or custom roles.
- **Solution:** identity.users; memberships (scope_mode, status); invitations; catalog.roles, permissions (level, delegable), role_permissions; membership_sites, _cameras, _camera_groups (access-group FK); custom_roles P8.
- **Where (components, DB, API, UI):** migrations 0002, 0003, 0005, 0008, 0020; identity.*, catalog.roles/permissions; /api/v1/users, /invitations, /roles; /users, /roles
- **Acceptance tests:** T-SAAS-10, T-SAAS-11, ISO-06, ISO-07, ISO-18
- **External dependencies and risk:** None; role escalation through custom roles (FK to delegable keys)
- **Documented in:** [DATABASE_SCHEMA.md](../DATABASE_SCHEMA.md)

#### DB-B23.03: Plans, subscriptions, entitlements and usage metrics

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P1-P2 core; P5 and P7 completion (● core gate of this phase)
- **Capability status:** PLANNED(P2)
- **Gap:** Subscription and entitlements only; billing, prices, usage and invoices cut.
- **Solution:** catalog.features, plans, plan_versions, plan_entitlements, plan_prices; billing.subscriptions, subscription_items, subscription_changes, entitlement_overrides, usage_counters, usage_metrics, usage_checkpoints, usage_alerts.
- **Where (components, DB, API, UI):** migrations 0002, 0006, 0014, 0017; catalog.*, billing.* incl. invoices and payments; /api/v1/subscription*, /usage/*; /billing
- **Acceptance tests:** T-SAAS-12, T-SAAS-13, T-SAAS-27, T-SAAS-46
- **External dependencies and risk:** None; usage write load at scale (batched statements)
- **Documented in:** [DATABASE_SCHEMA.md](../DATABASE_SCHEMA.md)

#### DB-B23.04: Edge devices, pairing tokens, recorders, compatibility, channels, streams, sessions

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P3-P4 core; P5 completion (● core gate of this phase)
- **Capability status:** PLANNED(P3)
- **Gap:** UNIQUE(edge,host,port) recorders; no channel_key rule, test runs or region-bound assignments.
- **Solution:** edge_devices, keys, pairing tokens; recorders device_uid per site, nullable edge; channel_key partial UNIQUE on live rows (no revival); stream_assignments region FKs; stream and viewer sessions; recorder_test_runs append-only.
- **Where (components, DB, API, UI):** migrations 0007-0009, 0014; app.edge_*, recorders, camera_channels, streams, stream_*, viewer_sessions, catalog.recorder_*; edge and camera routes
- **Acceptance tests:** T-EDGE-60, T-EDGE-47, T-EVT-01, T-SEC-07, ISO-17
- **External dependencies and risk:** None; recorder serial change on swap creates new cameras
- **Documented in:** [DATABASE_SCHEMA.md](../DATABASE_SCHEMA.md)

#### DB-B23.05: AI modules, model versions, configurations, zones and rules

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P6 core (● core gate of this phase)
- **Capability status:** PLANNED(P6)
- **Gap:** One config per camera, rule_id = configuration id, no versions or revisions.
- **Solution:** catalog.ai_modules, ai_module_versions, ai_models, ai_model_versions, ai_evaluations; app.ai_configurations, ai_zones, ai_rules, immutable ai_config_revisions, leases, runtime; tenant_ai_modules with ai_use consent FK.
- **Where (components, DB, API, UI):** migration 0011; catalog.ai_*, app.ai_*, platform.ai_workers, ai_rollouts; /api/v1/ai/*, /cameras/{id}/ai-layout; /ai, /cameras/[id]/ai
- **Acceptance tests:** T-AI-01, T-AI-17, T-AI-19, T-AI-20, AIM-01, AIM-07
- **External dependencies and risk:** None; seed and worker evaluator drift (contract test)
- **Documented in:** [DATABASE_SCHEMA.md](../DATABASE_SCHEMA.md)

#### DB-B23.06: Events, evidence, snapshots, video clips, recordings and retention policies

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P6 core; P7 completion; P10 recordings (● core gate of this phase)
- **Capability status:** PLANNED(P6); DEFERRED(P10)
- **Gap:** Events and snapshots existed; no rule link, evidence link table, recordings or caps.
- **Solution:** app.events (source_key unique, rule_id -> ai_rules), append-only event_actions, event_evidence links, snapshots and video_clips as own queues; retention_policies + catalog.retention_caps; recording_configs, segments, days in P10.
- **Where (components, DB, API, UI):** migrations 0010, 0012, 0015, 0024; app.events, snapshots, video_clips, retention_policies, recording_*; /events, /evidence, /recordings
- **Acceptance tests:** T-EVT-17, T-EVT-18, T-MEDIA-43, EVN-01, RCD-03
- **External dependencies and risk:** None; events table growth (partition at 30M rows, P11b)
- **Documented in:** [DATABASE_SCHEMA.md](../DATABASE_SCHEMA.md)

#### DB-B23.07: Notifications, notification preferences and delivery attempts

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P7 core inbox; P7 completion engine; P9 push (● core gate of this phase)
- **Capability status:** PLANNED(P7)
- **Gap:** Inbox and email adapter only; no preferences, rules, escalation or attempt log.
- **Solution:** app.notifications inbox (0013, end of M1 chain); 0016 settings, preferences, rules with targets, steps, recipients, escalations and deliveries as own queues, attempts; platform.notification_providers by secret_ref; push table P9.
- **Where (components, DB, API, UI):** migrations 0013, 0016, P9; app.notification_*, platform.notification_providers; /api/v1/notifications, /notification-*; /notifications
- **Acceptance tests:** T-EVT-30, T-EVT-38, T-EVT-44, NOT-03, NOT-04
- **External dependencies and risk:** None; alert fatigue (cooldown, storm guard)
- **Documented in:** [DATABASE_SCHEMA.md](../DATABASE_SCHEMA.md)

#### DB-B23.08: Support tickets and support grants

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P7 tickets; P8 grants and ref open
- **Capability status:** PLANNED(P7)
- **Gap:** Grants only; no tickets, typed refs or camera rows (array without FK).
- **Solution:** app.support_tickets, support_ticket_messages (visibility), support_ticket_refs (typed, per-kind permission) in 0018; support_grants (ticket NOT NULL, cross_border consent FK) and support_grant_cameras (1-16) in 0019; TS policies.
- **Where (components, DB, API, UI):** migrations 0018, 0019; app.support_*; /api/v1/support-tickets, /support-grants, /admin/v1/support-*; /support
- **Acceptance tests:** T-SAAS-30, T-SAAS-31, T-SAAS-32, ADM-03, ADM-04
- **External dependencies and risk:** Support staffing; secrets pasted into tickets (warning, no upload)
- **Documented in:** [DATABASE_SCHEMA.md](../DATABASE_SCHEMA.md)

#### DB-B23.09: Relationships, foreign keys, indexes and unique constraints

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P0 design; P1 core (● core gate of this phase)
- **Capability status:** PLANNED(P1)
- **Gap:** Keys existed without composite rule, ON DELETE policy or ER coverage.
- **Solution:** STD PK (tenant_id,id); composite fk/fk3 FKs; ON DELETE NO ACTION default, CASCADE only for pure children, schedules NO ACTION; tenant-leading uniques with allowlist; keyset indexes; no pg_trgm under RLS; 6 ER diagrams.
- **Where (components, DB, API, UI):** migration_utils, expected_catalog.py; all tables; no API; DATABASE_SCHEMA.md generated
- **Acceptance tests:** T-SCL-52, ISO-01, TEN-01
- **External dependencies and risk:** None; site_id drift prevented by fk3 parents
- **Documented in:** [DATABASE_SCHEMA.md](../DATABASE_SCHEMA.md)

#### DB-B23.10: Migrations

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P0 map; P1 core tooling (● core gate of this phase)
- **Capability status:** PLANNED(P1)
- **Gap:** 0001-0014 in critic order; no expand/contract lint or numbering rule.
- **Solution:** One linear chain 0001-0026 (0001-0013 = M1 chain); expand, contract or data headers linted; contract at least 1 release and 7 d later; no down-migration; gate = upgrade from empty, alembic check, catalog meta-test.
- **Where (components, DB, API, UI):** backend/migrations, tools/migration_lint.py; all tables; no API; no UI
- **Acceptance tests:** T-SEC-38, T-SCL-52, ISO-01
- **External dependencies and risk:** None; packages landing out of order need renumbering before commit
- **Documented in:** [DATABASE_SCHEMA.md](../DATABASE_SCHEMA.md)

#### DB-B23.11: Deletion behaviour and data retention

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P1 helper; P7 expiry; P8 purge (● core gate of this phase)
- **Capability status:** PLANNED(P1)
- **Gap:** No erasure class per table, eraser principal, purge order or retention schedule.
- **Solution:** Each table classed delete|anonymise|retain in expected_catalog.py (unlisted = CI failure); erase_select/erase_delete TO app_eraser; soft delete for sites, recorders, channels; per-table retention jobs; purge child to parent.
- **Where (components, DB, API, UI):** RLS helpers, worker prune and erasure jobs; all tenant tables, tenant_purges, replay_ledger; /company/closure; no UI
- **Acceptance tests:** TEN-06, T-SAAS-38, T-SCL-24
- **External dependencies and risk:** None; wrong retention or mass deletion (RK-22)
- **Documented in:** [DATABASE_SCHEMA.md](../DATABASE_SCHEMA.md)

#### DB-B23.12: No unnecessary tables without a clear use case

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P0
- **Capability status:** PLANNED(P0)
- **Gap:** Original carried redundant stores for usage, health samples, exports and preferences.
- **Solution:** 13 tables removed (D-075) and 36 rejected designs mapped to replacements; each new table states why_new; dead-name check fails on rejected names in GAP_MATRIX and API catalogue.
- **Where (components, DB, API, UI):** DATABASE_SCHEMA rejected list, tests/repo; db rejected list; api catalogue; no UI
- **Acceptance tests:** T-SCL-52, GAP_MATRIX dead-name check
- **External dependencies and risk:** None; a later feature may need a table, added by its own migration
- **Documented in:** [DATABASE_SCHEMA.md](../DATABASE_SCHEMA.md)

## B24 API specifications

#### API-B24.01: Per-endpoint spec: method, schemas, auth, authz, ownership, errors, limits, audit, tests

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P1 core tool; frozen per phase (● core gate of this phase)
- **Capability status:** PLANNED(P1)
- **Gap:** API list lacked rate limit, audit, ownership, core flag and test columns; billing and admin areas thin.
- **Solution:** contracts/api_catalogue.yaml is the only source: method, path, request, response, x-permission, own, rl, audit key, x-core, x-reauth, x-profile, x-secret-response, tests; OpenAPI per app generated; drift test against DDL.
- **Where (components, DB, API, UI):** contracts, codegen; no table; openapi/{tenant,platform}.json, all 4 prefixes; docs/API_SPECIFICATION.md
- **Acceptance tests:** T-FE-01, test_api_catalogue_drift, T-SEC-17
- **External dependencies and risk:** None; catalogue drift caught by drift and WP-path tests
- **Documented in:** [API_SPECIFICATION.md](../API_SPECIFICATION.md)

#### API-B24.02: Authentication, authorization and tenant ownership per API surface

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P1-P2 core (● core gate of this phase)
- **Capability status:** PLANNED(P2)
- **Gap:** Auth schemes existed; no ownership codes, check order or ban on tenant_id in bodies.
- **Solution:** Prefixes /api, /edge, /internal, /admin each own app, DB role, host and scheme; ownership codes (T, S, C, C+, R, D, N, W, P, G); check order ends in byte-identical 404 for foreign or out-of-scope ids; no tenant_id in requests.
- **Where (components, DB, API, UI):** apps api, internal, platform; RLS context; all routes; api-client
- **Acceptance tests:** T-SEC-05, T-SEC-06, ISO-02, ISO-03, ISO-04, ISO-05
- **External dependencies and risk:** None; a missed scope check is an existence oracle (RK-04)
- **Documented in:** [API_SPECIFICATION.md](../API_SPECIFICATION.md)

#### API-B24.03: Validation, error codes, idempotency, concurrency and paging

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P1 core; P2 idempotency (● core gate of this phase)
- **Capability status:** PLANNED(P1)
- **Gap:** Codes existed without enum, UI map, secret-safe idempotency or cursor binding.
- **Solution:** RFC 9457 with codes from contracts/errors.py, extra fields forbidden; Idempotency-Key stored 24 h, x-secret-response keeps only status and id (409 already_used); If-Match row_version (412, 428); HMAC cursor bound to filter.
- **Where (components, DB, API, UI):** contracts/errors.py, http layer; app.idempotency_keys, platform.idempotency_keys; all routes; mapApiError
- **Acceptance tests:** T-FE-44, T-SEC-57
- **External dependencies and risk:** None; new code without UI mapping fails the build
- **Documented in:** [API_SPECIFICATION.md](../API_SPECIFICATION.md)

#### API-B24.04: Customer onboarding, tenancy and user APIs

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P2 core; P3 onboarding page; invitations full (● core gate of this phase)
- **Capability status:** PLANNED(P2)
- **Gap:** Register took a password; no region, legal documents, onboarding state or scope APIs.
- **Solution:** POST /auth/register (no password) and /register/complete; GET /regions, /legal/documents; GET /onboarding/state computed from data with block codes; /sites, /users/{id}/scope, /invitations [R], /consents; uniform 202 responses.
- **Where (components, DB, API, UI):** modules identity, tenancy, onboarding; registration_requests, tenants, sites, memberships; /api/v1/auth/*, /onboarding/*, /sites, /users; /register
- **Acceptance tests:** T-SAAS-04, T-SAAS-05, T-SAAS-07, T-SEC-53
- **External dependencies and risk:** SMTP for real mail; account pre-hijacking (password only at completion)
- **Documented in:** [API_SPECIFICATION.md](../API_SPECIFICATION.md)

#### API-B24.05: Edge pairing, recorder, camera and streaming APIs

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P3-P4 core; P5 completion (● core gate of this phase)
- **Capability status:** PLANNED(P3)
- **Gap:** Pairing and live existed; command, relocation, scope-filtered camera and media-node APIs missing.
- **Solution:** Pairing codes and confirm (secret once), /edge/v1/pairing/{start,prove,poll}, oauth/token, ws, desired; /recorders and /cameras (DELETE core) with AccessScope; viewer-sessions create/renew/delete; internal media sync and status.
- **Where (components, DB, API, UI):** modules edge, gateway, recorders, cameras, live; app.edge_*, recorders, camera_channels, viewer_sessions; /api/v1, /edge/v1, /internal/v1/media/*
- **Acceptance tests:** T-EDGE-21, T-EDGE-63, T-MEDIA-06, T-MEDIA-14, T-EVT-09
- **External dependencies and risk:** Real recorders for L2; edge protocol N and N-1 compatibility (golden transcripts)
- **Documented in:** [API_SPECIFICATION.md](../API_SPECIFICATION.md)

#### API-B24.06: AI, events, evidence and notification APIs incl. internal worker APIs

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P6 core; P7 core list and inbox; P7 completion (● core gate of this phase)
- **Capability status:** PLANNED(P6)
- **Gap:** Single config API; no layout save, lease fencing, evidence slots or export kinds.
- **Solution:** /ai/modules, PUT /cameras/{id}/ai-layout (If-Match, atomic, revision); internal ai leases claim, renew, release, events (fence rule), runtime, frames; /internal/v1/evidence/slots; /events, /evidence/*, /exports, /notifications.
- **Where (components, DB, API, UI):** modules ai, events, evidence, notifications, exports; app.ai_*, events, snapshots, export_jobs; /api/v1, /internal/v1/ai/*; /ai, /events
- **Acceptance tests:** T-AI-01, T-AI-09, T-AI-31, T-EVT-17, T-MEDIA-44
- **External dependencies and risk:** None; stale-fence events after a partition are rejected (T-AI-45)
- **Documented in:** [API_SPECIFICATION.md](../API_SPECIFICATION.md)

#### API-B24.07: Subscription, usage and Super Admin APIs

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P2 core (admin auth, tenants, suspend); P5-P8 (● core gate of this phase)
- **Capability status:** PLANNED(P2)
- **Gap:** Plans and tenants only; changes, invoices, usage, costs, capacity, system and admin activation missing.
- **Solution:** /subscription, /plans, /entitlements, /subscription/changes(/preview), /invoices, /payments, /usage/*; /admin/v1 tenants, plans, subscription-changes, invoices, usage, costs, media-nodes, capacity, system/*, admin activation.
- **Where (components, DB, API, UI):** modules billing, usage; platform app; billing.*, platform.*; /api/v1 billing routes, /admin/v1/*; /billing, admin app
- **Acceptance tests:** T-SAAS-13, T-SAAS-15, T-SAAS-29, T-SEC-54, T-FE-37
- **External dependencies and risk:** Payment provider (P10); admin reading private columns (column allowlist)
- **Documented in:** [API_SPECIFICATION.md](../API_SPECIFICATION.md)

## B25 Frontend applications

#### FE-B2-1: Login, registration, verification, reset, invitation and account recovery pages

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P2 core; P8 recovery (● core gate of this phase)
- **Capability status:** PLANNED(P2)
- **Gap:** Routes existed; region choice, document acceptance, expired token and recovery flows undefined.
- **Solution:** /register collects country, subdivision, home_region (GET /regions) and accepted documents; password and name only at /register/complete; uniform messages; /accept-invite; /account-recovery and cancel pages in P8.
- **Where (components, DB, API, UI):** features/auth; no table; /api/v1/auth/*, GET /api/v1/public/config; /login, /register, /verify-email, /reset-password, /accept-invite
- **Acceptance tests:** T-FE-08, T-SAAS-04, T-SAAS-05, TEN-02
- **External dependencies and risk:** SMTP sender for real mail; enumeration via timing (uniform 202)
- **Documented in:** [FRONTEND_ARCHITECTURE.md](../FRONTEND_ARCHITECTURE.md)

#### FE-B2-2: Onboarding wizard from signup to live video and AI

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P2 API; P3 core page (● core gate of this phase)
- **Capability status:** SIMULATED-ONLY(P3)
- **Gap:** 11 steps named; no state machine, resume or block reasons.
- **Solution:** Wizard renders server-computed steps from GET /onboarding/state with blocked(code); PATCH stores only dismissed, skipped and site_id; edge step completes on first pairing start; live step needs status live and a decoded frame.
- **Where (components, DB, API, UI):** features/onboarding, tenancy module; app.companies onboarding columns; GET /api/v1/onboarding/state, PATCH /api/v1/onboarding; /onboarding
- **Acceptance tests:** T-FE-09, T-SAAS-07, TEN-03
- **External dependencies and risk:** None; state computation must stay < 100 ms (counts only)
- **Documented in:** [FRONTEND_ARCHITECTURE.md](../FRONTEND_ARCHITECTURE.md)

#### FE-B25-7: Company settings, sites, data export and closure pages

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P2 core sites; P6 consents; P8 data and closure (● core gate of this phase)
- **Capability status:** PLANNED(P2)
- **Gap:** No site-delete safeguards, region display, consent tab, data export or closure flow.
- **Solution:** SiteForm with IANA timezone, country prefilled, subdivision; delete [R], 409 lists edges, recorders, cameras; region read-only; consents tab; /settings/data: tenant_data export, closure with typed ref, [R], cooling-off, cancel.
- **Where (components, DB, API, UI):** features/company, sites, data; no table; /api/v1/company, /sites, /consents, /exports, /company/closure; /settings/company, /sites, /settings/data
- **Acceptance tests:** T-FE-10, T-FE-34, T-SAAS-37
- **External dependencies and risk:** Legal retention text; accidental closure (typed ref, [R], cooling-off)
- **Documented in:** [FRONTEND_ARCHITECTURE.md](../FRONTEND_ARCHITECTURE.md)

#### FE-B25-8: Edge management and recorder management pages

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P3 core; P5 sealed entry; P8 update and installer (● core gate of this phase)
- **Capability status:** SIMULATED-ONLY(P3)
- **Gap:** Command progress, pairing expiry, channel viewability and needs_reentry UX unspecified.
- **Solution:** Edge tabs status, recorders, commands, diagnostics, logs, version; pairing dialog with countdown and 6-digit match; installer CapabilityNotice until P8; DiscoverPanel, ManualForm, ChannelTable, CompatBadge; sealed form P5.
- **Where (components, DB, API, UI):** features/edge, recorders; no table; /api/v1/edges*, /edge-pairings*, /recorders*; /edge, /edge/[id], /edge/pair, /recorders, /recorders/[id]
- **Acceptance tests:** T-FE-11, T-FE-12, AC-04
- **External dependencies and risk:** Windows PC and real recorders for L2; code typed for the wrong device
- **Documented in:** [FRONTEND_ARCHITECTURE.md](../FRONTEND_ARCHITECTURE.md)

#### FE-B10-1: Camera management pages

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P4 list core; P5 core detail and remove; P5 completion (● core gate of this phase)
- **Capability status:** SIMULATED-ONLY(P5)
- **Gap:** Fields, filters, bulk actions and schedules tab were not defined.
- **Solution:** CameraTable with section 10 fields as {value, source, as_of}; URL filters and facets; groups; schedules tab; BulkBar with per-row result; remove dialog lists side effects (scope rows, rule targets, AI paused).
- **Where (components, DB, API, UI):** features/cameras; no table; /api/v1/cameras*, /camera-groups*, /schedules; /cameras, /cameras/[id], /camera-groups, /settings/schedules
- **Acceptance tests:** T-FE-13, T-EVT-10, T-EVT-12, CAM-02
- **External dependencies and risk:** None; bulk partial failure shown per row
- **Documented in:** [FRONTEND_ARCHITECTURE.md](../FRONTEND_ARCHITECTURE.md)

#### FE-B10-2: Live monitoring: single view, grid, renewal, fallback and quality stats

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P4 core single view; G4-full grid and stats (● core gate of this phase)
- **Capability status:** SIMULATED-ONLY(P4)
- **Gap:** Caps fixed at 16; fixed 8 s join timeout; no client QoE, IP-change or revoke state.
- **Solution:** WhepClient with timeout max(8 s, gop_ms+3 s), make-before-break renewal, no HLS fallback while ICE flows; Unknown after 60 s stale; 'not confirmed by media node' after 60 s; grid 1/4/9/16 by deviceMemory and stats in G4-full.
- **Where (components, DB, API, UI):** packages/player, features/live; viewer_sessions.qoe; /viewer-sessions*, /viewer-sessions/{id}/stats; /live, /live/[id]
- **Acceptance tests:** T-FE-14, T-FE-15, T-FE-16, T-FE-17, T-MEDIA-08
- **External dependencies and risk:** Low RAM here (gate uses 4 tiles); iOS WHEP unverified until P9
- **Documented in:** [FRONTEND_ARCHITECTURE.md](../FRONTEND_ARCHITECTURE.md)

#### FE-B11-1: AI modules catalogue and zone and rule editor pages

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P6 core; line and entry/exit P6 completion (● core gate of this phase)
- **Capability status:** PLANNED(P6)
- **Gap:** Polygon draw only; no card states, line tool, rule form, conflict or aspect-ratio handling.
- **Solution:** ModuleCatalog cards (no controls when planned or unavailable); /cameras/[id]/ai: SVG in DAR viewBox, polygons, 8 colour tokens with dash, undo, If-Match merge, RuleForm; line tool only if ui_capabilities lists it.
- **Where (components, DB, API, UI):** features/ai, packages/zone-editor; no table; GET /api/v1/ai/modules, PUT /cameras/{id}/ai-layout; /ai, /cameras/[id]/ai
- **Acceptance tests:** T-FE-18, T-FE-19, T-FE-20, T-FE-21, T-FE-22, AIM-04
- **External dependencies and risk:** None; editor and worker direction mismatch (shared vectors)
- **Documented in:** [FRONTEND_ARCHITECTURE.md](../FRONTEND_ARCHITECTURE.md)

#### FE-B14-1: Events and alerts pages: list, detail, inbox, preferences, rules, deliveries

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P7 core list and inbox; P7 completion; push P9 (● core gate of this phase)
- **Capability status:** PLANNED(P7)
- **Gap:** Routes only; no filter model, bell, landing, preference matrix, escalation or delivery UI.
- **Solution:** /events with URL filters and virtual rows; detail with zones of its revision and ActionTimeline; bell, inbox, coalesced toasts, /n/[id]; ack and resolve P7 full; PreferenceMatrix, alert rules, DeliveryLog; push card Planned.
- **Where (components, DB, API, UI):** features/events, notifications; no table; /api/v1/events*, /notifications*, /me/notification-preferences, /notification-rules; /events, /notifications
- **Acceptance tests:** T-FE-23, T-FE-24, T-FE-25, T-EVT-30, AC-16
- **External dependencies and risk:** Browser push services (P9); alert storms (one toast per 5 s plus counter)
- **Documented in:** [FRONTEND_ARCHITECTURE.md](../FRONTEND_ARCHITECTURE.md)

#### FE-B16-1: Evidence page: secure preview, signed download, delete and export

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P6 core preview in event detail; P7 gallery
- **Capability status:** PLANNED(P7)
- **Gap:** Route only; expiry, partial clip and permission states undefined.
- **Solution:** Gallery fetches a fresh access URL per open (no URL lists), lightbox, partial and expired tiles, 'No evidence access' placeholder for viewers, delete with typed confirm and [R], export via /exports; integrity badge.
- **Where (components, DB, API, UI):** features/evidence; no table; /api/v1/evidence*, /evidence/access-batch, /exports; /evidence, /events/[id]
- **Acceptance tests:** T-FE-28, T-MEDIA-44, ISO-13
- **External dependencies and risk:** None; presigned URL sharing window 5 min (accepted)
- **Documented in:** [FRONTEND_ARCHITECTURE.md](../FRONTEND_ARCHITECTURE.md)

#### FE-B9-1: Recording playback, settings and local NVR versus cloud recording distinction

- **Status in first plan:** MISSING
- **Phase:** P5 three panels; P10 timeline and settings
- **Capability status:** PLANNED(P5); DEFERRED(P10)
- **Gap:** No recording UI; the plan never separated recorder recording from cloud recording.
- **Solution:** Camera page shows three panels: recorder local recording ('Reported by recorder'), event clips, continuous cloud recording; /recordings timeline, gaps, playback and range export, and per-camera settings with estimate only in P10.
- **Where (components, DB, API, UI):** features/recordings, cameras; recording_configs (P10); /cameras/{id}/recording, /recordings/*, playback-sessions; /cameras/[id], /recordings
- **Acceptance tests:** T-FE-29, T-MEDIA-22, RCD-01, RCD-05
- **External dependencies and risk:** Validated recorder models for NVR facts; customer assumes we control NVR schedule
- **Documented in:** [FRONTEND_ARCHITECTURE.md](../FRONTEND_ARCHITECTURE.md)

#### FE-B25-10: Reports page

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P7 completion
- **Capability status:** PLANNED(P7)
- **Gap:** No parameters, timezone, coverage rule or empty state.
- **Solution:** Report cards events_summary, camera_uptime, ai_activity and usage from camera_daily_stats; ranges in site timezone; CSV via export_jobs kind report with UTC and local columns; 'Insufficient data' below 90 % coverage.
- **Where (components, DB, API, UI):** features/reports; app.camera_daily_stats; GET /api/v1/reports/{report_key}, /exports; /reports
- **Acceptance tests:** T-FE-30, T-EVT-46, T-EVT-47, RPT-01
- **External dependencies and risk:** None; unknown (our fault) excluded and shown as coverage
- **Documented in:** [FRONTEND_ARCHITECTURE.md](../FRONTEND_ARCHITECTURE.md)

#### FE-B3-1: Users and roles pages with tenant, site and camera scope

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P2 completion; P5 cameras mode; P8 custom roles
- **Capability status:** PLANNED(P2)
- **Gap:** Site scope only; no camera scope picker, effective-access preview or custom role editor.
- **Solution:** ScopePicker all/sites/cameras with access groups (cameras mode P5); effective-access preview; read-only role matrix; custom role editor P8 with scope_incompatible; ReauthDialog on member, role and scope writes; last_admin guard.
- **Where (components, DB, API, UI):** features/users; no table; /api/v1/users*, /invitations, /roles, /users/{id}/effective-access; /users, /roles
- **Acceptance tests:** T-FE-31, T-SAAS-10, T-SAAS-11
- **External dependencies and risk:** None; camera picker empty before P5 (enabled when cameras exist)
- **Documented in:** [FRONTEND_ARCHITECTURE.md](../FRONTEND_ARCHITECTURE.md)

#### FE-B2-4: Support pages: tickets, shared references, grant approval

- **Status in first plan:** MISSING
- **Phase:** P7 completion; P8 grants
- **Capability status:** PLANNED(P7)
- **Gap:** No ticket UI or data.
- **Solution:** /support list, new ticket (category, priority, shared refs to camera, event, diagnostic, log bundle, export), thread, status; no file upload, secret-paste warning; /settings/support-access grant approval and revoke (P8).
- **Where (components, DB, API, UI):** features/support; app.support_tickets, support_ticket_refs; /api/v1/support-tickets*, /support-grants*; /support, /support/new, /support/[id]
- **Acceptance tests:** T-FE-35, T-FE-36, T-SAAS-30, T-SAAS-31
- **External dependencies and risk:** Support staffing and SLA; social engineering around grants (ticket and staff shown)
- **Documented in:** [FRONTEND_ARCHITECTURE.md](../FRONTEND_ARCHITECTURE.md)

#### FE-B25-11: Admin: customer management, subscription management, platform overview

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P2 full (WP 2.5); P5 overview; P7 dunning
- **Capability status:** PLANNED(P2)
- **Gap:** Routes only; no overview API, admin session endpoint or activation screens.
- **Solution:** Admin login, TOTP and activation screens; tenants list and detail (allowlisted columns); SuspendDialog (impact, typed ref, reason); plan version editor (publish owner-only); change decisions, dunning worklist; overview P5.
- **Where (components, DB, API, UI):** apps/admin features; column allowlist; /admin/v1/auth/*, /tenants*, /plans*, /subscription-changes, /dunning/*, /overview; admin /tenants, /plans
- **Acceptance tests:** T-FE-37, T-FE-27, T-SAAS-29, ADM-02
- **External dependencies and risk:** None; suspend mistake (typed ref, reason, platform_owner only)
- **Documented in:** [FRONTEND_ARCHITECTURE.md](../FRONTEND_ARCHITECTURE.md)

#### FE-B25-12: Admin: edge health, media health, AI usage and storage usage

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P3-P8
- **Capability status:** PLANNED(P5)
- **Gap:** AI workers and storage pages absent; media page thin.
- **Solution:** /edge-health (P3), /media with node budgets, fill and drain (P4 read, P8 actions), /ai workers, modules, evaluations and rollouts, /usage?meter=storage_bytes, /capacity; numbers only, never video, events or names.
- **Where (components, DB, API, UI):** apps/admin; platform views; /admin/v1/edge-health, /media-nodes, /ai-workers, /ai-modules, /usage, /capacity; admin /media, /ai, /usage
- **Acceptance tests:** T-FE-37, T-SCL-57, T-SAAS-28
- **External dependencies and risk:** None; cost and capacity figures are estimates, labelled
- **Documented in:** [FRONTEND_ARCHITECTURE.md](../FRONTEND_ARCHITECTURE.md)

#### FE-B25-13: Admin: recorder compatibility, system configuration, audit logs, support management

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P2 settings, audit; P5 registry; P7 tickets; P8 system, grants
- **Capability status:** PLANNED(P2)
- **Gap:** No evidence enforcement in registry UI, errors or dead-letter view, ticket queue or grant viewer.
- **Solution:** RegistryEditor disables supported without a passing L2 run; /config typed settings, retention caps, legal documents; /system health, errors, jobs, backups, keys, correlation; audit verify; ticket queue; grant viewer watermarked.
- **Where (components, DB, API, UI):** apps/admin; catalog.recorder_compatibility, platform.settings; /admin/v1/compatibility*, /settings, /system/*, /audit-logs, /support-*; admin pages
- **Acceptance tests:** T-FE-37, T-FE-36, T-SAAS-41, T-SAAS-42, REC-03
- **External dependencies and risk:** None; error logs may hold PII (redacted at source)
- **Documented in:** [FRONTEND_ARCHITECTURE.md](../FRONTEND_ARCHITECTURE.md)

#### FE-B25-1: Two distinct applications (customer and Super Admin)

- **Status in first plan:** COVERED
- **Phase:** P1 core (● core gate of this phase)
- **Capability status:** PLANNED(P1)
- **Gap:** None; separate apps, hosts, cookies and builds already decided.
- **Solution:** apps/web on app.<d> and apps/admin on admin.<d> with separate cookies (__Host-aiv_sid, __Host-aiv_adm), builds and API prefixes; shared packages only (ui, api-client, player, zone-editor); admin built only in its profile.
- **Where (components, DB, API, UI):** apps/web, apps/admin, packages/*; no table; /api/v1, /admin/v1; both shells
- **Acceptance tests:** T-FE-01, T-FE-27, ISO-03
- **External dependencies and risk:** None; two builds cost RAM on this PC
- **Documented in:** [FRONTEND_ARCHITECTURE.md](../FRONTEND_ARCHITECTURE.md)

#### FE-B25-2: Page structure, navigation and component hierarchy

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P1 core (● core gate of this phase)
- **Capability status:** PLANNED(P1)
- **Gap:** Route list without per-page API, phase, scope navigation or component ownership rule.
- **Solution:** page.meta.ts per route (permission, scope, operationIds, phase) generates nav, gates and sitemap; route absent from the build until its API exists; app > AppShell > feature page > feature components > ui; no cross-feature imports.
- **Where (components, DB, API, UI):** AppShell, SideNav, PermissionGate, page registry; no table; GET /auth/session, /admin/v1/auth/session; all routes
- **Acceptance tests:** T-FE-01, T-FE-02, T-FE-03, FEX-01
- **External dependencies and risk:** None; meta drift blocked by repo test
- **Documented in:** [FRONTEND_ARCHITECTURE.md](../FRONTEND_ARCHITECTURE.md)

#### FE-B25-4: Loading, empty, error, stale and forbidden states and error mapping

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P1 core kit; P4 core stale rule (● core gate of this phase)
- **Capability status:** PLANNED(P1)
- **Gap:** States named without timings, freshness rule, 403 vs 404 rule or UI map of error codes.
- **Solution:** QueryBoundary kit: skeleton at 150 ms, cached data kept on error, status older than 60 s Unknown, no API call when forbidden, identical NotFound for other tenant; mapApiError exhaustive over contracts errors; request id shown.
- **Where (components, DB, API, UI):** QueryBoundary, StaleBanner, useFreshStatus, packages/api-client; no table; as_of on reads; all pages
- **Acceptance tests:** T-FE-04, T-FE-05, T-FE-44, T-SCL-54
- **External dependencies and risk:** None; false online if the stale rule is skipped (RK-18)
- **Documented in:** [FRONTEND_ARCHITECTURE.md](../FRONTEND_ARCHITECTURE.md)

#### FE-B25-5: Responsive behaviour on phone, tablet, desktop and wall; low-RAM budgets

- **Status in first plan:** MISSING
- **Phase:** P1 kit; P4 budgets; P5 visual checks
- **Capability status:** PLANNED(P1)
- **Gap:** No breakpoints, per-page rule or page, heap and media budgets.
- **Solution:** Breakpoints 768 and 1024, mobile bottom bar, wall mode; zone editor read-only with coordinate table below 768; grid caps by deviceMemory; Playwright asserts page and heap budgets; lazy hls.js, charts and timeline.
- **Where (components, DB, API, UI):** packages/ui layout, player; no table; no API; all pages, /live
- **Acceptance tests:** T-FE-06, T-FE-15, T-FE-45, T-FE-46, FEX-04
- **External dependencies and risk:** Real phones and iOS for L2 (P9); budgets are estimates until measured
- **Documented in:** [FRONTEND_ARCHITECTURE.md](../FRONTEND_ARCHITECTURE.md)

#### FE-B25-6: Real API integration (no frontend-only demo) and realtime updates

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P1 core; P2 core SSE (● core gate of this phase)
- **Capability status:** PLANNED(P1)
- **Gap:** Drift test only; runtime mocks possible; SSE topics, leader takeover and audience missing.
- **Solution:** page.meta API list checked against committed OpenAPI; mock libraries banned outside tests; e2e asserts X-AIV-Build; SSE /realtime/stream hints only with outbox audience, Web Lock leader, 25 s takeover; admin polls 15 s.
- **Where (components, DB, API, UI):** packages/api-client, realtime module; jobs.outbox; GET /api/v1/realtime/stream, openapi/*.json; all pages
- **Acceptance tests:** T-FE-01, T-FE-05, T-FE-07, T-FE-43, ISO-08
- **External dependencies and risk:** None; proxy buffering of SSE (Caddy flush tested)
- **Documented in:** [FRONTEND_ARCHITECTURE.md](../FRONTEND_ARCHITECTURE.md)

#### FE-B25-14: Accessibility

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P1 kit; P2-P6 checks
- **Capability status:** PLANNED(P1)
- **Gap:** WCAG AA and axe named; no non-drag editor path, shortcut or timeout rules.
- **Solution:** WCAG 2.2 AA target: non-drag zone editing (2.5.7), focus-scoped shortcuts, 24 px targets, idle warning 2 min before expiry, coalesced live region; axe per route and theme; keyboard-only M1-SIM path; no conformance claim.
- **Where (components, DB, API, UI):** packages/ui, zone-editor, player; no table; no API; all pages
- **Acceptance tests:** T-FE-40, T-FE-41, FEX-06
- **External dependencies and risk:** Manual screen-reader audit; axe finds only part of the issues
- **Documented in:** [FRONTEND_ARCHITECTURE.md](../FRONTEND_ARCHITECTURE.md)

## B26 Four levels of validation

#### SCALE-B26.a: Every feature carries a stated validation level (L1-L4)

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P0 rule; P1 core tool; every phase (● core gate of this phase)
- **Capability status:** PLANNED(P1)
- **Gap:** PASS words and a cap list, but no L1-L4 per feature; simulator chains could report PASS-LOCAL.
- **Solution:** Level on every matrix row and result.json; max_status.py caps by level: simulated[] non-empty = PASS-SIMULATED, PASS-LOCAL only for all-real local chains; inference real|fake|none recorded; PROJECT_STATUS Level column.
- **Where (components, DB, API, UI):** tests/acceptance, scripts/py/status.py, max_status.py; no table; no API; PROJECT_STATUS.md
- **Acceptance tests:** T-SCL-55, GOV-02
- **External dependencies and risk:** None; status inflation is capped in code
- **Documented in:** [TESTING_STRATEGY.md](../TESTING_STRATEGY.md)

#### SCALE-B26.L1: Level 1 simulated testing: mock DVR/NVR, channels, test video, mock network

- **Status in first plan:** COVERED
- **Phase:** P3-P8 core (● core gate of this phase)
- **Capability status:** SIMULATED-ONLY(P3)
- **Gap:** None; rtt250 profile and extra simulators added.
- **Solution:** Mock NVR RTSP facade, ISAPI, ONVIF, WSD, 401 and fault proxy (rtt250 profile) in core; Dahua, 453 and video-loss simulators in WP 3.7; licensed test clips; pytest and Playwright suites; simulators by a different author.
- **Where (components, DB, API, UI):** simulators package, tests/integration, e2e-ui, e2e-live; no table; no API; no UI
- **Acceptance tests:** T-SCL-02, T-SCL-05..09, T-SCL-17, AC-17
- **External dependencies and risk:** None; simulators share adapter assumptions (RK-01)
- **Documented in:** [TESTING_STRATEGY.md](../TESTING_STRATEGY.md)

#### SCALE-B26.L2: L2 real recorder: credentials, discovery, RTSP, main/sub, restart, session limit

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P9 core (WP 9.0 smoke whenever hardware exists) (● core gate of this phase)
- **Capability status:** HARDWARE-DEPENDENT(P9)
- **Gap:** Only listed as later work; no run procedure, evidence format or restart and 453 scripts.
- **Solution:** tests/hardware runbook: operator run.json (make, model, firmware, low-privilege user); reruns AC-01, AC-05..08 with --hardware-run; reboot under 2 live streams; open sessions to 453; TP-DVR, TP-NVR write test runs; M1-REAL.
- **Where (components, DB, API, UI):** tests/hardware, edge connector, compat registry; catalog.recorder_test_runs; admin test-runs API; admin compatibility page
- **Acceptance tests:** T-SCL-01, T-SCL-05..08, T-EDGE-50, T-EDGE-51, M1-REAL
- **External dependencies and risk:** DVR, NVRs, low-privilege user; vendor variance, claims per firmware only (RK-01)
- **Documented in:** [TESTING_STRATEGY.md](../TESTING_STRATEGY.md)

#### SCALE-B26.L3: Level 3 remote network: site edge, NAT, firewall, outbound only, remote playback

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P9 core (● core gate of this phase)
- **Capability status:** CLOUD-DEPENDENT(P9)
- **Gap:** Loopback only; no remote site, NAT, firewall or outage script.
- **Solution:** Pilot VM plus second ISP or LTE: TP-REMOTE with NAT, allow-only firewall, outbound-only edge, remote browser; netem loss 0/0.5/1 %, RTT 20/150/250 ms; ISP cuts 30/120/600 s; recovery gate 30 s, target 20 s.
- **Where (components, DB, API, UI):** whole media path, edge, VM; no table; no API; browser on a second network
- **Acceptance tests:** T-SCL-10, T-SCL-11, T-SCL-17, T-EDGE-52, T-MEDIA-19, NET-05
- **External dependencies and risk:** VM, DNS, TLS, second network; TCP goodput at 250 ms with loss (RK-54)
- **Documented in:** [TESTING_STRATEGY.md](../TESTING_STRATEGY.md)

#### SCALE-B26.L4: L4 production scale: tenants, sites, edges, streams, viewers, AI, storage, isolation

- **Status in first plan:** MISSING
- **Phase:** P8 PC slices; P9 L4-A/B/C; P11b L4-D/E
- **Capability status:** CLOUD-DEPENDENT(P9); CLOUD-DEPENDENT(P11b)
- **Gap:** Load beyond 10 tenants was cut; no scale rig, stop criteria or isolation-under-load run.
- **Solution:** L4-A media node, L4-B AI throughput, L4-C database on rented hosts in P9; L4-D remote viewers and L4-E 72 h fleet (100 tenants, 1,000 streams) with isolation suite under load in P11b; MediaMTX generators; no local PASS.
- **Where (components, DB, API, UI):** tests/load, infrastructure; volume seed DBs; no API; no UI
- **Acceptance tests:** T-SCL-64, T-SCL-70..74, CAP-03..07
- **External dependencies and risk:** Rented hosts and fleet budget; generator saturates first (2 generators, CPU reported)
- **Documented in:** [TESTING_STRATEGY.md](../TESTING_STRATEGY.md)

#### SCALE-B26.env: State which tests run on the current PC and which need external resources

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P1 core (● core gate of this phase)
- **Capability status:** PLANNED(P1)
- **Gap:** Only the 20 PoC items had a here/elsewhere split.
- **Solution:** runnable_here on every matrix row; pytest markers hardware, network, cloud, lab auto-skip with a reason; aiv test --list prints the split; summary fails on an empty skip reason; browser closed for G4, G6 and profiles C/D.
- **Where (components, DB, API, UI):** pytest markers, aiv.ps1, TESTING_STRATEGY; no table; no API; no UI
- **Acceptance tests:** T-SCL-55, GOV-02
- **External dependencies and risk:** None; silent skips (empty reason fails the run)
- **Documented in:** [TESTING_STRATEGY.md](../TESTING_STRATEGY.md)

## B27 Scalability targets

#### SCALE-B27.a: Capacity model for 10/100/1,000 tenants, sites, recorders, channels, streams

- **Status in first plan:** MISSING
- **Phase:** P0 full; refreshed P8, P9
- **Capability status:** PLANNED(P0)
- **Gap:** No model, scenario shape or benchmark tagging existed.
- **Solution:** docs/capacity/model.py: scenario dims per tenant (sites, recorders per site, channels, forwarded streams); every input tagged L, E or M with source and benchmark id; SCALABILITY_PLAN tables generated; M needs evidence file.
- **Where (components, DB, API, UI):** docs/capacity (model.py, model.json), tools/seed --profile volume; no table; no API; SCALABILITY_PLAN.md
- **Acceptance tests:** T-SCL-56, T-SCL-64, GOV-02
- **External dependencies and risk:** None; wrong assumptions (sensitivity table, benchmark ids, RK-09)
- **Documented in:** [SCALABILITY_PLAN.md](../SCALABILITY_PLAN.md)

#### SCALE-B27.c: Bandwidth estimates: customer uplink, ingest and egress

- **Status in first plan:** MISSING
- **Phase:** P0 model; P5 full uplink check; P8 bandwidth test
- **Capability status:** PLANNED(P5)
- **Gap:** Only per-stream examples; no uplink check before forwarding.
- **Solution:** model.py computes ingest, egress peak and monthly TB and per-site uplink (E9 formula); onboarding runs a 10 s single TLS flow to ingest, 409 uplink_insufficient below 1.5x stream kbps (audited override); bandwidth test P8.
- **Where (components, DB, API, UI):** docs/capacity, edge diagnostics; edge_diagnostics kind=bandwidth, usage_metrics; PATCH /api/v1/cameras/{id}, /edge/v1/bandwidth-sink
- **Acceptance tests:** T-SCL-46, T-SCL-60, T-EDGE-20
- **External dependencies and risk:** Site uplink; long-haul TCP fails at >= 1 % loss until the SRT decision (P9)
- **Documented in:** [SCALABILITY_PLAN.md](../SCALABILITY_PLAN.md)

#### SCALE-B27.d: Media gateway capacity

- **Status in first plan:** MISSING
- **Phase:** P4 model and budgets; P9 L4-A measure
- **Capability status:** CLOUD-DEPENDENT(P9)
- **Gap:** No per-node figure, hook budget or node formula.
- **Solution:** Planning cap 300 publishers + 300 readers per 8 vCPU tagged E until L4-A; hook p99 <= 10 ms caps max_publishers <= 10 s/(2 x p99); nodes = ceil(max(fwd/210, (tiles+ai)/210, pps/50k)) plus one failed node.
- **Where (components, DB, API, UI):** media_nodes, placement, docs/capacity; media.media_nodes budgets, capacity_source; GET /admin/v1/capacity; admin capacity page
- **Acceptance tests:** T-SCL-60, T-SCL-61, T-SCL-62, T-SCL-70, CAP-03
- **External dependencies and risk:** Rented node; real cap may be lower than the estimate (RK-09)
- **Documented in:** [SCALABILITY_PLAN.md](../SCALABILITY_PLAN.md)

#### SCALE-B27.l: Runtime capacity enforcement and placement

- **Status in first plan:** MISSING
- **Phase:** P4 completion (G4-full); P8 drain and page
- **Capability status:** PLANNED(P4)
- **Gap:** Assignment existed without budgets or a no-capacity state.
- **Solution:** Placement in one locked transaction: same region, active, report < 20 s, below 70 % of max_publishers, max_readers, ingress, egress and disk (one reader reserved for AI); rehome to 90 % flagged; none = pending(no_capacity).
- **Where (components, DB, API, UI):** streams assignment service; media.media_nodes, stream_assignments; GET /admin/v1/capacity, PATCH /admin/v1/media-nodes/{node_id}; camera reason text
- **Acceptance tests:** T-SCL-57, T-MEDIA-20, MED-07
- **External dependencies and risk:** None; counter races avoided by a single locked transaction
- **Documented in:** [SCALABILITY_PLAN.md](../SCALABILITY_PLAN.md)

#### SCALE-B27.e: AI worker throughput and GPU requirements

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P0 bench; P6 PC; P9 L4-B; P10 NVDEC
- **Capability status:** CLOUD-DEPENDENT(P9)
- **Gap:** Only a capacity_units formula and bench script; earlier figures assumed bf16.
- **Solution:** Model defaults to pinned f32 latency 34.2 ms, bf16 a sensitivity row needing its own ai_evaluations variant; P0-4 and B4 on synthetic frames; no CPU-before-GPU order or GPU purchase until L4-B; NVDEC batching P10.
- **Where (components, DB, API, UI):** ai-engine bench, scheduler, docs/capacity; catalog.ai_evaluations; no API; admin /ai usage
- **Acceptance tests:** T-SCL-63, T-SCL-71, T-AI-36, T-AI-44, CAP-04
- **External dependencies and risk:** AMX CPU and GPU hosts; AI cost about 2x under f32 (RK-52)
- **Documented in:** [SCALABILITY_PLAN.md](../SCALABILITY_PLAN.md)

#### SCALE-B27.f: Storage estimates: snapshots, clips, buffer, continuous; buffer scope

- **Status in first plan:** MISSING
- **Phase:** P0 model; P7 buffer; P10 continuous
- **Capability status:** PLANNED(P7)
- **Gap:** No estimates; record on every path buffered cameras that need no clips.
- **Solution:** model.py rows for snapshots, 21 s clips, buffer and continuous GB per camera-day; record=false by default, explicit record path only for rec_mode buffer or continuous (F17 at WP 7.5 start); buffer 10-60 min feeds max_disk_gb.
- **Where (components, DB, API, UI):** docs/capacity, media agent; stream_assignments.rec_mode, media_nodes.max_disk_gb; agent sync rec field; recording estimate (P10)
- **Acceptance tests:** T-SCL-35, T-SCL-36, T-SCL-66, EVD-01
- **External dependencies and risk:** Managed S3; hot-add may drop publishers at 300 paths (RK-16)
- **Documented in:** [SCALABILITY_PLAN.md](../SCALABILITY_PLAN.md)

#### SCALE-B27.g: Database rows, IOPS, connections, pooling and control-plane write load

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P4 core; P6 AI; P11b pooler and partitions (● core gate of this phase)
- **Capability status:** PLANNED(P4)
- **Gap:** Pool notes only; 5 s per-stream upserts would reach thousands of writes/s at S1000.
- **Solution:** Agent posts 5 s but DB writes one node row plus changed or > 60 s old streams; AI runtime row on change or 60 s; batched usage writes; PgBouncer transaction mode above 100 clients (P11b); events partition at 30M rows.
- **Where (components, DB, API, UI):** internal API, stream_runtime writer, backend db; stream_runtime, ai_camera_runtime; POST /internal/v1/media/nodes/{id}/status; no UI
- **Acceptance tests:** T-SCL-64, T-SCL-72, CAP-05
- **External dependencies and risk:** Managed PG; session SET leaks under pooling (set_config local only, RK-42)
- **Documented in:** [SCALABILITY_PLAN.md](../SCALABILITY_PLAN.md)

#### SCALE-B27.h: Concurrent viewers and WebSocket and SSE connections

- **Status in first plan:** MISSING
- **Phase:** P4 limits; P8 storm test; P11b L4-D
- **Capability status:** PLANNED(P8); CLOUD-DEPENDENT(P11b)
- **Gap:** No viewer, WS or SSE numbers or storm control.
- **Solution:** Model gives peak tiles, edge WS and SSE per scenario; per-process limits for SSE and WS; full-jitter reconnect avoids storms; maxReaders 64 per path, 2 sessions per viewer session; grid caps; B6 storm test; L4-D in P11b.
- **Where (components, DB, API, UI):** gateway, realtime, media agent; viewer_sessions; GET /api/v1/realtime/stream, /edge/v1/ws, viewer-sessions; /live grid caps
- **Acceptance tests:** T-SCL-61, T-SCL-65, T-SCL-73, T-MEDIA-09
- **External dependencies and risk:** Two-region viewers (P11b); ES256 signing burst during reconnect storms
- **Documented in:** [SCALABILITY_PLAN.md](../SCALABILITY_PLAN.md)

#### SCALE-B27.i: Cloud cost estimates with explicit price classes and levers

- **Status in first plan:** MISSING
- **Phase:** P0 full; P9 refresh
- **Capability status:** PLANNED(P0)
- **Gap:** No cost work existed.
- **Solution:** model.py prices 3 provider classes per scenario and per forwarded camera, tornado and levers (AI compute, egress class, bitrate, forwarding); regenerated after f32 fix; refreshed with quotes in P9; no price claim before L4-A/B.
- **Where (components, DB, API, UI):** docs/capacity; platform.cost_rates (P8); no API; SCALABILITY_PLAN.md
- **Acceptance tests:** T-SCL-56
- **External dependencies and risk:** Provider quotes; prices volatile, egress and idle GPU dominate (RK-41)
- **Documented in:** [SCALABILITY_PLAN.md](../SCALABILITY_PLAN.md)

#### SCALE-B27.k: No capacity claims from tenant-count tests alone

- **Status in first plan:** COVERED
- **Phase:** P8 completion
- **Capability status:** PLANNED(P8)
- **Gap:** None; report header enforced by test.
- **Solution:** The 1,000-tenant run is data volume plus EXPLAIN only, with a report header saying so asserted by test; capacity is claimed only from L4 runs whose results replace estimates.
- **Where (components, DB, API, UI):** tests/load; volume seed; no API; no UI
- **Acceptance tests:** T-SCL-64, CAP-02
- **External dependencies and risk:** None; misquoting PC numbers as capacity
- **Documented in:** [SCALABILITY_PLAN.md](../SCALABILITY_PLAN.md)

## B28 Revised phases 0-8

#### SCALE-B28.a: Preserve Phases 0-8, extend to P9-P11b, 15 fields per phase

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P0 (● core gate of this phase)
- **Capability status:** PLANNED(P0)
- **Gap:** Phases 0-8 kept but listed builds and gates only; P9+ one line; P11 single phase.
- **Solution:** P0-P8 kept; P9 real hardware, P10 commercial, P11a staging and one-region production baseline before revenue, P11b fleet scale; each phase has all 15 fields; docs/phases/phase-N.md template headings checked by test.
- **Where (components, DB, API, UI):** DEVELOPMENT_ROADMAP, docs/phases; no table; no API; no UI
- **Acceptance tests:** T-SCL-55
- **External dependencies and risk:** None; scope may exceed the owner time box (sizes summed per gate, RK-03)
- **Documented in:** [DEVELOPMENT_ROADMAP.md](../DEVELOPMENT_ROADMAP.md)

#### SCALE-B28.c: Keep the first complete connectivity milestone as the highest priority

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P0 (● core gate of this phase)
- **Capability status:** PLANNED(P0)
- **Gap:** Only phase order; all of P2/P3 would precede video and gates had no core/full split.
- **Solution:** Gn-core/Gn-full from api_catalogue x-core and gates.yaml (generated lists, mismatch test); no completion package while a core one is ready; isolation, revocation, TLS, secrets, step-up, truthful status always core.
- **Where (components, DB, API, UI):** docs/delivery/gates.yaml, contracts/api_catalogue.yaml, WORKPACKAGES.md; no table; no API; no UI
- **Acceptance tests:** gates.yaml repo test, T-SCL-21
- **External dependencies and risk:** None; core slices skipping tests (never-deferred set)
- **Documented in:** [DEVELOPMENT_ROADMAP.md](../DEVELOPMENT_ROADMAP.md)

#### ORC-B28.f: Milestone chain signup to alert proven: M1-SIM locally, M1-REAL with hardware

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** G7-core (M1-SIM); G9-core (M1-REAL) (● core gate of this phase)
- **Capability status:** SIMULATED-ONLY(P7); HARDWARE-DEPENDENT(P9)
- **Gap:** Event, snapshot and alert sat in P7 and nothing separated a simulated chain from the brief's real one.
- **Solution:** M1-SIM = G0-core..G7-core + row M1-SIM (mock recorder, loopback; never called the brief milestone), staged on one DB if P0-8 fails; M1-REAL in G9-core: real recorder, edge on another network, remote browser, real inference, alert.
- **Where (components, DB, API, UI):** tests/acceptance, docs/evidence (M1-SIM, M1-REAL bundles); seeded rows limited per D-006; whole stack; whole customer app
- **Acceptance tests:** T-SCL-21, M1-SIM, M1-REAL, GOV-04
- **External dependencies and risk:** Owner hardware and VM for M1-REAL; RAM forces staged runs (RK-53)
- **Documented in:** [DEVELOPMENT_ROADMAP.md](../DEVELOPMENT_ROADMAP.md)

#### SCALE-B28.d: Expensive features scheduled later with designed integration points

- **Status in first plan:** MISSING
- **Phase:** P10; P11a/P11b
- **Capability status:** DEFERRED(P10)
- **Gap:** Recording and payment were cut without phases or hooks.
- **Solution:** Integration points frozen: rec_mode and record path, reserved meters, recording tables 0024, payment SPI and webhook inbox, SMS/WhatsApp SPI sandbox; UI shows Planned with no control; live money and paid recording need G11a-core.
- **Where (components, DB, API, UI):** contracts, media agent, infra/billing, notify SPI; migrations 0024, 0025; P10 routes; nav Planned
- **Acceptance tests:** T-SCL-36, T-SCL-45, T-SCL-48
- **External dependencies and risk:** Providers and pricing; redesign avoided only if contracts stay frozen
- **Documented in:** [DEVELOPMENT_ROADMAP.md](../DEVELOPMENT_ROADMAP.md)

#### SCALE-B28.e: Execution fits the 7.8 GB development PC

- **Status in first plan:** COVERED
- **Phase:** P0 core (● core gate of this phase)
- **Capability status:** PLANNED(P0)
- **Gap:** None; footprint now measured (P0-8) with a staged fallback.
- **Solution:** One heavy job at a time; guard warns below 700 MB, refuses below 200 MB or 90 % commit; P0-8 runs Profile M 10 min (frame-age p95 <= 1.0 s, >= 300 MB free); fail = M1-SIM in 3 stages on one DB and run id.
- **Where (components, DB, API, UI):** scripts/aiv.ps1, Heavy.ps1, profiles; no table; no API; browser closed for G4/G6
- **Acceptance tests:** GOV-04, aiv doctor
- **External dependencies and risk:** Optional 16 GB RAM upgrade; thrash below 200 MB (refuse, RK-02)
- **Documented in:** [DEVELOPMENT_ROADMAP.md](../DEVELOPMENT_ROADMAP.md)

## B29 Project documentation

#### SCALE-B29.a: Create or update the 28 named documents plus PROJECT_STATUS and CHANGELOG

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P0 core and full; as-built per owner phase (● core gate of this phase)
- **Capability status:** PLANNED(P0)
- **Gap:** 22 brief-A documents; 9 brief-B names missing; no owner phase per document.
- **Solution:** 30 canonical files with owner phase (D-008); 8 core documents at G0-core, the rest v0 at G0-full; 3 pointer files; adds GAP_MATRIX, REVIEW_LOG, external-needs and runbooks; Status header 'designed, not implemented'.
- **Where (components, DB, API, UI):** docs/, docs/delivery, docs/runbooks; no table; no API; no UI
- **Acceptance tests:** T-SCL-55
- **External dependencies and risk:** None; documentation drift (tables generated where possible)
- **Documented in:** [README.md](../README.md)

#### SCALE-B29.b: Maintain PROJECT_STATUS.md and CHANGELOG.md

- **Status in first plan:** COVERED
- **Phase:** P0 onward (● core gate of this phase)
- **Capability status:** PLANNED(P0)
- **Gap:** None.
- **Solution:** Acceptance table in PROJECT_STATUS generated between markers from result.json with capped status and level; one CHANGELOG entry per work package with tests run and result.
- **Where (components, DB, API, UI):** scripts/py/status.py; no table; no API; PROJECT_STATUS.md, CHANGELOG.md
- **Acceptance tests:** T-SCL-55
- **External dependencies and risk:** None
- **Documented in:** [README.md](../README.md)

#### SCALE-B29.c: Docs never claim planned work as done; every feature has status and phase

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P0 rule; P1 core test (● core gate of this phase)
- **Capability status:** PLANNED(P1)
- **Gap:** Markers planned but no wording check or evidence rule.
- **Solution:** Capability status (PLANNED, SIMULATED-ONLY, HARDWARE-, PROVIDER-, CLOUD-DEPENDENT, DEFERRED, UNAVAILABLE) separate from test result; an IMPLEMENTED line must cite a passing test id with evidence; repo test enforces.
- **Where (components, DB, API, UI):** tests/repo, max_status.py; no table; no API; all docs
- **Acceptance tests:** T-SCL-55, T-SEC-41
- **External dependencies and risk:** None; marketing overclaim outside docs
- **Documented in:** [README.md](../README.md)

## B30 Gap analysis

#### ORC-B30.1: Gap matrix: status per requirement and full gap fields for non-covered items

- **Status in first plan:** MISSING
- **Phase:** P0 core (before owner approval) (● core gate of this phase)
- **Capability status:** PLANNED(P0)
- **Gap:** Area rows had duplicate ids, rejected names and no B23, B24, B30-B32 rows.
- **Solution:** WP 0.2 generates docs/delivery/GAP_MATRIX.md: ids <area>-<ref>, aliases applied, phase and core from gates.yaml, tests mapped to matrix ids, all fields filled for non-COVERED rows; dead-name check fails on rejected names.
- **Where (components, DB, API, UI):** WP 0.2 (ORC), tests/repo; no table; no API; docs/delivery/GAP_MATRIX.md
- **Acceptance tests:** GAP_MATRIX dead-name check, gates.yaml repo test
- **External dependencies and risk:** Owner approval; stale rows if regenerated without gates.yaml

## B31 Adversarial review

#### ORC-B31.1: Independent adversarial review of the revised architecture

- **Status in first plan:** MISSING
- **Phase:** P0; every gate (● core gate of this phase)
- **Capability status:** PLANNED(P0)
- **Gap:** Earlier critic reviewed area designs, not the consolidated revised architecture.
- **Solution:** Three reviews of the consolidated design (security and isolation SEC-R01..22, media and network MED-01..22, consistency CF-01..20 and CONS) covering all 12 brief concerns; REVIEW_LOG.md seeded and repeated at every gate.
- **Where (components, DB, API, UI):** review workflow; no table; no API; docs/delivery/REVIEW_LOG.md
- **Acceptance tests:** T-SCL-55
- **External dependencies and risk:** Independent pen test and counsel later (P11a); reviewers share model blind spots
- **Documented in:** [REVIEW_LOG.md](REVIEW_LOG.md)

#### ORC-B31.2: Resolve review issues or document why they remain open

- **Status in first plan:** MISSING
- **Phase:** P0 (● core gate of this phase)
- **Capability status:** PLANNED(P0)
- **Gap:** No resolution log, open-item owners or residual risk list.
- **Solution:** 69 findings resolved (accepted or modified) into D-221..D-239 and patch ops overriding annexes; 18 open items with owner and decide-by point; 10 residual risks and RK-45..RK-54 added to the risk register.
- **Where (components, DB, API, UI):** DECISIONS_LOG, REVIEW_LOG, RISK register; no table; no API; no UI
- **Acceptance tests:** T-SCL-55, GAP_MATRIX dead-name check
- **External dependencies and risk:** Owner and counsel decisions on open items; unresolved items block their gates
- **Documented in:** [REVIEW_LOG.md](REVIEW_LOG.md)

## B32 Final deliverables

#### ORC-B32.1: Original plan versus revised plan comparison

- **Status in first plan:** MISSING
- **Phase:** P0
- **Capability status:** PLANNED(P0)
- **Gap:** No comparison existed.
- **Solution:** 34-topic table (phase span, gate model, M1, hierarchy, scope, revocation, recording, AI scope, notifications, exports, support, billing, edge path, residency, migrations, documents, scale) with original, revised and reason.
- **Where (components, DB, API, UI):** DEVELOPMENT_ROADMAP, approval package; no table; no API; no UI
- **Acceptance tests:** T-SCL-55
- **External dependencies and risk:** None

#### ORC-B32.3: Revised system architecture and networking diagram

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P0 design; as-built P4, P6, P8 (● core gate of this phase)
- **Capability status:** PLANNED(P0)
- **Gap:** System view existed; planes, trust boundaries, placements and host map missing.
- **Solution:** MASTER_ARCHITECTURE: control, media, live and recorded playback planes, trust boundaries, isolation layers; NETWORKING_ARCHITECTURE: PA/PB/PC placements, outbound 443 to api, ingest, dl, HAProxy SNI, firewall sheet.
- **Where (components, DB, API, UI):** docs/MASTER_ARCHITECTURE.md, NETWORKING_ARCHITECTURE.md; no table; no API; no UI
- **Acceptance tests:** T-SCL-55
- **External dependencies and risk:** None; diagrams drift from code (as-built updates at gates)

#### ORC-B32.4: Revised database ER diagram

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P0 design; P1 per migration
- **Capability status:** PLANNED(P0)
- **Gap:** Schema existed without full ER coverage of new tables.
- **Solution:** Six ER diagrams (identity and tenancy, billing, edge to media, AI, events and evidence, notifications, support, audit and ops) updated for admin_tokens, support_grant_cameras, actor_labels, replay_ledger; DATABASE_SCHEMA generated.
- **Where (components, DB, API, UI):** docs/DATABASE_SCHEMA.md, expected_catalog.py; all tables; no API; no UI
- **Acceptance tests:** T-SCL-52
- **External dependencies and risk:** None

#### ORC-B32.6: Revised Edge Connector, media streaming and AI processing architectures

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P0 design; as-built P3, P4, P6
- **Capability status:** PLANNED(P0)
- **Gap:** Component designs existed; process split, relay, tickets, placement, leases and release path missing.
- **Solution:** EDGE_CONNECTOR_DESIGN (launcher, service, updater, pump, relay, store), MEDIA_STREAMING_DESIGN (ingest, tickets, hook, WHEP/HLS, placement, MediaRevocation), AI_PROCESSING_DESIGN (leases, fencing, backpressure, WP 6.5b release).
- **Where (components, DB, API, UI):** docs/EDGE_CONNECTOR_DESIGN.md, MEDIA_STREAMING_DESIGN.md, AI_PROCESSING_DESIGN.md; no table; no API; no UI
- **Acceptance tests:** T-SCL-55
- **External dependencies and risk:** Spike results (pump ADR) may change the media design

#### ORC-B32.9: Revised frontend and Super Admin architecture

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P0 design; P1, P2, P8 updates
- **Capability status:** PLANNED(P0)
- **Gap:** Screen lists only; no registry, sitemap per role, admin data boundary or path map.
- **Solution:** FRONTEND_ARCHITECTURE (two apps, page registry, sitemaps, component tree, state kit, realtime, i18n, a11y) and SUPER_ADMIN_DESIGN (admin.* keys, column allowlist, admin path map, grants, dunning, capacity).
- **Where (components, DB, API, UI):** docs/FRONTEND_ARCHITECTURE.md, SUPER_ADMIN_DESIGN.md; no table; no API; both apps
- **Acceptance tests:** T-FE-01, T-FE-27, T-SCL-55
- **External dependencies and risk:** None

#### SCALE-B32.12: Detailed acceptance test matrix

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P0 matrix; G8-core run (● core gate of this phase)
- **Capability status:** PLANNED(P0)
- **Gap:** Only the 20 PoC items were mapped; brief B features and status caps were not.
- **Solution:** Matrix rows GOV, AC-01..20, M1-SIM, M1-REAL, ISO-01..18, TEN, BIL, ADM, NET, EDG, REC, CAM, MED, RCD, EVD, AIM (09a/09b), EVN, NOT, RPT, SCY, OPS, FEX, CAP with level, phase, runnable_here, criterion and best_here.
- **Where (components, DB, API, UI):** tests/acceptance, TESTING_STRATEGY; no table; no API; PROJECT_STATUS table
- **Acceptance tests:** AC-01..AC-20, M1-SIM, M1-REAL, ISO-01..18
- **External dependencies and risk:** Hardware and cloud; AC-01, 03, 10, 11 cannot fully pass on this PC

#### SCALE-B32.13: External hardware and infrastructure requirements

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P0
- **Capability status:** PLANNED(P0)
- **Gap:** List without phase, unlock or blocking flag.
- **Solution:** docs/external-needs.md lists 40 items (recorders, PCs, networks, VMs, buckets, code signing, providers, counsel, test devices, rented hosts) with phase, what each unblocks and whether it blocks a start; gates name missing items.
- **Where (components, DB, API, UI):** docs/external-needs.md, gates.yaml; no table; no API; no UI
- **Acceptance tests:** T-SCL-55
- **External dependencies and risk:** Long lead items: code-signing certificate, recorders, counsel

#### ORC-B32.14: Technical risk register

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P0 core; P9 compatibility update (● core gate of this phase)
- **Capability status:** PLANNED(P0)
- **Gap:** Area risk lists were not merged or tied to triggers and phases.
- **Solution:** RISK_AND_COMPATIBILITY_REGISTER: RK-01..RK-54 with likelihood, impact, mitigation, trigger and phase; residual risk list; recorder compatibility table generated from the catalog with validation level.
- **Where (components, DB, API, UI):** docs/RISK_AND_COMPATIBILITY_REGISTER.md; catalog.recorder_compatibility; no API; no UI
- **Acceptance tests:** T-SCL-55
- **External dependencies and risk:** None

#### ORC-B32.15: Final architecture decision log

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P0 core; every change (● core gate of this phase)
- **Capability status:** PLANNED(P0)
- **Gap:** Area decision lists conflicted and used duplicate local ids.
- **Solution:** DECISIONS_LOG D-001..D-239 with supersedes and from tags, alias list for retired names, open items with owner; precedence per D-001 (brief B, lead rulings, this log, annexes); dead-name check on rejected names.
- **Where (components, DB, API, UI):** docs/DECISIONS_LOG.md; no table; no API; no UI
- **Acceptance tests:** T-SCL-55, GAP_MATRIX dead-name check
- **External dependencies and risk:** None
