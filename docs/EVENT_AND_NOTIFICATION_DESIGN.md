# Event and notification design

> **Status: DESIGN.** Generated on 2026-11-26 from the reviewed blueprint v2. Nothing described here is implemented or tested yet; every capability is PLANNED, SIMULATED-ONLY, HARDWARE-DEPENDENT, PROVIDER-DEPENDENT, CLOUD-DEPENDENT, DEFERRED or UNAVAILABLE until its named test passes.
> Phase(s): P6 (events core), P7, P9 (web push), P10 (SMS, WhatsApp). Where this document and [DECISIONS_LOG.md](DECISIONS_LOG.md) differ, the decision log wins (D-001).

## Contents

1. Design
2. Gap rows closed by this design
3. API operations
4. Data model
5. Acceptance rows
6. Decisions referenced

## 1. Design

**Status.** Design only. P6 core: events table, ingest and snapshot (an SSE toast may appear). P7 core, first package: event list + in-app alert. P7 completion: ack, resolve and false positive with history, clips, email, rules, escalation, delivery log, exports, reports. Channels: in_app P7 core; email P7 with a file sink (real delivery PROVIDER-DEPENDENT); web push PROVIDER-DEPENDENT(P9), with no table or endpoint before; SMS and WhatsApp PROVIDER-DEPENDENT(P10); webhook DEFERRED(P10).

**Event record (D-198).** tenant, site, camera, recorder, edge, module_version, model_version_id, rule_id, ai_configuration_id, config_version, type, severity (info only for system events), occurred_at, peak confidence, track ref, snapshot and clip through event_evidence, status, ack and resolve fields, resolution_code, ref (E- + 10 base32), occurrence_count, suppressed_count, parent_event_id, end_reason. event_actions is the append-only history; audit covers security actions only (D-087).

**Creation and dedupe.** AI events need a valid lease fence and config revision (D-186). Layers: source_key UNIQUE; same rule +-5 s; engine merge gap and cooldown; storm guard 60 events/h per camera and rule, then suppressed_count grows and one event_storm notice is sent (D-200). System events (camera.offline, edge.offline, recorder.unreachable, recorder.auth_failed, ai.error, clip.failed, storage quota, notify.delivery_failed) are raised after 120 s and auto-resolved after 60 s stable; an edge outage is one parent event whose cameras are silent children; a platform-side unknown never alarms a customer (D-199). Alerts leave at event creation without waiting for evidence; events older than 900 s at receipt are in-app only and flagged Delayed (D-208).

```mermaid
stateDiagram-v2
  [*] --> open : AI ingest, system sweeper or manual
  open --> acknowledged : ack
  open --> resolved : resolve or system recovery
  open --> false_positive : reason_code required
  acknowledged --> resolved : resolve
  acknowledged --> false_positive : reason_code required
  acknowledged --> open : reopen
  resolved --> open : reopen
  false_positive --> open : reopen
  resolved --> [*] : retention expiry
  false_positive --> [*] : retention expiry
```

Every transition needs If-Match; a same-state repeat returns 200 without a history row. False-positive counts drive suggestions that are never auto-applied (D-183).

**Notification pipeline**
1. The event transaction writes jobs.outbox with an audience: scope (channel rule; NULL channel uses the site rule; NULL site needs scope all), member, or tenant with no ids in the payload (D-026).
2. notify.evaluate matches rules (types, modules, minimum severity, targets, schedule). No rule = default: in-app to everyone in scope, email for high and above to company and site managers.
3. Cooldown keyed by (rule, camera, event_type). Escalation row UNIQUE(event, rule), up to 5 steps snapshotted at start (D-207).
4. Recipients = roles and memberships only, intersected with active membership, event.read and scope, at fan-out and again at delivery. Preferences: the most specific of camera, site, member and tenant default wins; quiet hours defer, go in-app only or drop; per-channel caps.
5. dedupe_key = sha256(event, step, repeat, member, channel, destination), so overlapping rules send once.
6. Ack, resolve or false positive stops later steps in the same transaction; the sender rechecks state before each step.

**Channels**

| Channel | Status | Tries, backoff | Expiry | Delivered proof |
|---|---|---|---|---|
| in_app | P7 core | committed with the event | - | row; read_at |
| email | P7; real SMTP PROVIDER-DEPENDENT | 6, 30 s x 2^n, cap 1 h | 6 h | none: SMTP 250 = accepted only |
| web_push | PROVIDER-DEPENDENT(P9) | 4 | 1 h, critical 4 h | service-worker receipt |
| sms, whatsapp | PROVIDER-DEPENDENT(P10) | 3 | 15 or 30 min | signed provider callback |
| webhook | DEFERRED(P10) | - | - | - |

