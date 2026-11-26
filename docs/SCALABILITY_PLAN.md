# Scalability plan

> **Status: DESIGN.** Generated on 2026-11-26 from the reviewed blueprint v2. Nothing described here is implemented or tested yet; every capability is PLANNED, SIMULATED-ONLY, HARDWARE-DEPENDENT, PROVIDER-DEPENDENT, CLOUD-DEPENDENT, DEFERRED or UNAVAILABLE until its named test passes.
> Phase(s): P8, P9, P11b. Where this document and [DECISIONS_LOG.md](DECISIONS_LOG.md) differ, the decision log wins (D-001).

## Contents

1. Design
2. Gap rows closed by this design
3. API operations
4. Data model
5. Acceptance rows
6. Decisions referenced

## 1. Design

**Status.** Estimates only. Tags: [L] list price or published figure (fetched 2026-11-25), [E] estimate, [M] measured (none yet). The source of truth will be docs/capacity/model.json with every number tagged; tables are generated, never hand-edited (D-105). No capacity or price claim before L4-A/B/C (P9, rented hosts). PC runs B1-B7 give slopes and regressions only; tenant-count tests never support a capacity claim.

**Assumptions**

| Input | Value | Tag |
|---|---|---|
| Per tenant at S10 / S100 / S1000 | 1.2 / 2.0 / 2.5 sites; 16 / 24 / 32 channels; per site 1.0 / 1.0 / 1.1 edges and 1.0 / 1.2 / 1.3 recorders | E |
| Forwarded, AI share | 60 % of connected; AI on 50 % of forwarded | E |
| Stream | sub-stream 512 kbps, 640x360, 10 fps; wire x1.08 | E |
| Viewers | 2 concurrent per tenant x 0.6 coincidence x 6 tiles; 10 viewer-hours/day | E |
| CPU detector | YOLOX-Tiny 416, OpenVINO, 2 threads: 34.2 ms f32 (pinned, default). 12.9 ms bf16 is a sensitivity row needing its own ai_evaluations variant | L, third-party host |
| AI host | 4 vCPU = 2 processes x 2 threads; 3 fps; decode + track 0.04 vCPU per camera; 60 % target load | E |
| GPU | T4 TensorRT FP16: 717 FPS batch 1, 1,143 batch 32; derate x0.40; FP16 is a separate, unevaluated variant | L / E |
| Media node, 8 vCPU | 300 publishers + 300 readers; placement fill 70 % (D-146); 50k packets/s | E until L4-A |
| Events | 8 per AI camera per day; images 275 KB; 15 s clip 0.98 MB; evidence 30 d; events 180 d | E |
| Spare, overhead | N+1, or +10 % above 10 nodes; 730 h/month; +15 % overhead | E |

Formulas: ingest = forwarded x kbps x 1.08. AI cameras per 4 vCPU node = 4 x 0.6 / (fps x latency x 2 + 0.04) = 9.79 at f32 (20.44 at bf16). Media nodes = ceil(max(forwarded / 210, (tiles + AI readers) / 210, pps / 50k)) plus spare.

**Results, recomputed with f32** [E]

| | S10 | S100 | S1000 |
|---|---|---|---|
| Sites / edges / recorders | 12 / 12 / 12 | 200 / 200 / 240 | 2,500 / 2,750 / 3,250 |
| Connected / forwarded / AI cameras | 160 / 96 / 48 | 2,400 / 1,440 / 720 | 32,000 / 19,200 / 9,600 |
| Ingest Mbps (TB/month) | 53 (17) | 796 (262) | 10,617 (3,488) |
| Peak tiles; egress Mbps (TB/month) | 72; 40 (4.5) | 720; 398 (45) | 7,200; 3,981 (454) |
| Media nodes at 70 % fill incl. AI readers (provisioned) | 1 (2) | 7 (8) | 92 (102) |
| Inferences per second | 144 | 2,160 | 28,800 |
| AI CPU nodes, f32 (provisioned) | 5 (6) | 74 (82) | 981 (1,080) |
| Superseded bf16 AI nodes | 4 | 40 | 517 |
| T4 GPUs: CPU decode / NVDEC / NVDEC + batch | 2 / 2 / 2 | 14 / 9 / 5 | 176 / 112 / 57 |
| Rolling buffer 60 min, all (AI only), GB | 22 (11) | 332 (166) | 4,424 (2,212) |
| Snapshots / clips at 30 d, GB | 3 / 11 | 48 / 169 | 634 / 2,256 |
| Events per day; DB rows per day | 384; 4.6k | 5,760; 69k | 76,800; 922k |
| Status writes/s, naive vs coalesced | 28 vs 4 | 421 vs 55 | 5,623 vs 736 |
| DB client connections | 29 direct | 71 direct | 200, PgBouncer 64 + 16 direct |

