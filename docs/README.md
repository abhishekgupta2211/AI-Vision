# Documentation index

> **Status: DESIGN.** Generated on 2026-11-26 from the reviewed blueprint v2. Nothing described here is implemented or tested yet; every capability is PLANNED, SIMULATED-ONLY, HARDWARE-DEPENDENT, PROVIDER-DEPENDENT, CLOUD-DEPENDENT, DEFERRED or UNAVAILABLE until its named test passes.
> Phase(s): P0, updated per phase. Where this document and [DECISIONS_LOG.md](DECISIONS_LOG.md) differ, the decision log wins (D-001).

## Canonical document list (brief B)

| File | Phase | Content | Now |
|---|---|---|---|
| [README.md](../README.md) | P0 (core doc), each phase | What the project is, honest status line, quick start (aiv doctor, up A/B/C), links to PROJECT_STATUS and docs index | design version |
| [PROJECT_STATUS.md](../PROJECT_STATUS.md) | P0 (core doc), updated every WP | Snapshot, generated acceptance table (AC1-20, M1-SIM, M1-REAL, GOV-04; status capped by max_status.py, level, evidence), module table with Level column, awaiting list with owner action, known issues, resume instructions, measured numbers | design version |
| [CHANGELOG.md](../CHANGELOG.md) | P0 (core doc), every WP | One entry per package: added, changed, tests run and result, label | design version |
| [docs/MASTER_ARCHITECTURE.md](MASTER_ARCHITECTURE.md) | P0 design (core doc); as-built at P4, P6, P8 | System map: three planes, components, data flow, trust boundaries, isolation layers, links to area documents | design version |
| [docs/PROJECT_OVERVIEW.md](PROJECT_OVERVIEW.md) | P0 | Business goal, customers, scope per phase, vocabulary, what is not claimed | design version |
| [docs/DEVELOPMENT_ROADMAP.md](DEVELOPMENT_ROADMAP.md) | P0 (core doc), updated per gate | P0-P11b (P11a production baseline before live revenue, P11b fleet scale) with 15 fields, M1-SIM path and M1-REAL, gates and core flags generated from docs/delivery/gates.yaml, WP size, heavy_minutes and critical sums per gate, post-M1-SIM order, cut order | design version |
| [docs/RISK_AND_COMPATIBILITY_REGISTER.md](RISK_AND_COMPATIBILITY_REGISTER.md) | P0 (core doc), P9 | Risks with trigger and mitigation; recorder compatibility table generated from catalog with validation level; external items | design version |
| [docs/DECISIONS_LOG.md](DECISIONS_LOG.md) | P0 (core doc), every change | D-001..D-239 canonical decisions (D-221..D-239 from review findings), supersedes list, alias table, open items; replaces the earlier delivery/DECISIONS_LOG path (pointer kept) | design version |
| [docs/DATABASE_SCHEMA.md](DATABASE_SCHEMA.md) | P1, then per migration | Schemas, ER diagrams, RLS classes, grants, definer functions with the DEFINER_ACCESS matrix (D-221), eraser policies and erasure class per table (D-222), indexes, migration map 0001-0026, retention and delete rules | design version |
| [docs/API_SPECIFICATION.md](API_SPECIFICATION.md) | P1, per phase | Endpoint catalogue per area with auth, permission, request, response, errors, rate limit, audit and tests; generated OpenAPI links | design version |
| [docs/TESTING_STRATEGY.md](TESTING_STRATEGY.md) | P1, P8 | Suites, markers, L1-L4, status vocabulary and caps (simulated[] caps at PASS-SIMULATED, result.json inference field, D-238), isolation harness (ISO-16..18), profiles and RAM (Profile M, P0-8), what runs here vs elsewhere, evidence format | design version |
| [docs/FRONTEND_ARCHITECTURE.md](FRONTEND_ARCHITECTURE.md) | P1, P2, P8 | Two apps, page registry, components, states, data layer, realtime, tokens, a11y, i18n, zone editor and player contracts | design version |
| [docs/MULTI_TENANT_ARCHITECTURE.md](MULTI_TENANT_ARCHITECTURE.md) | P2 | Tenant hierarchy, cardinalities, service_profile matrix, scope model, platform visibility boundary | design version |
| [docs/TENANT_ISOLATION_DESIGN.md](TENANT_ISOLATION_DESIGN.md) | P2, every phase | RLS classes and policies, definer access matrix (DEFINER_ACCESS), eraser policies, composite keys incl. region FKs, roles, AccessScope, media and evidence isolation, route x principal matrix, media surface inventory | design version |
| [docs/CUSTOMER_LIFECYCLE.md](CUSTOMER_LIFECYCLE.md) | P2, P5, P7, P8 | Register (mailbox proof before password) to closure journey, state machines, suspension orthogonal to closure, export, purge with certificate, recovery, support tickets and grants | design version |
| [docs/SUBSCRIPTION_AND_USAGE_DESIGN.md](SUBSCRIPTION_AND_USAGE_DESIGN.md) | P2, P5, P7, P10 | Features, plans, quotes, proration, subscription changes via definers, invoices, dunning, meters, cost attribution, provider SPI (live keys after G11a-core), billing safety rules | design version |
| [docs/SUPER_ADMIN_DESIGN.md](SUPER_ADMIN_DESIGN.md) | P2, P5, P8 | Admin app, roles and keys admin.*, activation and TOTP reset by single-use tokens, screens, column allowlist, grants, support queue, dunning, capacity and releases | design version |
| [docs/EDGE_CONNECTOR_DESIGN.md](EDGE_CONNECTOR_DESIGN.md) | P3, P5, P8, P9 | Process model, pairing (delegated until local policy ships), control protocol, adapters SPI, store and crypto, relay, update and rollback (N/N-1 state.db), update_only mode and trust_bundle, replacement (P8), Setup UI, limits, uninstall | design version |
| [docs/NETWORKING_ARCHITECTURE.md](NETWORKING_ARCHITECTURE.md) | P3, P8, P9 | LAN, NAT, VLAN placements PA/PB/PC, DNS, DHCP, proxy, TLS inspection, firewall table, diagnosis codes, dual-adapter rule, hostnames, HAProxy and ingest admission limits, reconnect backoff by cause, uplink suitability, rtt250 results, network proof plan | design version |
| [docs/RECORDER_COMPATIBILITY.md](RECORDER_COMPATIBILITY.md) | P5, P9 | Registry model, evidence rules, DVR/NVR procedures, per-model test records, known limits, unsupported-model reports | design version |
| [docs/MEDIA_STREAMING_DESIGN.md](MEDIA_STREAMING_DESIGN.md) | P4, P8, P9 | Ingest, tickets, hook budget, agent sync, MediaRevocation, redial and bitrate guards, codec probe, WHEP/HLS with GOP-aware player, placement budgets, drain, ladder, quality stats, spikes and fault results | design version |
| [docs/RECORDING_ARCHITECTURE.md](RECORDING_ARCHITECTURE.md) | P10 (design P0) | Local NVR vs event clips vs continuous recording, buffer, segments, schedules, quotas, timeline, export, retention, cost | design version |
| [docs/AI_PROCESSING_DESIGN.md](AI_PROCESSING_DESIGN.md) | P6, P8 | Pipeline, leases and fencing (keep-alive, 15 min offline grace, adopt window, cross-az fallback), queues, scheduling, backpressure, failure handling, metrics, evaluation protocol, hosting options (no CPU/GPU order before L4-B; f32 default) | design version |
| [docs/AI_MODULE_REGISTRY.md](AI_MODULE_REGISTRY.md) | P6, P10 | 12 modules with model, version, licence, requirements, availability, evidence, benchmark 'not measured yet' cells, release path (WP 6.5b, aiv ai release), full rollout and rollback in P6, shadow/canary DEFERRED(P10) | design version |
| [docs/ZONE_EDITOR_DESIGN.md](ZONE_EDITOR_DESIGN.md) | P6 | Geometry, normalisation, line semantics, limits, layout save path, revisions, vectors, keyboard and a11y, worker application | design version |
| [docs/EVENT_AND_NOTIFICATION_DESIGN.md](EVENT_AND_NOTIFICATION_DESIGN.md) | P7, P9 (web push) | Event record, lifecycle, dedupe, storm and root cause, rules (shared-object scope), escalation, channels SPI, outbox audiences, delivery states, preferences; web push design kept, PROVIDER-DEPENDENT(P9) | design version |
| [docs/EVIDENCE_STORAGE_DESIGN.md](EVIDENCE_STORAGE_DESIGN.md) | P7 | Object layout, snapshots, clips, upload slots with checksum and conditional PUT, integrity re-hash, signed access, retention, deletion by the eraser principal incl. versions and replicas, worker-built export bundle, consent, audit | design version |
| [docs/SECURITY_DESIGN.md](SECURITY_DESIGN.md) | P8 (sections from P1; compliance checklist P2) | Threat model, authn/z, sessions and step-up, keyring purposes and rotation, token typing (D-225), rate limits, headers, secrets and secret-response idempotency, definer matrix and eraser principal, restore fence, supply chain, support access, pen-test scope; section 'Data residency and compliance checklist (not legal advice)' generated from jurisdictions.yaml plus SEC annex S10 | design version |
| [docs/CLOUD_DEPLOYMENT_DESIGN.md](CLOUD_DEPLOYMENT_DESIGN.md) | P8, P9, P11a, P11b | Environments, provider matrix (object store must support conditional PUT + checksum), regions and cells, DNS/TLS, topology, CI/CD, rollout, PITR, production baseline before revenue (P11a), scaling rules (P11b), costs | design version |
| [docs/OBSERVABILITY_AND_DISASTER_RECOVERY.md](OBSERVABILITY_AND_DISASTER_RECOVERY.md) | P8, P11a | Logs, metrics, traces, SLIs, alerts, health, dead letters, backups, restore tests with replay_ledger and restore fence, RPO/RTO proposals, DR runbooks, incident record | design version |
| [docs/SCALABILITY_PLAN.md](SCALABILITY_PLAN.md) | P8, P9, P11b | Generated from docs/capacity/model.json (regenerated after the MED-01/13/14/22 fixes: f32 AI default, bf16 sensitivity row, 5 node budgets, N+1 at 70 %): 10/100/1000 tenant scenarios, formulas, L/E/M tags, sensitivity, scale triggers, L4 results | design version |
| [docs/DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md) | P8, P9 | Operator steps for dev profiles, pilot VM and production rollouts; labelled not proven until run | design version |
| [docs/TROUBLESHOOTING.md](TROUBLESHOOTING.md) | P3 onward | Diagnosis codes, common failures, owner of fix, safe checks | design version |
| `docs/SYSTEM_ARCHITECTURE.md, API_DOCUMENTATION.md, MULTI_TENANT_TEST_PLAN.md` | P0 | One-line pointers to MASTER_ARCHITECTURE, API_SPECIFICATION, TESTING_STRATEGY + TENANT_ISOLATION_DESIGN | written when its phase delivers |
| `docs/adr/0001..` | P0 stubs, finalised when decided | uv workspace, RLS, sessions, media server, edge pump, no Redis, AI runtime, evidence store, sealed credentials, admin app, SSE, SNI demux, dev TLS, simulators, status vocabulary, record flag, relay | written when its phase delivers |
| `docs/delivery/WORKPACKAGES.md and docs/delivery/design/**` | P0 (core doc), every WP | WP state (todo, doing, review, done, commit, core flag from gates.yaml), size (S/M/L hours), heavy_minutes, critical (y/n); archived planning inputs incl. area annexes, resume point | written when its phase delivers |
| `docs/capacity/{model.py,model.json}` | P0, P8, P9 | Assumptions with source and kind (L/E/M); f32 AI latency default (34.2 ms), bf16 only as sensitivity row; 5 node budgets; generated tables for SCALABILITY_PLAN; CI fails if M lacks evidence | written when its phase delivers |
| `docs/evidence/**` | each gate | result.json per AC (status capped, inference field), spike JSON incl. P0-8, bench JSON, hardware run.json, M1-SIM bundle, M1-REAL run | written when its phase delivers |
| `docs/phases/phase-0.md .. phase-11b.md` | end of each phase (P11a and P11b separate) | Report with 15 headings: implemented, files, DB, APIs, tests, results, gates, known issues, hardware and cloud needs, next | written when its phase delivers |
| [docs/delivery/gates.yaml](delivery/gates.yaml) | P0, every gate | Only source (with api_catalogue.yaml x-core) of core/full membership of operations, pages, migrations, test rows and WPs; phase lists, matrix and WP columns are generated from it and a repo test fails on mismatch | design version |
| [docs/delivery/GAP_MATRIX.md](delivery/GAP_MATRIX.md) | P0 (generated), every gate | Consolidated gap rows with unique <area>-<ref> ids incl. B23, B24, B30, B31, B32; aliases applied; phase/core from gates.yaml; tests mapped to matrix ids; dead-name check against removed names | design version |
| [docs/delivery/REVIEW_LOG.md](delivery/REVIEW_LOG.md) | P0, then every gate | Finding, verdict and resolution per review; seeded with this review (SEC-R01..R22, MED-01..22, CF-01..20) | design version |
| [docs/external-needs.md](external-needs.md) | P0 | Owner, provider, hardware and counsel items with phase, what each unblocks and whether it blocks a phase start | design version |
| `docs/runbooks/**` | P8, P11a, P11b | Backup and restore with replay_ledger and restore fence, key rotation, incident, DR-1..7, tenant region move (P11b); labelled not proven until run | written when its phase delivers |

