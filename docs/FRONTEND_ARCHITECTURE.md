# Frontend architecture (customer app and Super Admin)

> **Status: DESIGN.** Generated on 2026-11-26 from the reviewed blueprint v2. Nothing described here is implemented or tested yet; every capability is PLANNED, SIMULATED-ONLY, HARDWARE-DEPENDENT, PROVIDER-DEPENDENT, CLOUD-DEPENDENT, DEFERRED or UNAVAILABLE until its named test passes.
> Phase(s): P1, P2, P8. Where this document and [DECISIONS_LOG.md](DECISIONS_LOG.md) differ, the decision log wins (D-001).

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

## 2. Gap rows closed by this design (22)

Brief-B sections: 25. Full matrix: [GAP_MATRIX.md](delivery/GAP_MATRIX.md).

#### FE-B2-1: Login, registration, verification, reset, invitation and account recovery pages

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P2 core; P8 recovery (● core gate of this phase)
- **Capability status:** PLANNED(P2)
- **Gap:** Routes existed; region choice, document acceptance, expired token and recovery flows undefined.
- **Solution:** /register collects country, subdivision, home_region (GET /regions) and accepted documents; password and name only at /register/complete; uniform messages; /accept-invite; /account-recovery and cancel pages in P8.
- **Where (components, DB, API, UI):** features/auth; no table; /api/v1/auth/*, GET /api/v1/public/config; /login, /register, /verify-email, /reset-password, /accept-invite
- **Acceptance tests:** T-FE-08, T-SAAS-04, T-SAAS-05, TEN-02
- **External dependencies and risk:** SMTP sender for real mail; enumeration via timing (uniform 202)

#### FE-B2-2: Onboarding wizard from signup to live video and AI

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P2 API; P3 core page (● core gate of this phase)
- **Capability status:** SIMULATED-ONLY(P3)
- **Gap:** 11 steps named; no state machine, resume or block reasons.
- **Solution:** Wizard renders server-computed steps from GET /onboarding/state with blocked(code); PATCH stores only dismissed, skipped and site_id; edge step completes on first pairing start; live step needs status live and a decoded frame.
- **Where (components, DB, API, UI):** features/onboarding, tenancy module; app.companies onboarding columns; GET /api/v1/onboarding/state, PATCH /api/v1/onboarding; /onboarding
- **Acceptance tests:** T-FE-09, T-SAAS-07, TEN-03
- **External dependencies and risk:** None; state computation must stay < 100 ms (counts only)

#### FE-B25-7: Company settings, sites, data export and closure pages

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P2 core sites; P6 consents; P8 data and closure (● core gate of this phase)
- **Capability status:** PLANNED(P2)
- **Gap:** No site-delete safeguards, region display, consent tab, data export or closure flow.
- **Solution:** SiteForm with IANA timezone, country prefilled, subdivision; delete [R], 409 lists edges, recorders, cameras; region read-only; consents tab; /settings/data: tenant_data export, closure with typed ref, [R], cooling-off, cancel.
- **Where (components, DB, API, UI):** features/company, sites, data; no table; /api/v1/company, /sites, /consents, /exports, /company/closure; /settings/company, /sites, /settings/data
- **Acceptance tests:** T-FE-10, T-FE-34, T-SAAS-37
- **External dependencies and risk:** Legal retention text; accidental closure (typed ref, [R], cooling-off)

#### FE-B25-8: Edge management and recorder management pages

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P3 core; P5 sealed entry; P8 update and installer (● core gate of this phase)
- **Capability status:** SIMULATED-ONLY(P3)
- **Gap:** Command progress, pairing expiry, channel viewability and needs_reentry UX unspecified.
- **Solution:** Edge tabs status, recorders, commands, diagnostics, logs, version; pairing dialog with countdown and 6-digit match; installer CapabilityNotice until P8; DiscoverPanel, ManualForm, ChannelTable, CompatBadge; sealed form P5.
- **Where (components, DB, API, UI):** features/edge, recorders; no table; /api/v1/edges*, /edge-pairings*, /recorders*; /edge, /edge/[id], /edge/pair, /recorders, /recorders/[id]
- **Acceptance tests:** T-FE-11, T-FE-12, AC-04
- **External dependencies and risk:** Windows PC and real recorders for L2; code typed for the wrong device

#### FE-B10-1: Camera management pages

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P4 list core; P5 core detail and remove; P5 completion (● core gate of this phase)
- **Capability status:** SIMULATED-ONLY(P5)
- **Gap:** Fields, filters, bulk actions and schedules tab were not defined.
- **Solution:** CameraTable with section 10 fields as {value, source, as_of}; URL filters and facets; groups; schedules tab; BulkBar with per-row result; remove dialog lists side effects (scope rows, rule targets, AI paused).
- **Where (components, DB, API, UI):** features/cameras; no table; /api/v1/cameras*, /camera-groups*, /schedules; /cameras, /cameras/[id], /camera-groups, /settings/schedules
- **Acceptance tests:** T-FE-13, T-EVT-10, T-EVT-12, CAM-02
- **External dependencies and risk:** None; bulk partial failure shown per row

#### FE-B10-2: Live monitoring: single view, grid, renewal, fallback and quality stats

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P4 core single view; G4-full grid and stats (● core gate of this phase)
- **Capability status:** SIMULATED-ONLY(P4)
- **Gap:** Caps fixed at 16; fixed 8 s join timeout; no client QoE, IP-change or revoke state.
- **Solution:** WhepClient with timeout max(8 s, gop_ms+3 s), make-before-break renewal, no HLS fallback while ICE flows; Unknown after 60 s stale; 'not confirmed by media node' after 60 s; grid 1/4/9/16 by deviceMemory and stats in G4-full.
- **Where (components, DB, API, UI):** packages/player, features/live; viewer_sessions.qoe; /viewer-sessions*, /viewer-sessions/{id}/stats; /live, /live/[id]
- **Acceptance tests:** T-FE-14, T-FE-15, T-FE-16, T-FE-17, T-MEDIA-08
- **External dependencies and risk:** Low RAM here (gate uses 4 tiles); iOS WHEP unverified until P9

#### FE-B11-1: AI modules catalogue and zone and rule editor pages

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P6 core; line and entry/exit P6 completion (● core gate of this phase)
- **Capability status:** PLANNED(P6)
- **Gap:** Polygon draw only; no card states, line tool, rule form, conflict or aspect-ratio handling.
- **Solution:** ModuleCatalog cards (no controls when planned or unavailable); /cameras/[id]/ai: SVG in DAR viewBox, polygons, 8 colour tokens with dash, undo, If-Match merge, RuleForm; line tool only if ui_capabilities lists it.
- **Where (components, DB, API, UI):** features/ai, packages/zone-editor; no table; GET /api/v1/ai/modules, PUT /cameras/{id}/ai-layout; /ai, /cameras/[id]/ai
- **Acceptance tests:** T-FE-18, T-FE-19, T-FE-20, T-FE-21, T-FE-22, AIM-04
- **External dependencies and risk:** None; editor and worker direction mismatch (shared vectors)

#### FE-B14-1: Events and alerts pages: list, detail, inbox, preferences, rules, deliveries

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P7 core list and inbox; P7 completion; push P9 (● core gate of this phase)
- **Capability status:** PLANNED(P7)
- **Gap:** Routes only; no filter model, bell, landing, preference matrix, escalation or delivery UI.
- **Solution:** /events with URL filters and virtual rows; detail with zones of its revision and ActionTimeline; bell, inbox, coalesced toasts, /n/[id]; ack and resolve P7 full; PreferenceMatrix, alert rules, DeliveryLog; push card Planned.
- **Where (components, DB, API, UI):** features/events, notifications; no table; /api/v1/events*, /notifications*, /me/notification-preferences, /notification-rules; /events, /notifications
- **Acceptance tests:** T-FE-23, T-FE-24, T-FE-25, T-EVT-30, AC-16
- **External dependencies and risk:** Browser push services (P9); alert storms (one toast per 5 s plus counter)

#### FE-B16-1: Evidence page: secure preview, signed download, delete and export

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P6 core preview in event detail; P7 gallery
- **Capability status:** PLANNED(P7)
- **Gap:** Route only; expiry, partial clip and permission states undefined.
- **Solution:** Gallery fetches a fresh access URL per open (no URL lists), lightbox, partial and expired tiles, 'No evidence access' placeholder for viewers, delete with typed confirm and [R], export via /exports; integrity badge.
- **Where (components, DB, API, UI):** features/evidence; no table; /api/v1/evidence*, /evidence/access-batch, /exports; /evidence, /events/[id]
- **Acceptance tests:** T-FE-28, T-MEDIA-44, ISO-13
- **External dependencies and risk:** None; presigned URL sharing window 5 min (accepted)

#### FE-B9-1: Recording playback, settings and local NVR versus cloud recording distinction

- **Status in first plan:** MISSING
- **Phase:** P5 three panels; P10 timeline and settings
- **Capability status:** PLANNED(P5); DEFERRED(P10)
- **Gap:** No recording UI; the plan never separated recorder recording from cloud recording.
- **Solution:** Camera page shows three panels: recorder local recording ('Reported by recorder'), event clips, continuous cloud recording; /recordings timeline, gaps, playback and range export, and per-camera settings with estimate only in P10.
- **Where (components, DB, API, UI):** features/recordings, cameras; recording_configs (P10); /cameras/{id}/recording, /recordings/*, playback-sessions; /cameras/[id], /recordings
- **Acceptance tests:** T-FE-29, T-MEDIA-22, RCD-01, RCD-05
- **External dependencies and risk:** Validated recorder models for NVR facts; customer assumes we control NVR schedule

#### FE-B25-10: Reports page

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P7 completion
- **Capability status:** PLANNED(P7)
- **Gap:** No parameters, timezone, coverage rule or empty state.
- **Solution:** Report cards events_summary, camera_uptime, ai_activity and usage from camera_daily_stats; ranges in site timezone; CSV via export_jobs kind report with UTC and local columns; 'Insufficient data' below 90 % coverage.
- **Where (components, DB, API, UI):** features/reports; app.camera_daily_stats; GET /api/v1/reports/{report_key}, /exports; /reports
- **Acceptance tests:** T-FE-30, T-EVT-46, T-EVT-47, RPT-01
- **External dependencies and risk:** None; unknown (our fault) excluded and shown as coverage

#### FE-B3-1: Users and roles pages with tenant, site and camera scope

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P2 completion; P5 cameras mode; P8 custom roles
- **Capability status:** PLANNED(P2)
- **Gap:** Site scope only; no camera scope picker, effective-access preview or custom role editor.
- **Solution:** ScopePicker all/sites/cameras with access groups (cameras mode P5); effective-access preview; read-only role matrix; custom role editor P8 with scope_incompatible; ReauthDialog on member, role and scope writes; last_admin guard.
- **Where (components, DB, API, UI):** features/users; no table; /api/v1/users*, /invitations, /roles, /users/{id}/effective-access; /users, /roles
- **Acceptance tests:** T-FE-31, T-SAAS-10, T-SAAS-11
- **External dependencies and risk:** None; camera picker empty before P5 (enabled when cameras exist)

#### FE-B2-4: Support pages: tickets, shared references, grant approval

- **Status in first plan:** MISSING
- **Phase:** P7 completion; P8 grants
- **Capability status:** PLANNED(P7)
- **Gap:** No ticket UI or data.
- **Solution:** /support list, new ticket (category, priority, shared refs to camera, event, diagnostic, log bundle, export), thread, status; no file upload, secret-paste warning; /settings/support-access grant approval and revoke (P8).
- **Where (components, DB, API, UI):** features/support; app.support_tickets, support_ticket_refs; /api/v1/support-tickets*, /support-grants*; /support, /support/new, /support/[id]
- **Acceptance tests:** T-FE-35, T-FE-36, T-SAAS-30, T-SAAS-31
- **External dependencies and risk:** Support staffing and SLA; social engineering around grants (ticket and staff shown)

#### FE-B25-11: Admin: customer management, subscription management, platform overview

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P2 full (WP 2.5); P5 overview; P7 dunning
- **Capability status:** PLANNED(P2)
- **Gap:** Routes only; no overview API, admin session endpoint or activation screens.
- **Solution:** Admin login, TOTP and activation screens; tenants list and detail (allowlisted columns); SuspendDialog (impact, typed ref, reason); plan version editor (publish owner-only); change decisions, dunning worklist; overview P5.
- **Where (components, DB, API, UI):** apps/admin features; column allowlist; /admin/v1/auth/*, /tenants*, /plans*, /subscription-changes, /dunning/*, /overview; admin /tenants, /plans
- **Acceptance tests:** T-FE-37, T-FE-27, T-SAAS-29, ADM-02
- **External dependencies and risk:** None; suspend mistake (typed ref, reason, platform_owner only)

#### FE-B25-12: Admin: edge health, media health, AI usage and storage usage

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P3-P8
- **Capability status:** PLANNED(P5)
- **Gap:** AI workers and storage pages absent; media page thin.
- **Solution:** /edge-health (P3), /media with node budgets, fill and drain (P4 read, P8 actions), /ai workers, modules, evaluations and rollouts, /usage?meter=storage_bytes, /capacity; numbers only, never video, events or names.
- **Where (components, DB, API, UI):** apps/admin; platform views; /admin/v1/edge-health, /media-nodes, /ai-workers, /ai-modules, /usage, /capacity; admin /media, /ai, /usage
- **Acceptance tests:** T-FE-37, T-SCL-57, T-SAAS-28
- **External dependencies and risk:** None; cost and capacity figures are estimates, labelled

#### FE-B25-13: Admin: recorder compatibility, system configuration, audit logs, support management

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P2 settings, audit; P5 registry; P7 tickets; P8 system, grants
- **Capability status:** PLANNED(P2)
- **Gap:** No evidence enforcement in registry UI, errors or dead-letter view, ticket queue or grant viewer.
- **Solution:** RegistryEditor disables supported without a passing L2 run; /config typed settings, retention caps, legal documents; /system health, errors, jobs, backups, keys, correlation; audit verify; ticket queue; grant viewer watermarked.
- **Where (components, DB, API, UI):** apps/admin; catalog.recorder_compatibility, platform.settings; /admin/v1/compatibility*, /settings, /system/*, /audit-logs, /support-*; admin pages
- **Acceptance tests:** T-FE-37, T-FE-36, T-SAAS-41, T-SAAS-42, REC-03
- **External dependencies and risk:** None; error logs may hold PII (redacted at source)

#### FE-B25-1: Two distinct applications (customer and Super Admin)

- **Status in first plan:** COVERED
- **Phase:** P1 core (● core gate of this phase)
- **Capability status:** PLANNED(P1)
- **Gap:** None; separate apps, hosts, cookies and builds already decided.
- **Solution:** apps/web on app.<d> and apps/admin on admin.<d> with separate cookies (__Host-aiv_sid, __Host-aiv_adm), builds and API prefixes; shared packages only (ui, api-client, player, zone-editor); admin built only in its profile.
- **Where (components, DB, API, UI):** apps/web, apps/admin, packages/*; no table; /api/v1, /admin/v1; both shells
- **Acceptance tests:** T-FE-01, T-FE-27, ISO-03
- **External dependencies and risk:** None; two builds cost RAM on this PC

#### FE-B25-2: Page structure, navigation and component hierarchy

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P1 core (● core gate of this phase)
- **Capability status:** PLANNED(P1)
- **Gap:** Route list without per-page API, phase, scope navigation or component ownership rule.
- **Solution:** page.meta.ts per route (permission, scope, operationIds, phase) generates nav, gates and sitemap; route absent from the build until its API exists; app > AppShell > feature page > feature components > ui; no cross-feature imports.
- **Where (components, DB, API, UI):** AppShell, SideNav, PermissionGate, page registry; no table; GET /auth/session, /admin/v1/auth/session; all routes
- **Acceptance tests:** T-FE-01, T-FE-02, T-FE-03, FEX-01
- **External dependencies and risk:** None; meta drift blocked by repo test

#### FE-B25-4: Loading, empty, error, stale and forbidden states and error mapping

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P1 core kit; P4 core stale rule (● core gate of this phase)
- **Capability status:** PLANNED(P1)
- **Gap:** States named without timings, freshness rule, 403 vs 404 rule or UI map of error codes.
- **Solution:** QueryBoundary kit: skeleton at 150 ms, cached data kept on error, status older than 60 s Unknown, no API call when forbidden, identical NotFound for other tenant; mapApiError exhaustive over contracts errors; request id shown.
- **Where (components, DB, API, UI):** QueryBoundary, StaleBanner, useFreshStatus, packages/api-client; no table; as_of on reads; all pages
- **Acceptance tests:** T-FE-04, T-FE-05, T-FE-44, T-SCL-54
- **External dependencies and risk:** None; false online if the stale rule is skipped (RK-18)

#### FE-B25-5: Responsive behaviour on phone, tablet, desktop and wall; low-RAM budgets

- **Status in first plan:** MISSING
- **Phase:** P1 kit; P4 budgets; P5 visual checks
- **Capability status:** PLANNED(P1)
- **Gap:** No breakpoints, per-page rule or page, heap and media budgets.
- **Solution:** Breakpoints 768 and 1024, mobile bottom bar, wall mode; zone editor read-only with coordinate table below 768; grid caps by deviceMemory; Playwright asserts page and heap budgets; lazy hls.js, charts and timeline.
- **Where (components, DB, API, UI):** packages/ui layout, player; no table; no API; all pages, /live
- **Acceptance tests:** T-FE-06, T-FE-15, T-FE-45, T-FE-46, FEX-04
- **External dependencies and risk:** Real phones and iOS for L2 (P9); budgets are estimates until measured

#### FE-B25-6: Real API integration (no frontend-only demo) and realtime updates

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P1 core; P2 core SSE (● core gate of this phase)
- **Capability status:** PLANNED(P1)
- **Gap:** Drift test only; runtime mocks possible; SSE topics, leader takeover and audience missing.
- **Solution:** page.meta API list checked against committed OpenAPI; mock libraries banned outside tests; e2e asserts X-AIV-Build; SSE /realtime/stream hints only with outbox audience, Web Lock leader, 25 s takeover; admin polls 15 s.
- **Where (components, DB, API, UI):** packages/api-client, realtime module; jobs.outbox; GET /api/v1/realtime/stream, openapi/*.json; all pages
- **Acceptance tests:** T-FE-01, T-FE-05, T-FE-07, T-FE-43, ISO-08
- **External dependencies and risk:** None; proxy buffering of SSE (Caddy flush tested)

#### FE-B25-14: Accessibility

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P1 kit; P2-P6 checks
- **Capability status:** PLANNED(P1)
- **Gap:** WCAG AA and axe named; no non-drag editor path, shortcut or timeout rules.
- **Solution:** WCAG 2.2 AA target: non-drag zone editing (2.5.7), focus-scoped shortcuts, 24 px targets, idle warning 2 min before expiry, coalesced live region; axe per route and theme; keyboard-only M1-SIM path; no conformance claim.
- **Where (components, DB, API, UI):** packages/ui, zone-editor, player; no table; no API; all pages
- **Acceptance tests:** T-FE-40, T-FE-41, FEX-06
- **External dependencies and risk:** Manual screen-reader audit; axe finds only part of the issues

## 3. API operations (0)

No operation area is owned by this document; see [API_SPECIFICATION.md](API_SPECIFICATION.md).

## 4. Data model (0 tables)

No table is owned by this document; see [DATABASE_SCHEMA.md](DATABASE_SCHEMA.md).

## 5. Acceptance rows (6)

| Id | Title | Phase | Level | Here (stand-in) | Best status here | Pass criterion | Evidence artefact | Covers |
|---|---|---|---|---|---|---|---|---|
| FEX-01 | Navigation per role/scope and no runtime mocks | P2 core | L1 e2e-ui | yes. No stand-in | PASS-LOCAL | Nav set equals the table for 8 role/scope pairs; hidden URL shows Forbidden and issues 0 data requests; every data response carries X-AIV-Build; 0 msw/faker in production chunks | HAR, chunk scan | T-FE-02, T-FE-07; B25 |
| FEX-02 | State kit on every data route, both apps | P1 core kit; P5-P8 | L1 component | yes. MSW only in component tests | PASS-LOCAL | Loading, empty, error with request_id, forbidden, not found per page.meta; null fields never shown as 0; cached rows stay on 500; 360, 768, 1440 px stories; no mock data in apps | Vitest report | T-FE-04, T-SCL-54; B25 |
| FEX-03 | Stale UI rule and SSE leader | P2 SSE; P4 core stale | L1 e2e-ui | yes. Stand-in: fault proxy | PASS-LOCAL | StaleBanner <=35 s, every badge Unknown(last) <=60 s, recovers <=5 s, never online while stale; 4 tabs 1 connection, takeover <=25 s without missed hints; tenant switch closes all and clears caches | Playwright trace | T-FE-05, T-FE-43; B22, B25 |
| FEX-04 | Responsive, visual regression, performance budgets | P4 budgets; P5 | L1 e2e-ui | partial. CI keeps own baseline | PASS-LOCAL (devices AWAITING-HARDWARE) | 360/768/1024/1440/2560: no page x-scroll, targets >=24 px, cards below 768; 24 masked shots diff <=0.01; JS per route class within budget, LCP/INP recorded as measured on local next start | fe-budgets.json, shots | T-FE-06, T-FE-45, T-FE-46; B25 |
| FEX-05 | Localisation, RTL, time zones | P2; P5 | L1 e2e | yes. Stand-in: pseudo locales | PASS-LOCAL | All non-user text marked in en-XA, no clip at +35 %; 0 physical-direction classes; video, zones, axes stay ltr; site, browser, UTC right for 4 zones across DST | report | T-FE-38, T-FE-39; B1, B25 |
| FEX-06 | Accessibility checks and keyboard-only M1-SIM path | P2; P6 | L1 e2e-ui | partial. Screen reader review external | PASS-LOCAL (audit AWAITING-OWNER) | 0 serious or critical axe findings on every route, dark and light, both apps; signup to active zone by keyboard only, focus visible; no conformance wording | axe JSON | T-FE-40, T-FE-41; B25.14 |

## Decisions referenced in this document

Full text from the decision log, which is authoritative.

- **D-001 Precedence** (P0): Order: owner brief B, lead rulings L1-L17, this log, area annexes, critic section 6, earlier designs, research, original plan. Where an annex, table, endpoint list or test text differs from this log, this log wins; use the alias list. *Why:* One source of truth for the merge. *Replaces:* All area decision lists as separate authorities.
- **D-026 Outbox audience and SSE filter** (P1): jobs.outbox has audience (scope|member|tenant), membership_id (required iff member), site_id, channel_id, required_permission and correlation_id from 0004. member = that membership, or holders of the topic's named read_all permission. tenant = any active member, with a payload carrying no ids. scope = channel rule; NULL channel uses the site rule; NULL site needs scope all. Each topic declares its audience in contracts. *Why:* Prevents hints for other cameras of a site; recipients are expressible. *Replaces:* Closes ops-C7; from L3.
- **D-080 Session activity** (P2): SSE, keep-alive and stats posts never extend idle time; API calls and viewer renew do. Warning dialog 2 min before idle expiry. *Why:* Watched walls stay up, abandoned tabs expire. *Replaces:* from frontend-D16.
- **D-090 CSP and shell** (P1): Nonce CSP; HTML shell is dynamic and no-store; all data via FastAPI same origin. Static export with hash CSP is a documented fallback only. *Why:* Nonces force dynamic rendering. *Replaces:* Closes frontend-C1; from frontend-D17.
- **D-178 Editor tools** (P6): Tools, rule toggles and param forms come from GET /ai/modules ui_capabilities and JSON Schema; nothing is offered that the worker cannot run. Editor page is /cameras/[id]/ai. *Why:* No fake controls. *Replaces:* from frontend-D8; replaces /ai/configurations/[id].
- **D-210 Page registry** (P1): page.meta.ts per route (permission, scope, operationIds, phase, core, nav) generates nav, gates and sitemap. A route whose API is not built is absent from the build. *Why:* No frontend-only demo. *Replaces:* from frontend-D1.
- **D-211 Status freshness in UI** (P4): Any status older than 60 s by server clock without a continuous SSE connection renders Unknown (last value, time). *Why:* Truthful offline even on viewer network loss. *Replaces:* from frontend-D4.
- **D-213 Live grid** (P4): 16 tiles max; 9 at deviceMemory <= 8, 4 at <= 4; auto-reduce after 20 % dropped frames for 10 s; stop after 2 s off-screen or 30 s hidden. Grid is G4-full. *Why:* Low-end clients. *Replaces:* from frontend-D10.
- **D-215 Realtime** (P2): SSE GET /realtime/stream with hints only. One tab (Web Lock leader) holds it, BroadcastChannel fan-out, follower takes over after 25 s. Admin app polls 15 s. *Why:* HTTP limits and 5-stream cap. *Replaces:* from frontend-D15.
- **D-216 Time display** (P2): UTC on the wire; rows show their site's time with offset; filters send half-open UTC ranges; 23 h and 25 h days tested. *Why:* Multi-country tenants, DST safe. *Replaces:* from frontend-D18.
- **D-236 GOP-aware player** (P4): viewer-session create and renew return gop_ms. Join and renewal timeouts = max(8 s, gop_ms + 3 s); renewal starts at exp - max(90 s, 3 x timeout). No HLS fallback while ICE is connected and bytes flow ('waiting for key frame'). Latency targets are stated only for GOP <= 2 s. *Why:* A fixed 8 s timeout was shorter than the supported GOP. *Replaces:* Closes review MED-17; fixed 8 s join timeout.
