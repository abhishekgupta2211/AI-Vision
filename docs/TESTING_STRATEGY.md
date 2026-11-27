# Testing strategy and validation levels

> **Status: DESIGN.** Generated on 2026-11-26 from the reviewed blueprint v2. Nothing described here is implemented or tested yet; every capability is PLANNED, SIMULATED-ONLY, HARDWARE-DEPENDENT, PROVIDER-DEPENDENT, CLOUD-DEPENDENT, DEFERRED or UNAVAILABLE until its named test passes.
> Phase(s): P1, P8. Where this document and [DECISIONS_LOG.md](DECISIONS_LOG.md) differ, the decision log wins (D-001).

## Contents

1. Design
2. Gap rows closed by this design
3. API operations
4. Data model
5. Acceptance rows
6. Decisions referenced

## 1. Design

**Status.** Nothing has been run. Evidence goes to docs/evidence/<row>/result.json {id, status, level, commit, env, simulated[], artefacts[], inference: real, fake or none}. max_status.py caps every result: any simulated component = at most PASS-SIMULATED; PASS-LOCAL only when every component is real local software; PASS-REAL only with an operator run.json (device, firmware, network, date); no local script may write an L4 PASS (D-238, D-007). A test result never raises a capability above its level cap (D-003).

**Four levels**

| Level | What | Where, phase |
|---|---|---|
| L1 simulated | mock NVR (RTSP facade, ISAPI, Dahua, ONVIF, WS-Discovery, 401, 453, lockout), fault proxy and shaper, licensed clips, simulated CONNECT and MITM proxy, two local nodes, fs + moto, file mail sink, fake clock | this PC, P0-P8 |
| L2 real hardware | DVR with coax camera; NVRs (Hikvision family, Dahua family, generic ONVIF) with PoE; low-privilege users; at least 3 recorder families before G9 | owner lab, P9 |
| L3 remote network | cloud VM; edge behind NAT or CGNAT with no inbound rule; allow-only firewall; 5 ISP cuts; browser on a second ISP; proxy and TLS-inspection lab; netem loss; ACME renewal; PITR drill; real mail | VM + second network, P9 |
| L4 production scale | L4-A media node to stop rule, L4-B AI per host type, L4-C DB write mix and failover (P9, rented); L4-D two-region viewers, L4-E 72 h with 100 tenants, 1,000 streams, 500 AI cameras (P11b) | rented hosts |

L2 procedure per recorder: record model and firmware; discovery, then manual add; one wrong password must not lock; enumerate and compare with the front panel; main/sub codec, GOP, B-frames, audio; unplug coax or PoE 60 s, code within 30 s; raise sessions to 453; local viewer and recording unaffected; reboot, IP change, password change; 24 h run; service install, DPAPI, update, uninstall; publish a recorder_test_runs row (a newer failed run downgrades).

**Gates.** Every phase has Gn-core and Gn-full, generated from api_catalogue.yaml (x-core) and gates.yaml (D-004). M1-SIM = G0-core..G7-core + row M1-SIM: one Playwright + pytest run from signup to in-app alert, no seeded rows beyond the allowed platform seed, real WHEP decode and real inference on a simulated source. M1-REAL = G9-core and is the only brief milestone claim. Isolation, revocation, TLS, secret handling, step-up and truthful status are always core.

**This PC** (Windows 11, 7.8 GB RAM, no GPU, no Docker or CI). One heavy job at a time; the guard warns below 700 MB free and refuses below 200 MB or above 90 % commit; lock wait max 480 s, then exit 75; suites under 8 min; browser closed for G4, G6 and Profiles C/D. P0-8 runs Profile M (PG, api, Caddy, 2 MediaMTX, agent, edge, mock, next start, AI at 3 fps, one msedge WHEP tile, pytest + Playwright) for 10 min: pass = frame-age p95 <= 1.0 s and >= 300 MB available; below 200 MB for > 10 s marks a run PARTIAL. If P0-8 fails, M1-SIM runs as 3 stages on one DB and one run id (D-012).

**What runs where**

| Area | L1 on this PC | Needs outside |
|---|---|---|
| Isolation, RBAC, scope, audit | yes: every route, SSE topic, media surface | cloud stack (L3), load (L4) |
| Signup, lifecycle, billing states | yes, file mail | real mail (L3), payment provider (P10) |
| Pairing, WS, commands, Setup UI | yes | NAT and proxy (L3) |
| Edge service, installer, update | partial: unit tests, PyInstaller smoke | admin PC, signing certificate (P9) |
| Discovery, auth, channels, lockout | simulated | each recorder model (L2) |
| RTSPS ingest, tickets, kick | yes, 2-4 loopback streams | 443 with loss (L3), L4-A |
| WHEP, HLS, renewal | yes, loopback, 1-16 readers | second network, Safari, iOS |
| AI pipeline, zones | yes: real inference, 1-2 cameras, approved clips | site footage (L2), L4-B, GPU |
| Events, evidence, in-app alert | yes, fs + moto | managed S3 |
| Email, push, SMS, WhatsApp | fakes only | providers (P7-P10) |
| Continuous recording (P10) | partial: 2 cameras x 1 h | 16 cameras x 24 h, managed S3 |
| Backup, DR, observability | local restore, alert-rule lint | VM, PITR, RPO/RTO drill |
| Capacity | slopes B1-B7 only | L4-A to L4-E |

