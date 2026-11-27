# External needs (owner, provider, hardware, counsel)

> **Status: DESIGN.** Generated on 2026-11-26 from the reviewed blueprint v2. Nothing described here is implemented or tested yet; every capability is PLANNED, SIMULATED-ONLY, HARDWARE-DEPENDENT, PROVIDER-DEPENDENT, CLOUD-DEPENDENT, DEFERRED or UNAVAILABLE until its named test passes.
> Phase(s): P0, updated per phase. Where this document and [DECISIONS_LOG.md](DECISIONS_LOG.md) differ, the decision log wins (D-001).

| Item | Unblocks | Phase | Blocks phase start? |
|---|---|---|---|
| Owner approval of the revised plan and the pinned download list | GOV-01, every build package | P0 | DONE 2026-11-26 (commit 7ef947b; docs/delivery/APPROVALS.md) |
| Administrator: remove the two inbound Block firewall rules for `D:\AI Vision\.tools\mediamtx-1.21.4\mediamtx.exe` created during P0-3a (elevated PowerShell: `Get-NetFirewallApplicationFilter \| Where-Object Program -like '*AI Vision*mediamtx.exe' \| Get-NetFirewallRule \| Remove-NetFirewallRule`), or accept them in writing | Phase 0 'no system changes' rule; WP 4.0 native-forward decision (OWNER_DECISIONS C-4, C-5) | P0 close-out | no (before WP 4.0) |
| Owner approval to delete `%LOCALAPPDATA%\pnpm-state\pnpm-state.json` and agent helper files in `%LOCALAPPDATA%\Temp` | Phase 0 'everything inside D:\AI Vision' rule (OWNER_DECISIONS C-6) | P0 close-out | no |
| Browser and heavy apps closed during G4, G6, Profiles C/D, CAP-01; 16 GB RAM upgrade optional | AC-02, AC-12, MED-03, M1-SIM, GOV-04 (P0-8), CAP-01 | P0-P8 | no (blocks those gate runs) |
| Approve extra AI assets: 4 CC BY 4.0 clips (about 31 MB), yolox_nano.onnx 3.7 MB, yolox_s.onnx 35.9 MB; first-party yolox_tiny hash must equal the pin | AIM-09b (line crossing, entry/exit), CAP-01 matrix; AIM-12 (DEFERRED P10) | P6, P10 | no (line_crossing stays planned without it) |
| VAPID subject, consent for test browsers to contact push services, trusted public origin, PWA icons, licensed alert sound | NOT-05, NOT-06 push part (P9) | P9 | no |
| Private Git repository with CI minutes (Linux, Windows, Docker); Enterprise only if required-reviewer gates wanted; CI visual baselines | SCY-05, OPS-02, FEX-04 in CI | P8 | no |
| Real DVR with an analog coax camera and a low-privilege user | AC-01, REC-04 TP-DVR, M1-REAL, WP 9.0 smoke | P9 (WP 9.0 smoke as soon as available after G4-core) | no |
| Real NVRs: Hikvision family, Dahua family, one generic ONVIF Profile G, PoE ports and PoE camera, H.264 sub-stream without B-frames | AC-01, AC-02, AC-05..AC-08 at L2, M1-REAL, WP 9.0 smoke, REC-02, REC-04, MED-05, RCD-01 | P9 (WP 9.0 smoke as soon as available after G4-core) | no |
| Always-on Windows 10/11 PC or VM with admin rights, plus a clean Windows image | AC-03, EDG-09, EDG-10, WP 9.0 smoke | P8-P9 | no |
| Linux mini PC or CI runner | EDG-10 systemd part | P9 | no |
| Managed switch or router with VLAN support | NET-01 placements PA/PB/PC, NET-05 | P9 | no |
| Lab proxy with Basic auth and an inspecting proxy | NET-03, NET-04 at L3 | P9 | no |
| Second network: other ISP, LTE, CGNAT if possible | AC-11, AC-17 real, NET-05, OPS-05, M1-REAL | P9 | no |
| Cloud provider and region decision, account, VM 8 vCPU/16 GB with public IPv4 and UDP 8189; written egress, Object Lock, PG and residency terms | AC-10 cloud, AC-11, M1-REAL, OPS-05, OPS-06, MED-09 | P9 | no |
| Domain with DNS control (CAA, DNSSEC) and ACME for app, api, admin, dl, *.ingest, *.media | OPS-05, published network sheet | P9 | no |
| Linux VM with netem | NET-05 loss table, per-region RTT/loss envelope and SRT decision at G9-core (D-235) | P9 | no |
| S3-compatible buckets per region (CORS, versioning, KMS), second provider, one with Object Lock | ISO-13 and ISO-15 real store (conditional PUT + checksum contract suite), EVD-05 replica erasure, OPS-01 offsite, RCD-*, audit anchors (P11a) | P9-P11a | no |
| PostgreSQL hosting decision (managed only at minor >=18.7 or written risk acceptance; BYPASSRLS check) | OPS-06, CAP-05 | P9-P11a | no |
| OV code-signing certificate with cloud HSM | EDG-10 installer, stable channel | P9 | no |
| Custody of two offline Ed25519 update keys, default update policy (notify proposed), pilot tenant list | EDG-05 release use, revocation-key certificate (D-225), trust_bundle releases | P8 (custody before P9 pilot distribution) | no (test key until then) |
| Two named backup-key custodians and offline storage | OPS-01 go-live | P8-P9 | no |
| SMTP account and sender domain with SPF, DKIM, DMARC | TEN-02 real mail, NOT-06 | P7 | no (file sink) |
| Email API provider with bounce callbacks; SMS (India DLT, US 10DLC) and WhatsApp accounts, templates, caps | NOT-07, delivered/bounced states; real sends only after G11a-core (D-237) | P10 (sandbox; real sends need G11a-core) | no |
| Payment provider choice, sandbox then live keys, webhook URL | BIL-05 sandbox; live keys only after G11a-core (D-237) | P10 sandbox after G9-core; live keys need G11a-core | no |
| Plan names, limits, trial days, currencies, prices; recording price and quota tiers; model inputs (viewer-hours, AI share, target price) | BIL-02 publishing, production signup (503 until then), RCD-04, GOV-02 business inputs | P5 (shapes before P5-full), P8, P9 (prices after L4-A/B), P10 | no (illustrative dev seed) |
| Billing policy (grace, notice, stop, refund), seller entity, invoice series, tax adviser | BIL-03 production values, BIL-04 real invoices | P7 | no |
| Legal texts: ToS, DPA, privacy, cookie, consent, signage, subprocessors | EVD-04 published documents, TEN-02 production consent | P2 drafts, P8; final before P11a production enablement | no |
| Counsel review: DPDP, CERT-In, GDPR, EU AI Act, UK, US states, UAE, Uganda; retention caps, audit and invoice retention | Country review/blocked to allowed, EVD-02 caps, TEN-06 erasure classes (audit ip/ua 400 d, consent rows at purge), D-227 legal_order export rule | P8-P11b | no |
| IP and licence opinions: COCO weights and dataset lineage, FFmpeg, H.264/H.265, AGPL tools, audio ban | AIM-03 commercial_review, commercial launch | P9-P11a | no |
| Support staffing, SLA, who may view video from where and how long, recovery identity procedure with two admins | ADM-03, ADM-04, TEN-07 in production | P8 | no |
| Defaults: retention days, alert text, escalation roles, caps; Viewer evidence.read choice (D-029) | EVD-02, NOT-03 production defaults | P2 (Viewer evidence.read before role seed freeze), P7 | no |
| Consented site footage >=24 camera-hours, >=3 scenes, day and night; optional CC BY fixed-camera corpus (about 2.4 GB) | AIM-13, calibrated presets, larger N in AIM-09a and AIM-09b | P8-P9 | no |
| Consented PPE/vehicle footage and labelling budget; independent validation body for fire, smoke, fall | Any module beyond person, intrusion, entry/exit, line | P10+ | no |
| Rented benchmark hosts: 3 x 8 vCPU (8 h), AMX 4 vCPU, T4 and L4 (6 h each), about 25 USD list | CAP-03, CAP-04, CAP-05, real unit costs | P9 | no |
| GPU host and Linux image for NVDEC and batching | AIM-02 GPU part, BIL-06 ai_gpu_ms, CAP-04 rerun | P10-P11b | no |
| 72 h fleet budget about 250 USD list, two-region viewers, second VM; 16-camera site for 24 h recording soak | CAP-06, CAP-07, OPS-06 drain, RCD-06 soak | P10-P11b | no |
| Test devices: iPhone, Android phone, tablet, second Windows PC 16 GB, Safari and Firefox | FEX-04 devices, MED-03 16 tiles, AC-11 browsers, NOT-06 iOS | P9 | no |
| Independent pen test, accessibility audit (NVDA review), professional translations | Production sign-off, FEX-06 statement, non-English locales | P8-P11a | no |
| Separate staging and production accounts, secret store or KMS, on-call owner, alert destination, incident contact (6 h CERT-In clock) | SCY-05 staging, OPS-02 paging, OPS-06; G11a-core gate before any live revenue (D-237) | P9-P11a | no |
| Provider invoices or price list for cost_rates and shared pools | BIL-06 cost figures beyond 'no rate configured' | P8-P11b | no |
| Approve extra tool downloads: age, promtool, HAProxy, hadolint, Inno Setup | OPS-01 (age), OPS-02 (promtool), SCY-05 (HAProxy, hadolint), EDG-10 installer (Inno Setup); rows stay AWAITING-OWNER until approved | P8 (before WP 8.6) | no |
| Ground-truth labeller choice (default agent B with no inference access; label hash committed before inference; owner spot-check or labels personally) | WP 6.5b, AIM-09a, AIM-09b | P6 (start of WP 6.5b) | no (default agent B) |
| Effect of jurisdiction status 'review' after signup (proposed default: flag only, shown in compliance summary; no manual approval gate) | WP 2.1 contract, TEN-02 region choice, AIM-03 jurisdiction gate | P2 (before OpenAPI freeze) | no (default flag only) |
| Core scope time box: owner's available time vs summed WP sizes for G0-core..G7-core | P1 start; cut order if exceeded (never the safety list) | P0 (after WP 0.2 sizes, before P1) | no (decide before P1) |
| Owner acceptance that G8-full closes with AWAITING-CI/HARDWARE/CLOUD rows that cannot run on this PC | G8-full close (SCY-05, OPS-02, EDG-10, FEX-04 CI parts) | P8 (G8 owner review) | no |