**Monthly cost, USD, hyperscaler US list class** (+15 % overhead; excludes tax, staff, discounts, SMS, email, TURN) [E]

| | S10 | S100 | S1000 |
|---|---|---|---|
| Earlier table, bf16 (superseded) | 1,839 | 13,760 | 133,651 |
| f32 AI correction only | 2,139 (22.28 per forwarded camera) | 20,053 (13.93) | 218,014 (11.35) |
| f32 + 70 % media fill | 2,139 (22.28) | 20,653 (14.34) | 227,307 (11.84) |
| Same, AI on T4 + NVDEC (unevaluated FP16) | 2,123 (22.11) | 12,340 (8.57) | 114,933 (5.99) |

S100 before overhead (f32 + fill): AI 10,685; egress 3,901; media 2,085; DB 625; control 589; SSD 67; objects 8. Per AI camera: CPU f32 13.31 vs T4 with CPU decode 6.40 and T4 + NVDEC 4.02, so under f32 the estimate favours GPU even with CPU decode (D-191). There is no CPU-vs-GPU order and no GPU purchase before L4-B. Unit costs [E]: continuous recording 30 d at 512 kbps = 166 GB = 4.15 USD (S3 Mumbai) or 2.49 (R2) plus PUTs; one 6-tile viewer-hour = 1.49 GB = 0.134 USD at US egress, 0.014 at a flat-rate VPS.

**Levers.** AI compute (motion gate, NVDEC + batching, per-module fps), viewer egress (provider class, stop hidden tiles, 2 sessions per viewer), bitrate and forwarding mode (sub-stream default, on-demand forwarding P10). Earlier sensitivity percentages are superseded until model.py regenerates them.

**Binding scale rules.** No load balancer or NAT in the media path; AI worker and media node share a zone; 60 s recording segments; status writes coalesced to changed rows; record paths only for buffer or continuous cameras; PgBouncer above 100 client connections; Valkey when outbox lag p95 > 2 s or > 8 API replicas; partitions at 30M rows; per-worker lease renewal above 200 updates/s (D-100, D-101).

## 2. Gap rows closed by this design (10)

Brief-B sections: 27. Full matrix: [GAP_MATRIX.md](delivery/GAP_MATRIX.md).

#### SCALE-B27.a: Capacity model for 10/100/1,000 tenants, sites, recorders, channels, streams

- **Status in first plan:** MISSING
- **Phase:** P0 full; refreshed P8, P9
- **Capability status:** PLANNED(P0)
- **Gap:** No model, scenario shape or benchmark tagging existed.
- **Solution:** docs/capacity/model.py: scenario dims per tenant (sites, recorders per site, channels, forwarded streams); every input tagged L, E or M with source and benchmark id; SCALABILITY_PLAN tables generated; M needs evidence file.
- **Where (components, DB, API, UI):** docs/capacity (model.py, model.json), tools/seed --profile volume; no table; no API; SCALABILITY_PLAN.md
- **Acceptance tests:** T-SCL-56, T-SCL-64, GOV-02
- **External dependencies and risk:** None; wrong assumptions (sensitivity table, benchmark ids, RK-09)

#### SCALE-B27.c: Bandwidth estimates: customer uplink, ingest and egress

- **Status in first plan:** MISSING
- **Phase:** P0 model; P5 full uplink check; P8 bandwidth test
- **Capability status:** PLANNED(P5)
- **Gap:** Only per-stream examples; no uplink check before forwarding.
- **Solution:** model.py computes ingest, egress peak and monthly TB and per-site uplink (E9 formula); onboarding runs a 10 s single TLS flow to ingest, 409 uplink_insufficient below 1.5x stream kbps (audited override); bandwidth test P8.
- **Where (components, DB, API, UI):** docs/capacity, edge diagnostics; edge_diagnostics kind=bandwidth, usage_metrics; PATCH /api/v1/cameras/{id}, /edge/v1/bandwidth-sink
- **Acceptance tests:** T-SCL-46, T-SCL-60, T-EDGE-20
- **External dependencies and risk:** Site uplink; long-haul TCP fails at >= 1 % loss until the SRT decision (P9)

#### SCALE-B27.d: Media gateway capacity

