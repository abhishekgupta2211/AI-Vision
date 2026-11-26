# Project overview

> **Status: DESIGN.** Generated on 2026-11-26 from the reviewed blueprint v2. Nothing described here is implemented or tested yet; every capability is PLANNED, SIMULATED-ONLY, HARDWARE-DEPENDENT, PROVIDER-DEPENDENT, CLOUD-DEPENDENT, DEFERRED or UNAVAILABLE until its named test passes.
> Phase(s): P0. Where this document and [DECISIONS_LOG.md](DECISIONS_LOG.md) differ, the decision log wins (D-001).

## Business goal and context

Technobren Infotech is building **Technobren AI Vision**, an international multi-tenant AI CCTV SaaS:
- Customers keep their existing DVR/NVR.
- A Windows **Edge Connector** on the customer's LAN reads selected channels and pushes them **outbound** to the Technobren cloud.
- The cloud provides live view (WebRTC/WHEP, with LL-HLS fallback), AI analytics, events, snapshots, clips, optional cloud recording, notifications, reports and billing.
- A separate **Super Admin** panel manages all tenants.
- Tenant isolation must hold for 10, 100 and 1,000+ tenants.

The first plan was rejected because it listed decisions without closing the architectural gaps. This version closes every gap in owner brief B (Parts A–K, sections 1–32). Each gap now has one of two outcomes:
- a concrete design covering components, data model, API, UI, phase, acceptance tests, external dependencies and risk; or
- an explicit deferral.

Good decisions from the first plan are kept: MediaMTX, the outbound edge, RLS isolation, opaque sessions, recorder secrets kept only on the edge, the simulated recorder and the RAM guard.

**How it was produced:**
1. Five research areas were checked against upstream sources.
2. Three design tracks were written, then eight gap-closure annexes, one per area.
3. These were consolidated into one decision log, schema, API catalogue, phase plan and test matrix.
4. Three independent adversarial reviews produced 64 findings. 68 of those resolutions were accepted, 1 item stays open, and 128 corrections were applied.
5. A final consistency pass checked for leftover references to removed items.

**Owner choices already made:**
- portable tools on D: without admin rights (no Docker);
- no recorder hardware yet, so a mock recorder is used;
- build Phases 0–8 in this run;
- local git with a commit per gate on a branch, never pushed.

## Summary of the design

| Measure | Value |
|---|---|
| Brief-B requirements traced | **273 gap rows** over 32 sections. In the first plan: 29 covered, 175 partially covered, 62 missing, 7 deferred. Every row now has a solution, phase, tests and capability status |
| Architecture decisions | **239** (D-001 to D-239), plus 17 lead rulings (L1–L17) |
| Database | **144 tables** in 9 schemas, migrations 0001–0026. **133 are built in P0–P8**; the M1-SIM chain (0001–0013) creates 89 |
| API | **341 operations** across 4 apps. 313 are built in P0–P8. 106 are core: needed for M1-SIM or for isolation, revocation, TLS, secrets and truthful status |
| Acceptance matrix | **157 rows**, covering every source test id, at levels L1–L4 |
| Risks · external needs | **55** risks · **44** external hardware, cloud, provider and legal items |
| Phases | **P0–P8 in this run**. Later: P9 hardware and remote validation, P10 commercial features, P11a production baseline, P11b fleet scale. 75 work packages |

**Main changes from the first plan** (full comparison in section 1):

- **Core-first delivery.**
  - Each phase has a core gate (Gn-core) and a full gate (Gn-full).
  - **M1-SIM** = G0-core…G7-core: signup → site → edge pairing → mock recorder → live WHEP → zone → real inference → event → snapshot → in-app alert. It runs as one automated run with no seeded rows.
  - The brief's section 28 milestone is claimed only as **M1-REAL** (G9-core, P9), on a real recorder from a remote network. There, "remote playback" means live playback from another network. Historical playback from the NVR is a separate feature, validated per recorder model on real hardware.
- **Full hierarchy and permissions.**
  - Platform → Tenant → Company → Site → Edge → Recorder → Channel, with composite tenant keys and RLS on every table.
  - Access scope can be all, sites or cameras, with access groups. Custom roles come in P8.
  - Super Admin is a separate app, process, DB role and cookie, with TOTP. It has no video access unless the tenant grants time-boxed support.