```mermaid
stateDiagram-v2
  [*] --> queued
  [*] --> deferred : quiet hours
  [*] --> suppressed : cap, mute, scope, cooldown
  [*] --> not_configured : provider pending
  deferred --> queued : not_before reached
  deferred --> suppressed : event closed
  queued --> sending : claim, lease 60 s
  queued --> suppressed : event acknowledged
  queued --> expired : expires_at
  sending --> accepted : provider accepted
  sending --> retry_wait : retryable or rate limited
  sending --> failed : permanent, or unknown on a paid channel
  retry_wait --> sending : next attempt
  retry_wait --> dead : attempts exhausted
  retry_wait --> expired : expires_at
  accepted --> delivered : receipt or callback
  accepted --> failed : bounce
  delivered --> read : read receipt
  dead --> queued : manual retry
  failed --> queued : manual retry
```

**Provider rules.** One SPI per channel with config_status ready, not_configured, disabled or not_implemented. Secrets come only from files named by secret_ref; the DB and admin API never accept a secret (D-201). No stub ever returns success: a missing provider shows "Pending: provider not configured", no toggle, and the API returns 409 channel_unavailable (D-206). The send runs outside the claiming transaction. "Accepted" is not "delivered"; an unknown outcome is retried only on free or idempotent channels (D-205). Circuit per provider: 10 consecutive failures or 50 % of 20 in 60 s opens it for 60 s. Dead rows stay visible with retry and a fallback channel; if every recipient of a high or critical event fails, company admins get notify.delivery_failed. Alert mail carries a login link and no image by default (D-092).

## 2. Gap rows closed by this design (15)

Brief-B sections: 14, 15. Full matrix: [GAP_MATRIX.md](delivery/GAP_MATRIX.md).

#### OPS-B14-1+B14-2: Event record: tenant, site, camera, recorder, module, rule, type, severity, time, refs

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P6 core (fields, snapshot); P7 core (list refs); P7 completion (clips) (● core gate of this phase)
- **Capability status:** PLANNED(P6); PLANNED(P7)
- **Gap:** recorder_id, rule_id, module and model version and name snapshots missing; list needed a join for evidence
- **Solution:** events carry ref, site, channel, recorder, edge, rule_id (ai_rules), zone, module_key+version, model_version_id, type, severity, confidence, track ref, lease_fence, config_version; evidence via event_evidence, evidence_status
- **Where (components, DB, API, UI):** events ingest, ai-engine; app.events, event_evidence, snapshots, video_clips; POST /internal/v1/ai/events, GET /api/v1/events/{id}; EventDetail
- **Acceptance tests:** AC-13, AC-14, EVN-01 (T-EVT-17, T-EVT-18, T-SCL-13)
- **External dependencies and risk:** None; evidence expiry must update evidence_status and refs

#### OPS-B14-3+B14-4: Event status, acknowledgement, resolution information and event history

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P7 completion
- **Capability status:** PLANNED(P7)
- **Gap:** Statuses and ack fields existed; no transition table, concurrency, resolution codes or full history
- **Solution:** State machine with If-Match (412 on race), idempotent repeats, resolution_code, reopen rule, system auto-resolve; append-only event_actions for lifecycle, evidence, escalation and export (no UPDATE/DELETE grant)
- **Where (components, DB, API, UI):** events service; app.events, event_actions; POST /api/v1/events/{id}/{acknowledge|resolve|reopen}, GET /events/{id}/history; AckResolveDialog, ActionTimeline
- **Acceptance tests:** EVN-01 (T-EVT-19, T-EVT-20, T-EVT-21)
- **External dependencies and risk:** None; two operators at once get 412 and the UI refetches

#### OPS-B14-5: Event search with date, site, camera, module and severity filters

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P7 core (list, filters) (● core gate of this phase)
- **Capability status:** PLANNED(P7)
- **Gap:** Endpoint named; filters, limits, indexes and camera scope not defined
- **Solution:** Keyset paging, default 24 h, max 400 d, capped totals, leakproof predicates, AccessScope filter (no existence oracle); EXPLAIN tests as app_api; URL filters and virtual rows in the list UI
- **Where (components, DB, API, UI):** events repo, AccessScope; app.events indexes; GET /api/v1/events, /events/summary; /events, /events/[id] EventFilterBar
- **Acceptance tests:** EVN-02 (T-EVT-22, T-EVT-23, T-SCL-42, T-FE-23)
- **External dependencies and risk:** None; tenants above 30M rows need partitioning (P11b)