- **Status in first plan:** MISSING
- **Phase:** P4 model and budgets; P9 L4-A measure
- **Capability status:** CLOUD-DEPENDENT(P9)
- **Gap:** No per-node figure, hook budget or node formula.
- **Solution:** Planning cap 300 publishers + 300 readers per 8 vCPU tagged E until L4-A; hook p99 <= 10 ms caps max_publishers <= 10 s/(2 x p99); nodes = ceil(max(fwd/210, (tiles+ai)/210, pps/50k)) plus one failed node.
- **Where (components, DB, API, UI):** media_nodes, placement, docs/capacity; media.media_nodes budgets, capacity_source; GET /admin/v1/capacity; admin capacity page
- **Acceptance tests:** T-SCL-60, T-SCL-61, T-SCL-62, T-SCL-70, CAP-03
- **External dependencies and risk:** Rented node; real cap may be lower than the estimate (RK-09)

#### SCALE-B27.l: Runtime capacity enforcement and placement

- **Status in first plan:** MISSING
- **Phase:** P4 completion (G4-full); P8 drain and page
- **Capability status:** PLANNED(P4)
- **Gap:** Assignment existed without budgets or a no-capacity state.
- **Solution:** Placement in one locked transaction: same region, active, report < 20 s, below 70 % of max_publishers, max_readers, ingress, egress and disk (one reader reserved for AI); rehome to 90 % flagged; none = pending(no_capacity).
- **Where (components, DB, API, UI):** streams assignment service; media.media_nodes, stream_assignments; GET /admin/v1/capacity, PATCH /admin/v1/media-nodes/{node_id}; camera reason text
- **Acceptance tests:** T-SCL-57, T-MEDIA-20, MED-07
- **External dependencies and risk:** None; counter races avoided by a single locked transaction

#### SCALE-B27.e: AI worker throughput and GPU requirements

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P0 bench; P6 PC; P9 L4-B; P10 NVDEC
- **Capability status:** CLOUD-DEPENDENT(P9)
- **Gap:** Only a capacity_units formula and bench script; earlier figures assumed bf16.
- **Solution:** Model defaults to pinned f32 latency 34.2 ms, bf16 a sensitivity row needing its own ai_evaluations variant; P0-4 and B4 on synthetic frames; no CPU-before-GPU order or GPU purchase until L4-B; NVDEC batching P10.
- **Where (components, DB, API, UI):** ai-engine bench, scheduler, docs/capacity; catalog.ai_evaluations; no API; admin /ai usage
- **Acceptance tests:** T-SCL-63, T-SCL-71, T-AI-36, T-AI-44, CAP-04
- **External dependencies and risk:** AMX CPU and GPU hosts; AI cost about 2x under f32 (RK-52)

#### SCALE-B27.f: Storage estimates: snapshots, clips, buffer, continuous; buffer scope

- **Status in first plan:** MISSING
- **Phase:** P0 model; P7 buffer; P10 continuous
- **Capability status:** PLANNED(P7)
- **Gap:** No estimates; record on every path buffered cameras that need no clips.
- **Solution:** model.py rows for snapshots, 21 s clips, buffer and continuous GB per camera-day; record=false by default, explicit record path only for rec_mode buffer or continuous (F17 at WP 7.5 start); buffer 10-60 min feeds max_disk_gb.
- **Where (components, DB, API, UI):** docs/capacity, media agent; stream_assignments.rec_mode, media_nodes.max_disk_gb; agent sync rec field; recording estimate (P10)
- **Acceptance tests:** T-SCL-35, T-SCL-36, T-SCL-66, EVD-01
- **External dependencies and risk:** Managed S3; hot-add may drop publishers at 300 paths (RK-16)

#### SCALE-B27.g: Database rows, IOPS, connections, pooling and control-plane write load

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P4 core; P6 AI; P11b pooler and partitions (● core gate of this phase)
- **Capability status:** PLANNED(P4)
- **Gap:** Pool notes only; 5 s per-stream upserts would reach thousands of writes/s at S1000.
- **Solution:** Agent posts 5 s but DB writes one node row plus changed or > 60 s old streams; AI runtime row on change or 60 s; batched usage writes; PgBouncer transaction mode above 100 clients (P11b); events partition at 30M rows.
- **Where (components, DB, API, UI):** internal API, stream_runtime writer, backend db; stream_runtime, ai_camera_runtime; POST /internal/v1/media/nodes/{id}/status; no UI
- **Acceptance tests:** T-SCL-64, T-SCL-72, CAP-05
- **External dependencies and risk:** Managed PG; session SET leaks under pooling (set_config local only, RK-42)