- **Customer lifecycle 1–17.**
  - The password is set only after mailbox proof, which blocks account pre-hijack.
  - Trial, plans, and service profiles: full, limited, paused, read-only, blocked, closing, closed.
  - Suspension is separate from closure. Closure ends in a purge with a deletion certificate.
  - Local NVR recording is never stopped.
- **Edge Connector as a product.**
  - Setup app plus Windows service.
  - Pairing with a code, proof of possession and a 6-digit confirm.
  - Recorder secrets stay only on the edge, protected by DPAPI.
  - A canary login and a recorder-wide lockout circuit protect the recorder.
  - Proxy support, diagnostics, log bundles, uninstall, and a signed revocation notice.
  - Signed A/B updates with rollback in P8 (test key); production signing needs a certificate in P9.
- **Media.**
  - RTSPS over TCP 443, outbound only. A DB-free media agent checks ES256 tickets.
  - **MediaRevocation** stops viewers, support sessions, publishers and AI readers within 5 s of access loss.
  - Recording is off by default; event clips come in P7.
  - Continuous cloud recording (timeline, quota, export, pricing) is designed now and built in P10.
  - Historical NVR playback is designed as an SPI and stays UNAVAILABLE until a recorder model passes on real hardware.
- **AI.**
  - A 12-module registry. Only Person Detection and Restricted Zone Intrusion are built.
  - They are released only with evaluation evidence (WP 6.5b). The other modules show as planned or unavailable, with no fake controls.
  - The capacity model now uses f32, which roughly doubles the earlier AI cost estimate.
- **Honest notifications and billing.**
  - In-app alerts are core; email comes in P7.
  - Web push, SMS and WhatsApp are PROVIDER-DEPENDENT and never show a fake "delivered".
  - Billing uses a payment SPI plus a manual ledger in P5–P8; a real payment provider comes in P10.
  - Non-payment can lower a tenant to "restricted" at most.
- **Security.**
  - Opaque browser sessions and step-up re-auth.
  - A dedicated `app_eraser` role, plus a replay ledger so erasures survive restores.
  - Token type and audience are kept separate.
  - Isolation meta-tests fail on any table or route not on the allowlist.
- **Cloud.**
  - Provider evaluation; dev, staging and prod; DR with proposed RPO/RTO; immutable `home_region` for data residency.
  - P11a (production safety baseline) comes before any live revenue; P11b (fleet scale) comes last.
  - No compliance or certification claim is made.
- **Truthful status.**
  - Capability status and test result are separate.
  - `max_status.py` caps any run that used a simulator at PASS-SIMULATED.
  - L4 scale results can never be written by a local script.

## Scope per phase

| Phase | Title | Objective |
|---|---|---|
| P0 | Audit, plan, spikes | Remove technical unknowns before product code: pinned toolchain on D:, spikes with recorded numbers or fallback ADRs, document set v0, decision log and work-package ledger. Nothing is implemented at the end of P0. Gap-ref legend used in every phase: S saas, E edge, M media, A ai, O ops, X secops, F frontend, C scale. |
| P1 | Foundation | One safe skeleton that every later phase extends: frozen shared contracts, isolated database base, four ASGI apps, jobs/outbox, audit chain, two Next shells, HTTPS-only dev profile, and tooling that makes status claims honest. |
| P2 | Tenant, company, site, user, lifecycle | Isolated customer companies that can register themselves, plus the permission and service-state model every later phase enforces: tenant, default company, sites, users, AccessScope, entitlements, service_profile and a separate Super Admin. |
| P3 | Edge Connector MVP | A trusted device on the customer LAN that pairs with the right tenant and site, finds a recorder, signs in safely, enumerates channels and tests a stream, using outbound connections only and never writing to the recorder. |
| P4 | Live video (top technical priority) | Live cloud viewing from a recorder stream: outbound RTSPS ingest, node-local ticket checks, browser WHEP playback, recovery without manual action, and truthful status. Gate G4-core blocks P6 and P7. |
| P5 | Recorder and camera management | Operate cameras: choose channels, enable forwarding, see honest status and provenance, then complete fleet operations, camera-level access, sealed credentials, compatibility registry, usage metering and plan changes. |
| P6 | AI engine, zones and event ingest | Real detections from the cloud media pipeline: real inference on RTSP frames, zone intrusion and presence, event with provenance and snapshot, zone editor, honest module registry. No fake module can be enabled. |
| P7 | Events, evidence, notifications, reports | Act on detections. First package closes the M1-SIM chain (event list + in-app alert). Completion adds clips, lifecycle, exports, notification channels, retention, reports, invoices and customer support. |
| P8 | Security, reliability, observability and edge lifecycle | Harden and measure what exists: support grants, MFA, custom roles, export/closure, edge update and proxy, backups, fault matrix, load at PC scale, deployment files; final acceptance of the 20 PoC items with capped statuses. |
| P9 | Real hardware and remote network | Replace simulation with dated evidence: real recorders (L2), real network between site and cloud (L3), single-node L4-A/B/C measurements. Nothing here can be proven on the development PC. |
| P10 | Commercial features | Sellable extras on designed integration points, each off by default: continuous cloud recording, payment provider, SMS/WhatsApp, API email, further AI modules, GPU decode path and on-demand forwarding. |
| P11a | Staging and one-region production baseline | Before any live revenue: staging and one-region production with separate accounts, deploy with approvals and image rollback, managed secrets, PITR, alerting and an independent pen test. Depends on G9-core. |
| P11b | Fleet scale, partitions and cells | Prove scale on the production baseline and prepare cells for more regions without claiming multi-region readiness. |

