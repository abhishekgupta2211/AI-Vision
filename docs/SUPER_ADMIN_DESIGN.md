# Super Admin design

> **Status: DESIGN.** Generated on 2026-11-26 from the reviewed blueprint v2. Nothing described here is implemented or tested yet; every capability is PLANNED, SIMULATED-ONLY, HARDWARE-DEPENDENT, PROVIDER-DEPENDENT, CLOUD-DEPENDENT, DEFERRED or UNAVAILABLE until its named test passes.
> Phase(s): P2, P5, P8. Where this document and [DECISIONS_LOG.md](DECISIONS_LOG.md) differ, the decision log wins (D-001).

## Contents

1. Design
2. Gap rows closed by this design
3. API operations
4. Data model
5. Acceptance rows
6. Decisions referenced

## 1. Design

**Status.** Design only. Two Next 16.4.6 apps, web (app.<d>) and admin (admin.<d>), plus packages ui, api-client (generated), player and zone-editor. HTML is a thin no-store shell with a nonce CSP; all data comes from FastAPI on the same origin (D-090). Each page has page.meta.ts {route, permission, scope, operationIds, phase, core, nav}; nav, gates and sitemap are generated from it, and a route whose API is not built is absent from the build (D-210). Known but unavailable features show a CapabilityNotice with no control. Phase "c" = M1 core.

**Customer app**

| Area | Routes | Permission | Phase |
|---|---|---|---|
| Auth | /login, /register, /register/complete, /verify-email, /forgot-password, /reset-password, /accept-invite, /select-tenant, /blocked | public, session | P2 c; reset, invite P2 |
| Onboarding | /onboarding, 12 steps computed by the server | edge.pair | P3 c |
| Monitor | /overview, /live (grid 1/4/9/16), /live/[id] | site.read, live.view | /live/[id] P4 c; grid G4-full |
| Cameras | /cameras, /cameras/[id] (overview, stream, health, schedule, events), /cameras/[id]/ai zone editor, /camera-groups | camera.*, ai.manage, group.manage | P5 c, P6 c |
| Setup | /sites, /edge, /edge/[id], /edge/pair, /recorders, /recorders/[id], /compatibility | site.*, edge.*, recorder.* | P2 c, P3 c, P5 |
| AI | /ai module catalog; planned cards without controls | ai.read | P6 c |
| Events | /events, /events/[id], /evidence, /exports | event.*, evidence.* | list P7 c; ack, clips, exports P7 |
| Alerts | /notifications, /n/[id], /settings/notifications, /settings/alert-rules | notification.* | inbox P7 c; push card Planned (P9) |
| Insight | /reports/[key], /usage | report.read, usage.read | P7, P5 |
| Admin | /users, /roles, /billing, /audit, /support-tickets, /settings/company, /settings/retention, /settings/support-access, /settings/data | company_admin keys | P2-P8; custom roles, grants, closure P8 |
| Recording | /recordings, /settings/recording | recording.* | P10; absent before |

Navigation follows server effective_permissions: company admin sees Monitor, Setup, Insight and Admin; site manager the same without users, billing, audit and company settings; operator in cameras mode sees Overview, Live, Events, Evidence, Cameras; viewer in cameras mode sees Live and Events. Mobile bottom bar: Live, Events, Alerts, More.

**Super-admin app** (own host, cookie and session; TOTP; polls every 15 s, no SSE)

| Routes | Purpose | Phase |
|---|---|---|
| /activate, /login, /totp/enroll | single-use activation token, then TOTP | P2 c (API) |
| /tenants, /tenants/[id] | summary, subscription, overrides, usage, edges, tickets, audit; suspend dialog (owner, re-auth) | API P2 c; screens G2-full |
| /overview, /usage, /costs | counts, top consumers, cost attribution without names | P5, P8 |
| /plans, /subscriptions, /invoices | plan versions, entitlements, change queue | P2, P5, P7 |
| /edge-health, /media, /ai-workers, /ai | fleet health, module availability, release, rollback | P4-P6 |
| /compatibility | registry editor; "supported" needs L2 evidence | P5 |
| /system, /capacity | health, errors, dead-letter jobs, deliveries; budget fill | P8 |
| /support-tickets, /grants/[id]/view | tickets; watermarked player only with an active grant + re-auth | P7, P8 |
| /data-requests, /edge-releases, /notification-providers, /service-accounts, /admins, /audit, /config | owner and ops tools | P2-P8 |