Spikes: P0-1 to P0-8 in P0; F0-F16 before G4-core (F7 with 8 channels); F17 record hot-add at the start of WP 7.5; F18/F19 (relay direct, shaped) before G4-core only if P0-6 shows both pumps fail, otherwise in P8 with F20 (CONNECT) and F21 (RTSP in WSS). G8-full may close with AWAITING-CI, AWAITING-HARDWARE or AWAITING-CLOUD rows after owner review. External needs (recorders, admin PC, VM, domain, second network, certificates, update keys, providers, counsel) are listed in the external-needs sheet.

Key files these gates depend on (planned, not yet created): D:\AI Vision\tests\acceptance\max_status.py, D:\AI Vision\backend\tests\isolation\expected_catalog.py, D:\AI Vision\docs\delivery\gates.yaml, D:\AI Vision\contracts\api_catalogue.yaml, D:\AI Vision\docs\capacity\model.json.

### Status vocabularies

| Vocabulary | Values |
|---|---|
| Phase tags | P0 audit/plan/spikes; P1 foundation; P2 tenant/company/site/user/lifecycle; P3 edge connector; P4 live video; P5 recorder+camera management; P6 AI; P7 events/evidence/notifications/reports; P8 security/reliability/observability; P9 real hardware + remote network; P10 commercial features; P11a staging + one-region production baseline (before live revenue); P11b fleet scale, partitions, cells, L4-D/E. Suffix: core or completion; M1-SIM = G0-core..G7-core, M1-REAL = G9-core. Gates Gn-core, Gn-full. This run builds P0-P8 |
| Capability status | PLANNED(Pn), SIMULATED-ONLY(Pn), HARDWARE-DEPENDENT(P9), PROVIDER-DEPENDENT(Pn), CLOUD-DEPENDENT(Pn), DEFERRED(Pn), UNAVAILABLE (IMPLEMENTED only later, with a passing test id) |
| Validation level | L1 simulated, L2 real hardware, L3 remote network, L4 production scale |
| Test result status | PASS-LOCAL, PASS-SIMULATED, PASS-REAL, PARTIAL, FAIL, AWAITING-HARDWARE, AWAITING-NETWORK, AWAITING-CLOUD, AWAITING-CI, AWAITING-OWNER, NOT-STARTED, DESCOPED(ADR); simulated[] non-empty caps at PASS-SIMULATED; PASS-LOCAL only for all-real local chains; result.json inference real, fake, none (separate from status) |
| Tenant status | active, suspended, closing, purging, closed; closure_requested_by_kind tenant, platform; cancel returns to status_before_closing; suspend_mode survives closing and purging |
| Subscription status | trialing, active, past_due, grace, restricted, expired, cancelled |
| Subscription change kind / status | activate, upgrade, downgrade, interval, quantity, cancel, resume, admin_adjust / quoted, pending_approval, pending_payment, scheduled, applied, rejected, cancelled, expired |
| Invoice / payment status | draft, issued, paid, void, uncollectible / pending, succeeded, failed, refunded, partially_refunded |
| Membership scope_mode / status | all, sites, cameras / active, disabled, removed |
| Invitation status | pending, accepted, revoked, expired |
| Residency / region status | residency_mode standard, region_locked; catalog.regions.status planned, active, closed; jurisdiction allowed, review, blocked |
| Edge device status (stored) | active, revoked, retired (retired_reason uninstalled, replaced, admin); policy_mode local, delegated; update_policy auto, notify, manual |
| Edge status (derived) | never_connected, online, unstable, reconnecting, offline, revoked, retired |
| Device key status | active, retiring, revoked |
| Pairing status | active, claimed, awaiting_confirmation, confirmed, rejected, expired, burned, cancelled |
| Recorder credential status | pending_delivery, stored_on_edge, candidate, verified, auth_failed, superseded, lost, needs_reentry |
| CameraStatus + reasons | removed; suspended(service_paused, tenant_blocked, closing); disabled(user, schedule, recorder_disabled); unsupported(codec, b_frames, long_gop, encrypted, audio_present, bitrate); policy_blocked(edge_forwarding_not_allowed, target_policy, recorder_identity_mismatch, basic_auth_only); live; degraded(low_bitrate, flapping, packet_loss, uplink_congested, long_gop, edge_control_lost, bitrate_high); unknown(media_node_unreachable, stale_report); pending(edge_never_connected, recorder_unassigned, no_capacity); edge_offline(offline, reconnecting, revoked); connecting; auth_failed(bad_credentials, locked, needs_reentry); network_unreachable(no_route, timeout, refused, address_changed) LAN only; stream_unavailable(not_found, session_limited, video_loss, no_idr); offline(upload_failed, stalled, node_lost, no_media). Only live and degraded count as online and need fresh cloud bytes |
| StreamTestStatus | connected, streaming, authentication_failed, stream_unavailable, unsupported_recorder, network_unreachable (edge scope, labelled 'recorder to edge') |
| Recording status + reason | off, blocked(billing, plan, consent, quota), unsupported, scheduled_off, interrupted, unknown, degraded(no_segments, upload_backlog, gaps), recording; local = recorder_managed_not_reported; event_clips on, off |
| AI availability (global) | planned, unavailable, available |
| AI module version / model version status | draft, validated, released, deprecated, withdrawn / registered, approved, blocked, retired; hash_origin first_party, mirror, self_built |
| AI camera status + reason | not_enabled; blocked(not_in_plan, module_unavailable, edge_policy_denied, forwarding_off, service_profile, geometry_invalid, config_paused); scheduled_off; waiting_stream; waiting_capacity; starting; running; degraded(low_fps, capacity, geometry_review); error(no_worker, model_unavailable, runtime_error); unknown(stale_report) |
| Event status | open, acknowledged, resolved, false_positive; ongoing = ended_at IS NULL; source ai, system, manual |
| Event evidence_status | none, pending, partial, ready, failed |
| Snapshot status / purpose / variant | requested, uploading, ready, failed, deleting, deleted / event, manual, zone_reference / clean, overlay, thumb |
| Clip status / fail_reason | pending, extracting, ready, partial, failed, deleting, deleted / no_recording, buffer_expired, node_lost, audio_policy, upload_failed, codec_mismatch; source buffer, recording |
| Notification delivery status | queued, deferred, sending, retry_wait, accepted, delivered, read, failed, dead, expired, suppressed, not_configured |
| Provider config_status | ready, not_configured, disabled, not_implemented |
| Support ticket status / grant status | open, waiting_support, waiting_customer, resolved, closed / requested, approved, denied, withdrawn, revoked, expired; priority p1..p4 |
| Compat tested_status | supported, partial, unsupported, simulated_only, untested; validation_level none, L1, L2, L3; validation_env real_hardware, simulator, none; review draft, published |
| Edge release status / channel | draft, published, paused, withdrawn / pilot, beta, stable; kind binary, trust_bundle |
| status_transitions dimension | stream, ai, recording, edge, recorder |