#### OPS-B14-6: Event export

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P7 completion
- **Capability status:** PLANNED(P7)
- **Gap:** Synchronous CSV stream; no async job, JSON, limits or scope recheck
- **Solution:** export_jobs kind events (csv/jsonl) in the backend worker; 2 running per tenant, 5/h per member, <= 100k rows; signed manifest; scope resolved at run and at download; 72 h expiry; re-auth
- **Where (components, DB, API, UI):** exports module, worker, ObjectStore; app.export_jobs; POST /api/v1/exports {kind:events}, /exports/{id}/access; ExportDialog, /exports
- **Acceptance tests:** ISO-14 (T-EVT-24, T-EVT-25)
- **External dependencies and risk:** None; exports leave the platform, so each is audited

#### OPS-B14-7: Event deduplication, storm protection and outage correlation

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P7 completion
- **Capability status:** PLANNED(P7)
- **Gap:** source_key and same-rule window existed; no storm guard or outage correlation
- **Solution:** Storm guard 60 events/h per camera and rule with suppressed_count and one event_storm notice; edge or recorder root cause is one parent event, cameras are children without own alerts; debounce 120 s
- **Where (components, DB, API, UI):** events ingest, status sweeper; app.events suppressed_count, parent_event_id; POST /internal/v1/ai/events; child count in event list
- **Acceptance tests:** EVN-03 (T-EVT-26, T-EVT-27)
- **External dependencies and risk:** None; the guard could hide a second incident, so count and notice are shown

#### OPS-B14-8: Event retention

- **Status in first plan:** COVERED
- **Phase:** P7 completion
- **Capability status:** PLANNED(P7)
- **Gap:** event_days could be shorter than evidence days; no deletion summary
- **Solution:** event_days >= max(snapshot, clip days); evidence deleted first in batches by app_eraser; audit summary per run
- **Where (components, DB, API, UI):** retention job; app.retention_policies, events.expires_at; PUT /api/v1/retention-policies; /settings/retention
- **Acceptance tests:** EVD-02 (T-EVT-28)
- **External dependencies and risk:** Owner retention defaults per country

#### OPS-B15-1+B15-12: Provider-independent notification adapters; credentials outside source control

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P7 completion
- **Capability status:** PLANNED(P7)
- **Gap:** Protocol named without contract or status; SMTP env names only, no pending state in UI or API
- **Solution:** NotificationProvider SPI with typed SendResult and contract suite; platform.notification_providers holds secret_ref names only (secrets from env or files); config_status, 409 channel_unavailable, no toggle when pending
- **Where (components, DB, API, UI):** infra/notify, settings registry; platform.notification_providers; GET /api/v1/notification-channels, /admin/v1/notification-providers; ChannelAvailabilityCard
- **Acceptance tests:** NOT-01, NOT-02 (T-EVT-29, T-EVT-33)
- **External dependencies and risk:** Provider credentials per channel; provider quirks outside the SPI covered by a caps object

#### OPS-B15-2+FE-B15-1: In-app notification channel and live alerts

- **Status in first plan:** COVERED
- **Phase:** P7 core (● core gate of this phase)
- **Capability status:** PLANNED(P7)
- **Gap:** No per-member dedupe, delayed flag, camera scope in SSE, badge or deep-link landing
- **Solution:** notifications UNIQUE(tenant,event,member,type) committed with event fan-out; outbox audience and channel_id filter SSE; bell with unread count, coalesced toasts; /n/[id] landing; Delayed after 900 s; alert <= 5 s
- **Where (components, DB, API, UI):** notifications, realtime; app.notifications, jobs.outbox; GET /api/v1/notifications, POST /notifications/read, GET /realtime/stream; TopBar bell, /notifications
- **Acceptance tests:** AC-16, ISO-08 (T-EVT-30, T-EVT-31, T-FE-24)
- **External dependencies and risk:** None; alert storms limited to one toast per 5 s plus a counter