**State kit (every data route)**

| State | Rule |
|---|---|
| Loading | skeleton after 150 ms |
| Empty | reason + next action, only if permitted |
| Error | code, message, request_id, Retry; cached data stays visible |
| Stale | a status older than 60 s by server clock without a live SSE shows "Unknown (last value, time)" (D-211) |
| Forbidden | no API call; out-of-scope and foreign ids render the same NotFound |
| Service profile | one banner per profile; each says "Your recorder keeps recording locally" |

Errors: 401 destroys players, clears cache and goes to /login?next; 403 reauth_required opens ReauthDialog and retries once; 409 entitlement_exceeded opens LimitDialog; 412 opens a merge dialog; 429 shows a Retry-After countdown; media 401/403 renews once, then opens a new session.

**Realtime (D-215).** One SSE stream per browser: Web Lock leader + BroadcastChannel; a follower takes over after 25 s. Hints only; the client refetches (coalesced 500 ms, max 1 per key per 2 s). Keep-alive 15 s re-resolves the session and never extends idle time (D-080); max age 30 min; 5 streams per user; 2 missed keep-alives = stale + 15 s polling. Topics carry an outbox audience (D-026).

**Live and editor.** Grid max 16 tiles; 9 at deviceMemory <= 8, 4 at <= 4; one step down after 20 % dropped frames for 10 s; stop after 2 s off-screen or 30 s hidden; session kept 20 s after a tile leaves (D-213). Player: WHEP first, join and renew timeout max(8 s, gop_ms + 3 s), make-before-break renewal, no HLS fallback while ICE is up and bytes flow, frozen frames always show their time (D-236). Zone editor: polygon and line tools from module ui_capabilities, undo 100 steps, keyboard and non-drag paths, coordinate table on small screens (D-178).

**Responsive, time, language, budgets.** Tables become cards below 768 px; master/detail becomes tabs below 1024 px; grid 4/2/1. UTC on the wire; rows show site time with offset; 23 h and 25 h days tested (D-216). English plus pseudo and RTL test locales; WCAG 2.2 AA target. Targets: shell JS <= 240 kB gzip, live page <= 270 kB, LCP <= 2.5 s, heap <= 120 MB after 30 min of 4 tiles.

## 2. Gap rows closed by this design (9)

Brief-B sections: 3. Full matrix: [GAP_MATRIX.md](delivery/GAP_MATRIX.md).

#### SAAS-B3.1: Super Admin: view all customer companies, activate and suspend customers

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P2 core (API, TOTP, activation); P2 completion (admin screens) (● core gate of this phase)
- **Capability status:** PLANNED(P2)
- **Gap:** List and suspend existed; no companies, service profile, counts or notice rules; admin enrolment unsafe
- **Solution:** tenant_overview definer returns tenant, companies, profile and counts within the D-035 column allowlist; suspend rules per D-044; admins activate only via single-use admin_tokens plus TOTP (aiv admin bootstrap)
- **Where (components, DB, API, UI):** platform app; platform.tenants, admin_users, admin_tokens; GET /admin/v1/tenants*, POST /admin/v1/auth/activate; admin /tenants
- **Acceptance tests:** ADM-01, TEN-04, SCY-06 (T-SAAS-29, T-SAAS-08, T-SEC-54)
- **External dependencies and risk:** None; admin UI runs only in profile F to save RAM

#### SAAS-B3.2: Super Admin: manage subscriptions and plans

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P2 completion (plans); P5 completion (prices, changes); P7 completion (invoices)
- **Capability status:** PLANNED(P5); PROVIDER-DEPENDENT(P10)
- **Gap:** Plan CRUD existed; no immutable versions, prices, intervals, change decisions, invoices or dunning
- **Solution:** Plan versions immutable after publish (publish fails if a required key is missing); plan_prices per interval; subscription-change decisions; manual invoices and payments (ManualBillingProvider); dunning worklist with breaker
- **Where (components, DB, API, UI):** platform app, billing; catalog.plans, plan_versions, plan_prices; billing.invoices, payments; /admin/v1/{plans,subscription-changes,invoices,dunning}
- **Acceptance tests:** BIL-02, BIL-04 (T-SAAS-13, T-SAAS-21, T-SAAS-22)
- **External dependencies and risk:** Owner prices and tax adviser; a mis-published plan is prevented by immutable versions