#### SCALE-B27.h: Concurrent viewers and WebSocket and SSE connections

- **Status in first plan:** MISSING
- **Phase:** P4 limits; P8 storm test; P11b L4-D
- **Capability status:** PLANNED(P8); CLOUD-DEPENDENT(P11b)
- **Gap:** No viewer, WS or SSE numbers or storm control.
- **Solution:** Model gives peak tiles, edge WS and SSE per scenario; per-process limits for SSE and WS; full-jitter reconnect avoids storms; maxReaders 64 per path, 2 sessions per viewer session; grid caps; B6 storm test; L4-D in P11b.
- **Where (components, DB, API, UI):** gateway, realtime, media agent; viewer_sessions; GET /api/v1/realtime/stream, /edge/v1/ws, viewer-sessions; /live grid caps
- **Acceptance tests:** T-SCL-61, T-SCL-65, T-SCL-73, T-MEDIA-09
- **External dependencies and risk:** Two-region viewers (P11b); ES256 signing burst during reconnect storms

#### SCALE-B27.i: Cloud cost estimates with explicit price classes and levers

- **Status in first plan:** MISSING
- **Phase:** P0 full; P9 refresh
- **Capability status:** PLANNED(P0)
- **Gap:** No cost work existed.
- **Solution:** model.py prices 3 provider classes per scenario and per forwarded camera, tornado and levers (AI compute, egress class, bitrate, forwarding); regenerated after f32 fix; refreshed with quotes in P9; no price claim before L4-A/B.
- **Where (components, DB, API, UI):** docs/capacity; platform.cost_rates (P8); no API; SCALABILITY_PLAN.md
- **Acceptance tests:** T-SCL-56
- **External dependencies and risk:** Provider quotes; prices volatile, egress and idle GPU dominate (RK-41)

#### SCALE-B27.k: No capacity claims from tenant-count tests alone

- **Status in first plan:** COVERED
- **Phase:** P8 completion
- **Capability status:** PLANNED(P8)
- **Gap:** None; report header enforced by test.
- **Solution:** The 1,000-tenant run is data volume plus EXPLAIN only, with a report header saying so asserted by test; capacity is claimed only from L4 runs whose results replace estimates.
- **Where (components, DB, API, UI):** tests/load; volume seed; no API; no UI
- **Acceptance tests:** T-SCL-64, CAP-02
- **External dependencies and risk:** None; misquoting PC numbers as capacity

## 3. API operations (0)

No operation area is owned by this document; see [API_SPECIFICATION.md](API_SPECIFICATION.md).

## 4. Data model (0 tables)

No table is owned by this document; see [DATABASE_SCHEMA.md](DATABASE_SCHEMA.md).

## 5. Acceptance rows (7)