#### OPS-B15-3: Email notification channel

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P7 completion; P10 completion (API provider)
- **Capability status:** PLANNED(P7); PROVIDER-DEPENDENT(P7)
- **Gap:** File and SMTP sinks only; no bounce model, caps or template rules
- **Solution:** File sink in dev; stdlib smtplib adapter (4 threads, TLS verified) reporting accepted, never delivered; login link and no image by default; API provider adapter with bounce callback in P10
- **Where (components, DB, API, UI):** infra/notify/email_*; app.notification_deliveries, notification_attempts; POST /api/v1/notification-channels/{channel}/test; DeliveryLogTable
- **Acceptance tests:** NOT-01, NOT-06 (T-EVT-32)
- **External dependencies and risk:** SMTP account and sender domain with SPF/DKIM/DMARC; SMTP gives no delivery proof

#### OPS-B15-4+B15-5: SMS and WhatsApp notification channels

- **Status in first plan:** DEFERRED
- **Phase:** P10 completion
- **Capability status:** PROVIDER-DEPENDENT(P10)
- **Gap:** No contact verification, opt-in, template or signed-callback design
- **Solution:** SPI plus sandbox adapter recording not_configured, never delivered; contact_points with OTP and opt-out; template mapping; signed callbacks; caps 0 by default; UI 'Pending: provider not configured'; real sends need G11a-core
- **Where (components, DB, API, UI):** infra/notify/sms_*, whatsapp; app.contact_points, ops.provider_callbacks; /api/v1/me/contact-points, /hooks/v1/notify/{provider_key}
- **Acceptance tests:** NOT-07, NOT-02 (T-EVT-43, T-EVT-33)
- **External dependencies and risk:** SMS and WhatsApp accounts, DLT/10DLC registration, approved templates; cost abuse

#### OPS-B15-6+FE-B15-3: Web push notification channel

- **Status in first plan:** MISSING
- **Phase:** P9
- **Capability status:** PROVIDER-DEPENDENT(P9)
- **Gap:** Protocol only; not in the UI; cannot be proven under the dev CA on this PC
- **Solution:** Designed in-house (RFC 8030/8291/8292, own VAPID key, push-only service worker, generic payload, endpoint host allowlist); no push table, endpoint or worker in P0-P8; preference matrix shows Planned
- **Where (components, DB, API, UI):** infra/notify/webpush (P9); app.push_subscriptions (P9); /api/v1/push/{config,subscriptions,receipts} (P9); WebPushCard (P9)
- **Acceptance tests:** NOT-05, NOT-06 (T-EVT-34, T-EVT-35, T-EVT-36, T-FE-26)
- **External dependencies and risk:** Browser vendor push service and trusted origin; iOS only as a Home Screen app

#### OPS-B15-7+B15-8+B15-13: Customer, site and camera notification preferences and rules, incl. quiet hours

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P7 completion
- **Capability status:** PLANNED(P7)
- **Gap:** Member preferences had been cut; rule site/camera arrays had no FK; no quiet hours or cost caps
- **Solution:** notification_settings (tenant, site) and member notification_preferences with mandatory critical and quiet hours (ScheduleV1); rule targets with composite FKs; writes need targets in scope (rule_out_of_scope); caps under lock
- **Where (components, DB, API, UI):** app.notification_settings, notification_preferences, notification_rules, notification_rule_targets; /api/v1/notification-settings, /me/notification-preferences
- **Acceptance tests:** NOT-03, NOT-04 (T-EVT-38, T-EVT-39, T-EVT-45, T-FE-25)
- **External dependencies and risk:** None; misconfigured quiet hours mitigated by a preview of who is notified

#### OPS-B15-9: Severity-based escalation

- **Status in first plan:** MISSING
- **Phase:** P7 completion
- **Capability status:** PLANNED(P7)
- **Gap:** No escalation state or steps
- **Solution:** Steps per rule (wait, target, channel) snapshotted at start; notification_escalations is its own queue; ack, resolve or false-positive stops it in the same transaction; recipients intersect scope and event.read
- **Where (components, DB, API, UI):** notifications engine; app.notification_rule_steps, notification_rule_recipients, notification_escalations; /api/v1/notification-rules, /events/{id}/escalations
- **Acceptance tests:** NOT-03 (T-EVT-40, T-EVT-41)
- **External dependencies and risk:** None; a send may follow an ack by up to 10 s