#### SAAS-B3.3+B3.4: Super Admin: platform usage, camera and recorder totals, edge, media and AI health

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P3-P6 completion (edge, nodes, usage, workers); P8 completion (drain)
- **Capability status:** PLANNED(P5)
- **Gap:** Per-tenant usage only; no totals, ranking, node drain or AI worker view
- **Solution:** /admin/v1/overview and /usage?group=tenant&meter&top with as_of; edge-health from edge_sessions; media-nodes list P4, drain and budget PATCH P8 with re-auth; ai-workers from platform.ai_workers; column-limited
- **Where (components, DB, API, UI):** platform app; billing.usage_metrics, app.edge_sessions, media.media_nodes, platform.ai_workers; /admin/v1/{overview,usage,edge-health,media-nodes,ai-workers}
- **Acceptance tests:** ADM-02, MED-07 (T-SAAS-28, T-SAAS-29, T-MEDIA-20, T-AI-31)
- **External dependencies and risk:** None; values lag up to 5 min and show as_of

#### SAAS-B3.5: Super Admin: manage AI module availability and the compatibility registry

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P5 completion (compatibility); P6 core (module API, CLI release); P6 completion (admin UI) (● core gate of this phase)
- **Capability status:** PLANNED(P6)
- **Gap:** Global module status only; no evidence-gated release, tenant override or compatibility evidence workflow
- **Solution:** availability planned|unavailable|available; release needs accuracy and latency rows plus evaluator (aiv ai release = admin API); ai.module.<key> overrides; global disable pauses configs; compatibility CRUD with test-runs
- **Where (components, DB, API, UI):** platform aimodules, compat; catalog.ai_modules, ai_module_versions, recorder_compatibility, recorder_test_runs; /admin/v1/ai-modules, /admin/v1/compatibility; admin /ai
- **Acceptance tests:** AIM-01, REC-03 (T-AI-03, T-SAAS-12, T-EDGE-47)
- **External dependencies and risk:** None; a global disable stops detections, so the confirm dialog shows the affected count

#### SAAS-B3.6+B3.7: Super Admin: system errors, platform audit logs and global settings

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P2 completion (settings, audit); P8 completion (errors, jobs)
- **Capability status:** PLANNED(P2); PLANNED(P8)
- **Gap:** Only /system/health; settings allowlist lacked lifecycle keys and validation
- **Solution:** ops.error_groups by fingerprint (class, route template, count, last request_id; no bodies) plus dead jobs via jobs.admin_list; typed settings registry, unknown key 422, old/new audited; platform audit chain
- **Where (components, DB, API, UI):** platform app, logging; ops.error_groups, platform.settings, audit.audit_logs; /admin/v1/system/{errors,jobs}, /settings, /audit-logs; admin /system, /config, /audit
- **Acceptance tests:** ADM-02, SCY-03 (T-SAAS-41, T-SAAS-42, T-SEC-17)
- **External dependencies and risk:** None; PII avoided by storing exception class names and route templates only

#### SAAS-B3.8: Super Admin: manage support requests

- **Status in first plan:** MISSING
- **Phase:** P7 completion; P8 completion (open refs)
- **Capability status:** PLANNED(P7)
- **Gap:** No queue, assignment, internal notes or status model
- **Solution:** Admin queue with assignment, internal notes (visibility column under RLS), canned status, SLA timer by support.tier; shared refs open only through support_open_ref with the per-kind tenant permission (P8)
- **Where (components, DB, API, UI):** platform app; app.support_tickets, support_ticket_messages, support_ticket_refs; /admin/v1/support-tickets*; admin support pages
- **Acceptance tests:** ADM-03 (T-SAAS-30, T-SAAS-31)
- **External dependencies and risk:** Owner SLA values; internal notes kept private by the visibility policy