The full acceptance matrix with all 157 rows is in [ACCEPTANCE_MATRIX.md](delivery/ACCEPTANCE_MATRIX.md).

## 2. Gap rows closed by this design (6)

Brief-B sections: 26. Full matrix: [GAP_MATRIX.md](delivery/GAP_MATRIX.md).

#### SCALE-B26.a: Every feature carries a stated validation level (L1-L4)

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P0 rule; P1 core tool; every phase (● core gate of this phase)
- **Capability status:** PLANNED(P1)
- **Gap:** PASS words and a cap list, but no L1-L4 per feature; simulator chains could report PASS-LOCAL.
- **Solution:** Level on every matrix row and result.json; max_status.py caps by level: simulated[] non-empty = PASS-SIMULATED, PASS-LOCAL only for all-real local chains; inference real|fake|none recorded; PROJECT_STATUS Level column.
- **Where (components, DB, API, UI):** tests/acceptance, scripts/py/status.py, max_status.py; no table; no API; PROJECT_STATUS.md
- **Acceptance tests:** T-SCL-55, GOV-02
- **External dependencies and risk:** None; status inflation is capped in code

#### SCALE-B26.L1: Level 1 simulated testing: mock DVR/NVR, channels, test video, mock network

- **Status in first plan:** COVERED
- **Phase:** P3-P8 core (● core gate of this phase)
- **Capability status:** SIMULATED-ONLY(P3)
- **Gap:** None; rtt250 profile and extra simulators added.
- **Solution:** Mock NVR RTSP facade, ISAPI, ONVIF, WSD, 401 and fault proxy (rtt250 profile) in core; Dahua, 453 and video-loss simulators in WP 3.7; licensed test clips; pytest and Playwright suites; simulators by a different author.
- **Where (components, DB, API, UI):** simulators package, tests/integration, e2e-ui, e2e-live; no table; no API; no UI
- **Acceptance tests:** T-SCL-02, T-SCL-05..09, T-SCL-17, AC-17
- **External dependencies and risk:** None; simulators share adapter assumptions (RK-01)