#### OPS-B15-10: Notification cooldown and duplicate prevention

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P7 completion
- **Capability status:** PLANNED(P7)
- **Gap:** cooldown_s and dedupe_key columns without algorithm
- **Solution:** Cooldown keyed (rule, camera, event_type) by atomic conditional upsert; content dedupe key without rule id, so overlapping rules send once; '+N similar' shown
- **Where (components, DB, API, UI):** notifications engine; app.notification_cooldowns, notification_deliveries UNIQUE dedupe_key
- **Acceptance tests:** NOT-04 (T-EVT-42)
- **External dependencies and risk:** None; cooldown hides repeats, so the count is displayed

#### OPS-B15-11: Retry, delivery status and failed-delivery handling

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P7 completion
- **Capability status:** PLANNED(P7)
- **Gap:** Retry 6x and states existed; no attempts table, expiry, unknown outcome, dead list or fallback
- **Solution:** Delivery FSM (accepted is not delivered); attempts table; per-channel expiry (email 6 tries, expires 6 h); unknown outcome retried only on idempotent channels; provider circuit; fallback channel; dead list with retry
- **Where (components, DB, API, UI):** notify worker; app.notification_deliveries, notification_attempts; GET /api/v1/notification-deliveries, POST /notification-deliveries/{id}/retry; DeliveryLogTable
- **Acceptance tests:** NOT-04 (T-EVT-44, T-EVT-29)
- **External dependencies and risk:** None; duplicate e-mail after a crash limited by a stable Message-ID

## 3. API operations (30)

Areas: events, notifications, realtime, reports. ● = core. Full fields are in [API_SPECIFICATION.md](API_SPECIFICATION.md).

| Operation | Permission | Phase | Core | Summary |
|---|---|---|---|---|
| `GET /api/v1/events` | event.read | P7 | ● | Search |
| `POST /api/v1/events/bulk-acknowledge` | event.ack | P7 |  | Ack <= 200 |
| `GET /api/v1/events/summary` | event.read | P7 |  | Counts and series |
| `GET /api/v1/events/{event_id}` | event.read | P6 | ● | Detail; evidence refs only with evidence.read |
| `GET /api/v1/events/{event_id}/escalations` | notification.manage | P7 |  | Escalation state |
| `POST /api/v1/events/{event_id}/false-positive` | event.resolve | P7 |  | Mark with reason |
| `GET /api/v1/events/{event_id}/history` | event.read | P7 |  | Append-only history |
| `POST /api/v1/events/{event_id}/{acknowledge\|resolve}` | event.ack \| event.resolve | P7 |  | Ack; resolve with code |
| `POST /api/v1/events/{event_id}/{reopen\|severity\|comments}` | event.resolve \| event.ack (comments) | P7 |  | Reopen, change severity, comment |
| `GET,POST /api/v1/me/contact-points` | @session | P10 |  | Phone with consent; OTP |
| `DELETE /api/v1/me/contact-points/{contact_point_id}` | @session | P10 |  | Remove phone |
| `POST /api/v1/me/contact-points/{contact_point_id}/verify` | @session | P10 |  | Verify OTP |
| `GET,PUT,DELETE /api/v1/me/notification-preferences` | notification.read | P7 |  | Own preferences, per site or camera |
| `GET /api/v1/notification-channels` | notification.read | P7 |  | Availability incl. not_configured |
| `POST /api/v1/notification-channels/{channel}/test` | notification.read | P7 |  | Test to self only; web_push test is PROVIDER-DEPENDENT(P9) |
| `GET /api/v1/notification-deliveries` | notification.manage \| notification.read (self) | P7 |  | Delivery log, masked; own rows without manage |
| `POST /api/v1/notification-deliveries/{delivery_id}/retry` | notification.manage | P7 |  | Retry failed or dead |
| `GET,POST /api/v1/notification-rules` | notification.manage | P7 |  | List; create full rule document; all_targets or multi-site targets need scope all; targets outside scope hidden |
| `POST /api/v1/notification-rules/preview` | notification.manage | P7 |  | Dry run: who and why |
| `GET,PUT,DELETE /api/v1/notification-rules/{rule_id}` | notification.manage | P7 |  | Read, replace, delete |
| `GET,PUT /api/v1/notification-settings` | notification.manage | P7 |  | Tenant (scope all) or site settings and caps |
| `GET /api/v1/notifications` | notification.read | P7 | ● | Own inbox |
| `POST /api/v1/notifications/read` | notification.read | P7 | ● | Mark read |
| `GET /api/v1/notifications/{notification_id}` | notification.read | P7 |  | One item for the /n/[id] landing used by e-mail links (added) |
| `GET /api/v1/push/config` | notification.read | P9 |  | PROVIDER-DEPENDENT(P9): VAPID key and availability |
| `POST /api/v1/push/receipts` | @public | P9 |  | PROVIDER-DEPENDENT(P9): service worker receipt (sends X-AIV-Request) |
| `GET,POST /api/v1/push/subscriptions` | notification.read | P9 |  | PROVIDER-DEPENDENT(P9): own push devices |
| `DELETE /api/v1/push/subscriptions/{subscription_id}` | notification.read | P9 |  | PROVIDER-DEPENDENT(P9): remove device |
| `GET /api/v1/realtime/stream` | @session | P2 | ● | SSE invalidation hints, filtered per frame |
| `GET /api/v1/reports/{report_key}` | report.read (usage: usage.read) | P7 |  | events_summary, camera_uptime, ai_activity, usage |