#### SAAS-B3.9: No unrestricted Super Admin video access; support viewing explicit, time-limited, audited

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P2 core (data boundary); P8 completion (grants) (● core gate of this phase)
- **Capability status:** PLANNED(P2); PLANNED(P8)
- **Gap:** Grant existed; no ticket link, narrowing, CA re-auth, camera FK table, cross-border rule or live banner
- **Solution:** Column allowlist; no admin stream without active grant (403 grant_inactive); grant per ticket, 1-16 cameras in support_grant_cameras, <= 4 h, 2 streams, CA re-auth, cross-border consent, kick <= 5 s, both audit chains
- **Where (components, DB, API, UI):** platform app, media agent; app.support_grants, support_grant_cameras, consent_records; /api/v1/support-grants*, /admin/v1/support-grants*; /settings/support-access
- **Acceptance tests:** ADM-01, ADM-04 (T-SAAS-29, T-SAAS-32, T-SEC-28, T-FE-36)
- **External dependencies and risk:** Owner support policy; staff screen capture cannot be prevented, covered by policy and audit

#### SAAS-B3.10+B3.11: Customer Admin manages own company, sites, users, roles, devices, AI, events, billing

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P2-P7 completion (pages); P8 completion (custom roles)
- **Capability status:** PLANNED(P2); PLANNED(P8)
- **Gap:** Subscription, usage and role management incomplete; only four fixed roles
- **Solution:** Every page bound to a permission via page.meta.ts; custom roles from delegable permissions only (FK to key,delegable), built-ins immutable, T-level keys need scope all (422 scope_incompatible), feature roles.custom
- **Where (components, DB, API, UI):** apps/web, users module; identity.custom_roles, custom_role_permissions; /api/v1/roles*, /users*; /company, /sites, /users, /roles, /billing, /usage
- **Acceptance tests:** TEN-05, ISO-07 (T-SAAS-45, T-FE-10, T-SAAS-11)
- **External dependencies and risk:** None; escalation blocked by the delegable FK and a catalog test on built-in roles

#### SAAS-B3.12: Permissions at tenant, site and camera level on every API, list, SSE, alert and export

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P2 core (modes, matrix); P5 core (cameras mode); P6-P7 core (SSE, alerts) (● core gate of this phase)
- **Capability status:** PLANNED(P2); PLANNED(P5)
- **Gap:** Tenant and site scope only; outbox had no camera or recipient; no camera filter in lists, SSE or exports
- **Solution:** scope_mode all|sites|cameras; AccessScope required in every repository, ticket, SSE, notification and export; access groups via FK on is_access_group; outbox audience and channel_id; scope change calls MediaRevocation
- **Where (components, DB, API, UI):** principal, repositories, SSE, notify; identity.membership_*, app.camera_groups, jobs.outbox; GET,PUT /api/v1/users/{id}/scope; ScopePicker, /users
- **Acceptance tests:** ISO-06, ISO-08, ISO-09 (T-SCL-26, T-SEC-06, T-EVT-31, T-SEC-07)
- **External dependencies and risk:** None; a missed filter leaks, so the matrix adds a camera-scoped actor to every route

## 3. API operations (31)

Areas: admin-auth, admin-fleet, admin-support. ● = core. Full fields are in [API_SPECIFICATION.md](API_SPECIFICATION.md).

