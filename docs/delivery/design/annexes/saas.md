# Archived gap-closure annex: saas

> Superseded where docs/DECISIONS_LOG.md differs.

## SAAS annex: tenancy, lifecycle, permissions, billing, usage, super admin

Nothing here is implemented. Numbers marked (cfg) are default data values, not code. No SQL has been run.

### 1. Cardinalities

| Parent -> child | Cardinality | Constraint |
|---|---|---|
| Platform -> Tenant | 1:n | `platform.tenants.id` uuidv7; `ref` unique |
| Tenant -> Company | 1:1..n (v1 exactly 1) | partial UNIQUE(tenant_id) WHERE is_default; `companies.max` entitlement; POST company P10 |
| Company -> Site | 1:n | `sites(tenant_id,company_id)` composite FK NOT NULL; company change audited |
| Site -> Edge | 1:n | edge immutable (tenant,site); moving site = revoke and re-pair |
| Site -> Recorder | 1:n | fk3 `(tenant_id,site_id,recorder_id)` |
| Edge -> Recorder | 1:n | `recorders.edge_device_id` **NULL allowed** = unassigned; at most 1 active edge. Reassign = same site only, streams stopped, epoch+1, credential set to `superseded`, new sealed credential needed (sealing is per device), audited |
| Recorder -> Channel | 1:n | UNIQUE(tenant_id,recorder_id,channel_key); camera_id = channel id |
| Channel -> Stream | 1:1..2 | main/sub; one forwarded profile |
| Channel -> AI config | 1:n | UNIQUE(tenant,channel,module) |
| User <-> Tenant | n:n | memberships, UNIQUE(tenant_id,user_id) |
| Membership -> scope | 1 mode | all / sites (n) / cameras (n cameras + n access groups, max 500 resolved) |
| Tenant -> Subscription | 1:1 non-cancelled + history | partial UNIQUE |
| Subscription -> Items, Changes, Invoices -> Payments | 1:n | composite FKs |
| Ticket -> Grant | 1:n | grant.ticket_id NOT NULL |

### 2. State machines (diagrams in `diagrams`)

**Tenant:** active, suspended(read_only or blocked), closing, purging, closed. Suspend only by platform_owner: reauth, typed tenant ref, reason code `security_abuse | legal_order | nonpayment | customer_request | contract_end`. `nonpayment` is refused (409 `notice_not_met`) unless subscription is restricted/expired and notice >= 14 d (cfg). Reactivate: expire the tenant denylist row, epoch+1 on all streams (old 24 h publish tickets die), rebuild desired; target media resume <= 30 s for connected edges.

**Subscription:** trialing, active, past_due, grace, restricted, expired, cancelled(terminal, history).

| Transition | Trigger | Automatic |
|---|---|---|
| trialing -> active | activation (admin, P10 payment) | no |
| trialing -> grace -> expired | trial_ends_at, then +7 d (cfg); dates shown at signup, notices T-7/-3/-1 | yes (known contract end) |
| active -> active | period_end rollover; period advances first, invoice follows | yes |
| active -> past_due -> grace -> restricted | invoice overdue D0, D+7, D+21 (cfg) | yes; **automatic ceiling for non-payment** |
| restricted -> expired | human schedules `service_stop_at` >= now+14 d; job executes with guards | human + notice |
| active -> expired | cancel_at_period_end reached | yes (customer choice) |
| any -> active | overdue balance paid or admin override | same transaction |

Job guards: pure function `next_state(sub, invoices, now, policy)`; `dunning_paused_until`; provider lag > 6 h pauses the clock; **breaker**: if one run would worsen more than max(3, 5 % of paying tenants), it stops, alerts, and needs a manual release.

**service_profile** = single derived column on tenants, set by `billing.recompute_profile()` in the same transaction as any state change. Precedence closed > closing > blocked > read_only > paused(expired) > limited(restricted) > full(trialing, active, past_due, grace). All consumers (session, desired builder, tickets, AI lease, viewer) read only this. Missing or erroring billing data: existing media continues, creates fail closed.