## 4. Data model (16 tables)

Full columns, keys and policies are in [DATABASE_SCHEMA.md](DATABASE_SCHEMA.md).

| Table | Migration | Phase | Purpose | RLS / erasure |
|---|---|---|---|---|
| `app.event_actions` | 0012 | P6 core | Append-only operational history | T (api SELECT, INSERT; worker DELETE by retention) +E |
| `app.event_evidence` | 0012 | P6 core | Links an event to snapshots and clips | T +E |
| `app.events` | 0012; 0026 | P6 core | AI, system and manual events | T+D(SELECT, platform.support_open_ref 0019) +E |
| `app.notification_attempts` | 0016 | P7 completion | Delivery attempt log | TR (worker INSERT) +E |
| `app.notification_cooldowns` | 0016 | P7 completion | Atomic cooldown and suppressed count | T +E |
| `app.notification_deliveries` | 0016; 0025 | P7 completion | One send per recipient, channel and step; own queue | T+D (incl. SELECT for platform.notify_provider_counts 0016) +E |
| `app.notification_escalations` | 0016 | P7 completion | Escalation instance and its own queue | T+D +E |
| `app.notification_preferences` | 0016 | P7 completion | Member preferences per tenant, site or camera | T +E |
| `app.notification_rule_recipients` | 0016 | P7 completion | Roles or memberships per step, no free addresses | T +E |
| `app.notification_rule_steps` | 0016 | P7 completion | Escalation steps | T +E |
| `app.notification_rule_targets` | 0016 | P7 completion | Site, group or camera targets | T +E |
| `app.notification_rules` | 0016 | P7 completion | Match conditions of an alert rule | T +E |
| `app.notification_settings` | 0016 | P7 completion | Tenant and site channel choices | T +E |
| `app.notifications` | 0013 | P7 core | In-app inbox | T +E |
| `app.push_subscriptions` | 0023 | P9 PROVIDER-DEPENDENT (no push table in P0-P8) | Web push endpoint per membership and browser | T +E |
| `platform.notification_providers` | 0016 | P7 completion | Provider registry, status, priority and circuit; never secrets | P; worker SELECT + UPDATE(config_status,circuit_*,last_probe_*) |

## 5. Acceptance rows (11)