#### SCALE-B26.L2: L2 real recorder: credentials, discovery, RTSP, main/sub, restart, session limit

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P9 core (WP 9.0 smoke whenever hardware exists) (● core gate of this phase)
- **Capability status:** HARDWARE-DEPENDENT(P9)
- **Gap:** Only listed as later work; no run procedure, evidence format or restart and 453 scripts.
- **Solution:** tests/hardware runbook: operator run.json (make, model, firmware, low-privilege user); reruns AC-01, AC-05..08 with --hardware-run; reboot under 2 live streams; open sessions to 453; TP-DVR, TP-NVR write test runs; M1-REAL.
- **Where (components, DB, API, UI):** tests/hardware, edge connector, compat registry; catalog.recorder_test_runs; admin test-runs API; admin compatibility page
- **Acceptance tests:** T-SCL-01, T-SCL-05..08, T-EDGE-50, T-EDGE-51, M1-REAL
- **External dependencies and risk:** DVR, NVRs, low-privilege user; vendor variance, claims per firmware only (RK-01)

#### SCALE-B26.L3: Level 3 remote network: site edge, NAT, firewall, outbound only, remote playback

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P9 core (● core gate of this phase)
- **Capability status:** CLOUD-DEPENDENT(P9)
- **Gap:** Loopback only; no remote site, NAT, firewall or outage script.
- **Solution:** Pilot VM plus second ISP or LTE: TP-REMOTE with NAT, allow-only firewall, outbound-only edge, remote browser; netem loss 0/0.5/1 %, RTT 20/150/250 ms; ISP cuts 30/120/600 s; recovery gate 30 s, target 20 s.
- **Where (components, DB, API, UI):** whole media path, edge, VM; no table; no API; browser on a second network
- **Acceptance tests:** T-SCL-10, T-SCL-11, T-SCL-17, T-EDGE-52, T-MEDIA-19, NET-05
- **External dependencies and risk:** VM, DNS, TLS, second network; TCP goodput at 250 ms with loss (RK-54)

#### SCALE-B26.L4: L4 production scale: tenants, sites, edges, streams, viewers, AI, storage, isolation

- **Status in first plan:** MISSING
- **Phase:** P8 PC slices; P9 L4-A/B/C; P11b L4-D/E
- **Capability status:** CLOUD-DEPENDENT(P9); CLOUD-DEPENDENT(P11b)
- **Gap:** Load beyond 10 tenants was cut; no scale rig, stop criteria or isolation-under-load run.
- **Solution:** L4-A media node, L4-B AI throughput, L4-C database on rented hosts in P9; L4-D remote viewers and L4-E 72 h fleet (100 tenants, 1,000 streams) with isolation suite under load in P11b; MediaMTX generators; no local PASS.
- **Where (components, DB, API, UI):** tests/load, infrastructure; volume seed DBs; no API; no UI
- **Acceptance tests:** T-SCL-64, T-SCL-70..74, CAP-03..07
- **External dependencies and risk:** Rented hosts and fleet budget; generator saturates first (2 generators, CPU reported)

#### SCALE-B26.env: State which tests run on the current PC and which need external resources

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P1 core (● core gate of this phase)
- **Capability status:** PLANNED(P1)
- **Gap:** Only the 20 PoC items had a here/elsewhere split.
- **Solution:** runnable_here on every matrix row; pytest markers hardware, network, cloud, lab auto-skip with a reason; aiv test --list prints the split; summary fails on an empty skip reason; browser closed for G4, G6 and profiles C/D.
- **Where (components, DB, API, UI):** pytest markers, aiv.ps1, TESTING_STRATEGY; no table; no API; no UI
- **Acceptance tests:** T-SCL-55, GOV-02
- **External dependencies and risk:** None; silent skips (empty reason fails the run)

## 3. API operations (0)

No operation area is owned by this document; see [API_SPECIFICATION.md](API_SPECIFICATION.md).

## 4. Data model (0 tables)

No table is owned by this document; see [DATABASE_SCHEMA.md](DATABASE_SCHEMA.md).

## 5. Acceptance rows (26)