| Operation | Permission | Phase | Core | Summary |
|---|---|---|---|---|
| `POST /admin/v1/auth/activate` | @public | P2 | ● | Consume single-use 24 h activate or totp_reset token; activate sets the password; session stage=enroll |
| `POST /admin/v1/auth/login` | @public | P2 | ● | Password stage |
| `POST /admin/v1/auth/password/change` | stage=full | P2 |  | Change own password (added) |
| `GET /admin/v1/auth/session` | admin session | P2 | ● | Admin app bootstrap |
| `GET /admin/v1/auth/sessions` | stage=full | P2 |  | Own admin sessions |
| `DELETE /admin/v1/auth/sessions/{session_id}` | stage=full | P2 |  | Revoke own admin session |
| `POST /admin/v1/auth/totp` | stage=mfa | P2 | ● | Second factor; stage=full |
| `POST /admin/v1/auth/totp/recovery-codes` | stage=full | P2 | ● | Regenerate own recovery codes |
| `POST /admin/v1/auth/totp/{enroll\|confirm}` | stage=enroll | P2 | ● | TOTP enrolment only from an activate or totp_reset token session; confirm sets stage=full |
| `POST /admin/v1/auth/{reauth\|logout}` | stage=full | P2 | ● | Step-up (TOTP) or logout |
| `GET /admin/v1/capacity` | admin.capacity.read | P8 |  | Fill vs 5 budgets, estimate or measured; failover fill above 70 % (max 90 %) flagged |
| `GET /admin/v1/edge-health` | admin.edge_health.read | P3 |  | Fleet status; no host, IP or camera |
| `GET,POST /admin/v1/edge-releases` | admin.release.manage | P8 |  | List; create draft |
| `POST /admin/v1/edge-releases/{release_id}/{publish\|pause\|withdraw}` | admin.release.manage | P8 |  | Release state |
| `GET /admin/v1/media-nodes` | admin.media.read | P4 |  | Node health and load; no video |
| `PATCH /admin/v1/media-nodes/{node_id}` | admin.media.manage | P8 |  | Drain, activate, budgets |
| `GET /admin/v1/data-requests` | admin.tenant.close | P8 |  | Read view of closures and purges (tenant closure columns + tenant_purges; no definer) |
| `GET,POST /admin/v1/recoveries` | admin.recovery.handle | P8 |  | List cases; bind case to tenant |
| `POST /admin/v1/recoveries/{recovery_id}/{verify\|approve\|reject\|issue}` | admin.recovery.handle \| admin.recovery.approve | P8 |  | Two admins; issue invitation after 72 h |
| `GET,POST /admin/v1/support-grants` | admin.grant.request | P8 |  | List own; request (tenant from ticket; camera_ids only from camera refs shared on the ticket) |
| `GET /admin/v1/support-grants/{grant_id}` | admin.grant.use | P8 |  | Grant detail with granted cameras |
| `GET /admin/v1/support-grants/{grant_id}/evidence` | admin.grant.use | P8 |  | Evidence metadata in window |
| `POST /admin/v1/support-grants/{grant_id}/evidence/{evidence_kind}/{evidence_id}/open` | admin.grant.use | P8 |  | Inline open only |
| `POST /admin/v1/support-grants/{grant_id}/streams` | admin.grant.use | P8 |  | Open live view; max 2; no active grant = 403 grant_inactive, zero bytes |
| `DELETE /admin/v1/support-grants/{grant_id}/streams/{viewer_session_id}` | admin.grant.use | P8 |  | Close view |
| `POST /admin/v1/support-grants/{grant_id}/streams/{viewer_session_id}/renew` | admin.grant.use | P8 |  | Renew ticket, capped at grant end |
| `POST /admin/v1/support-grants/{grant_id}/withdraw` | admin.grant.request | P8 |  | Admin withdraws own pending request |
| `GET /admin/v1/support-tickets` | admin.ticket.read | P7 |  | Queue |
| `GET,PATCH /admin/v1/support-tickets/{ticket_id}` | admin.ticket.read \| admin.ticket.reply | P7 |  | Thread; status, assignee, priority |
| `POST /admin/v1/support-tickets/{ticket_id}/messages` | admin.ticket.reply | P7 |  | Reply public or internal |
| `POST /admin/v1/support-tickets/{ticket_id}/refs/{ref_id}/open` | admin.ticket.reply | P8 |  | Open a customer-shared bundle or diagnostic |

## 4. Data model (14 tables)

Full columns, keys and policies are in [DATABASE_SCHEMA.md](DATABASE_SCHEMA.md).