## Gap rows for brief section 29 (3)

#### SCALE-B29.a: Create or update the 28 named documents plus PROJECT_STATUS and CHANGELOG

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P0 core and full; as-built per owner phase (● core gate of this phase)
- **Capability status:** PLANNED(P0)
- **Gap:** 22 brief-A documents; 9 brief-B names missing; no owner phase per document.
- **Solution:** 30 canonical files with owner phase (D-008); 8 core documents at G0-core, the rest v0 at G0-full; 3 pointer files; adds GAP_MATRIX, REVIEW_LOG, external-needs and runbooks; Status header 'designed, not implemented'.
- **Where (components, DB, API, UI):** docs/, docs/delivery, docs/runbooks; no table; no API; no UI
- **Acceptance tests:** T-SCL-55
- **External dependencies and risk:** None; documentation drift (tables generated where possible)

#### SCALE-B29.b: Maintain PROJECT_STATUS.md and CHANGELOG.md

- **Status in first plan:** COVERED
- **Phase:** P0 onward (● core gate of this phase)
- **Capability status:** PLANNED(P0)
- **Gap:** None.
- **Solution:** Acceptance table in PROJECT_STATUS generated between markers from result.json with capped status and level; one CHANGELOG entry per work package with tests run and result.
- **Where (components, DB, API, UI):** scripts/py/status.py; no table; no API; PROJECT_STATUS.md, CHANGELOG.md
- **Acceptance tests:** T-SCL-55
- **External dependencies and risk:** None

#### SCALE-B29.c: Docs never claim planned work as done; every feature has status and phase

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P0 rule; P1 core test (● core gate of this phase)
- **Capability status:** PLANNED(P1)
- **Gap:** Markers planned but no wording check or evidence rule.
- **Solution:** Capability status (PLANNED, SIMULATED-ONLY, HARDWARE-, PROVIDER-, CLOUD-DEPENDENT, DEFERRED, UNAVAILABLE) separate from test result; an IMPLEMENTED line must cite a passing test id with evidence; repo test enforces.
- **Where (components, DB, API, UI):** tests/repo, max_status.py; no table; no API; all docs
- **Acceptance tests:** T-SCL-55, T-SEC-41
- **External dependencies and risk:** None; marketing overclaim outside docs