| Id | Title | Phase | Level | Here (stand-in) | Best status here | Pass criterion | Evidence artefact | Covers |
|---|---|---|---|---|---|---|---|---|
| CAP-01 | PC benchmarks B1-B4, B7 (slopes, never capacity) | P0, P4, P6, P7, P8 | L1 bench | partial. One heavy job, browser closed | PARTIAL (slopes only) | B1 1-8 publishers and B2 1-16 readers: slope and R2; B3 through-MediaMTX restart of 50 publishers all ready <=30 s with hook p99 <=25 ms (PC L1); B4 p50/p95/p99 (f32), RSS, 10 min sustained, 1/2/4 streams at 3 fps; B7 extract p95, bytes/s, purge; report text holds no capacity number; registry shows only these values | docs/evidence/bench/B*.json | T-SCL-60, T-SCL-61, T-SCL-62, T-SCL-63, T-SCL-66, T-AI-36; B27 |
| CAP-02 | 1000-tenant data volume (B5) and connection storm (B6) | P8 completion | L1 scale | partial. Generated rows, loopback sockets | PARTIAL | List, usage, lifecycle queries as runtime roles use expected index, <300 buffers/page; S100 write mix 10 min p95 saved, labelled data-volume only; 200 WS + 100 SSE, RSS per connection, reconnect all <=90 s, 0 epoch conflicts; no concurrency claim | EXPLAIN set, B5/B6 JSON | T-SAAS-34, T-SCL-64, T-SCL-65; B1.4, B27 |
| CAP-03 | L4-A media node | P9 | L4 | no. Rented hosts | AWAITING-CLOUD | 50 to 600 publishers, 0.5/1/2 readers; stop at CPU 70 %, loss 0.5 %, join p95 3 s, hook p99 10 ms; restart of 300 publishers all ready <=30 s; last good step x0.7 becomes the cap, also bounded by 10 s/(2 x p99_hook), capacity_source=measured | L4-A JSON | T-SCL-70, T-MEDIA-09 (500 viewers); B26.L4, B27.d |
| CAP-04 | L4-B AI throughput | P9; P11b | L4 | no. Needs AMX CPU, T4, L4 hosts | AWAITING-CLOUD | Cameras per host at 3 and 5 fps with frame age p95 <=1 s for CPU and GPU (CPU decode, NVDEC), f32 default (bf16/int8 only as own evaluated variants), takeover included; no CPU/GPU order before this | L4-B JSON | T-SCL-71, T-AI-44; B27.e |
| CAP-05 | L4-C database | P9 | L4 | no. Rented host | AWAITING-CLOUD | S1000 write mix 30 min p95 <=20 ms, RLS suite green through PgBouncer, failover recorded | L4-C JSON | T-SCL-72; B27.g |
| CAP-06 | L4-D remote viewers | P11b | L4 | no. Two regions | AWAITING-CLOUD | Join p95 and freeze ratio at 0/0.5/1 % loss from two regions; GB per viewer-hour measured | L4-D JSON | T-SCL-73; B27.h |
| CAP-07 | L4-E 72 h fleet with isolation under load | P11b | L4 | no. Budgeted fleet | AWAITING-CLOUD | 100 tenants, 1,000 streams, 500 AI cameras, hourly chaos, isolation suite green during load, 30 % headroom, node loss rehome p95 <=120 s from kill (<=30 s from down decision), storage growth within 10 % of model | L4-E report | T-SCL-74; B26.L4, B27 |

## Decisions referenced in this document

Full text from the decision log, which is authoritative.

- **D-001 Precedence** (P0): Order: owner brief B, lead rulings L1-L17, this log, area annexes, critic section 6, earlier designs, research, original plan. Where an annex, table, endpoint list or test text differs from this log, this log wins; use the alias list. *Why:* One source of truth for the merge. *Replaces:* All area decision lists as separate authorities.
- **D-100 Scale triggers** (P11b): Valkey when outbox lag p95 > 2 s or API replicas > 8. events partition at 30M rows. Segment manifests at 30M rows. Per-worker lease renewal above 200 lease updates/s. None earlier. *Why:* L12; measured triggers. *Replaces:* from scale-D15.
- **D-101 DB pooling** (P11b): Direct pools up to 100 client connections; then PgBouncer transaction mode with LISTEN, advisory locks and migrations direct. Tenant context only via set_config(...,true). *Why:* Transaction pooling has no SET or LISTEN. *Replaces:* from scale-D7.
- **D-105 Capacity model** (P0, P9): Every number in docs/capacity/model.json is tagged L (list), E (estimate) or M (measured); SCALABILITY_PLAN tables are generated. Node cap 300 publishers + 300 readers (WHEP+HLS+AI) per 8 vCPU is an estimate until L4-A; max_publishers is also bounded by 10 s / (2 x p99_hook). AI inputs default to the pinned f32 latency (34.2 ms); bf16 is a sensitivity row needing its own ai_evaluations variant; processes per host are stated. *Why:* Brief B 27; no MediaMTX benchmark exists. *Replaces:* from scale-D1, scale-D2.
- **D-146 Placement and reader limits** (P4): Same region, active, report < 20 s, least loaded, sticky. Placement checks max_publishers, max_readers (WHEP+HLS+AI), max_ingress_kbps, max_egress_kbps and max_disk_gb (buffer + continuous spool) in the locked transaction, each at 70 %, reserving one reader when ai_enabled; rehome may fill to 90 % (failover flag on the capacity page). None = pending(no_capacity). Model nodes = ceil(max(fwd/(300x0.7), (tiles+ai_readers)/(300x0.7), pps/50k)) with one node failed. maxReaders 64 per path and 2 sessions per vs; more viewers of one camera unsupported until read replicas (P11b). *Why:* Documented limits, not claims. *Replaces:* Closes scale-C10; from scale R6.
- **D-191 AI hosting order** (P10): No CPU-before-GPU order until L4-B; under f32 the estimate favours GPU even with CPU decode. bf16/int8 are P10 evaluated variants. No GPU purchase before L4-B. *Why:* f32 pin changes the per-camera cost estimate. *Replaces:* Closes scale-C7; from scale-D6.