| Id | Title | Phase | Level | Here (stand-in) | Best status here | Pass criterion | Evidence artefact | Covers |
|---|---|---|---|---|---|---|---|---|
| EVN-01 | Lifecycle, history, evidence refs, false-positive loop | P7 | L1 db | yes. No stand-in | PASS-LOCAL | 16 status pairs give expected 200/409, same state no history, stale If-Match 412; 20 parallel acks = 1 row; app_api cannot update or delete event_actions; primary ids set on ready, null after expiry; false positive needs reason_code (422); 3 no_person give a suggestion, config unchanged until applied | db report | T-EVT-18, T-EVT-19, T-EVT-20, T-EVT-21, T-AI-39; B14, B11.9 |
| EVN-02 | Search, filters, list UI, plans | P7 core list; filters completion | L1 isolation, scale | yes. Stand-in: 500k generated rows (test DB) | PASS-LOCAL | Date, site, camera, module, severity, status filters equal the oracle for all scope modes incl. NULL rows; no seq scan, <300 buffers per page with 100k-skew tenant; new event in list <=5 s; bulk ack; Viewer sees 'No evidence access', 0 access calls | EXPLAIN, Playwright trace | T-EVT-22, T-EVT-23, T-SCL-42, T-FE-23; B14 |
| EVN-03 | Storm guard and outage correlation | P7 | L1 fault | yes. Stand-in: injected faults | PASS-SIMULATED | 200 events/h from one rule: 60 rows, suppressed_count sum 140, one event_storm; 16 cameras lost with one edge: 1 alert, 16 children, auto-resolve; media node outage 0 customer alerts | report | T-EVT-26, T-EVT-27; B14, B15, B22 |
| NOT-01 | Provider SPI and email adapter | P7 completion | L1 | partial. Stand-in: file sink, local SMTP fake | PASS-SIMULATED | Outcome mapping, timeout, retry_after, redaction, no secret in log pass for file, smtp and fake (webpush adapter P9); 250 = accepted, 4xx retry, 5xx failed, no AUTH without TLS, header injection rejected | contract suite report | T-EVT-29, T-EVT-32 (L1); B15 |
| NOT-02 | Unconfigured channels stay pending | P7 completion | L1 | yes. No stand-in | PASS-LOCAL | Without secret: not_configured, no toggle, rule save 409 channel_unavailable, never delivered; Fake refused in production; DB and admin API reject secrets | report | T-EVT-33; B15 |
| NOT-03 | Preferences, rules, quiet hours, escalation | P7 completion | L1 | yes. Stand-in: fake clock | PASS-LOCAL | 64-row precedence table, mandatory critical not mutable, DST, deferred+closed suppressed; preview = deliveries; removed last target disables rule; foreign ids 422; steps 0/120/600 s +-10 s, restart loses or repeats nothing; 100 races: no send after ack commit +10 s; UI shows provider pending columns without control | table report | T-EVT-38, T-EVT-39, T-EVT-40, T-EVT-41, T-FE-25; B15 |
| NOT-04 | Cooldown, dedupe, retry, dead letters, caps | P7 completion | L1 fault | yes. Stand-in: failing fake provider | PASS-LOCAL | 2 overlapping rules 1 email; 20 concurrent = 1 fired, 19 counted; kill after send: email resent with same id, paid channel failed(outcome_unknown); dead row visible, retryable, fallback used; 50 reserves at cap 10 give 10 (12 critical); in-app unaffected; events >900 s late in-app only | report | T-EVT-42, T-EVT-44, T-EVT-45, T-SCL-43; B15 |
| NOT-05 | Web push, local proof (PROVIDER-DEPENDENT) | P9 (no push table, endpoint or service worker in P0-P8) | L1 | no in P0-P8. Stand-in later: fake push service, CDP delivery | NOT-STARTED (P9) | RFC 8291 bytes equal, JWT aud=origin exp <=12 h; 201 accepted, 404/410 delete, 413 shrink, 429 Retry-After; private IP, http, redirect, unlisted host blocked; notification opens /n/{id}, which re-checks scope; receipt once; no fetch listener or cache; logout unsubscribes | vectors, CDP trace | T-EVT-34, T-EVT-35, T-EVT-36, T-FE-26; B15 |
| NOT-06 | Real email and browser push delivery | P7 email account; P9 push | L3 | no. Needs SMTP account, trusted origin, internet consent | AWAITING-OWNER, AWAITING-NETWORK | Real mailbox receives registration, reset, alert with SPF, DKIM, DMARC pass; Edge, Chrome, Firefox, iOS Home Screen app receive push on a trusted origin, result per version | headers, device log | T-EVT-37, T-EVT-32 (real mailbox); B15 |
| NOT-07 | SMS and WhatsApp adapters | P10 (sandbox; real sends need G11a-core) | L1, provider sandbox | partial in P10. Needs accounts | NOT-STARTED (P10); provider AWAITING-OWNER | OTP-verified contacts; signed callback moves state once; replay ignored; bad signature 401; opt-out blocks; caps default 0 | callback replay log | T-EVT-43; B15 |
| RPT-01 | Uptime, events, AI and usage reports | P7 completion | L1 | yes. Stand-in: random timelines in unit tests | PASS-LOCAL | Uptime drift <=2 s/day vs brute-force oracle; schedule off, unknown, pending excluded; other-site rows absent; 23 h/25 h days and 3-zone half-open ranges right; coverage <90 % = 'Insufficient data'; formula cells escaped; simulated flag present | oracle report | T-EVT-46, T-EVT-47, T-FE-30; B25.10 |

## Decisions referenced in this document

Full text from the decision log, which is authoritative.

