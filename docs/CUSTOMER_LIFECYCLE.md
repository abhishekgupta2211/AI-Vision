# Customer lifecycle

> **Status: DESIGN.** Generated on 2026-11-26 from the reviewed blueprint v2. Nothing described here is implemented or tested yet; every capability is PLANNED, SIMULATED-ONLY, HARDWARE-DEPENDENT, PROVIDER-DEPENDENT, CLOUD-DEPENDENT, DEFERRED or UNAVAILABLE until its named test passes.
> Phase(s): P2, P5, P7, P8. Where this document and [DECISIONS_LOG.md](DECISIONS_LOG.md) differ, the decision log wins (D-001).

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

## 2. Gap rows closed by this design (10)

Brief-B sections: 2. Full matrix: [GAP_MATRIX.md](delivery/GAP_MATRIX.md).

#### SAAS-B2.1-4+B2.18: Registration, email verification, company and company-admin creation, password reset

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P2 core (register, complete, login); P2 completion (reset, resend) (● core gate of this phase)
- **Capability status:** PLANNED(P2)
- **Gap:** Password set before mailbox proof (pre-hijack); no region, subdivision, document hashes, resend or default company
- **Solution:** POST /auth/register stores request only (home_region, subdivision, accepted_documents sha256), uniform 202; /register/complete sets password and name, atomically creates tenant, default company, CA, trial, consents
- **Where (components, DB, API, UI):** auth module; identity.registration_requests, auth_tokens, app.companies, consent_records; /api/v1/auth/register{,/complete,/resend}, /auth/password/*; /register
- **Acceptance tests:** TEN-02, SCY-06 (T-SAAS-04, T-SAAS-05, T-SEC-53, T-FE-08)
- **External dependencies and risk:** SMTP sender for real mail (file sink locally); signup abuse limited by IP and e-mail rate limits

#### SAAS-B2.5: Trial or subscription activation

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P2 core (trial at signup); P2 completion (expiry, notices) (● core gate of this phase)
- **Capability status:** PLANNED(P2)
- **Gap:** trial_ends_at existed; default plan source, end behaviour, notices, extension and activation undefined
- **Solution:** Trial from setting signup.plan_version_id (503 signup_unavailable if none published); plan_versions.trial_days; T-7/-3/-1 notices; 7 d grace then expired; admin activates or extends via subscription PATCH; recompute_profile
- **Where (components, DB, API, UI):** billing module, lifecycle job; billing.subscriptions, catalog.plan_versions, platform.settings; GET /api/v1/subscription, PATCH /admin/v1/tenants/{id}/subscription
- **Acceptance tests:** BIL-03 (T-SAAS-06, T-SAAS-18)
- **External dependencies and risk:** Owner plan limits and trial days; trial stop surprises users, so dates are shown at signup

#### SAAS-B2.6-11+B2.12-13: Journey steps 6-13: site, edge, recorder, channels, AI, live, alerts, evidence, usage

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P2 core (state API); P3 core (wizard); P5-P7 (later steps) (● core gate of this phase)
- **Capability status:** SIMULATED-ONLY(P3); HARDWARE-DEPENDENT(P9)
- **Gap:** Wizard existed; no resume state, per-step block reasons, entitlement blocks or usage step
- **Solution:** GET /onboarding/state computes steps[{key,status,blocked_by,href}] from rows only; PATCH stores dismissed, skipped, site_id; live step needs status live plus a decoded frame; edge_install completes on first pairing start
- **Where (components, DB, API, UI):** onboarding service; app.companies.onboarding; GET /api/v1/onboarding/state, PATCH /api/v1/onboarding; /onboarding stepper
- **Acceptance tests:** TEN-03, BIL-06 (T-SAAS-07, T-FE-09, T-SAAS-27)
- **External dependencies and risk:** None; state must compute in < 100 ms from counts only

#### SAAS-B2.14+B2.15: Subscription renewal, upgrade and downgrade

- **Status in first plan:** MISSING
- **Phase:** P5 completion (changes); P7 completion (renewal, invoice)
- **Capability status:** PLANNED(P5); PLANNED(P7)
- **Gap:** No period rollover, renewal notices or invoice trigger; the change-request flow was cut by the critic
- **Solution:** 15-min quote via billing.quote_change from plan_prices; confirm and cancel definers; apply_change by worker; upgrade now, downgrade at period end with keep selection (disable, never delete); period rolls 00:05 UTC, then invoice
- **Where (components, DB, API, UI):** billing module, worker; billing.subscription_changes (app_api SELECT only), subscription_items, invoices; /api/v1/subscription/changes(/preview); /billing
- **Acceptance tests:** BIL-02, BIL-03 (T-SAAS-14, T-SAAS-16, T-SAAS-19, T-SAAS-46)
- **External dependencies and risk:** Owner prices; renewal double run blocked by idempotency on (subscription, period_start)

#### SAAS-B2.16: Suspension and reactivation

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P2 core (API); P2 completion (UI); P4 core (media effect) (● core gate of this phase)
- **Capability status:** PLANNED(P2)
- **Gap:** Modes existed; no notice rule, service_profile, closure interplay, protective-action rule or epoch bump
- **Solution:** platform_owner only, re-auth, typed ref, reason; suspend_mode orthogonal to closure; recompute_profile writes service_profile; x-profile protect still allowed; reactivate bumps stream epochs, rebuilds desired; NVR never touched
- **Where (components, DB, API, UI):** platform app, billing.recompute_profile, desired builder; platform.tenants; POST /admin/v1/tenants/{id}/suspend, /reactivate; ServiceStateBanner
- **Acceptance tests:** TEN-04 (T-SAAS-08, T-SAAS-09)
- **External dependencies and risk:** None; suspending the wrong tenant is prevented by typed ref plus re-auth

#### SAAS-B2.17a: Customer data export

- **Status in first plan:** MISSING
- **Phase:** P7 completion (export_jobs); P8 completion (tenant_data)
- **Capability status:** PLANNED(P8)
- **Gap:** Only CSV reports existed; no full tenant export, manifest or download control
- **Solution:** export_jobs kind tenant_data in the backend worker: streaming zip from ObjectStore, each object re-hashed, ES256 JWS manifest from DB rows; re-auth; 1 running and 1 full per 7 d; 7 d file; scope rechecked; all CAs notified
- **Where (components, DB, API, UI):** exports module, worker, ObjectStore; app.export_jobs; POST /api/v1/exports {kind:tenant_data}, /exports/{id}/access; /settings/data
- **Acceptance tests:** ISO-14 (T-SAAS-35, T-SAAS-36)
- **External dependencies and risk:** None; exfiltration by a hijacked CA limited by re-auth, notices and rate

#### SAAS-B2.17b: Account deletion (company closure and purge)

- **Status in first plan:** MISSING
- **Phase:** P8 completion
- **Capability status:** PLANNED(P8)
- **Gap:** Close endpoint was cut; no cooling-off, purge, residual check, certificate or restore safety
- **Solution:** /company/closure with typed ref and re-auth, 30 d cooling-off (min 7), cancel to status_before_closing; resumable purge as app_eraser with S3 eraser key, {pre,deleted,post} per table, certificate only if clean; replay_ledger
- **Where (components, DB, API, UI):** worker --queue erasure, platform app; platform.tenant_purges, replay_ledger; /api/v1/company/closure, POST /admin/v1/tenants/{id}/closure; /settings/data
- **Acceptance tests:** TEN-06, OPS-01 (T-SAAS-37, T-SAAS-38, T-SEC-55, T-FE-34)
- **External dependencies and risk:** Counsel on legal retention periods; irreversible, so cooling-off and the legal_order guard apply

#### SAAS-B2.19: Invitation workflows

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P2 completion
- **Capability status:** PLANNED(P2)
- **Gap:** Invite carried sites only: no camera scope, resend limit, re-auth or scope compatibility check
- **Solution:** Invite with role or custom role and scope{mode,site_ids,camera_ids,group_ids}; re-auth; resend 3/day; scope revalidated at accept (422 scope_incompatible); a company_admin invite notifies all other CAs
- **Where (components, DB, API, UI):** users module; identity.invitations; /api/v1/invitations, /invitations/{id}/resend, /auth/invitations/{lookup|accept}; InviteDialog, ScopePicker, /accept-invite
- **Acceptance tests:** ISO-06, TEN-05 (T-SAAS-10, T-FE-31)
- **External dependencies and risk:** SMTP for real mail; stale scope at accept drops invalid ids, empty scope = 409

#### SAAS-B2.20: Account recovery when the last company admin loses access

- **Status in first plan:** MISSING
- **Phase:** P8 completion
- **Capability status:** PLANNED(P8)
- **Gap:** No path when the only company admin loses credentials or mailbox
- **Solution:** Uniform 202 opens a case; out-of-band check; two different platform admins (CHECK approved_by<>handled_by); 72 h cooling with cancel link to all CAs; result is an invitation, never a session
- **Where (components, DB, API, UI):** auth, platform app; platform.account_recoveries; /api/v1/auth/account-recovery(/cancel), /admin/v1/recoveries; /recover-account, admin /recoveries
- **Acceptance tests:** TEN-07 (T-SAAS-40)
- **External dependencies and risk:** Owner identity-check procedure; social engineering countered by two persons, cooling and notices

#### SAAS-B2.21: Customer support requests (tickets)

- **Status in first plan:** MISSING
- **Phase:** P7 completion; P8 completion (open refs)
- **Capability status:** PLANNED(P7)
- **Gap:** Only video grants existed; no ticket, conversation or shared-diagnostics model
- **Solution:** support_tickets with public/internal messages; refs the customer explicitly shares (support_ticket_refs) with per-kind permission; no file upload; e-mail on reply; refs opened only via support_open_ref (P8)
- **Where (components, DB, API, UI):** support module; app.support_tickets, support_ticket_messages, support_ticket_refs; /api/v1/support-tickets*; /support, /support/new, /support/[id]
- **Acceptance tests:** ADM-03 (T-SAAS-30, T-SAAS-31, T-FE-35)
- **External dependencies and risk:** Support staffing and SMTP; secrets pasted in text get a pattern warning

## 3. API operations (43)

Areas: admin-tenants, auth, onboarding, public, support. ● = core. Full fields are in [API_SPECIFICATION.md](API_SPECIFICATION.md).

| Operation | Permission | Phase | Core | Summary |
|---|---|---|---|---|
| `GET /admin/v1/overview` | admin.tenant.read | P5 |  | Platform counts without customer content |
| `GET /admin/v1/tenants` | admin.tenant.read | P2 | ● | List within visibility boundary |
| `GET /admin/v1/tenants/{tenant_id}` | admin.tenant.read | P2 | ● | Detail, counts only |
| `POST /admin/v1/tenants/{tenant_id}/closure` | admin.tenant.close | P8 |  | Contract-end closure by platform (closure_requested_by_kind=platform); no purge hold |
| `POST /admin/v1/tenants/{tenant_id}/reactivate` | admin.tenant.suspend | P2 | ● | Clear suspend_mode (platform_owner only); restore profile, epoch+1, rebuild desired; closing or purging status is kept |
| `PUT /admin/v1/tenants/{tenant_id}/residency` | admin.tenant.residency | P2 |  | residency_mode and subdivision only |
| `POST /admin/v1/tenants/{tenant_id}/suspend` | admin.tenant.suspend | P2 | ● | read_only or blocked; legal_order on a closing tenant cancels the closure in the same transaction |
| `POST /api/v1/auth/account-recovery` | @public | P8 |  | Open recovery case |
| `POST /api/v1/auth/account-recovery/cancel` | @public | P8 |  | Existing admin cancels by mailed token |
| `POST /api/v1/auth/invitations/{lookup\|accept}` | @public | P2 |  | Read or accept invitation |
| `POST /api/v1/auth/login` | @public | P2 | ● | Password login; new session |
| `POST /api/v1/auth/logout` | @session | P2 | ● | End session; kick own viewers [x-profile protect] |
| `POST /api/v1/auth/mfa/recovery-codes` | @session | P8 |  | Regenerate recovery codes (added) [x-profile protect] |
| `DELETE /api/v1/auth/mfa/totp` | @session | P8 |  | Disable own TOTP [x-profile protect] |
| `POST /api/v1/auth/mfa/totp/{enroll\|confirm}` | @session | P8 |  | Enrol TOTP; recovery codes shown once [x-profile protect] |
| `POST /api/v1/auth/mfa/verify` | @session stage=mfa | P8 |  | Second login step [x-profile protect] |
| `POST /api/v1/auth/password/change` | @session | P2 |  | Change password; revokes other sessions [x-profile protect] |
| `POST /api/v1/auth/password/{forgot\|reset}` | @public | P2 |  | Reset mail; reset revokes all sessions |
| `POST /api/v1/auth/reauth` | @session | P2 | ● | Step-up; sets reauth_at for 10 min |
| `POST /api/v1/auth/register` | @public | P2 | ● | Start signup; stores request only, no password or name (D-223) |
| `POST /api/v1/auth/register/complete` | @public | P2 | ● | Verify mail; set password and name; create tenant, company, CA, trial atomically; consume other open requests; cross_border consent when region country <> country |
| `POST /api/v1/auth/register/resend` | @public | P2 |  | Resend verification mail |
| `GET /api/v1/auth/session` | @session | P2 | ● | App bootstrap; only source of permissions |
| `GET /api/v1/auth/sessions` | @session | P2 |  | List own sessions |
| `POST /api/v1/auth/sessions/revoke-others` | @session | P2 |  | Revoke all other own sessions [x-profile protect] |
| `DELETE /api/v1/auth/sessions/{session_id}` | @session | P2 | ● | Revoke one own session [x-profile protect] |
| `POST /api/v1/auth/switch-tenant` | @session | P2 | ● | Switch active membership; rotates token |
| `PATCH /api/v1/onboarding` | edge.pair | P3 | ● | Store dismissed, skipped, active site |
| `GET /api/v1/onboarding/state` | site.read | P2 | ● | Steps computed from data |
| `GET /api/v1/overview` | camera.read | P5 |  | Derived counts; null = outside scope |
| `POST /api/v1/client-reports` | @public | P8 |  | Browser errors, vitals and CSP reports (one sink); header-only CSRF exemption: application/reports+json, never reads the session, insert-only |
| `GET /api/v1/legal/documents` | @public | P2 | ● | Published legal and consent texts |
| `GET /api/v1/public/config` | @public | P2 | ● | Pre-login app configuration |
| `GET /api/v1/regions` | @public | P2 | ● | Signup regions and country status |
| `GET,POST /api/v1/support-grants` | support_grant.manage | P8 |  | List; CA creates an approved grant (no offered state); cross_border derived server-side, 409 consent_required opens the consent prompt |
| `GET /api/v1/support-grants/{grant_id}` | support_grant.manage | P8 |  | Grant detail |
| `GET /api/v1/support-grants/{grant_id}/access-log` | support_grant.manage | P8 |  | Every support open |
| `POST /api/v1/support-grants/{grant_id}/approve` | support_grant.manage | P8 |  | Approve an admin request; narrowing only; cross_border derived server-side |
| `POST /api/v1/support-grants/{grant_id}/{deny\|revoke}` | support_grant.manage | P8 |  | Deny or revoke; kick <= 5 s [x-profile protect] |
| `GET,POST /api/v1/support-tickets` | support_ticket.create \| support_ticket.read_all | P7 |  | List own (all with read_all); create |
| `GET /api/v1/support-tickets/{ticket_id}` | support_ticket.create (own) \| read_all | P7 |  | Ticket with public messages |
| `POST /api/v1/support-tickets/{ticket_id}/messages` | support_ticket.create | P7 |  | Reply; refs share objects with support |
| `POST /api/v1/support-tickets/{ticket_id}/status` | support_ticket.create | P7 |  | Resolve, close, reopen <= 14 d |

## 4. Data model (4 tables)

Full columns, keys and policies are in [DATABASE_SCHEMA.md](DATABASE_SCHEMA.md).

| Table | Migration | Phase | Purpose | RLS / erasure |
|---|---|---|---|---|
| `platform.account_recoveries` | 0021 | P8 completion | Lost-admin recovery case | P+D (insert by authn.recovery_request); erasure anonymise via purge_step (claimed_email_norm, new_email_norm, ip set NULL) |
| `platform.legal_documents` | 0003 | P1 core (texts are drafts) | Versioned legal and consent texts | G (platform write) |
| `platform.tenant_purges` | 0021 | P8 completion | Resumable purge steps and certificate | P+D; erasure retain (permanent) |
| `platform.tenants` | 0003 | P1 core | Isolation and billing boundary, lifecycle and one derived service profile | special on id: api SELECT + UPDATE(name,timezone,policy) own row; worker SELECT; platform ALL; +D; erasure retain (tombstone) |

## 5. Acceptance rows (0)

See [ACCEPTANCE_MATRIX.md](delivery/ACCEPTANCE_MATRIX.md).

## Decisions referenced in this document

Full text from the decision log, which is authoritative.

- **D-001 Precedence** (P0): Order: owner brief B, lead rulings L1-L17, this log, area annexes, critic section 6, earlier designs, research, original plan. Where an annex, table, endpoint list or test text differs from this log, this log wins; use the alias list. *Why:* One source of truth for the merge. *Replaces:* All area decision lists as separate authorities.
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