### 3. What keeps working

| Capability | full | limited | paused | read_only | blocked | closing | closed |
|---|---|---|---|---|---|---|---|
| **Customer DVR/NVR local recording** | unaffected | unaffected | unaffected | unaffected | unaffected | unaffected | unaffected |
| Edge service, Setup UI, LAN checks | on | on | on | on | on | on | revoked, secrets wiped |
| Edge control WSS, heartbeat | on | on | on | on | on | on | off |
| Edge-held recorder credentials | kept | kept | kept | kept | kept | kept | wiped |
| Forwarding, publish tickets | on | on | stopped | on | stopped | stopped | off |
| AI, event ingest, clips | on | on | stopped | on | stopped | stopped | off |
| Live view | on | on | no | on | no | no | no |
| Cloud recording (P10) | on | on | stopped, kept | on | stopped | stopped | deleted |
| Evidence read/download | on | on | on | on | CA | CA | no |
| Retention expiry | on | on | on | on | frozen | frozen | n/a |
| Login | all | all | all | all | CA | CA | none |
| Create resources | yes | no | no | no | no | no | no |
| Config edits | yes | disable/delete | disable/delete | no | no | no | no |
| Disable user, revoke session/edge, password | yes | yes | yes | yes | CA | CA | no |
| Billing pages, tickets, export | yes | yes | yes | yes | CA (export needs owner release) | CA | no |

Local recording is safe by construction: adapters expose read-only operations only; a repo test fails on any recorder write or record-control call. Edge shows "Cloud service paused. Your recorder keeps recording."

### 4. Customer journey

| # | Step | Mechanism | Phase |
|---|---|---|---|
| 1-4 | Register, verify, company, admin | `registration_requests` (country, terms_version) -> `registration_complete` in one tx | P2 core |
| 5 | Trial | setting `signup.plan_version_id`; none published = 503 `signup_unavailable` | P2 core |
| 6-11 | Site, edge, recorder, channels, AI, live | computed `GET /onboarding/state` | P2-P6 core |
| 12-13 | Evidence, usage | P7, meters below | P5-P7 |
| 14-15 | Renewal, up/downgrade | section 7 | P5-P7 |
| 16 | Suspend/reactivate | section 2 | P2 |
| 17 | Export, deletion | section 10 | P8 |
| - | Reset, invitations | existing flows; invite carries scope | P2 |
| - | Account recovery | uniform 202 -> ticket -> out-of-band check -> 2 different admins -> 72 h cooling, all CAs mailed with cancel link -> **invitation** to new email, never a session | P8 |
| - | Email change | confirm on new address, 72 h revert link on old | P8 |

### 5. Permissions: role x permission x scope

Level T tenant, S site, C camera. Built-in roles CA, SM, SO, V.

| Permissions | Lvl | CA | SM | SO | V |
|---|---|---|---|---|---|
| company.read | T | x | x | x | x |
| company.update, site.create, site.delete, user.read, user.manage, role.read, role.manage, audit.read, usage.read, subscription.read, subscription.manage, invoice.read, support_grant.manage, support.ticket.read_all, retention.manage, evidence.delete, tenant.export, tenant.close | T | x | | | |
| support.ticket.create | T | x | x | x | |
| site.read | S | x | x | x | x |
| site.update, edge.pair, edge.manage, edge.revoke, edge.restart, edge.diagnose, edge.logs, recorder.manage, recorder.credentials | S | x | x | | |
| edge.read, recorder.read | S | x | x | x | |
| camera.manage, ai.manage, event.export, report.export, notification.manage, recording.manage*, recording.export* | C | x | x | | |
| camera.read, live.view, event.read, notification.read | C | x | x | x | x |
| ai.read, camera.reconnect, event.ack, event.resolve, evidence.read, evidence.download, evidence.capture, report.read, recording.view* | C | x | x | x | |
| group.manage (non-access groups) | C | x | x | x | |

