# Archived gap-closure annex: frontend

> Superseded where docs/DECISIONS_LOG.md differs.

## FE.1 Conventions

- Two Next 16.4.6 apps (`apps/web`, `apps/admin`). HTML is a thin `no-store`, nonce-CSP shell. All data goes through `packages/api-client` to FastAPI on the same origin. Prefixes `/api/v1` and `/admin/v1` are omitted below. Nothing here is implemented yet.
- **No frontend-only page:** each `page.tsx` has `page.meta.ts {route, permission, scope, api:[operationId], phase, core, nav}`. Nav, PermissionGate, `docs/frontend/sitemap.json` and T-FE-01 are generated from it. A route whose API is not built is absent from the build. A known but unavailable capability renders `CapabilityNotice(status)` with no control.
- **State kit** (`QueryBoundary`, every data route; the tables list only extras):
  - **L** skeleton after 150 ms.
  - **E** reason plus next action, only if permitted.
  - **X** code, message, request_id, Retry; cached data stays visible.
  - **S** StaleBanner; any status older than 60 s shows "Unknown (last: …)".
  - **F** missing permission: Forbidden, no API call made. Out of scope or other tenant: NotFound, identical.
- **Responsive:** T table to cards <768. D master/detail to tabs <1024. G grid 4/2/1. Fm form ≤640 px. W wide editor, read-only plus coordinate table <768.
- **Phase:** `c` = core for M1.

## FE.2 Customer sitemap

