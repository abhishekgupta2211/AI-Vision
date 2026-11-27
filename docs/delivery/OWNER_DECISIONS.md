# Owner decisions and dependency lists

> **Status: DESIGN.** Generated on 2026-11-26 from the reviewed blueprint v2. Nothing described here is implemented or tested yet; every capability is PLANNED, SIMULATED-ONLY, HARDWARE-DEPENDENT, PROVIDER-DEPENDENT, CLOUD-DEPENDENT, DEFERRED or UNAVAILABLE until its named test passes.
> Phase(s): P0, updated per gate. Where this document and [DECISIONS_LOG.md](../DECISIONS_LOG.md) differ, the decision log wins (D-001).
> Proposed defaults apply only where stated and only until the owner decides otherwise.

## 0. Phase 0 close-out decisions (2026-11-27; C-1 to C-3 accepted, G0-core closed; C-4 to C-8 open)

| # | Decision | Recommendation | Why it matters | Needed by | Outcome |
|---|---|---|---|---|---|
| C-1 | Accept the Proposed P0-3a fallback in ADR 0004 (neither pump meets every rule on Windows; loopback G4-core keeps D-111's native forward, production media TLS stays P8 / F18) | Accept | Without it, P0-3a counts as FAIL without a fallback and GOV-01 stays PARTIAL | G0-core | **Accepted by the owner, 2026-11-27** ("Haan, accept"; recommendation taken; docs/delivery/APPROVALS.md A-4) |
| C-2 | P0-6 rtt250 condition: accept re-measuring the exact rtt250 case in WP 4.5 (AC-17 rtt250) after the shaper's jitter model is fixed, or waive it for G0-core | Accept the WP 4.5 re-measure | The realised link was harsher (one-way p50 137-138 ms vs 125 +- 10 ms); stability held | G0-core | **Accepted by the owner, 2026-11-27** ("Haan, accept"; recommendation taken; docs/delivery/APPROVALS.md A-4) |
| C-3 | GOV-04 at PASS-SIMULATED: accept that the capped status satisfies this G0-core row, with the four recorded deviations (lighter mock variant, AI sampling method changed after the spec-literal variant failed in smoke, Chrome open, FFmpeg pump) | Accept, or ask for one rerun with the spec mock and the browser closed (about 20 min heavy) | max_status caps any run with a mock recorder at PASS-SIMULATED, so the matrix's old 'PASS-LOCAL' target cannot be reached here | G0-core | **Accepted by the owner, 2026-11-27** ("Haan, accept"; recommendation taken; docs/delivery/APPROVALS.md A-4) |
| C-4 | Native forward UDP binds on this PC for WP 4.0: accept them, or use the FFmpeg pump (loopback only, `-tls_verify 0`) as the loopback default | Accept the native forward and remove the two accidental firewall rules (admin) | The native forward recovers 16x faster and is the only pump that pins | Before WP 4.0 | Open |
| C-5 | Remove the two inbound Block firewall rules for `mediamtx.exe` (administrator), or accept them explicitly | Remove | Lasting system change made by Windows during P0-3a; the Phase 0 rule said no firewall rules | Any time; before WP 4.0 | Open |
| C-6 | Delete `%LOCALAPPDATA%\pnpm-state\pnpm-state.json` (written by pnpm 11 during the npm bootstrap) and the agent helper files in `%LOCALAPPDATA%\Temp` | Delete | Files outside `D:\AI Vision`; deleting needs owner approval | Any time | Open |
| C-7 | Core scope time box: G0-core..G7-core is about 812 agent-hours and 1,327 heavy-lock minutes [E] (docs/delivery/WORKPACKAGES.md, per-gate sums), of which P0 used 72 h and 127 min | Owner compares with available time; cuts follow the stated order | Open item 'Core scope time box' | Before P1 | Open |
| C-8 | Extra downloads (Table B: 4 CC BY 4.0 clips, yolox_nano, yolox_s; later age, promtool, HAProxy, hadolint, Inno Setup) | Not now: line_crossing stays PLANNED; ask again before WP 6.5b and WP 8.6 | This is the P0 'extra-download request'; answering 'not now' closes it for P0 | WP 6.5b / WP 8.6 | Open |

## 1. Decisions requiring owner approval

| Item | Why it matters | Decide by |
|---|---|---|
| Effect of jurisdiction status 'review' after signup (proposed default: flag only, visible in compliance summary; no manual approval gate) | Determines whether review countries can self-sign up and enable forwarding; no counsel input yet | Before P2 OpenAPI freeze (WP 2.1 contract) |
| Object storage provider must support conditional PUT (If-None-Match:*) and x-amz-checksum-sha256, plus version deletion for replicas | D-155 and D-222 make these a hard prerequisite; failure blocks that provider | Start of P9 before buckets are created |
| Cloud provider, region, accounts, domain/DNS, VM with public IPv4, second network | Needed for L3, M1-REAL, P11a | Start of P9 |
| Real recorders (DVR with coax, NVR with PoE, Hikvision-family, Dahua-family, generic ONVIF) and always-on Windows admin PC | M1-REAL, L2 rows, compatibility claims | Start of P9 (WP 9.0 smoke as soon as available after G4-core) |
| Extra downloads: 4 CC BY 4.0 clips (about 31 MB), yolox_nano/yolox_s, age, promtool, HAProxy, hadolint, Inno Setup; first-party yolox_tiny hash equality | AIM-09b, line_crossing availability, P8 tooling; until approved the related rows stay AWAITING-OWNER | Clips before WP 6.5b ends; tools before WP 8.6 |
| Ground-truth labeller (default: agent B, no inference access; label hash committed before inference; owner spot-check) | T-AI-38 requires labels before model output; owner may prefer to label personally | Start of WP 6.5b |
| Core scope time box: summed WP sizes for G0-core..G7-core vs owner's available time | CF-17: 86 tables, about 130 core operations and about 40 core packages may exceed the box; cuts follow the stated order, never from the safety list | Before P1 starts (after WP size columns are filled in WP 0.2) |
| Plans, limits, trial days, currencies, prices, refund and dunning policy; seller legal entity, invoice series, tax adviser | Production signup returns 503 until a plan is published; prices need L4-A/B unit costs | Plan shapes before P5-full; prices after L4-A/B in P9 |
| Viewer default evidence.read (D-029 stays 'no' unless reopened) | Changes role seed and event detail UI | Before P2 role seed freeze |
| Owner accepts that G8-full closes with AWAITING-CI/HARDWARE/CLOUD for rows that cannot run on this PC (Docker, CI, Windows service, DPAPI virtual account, real proxies) | Otherwise G8-full cannot close in this run | G8 owner review |
| Code-signing certificate (OV, cloud HSM), custody of 2 offline Ed25519 update keys (also roots for the revocation-key certificate per D-225), 2 backup-key custodians | P8 uses test keys only; production edge updates, revocation notices and backups need real custody | Before P9 pilot distribution |
| Default edge update policy (notify proposed), pilot tenant list, support policy (who, which countries, maximum minutes), escalation defaults | Seeds for P8 features | Before WP 8.1/8.3 |
| 500-camera cap per cameras-mode membership (D-023) and managed PostgreSQL minor/BYPASSRLS availability | Large-customer fit and managed DB choice | Before P11a |

Also pending owner approval: Table B downloads (4 CC BY evaluation clips, yolox_nano/yolox_s, age, promtool, HAProxy, hadolint, Inno Setup) and the Phase 0 Table A download list.

## 2. Decisions requiring legal or security review

### Legal (counsel)

| Item | Why | Decide by |
|---|---|---|
| Effect of jurisdiction status 'review' after signup (proposed default: flag only, visible in compliance summary; no manual approval gate) | Determines whether review countries can self-sign up and enable forwarding; no counsel input yet | Before P2 OpenAPI freeze (WP 2.1 contract) |
| Counsel: audit ip/ua kept inside the hash chain for 400 d after erasure; consent rows deleted at purge with acceptance only in audit; whether a legal_order suspension should restrict company-admin export | D-088 and D-222 erasure behaviour and D-227 export rule depend on log-law minimums (DPDP, CERT-In, GDPR) | Before G8-full (WP 8.2 merge) |
| Plans, limits, trial days, currencies, prices, refund and dunning policy; seller legal entity, invoice series, tax adviser | Production signup returns 503 until a plan is published; prices need L4-A/B unit costs | Plan shapes before P5-full; prices after L4-A/B in P9 |
| All legal texts (ToS, DPA, privacy, consent, signage, cross-border notice), retention caps, EU AI Act, BIPA, US state laws, UAE, Uganda; model weight and dataset lineage; codec patents | Drafts allow tests only; production enablement of evidence, AI and cross-border processing stays blocked | Before P11a production enablement |

### Security

| Item | Why | Decide by |
|---|---|---|
| Default pump and production media TLS mode (native forward with fingerprint vs MediaRelay) | Spike-decided per D-015/D-111. P0-3a and P0-6 ran 2026-11-27; the ADR 0004 fallback and the ADR 0005 rtt250 fallback were accepted (C-1, C-2); the loopback default stays D-111's native forward subject to C-4 (before WP 4.0); F-spikes not run yet | Loopback default at G4-core entry (WP 4.0); production mode at P8 (F18 with 8/16 streams) |
| Whether the loopback SourceGate becomes mandatory | Depends on F7 meeting non-running-path delete p99 <= 3 s with 8 channels on the minimum host | P4 entry gate (WP 4.0) |
| Code-signing certificate (OV, cloud HSM), custody of 2 offline Ed25519 update keys (also roots for the revocation-key certificate per D-225), 2 backup-key custodians | P8 uses test keys only; production edge updates, revocation notices and backups need real custody | Before P9 pilot distribution |
| Default edge update policy (notify proposed), pilot tenant list, support policy (who, which countries, maximum minutes), escalation defaults | Seeds for P8 features | Before WP 8.1/8.3 |

Independent penetration test and production security review are part of P11a; no certification or compliance claim is made before them.

## 3. Hardware-dependent items

### Gap rows (30)

| Gap row | Requirement | Phase | Status |
|---|---|---|---|
| SAAS-B2.6-11+B2.12-13 | Journey steps 6-13: site, edge, recorder, channels, AI, live, alerts, evidence, usage | P2 core (state API); P3 core (wizard); P5-P7 (later steps) | SIMULATED-ONLY(P3); HARDWARE-DEPENDENT(P9) |
| EDGE-B4-1 | DVR: analog coax cameras read through the network channel streams the DVR exposes | P3 completion (WP 3.7 sim); P5 completion (UI); P9 (hardware) | SIMULATED-ONLY(P3); HARDWARE-DEPENDENT(P9) |
| EDGE-B4-2 | NVR: Ethernet/PoE cameras, possibly isolated PoE network; test each recorder model | P5 completion (registry); P9 (validation) | HARDWARE-DEPENDENT(P9) |
| EDGE-B5-2 | Ethernet and Wi-Fi handling on the edge PC | P8 completion | PLANNED(P8); HARDWARE-DEPENDENT(P9) |
| EDGE-B5-3 | Subnets, VLANs, network isolation and dual-NIC edge placements | P3 completion (policy); P8 completion (checks); P9 (site) | PLANNED(P8); HARDWARE-DEPENDENT(P9) |
| EDGE-B5-7+B5-8 | DHCP: edge PC lease change and recorder address change | P5 completion (recorder); P8 completion (edge PC) | SIMULATED-ONLY(P5); HARDWARE-DEPENDENT(P9) |
| EDGE-B5-11 | TLS-inspection handling | P8 completion; P9 (issuance gate, L3) | SIMULATED-ONLY(P8); HARDWARE-DEPENDENT(P9) |
| EDGE-B5-12 | Multicast discovery behaviour and fallbacks | P3 core (WSD in G3-core) | SIMULATED-ONLY(P3); HARDWARE-DEPENDENT(P9) |
| EDGE-B6-1+B6-8 | Setup App and Background Service as separate components; IPC, privileges, secure config | P3 core (console UI, profile); P8 core and completion (launcher, ACL, services) | PLANNED(P3); HARDWARE-DEPENDENT(P9) |
| EDGE-B6-2+B6-3 | Setup App: pair, discover, add, test, enumerate, select; diagnostics and service status | P3 core (flows); P3 completion (console service page); P8 completion (service) | SIMULATED-ONLY(P3); HARDWARE-DEPENDENT(P9) |
| EDGE-B6-5 | Windows service: install, auto-start, continuous run, safe restart, automatic recovery | P3 completion (console host); P8 completion; P9 (service proof) | SIMULATED-ONLY(P8); HARDWARE-DEPENDENT(P9) |
| EDGE-B6-6 | Service: device auth, recorder connect, RTSP read, forward, heartbeat, commands, reconnect | P3 core; P4 core | SIMULATED-ONLY(P3); HARDWARE-DEPENDENT(P9) |
| EDGE-B6-9+B6-10 | Encrypted recorder credentials and credential rotation | P3 core (store); P5 completion (sealed entry, rotation) | PLANNED(P3); HARDWARE-DEPENDENT(P9) |
| EDGE-B6-16 | Multiple recorders and channels per edge with limits | P3-P4 completion; P9 (scale) | PLANNED(P4); HARDWARE-DEPENDENT(P9) |
| EDGE-B6-20 | Customer-controlled uninstall | P8 completion; P9 (install proof) | PLANNED(P8); HARDWARE-DEPENDENT(P9) |
| EDGE-B6-22 | Linux edge support as a planned capability | P8 completion (unit tests); P9 (install) | PLANNED(P8); HARDWARE-DEPENDENT(P9) |
| EDGE-B7-1+B7-4 | ONVIF discovery, manual IP, ONVIF auth, profiles, RTSP acquisition, stream test, main/sub | P3 core; P9 (L2) | SIMULATED-ONLY(P3); HARDWARE-DEPENDENT(P9) |
| EDGE-B7-2 | Extensible vendor adapters: generic ONVIF/RTSP, Hikvision, Dahua | P3 core (onvif, generic, hikvision); P3 completion (dahua); P9 (L2) | SIMULATED-ONLY(P3); HARDWARE-DEPENDENT(P9) |
| EDGE-B7-5+B7-6 | Compatibility registry with evidence, validation status and unsupported-model diagnostics | P5 completion; P9 (L2 evidence) | PLANNED(P5); HARDWARE-DEPENDENT(P9) |
| MEDIA-B8-12 | Codec compatibility: H.264, H.265, B-frames, GOP, encrypted streams, audio | P4 core; P9 (H.265, real recorders) | PLANNED(P4); HARDWARE-DEPENDENT(P9) |
| MEDIA-B9A-01 | Customer recorder keeps local recording; never claim control of its schedule | P3 core (read-only test); P5 completion (labels); P9 (reported facts) | PLANNED(P3); HARDWARE-DEPENDENT(P9) |
| MEDIA-B9A-02 | Historical playback from the recorder is separate and validated per model | P5 completion (labels); P9 (validate); P10 completion (build) | UNAVAILABLE; HARDWARE-DEPENDENT(P9); DEFERRED(P10) |
| OPS-B10-4 | Resolution, codec, FPS, bitrate and main/sub-stream per camera | P4 core (probe); P5 completion (display) | PLANNED(P5); HARDWARE-DEPENDENT(P9) |
| AI-B11.8 | Supported camera profiles per module | P6 completion | PLANNED(P6); HARDWARE-DEPENDENT(P9) |
| AI-B11.M1+B11.M6 | Initial tested modules: Person Detection and Restricted Zone Intrusion | P6 core | SIMULATED-ONLY(P6); HARDWARE-DEPENDENT(P9) |
| AI-B13.1+B13.13 | AI pipeline from ingest to notification, with real inference in final acceptance | P6 core | SIMULATED-ONLY(P6); HARDWARE-DEPENDENT(P9) |
| AI-B13.11+B13.F | Accuracy evaluation on labelled clips and on real cameras | P6 core (WP 6.5b); P9 (field) | SIMULATED-ONLY(P6); HARDWARE-DEPENDENT(P9) |
| SAAS-B17.10 | Billing failure never terminates customer local CCTV recording | P3 core; L2 proof P9 | PLANNED(P3); HARDWARE-DEPENDENT(P9) |
| SCALE-B26.L2 | L2 real recorder: credentials, discovery, RTSP, main/sub, restart, session limit | P9 core (WP 9.0 smoke whenever hardware exists) | HARDWARE-DEPENDENT(P9) |
| ORC-B28.f | Milestone chain signup to alert proven: M1-SIM locally, M1-REAL with hardware | G7-core (M1-SIM); G9-core (M1-REAL) | SIMULATED-ONLY(P7); HARDWARE-DEPENDENT(P9) |

### Acceptance rows awaiting this (15)

| Row | Title | Phase | Best status here |
|---|---|---|---|
| AC-01 | One real supported DVR/NVR | P3 sim; WP 9.0 smoke when hardware exists; P9 | PASS-SIMULATED sub-result; real AWAITING-HARDWARE |
| AC-02 | Two connected channels live in the browser | P4 core; P9 | PASS-SIMULATED; L2 AWAITING-HARDWARE |
| AC-03 | Always-on edge PC | P3 core; P9 | PARTIAL; AWAITING-HARDWARE |
| AIM-02 | Model integrity, parity, device selection | P6 core | PASS-LOCAL; GPU AWAITING-HARDWARE |
| AIM-13 | Field evaluation on real recorders | P9 | AWAITING-HARDWARE |
| BIL-06 | Metering accuracy, exactly-once and cost attribution | P5; AI P6; cost P8 | PASS-LOCAL (GPU AWAITING-HARDWARE) |
| EDG-08 | Many recorders, session budget, 453 | P4 core; scale P9 | PASS-SIMULATED; larger run AWAITING-HARDWARE |
| EDG-09 | Setup launcher, uninstall, logging | P3 logs core; P8 | PARTIAL; AWAITING-HARDWARE |
| EDG-10 | Windows service, DPAPI, signed installer, Linux | P8 unit; P9 | AWAITING-HARDWARE (Linux unit PARTIAL) |
| FEX-04 | Responsive, visual regression, performance budgets | P4 budgets; P5 | PASS-LOCAL (devices AWAITING-HARDWARE) |
| M1-REAL | Brief section 28 milestone on real equipment | P9 core (G9-core) | AWAITING-HARDWARE |
| MED-05 | Codec gate, bitrate guard and no audio | P4 core; P9 | PASS-SIMULATED; vendor AWAITING-HARDWARE |
| RCD-06 | Range export, clip rebuild and 24 h soak | P10; soak P10-P11b | NOT-STARTED (P10); soak AWAITING-HARDWARE |
| REC-02 | Read-only recorder access and honest local-recording text | P3 core; P5; P9 | PASS-SIMULATED; L2 AWAITING-HARDWARE |
| REC-04 | TP-DVR (coax) and TP-NVR (PoE) and vendor codec runs | P9 | AWAITING-HARDWARE |

## 4. Cloud-dependent items

### Gap rows (27)

| Gap row | Requirement | Phase | Status |
|---|---|---|---|
| SAAS-B1.4 | 10 customers now, architecture scalable to 100 and 1,000+ companies | P5 completion; P8 completion (1000-tenant volume); P11b (L4-D/E) | PLANNED(P5); CLOUD-DEPENDENT(P11b) |
| EDGE-B5-1+B5-4 | Private LAN addressing, NAT, outbound-only edge; no port forwarding; cloud never dials NVR | P3 core; P9 (NAT at L3) | PLANNED(P3); CLOUD-DEPENDENT(P9) |
| EDGE-B5-15 | Customer in USA, cloud in another region: long-haul RTT, loss and uplink suitability | P0 core (rtt250); P5 completion (uplink check); P9 (envelope) | PLANNED(P5); CLOUD-DEPENDENT(P9) |
| EDGE-B6-15 | Upload bandwidth test and network diagnostics | P5 completion (ingest check); P8 completion (bandwidth test) | PLANNED(P8); CLOUD-DEPENDENT(P9) |
| MEDIA-B8-05+B8-06 | Browser playback: WebRTC/WHEP, HLS/LL-HLS fallback and playback token renewal | P4 core (WHEP, renewal); P4 completion (HLS); P9 (remote NAT) | PLANNED(P4); CLOUD-DEPENDENT(P9) |
| MEDIA-B8-07 | Multiple concurrent viewers | P4 core (caps); P4 completion (fan-out); P9 (L4-A) | PLANNED(P4); CLOUD-DEPENDENT(P9) |
| MEDIA-B8-11 | TCP and firewall compatibility; no single protocol for every network | P4 completion (N1); P8 completion (N2 spike); P9 (N3); P11b (SRT) | SIMULATED-ONLY(P8); CLOUD-DEPENDENT(P9); DEFERRED(P11b) |
| MEDIA-B8-14 | Latency and packet-loss validation | P4 core (L1); P9 (L3) | PLANNED(P4); CLOUD-DEPENDENT(P9) |
| MEDIA-B8-15 | Media node model: placement, capacity, drain and failover | P4 completion (placement); P8 completion (drain); P11b (multi-node) | PLANNED(P4); CLOUD-DEPENDENT(P11b) |
| AI-B11.7 | Performance benchmarks per module | P6 core (WP 6.5b); P9 (L4-B GPU) | PLANNED(P6); CLOUD-DEPENDENT(P9) |
| AI-B13.4 | Worker concurrency and horizontal scaling | P6 core; P11b (worker-level lease) | PLANNED(P6); CLOUD-DEPENDENT(P11b) |
| AI-B13.6 | GPU/CPU selection and batching | P6 completion; P9 (L4-B); P10 (variants) | PLANNED(P6); CLOUD-DEPENDENT(P9) |
| SAAS-B18.2 | Stream bitrate, AI processing time and GPU usage | P5 bitrate; P6 AI meters; GPU P10 | PLANNED(P6); CLOUD-DEPENDENT(P10) |
| SEC-B20-01 | Development, staging and production environments | P1 dev; P8 deploy files; P11a staging and production | PLANNED(P1); CLOUD-DEPENDENT(P11a) |
| SEC-B20-02 | Cloud provider evaluation and region selection | P9 | CLOUD-DEPENDENT(P9) |
| SEC-B20-03 | DNS, TLS certificates and reverse proxy with ingest on 443 | P8 files; P9 run | CLOUD-DEPENDENT(P9) |
| SEC-B20-05 | API, media gateway, AI worker, PostgreSQL and object storage deployment | P9 single VM; P11a production; P11b pools | CLOUD-DEPENDENT(P9) |
| SEC-B20-06 | Load balancing and horizontal scaling of API, media, AI, jobs, notifications | P4 placement; P8 drain; P11b fleet | CLOUD-DEPENDENT(P11b) |
| SEC-B20-09 | CI/CD with environments, approvals, migrations and rollback | P1 lint core; P8 files; P11a run with approvals | CLOUD-DEPENDENT(P11a) |
| SEC-B20-10 | Backup, backup encryption and verification, PITR, DR with RPO/RTO proposals | P8 dump and restore test; P9 PITR; P11a production; P11b HA | PLANNED(P8); CLOUD-DEPENDENT(P9) |
| SEC-B21-02 | Data residency binding of media, AI, evidence and backups | P2 core FKs; P4 core claim filter; P6 AI; P11b cells | PLANNED(P4); CLOUD-DEPENDENT(P11b) |
| SEC-B22-03 | Structured logs, metrics, tracing, SLIs and alerts (incl. 20 monitoring) | P1 core logs; P8 rules; P11a stack | PLANNED(P1); CLOUD-DEPENDENT(P11a) |
| SCALE-B26.L3 | Level 3 remote network: site edge, NAT, firewall, outbound only, remote playback | P9 core | CLOUD-DEPENDENT(P9) |
| SCALE-B26.L4 | L4 production scale: tenants, sites, edges, streams, viewers, AI, storage, isolation | P8 PC slices; P9 L4-A/B/C; P11b L4-D/E | CLOUD-DEPENDENT(P9); CLOUD-DEPENDENT(P11b) |
| SCALE-B27.d | Media gateway capacity | P4 model and budgets; P9 L4-A measure | CLOUD-DEPENDENT(P9) |
| SCALE-B27.e | AI worker throughput and GPU requirements | P0 bench; P6 PC; P9 L4-B; P10 NVDEC | CLOUD-DEPENDENT(P9) |
| SCALE-B27.h | Concurrent viewers and WebSocket and SSE connections | P4 limits; P8 storm test; P11b L4-D | PLANNED(P8); CLOUD-DEPENDENT(P11b) |

### Acceptance rows awaiting this (20)

| Row | Title | Phase | Best status here |
|---|---|---|---|
| AC-10 | Cloud ingest | P4 core; P9 | PARTIAL (loopback); AWAITING-CLOUD |
| AC-11 | Playback from another network | P9 (WP 9.0 smoke once a VM exists) | AWAITING-NETWORK (loopback sub-result PASS-LOCAL) |
| AC-18 | Tenant isolation roll-up | P1+ core, every gate | PASS-LOCAL; L4 AWAITING-CLOUD |
| CAP-03 | L4-A media node | P9 | AWAITING-CLOUD |
| CAP-04 | L4-B AI throughput | P9; P11b | AWAITING-CLOUD |
| CAP-05 | L4-C database | P9 | AWAITING-CLOUD |
| CAP-06 | L4-D remote viewers | P11b | AWAITING-CLOUD |
| CAP-07 | L4-E 72 h fleet with isolation under load | P11b | AWAITING-CLOUD |
| EVD-05 | Upload integrity and versioned erasure | P6 core (upload integrity); P7 (expiry erasure); P8 (replicas) | PASS-SIMULATED; real S3 AWAITING-CLOUD |
| ISO-13 | Evidence URLs, thumbs and downloads | P6 core; P7 | PASS-LOCAL; managed S3 AWAITING-CLOUD |
| ISO-15 | Upload slots, object prefixes and emailed links | P3 logs core; P6 core; P7 | PASS-LOCAL; real S3 AWAITING-CLOUD |
| MED-09 | Residency binding and no silent transfer | P4; P8; P11b | PARTIAL; AWAITING-CLOUD |
| NET-01 | Outbound only, target policy, cloud never dials recorders | P3 core; P9 | PASS-SIMULATED; L3 AWAITING-NETWORK |
| NET-03 | Control plane through proxy and TLS inspection | P8 completion; P9 | PASS-SIMULATED; real AWAITING-NETWORK |
| NET-05 | TP-REMOTE: NAT, allow-only firewall, loss table | P9 | AWAITING-NETWORK |
| NOT-06 | Real email and browser push delivery | P7 email account; P9 push | AWAITING-OWNER, AWAITING-NETWORK |
| OPS-01 | Encrypted backup, restore rehearsal, erasure replay | P8 completion | PASS-LOCAL; offsite AWAITING-CLOUD |
| OPS-05 | Single-VM deploy, real client IP, certificates, provider review | P9 | PARTIAL; AWAITING-CLOUD, AWAITING-NETWORK |
| OPS-05 | Single-VM deploy, real client IP, certificates, provider review | P9 | PARTIAL; AWAITING-CLOUD, AWAITING-NETWORK |
| OPS-06 | PITR, failover, drain and rollback drills | P9 PITR; P11a failover and rollback; P11b drain | AWAITING-CLOUD |

## 5. Provider-dependent items

### Gap rows (7)

| Gap row | Requirement | Phase | Status |
|---|---|---|---|
| SAAS-B3.2 | Super Admin: manage subscriptions and plans | P2 completion (plans); P5 completion (prices, changes); P7 completion (invoices) | PLANNED(P5); PROVIDER-DEPENDENT(P10) |
| EDGE-B6-7+B6-21 | Signed installer and official HTTPS distribution; chat apps only for a controlled pilot | P3 (CapabilityNotice only); P8 completion (build, policy); P9 (signing) | PLANNED(P8); PROVIDER-DEPENDENT(P9) |
| EDGE-B6-17+B6-18 | Edge-cloud version compatibility, signed updates and rollback | P3 core (negotiate); P8 core (transcripts); P8 completion (updates); P9 (signing) | PLANNED(P3); SIMULATED-ONLY(P8); PROVIDER-DEPENDENT(P9) |
| OPS-B15-3 | Email notification channel | P7 completion; P10 completion (API provider) | PLANNED(P7); PROVIDER-DEPENDENT(P7) |
| OPS-B15-4+B15-5 | SMS and WhatsApp notification channels | P10 completion | PROVIDER-DEPENDENT(P10) |
| OPS-B15-6+FE-B15-3 | Web push notification channel | P9 | PROVIDER-DEPENDENT(P9) |
| SAAS-B17.9 | Payment provider abstraction; real payment integration deferred | P10 (sandbox after G9-core; live after G11a-core) | PROVIDER-DEPENDENT(P10) |

## 6. Technical assumptions that still need experimental validation

### Spikes

| Spike | Question | When |
|---|---|---|
| P0-1 | PostgreSQL 18.7 roles, RLS ENABLE+FORCE, definer-without-policy and NULL-CHECK proofs, backup/restore | Phase 0 |
| P0-2 | Mock NVR loop (RTSP facade, ISAPI/ONVIF responses, lockout behaviour) | Phase 0 |
| P0-3 | RTSPS forward over TCP + auth hook (fail-closed JSON) + loopback WHEP playback | Phase 0 |
| P0-4 | Detector benchmark on synthetic frames (OpenVINO vs ONNX Runtime, f32) | Phase 0 |
| P0-5 | Next.js production build RAM on this PC | Phase 0 |
| P0-6 | Throttled uplink incl. rtt250 case: native forward vs FFmpeg pump recovery | Phase 0 |
| P0-7 | Service worker under the dev CA (recorded fact only) | Phase 0 |
| P0-8 | M1 footprint on Profile M (frame age p95 <= 1.0 s with >= 300 MB free) | Phase 0 (G0-core) |
| F0-F16 | P4 entry gate (F7 with 8 channels: non-running path delete p99 <= 3 s) | Before G4-core |
| F17 | Record hot-add | Start of WP 7.5 |
| F18-F21 | Relay direct, relay shaped, CONNECT, RTSP in WSS | P8 (F18/F19 earlier only if P0-6 fails both pumps) |

### Spike-decided and estimate items

- Spike-decided, not yet known: F17 record hot-add (fallback record:true + purge + disclosure), F18/F19 default pump, F20 CONNECT, F21 RTSP in WSS, P0-7 service worker (else web push stays pending), P0-5 Next standalone, hook protocol value of tunnelled RTSP (T-EDGE-57)
- MediaMTX node capacity (300 publishers + 300 WHEP), AI cameras per node, DB class and all cost figures are estimates or list prices until L4-A/B/C in P9
- Owner: cloud provider, region, account, domain/DNS, VM with public IPv4, second network (P9)
- Owner: real DVR with coax camera, NVR with PoE, Hikvision- and Dahua-family plus one generic ONVIF recorder, low-privilege users (P9)
- Owner: always-on Windows PC with admin rights; OV code-signing certificate with cloud HSM; custody of two offline Ed25519 update keys; two backup-key custodians (P8-P9)
- Owner: plan names, limits, trial days, currencies, prices, refund and dunning policy; seller legal entity, invoice series, tax adviser (P5-P7). Production signup returns 503 until a plan is published
- Owner: SMTP sender domain (P7); payment provider (P10); SMS (DLT, 10DLC) and WhatsApp accounts (P10)
- Counsel: ToS, DPA, privacy, consent and signage texts (all drafts), retention caps, audit and invoice retention, log-law minimums (DPDP, CERT-In), GDPR, EU AI Act, BIPA and US state laws, UAE, Uganda; countries not researched stay blocked
- Counsel: COCO-trained weights and dataset lineage, FFmpeg/H.264/H.265 patents, AGPL tools, India CCTV scheme scope, audio ban
- Owner: approve extra downloads: four CC BY 4.0 clips (about 31 MB), yolox_nano.onnx 3.7 MB, yolox_s.onnx 35.9 MB; first-party yolox_tiny hash must equal the pinned value
- line_crossing becomes available only if clips give at least 8 ground-truth crossings; otherwise it stays planned
- Owner choice that can reopen D-029: whether Viewer should get evidence.read by default
- Owner: default edge update policy (notify proposed) and pilot tenant list; support policy (who, from which countries, maximum minutes); default escalation roles and caps
- Residual risk: L9 IP pin on clients with changing egress IPs (some CGNAT or multi-WAN) causes extra viewer sessions; measure in P9 and revisit with data, do not relax silently
- Residual risk: S3 presigned URLs are not session-bound (5 min window); ticket visible in FFmpeg argv and loopback RTSP to same-user processes; Basic-auth downgrade between canary and MediaMTX until an egress firewall rule is proven
- hls.js behaviour with per-file discontinuity (P10): fallback is size-preserving tfdt rebase
- Managed PostgreSQL at minor 18.7 and BYPASSRLS availability per provider: recheck before P11a
- 500-camera cap per cameras-mode membership (D-023) needs confirmation with first large customer; scope sites is the workaround
- Professional items: independent pen test, accessibility audit, translations, GPU host, consented site footage (24 camera-hours or more), L4 fleet budget (about 250 USD list), CI runner and private repository
- Migrations 0014-0022 may be renumbered before their first commit if completion packages land in another order

### Simulated-only capabilities (28)

| Gap row | Requirement | Phase | Status |
|---|---|---|---|
| SAAS-B2.6-11+B2.12-13 | Journey steps 6-13: site, edge, recorder, channels, AI, live, alerts, evidence, usage | P2 core (state API); P3 core (wizard); P5-P7 (later steps) | SIMULATED-ONLY(P3); HARDWARE-DEPENDENT(P9) |
| EDGE-B4-1 | DVR: analog coax cameras read through the network channel streams the DVR exposes | P3 completion (WP 3.7 sim); P5 completion (UI); P9 (hardware) | SIMULATED-ONLY(P3); HARDWARE-DEPENDENT(P9) |
| EDGE-B5-7+B5-8 | DHCP: edge PC lease change and recorder address change | P5 completion (recorder); P8 completion (edge PC) | SIMULATED-ONLY(P5); HARDWARE-DEPENDENT(P9) |
| EDGE-B5-9+B5-10 | Proxy support for control and media paths | P4 (F18/F19 only if P0-6 fails); P8 completion (control, CONNECT, F20/F21); P9 (WSS) | SIMULATED-ONLY(P8); PLANNED(P9); DEFERRED(P9) |
| EDGE-B5-11 | TLS-inspection handling | P8 completion; P9 (issuance gate, L3) | SIMULATED-ONLY(P8); HARDWARE-DEPENDENT(P9) |
| EDGE-B5-12 | Multicast discovery behaviour and fallbacks | P3 core (WSD in G3-core) | SIMULATED-ONLY(P3); HARDWARE-DEPENDENT(P9) |
| EDGE-B6-2+B6-3 | Setup App: pair, discover, add, test, enumerate, select; diagnostics and service status | P3 core (flows); P3 completion (console service page); P8 completion (service) | SIMULATED-ONLY(P3); HARDWARE-DEPENDENT(P9) |
| EDGE-B6-5 | Windows service: install, auto-start, continuous run, safe restart, automatic recovery | P3 completion (console host); P8 completion; P9 (service proof) | SIMULATED-ONLY(P8); HARDWARE-DEPENDENT(P9) |
| EDGE-B6-6 | Service: device auth, recorder connect, RTSP read, forward, heartbeat, commands, reconnect | P3 core; P4 core | SIMULATED-ONLY(P3); HARDWARE-DEPENDENT(P9) |
| EDGE-B6-17+B6-18 | Edge-cloud version compatibility, signed updates and rollback | P3 core (negotiate); P8 core (transcripts); P8 completion (updates); P9 (signing) | PLANNED(P3); SIMULATED-ONLY(P8); PROVIDER-DEPENDENT(P9) |
| EDGE-B7-1+B7-4 | ONVIF discovery, manual IP, ONVIF auth, profiles, RTSP acquisition, stream test, main/sub | P3 core; P9 (L2) | SIMULATED-ONLY(P3); HARDWARE-DEPENDENT(P9) |
| EDGE-B7-2 | Extensible vendor adapters: generic ONVIF/RTSP, Hikvision, Dahua | P3 core (onvif, generic, hikvision); P3 completion (dahua); P9 (L2) | SIMULATED-ONLY(P3); HARDWARE-DEPENDENT(P9) |
| EDGE-B7-3 | Channel mapping | P3 core (mapping); P5 completion (duplicate check) | SIMULATED-ONLY(P3) |
| MEDIA-B8-11 | TCP and firewall compatibility; no single protocol for every network | P4 completion (N1); P8 completion (N2 spike); P9 (N3); P11b (SRT) | SIMULATED-ONLY(P8); CLOUD-DEPENDENT(P9); DEFERRED(P11b) |
| OPS-B10-13 | Responsive camera grid and detailed single-camera view | P4 core (single view); P4 completion (grid); P5 core (camera pages) | SIMULATED-ONLY(P4); PLANNED(P5) |
| AI-B11.M1+B11.M6 | Initial tested modules: Person Detection and Restricted Zone Intrusion | P6 core | SIMULATED-ONLY(P6); HARDWARE-DEPENDENT(P9) |
| AI-B11.M12 | Line Crossing module | P6 completion | SIMULATED-ONLY(P6) |
| AI-B12.2 | Editor drawn over camera video | P6 core | SIMULATED-ONLY(P6) |
| AI-B12.4+FE-B12-2 | Entry, exit and line-crossing rules with line tool and direction | P6 completion | SIMULATED-ONLY(P6) |
| AI-B12.6 | Normalised coordinates that survive resolution change | P6 core | SIMULATED-ONLY(P6) |
| AI-B13.1+B13.13 | AI pipeline from ingest to notification, with real inference in final acceptance | P6 core | SIMULATED-ONLY(P6); HARDWARE-DEPENDENT(P9) |
| AI-B13.11+B13.F | Accuracy evaluation on labelled clips and on real cameras | P6 core (WP 6.5b); P9 (field) | SIMULATED-ONLY(P6); HARDWARE-DEPENDENT(P9) |
| FE-B2-2 | Onboarding wizard from signup to live video and AI | P2 API; P3 core page | SIMULATED-ONLY(P3) |
| FE-B25-8 | Edge management and recorder management pages | P3 core; P5 sealed entry; P8 update and installer | SIMULATED-ONLY(P3) |
| FE-B10-1 | Camera management pages | P4 list core; P5 core detail and remove; P5 completion | SIMULATED-ONLY(P5) |
| FE-B10-2 | Live monitoring: single view, grid, renewal, fallback and quality stats | P4 core single view; G4-full grid and stats | SIMULATED-ONLY(P4) |
| SCALE-B26.L1 | Level 1 simulated testing: mock DVR/NVR, channels, test video, mock network | P3-P8 core | SIMULATED-ONLY(P3) |
| ORC-B28.f | Milestone chain signup to alert proven: M1-SIM locally, M1-REAL with hardware | G7-core (M1-SIM); G9-core (M1-REAL) | SIMULATED-ONLY(P7); HARDWARE-DEPENDENT(P9) |