## Vocabulary

| Term | Values |
|---|---|
| Phase tags | P0 audit/plan/spikes; P1 foundation; P2 tenant/company/site/user/lifecycle; P3 edge connector; P4 live video; P5 recorder+camera management; P6 AI; P7 events/evidence/notifications/reports; P8 security/reliability/observability; P9 real hardware + remote network; P10 commercial features; P11a staging + one-region production baseline (before live revenue); P11b fleet scale, partitions, cells, L4-D/E. Suffix: core or completion; M1-SIM = G0-core..G7-core, M1-REAL = G9-core. Gates Gn-core, Gn-full. This run builds P0-P8 |
| Capability status | PLANNED(Pn), SIMULATED-ONLY(Pn), HARDWARE-DEPENDENT(P9), PROVIDER-DEPENDENT(Pn), CLOUD-DEPENDENT(Pn), DEFERRED(Pn), UNAVAILABLE (IMPLEMENTED only later, with a passing test id) |
| Validation level | L1 simulated, L2 real hardware, L3 remote network, L4 production scale |
| Test result status | PASS-LOCAL, PASS-SIMULATED, PASS-REAL, PARTIAL, FAIL, AWAITING-HARDWARE, AWAITING-NETWORK, AWAITING-CLOUD, AWAITING-CI, AWAITING-OWNER, NOT-STARTED, DESCOPED(ADR); simulated[] non-empty caps at PASS-SIMULATED; PASS-LOCAL only for all-real local chains; result.json inference real, fake, none (separate from status) |
| Tenant status | active, suspended, closing, purging, closed; closure_requested_by_kind tenant, platform; cancel returns to status_before_closing; suspend_mode survives closing and purging |
| Tenant suspend_mode / reason | read_only, blocked / security_abuse, legal_order, nonpayment, customer_request, contract_end |
| service_profile | full, limited, paused, read_only, blocked, closing, closed (precedence closed > closing > blocked > read_only > paused > limited > full) |
| Subscription status | trialing, active, past_due, grace, restricted, expired, cancelled |
| Subscription change kind / status | activate, upgrade, downgrade, interval, quantity, cancel, resume, admin_adjust / quoted, pending_approval, pending_payment, scheduled, applied, rejected, cancelled, expired |
| Invoice / payment status | draft, issued, paid, void, uncollectible / pending, succeeded, failed, refunded, partially_refunded |
| Membership scope_mode / status | all, sites, cameras / active, disabled, removed |
| Invitation status | pending, accepted, revoked, expired |
| Roles | tenant: company_admin, site_manager, security_operator, viewer (+ custom P8); platform: platform_owner (sole holder of admin.tenant.residency), platform_ops, platform_support, platform_billing; DB (rules_md section 2): app_owner, app_migrator, app_definer, app_api, app_worker, app_platform, app_backup, app_eraser |
| Residency / region status | residency_mode standard, region_locked; catalog.regions.status planned, active, closed; jurisdiction allowed, review, blocked |
| Consent kind | tos, dpa, privacy, aup, event_evidence, continuous_recording, support_access, cross_border, ai_use |
| Edge device status (stored) | active, revoked, retired (retired_reason uninstalled, replaced, admin); policy_mode local, delegated; update_policy auto, notify, manual |
| Edge status (derived) | never_connected, online, unstable, reconnecting, offline, revoked, retired |
| Device key status | active, retiring, revoked |
| Pairing status | active, claimed, awaiting_confirmation, confirmed, rejected, expired, burned, cancelled |
| Edge command type | discovery.start, recorder.probe, recorder.set_credentials, recorder.enumerate, recorder.retry_auth, recorder.forget, recorder.relocate(P5), stream.test, stream.reconnect, edge.restart, edge.diagnostics, edge.collect_logs, identity.rotate_key(P8), edge.update(P8), edge.bandwidth_test(P8) |
| CommandState | queued, sent, acked, running, succeeded, failed, expired, superseded, cancelled |
| EdgeChannelState (edge-reported) | idle, waiting_recorder, canary, starting, live, stalled, backoff, auth_blocked, session_limited, unsupported, stopping |
| Recorder reported_state | ok, unknown(edge_offline\|stale), network_unreachable, auth_failed, unsupported, error; address_mode follow_uid, confirm, fixed |
| Recorder credential status | pending_delivery, stored_on_edge, candidate, verified, auth_failed, superseded, lost, needs_reentry |
| CameraStatus + reasons | removed; suspended(service_paused, tenant_blocked, closing); disabled(user, schedule, recorder_disabled); unsupported(codec, b_frames, long_gop, encrypted, audio_present, bitrate); policy_blocked(edge_forwarding_not_allowed, target_policy, recorder_identity_mismatch, basic_auth_only); live; degraded(low_bitrate, flapping, packet_loss, uplink_congested, long_gop, edge_control_lost, bitrate_high); unknown(media_node_unreachable, stale_report); pending(edge_never_connected, recorder_unassigned, no_capacity); edge_offline(offline, reconnecting, revoked); connecting; auth_failed(bad_credentials, locked, needs_reentry); network_unreachable(no_route, timeout, refused, address_changed) LAN only; stream_unavailable(not_found, session_limited, video_loss, no_idr); offline(upload_failed, stalled, node_lost, no_media). Only live and degraded count as online and need fresh cloud bytes |
| Online group | online, connecting, inactive, unknown, offline |
| StreamTestStatus | connected, streaming, authentication_failed, stream_unavailable, unsupported_recorder, network_unreachable (edge scope, labelled 'recorder to edge') |
| streams.support | ok, unsupported_codec, b_frames, long_gop, encrypted, audio_present, unknown |
| stream_runtime state / quality | flowing, stalled, absent / good, fair, poor, unknown |
| rec_mode (assignment) | off, buffer, continuous |
| Media node state | registering, active, draining, down, retired |
| Ticket kind / act | publish, view, ai, support / publish, read; denylist kinds device, stream, viewer, session, tenant, worker, jti |
| viewer_sessions mode / kind | live, playback / member, support |
| Recording status + reason | off, blocked(billing, plan, consent, quota), unsupported, scheduled_off, interrupted, unknown, degraded(no_segments, upload_backlog, gaps), recording; local = recorder_managed_not_reported; event_clips on, off |
| Recording gap reason | edge_offline, schedule_off (not a gap), quota, node_lost, upload_lost, clock_reset, purged, unknown |
| AI availability (global) | planned, unavailable, available |
| AI module tenant view | planned, unavailable, not_in_plan, available, active, paused |
| AI module version / model version status | draft, validated, released, deprecated, withdrawn / registered, approved, blocked, retired; hash_origin first_party, mirror, self_built |
| AI rollout stage | draft, shadow, canary, full, superseded, rolled_back; P6 uses full and rolled_back only; shadow and canary DEFERRED(P10) |
| AI configuration / geometry | draft, active, paused, invalid / ok, rescaled, review, invalid; sensitivity high, balanced, strict, custom; evidence_mode none, snapshot, snapshot_clip |
| AI rule type / zone kind / direction | presence, intrusion, zone_entry, zone_exit, line_crossing / polygon, line / a_to_b, b_to_a, both; color_token zone-1..zone-8 |
| AI camera status + reason | not_enabled; blocked(not_in_plan, module_unavailable, edge_policy_denied, forwarding_off, service_profile, geometry_invalid, config_paused); scheduled_off; waiting_stream; waiting_capacity; starting; running; degraded(low_fps, capacity, geometry_review); error(no_worker, model_unavailable, runtime_error); unknown(stale_report) |
| AI worker state / runtime state | starting, active, draining, model_invalid, lost / starting, running, degraded, no_stream, model_unavailable, error |
| Event status | open, acknowledged, resolved, false_positive; ongoing = ended_at IS NULL; source ai, system, manual |
| False-positive reason_code | no_person, animal, reflection_shadow, poster_mannequin, vehicle, authorised_person, wrong_zone, duplicate, other |
| Event resolution_code / end_reason | handled, no_action, duplicate, test, other / left, max_episode, schedule, config_changed, worker_lost, stream_lost |
| event_actions action | created, ended, ack, resolve, reopen, false_positive, severity_change, comment, evidence_ready, evidence_failed, evidence_deleted, escalated, notified, suppressed, exported, merged |
| System event types | camera.offline, edge.offline, recorder.unreachable, recorder.auth_failed, ai.error, clip.failed, storage.quota_warning, storage.quota_exceeded, notify.delivery_failed, event_storm |
| Severity | info, low, medium, high, critical (info for system events only) |
| Event evidence_status | none, pending, partial, ready, failed |
| Snapshot status / purpose / variant | requested, uploading, ready, failed, deleting, deleted / event, manual, zone_reference / clean, overlay, thumb |
| Clip status / fail_reason | pending, extracting, ready, partial, failed, deleting, deleted / no_recording, buffer_expired, node_lost, audio_policy, upload_failed, codec_mismatch; source buffer, recording |
| Recording segment state | uploading, ready, deleting, missing |
| Evidence integrity | unverified, ok, mismatch, missing |
| Export kind / state | events, report, audit, access_log, evidence_index, evidence_bundle, recording_range, tenant_data(full\|metadata\|evidence) / queued, running, ready, partial, failed, cancelled, expired; format csv, jsonl, zip |
| Notification channel | in_app (P7 core), email (P7), web_push PROVIDER-DEPENDENT(P9), sms, whatsapp (P10), webhook (DEFERRED P10) |
| Notification delivery status | queued, deferred, sending, retry_wait, accepted, delivered, read, failed, dead, expired, suppressed, not_configured |
| Provider config_status | ready, not_configured, disabled, not_implemented |
| Escalation state / attempt outcome | active, stopped, exhausted, cancelled / accepted, retryable, rate_limited, permanent, endpoint_gone, unknown, circuit_open |
| Support ticket status / grant status | open, waiting_support, waiting_customer, resolved, closed / requested, approved, denied, withdrawn, revoked, expired; priority p1..p4 |
| Compat tested_status | supported, partial, unsupported, simulated_only, untested; validation_level none, L1, L2, L3; validation_env real_hardware, simulator, none; review draft, published |
| Adapter keys | onvif, hikvision, dahua, generic_rtsp |
| Edge release status / channel | draft, published, paused, withdrawn / pilot, beta, stable; kind binary, trust_bundle |
| Job state | queued, running, succeeded, failed, dead |
| status_transitions dimension | stream, ai, recording, edge, recorder |
| Audit category / outcome | auth, access, change, security, system / success, failure, denied |
| Service account kind | media_agent, ai_worker, ops |
| WS close codes | 4400 protocol, 4401 auth, 4403 revoked, 4408 hello timeout, 4409 superseded, 4413 too big, 4426 upgrade, 4429 slow, 1012 drain |
| WS message types | edge to cloud: hello, heartbeat, reported, command_ack, command_progress, command_result, ticket_request, edge_event, error; cloud to edge: welcome, heartbeat_ack, desired, command, ticket_grant, reconnect, revoked, error |
| Env prefixes | AIV_ only: AIV_PUBLIC_*, AIV_DB_{API,WORKER,PLATFORM,MIGRATOR,BACKUP,ERASER}_DSN, AIV_PG_*, AIV_SESSION_*, AIV_KEYS_DIR, AIV_OBJECTSTORE*, AIV_S3_* (AIV_S3_ERASER_KEY_FILE), AIV_SMTP_*, AIV_MAIL_*, AIV_EDGE_*, AIV_AGENT_* (AIV_AGENT_LOCAL_SECRET), AIV_AI_* (AIV_AI_OFFLINE_GRACE), AIV_MTX_* (AIV_MTX_HARD_KBPS), AIV_EDGE_MTX_*, AIV_MOCK_*, AIV_FAULT_* |
| Path prefixes and cookies | /api/v1, /edge/v1, /internal/v1, /admin/v1 (admin host only), /hooks/v1/notify (P10); cookies __Host-aiv_sid, __Host-aiv_adm; header X-AIV-Request: 1 |
| Spike ids | P0-1 PG (+ definer-without-policy and NULL-CHECK proofs), P0-2 mock NVR loop, P0-3 forward+hook+loopback WHEP, P0-4 detectors (synthetic frames), P0-5 Next build, P0-6 throttle (+ rtt250 case), P0-7 service worker (recorded fact only), P0-8 M1 footprint (Profile M, G0-core); F0-F16 P4 entry (F7 8 channels), F17 record hot-add (WP 7.5), F18 relay direct, F19 relay shaped (P4 only if P0-6 fails both pumps, else P8), F20 CONNECT, F21 RTSP in WSS |
| API error codes (review additions) | uplink_insufficient, codec_unsupported, schedule_out_of_scope, rule_out_of_scope, scope_incompatible, already_used, grant_inactive, invalid_kind, plan_not_available, document_changed, region_unavailable |
| Outbox audience | scope, member (membership_id required), tenant (payload without ids) |
| Replay ledger kind | erasure, device_revoke, user_disable, session_revoke_all, credential_reset, grant_revoke, service_account_revoke, consent_withdraw |
| Erasure class | delete, anonymise, retain (per table in expected_catalog.py; unlisted = CI failure) |
| Operation x-profile | create, edit, operate, protect, read |
| Session stage | tenant mfa, full; admin enroll, mfa, full |
| Admin token kind | activate, totp_reset, password_reset |
| Token typ / lease purpose | dt+jwt (aud edge), lease+jwt (aud internal), mt+jwt (aud media), rev+jws; manifest and probe typed per D-225 / ai, frame, clip |
| Keyring purpose | device_token, lease, media_ticket, manifest, probe, revocation, plus existing evidence_hmac, data, backup |
| Edge tls_mode | verified, inspected, unknown_root (inspected and unknown_root = update_only) |