| Id | Title | Phase | Level | Here (stand-in) | Best status here | Pass criterion | Evidence artefact | Covers |
|---|---|---|---|---|---|---|---|---|
| GOV-01 | Spikes close unknowns or select a fallback | P0 core (P0-8 in G0-core, P0-7 recorded fact); F0-F16 P4 entry; F17 WP 7.5; F18/F19 P8 unless P0-6 fails both pumps; F20-F21 P8 | L1 | yes. Stand-in: mock NVR, fault proxy, loopback | PASS-SIMULATED (D-238 cap; corrected at the P0 close-out) | Every spike writes raw samples and a verdict pass or fallback(ADR). No P4 media code merges before F0-F16 verdicts (F7: 8 channels on one mock, <= 1 credentialed attempt). F18/F19 run before G4-core only if P0-6 shows both native forward and FFmpeg fail recovery, else in P8 with F20/F21 (8 and 16 streams); F17 (300 record adds, 0 publisher drops, MediaMTX kill with 300 paths restores record <= 15 s) is the first task of WP 7.5. P0-4 stores OV and ORT p50/p95 at 1, 2, 4 threads on synthetic frames; P0-6 adds the rtt250 case (L1) | docs/evidence/spikes/*.json, ADRs | P0-1..P0-8, F0-F21, delivery S1-S6, video-ai S0-S16; B8, B28 |
| GOV-02 | Documents, status words and capacity model are honest and reproducible | P0 core (8 core docs, T-SCL-55 8-file subset); G0-full rest; every phase | L1 | yes. No stand-in | PASS-LOCAL | 8 core documents (README, PROJECT_STATUS, CHANGELOG, MASTER_ARCHITECTURE, DEVELOPMENT_ROADMAP, DECISIONS_LOG, RISK register, WORKPACKAGES) in G0-core; the 30 brief B files plus README, DEPLOYMENT_GUIDE, TROUBLESHOOTING, GAP_MATRIX, REVIEW_LOG, external-needs and runbooks have a Status header by their phase; 3 old names are pointers; phase reports carry the 15 headings; each IMPLEMENTED line cites a passing test; max_status refuses raised, multi-region, HA, scale and compliance claims; model.py (f32 AI default) regenerates SCALABILITY_PLAN exactly; inputs tagged L/E/M, M needs evidence | repo test report, regenerated tables diff | T-SCL-55, T-SCL-56, T-SEC-41, GAP_MATRIX dead-name check; B20.11, B26, B27.a/i/j, B28, B29, B32 |
| GOV-03 | Contract, page registry, import and RAM guards | P1 core | L1 repo | yes. No stand-in | PASS-LOCAL | 0 missing or unknown operationIds, 0 nav/sitemap drift, 0 import-boundary violations, unique package names; every OpenAPI operation has permission, errors, limit, audit flag, x-core, x-reauth, x-profile, test id; every operationId and page.meta maps to exactly one WP owned path; gates.yaml equals generated phase lists, matrix and WP columns; GAP_MATRIX dead-name check passes; test_api_catalogue_drift compares request fields and enums with DDL; unmapped error code fails tsc; secret scan 0; heavy lock exits 75 after 480 s; guard warns <700 MB and refuses <200 MB or >90 % commit; suites <8 min or background | pytest tests/repo report, doctor output | T-FE-01, T-FE-03, T-FE-44, T-SCL-53, test_api_catalogue_drift, test_wp_owned_paths, test_gates_generated, aiv doctor (B28.e); B24, B25, B28 |
| GOV-04 | M1 footprint (P0-8, Profile M) | P0 core (G0-core) | L1 | yes. Stand-in: mock NVR, loopback node, AI at 3 fps | PASS-SIMULATED (D-238 cap; corrected at the P0 close-out) or fallback ADR | Profile M (PG, api, Caddy, 2 MediaMTX, agent, edge, mock, next start, AI at 3 fps, 1 msedge WHEP tile, pytest+Playwright) for 10 min: frame-age p95 <= 1.0 s and >= 300 MB available; guard samples every 2 s and marks the run PARTIAL when available < 200 MB for > 10 s; on failure M1-SIM runs as 3 stages on one persisted DB and one run id | docs/evidence/ram.json, P0-8 spike JSON | P0-8; D-012; B28 |
| M1-REAL | Brief section 28 milestone on real equipment | P9 core (G9-core) | L2 + L3 | no. Needs real recorder, PC on another network than the VM, remote browser | AWAITING-HARDWARE | Real recorder, edge PC on a different network than the cloud VM, remote browser: signup, pair, recorder, channel, live decode, zone, real inference, event, snapshot and in-app alert in one dated run | operator run.json, trace, result.json | T-SCL-01, T-SCL-11, T-SCL-21 (real); B28 milestone |
| M1-SIM | Signup to alert in one run (simulated recorder, loopback node) | G7-core (M1-SIM = G0-core..G7-core) | L1 acceptance | yes, owner closes other apps. Stand-in: mock NVR, loopback node, file mail sink | PASS-SIMULATED | One pytest+Playwright run, no seeded tenant data (allowed platform seed: published plan, published draft legal texts, imported evaluation rows, module release from WP 6.5b): signup, verify, site, pair, recorder, channel, live decode, polygon, real detection, event, snapshot, in-app alert; passes twice from an empty database; staged variant (3 stages, one DB, one run id) allowed per D-012 if P0-8 failed; never called the brief milestone | M1-SIM trace, video, result.json (inference real) | T-SCL-21; B28 (simulated) |
| AC-01 | One real supported DVR/NVR | P3 sim; WP 9.0 smoke when hardware exists; P9 | L2 (L1 sub-result) | no. L1 stand-in: mock NVR facade 127.0.0.77 with ISAPI, Dahua, ONVIF | PASS-SIMULATED sub-result; real AWAITING-HARDWARE | Dated run on named model and firmware: discovered or added, signed in, channels, main and sub profiles, reboot recovery <=90 s after RTSP is up, 453 limit recorded; registry row points to the run | AC01/result.json, operator run.json, redacted adapter log, recorder_test_runs row | T-SCL-01; B4, B7, B26.L2; PoC 1 |
| AC-02 | Two connected channels live in the browser | P4 core; P9 | L1, then L2 | yes. Stand-in: mock NVR channels, loopback node | PASS-SIMULATED; L2 AWAITING-HARDWARE | Two channel_keys live 10 min on separate paths, bytes grow on both, framesDecoded grows on both msedge tiles for 5 min without reload; live only after cloud bytes; enable-to-live p95 recorded (target 15 s); wrong-tenant session 404 | AC02 path counters, getStats JSON | T-SCL-02, T-MEDIA-01, T-FE-14; B8; PoC 2 |
| AC-03 | Always-on edge PC | P3 core; P9 | L1, L2 | partial. Stand-in: 2 h console run on this PC | PARTIAL; AWAITING-HARDWARE | Here: 2 h, 0 missed 35 s online windows; hung core killed at 30 s with its MediaMTX, backoff 1-60 s, 5 restarts in 10 min exit non-zero, 0 orphans. P9: auto-start after reboot, 72 h, stream uptime >=99 % excluding ISP cuts | AC03 heartbeat CSV, process timeline | T-SCL-03, T-EDGE-61; B6; PoC 3 |
| AC-04 | Pairing binds the correct tenant and site | P3 core | L1 security | yes. No stand-in | PASS-LOCAL | Device row has issuing tenant and site; expired (15 min), reused, 5-wrong burned, replayed proof, 3 wrong match codes, other-tenant confirm and unknown cell prefix rejected uniformly; missing prefix accepted; concurrent claim has 1 winner; UI shows rejected, expired and final command state; audit rows exist | AC04 audit rows, Playwright trace | T-SCL-04, T-EDGE-21, T-SEC-11, T-FE-11; B6, B19; PoC 4 |
| AC-05 | Discovery or manual setup | P3 core (manual and WS-Discovery); P9 | L1, L2 | partial. Stand-in: WSD responder in mock NVR | PASS-SIMULATED | WS-Discovery per interface: 2 probes 1 s apart, reply <=5 s, EPR dedupe, wrong XAddr replaced by sender IP, oversized XML rejected; responder off: unicast probe and manual IP reach enumerate | AC05 WSD trace | T-SCL-05, T-EDGE-03, T-EDGE-04; B5, B7; PoC 5 |
| AC-06 | Recorder authentication without lockout | P3 core; WP 9.0 smoke; P9 | L1, L2 | partial. Stand-in: mock auth, lockout, 401/403/Basic-only/3xx | PASS-SIMULATED | Right password verified; wrong password gives at most 1 credentialed attempt at the mock, auth_failed shown, recorder-wide circuit holds; Digest first, WSSE only after 400 NotAuthorized, never both; skewed clock works; Basic-only and redirects refused with 0 credentials; password in no log | AC06 breaker log, attempt count | T-SCL-06, T-EDGE-44, F-spike S7; B7; PoC 6 |
| AC-07 | Channel enumeration | P3 core; WP 9.0 smoke; P9 | L1, L2 | partial. Stand-in: mock hybrid DVR | PASS-SIMULATED | All channels listed with codec, size, fps; 16 analog + 4 IP map to keys 1-16 and 17-20 with input_kind; Dahua 0/1 base; re-enumeration keeps camera ids | AC07 enumerated JSON | T-SCL-07, T-EDGE-45; B4, B7; PoC 7 |
| AC-08 | RTSP acquisition and edge M1-SIM path | P3 core; WP 9.0 smoke; P9 | L1, L2 | partial. Stand-in: mock NVR RTSP | PASS-SIMULATED | DESCRIBE ok = connected; >=1 IDR and >=2 s RTP = streaming; all six StreamTestStatus values reproduced and labelled 'recorder to edge'; Setup path pair, find, sign in, enumerate, select profile, test, register completes | AC08 DESCRIBE capture, byte deltas | T-SCL-08, T-EDGE-60; B6, B7; PoC 8 |
| AC-09 | Secure forwarding | P4 core | L1 media | yes. Stand-in: dev CA | PASS-SIMULATED (simulated: dev CA, mock NVR) | TLS on the ingest socket by native forward with dev-CA destFingerprint from signed desired state, 0 UDP sockets, wrong certificate or fingerprint refused, forged, expired, other-path and stale-epoch tickets refused, plain RTSP publisher kicked <=5 s | AC09 socket proof, hook log | T-SCL-09, T-MEDIA-04, test_plain_rtsp_publish_kicked; B8; PoC 9 |
| AC-10 | Cloud ingest | P4 core; P9 | L1, L3 | partial. Stand-in: loopback MediaMTX node | PARTIAL (loopback); AWAITING-CLOUD | Path ready, source rtspsSession, byte counters grow on two channels; P9 repeats on a public VM through NAT on 443 only | AC10 path JSON, counters | T-SCL-10; B8, B26.L3; PoC 10 |
| AC-11 | Playback from another network | P9 (WP 9.0 smoke once a VM exists) | L3 | no. Loopback playback is a sub-result only | AWAITING-NETWORK (loopback sub-result PASS-LOCAL) | Browser on a second ISP: join p95 <=6 s, framesDecoded grows 5 min over UDP, ICE-TCP and HLS in turn; transport recorded | AC11 getStats JSON, network note | T-SCL-11, T-MEDIA-07; B8, B26.L3; PoC 11 |
| AC-12 | One AI module with real inference | P6 core | L1 acceptance | yes. Stand-in: licensed clip as recorder source; inference is real | PASS-SIMULATED (simulated: clip source, mock NVR; inference real) | Clip through mock NVR, edge, cloud, worker gives labelled events within 1 s; model sha equals manifest, inference counter rises, backend stored; empty scene 0 events; zeroed weights refused; no fake-detector import in runtime; recorder session count stays 1 per channel and no cloud PID dials 127.0.0.77 | AC12 detections, provenance, counters | T-SCL-12, T-AI-25, T-AI-26, T-MEDIA-03; B8, B13; PoC 12 |
| AC-13 | Event generation with every required field | P6 core | L1 ai | yes. Stand-in: clip source | PASS-SIMULATED | One open and one close event; tenant, site, camera, recorder, module version, rule, type, severity, time, confidence, track ref, snapshot ref, status non-null; clip ref nullable until P7; duplicate POST gives one row | AC13 event row dump | T-SCL-13, T-EVT-17; B14; PoC 13 |
| AC-14 | Snapshot | P6 core | L1 | yes. Stand-in: clip source, fs store | PASS-SIMULATED | clean, overlay and 320 px thumb decode and match sha256; overlay shows time and camera; shown only by signed access; manual snapshot without worker = failed(no_frame_source) at 30 s; event snapshot ready <=60 s | AC14 hashes, image | T-SCL-14, T-MEDIA-43; B16; PoC 14 |
| AC-15 | Event clip and its failure states | P7 completion | L1 media | yes. Stand-in: mock NVR | PASS-SIMULATED | Clip contains the trigger, duration within 1 s of the window, else partial with gaps; linked to tenant, site, camera, event; sha256 equal; ready <=post+20 s; buffer expired, no recording, audio, node down give the exact fail_reason and the event keeps its snapshot | AC15 probe JSON, clip row | T-SCL-15, T-MEDIA-24, T-MEDIA-25; B9.B, B16; PoC 15 |
| AC-16 | Dashboard notification | P7 core | L1 acceptance | yes. Stand-in: clip source | PASS-SIMULATED | Inbox row and toast <=5 s after event commit, in-scope users only, from a real detection; read state persists; 20 events in 5 s give at most 1 toast plus counter and 1 live-region message; cross-tenant deep link prompts switch | AC16 screenshot, timing | T-SCL-16, T-EVT-30, T-FE-24; B15; PoC 16 |
| AC-17 | Interruption and recovery | P4 core; P9 | L1, L3 | partial. Stand-in: fault proxy | PASS-SIMULATED | Blackhole 5/30/120/600 s, RST, half-open, MediaMTX and agent restart: offline shown <=65 s, live <=30 s after restore with no manual action (target 20 s), p99 over 50 cuts with D-230 caps; handle count stable after 20 cycles; rtt250 case (125 ms one-way + 20 ms jitter, 1 and 4 sub-streams, uplink 2x bitrate, 10 min) records teardowns/min, reconnect time and pairing/command latency (L1, no capacity claim) and records and asserts that the realised one-way delay p50 is within 125 +- 10 ms in each direction, on the pump chosen at WP 4.0 (owner decision C-2, after P0-6); P9 repeats with real ISP cuts | AC17 timeline JSON | T-SCL-17, T-MEDIA-05, F5, P0-6; B8; PoC 17 |
| AC-18 | Tenant isolation roll-up | P1+ core, every gate | L1; L4 | yes. L4 rerun needs cloud | PASS-LOCAL; L4 AWAITING-CLOUD | 0 unmapped API routes, SSE topics, media surfaces, evidence URLs, edge messages; each denies the other tenant; ticket replay, other IP, third session and expired ticket denied; any red blocks commits; green again during CAP-07 load | AC18 suite report | T-SCL-18, T-SCL-47; B1, B19, B26.L4; PoC 18 |
| AC-19 | Credential and device revocation | P4 core (notice P3 core) | L1 security | yes. No stand-in | PASS-SIMULATED | WS 4403, publisher and readers (viewer, support, ai) kicked <=5 s with media_ack confirmed, token endpoint 401, no republish for 10 min also if the agent restarts mid-revoke; partition during revoke reports media_ack pending and 'not confirmed by media node' after 60 s; signed RevocationNotice (revocation key certified by an offline update key) wipes the DEK; bare 401/4403 or wrong-jkt notice stops streams and keeps secrets | AC19 time-to-kick | T-SCL-19, T-SEC-15, T-EDGE-24; B6, B19; PoC 19 |
| AC-20 | Clear offline and AI status truth | P4 core; AI part P6 | L1 | yes. Stand-in: fault proxy, process kill | PASS-SIMULATED | Silent loss <=65 s, process kill <=30 s, effective_at within 15 s of last byte; all 15 CameraStatus values map to one online group; live never without fresh cloud bytes; AI worker kill gives unknown <=60 s and never running without a frame <15 s old | AC20 status timeline | T-SCL-20, T-EVT-02, T-EVT-03, T-EVT-05; B10, B22; PoC 20 |

## Decisions referenced in this document

Full text from the decision log, which is authoritative.

- **D-001 Precedence** (P0): Order: owner brief B, lead rulings L1-L17, this log, area annexes, critic section 6, earlier designs, research, original plan. Where an annex, table, endpoint list or test text differs from this log, this log wins; use the alias list. *Why:* One source of truth for the merge. *Replaces:* All area decision lists as separate authorities.
- **D-003 Status words** (P0): Nothing is implemented. Capability status and test result are two vocabularies (see vocab). A test result never raises a capability above its validation-level cap; max_status.py enforces it. IMPLEMENTED lines must cite a passing test id. *Why:* No unsupported claims (L17). *Replaces:* Closes secops-C11; from scale-D13.
- **D-004 Gates** (P0): Every phase has Gn-core and Gn-full. Core/full membership of operations, pages, migrations, test rows and WPs comes only from contracts/api_catalogue.yaml (x-core) and docs/delivery/gates.yaml; phase lists, matrix and WP columns are generated, and a repo test fails on mismatch. M1-SIM = G0-core..G7-core + row M1-SIM. G8-core is a safety regression before close-out. The brief section 28 milestone is claimed only by M1-REAL (G9-core). No completion package starts while a core package is ready. Isolation, revocation, TLS, secret handling, step-up re-auth and truthful status are always core. *Why:* Live video first without dropping phases (L5). *Replaces:* Closes scale-C5; from scale-D8; replaces single gate per phase and 'M1 = all core gates'.
- **D-007 Scale phases** (P9, P11b): L4-A/B/C single-node benchmarks run in P9 on rented hosts; L4-D/E fleet tests run in P11b. They stay CLOUD-DEPENDENT and no local script may write their PASS status. *Why:* P10 pricing needs measured unit cost; no payment in this run. *Replaces:* Closes scale-C3, scale-C12; from scale-D11.
- **D-012 Local RAM guard** (P0): One heavy job at a time. Guard warns below 700 MB free, refuses below 200 MB or above 90 % commit. Lock wait max 480 s then exit 75. Suites under 8 min or run in background. Owner closes the browser for G4, G6 and Profiles C/D. P0-8 measures Profile M (M1 union: PG, api, Caddy, 2 MediaMTX, agent, edge, mock, next start, AI at 3 fps, msedge 1 WHEP tile, pytest+Playwright) for 10 min. Pass = frame-age p95 <= 1.0 s and >= 300 MB available. The guard samples every 2 s during heavy runs; available < 200 MB for > 10 s marks the run PARTIAL. If P0-8 fails, M1-SIM runs as 3 stages on one persisted DB and one run id: (a) signup to live with browser, (b) AI chain with browser closed, (c) alert list with browser. *Why:* PC has 7.8 GB RAM (critic B4). *Replaces:* Delivery RAM floor.
- **D-230 Reconnect backoff by cause** (P4): Destination transport failure: full jitter, base 1 s, cap 8 s, plus an immediate staggered 0-3 s retry on NotifyIpInterfaceChange, WS welcome or a successful 2 s TCP probe to ingest:443. Admission denial (401, ticket_denied): cap 60 s. WS: cap 10 s for the first 10 min of loss, then 60 s; 1012/4429 use the server delay. *Why:* A single 60 s cap cannot meet the 30 s recovery gate. *Replaces:* Closes review MED-10; single 1-60 s backoff.
- **D-238 Test status cap** (P0): max_status.py: simulated[] non-empty caps the result at PASS-SIMULATED; no per-row exception. PASS-LOCAL only when every component in the chain is real local software. result.json carries inference: real|fake|none separately from status. *Why:* Simulator chains must not report PASS-LOCAL. *Replaces:* Closes CF-15; per-row PASS-LOCAL exceptions (AC-12..16).
