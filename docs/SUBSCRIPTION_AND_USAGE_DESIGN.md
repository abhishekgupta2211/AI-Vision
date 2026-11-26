# Subscription, billing and usage design

> **Status: DESIGN.** Generated on 2026-11-26 from the reviewed blueprint v2. Nothing described here is implemented or tested yet; every capability is PLANNED, SIMULATED-ONLY, HARDWARE-DEPENDENT, PROVIDER-DEPENDENT, CLOUD-DEPENDENT, DEFERRED or UNAVAILABLE until its named test passes.
> Phase(s): P2, P5, P7, P10. Where this document and [DECISIONS_LOG.md](DECISIONS_LOG.md) differ, the decision log wins (D-001).

## Contents

1. Design
2. Gap rows closed by this design
3. API operations
4. Data model
5. Acceptance rows
6. Decisions referenced

## 1. Design

**Status.** Design only. P2 core: registration, trial from setting signup.plan_version_id, entitlements, service_profile, suspend API. P5: metering and plan change. P7: invoices with a manual billing provider. P8: closure, tenant export, purge, account recovery. P10: payment provider (PROVIDER-DEPENDENT), sandbox-tested after G9-core; live keys only after G11a-core (D-237). No prices or limits in code; Starter, Business and Enterprise are illustrative seed rows; production signup returns 503 until a plan is published (D-039).

**Customer lifecycle**

| Step | Mechanism | Phase |
|---|---|---|
| 1-4 register, verify, company, admin | POST /auth/register (no password; home_region, documents) then /register/complete sets password and creates tenant, default company, company admin and trial in one transaction (D-223) | P2 core |
| 5 trial or subscription | trialing; activation by admin, payment in P10 | P2, P5 |
| 6-11 site, edge, recorder, channels, AI, live | server-computed GET /onboarding/state | P2-P6 core |
| 12-13 alerts, usage | events and in-app alert; 5 min metering | P5-P7 |
| 14-15 renewal, upgrade, downgrade | preview (15 min quote), then confirm through definers (D-046) | P5 |
| 16 suspend, reactivate | platform_owner only (D-044) | P2 |
| 17 export, deletion | export job tenant_data; /company/closure; purge as app_eraser (D-059) | P8 |
| reset, invitations, support | single-use mail tokens; invite carries role and scope; tickets P7, video grants P8 | P2-P8 |
| recovery | uniform 202, ticket, out-of-band check, 2 admins, 72 h cooling, then an invitation, never a session (D-061) | P8 |

```mermaid
stateDiagram-v2
  [*] --> active : registration_complete
  active --> suspended : platform_owner, re-auth, reason, read_only or blocked
  suspended --> active : reactivate, owner only, epoch+1
  active --> closing : tenant or platform closure, typed ref, re-auth
  suspended --> closing : platform closure
  closing --> active : cancel in cooling-off
  closing --> suspended : legal_order applied, closure cancelled
  closing --> purging : purge_after reached, no legal_order
  purging --> closed : certificate only if deleted = pre and post = 0
  closed --> [*]
```

Cooling-off 30 d (min 7). Cancel returns to status_before_closing; a tenant may cancel only its own closure. suspend_mode is orthogonal and survives closing and purging; a tenant cannot start closure while suspended for security_abuse or legal_order. A nonpayment suspension needs restricted or expired plus notice (409 notice_not_met).

```mermaid
stateDiagram-v2
  [*] --> trialing : signup plan setting
  trialing --> active : activation
  trialing --> grace : trial ended
  grace --> expired : trial grace 7 d over
  active --> active : renewal
  active --> past_due : invoice overdue D0
  past_due --> grace : D+7
  grace --> restricted : D+21, automatic ceiling
  restricted --> expired : human-scheduled stop, at least 14 d notice
  active --> expired : cancel at period end
  past_due --> active : paid
  grace --> active : paid or activated
  restricted --> active : paid
  expired --> active : paid or reactivated
  expired --> cancelled : replaced or closed
```

Non-payment reaches at most restricted automatically; billing jobs halt if one run would worsen more than max(3, 5 %) of paying tenants (D-042, D-051).

**What keeps working** (one derived service_profile column, written only by billing.recompute_profile, D-040)

| Capability | full | limited | paused | read_only | blocked | closing | closed |
|---|---|---|---|---|---|---|---|
| Customer DVR/NVR local recording | yes | yes | yes | yes | yes | yes | yes |
| Edge service, LAN checks, control | on | on | on | on | on | on | revoked, wiped |
| Forwarding, live, AI, events, clips | on | on | stopped | on | stopped | stopped | off |
| Evidence read and download | yes | yes | yes | yes | CA | CA | no |
| Login | all | all | all | all | CA | CA | none |
| Create resources | yes | no | no | no | no | no | no |
| Protect actions: disable user, revoke, forwarding or AI off, password, MFA | yes | yes | yes | yes | CA | CA | no |
| Billing pages, tickets, export | yes | yes | yes | yes | CA | CA | no |
| Cloud recording (P10) | on | stops after 72 h + 2 notices | stopped, kept | on | stopped | stopped | deleted |