| Route | Purpose: main components | Permission | API | Extra states | R | Ph |
|---|---|---|---|---|---|---|
| /login | LoginForm, PublicBanner | public | POST /auth/login; GET /public/config | uniform failure, lock countdown | Fm | 2c |
| /register, /verify-email | RegisterForm, VerifyResult | public | POST /auth/register(/complete) | signup off, token expired | Fm | 2c |
| /forgot-password, /reset-password, /accept-invite | token forms | public | POST /auth/password/*, /auth/invitations/* | used token, wrong-account invite | Fm | 2 |
| /select-tenant, /blocked | TenantList, BlockedNotice | session | GET /auth/session; POST /auth/switch-tenant | no membership; blocked (CA keeps export) | Fm | 2 |
| /overview | KpiStrip, SiteHealth, RecentEvents, UsageStrip | site.read | GET /overview, /events | no site: onboarding CTA | G | 5 |
| /onboarding | Stepper, step panels | edge.pair | GET /onboarding/state, PATCH /onboarding, step APIs | FE.4 | Fm | 3c |
| /live | LiveToolbar, LiveGrid, CameraPicker, EventRail | live.view | GET /cameras; POST /cameras/{id}/viewer-sessions; renew, stats, DELETE | per tile, FE.5 | G | 4c |
| /live/[id] | SinglePlayer, StatsPanel, ZoneOverlay, Snapshot | live.view | above + GET /cameras/{id}/health; POST …/snapshots | no_frame_source | D | 4c |
| /cameras | CameraTable, FilterBar(q, site, recorder, group, status, AI, recording), BulkBar | camera.read | GET /cameras, /camera-groups; POST …/forwarding | no recorder: CTA | T | 5c |
| /cameras/[id] | tabs overview, stream, ai, schedule, events, diagnostics | camera.read/manage | GET,PATCH,DELETE; /health /streams /forwarding /reconnect /stream-test | age per field; typed remove | D | 5c |
| /camera-groups | GroupEditor | group.manage | CRUD /camera-groups | - | T | 5 |
| /sites(/[id]) | SiteTable, SiteForm(tz, address) | site.* | CRUD /sites | delete 409 lists dependents | T | 2c |
| /edge(/[id]) | EdgeTable; tabs status, recorders, commands, diagnostics, logs, version | edge.read | GET /edges*; POST commands, diagnostics, logs, revoke, transfer | command expired; version tab has no update button until its API exists | D | 3c |
| /edge/pair | PairingCode(15 min), InstallGuide(sha256), ConfirmMatch(6 digits) | edge.pair | POST /sites/{id}/edge-pairing-codes; /edge-pairings/{id}(/confirm, reject, cancel) | expired, burned, rejected | Fm | 3c |
| /recorders(/new, /[id]) | DiscoverPanel, ManualForm, SealedCredentialForm, ChannelTable, CompatBadge | recorder.* | CRUD /recorders; PUT credentials; POST test, enumerate, channels/register; POST /edges/{id}/discovery; GET sealing-key | edge offline disables tests; breaker countdown; needs_reentry | D | 3c/5 |
| /compatibility | CompatTable + evidence date | recorder.read | GET /compatibility | "no model validated" | T | 5 |
| /ai | ModuleCatalog, AiStatusTable | ai.read | GET /ai/modules, /status, /configurations | planned card: no control | G | 6c |
| /ai/configurations/[id] | RuleForm, ZoneEditor, WeekScheduleEditor, ActivateBar | ai.read/manage | GET,PATCH,DELETE; PUT zones; POST activate, pause | stale scene, 412 merge | W | 6c |
| /events(/[id]) | FilterBar, EventTable, EventDetail, ActionTimeline, ClipPlayer | event.* | GET /events*, summary; POST ack, resolve, false-positive, reopen, comments, bulk, export; evidence access | evidence pending, partial, failed, expired, denied | D | 6c; clip, export, bulk 7 |
| /evidence | Gallery, Lightbox | evidence.* | GET /evidence; POST access; DELETE | expired tile | G | 7 |
| /recordings | FE.6 | recording.read | timeline, playback-sessions, exports | route absent without entitlement | W | 10 |
| /reports | ReportCard, RangePicker | report.* | GET,POST /reports; /events/export | no data in range | Fm | 7 |
| /notifications, /n/[id] | Inbox, PushLanding | notification.read | GET /notifications; POST read | wrong tenant: switch prompt | T | 7c |
| /settings/profile | Profile, Password, Sessions, LeaveCompany | self | /me, /auth/sessions, /auth/password/change | last_admin | Fm | 2 |
| /settings/notifications | PreferenceMatrix, WebPushCard, DeliveryLog | self | /notification-preferences, /push-subscriptions, /notification-deliveries | provider pending, push denied/unsupported | T | 7 |
| /settings/alert-rules | RuleTable, RuleEditor, EscalationSteps | notification.manage | CRUD /notification-rules, /notification-channels(/test) | - | D | 7 |
| /settings/company, /retention | CompanyForm(country, region read-only), RetentionForm | company.*, retention.manage | /company, /retention-policies | plan clamp notice | Fm | 2, 7 |
| /settings/recording | PolicyForm, WeekScheduleEditor, StorageEstimator | recording.manage | /recording-policies | not in plan | Fm | 10 |
| /settings/support-access | GrantRequestCard, ActiveGrants, History | support_grant.manage | /support-grants(/approve, deny, revoke) | expired while open | T | 8 |
| /settings/data | ExportPanel, DeleteAccountFlow | CA | /data-exports, /account-deletion | building, ready, expired; cooling-off | Fm | 8 |
| /users, /roles | UserTable, InviteDialog, ScopePicker, RoleMatrix | user.* | /users, /invitations, /roles | seat limit, last_admin | T | 2 |
| /billing | tabs plan, usage, invoices, payments | subscription.*, usage.read | /subscription, /plans, /usage(/metrics), /invoices, /payments; change-preview, changes | price unset: "Contact us" | D | 2; change, invoice 8; pay 10 |
| /audit | AuditTable, ChainVerify | audit.read | /audit-logs(/verify, export) | chain broken alert | T | 2 |
| /support(/new, /[id]) | TicketList, Form, Thread | ticket permissions (SAAS) | /support-tickets | - | D | 8 |

**Navigation.** Server-computed `effective_permissions` are already reduced by scope; the client never recomputes them.

| Role / scope | Items |
|---|---|
| CA (all) | Monitor: Overview, Live, Events, Evidence. Setup: Sites, Edge, Recorders, Cameras, AI. Insight: Reports, Usage. Admin: Users, Billing, Audit, Settings, Support |
| SM (all, sites) | as CA without Users, Billing, Audit, company, retention, support-access, data |
| SO (all, sites) | Overview, Live, Events, Evidence, Cameras; Edge, Recorders, AI read-only; Reports |
| SO (cameras) | Overview (camera cards), Live, Events, Evidence, Cameras; no site-level pages |
| V (all, sites) / V (cameras) | Overview, Live, Events, Cameras read-only / Live, Events |

Mobile bottom bar: Live, Events, Alerts, More. Ctrl+K palette uses nav plus `/cameras?q=` and `/sites?q=`. The company picker appears only when >1 company.

## FE.3 Super-admin sitemap (own host, cookie, TOTP; polls 15 s while visible, no SSE)

| Route | Components | Permission | API | Ph |
|---|---|---|---|---|
| /login, /totp(/enroll) | Password, Totp, RecoveryCodes | public/stage | /auth/* | 2c |
| /overview | TenantCounts, Cameras, Recorders, EdgeHealth, MediaHealth, ErrorTrend | tenant.read | GET /overview, /system/health | 5 |
| /tenants(/[id]) | Table; tabs summary, subscription, overrides, usage, edges, tickets, audit; SuspendDialog(mode, reason, impact) | tenant.read, tenant.suspend | /tenants* | 2c |
| /plans(/[key]) | PlanVersionEditor, EntitlementGrid | subscription.manage | /plans* | 2 |
| /subscriptions, /invoices | ChangeQueue, InvoiceTable | subscription.manage | /subscriptions, /invoices | 8 |
| /usage | TopConsumers, per-tenant meters, cost attribution | usage.read | /usage, /tenants/{id}/usage | 5, 8 |
| /edge-health, /media | EdgeTable; NodeTable, Streams | edge_health.read | /edge-health, /media-nodes | 5 |
| /ai | Workers, ModuleAvailability, ModelVersions, AI-seconds | ai_module.manage | /ai-modules, /ai-workers | 6 |
| /storage | StorageByTenant, retention lag | usage.read | /usage?meter=storage_bytes | 7 |
| /compatibility | RegistryEditor (evidence required for supported) | compat.manage | /compatibility | 5 |
| /system | tabs errors, jobs, dead-letter, deliveries | platform_ops | /system/errors, /jobs, /deliveries | 8 |
| /config | allowlisted settings, banner | config.manage | /settings | 5 |
| /support(/[id]), /grants/[id]/view | Tickets, GrantRequestForm, WatermarkedPlayer | support_grant.* | /support-tickets, /support-grants(/stream, /evidence) | 8 |
| /data-requests | export and deletion queue | owner | /data-requests | 8 |
| /audit, /admins, /service-accounts, /me/security | tables | owner; self | /audit-logs, /admins, /service-accounts, /auth/sessions | 2 |

State kit applies. Desktop first; T below 1024. `/grants/[id]/view` is empty without an approved, unexpired grant plus re-auth ≤10 min. It burns in admin id, tenant ref and UTC time.

## FE.4 Onboarding FSM

Steps: company, site, edge_code, edge_install, edge_confirm, recorder_find, recorder_auth, channels, stream_test, forward_live, ai, done. Each is locked, ready, in_progress, blocked(code), done or skipped, **computed by the server from data**. Only `companies.onboarding {dismissed_at, skipped[], site_id}` is stored. The UI opens the first non-done step, shows "checked hh:mm:ss", and refetches on `pairing|command|edge|recorder|camera` hints (poll 3 s without SSE). Channels: none preselected; non-viewable codecs show detected values and the fix. `forward_live` is done only when CameraStatus=live **and** a frame decoded here. `stream_test` text says "recorder to edge".

## FE.5 Live grid and single camera

- Layouts 1, 4, 9, 16; page, site, group and layout live in the URL. Tour ≥20 s. Start stagger 150 ms, ≤4 connects at once.
- Cap: 16; 9 if `deviceMemory`≤8; 4 if ≤4. Auto-reduce one step after 20 % dropped frames for 10 s, with a notice. Stop after 2 s off-screen or 30 s hidden.
- Viewer session is kept 20 s after a tile leaves, so paging does not exhaust the rate limit.
- Tile: name, site, CameraStatus, REC/AI badges, "support viewing" chip. A frozen frame always carries "Last frame hh:mm:ss". Stats every 2 s locally; aggregate posted every 30 s.
- Keys while the grid has focus: arrows move, Enter opens, F fullscreen, 1/4/9/6 layout. No PTZ, audio or main/sub switch in v1 (one forwarded profile).

## FE.6 Zone editor and recording timeline

**Zone editor** (`packages/zone-editor`, SVG `viewBox="0 0 1000 1000*h/w"`, `meet`; stored points = svg/(W,H), 5 decimals)
- Tools: select, polygon, line, pan/zoom 1-8x. List: name, colour, kind, rule toggles (only those in the module's `ui_capabilities`), enabled, duplicate, delete.
- Polygon rules: restricted, entry, exit. Line = exactly P1,P2 + `direction a_to_b|b_to_a|both`. Side test `s=(x2-x1)(qy-y1)-(y2-y1)(qx-x1)`; A is s<0, B is s>0; a_to_b is A to B. The sign survives positive x/y scaling, so the worker can test normalized points. The arrow normal `(-dy,dx)` is computed in pixel space.
- Colours: 8 tokens `zone-1..8`, each with a dash pattern and label. Undo/redo 100 steps, drags and nudges coalesced 500 ms.
- Keys (editor focus only, WCAG 2.1.4): P, L, F2, D flip, Insert, Delete, arrows 0.005 / Shift 0.02 / Alt 0.001, Esc, Ctrl+Z/Y. Non-drag path (2.5.7): click vertex then click target, or the coordinate table.
- Validation shared with the server (`contracts/vectors/geometry.json`): 3-32 points, simple, edge ≥0.01, area ≥0.0005, line ≥0.05, ≤16 zones, name 1-64 unique.
- Stale: stored `stream_config_hash` differs → warning, AI continues; aspect change >2 % → config `invalid`, banner "Redraw zones". Save with `If-Match`; 412 → reload, or re-apply mine on latest. Draft in sessionStorage, cleared on logout or tenant switch.

**Timeline (P10)**
- 24 h, 6 h, 1 h, 10 min zoom; ≤4 cameras; ≤2,000 server-merged segments per request. Tracks: continuous, event clips, events, gaps with reason (edge_offline, schedule_off, quota, purged, unknown); retention cutoff shaded.
- HLS VOD windows ≤1 h, synced by PROGRAM-DATE-TIME; 0.5-8x. Keys: Space, J/K/L, arrows 10 s, Home/End. Site-time axis; DST repeated hour carries its offset.
- Export range → job → evidence. Storage estimate GB/day = kbps*0.0108*duty (512 kbps = 5.53 GB/day). "On recorder" tab: UNAVAILABLE until that model's historical playback is validated.

## FE.7 Notifications, billing, support, data

- **Center:** bell count, drawer, inbox. Matrix = severity x {in-app, email, web push, SMS, WhatsApp} with site and camera overrides; SMS/WhatsApp columns read "Provider pending" without toggles. Alarm sound opt-in.
- **Web push:** own pre-prompt, then user click, then permission, then `subscribe({userVisibleOnly:true})`, then POST, then test push. `sw.js` has push and click handlers only: no fetch handler, no cache. Payload `{v,n,m,sev}` with generic text. iOS needs a Home Screen app.
- **Banners:** trialing ≤7 d info, ≤2 d warning; past_due warning; grace critical with date; restricted = create controls disabled with reason; read_only; blocked page; closing countdown + cancel. CA sees the action, others "contact your admin". Every one states "Your recorder keeps recording locally".
- **Plan change:** compare → preview (over-limit resources, effective date) → confirm. Status pending_approval, scheduled or applied. Price only if the plan version has one.
- **Grant:** admin, ticket, reason, cameras (removable), live/evidence, minutes ≤240 → re-auth → approve. Global banner with countdown + Revoke.
- **Delete:** typed company name + re-auth → impact list → export offer → closing + cancel until the purge date.

## FE.8 Cross-cutting

| Topic | Rule |
|---|---|
| i18n | use-intl 4.15.1, ICU JSON per namespace, lazy; locale = user.locale, localStorage, browser; no locale in URL. Ship `en`; pseudo `en-XA`, RTL `ar-XB` for tests |
| RTL | logical CSS only; video, zones, time axes stay `dir=ltr` |
| Time | UTC wire; display site (default), browser or UTC with offset; ranges sent as half-open UTC; 23/25 h days tested |
| A11y | WCAG 2.2 AA target; polite live region ≤1 per 5 s; focus to h1 on navigation; idle warning 2 min before expiry |
| Realtime | one EventSource per browser (Web Lock leader + BroadcastChannel; follower takes over after 25 s); hints only, coalesced 500 ms, ≤1 refetch/key/2 s; 2 missed keep-alives → stale + poll 15 s; visible statuses refetch 30 s |
| Offline data | none cached on disk; no service-worker cache |

| Error | UI |
|---|---|
| 401, session_ended | destroy players, clear cache, /login?next (`^/(?![/\\])`) |
| 403 permission_denied / tenant_suspended / tenant_read_only / reauth_required | Forbidden + refetch session / blocked page / disabled with reason / ReauthDialog, retry once |
| 404 | NotFound |
| 409 entitlement_exceeded / stream_not_live / module_not_available / last_admin | LimitDialog / tile reason / notice / inline |
| 412, 422, 429 | MergeDialog, field errors, Retry-After countdown |
| 5xx, network | GET retry 3 with jitter; mutations only with Idempotency-Key |
| media 401/403, 404, ICE fail, codec | renew once then new session; CameraStatus card; HLS; "switch sub-stream to H.264" |
| command expired/failed, sealing key 409 | reason + retry; refetch key, re-enter |

**Budgets (targets, measured at gates 1 and 4):** JS gzip auth ≤180 kB, shell ≤240, live ≤270 (hls.js, charts, timeline lazy); LCP ≤2.5 s, INP ≤200 ms on local `next start`; JS heap ≤120 MB after 30 min of 4 tiles, growth ≤10 MB/10 min; open PeerConnections ≤ tiles+2; 4 tiles CPU ≤35 % (estimate). Dev heap 1024 MB, `next start` for media work, one browser worker.

Sources: [WebKit iOS push](https://webkit.org/blog/13878/web-push-for-web-apps-on-ios-and-ipados/), [MDN subscribe](https://developer.mozilla.org/en-US/docs/Web/API/PushManager/subscribe), [RFC 8291](https://www.rfc-editor.org/rfc/rfc8291.txt), [WCAG 2.2](https://www.w3.org/WAI/standards-guidelines/wcag/new-in-22/), [SC 2.1.4](https://www.w3.org/WAI/WCAG22/Understanding/character-key-shortcuts.html), [use-intl](https://registry.npmjs.org/use-intl/latest).