| Table | Migration | Phase | Purpose | RLS / erasure |
|---|---|---|---|---|
| `app.support_grants` | 0019; 0024 | P8 completion | Time-boxed, approved video and evidence access | TS+D (platform INSERT status=requested via definer; UPDATE withdrawn on own request and revoke columns) +E |
| `app.support_ticket_messages` | 0018 | P7 completion | Conversation; shared objects are typed rows in support_ticket_refs | TS (api SELECT adds visibility=public; platform SELECT, INSERT) +E |
| `app.support_ticket_refs` | 0018 | P7 completion; open action P8 (0019) | Objects a member shares on a ticket; opened only by platform.support_open_ref | TS (platform SELECT id, ticket_id, kind, shared_at only)+D(SELECT, platform.support_open_ref 0019) +E |
| `app.support_tickets` | 0018 | P7 completion | Customer support requests | TS (creator or support_ticket.read_all in app; platform SELECT + named UPDATE) +E |
| `platform.admin_credentials` | 0003 | P1 core | Admin password and TOTP; set only through admin_tokens (activate, password_reset), never by another admin | P |
| `platform.admin_recovery_codes` | 0003 | P1 core | Hashed admin MFA recovery codes | P |
| `platform.admin_sessions` | 0003 | P1 core | Admin browser sessions | P |
| `platform.admin_tokens` | 0003 | P1 core (schema); activation P2 core (WP 2.2) | Single-use admin activation, TOTP-reset and password-reset tokens | P |
| `platform.admin_users` | 0003 | P1 core | Platform administrators | P |
| `platform.cost_allocations` | 0026 | P11b | Closed monthly shared-pool allocation | P+D(DELETE, purge_step); erasure delete |
| `platform.cost_rates` | 0021 | P8 completion | Dated unit costs | P |
| `platform.security_incidents` | 0026 | P11a | Incident record with regulator clocks | P; erasure retain (no tenant_id column; affected_tenant_ids kept 5 y, counsel) |
| `platform.service_accounts` | 0003; 0009 FK; 0020 | P1 core; rotation P8 | One account per media agent, AI worker or ops job | P+D; region and az written only by app_platform (register bodies cannot set them) |
| `platform.settings` | 0003 | P1 core | Typed allowlisted settings, each with a consumer | P; named non-secret keys through definer |

## 5. Acceptance rows (4)

| Id | Title | Phase | Level | Here (stand-in) | Best status here | Pass criterion | Evidence artefact | Covers |
|---|---|---|---|---|---|---|---|---|
| ADM-01 | Super Admin data boundary | P2 core, extended P5 | L1 db | yes. No stand-in | PASS-LOCAL | app_platform SELECT on each forbidden column 42501; canaries (camera name, host, IP, hostname, user, event title) absent from every /admin/v1 response; counts, usage and health remain available | column test, canary scan | T-SAAS-29; B3, B19 |
| ADM-02 | Admin pages, settings, errors, jobs | P2 settings; P5; P8 | L1 | yes. No stand-in | PASS-LOCAL | 4 platform roles see only permitted pages; supported status not savable without evidence; no page requests video, events or evidence; unknown setting 422, each key has a consumer, old/new audited; exception with secret shown as class+route only; dead job retry requeues once | Playwright report | T-SAAS-41, T-SAAS-42, T-FE-37; B3, B25.11-13 |
| ADM-03 | Support tickets | P7 completion; ref open P8 | L1 e2e | yes. No stand-in | PASS-LOCAL | Create, reply, resolve, reopen <=14 d, close on both apps; other member without read_all 404, tenant B 404; internal notes invisible to app_api in DB; refs are typed rows (log_bundle, diagnostic, camera, event, export) shared explicitly; unshared ref 404; opening a ref (P8, platform.support_open_ref) needs the per-kind tenant permission and writes both chains | Playwright trace | T-SAAS-30, T-SAAS-31, T-FE-35; B2.21, B3.8 |
| ADM-04 | Support video grants | P8 completion | L1 media, isolation | yes. Stand-in: mock stream | PASS-LOCAL | No grant, other admin, other camera, before start, after end, widened scope, no reauth, cross_border (derived from admin_users.country vs region country) without consent: denied; admin stream without an active grant 403 grant_inactive with zero bytes; customer can only narrow or create an approved grant directly (no offered state); admin may withdraw an own request; cameras only from support_grant_cameras (1-16); max 4 h, 2 streams; revoke, expiry (+-5 s), admin disable, tenant block end video <=5 s and clear banner; both chains and access log show it | audit rows, kick timings | T-SAAS-32, T-SAAS-33, T-SEC-28, T-SCL-25, T-FE-36; B3.9, B19.17, B21 |

## Decisions referenced in this document

Full text from the decision log, which is authoritative.