## What is not claimed

- Nothing is implemented. Every control above is a design until its named test passes, and until P9 all evidence is L1 on one 7.8 GB PC, much of it PASS-SIMULATED.
- Recorder vendor behaviour (lockout counters, session limits, B-frames, firmware quirks) is only simulated until M1-REAL. The redial guard (D-233) and canary rules may still fail on real devices, and if F7 fails the SourceGate becomes mandatory.
- Capacity, AI node counts and unit costs are estimates. Under f32 the AI cost is about double the earlier figure. No price or capacity claim is allowed before L4-A/B in P9.
- Production media TLS depends on fingerprint pinning or MediaRelay. Inspecting proxies and public-root changes stay an operational risk, reduced but not removed by update_only mode and the P9 certificate issuance gate.
- Revocation is 5 s or less only while the media agent is synced. If the agent is cut off from the internal API, revoked viewers, AI readers and publishers can continue for up to 900 s, and the UI says so.
- Erasure and restore correctness rely on generated policy matrices, the replay ledger and CI meta-tests. Provider replicas and backups can still hold deleted data for up to 35 d, as the certificate states.
- S3 presigned GET URLs are not session-bound (5 min window). Conditional PUT and checksum support is a hard provider prerequisite that is not yet verified for any chosen provider.
- Long-haul TCP ingest (customer in the USA, cloud in another region) fails for the default stream at 1 % or more loss. v1 can only warn and recommend a lower bitrate until P9 data decides on SRT or regional cells.
- Legal and compliance: all consent, retention, audit, cross-border and AI-use texts are drafts. No compliance claim is made, and unresearched countries stay blocked until counsel reviews.
- Delivery: M1-SIM may have to run in stages on this PC, and the core scope may exceed the owner's time box. Any cut must follow the stated order and never touch isolation, revocation, TLS, secrets, step-up, truthful status or the real AI event chain.