`*` P10. Scope rules:
- CA = all. SM = all or sites. SO, V = all, sites or cameras (DB CHECK).
- `AccessScope{mode, site_ids, camera_ids}` is resolved live in `session_resolve`. `.camera(model)` = none / `site_id=ANY` / `channel_id=ANY`; `.site(model)` in cameras mode yields only the id, name and timezone of owning sites. Edges, recorders and NULL-channel events return 404 or are hidden.
- `outbox.channel_id` is added so SSE, notifications and reports filter by camera.
- Access groups: `camera_groups.is_access_group`; only `user.manage` edits them; the FK includes the flag, so a shared group edited by SM/SO can never widen access.
- Any scope change calls ViewerRevocation (<= 5 s).
- Custom roles (P8): any S/C permission plus {company.read, user.read, audit.read, usage.read, subscription.read, invoice.read, support.ticket.create}. All other T permissions are non-delegable.

Platform roles:

| Permission group | owner | ops | support | billing |
|---|---|---|---|---|
| tenant.read, usage.read | x | x | x | x |
| tenant.suspend, tenant.close, settings.manage, admins.manage, audit.read, cost.manage, recovery.approve | x | | | |
| plan.manage, subscription.manage, invoice.manage, payment.record, cost.read | x | | | x |
| edge_health.read, media.read, ai_worker.read, system.read | x | x | x | |
| media.drain, job.retry, compat.manage, ai_module.manage, service_accounts.manage | x | x | | |
| ticket.read, ticket.reply, grant.request, grant.use, recovery.handle | x | | x | |

### 6. Entitlement catalogue (`catalog.features`)

| Key | Kind | Enforced at | Over limit |
|---|---|---|---|
| companies.max, sites.max, edges.max, recorders.max, cameras.max, users.max | limit | create, pairing confirm, invite + accept | block new |
| streams.forwarding.max, ai.cameras.max | limit | enable | block new |
| viewers.concurrent.max | limit | viewer create | reject new; CA keeps 1 |
| stream.kbps.max | limit | status job | warn only |
| storage.gb | limit | upload complete | store to 120 %, then oldest early expiry + notice |
| retention.{snapshot,clip,recording*}_days.max, clip.seconds.max | limit | PUT, clamp | clamp after 7 d notice |
| egress_gb.month, ai.camera_hours.month, viewer_hours.month | metered | usage.eval | plan value: notify_only, block_new or bill |
| ai.module.<key>, reports.export, notifications.{email,webhook,sms*,whatsapp*}, recording.continuous*, roles.custom | boolean | enable | 409 |
| recording.cameras.max*, export.gb.max | limit | enable, export | block new |
| support.tier | enum | ticket priority cap | - |

Effective = unexpired override ?? plan value + sum(add-on qty). Publish fails if a required key is missing. Never checked on reconnect, heartbeat, ticket renewal, event ingest or clip upload. Starter/Business/Enterprise are dev seed rows (`illustrative=true`, no prices); production starts with no published plan.

### 7. Billing rules

- Money = bigint minor units + ISO 4217 code; currency fixed per subscription; rounding half-up per line; periods are UTC dates computed from the original anchor (month-end clamp).
- **Proration by UTC day:** D = period days, R = period_end - change_date. credit = -round(P_old*R/D), charge = +round(P_new*R/D). Metered usage is priced per day by the plan valid at that day's end, no proration.

| Change | Effective | Money |
|---|---|---|
| Upgrade, more add-ons, month to year | now (after approval in manual mode) | credit + charge |
| Downgrade, fewer add-ons, year to month | period_end | none |
| Trial to paid | activation date | new period |
| Cancel | period_end, resumable | none; refund = admin credit note |