- **D-001 Precedence** (P0): Order: owner brief B, lead rulings L1-L17, this log, area annexes, critic section 6, earlier designs, research, original plan. Where an annex, table, endpoint list or test text differs from this log, this log wins; use the alias list. *Why:* One source of truth for the merge. *Replaces:* All area decision lists as separate authorities.
- **D-026 Outbox audience and SSE filter** (P1): jobs.outbox has audience (scope|member|tenant), membership_id (required iff member), site_id, channel_id, required_permission and correlation_id from 0004. member = that membership, or holders of the topic's named read_all permission. tenant = any active member, with a payload carrying no ids. scope = channel rule; NULL channel uses the site rule; NULL site needs scope all. Each topic declares its audience in contracts. *Why:* Prevents hints for other cameras of a site; recipients are expressible. *Replaces:* Closes ops-C7; from L3.
- **D-035 Super-admin data view** (P2): app_platform sees only the column allowlist of SAAS annex 11 (adds companies, billing accounts, tickets to critic M2). Names of cameras, hosts, IPs, users, events, evidence stay hidden. expected_catalog.py must match exactly; canary test. *Why:* Super Admin must not see customer private data. *Replaces:* Closes saas-C8; from saas-D21; extends M2.
- **D-044 Tenant suspension** (P2): Only platform_owner, with re-auth, typed tenant ref and reason code. nonpayment needs restricted or expired plus notice, else 409 notice_not_met. Reactivation bumps stream epochs and rebuilds desired state. suspend_mode is orthogonal to closure and survives closing and purging; only platform_owner clears it. A tenant cannot start closure while suspended for security_abuse or legal_order (409 wrong_state). Applying legal_order to a closing tenant cancels the closure in the same transaction. *Why:* Security action separate from billing. *Replaces:* from saas-D9.
- **D-080 Session activity** (P2): SSE, keep-alive and stats posts never extend idle time; API calls and viewer renew do. Warning dialog 2 min before idle expiry. *Why:* Watched walls stay up, abandoned tabs expire. *Replaces:* from frontend-D16.
- **D-090 CSP and shell** (P1): Nonce CSP; HTML shell is dynamic and no-store; all data via FastAPI same origin. Static export with hash CSP is a documented fallback only. *Why:* Nonces force dynamic rendering. *Replaces:* Closes frontend-C1; from frontend-D17.
- **D-178 Editor tools** (P6): Tools, rule toggles and param forms come from GET /ai/modules ui_capabilities and JSON Schema; nothing is offered that the worker cannot run. Editor page is /cameras/[id]/ai. *Why:* No fake controls. *Replaces:* from frontend-D8; replaces /ai/configurations/[id].
- **D-210 Page registry** (P1): page.meta.ts per route (permission, scope, operationIds, phase, core, nav) generates nav, gates and sitemap. A route whose API is not built is absent from the build. *Why:* No frontend-only demo. *Replaces:* from frontend-D1.
- **D-211 Status freshness in UI** (P4): Any status older than 60 s by server clock without a continuous SSE connection renders Unknown (last value, time). *Why:* Truthful offline even on viewer network loss. *Replaces:* from frontend-D4.
- **D-213 Live grid** (P4): 16 tiles max; 9 at deviceMemory <= 8, 4 at <= 4; auto-reduce after 20 % dropped frames for 10 s; stop after 2 s off-screen or 30 s hidden. Grid is G4-full. *Why:* Low-end clients. *Replaces:* from frontend-D10.
- **D-215 Realtime** (P2): SSE GET /realtime/stream with hints only. One tab (Web Lock leader) holds it, BroadcastChannel fan-out, follower takes over after 25 s. Admin app polls 15 s. *Why:* HTTP limits and 5-stream cap. *Replaces:* from frontend-D15.
- **D-216 Time display** (P2): UTC on the wire; rows show their site's time with offset; filters send half-open UTC ranges; 23 h and 25 h days tested. *Why:* Multi-country tenants, DST safe. *Replaces:* from frontend-D18.
- **D-236 GOP-aware player** (P4): viewer-session create and renew return gop_ms. Join and renewal timeouts = max(8 s, gop_ms + 3 s); renewal starts at exp - max(90 s, 3 x timeout). No HLS fallback while ICE is connected and bytes flow ('waiting for key frame'). Latency targets are stated only for GOP <= 2 s. *Why:* A fixed 8 s timeout was shorter than the supported GOP. *Replaces:* Closes review MED-17; fixed 8 s join timeout.