- **D-001 Precedence** (P0): Order: owner brief B, lead rulings L1-L17, this log, area annexes, critic section 6, earlier designs, research, original plan. Where an annex, table, endpoint list or test text differs from this log, this log wins; use the alias list. *Why:* One source of truth for the merge. *Replaces:* All area decision lists as separate authorities.
- **D-026 Outbox audience and SSE filter** (P1): jobs.outbox has audience (scope|member|tenant), membership_id (required iff member), site_id, channel_id, required_permission and correlation_id from 0004. member = that membership, or holders of the topic's named read_all permission. tenant = any active member, with a payload carrying no ids. scope = channel rule; NULL channel uses the site rule; NULL site needs scope all. Each topic declares its audience in contracts. *Why:* Prevents hints for other cameras of a site; recipients are expressible. *Replaces:* Closes ops-C7; from L3.
- **D-087 Audit vs history** (P1): Audit = security trail for config, export, evidence access and support. event_actions = append-only operational history. No event comment text in audit details. Audit is hash-chained with category and correlation_id; verify via audit.verify_self. *Why:* No duplicate logs. *Replaces:* Closes ops-C14; from ops-D9.
- **D-092 Mail content** (P7): Alert mail carries a login link and no image by default. Recipients are roles and memberships only. *Why:* Avoids silent transfer and forwarding leaks. *Replaces:* from secops-D24, ops-D12; keeps M6.
- **D-183 False positives** (P7): status false_positive requires reason_code on event_actions (422 reason_required). Counts drive suggestions that are never auto-applied. Customer images are not used for training without opt-in (P10). *Why:* Feedback with data ownership. *Replaces:* Closes ai-C8; from ai-D15.
- **D-186 Events from old config** (P6): Accepted if the config revision exists and triggered_at <= superseded_at + 30 s, else 422. Lease-token rule: event accepted if token.fence = current fence and now < token exp (24 h); if the fence advanced, triggered_at <= lx + 5 s. Event detail draws zones of that revision. *Why:* In-flight events must not be lost or misdrawn. *Replaces:* Closes ai-C6; extends H2.
- **D-198 Event record** (P6): events carry ref, recorder_id, edge_device_id, rule_id, module_version, model_version_id, lease_fence, occurrence_count, suppressed_count, last_seen_at, parent_event_id, end_reason, resolution_code. Model sha in details.provenance. *Why:* AI and OPS columns merged. *Replaces:* model_sha256 column, count, last_update_at.
- **D-199 System events** (P7): Edge or recorder root cause is one parent event; cameras are children without own alerts. Debounce 120 s, auto-resolve 60 s stable. Platform-side unknown never alarms a customer. *Why:* Prevents floods and false blame. *Replaces:* from ops-D10.
- **D-200 Event dedupe** (P6-P7): source_key unique, same rule +-5 s, engine merge gap and cooldown, storm guard 60 events/h per camera and rule with one event_storm notice. *Why:* Duplicate prevention in layers. *Replaces:* none (new).
- **D-201 Notification providers** (P7): platform.notification_providers with secret_ref names only; secrets only from env or secret files; DB and admin API never accept a secret. Tenant choices live in notification_settings. notification_channels is not created. *Why:* Credentials outside source and DB (L7). *Replaces:* Closes ops-C6; from ops-D13.
- **D-205 Delivery semantics** (P7): accepted is not delivered. Unknown outcome is retried only on free or idempotent channels. Dead rows are visible with retry and fallback channel. in_app is core and committed with the event fan-out. *Why:* Honest status, no double cost. *Replaces:* from ops-D17; replaces sent/failed.
- **D-206 SMS and WhatsApp** (P10): PROVIDER-DEPENDENT(P10). SPI plus a sandbox adapter that records not_configured and never a delivered state. UI shows 'Pending: provider not configured' with no toggle; API 409 channel_unavailable. *Why:* L7. *Replaces:* pending_credentials wording; FakeProvider outside tests.
- **D-207 Escalation and cooldown** (P7): Escalation row is its own queue with steps snapshotted at start; ack, resolve or false-positive stops it in the same transaction. Cooldown keyed (rule, camera, event_type). Recipients intersect scope and event.read at fan-out and at delivery. *Why:* Crash and race safe. *Replaces:* from ops-D18, ops-D12.
- **D-208 Alert timing** (P7): Alerts go out at event creation without waiting for evidence; UI updates when the snapshot is ready. Events older than 900 s at receipt are in-app only and flagged Delayed. *Why:* Meets target; spool replay must not page people. *Replaces:* from ops-D19, ops-D21.