Overdue invoice: 409 `invoice_overdue`. Preview gives a 15 min quote; confirm uses that quote. Downgrade needs a `keep` selection that fits the new limits (409 `selection_required`); at period end the rest is **disabled, not deleted**. Over-limit from any other cause: keep running, block new, admin worklist.
- **Invoice:** draft -> issued -> paid / void / uncollectible; kind invoice or credit_note. Number assigned at issue from a locked sequence, at most 16 characters of `[A-Z0-9/-]`, gapless per series + financial year (designed to fit CGST Rule 46(b): [CBIC](https://taxinformation.cbic.gov.in/content/html/tax_repository/gst/rules/cgst_rules/active/chapter6/rule46_v1.00.html)). Tax lines are entered by admin until a tax adviser approves rules. No tax-compliance claim.
- **Dunning (cfg):** renewal notice D-14 (annual also D-30); reminders D0, +3, +7, +10, +14, +18, +21, +30, +45; worklist from D+51.
- **Provider Protocol:** `ensure_customer, create_checkout, collect, refund, verify_webhook, fetch`. Our DB owns plans, subscriptions and invoices; the provider is only a payment rail with hosted checkout (no card data). P7 = `ManualBillingProvider`. P10 webhooks: verify raw body, dedupe by event id, then **re-fetch** current state, because delivery can be duplicated and unordered ([Stripe](https://docs.stripe.com/webhooks.md), [Razorpay](https://razorpay.com/docs/webhooks/validate-test/)).

### 8. Meters

Accounting every 5 min: delta = counter - `usage_checkpoints.counter`; checkpoint and `usage_metrics` are updated in one tx (exactly once; counter reset => delta = new value). Gauges store unit-seconds, so average = qty/86400.

| Meter | Source | Formula | Unit | Phase |
|---|---|---|---|---|
| sites, edges, recorders, users | COUNT | n*3600 hourly; peak | unit-s | P5 |
| cameras_connected | forwarding_enabled, not deleted | n*3600 hourly; peak | unit-s | P5 |
| streams_active | ready and bytes <= 12 s old | n*60 each minute; peak | stream-s | P5 |
| ingest_bytes | agent session bytes_in | delta per channel | byte | P5 |
| ingest_kbps_avg / _peak | derived / runtime.kbps | 8*bytes/1000/stream-s; daily max | kbps | P5 |
| egress_bytes, viewer_seconds | agent reader sessions | delta per viewer session | byte, s | P5 |
| ai_camera_seconds | ai/runtime counter | lease valid and >= 1 inferred frame in 10 s | s | P6 |
| ai_frames, ai_infer_ms | ai/runtime | wall ms of detect+track+rules | count, ms | P6 |
| ai_cpu_ms | ai/runtime | infer ms (cpu/igpu) + decode thread CPU ms | ms | P6 |
| ai_gpu_ms | ai/runtime, device=gpu | batch_wall_ms * cam_frames/batch_frames; no GPU => row absent, UI "n/a" | ms | P9 |
| storage_bytes.{snapshot,clip,recording,export} | sum(size_bytes) ready | bytes*3600 hourly; GB-day = qty/86400/1e9 | byte-s | P7, P10 |
| events, snapshots, clips | row created | count | count | P7 |
| recording_seconds | segment index | sum(actual s) | s | P10 |
| notify.{email,sms,whatsapp} | delivery = sent | count | count | P7, P10 |

Dims: tenant (400 d), site (400 d), channel (100 d). Estimate at 1000 tenants x 16 cameras: about 128k channel rows/day, 12.8 M retained, about 53 checkpoint updates/s (arithmetic, not measured).

Alerts: 70/90/100 % (cfg), once per feature+period+threshold, to CA and the admin list. Platform anomaly: day egress > 3 x 14-day median and > 10 GB.

### 9. Cost attribution

- Direct (P8): cost(t,d,r) = qty(t,d,r) * cost_rate(r,d). Resources: ingress GB, egress GB, storage GB-day per kind, cpu core-hour, gpu hour, message. No rate row => "no rate configured", never 0.
- Shared (P11): for pool p in month m, share(t) = driver(t,m)/sum(driver). Drivers: media nodes -> ingest+egress bytes; AI nodes -> ai_cpu_ms or ai_gpu_ms; DB -> events + cameras_connected unit-days; fixed -> equal. Unallocated idle = pool * (1 - used/capacity), shown separately and never spread.
- Margin = issued revenue - direct - shared. Drill: platform -> tenant -> site -> channel id (no names).

### 10. Export and deletion

- **Export:** one running per tenant, one full per 7 d; REPEATABLE READ; parts <= 2 GB ZIP64: `manifest.json` (counts, sha256), `data/*.ndjson`, `evidence/*`. Excludes hashes, tokens, keys, sealed blobs, platform notes. Ready 7 d; reauth + 15 min signed URL; audited.
- **Closure:** typed ref + password; immediate or at_period_end; 30 d cooling-off (cfg, min 7), any CA can cancel; owner `purge_hold` for legal orders.
- **Purge (resumable ledger):** revoke edges -> sessions/tokens -> object prefix delete incl. versions and transient buffer -> batched row delete in FK order from the catalogue allowlist -> anonymise users with no other membership -> residual scan of every tenant_id table = 0 except {tombstone, invoices, payments, audit chain} -> certificate into the platform chain. The ledger is replayed after any backup restore. Backups age out on the DR schedule; the certificate states the date.

### 11. Super-admin visibility boundary

| Data | Visible | Never without grant/ticket |
|---|---|---|
| Tenant/company | ref, name, country, status, profile; contact (support, billing); tax ids (billing) | - |
| Site | id, name, status | address, contacts |
| Edge | id, status, version, os, last seen, rtt | hostname, IPs, logs (only bundles the customer shared in a ticket) |
| Recorder | make, model, firmware, state, count | host, ports, templates, credentials |
| Camera | counts by status, opaque ids in usage | names, snapshots, paths (name shown only for granted cameras) |
| Events/AI | counts by module and day | rows, zones, evidence |
| Video | bytes, seconds | live: scope_live grant; evidence: scope_evidence, inline only |
| Users | counts by role | emails (only ticket requester or recovery case) |
| Audit | platform chain, verify result | tenant chain rows |

Enforced by column grants + definer functions + test. No impersonation, no break-glass.

### 12. Support grant

Ticket required. Admin requests (1..16 cameras, live and/or evidence window, 15..240 min, reason) or CA offers; the request dies at 72 h. CA reauths and may only narrow. Open: admin TOTP reauth <= 10 min; the definer checks row, time, admin, camera and service_profile in {full, limited, read_only}; max 2 sessions; ticket `expireAt = min(12 min, grant end)`; no download. Both chains are audited; CAs get a notification and the tenant UI shows `SupportViewingBanner`. Revoke, expiry, admin disable or tenant block kicks <= 5 s.

### 13. UI

Web: `/billing`, `/billing/change`, `/billing/invoices[/id]`, `/billing/payments`, `/usage`, `/users`, `/users/roles`, `/settings/{company,privacy,support-access}`, `/support[/id]`. Components: ServiceStateBanner, PlanCompareTable, ChangePreviewDialog, KeepSelectionTable, UsageMeter, ScopePicker, RoleEditor, GrantDecisionDialog, SupportViewingBanner, ExportCard, ClosureWizard.
Admin: `/overview`, `/tenants[/id]` (overview, subscription, entitlements, usage, cost, edge, support, audit), `/plans`, `/billing/{subscriptions,invoices,dunning}`, `/usage`, `/costs`, `/edge-health`, `/media`, `/ai`, `/compatibility`, `/system`, `/support`, `/recoveries`, `/config`, `/audit`, `/admins`.
