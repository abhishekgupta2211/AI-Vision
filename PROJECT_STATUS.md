# Project status

**Snapshot 2026-11-26: documentation baseline only. No application code exists and no test has been run.**

| Item | State |
|---|---|
| Phase | P0 not started (documentation step done; downloads and spikes await owner approval) |
| Gates | none passed |
| Acceptance rows | 157 defined, 0 run |
| Hardware | none connected (mock recorder planned) |
| Cloud | none |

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
| GOV-04 | M1 footprint (P0-8, Profile M) | P0 core (G0-core) | L1 | PASS-LOCAL or fallback ADR | NOT-STARTED | none |
| M1-REAL | Brief section 28 milestone on real equipment | P9 core (G9-core) | L2 + L3 | AWAITING-HARDWARE | NOT-STARTED | none |
| M1-SIM | Signup to alert in one run (simulated recorder, loopback node) | G7-core (M1-SIM = G0-core..G7-core) | L1 acceptance | PASS-SIMULATED | NOT-STARTED | none |

## Awaiting

See [docs/delivery/OWNER_DECISIONS.md](docs/delivery/OWNER_DECISIONS.md) and [docs/external-needs.md](docs/external-needs.md).
