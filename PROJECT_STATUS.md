# Project status

> **Status: PHASE 1 IN PROGRESS (2026-12-02).** Phase 0 is done and G0-core is closed (2026-11-27, tag `phase-0-core`). Phase 1 product code is built and tested on this PC against the mock recorder and a loopback media node: see [docs/phases/phase-1-progress.md](docs/phases/phase-1-progress.md). No acceptance row below has been run by the acceptance runner yet, so the acceptance table is unchanged; no real recorder, remote network or cloud has been used. Statuses are capped by `tests/acceptance/max_status.py`.

| Item | State |
|---|---|
| Phase | P0 done ([docs/phases/phase-0.md](docs/phases/phase-0.md)); P1 in progress ([docs/phases/phase-1-progress.md](docs/phases/phase-1-progress.md)) |
| Gates | G0-core: closed 2026-11-27 (owner accepted C-1 to C-3); G0-full: partial (see phase-0.md section 11); no P1+ gate evaluated yet |
| Toolchain | 7 tools, 31 wheels, 50 npm packages installed from the approved manifest (commit 7ef947b); every pin verified; record in [docs/delivery/APPROVALS.md](docs/delivery/APPROVALS.md) |
| Spikes | P0-1 PASS-LOCAL; P0-2, P0-3b, P0-4, P0-5, P0-7 (fact), P0-8 PASS-SIMULATED; P0-3a and P0-6 FALLBACK-ADR (one failed proof each, covered by the owner-accepted fallbacks in ADR 0004 and 0005) |
| Acceptance rows | 157 defined; GOV-01, GOV-02, GOV-04 evaluated (below); the rest not started |
| Hardware | none connected (mock recorder only) |
| Cloud | none |
| System changes | 2 inbound Block firewall rules for `mediamtx.exe` (created by Windows during P0-3a; removal needs an administrator) and one pnpm state file under `%LOCALAPPDATA%` |

## Acceptance table

Status values are written only by the acceptance runner and are capped by `max_status.py`.

| Row | Title | Phase | Level | Best status here | Current status | Evidence |
|---|---|---|---|---|---|---|
| AC-01 | One real supported DVR/NVR | P3 sim; WP 9.0 smoke when hardware exists; P9 | L2 (L1 sub-result) | PASS-SIMULATED sub-result; real AWAITING-HARDWARE | NOT-STARTED | none |
| AC-02 | Two connected channels live in the browser | P4 core; P9 | L1, then L2 | PASS-SIMULATED; L2 AWAITING-HARDWARE | NOT-STARTED | none |
| AC-03 | Always-on edge PC | P3 core; P9 | L1, L2 | PARTIAL; AWAITING-HARDWARE | NOT-STARTED | none |
| AC-04 | Pairing binds the correct tenant and site | P3 core | L1 security | PASS-LOCAL | NOT-STARTED | none |
| AC-05 | Discovery or manual setup | P3 core (manual and WS-Discovery); P9 | L1, L2 | PASS-SIMULATED | NOT-STARTED | none |
| AC-06 | Recorder authentication without lockout | P3 core; WP 9.0 smoke; P9 | L1, L2 | PASS-SIMULATED | NOT-STARTED | none |
| AC-07 | Channel enumeration | P3 core; WP 9.0 smoke; P9 | L1, L2 | PASS-SIMULATED | NOT-STARTED | none |
| AC-08 | RTSP acquisition and edge M1-SIM path | P3 core; WP 9.0 smoke; P9 | L1, L2 | PASS-SIMULATED | NOT-STARTED | none |
| AC-09 | Secure forwarding | P4 core | L1 media | PASS-SIMULATED (simulated: dev CA, mock NVR) | NOT-STARTED | none |
| AC-10 | Cloud ingest | P4 core; P9 | L1, L3 | PARTIAL (loopback); AWAITING-CLOUD | NOT-STARTED | none |
| AC-11 | Playback from another network | P9 (WP 9.0 smoke once a VM exists) | L3 | AWAITING-NETWORK (loopback sub-result PASS-LOCAL) | NOT-STARTED | none |
| AC-12 | One AI module with real inference | P6 core | L1 acceptance | PASS-SIMULATED (simulated: clip source, mock NVR; inference real) | NOT-STARTED | none |
| AC-13 | Event generation with every required field | P6 core | L1 ai | PASS-SIMULATED | NOT-STARTED | none |
| AC-14 | Snapshot | P6 core | L1 | PASS-SIMULATED | NOT-STARTED | none |
| AC-15 | Event clip and its failure states | P7 completion | L1 media | PASS-SIMULATED | NOT-STARTED | none |
| AC-16 | Dashboard notification | P7 core | L1 acceptance | PASS-SIMULATED | NOT-STARTED | none |
| AC-17 | Interruption and recovery | P4 core; P9 | L1, L3 | PASS-SIMULATED | NOT-STARTED | none |
| AC-18 | Tenant isolation roll-up | P1+ core, every gate | L1; L4 | PASS-LOCAL; L4 AWAITING-CLOUD | NOT-STARTED | none |
| AC-19 | Credential and device revocation | P4 core (notice P3 core) | L1 security | PASS-SIMULATED | NOT-STARTED | none |
| AC-20 | Clear offline and AI status truth | P4 core; AI part P6 | L1 | PASS-SIMULATED | NOT-STARTED | none |
| GOV-01 | Spikes close unknowns or select a fallback | P0 core | L1 | PASS-SIMULATED (stand-ins: mock NVR, loopback) | PASS-SIMULATED: every spike passes, records its fact, or has an owner-accepted fallback ADR (P0-3a, P0-6) | [docs/evidence/GOV-01/result.json](docs/evidence/GOV-01/result.json) |
| GOV-02 | Documents, status words and capacity model are honest and reproducible | P0 core; G0-full rest | L1 | PASS-LOCAL | PARTIAL: core documents updated at close-out, repo tests green; G0-full items open (SCALABILITY_PLAN generation, price classes, node budgets) | [docs/evidence/GOV-02/result.json](docs/evidence/GOV-02/result.json) |
| GOV-03 | Contract, page registry, import and RAM guards | P1 core | L1 | PASS-LOCAL | NOT-STARTED (RAM guard part tested in P0: docs/evidence/guard) | none |
| GOV-04 | M1 footprint (P0-8, Profile M) | P0 core (G0-core) | L1 | PASS-SIMULATED (stand-ins: mock NVR, loopback node, spike web app) | PASS-SIMULATED, with recorded deviations; accepted by the owner for G0-core (C-3) | [docs/evidence/GOV-04/result.json](docs/evidence/GOV-04/result.json), [ram.json](docs/evidence/ram.json) |
| M1-REAL | Brief section 28 milestone on real equipment | P9 core (G9-core) | L2 + L3 | AWAITING-HARDWARE | NOT-STARTED | none |
| M1-SIM | Signup to alert in one run (simulated recorder, loopback node) | G7-core (M1-SIM = G0-core..G7-core) | L1 acceptance | PASS-SIMULATED | NOT-STARTED | none |

## Awaiting

Phase 0 close-out decisions C-4 to C-8: [docs/delivery/OWNER_DECISIONS.md section 0](docs/delivery/OWNER_DECISIONS.md). Other items: see the rest of [docs/delivery/OWNER_DECISIONS.md](docs/delivery/OWNER_DECISIONS.md) and [docs/external-needs.md](docs/external-needs.md).