Mapping: trialing, active, past_due, grace = full; restricted = limited; expired = paused; suspension = read_only or blocked. Missing billing data: media continues, creates fail closed. CA = company admins.

**Billing and usage rules**
- Plan change (D-046): upgrade now, downgrade at period end with a keep selection; excess is disabled, never deleted; writes only through billing.quote_change, confirm_change, cancel_change and apply_change; only public, published, non-retired targets.
- Proration by UTC day, integer minor units, half-up per line, currency fixed per subscription (D-047). Invoices: draft, issued, paid, void, uncollectible; gapless number at issue; tax lines typed by admin; no tax-compliance claim (D-050).
- Our DB owns billing data; the provider is only a hosted-checkout rail; never card data (D-048). P10 webhooks: signature over raw body, event-id inbox, re-fetch before applying (D-049).
- Entitlements are checked only on create, enable, invite, accept, confirm and export, never on reconnect, heartbeat, ticket renewal, event ingest or clip upload. Over limit: keep running, block new, 409 entitlement_exceeded (D-058). Monthly meters follow overage_policy block_new, bill or notify_only.
- Every 5 min one transaction turns agent and AI counters into usage_metrics: counts (sites, edges, recorders, users, cameras), streams_active, ingest and egress bytes, viewer and AI seconds, AI frames and compute ms, storage bytes, events, clips (D-053, D-054). A meter without a source shows n/a, never 0 (D-055). Alerts at 70, 90 and 100 %. Cost per tenant uses dated cost_rates in P8, shared pools in P11b; a missing rate shows "no rate configured" (D-056).

### Entitlement keys

catalog.features keys. Limits: companies.max, sites.max, edges.max, recorders.max, cameras.max, users.max, streams.forwarding.max, ai.cameras.max, viewers.concurrent.max, stream.kbps.max (warn only), storage.gb (evidence: snapshots + clips), retention.snapshot_days.max, retention.clip_days.max, retention.event_days.max, clip.seconds.max, export.gb.max; P10: recording.cameras.max, recording.storage.gb, retention.recording_days.max. Metered per month: egress_gb.month, ai.camera_hours.month, viewer_hours.month, notify.email.month, notify.web_push.month; P10: notify.sms.month, notify.whatsapp.month. overage_policy block_new | bill | notify_only. Boolean: ai.module.<module_key>, reports.export, notify.email, notify.web_push, roles.custom (P8); P10: recording.continuous, notify.sms, notify.whatsapp, notify.webhook. Enum: support.tier. Effective = unexpired override ?? plan value + add-on quantity. Publish fails if a required key is missing. Removed: live.main_stream. Meters (billing.usage_metrics): sites, edges, recorders, users, cameras_connected, streams_active, ingest_bytes, ingest_kbps_avg, ingest_kbps_peak, egress_bytes, viewer_seconds, ai_camera_seconds, ai_frames, ai_infer_ms, ai_cpu_ms, ai_gpu_ms (P9), storage_bytes.{snapshot,clip,export,recording P10}, events, snapshots, clips, recording_seconds (P10), notify.<channel>.

## 2. Gap rows closed by this design (15)

Brief-B sections: 17, 18. Full matrix: [GAP_MATRIX.md](delivery/GAP_MATRIX.md).

#### SAAS-B17.1: Pricing dimensions and monthly/annual plans without hardcoded prices

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P5 completion
- **Capability status:** PLANNED(P5)
- **Gap:** Limits existed; no price model, interval, currency or proration rule.
- **Solution:** catalog.plan_prices per plan version: component bound to a feature or meter, flat, per_unit_licensed or per_unit_metered, interval month|year, currency; immutable after publish; UTC-day proration in integer minor units (D-047).
- **Where (components, DB, API, UI):** billing module; catalog.features, plan_prices, billing.subscriptions, subscription_items; GET /api/v1/plans, /admin/v1/plans/*; /billing PlanCompare
- **Acceptance tests:** T-SAAS-13, T-SAAS-14, T-SAAS-19, BIL-02
- **External dependencies and risk:** Owner prices and currencies; tiered pricing not in v1 (new pricing_model later)

#### SAAS-B17.3: Trial, expiry, suspension, grace periods and restriction policy

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P2 core (trial, suspend API, banners); P5 expiry; P7 dunning (● core gate of this phase)
- **Capability status:** PLANNED(P2)
- **Gap:** States partly defined; expiry, grace dates, single enforcement column and UI banners missing.
- **Solution:** States trialing..cancelled feed service_profile (only billing.recompute_profile writes); non-payment caps at restricted (D0, D+7, D+21); expiry after trial +7 d or period-end cancel; suspend by platform_owner with [R]; banners.
- **Where (components, DB, API, UI):** billing worker, recompute_profile; billing.subscriptions, platform.tenants; /api/v1/subscription, /admin/v1/tenants/{id}/suspend; BannerStack
- **Acceptance tests:** T-SAAS-06, T-SAAS-08, T-SAAS-17, T-SAAS-18, T-FE-33, TEN-04
- **External dependencies and risk:** Owner billing policy; a dunning run could restrict many tenants (breaker, RK-34)

#### FE-B17-1: Upgrade, downgrade and renewal: change engine and subscription screens

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P5 completion
- **Capability status:** PLANNED(P5)
- **Gap:** Plan view only; change flow, renewal and keep-selection rules were cut.
- **Solution:** Quote (15 min) via billing.quote_change from plan_prices, then confirm_change; upgrade now, downgrade at period end with keep selection, excess disabled; app_api SELECT only; worker renews at period_end when auto_renew.
- **Where (components, DB, API, UI):** billing definers quote/confirm/cancel/apply_change; billing.subscription_changes; /api/v1/subscription/changes(/preview); /billing
- **Acceptance tests:** T-SAAS-14, T-SAAS-15, T-SAAS-16, T-SAAS-19, T-SAAS-46, T-FE-32
- **External dependencies and risk:** Owner plan limits; user expects instant change, so pending/scheduled/applied is shown

#### SAAS-B17.4: Invoices and payment history

- **Status in first plan:** MISSING
- **Phase:** P7 completion
- **Capability status:** PLANNED(P7)
- **Gap:** No invoice, credit note, payment record or screen.
- **Solution:** billing.invoices and invoice_lines with gapless number per series at issue; credit notes; HTML view P7, PDF P10; payments recorded by platform_billing with unique reference; mail only to verified billing_email; no pay button.
- **Where (components, DB, API, UI):** billing module; billing.invoices, invoice_lines, invoice_sequences, payments; /api/v1/invoices, /payments, /admin/v1/invoices/*; /billing tabs
- **Acceptance tests:** T-SAAS-20, T-SAAS-21, T-SAAS-22, T-FE-32, BIL-04
- **External dependencies and risk:** Seller entity, invoice series, tax adviser; no tax-compliance claim (RK-35)

#### SAAS-B17.6: Usage alerts

- **Status in first plan:** MISSING
- **Phase:** P5 in-app; P7 email
- **Capability status:** PLANNED(P5)
- **Gap:** No threshold evaluation, dedupe or recipient rule.
- **Solution:** usage.eval every 15 min compares usage with limits at configurable thresholds (1-5, default 70/90/100 %) in billing_accounts.usage_alerts; fires once per threshold per period (billing.usage_alerts); in-app P5, email P7.
- **Where (components, DB, API, UI):** worker usage.eval, notifications; billing.usage_alerts, billing_accounts; GET,PUT /api/v1/usage/alert-settings; QuotaBanner, /billing usage
- **Acceptance tests:** T-SAAS-26, BIL-07
- **External dependencies and risk:** SMTP for email; alert noise, limited to once per threshold per period

#### SAAS-B17.7: Over-limit handling

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P2 core (create checks); P5 overage and downgrade (● core gate of this phase)
- **Capability status:** PLANNED(P2)
- **Gap:** Create-time block only; downgrade, override expiry and metered overage undefined.
- **Solution:** Entitlements checked only on create, enable, invite, accept, confirm and export; never on reconnect, renew, ingest or clip upload; over limit keeps running, blocks new with 409 entitlement_exceeded; overage_policy per feature.
- **Where (components, DB, API, UI):** entitlements service; plan_entitlements.overage_policy, entitlement_overrides, usage_counters; 409 on create routes; QuotaBanner
- **Acceptance tests:** T-SAAS-12, T-SAAS-16, BIL-01
- **External dependencies and risk:** None; tenants may run over limit; admin worklist, CA always keeps one viewer

#### SAAS-B17.8: Illustrative Starter, Business, Enterprise; no hardcoded prices or limits

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P2 core (● core gate of this phase)
- **Capability status:** PLANNED(P2)
- **Gap:** No seed policy or guard against plan literals in code.
- **Solution:** Dev seed rows flagged illustrative without prices; signup uses setting signup.plan_version_id, none published = 503 signup_unavailable; plan versions immutable after publish (trigger); repo test rejects plan literals in code.
- **Where (components, DB, API, UI):** seed, platform plans; catalog.plans, plan_versions, plan_entitlements; /admin/v1/plans/*, platform.settings; label Illustrative
- **Acceptance tests:** T-SAAS-13, T-SAAS-06
- **External dependencies and risk:** Owner plan shapes and limits; production signup returns 503 until a plan is published

#### SAAS-B17.9: Payment provider abstraction; real payment integration deferred

- **Status in first plan:** DEFERRED
- **Phase:** P10 (sandbox after G9-core; live after G11a-core)
- **Capability status:** PROVIDER-DEPENDENT(P10)
- **Gap:** Interface named only; no SPI contract, webhook rules or release gate.
- **Solution:** BillingProvider SPI with ManualBillingProvider (P5-P8), no card data; P10 hosted checkout and /webhooks/billing/{provider}: raw-body signature, unique event id inbox, re-fetch; sandbox after G9-core, live keys need G11a-core.
- **Where (components, DB, API, UI):** infra/billing SPI; billing.billing_accounts, provider_events (P10); POST /api/v1/invoices/{id}/checkout, /api/v1/webhooks/billing/{provider}
- **Acceptance tests:** T-SAAS-23, T-SAAS-24, BIL-05
- **External dependencies and risk:** Provider account and keys; webhook forgery or replay (signature, inbox, re-fetch)

#### SAAS-B17.10: Billing failure never terminates customer local CCTV recording

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P3 core; L2 proof P9 (● core gate of this phase)
- **Capability status:** PLANNED(P3); HARDWARE-DEPENDENT(P9)
- **Gap:** Stated for streams; recorder writes and record-control calls were not blocked.
- **Solution:** Recorder adapters read-only; repo test fails on any recorder write or record-control call; billing and suspension only change desired forwarding; service_profile matrix test; edge text 'Your recorder keeps recording.'
- **Where (components, DB, API, UI):** edge recorder adapters, billing; no table; desired state only; edge Setup UI and dashboard text
- **Acceptance tests:** T-SAAS-09, T-SAAS-25, REC-02
- **External dependencies and risk:** Real NVR for L2; vendor side effects unknown until hardware (RK-11)

#### SAAS-B18.1: Track cameras, streams, bandwidth, storage, clips, users, edges, sites per tenant

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P5 completion
- **Capability status:** PLANNED(P5)
- **Gap:** Meters named; formulas, exactly-once rule, dimensions and screen missing.
- **Solution:** Every 5 min one transaction reads agent counters, advances usage_checkpoints and writes media.stream_stats_5m and daily usage_metrics (tenant, site, channel dims); live counts in usage_counters; UsageMeter and 30-day chart.
- **Where (components, DB, API, UI):** worker metering, media agent; usage_checkpoints, usage_metrics, usage_counters, media.stream_stats_5m; /api/v1/usage/summary, /usage/metrics; /billing
- **Acceptance tests:** T-SAAS-27, T-SAAS-28, T-FE-32, BIL-06
- **External dependencies and risk:** None; counter resets handled per session key; drift shows last recount time

#### SAAS-B18.2: Stream bitrate, AI processing time and GPU usage

- **Status in first plan:** MISSING
- **Phase:** P5 bitrate; P6 AI meters; GPU P10
- **Capability status:** PLANNED(P6); CLOUD-DEPENDENT(P10)
- **Gap:** Only ai_camera_seconds named; no bitrate, compute or GPU meter.
- **Solution:** Agent kbps_60s gives ingest avg and peak; /internal/v1/ai/runtime carries cumulative ai_camera_seconds, ai_frames, ai_infer_ms, ai_cpu_ms, ai_gpu_ms per lease and seq; GPU batch time split by frames; absent meter shows n/a.
- **Where (components, DB, API, UI):** media agent, AI engine, worker; usage_metrics, stream_runtime.kbps_60s; POST /internal/v1/ai/runtime; /billing usage, admin /usage
- **Acceptance tests:** T-SAAS-28, T-AI-42, BIL-06
- **External dependencies and risk:** GPU host for ai_gpu_ms; shared-batch GPU time is an allocation, labelled so

#### SAAS-B18.3: Continuous recording usage

- **Status in first plan:** DEFERRED
- **Phase:** P10
- **Capability status:** DEFERRED(P10)
- **Gap:** Meter omitted with the cut feature.
- **Solution:** recording_seconds and storage_bytes.recording reserved in contracts; rows written only once P10 recording exists (no fake zero); recording.storage.gb quota uses measured bytes; estimate before enable.
- **Where (components, DB, API, UI):** media agent, worker; billing.usage_metrics, recording_days; /api/v1/usage/metrics, POST /api/v1/recording/estimate (P10)
- **Acceptance tests:** T-SAAS-28, T-MEDIA-33, T-MEDIA-41
- **External dependencies and risk:** Cloud storage pricing; cost growth controlled by quota and estimate

#### SAAS-B18.4: Cost attribution per customer

- **Status in first plan:** MISSING
- **Phase:** P8 direct; P11b shared pools
- **Capability status:** PLANNED(P8)
- **Gap:** No cost model per customer.
- **Solution:** platform.cost_rates (dated, basis invoice|list_price|estimate) x meters = direct cost (P8); missing rate shows 'no rate configured'; shared pools and idle via platform.cost_allocations in P11b; basis label on every figure.
- **Where (components, DB, API, UI):** platform app; platform.cost_rates, cost_allocations (P11b), usage_metrics; GET,POST /admin/v1/cost-rates, GET /admin/v1/costs; admin /usage
- **Acceptance tests:** T-SAAS-43, BIL-06
- **External dependencies and risk:** Provider invoices for rates; estimates read as actual cost (RK-35)

#### SAAS-B18.5: Configurable quotas

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P2 limits; P5 metered quotas
- **Capability status:** PLANNED(P5)
- **Gap:** Limits only; metered quotas, overage policy and override expiry missing.
- **Solution:** Typed catalog.features; plan_entitlements int, bool or text plus overage_policy; metered features with a monthly period (notify.<channel>.month); per-tenant entitlement_overrides with expiry by admin; GET /entitlements.
- **Where (components, DB, API, UI):** entitlements service; catalog.features, plan_entitlements, billing.entitlement_overrides; /api/v1/entitlements, /admin/v1/tenants/{id}/entitlement-overrides
- **Acceptance tests:** T-SAAS-12, T-SAAS-26, BIL-01
- **External dependencies and risk:** Owner limits; blocking viewing in an incident (CA keeps one viewer)

#### SAAS-B18.6: Platform admins identify which customer consumes which resources

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P5 completion
- **Capability status:** PLANNED(P5)
- **Gap:** Per-tenant page only; no top-N, drill-down or anomaly view.
- **Solution:** GET /admin/v1/usage ranks tenants per meter (storage_bytes, ingest, AI time) with drill to site and channel ids, never names (D-035); anomaly rule and CSV; camera and user counts only via platform.tenant_overview().
- **Where (components, DB, API, UI):** platform app; usage_metrics, column allowlist; GET /admin/v1/usage, /admin/v1/overview; admin /usage, /overview
- **Acceptance tests:** T-SAAS-28, T-SAAS-29, ADM-01
- **External dependencies and risk:** None; camera names hidden by design, so ids are shown

## 3. API operations (37)

Areas: admin-billing, admin-usage, billing, usage, webhooks. ● = core. Full fields are in [API_SPECIFICATION.md](API_SPECIFICATION.md).

| Operation | Permission | Phase | Core | Summary |
|---|---|---|---|---|
| `POST /admin/v1/dunning/breaker/release` | admin.subscription.manage | P7 |  | Release halted run |
| `GET /admin/v1/dunning/worklist` | admin.subscription.manage | P7 |  | Overdue, over-limit, stop-scheduled; breaker state |
| `GET,POST /admin/v1/invoices` | admin.invoice.manage | P7 |  | List; create draft |
| `GET /admin/v1/invoices/{invoice_id}` | admin.invoice.manage | P7 |  | Invoice detail |
| `POST /admin/v1/invoices/{invoice_id}/payments` | admin.payment.record | P7 |  | Record received payment; moves no money |
| `POST /admin/v1/invoices/{invoice_id}/{issue\|void\|credit-note}` | admin.invoice.manage | P7 |  | Issue (gapless number), void, credit |
| `GET,POST /admin/v1/plans` | admin.plan.manage | P2 |  | List; create plan |
| `PATCH /admin/v1/plans/{plan_key}` | admin.plan.manage | P2 |  | Rename or hide |
| `GET,POST /admin/v1/plans/{plan_key}/versions` | admin.plan.manage | P2 |  | List; create draft version (prices P5) |
| `PATCH /admin/v1/plans/{plan_key}/versions/{version_id}` | admin.plan.manage | P2 |  | Edit draft |
| `POST /admin/v1/plans/{plan_key}/versions/{version_id}/{publish\|retire}` | admin.plan.manage (publish: owner) | P2 |  | Publish (owner) or retire |
| `GET /admin/v1/subscription-changes` | admin.subscription.manage | P5 |  | Approval queue |
| `POST /admin/v1/subscription-changes/{change_id}/decide` | admin.subscription.manage | P5 |  | Approve or reject |
| `GET,POST /admin/v1/tenants/{tenant_id}/entitlement-overrides` | admin.subscription.manage | P2 |  | List; add override |
| `DELETE /admin/v1/tenants/{tenant_id}/entitlement-overrides/{feature_key}` | admin.subscription.manage | P2 |  | Remove override |
| `GET,PATCH /admin/v1/tenants/{tenant_id}/subscription` | admin.tenant.read \| admin.subscription.manage | P2 |  | View; activate, extend trial, pause dunning, set terms |
| `POST,DELETE /admin/v1/tenants/{tenant_id}/subscription/service-stop` | admin.subscription.manage | P7 |  | Schedule >= 14 d or cancel |
| `GET,POST /admin/v1/cost-rates` | admin.cost.read \| admin.cost.manage | P8 |  | Dated rates |
| `GET /admin/v1/costs` | admin.cost.read | P8 |  | Direct cost per tenant; null = no rate |
| `GET /admin/v1/usage` | admin.usage.read | P5 |  | Top-N and drill-down, all meters (storage, AI, media) |
| `GET,PUT /api/v1/billing-account` | subscription.read \| subscription.manage | P5 |  | Invoice recipient; new mail must be verified |
| `POST /api/v1/billing-account/verify` | @public | P7 |  | Verify billing mail by token (added) |
| `GET /api/v1/entitlements` | subscription.read | P2 |  | Effective limits and use |
| `GET /api/v1/invoices` | invoice.read | P7 |  | Issued invoices |
| `GET /api/v1/invoices/{invoice_id}` | invoice.read | P7 |  | Invoice with lines; print view in UI |
| `POST /api/v1/invoices/{invoice_id}/checkout` | subscription.manage | P10 |  | Hosted checkout session |
| `GET /api/v1/payments` | invoice.read | P7 |  | Payment history |
| `GET /api/v1/plans` | subscription.read | P2 |  | Published plans; null price = contact sales |
| `GET /api/v1/subscription` | subscription.read | P2 |  | State, period, dunning dates, pending change |
| `GET,POST /api/v1/subscription/changes` | subscription.read \| subscription.manage | P5 |  | History; confirm a quote via billing.confirm_change definer |
| `POST /api/v1/subscription/changes/preview` | subscription.manage | P5 |  | Quote via billing.quote_change definer: proration, over-limit impact |
| `GET,DELETE /api/v1/subscription/changes/{change_id}` | subscription.read \| subscription.manage | P5 |  | Detail; withdraw pending or scheduled via billing.cancel_change definer |
| `GET,PUT /api/v1/usage/alert-settings` | usage.read \| subscription.manage | P5 |  | Thresholds and recipients |
| `GET /api/v1/usage/metrics` | usage.read | P5 |  | Daily series (CSV through /exports) |
| `GET /api/v1/usage/summary` | usage.read | P5 |  | Period use vs limits |
| `POST /api/v1/webhooks/billing/{provider}` | @public (signature) | P10 |  | Verify raw body, inbox, re-fetch before apply |
| `GET,POST /hooks/v1/notify/{provider_key}` | @public (signature) | P10 |  | Provider challenge and delivery callbacks |

## 4. Data model (14 tables)

Full columns, keys and policies are in [DATABASE_SCHEMA.md](DATABASE_SCHEMA.md).

| Table | Migration | Phase | Purpose | RLS / erasure |
|---|---|---|---|---|
| `billing.billing_accounts` | 0014 | P5 completion | Invoice recipient and provider link | T + TP (billing, owner in app) +D(SELECT, named columns; UPDATE billing_email_verified_at via billing.verify_billing_email 0017) +E(retain; company_id SET NULL) |
| `billing.entitlement_overrides` | 0006 | P2 core | Per-tenant override of a feature | TP, api SELECT +E |
| `billing.invoice_lines` | 0017 | P7 completion | Line items | TR + TP +D +E(retain) |
| `billing.invoice_sequences` | 0017 | P7 completion | Gapless number per series and fiscal year | D |
| `billing.invoices` | 0017 | P7 completion | Invoices and credit notes | TR (api SELECT only non-draft) + TP +D +E(retain) |
| `billing.payments` | 0017 | P7 completion | Payment history (manual now, provider P10) | TR + TP +D +E(retain) |
| `billing.provider_events` | 0025 | P10 | Payment webhook inbox | D |
| `billing.subscription_changes` | 0014 | P5 completion | Quotes and scheduled plan changes | TR (api SELECT only) + TP +D (writes only via billing.quote_change, confirm_change, cancel_change [EXECUTE app_api] and apply_change [EXECUTE app_worker, app_platform]) +E |
| `billing.subscription_items` | 0014 | P5 completion | Licensed add-on quantities | TR + TP +D +E(retain) |
| `billing.subscriptions` | 0006 | P2 core | Subscription state machine | TR + TP +D (write only by billing.transition / apply_change) +E(retain) |
| `billing.usage_alerts` | 0014 | P5 completion | Threshold alert dedupe and history | T + TP +E |
| `billing.usage_checkpoints` | 0014 | P5 completion | Exactly-once delta of cumulative counters | T (worker only) +E |
| `billing.usage_counters` | 0006 | P2 core | Locked live counters for limits | T + TP +D(INSERT) +E |
| `billing.usage_metrics` | 0014 | P5 completion | Daily dimensioned usage | TP (worker write) +E |

## 5. Acceptance rows (7)

| Id | Title | Phase | Level | Here (stand-in) | Best status here | Pass criterion | Evidence artefact | Covers |
|---|---|---|---|---|---|---|---|---|
| BIL-01 | Entitlements, over-limit and downgrade | P2 core; downgrade P5 | L1 integration | yes. No stand-in | PASS-LOCAL | 20 concurrent creates at limit give exactly limit rows, else 409 entitlement_exceeded; reconnect, heartbeat, renew, ingest, clip never call the service (spy); unfit keep selection 409; at period end only non-kept disabled, none deleted; re-upgrade re-enables same ids | report | T-SAAS-12, T-SAAS-16; B2.15, B17.7, B18.5 |
| BIL-02 | Plans immutable, proration, upgrade | P5 completion | L1 unit, e2e | yes. Stand-in: illustrative seed plans | PASS-LOCAL | Published version update 409; missing required key 422; no plan name or limit literal outside seed; 10,000 random prorations (0 and 3 decimals, leap, month end): same plan 0, charge <= full; rights rise <=60 s after approval; expired quote 410; second pending change 409; amount = quote; app_api INSERT/UPDATE on subscription_changes denied, writes only via billing.quote_change/confirm_change/cancel_change/apply_change; activate or admin_adjust 422 invalid_kind; private, unpublished or retired plan 409 plan_not_available | property-test report | T-SAAS-13, T-SAAS-14, T-SAAS-15, T-SAAS-46; B17.1, B17.2, B17.8 |
| BIL-03 | Trial, renewal, dunning clock and ceiling | P2 trial; P5; P7 dunning | L1 | yes. Stand-in: fake clock | PASS-LOCAL | Trial end = now + plan days; no plan 503; notices T-7/-3/-1 once; 7 d grace then expired, evidence readable; anchor 31 right for 24 months, double run 1 invoice; D-14..D+60 never beyond restricted without service_stop_at; provider lag pauses; 6 of 100 worsening halts; edge desired for local recording never changes | clock-walk log | T-SAAS-06, T-SAAS-17, T-SAAS-18, T-SAAS-19, T-SCL-23, T-SCL-45; B2.5, B2.14, B17 |
| BIL-04 | Invoices, payments and provider SPI | P7 completion | L1 db, integration | yes. Stand-in: ManualBillingProvider, Fake in tests | PASS-LOCAL | 50 parallel issues give 50 consecutive numbers <=16 chars, no gap after rollback, totals = lines; drafts hidden; duplicate external_ref 409; tenant cannot write; unverified billing mail gets none; full payment on expired tenant restores in the same transaction, forwarding <=30 s; Manual and Fake pass one suite, Fake refused in production | db report | T-SAAS-20, T-SAAS-21, T-SAAS-22, T-SAAS-23; B17.4, B17.5, B17.9 |
| BIL-05 | Payment webhooks with a real provider | P10 (sandbox after G9-core; live keys need G11a-core) | L1, provider sandbox | partial. Stand-in: signed fixtures; sandbox needs account | NOT-STARTED (P10); later PARTIAL, AWAITING-OWNER | Bad signature 400, altered byte fails, duplicate id no effect, reversed order ends in provider-fetched state; CSRF exemptions only billing webhooks and the header-only /client-reports sink (T-SEC-04); no card data stored; live keys only after G11a-core | fixture replay log | T-SAAS-24; B17.9 |
| BIL-06 | Metering accuracy, exactly-once and cost attribution | P5; AI P6; cost P8 | L1 | yes. Stand-in: mock streams; GPU absent | PASS-LOCAL (GPU AWAITING-HARDWARE) | Kill between statements never double counts; counter reset handled; ingest bytes within 1 % and shaper cross-check 2 % over 10 min; ai_camera_seconds within 2 %, replay no double; tenant = sum sites = sum channels; per-tenant sum = platform total; absent meters n/a; missing rate null not 0; mid-month rate split by day; pool sums incl. idle | meter comparison CSV | T-SAAS-27, T-SAAS-28, T-SAAS-43, T-AI-42, T-SCL-46; B18 |
| BIL-07 | Usage alerts, billing screens and banners | P5; P7; P8 | L1 e2e-ui | yes. Stand-in: seeded usage in test DB | PASS-LOCAL | Each threshold once per period, raising limit does not re-fire; admin keeps one viewer when blocked; 7 states x roles banners; creates disabled with reason in restricted; local-recording sentence present; downgrade preview lists exact resources; no price when none, no pay control without provider | Playwright report | T-SAAS-26, T-FE-32, T-FE-33; B17.6, B17.7, B18.5 |

## Decisions referenced in this document

Full text from the decision log, which is authoritative.

- **D-001 Precedence** (P0): Order: owner brief B, lead rulings L1-L17, this log, area annexes, critic section 6, earlier designs, research, original plan. Where an annex, table, endpoint list or test text differs from this log, this log wins; use the alias list. *Why:* One source of truth for the merge. *Replaces:* All area decision lists as separate authorities.
- **D-035 Super-admin data view** (P2): app_platform sees only the column allowlist of SAAS annex 11 (adds companies, billing accounts, tickets to critic M2). Names of cameras, hosts, IPs, users, events, evidence stay hidden. expected_catalog.py must match exactly; canary test. *Why:* Super Admin must not see customer private data. *Replaces:* Closes saas-C8; from saas-D21; extends M2.
- **D-039 Signup plan** (P2): Signup uses setting signup.plan_version_id. No published plan = 503 signup_unavailable. Starter, Business, Enterprise are illustrative dev seed rows without prices. *Why:* No hardcoded prices or limits. *Replaces:* from saas-D27.
- **D-040 Service profile** (P2): tenants.service_profile (full, limited, paused, read_only, blocked, closing, closed) is the single derived column every enforcement point reads. Written only by billing.recompute_profile in the transaction of the state change. *Why:* No divergent suspension logic. *Replaces:* from saas-D6; replaces A section 6 table.
- **D-042 Non-payment ceiling** (P5-P8): Non-payment can reach at most restricted automatically (overdue D0, D+7, D+21, configurable). expired needs a human-scheduled service_stop_at with >= 14 d notice. *Why:* L14; billing must not end service unexpectedly. *Replaces:* Closes saas-C2; from saas-D7.
- **D-044 Tenant suspension** (P2): Only platform_owner, with re-auth, typed tenant ref and reason code. nonpayment needs restricted or expired plus notice, else 409 notice_not_met. Reactivation bumps stream epochs and rebuilds desired state. suspend_mode is orthogonal to closure and survives closing and purging; only platform_owner clears it. A tenant cannot start closure while suspended for security_abuse or legal_order (409 wrong_state). Applying legal_order to a closing tenant cancels the closure in the same transaction. *Why:* Security action separate from billing. *Replaces:* from saas-D9.
- **D-046 Plan change** (P5): Preview (quote 15 min) then confirm. Upgrade now, downgrade at period end with a keep selection; excess is disabled, not deleted. Result pending_approval, scheduled or applied. Paths /subscription/changes(/preview). P5. app_api has SELECT only on subscription_changes. Writes go through definers billing.quote_change, confirm_change, cancel_change (EXECUTE app_api) and apply_change (EXECUTE app_worker, app_platform), which recompute quotes from plan_prices and accept only public, published, non-retired targets. Tenant kinds: upgrade, downgrade, interval, quantity, cancel, resume. *Why:* Brief B 2 and 17. *Replaces:* Closes saas-C3, frontend-C9; from saas-D11, frontend-D20; reverses M15 cut.
- **D-047 Proration** (P5): UTC-day proration, integer minor units, half-up per line, currency fixed per subscription. Metered usage is priced by the plan valid at that day's end. *Why:* Explainable and testable. *Replaces:* from saas-D12.
- **D-048 Billing source** (P5-P10): Own DB owns plans, subscriptions, invoices and usage. BillingProvider SPI with ManualBillingProvider and invoice ledger in P5-P8; real provider with hosted checkout P10. No card data ever. *Why:* L14; provider independence. *Replaces:* from saas-D13; replaces billing_customers, billing_events.
- **D-049 CSRF exemptions** (P8, P10): Two exemptions only: billing webhooks (P10, full: /api/v1/webhooks/billing/*, signature over raw body, unique event id inbox, re-fetch before applying) and /api/v1/client-reports (header-only, never reads the session, insert-only); asserted by test (T-SEC-04). *Why:* Duplicates and unordered delivery are normal. *Replaces:* Closes saas-C10; from saas-D14.
- **D-050 Invoices** (P7): draft, issued, paid, void, uncollectible; kind invoice or credit_note. Number assigned at issue from a locked gapless sequence per series and fiscal year, max 16 chars. Tax lines typed by admin; no tax-compliance claim. *Why:* Fits a CGST-shaped rule; adviser must confirm. *Replaces:* from saas-D15.
- **D-051 Billing job guards** (P7): next_state() is pure. Dunning can be paused; provider lag > 6 h stops the clock; a run that would worsen more than max(3, 5 %) of paying tenants halts for manual release. Missing billing data: media continues, creates fail closed. *Why:* Prevents mass accidental restriction. *Replaces:* none (new).
- **D-053 Metering** (P5): Every 5 min one transaction reads agent counters, advances usage_checkpoints and writes media.stream_stats_5m and daily usage_metrics (tenant, site, channel dims). No usage_events. billing_accounts replaces billing_customers; provider_events only P10. *Why:* Exactly once, few rows; stats table feeds usage (L6). *Replaces:* Closes saas-C4; from saas-D16; replaces usage.media_window.
- **D-054 AI metering** (P6): ai_camera_seconds (service time) and ai_frames, ai_infer_ms, ai_cpu_ms, ai_gpu_ms (compute) are separate. /ai/runtime carries SAAS counters per lease and seq; GPU batch time is shared by frames. *Why:* Pricing and cost need different measures. *Replaces:* from saas-D17; replaces ai.device_ms names.
- **D-055 Absent meters** (P5): Meters without a source (GPU, recording before P10) have no row and show n/a, never 0. *Why:* No fake zero. *Replaces:* from saas-D18.
- **D-056 Cost attribution** (P8, P11b): Direct cost by dated cost_rates in P8; shared pools and unallocated idle in P11b. Missing rate = 'no rate configured'. *Why:* Honest until real invoices exist. *Replaces:* from saas-D19.
- **D-058 Entitlement enforcement** (P2): Checked on create, enable, invite, accept, confirm and export only; never on reconnect, heartbeat, ticket renewal, event ingest or clip upload. Over limit: keep running, block new, 409 entitlement_exceeded. *Why:* Billing must not break running video. *Replaces:* none (kept).
- **D-059 Export and closure** (P8): /company/closure with typed ref and re-auth, immediate or at period end, 30 d cooling-off (min 7). Cancel returns to status_before_closing; a tenant may cancel only tenant-initiated closures. No purge hold; purge step 0 refuses while suspend_reason = legal_order. Purge (resumable) runs as app_eraser (D-222) and records {pre, deleted, post} per table; certificate only if deleted = pre and post = 0 everywhere. Tenant export = export_jobs kind tenant_data. Closure P8. *Why:* Brief B 2.17. *Replaces:* from saas-D23; reverses M15 cut of tenant close.
- **D-061 Account recovery** (P8): Uniform 202, ticket, out-of-band check, two different admins, 72 h cooling with cancel link to all company admins, then an invitation; never a session. *Why:* Prevents takeover through support. *Replaces:* from saas-D24.
- **D-223 Registration** (P2): POST /auth/register takes no password or display name. Password and display name are set at /register/complete after mailbox proof. Completion consumes all other open requests for that e-mail. Existing users get an account-exists mail behind a uniform 202. home_region, subdivision and accepted_documents[{id,sha256}] are captured at register; a cross_border consent is written at completion when the region country differs from the tenant country. *Why:* Prevents account pre-hijacking; captures residency at signup. *Replaces:* Closes SEC-R06, CF-10; password at register.
- **D-237 Production baseline before revenue** (P10, P11a, P11b): P11a = staging + one-region production baseline (separate accounts, deploy with approvals and image rollback, managed secrets, PITR, alerting, pen test), depends on G9-core. P11b = fleet scale, partitions, Valkey, PgBouncer, cells, L4-D/E. P10 may be built and sandbox-tested after G9-core; live payment keys, real SMS/WhatsApp sends and paid continuous recording need G11a-core. *Why:* No real money before staging and production safety. *Replaces:* Closes CF-08; single P11 phase.
