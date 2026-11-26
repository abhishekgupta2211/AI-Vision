# AI processing design

> **Status: DESIGN.** Generated on 2026-11-26 from the reviewed blueprint v2. Nothing described here is implemented or tested yet; every capability is PLANNED, SIMULATED-ONLY, HARDWARE-DEPENDENT, PROVIDER-DEPENDENT, CLOUD-DEPENDENT, DEFERRED or UNAVAILABLE until its named test passes.
> Phase(s): P6, P8. Where this document and [DECISIONS_LOG.md](DECISIONS_LOG.md) differ, the decision log wins (D-001).

## Contents

1. Design
2. Gap rows closed by this design
3. API operations
4. Data model
5. Acceptance rows
6. Decisions referenced

## 1. Design

**Status.** Design only. P6 core: person_detection 1.0.0 (presence) and restricted_zone_intrusion 1.0.0 (intrusion), released through WP 6.5b with accuracy and latency evaluation rows (`aiv ai release`). Inference is real; the video source is SIMULATED (mock NVR + licensed clips). CPU only, 1-2 cameras, N < 20 = INDICATIVE, no accuracy wording in the UI before P9.

**Module registry, all 12.** Benchmark cells read "not measured yet" until an ai_evaluations row exists (D-188).

| # | Module | Planned model | Input, fps min/rec | Compute | Status now -> target |
|---|---|---|---|---|---|
| 1 | Person Detection | YOLOX-Tiny 416, f32 | 416, 2/3 | CPU | PLANNED -> available P6 core |
| 2 | Helmet | own fine-tune, no weights yet | 640, 1/2 | GPU preferred | PLANNED(P10) |
| 3 | Safety Vest | own fine-tune | 640, 1/2 | GPU | PLANNED(P10) |
| 4 | Fire | own fine-tune YOLOX-S | 640, 1/2 | GPU | UNAVAILABLE: life-safety, no validated model |
| 5 | Smoke | same | 640, 1/2 | GPU | UNAVAILABLE |
| 6 | Restricted Zone Intrusion | Tiny + zone | 416, 2/3 (entry/exit 3/5) | CPU | intrusion P6 core; entry/exit 1.1.0 P6 completion |
| 7 | Vehicle | Tiny, vehicle classes | 416, 5/8 | CPU, about 2x person | PLANNED(P10) |
| 8 | Crowd | YOLOX-S 640, download needs approval | 640, 1/2 | GPU preferred | PLANNED(P10) |
| 9 | Loitering | Tiny + long tracking | 416, 1/2 | CPU | PLANNED(P10) |
| 10 | Fall | YOLOX-Pose tiny candidate | 416, 5/8 | CPU or GPU | UNAVAILABLE |
| 11 | PPE Compliance | helmet + vest | 640, 1/2 | GPU | PLANNED(P10) |
| 12 | Line Crossing | Tiny + tracking | 416, 3/5, source >= 5 fps | CPU | P6 completion only if its L1 gate passes (>= 8 ground-truth crossings), else PLANNED |

YOLOX code and weights are Apache-2.0; COCO image lineage awaits counsel; the first-party weight hash must equal the pinned value (D-173). `available` needs a released version; released needs an accuracy row, a latency row and a worker evaluator (CHECK + test). Planned and unavailable cards have no controls; API 409 module_not_available. Activation needs ai.manage, scope all and an ai_use consent row (D-185). Non-biometric by design: detect and keypoint tasks only, no embeddings, per-camera unlinkable track ids (D-184).

**Zone and rule data path**
1. Editor at /cameras/[id]/ai over live video or a zone_reference snapshot (<= 15 min old, same stream signature).
2. SVG viewBox 1000 x 1000/DAR; points saved as 0..1 of the coded frame, 5 decimals, origin top-left (D-174, D-175).
3. PUT /cameras/{id}/ai-layout with If-Match validates (3-32 points, area >= .0005, line >= .05, <= 10 zones, <= 20 rules), replaces configurations, zones and rules in one transaction, bumps ai_config_version and writes an immutable ai_config_revisions row (D-168, D-176).
4. The worker sends config_version on each 10 s renew and gets AiCameraBundleV1 only when newer; applied at a frame boundary, target <= 12 s; UI shows "saved vN, applied vM".
5. Events carry config_version and are accepted if triggered_at <= superseded_at + 30 s (D-186).
6. Stream change: size change within 2 % DAR = rescaled; DAR > 2 % = review, keeps running, events flagged; channel or rotation change = invalid, rules paused (D-179). Line side test uses shared TS/Python vectors (D-177).

```mermaid
flowchart LR
  MTX["MediaMTX private RTSP, ai ticket"] --> DEC["Decode, 1 thread per camera"]
  DEC --> SMP["Sampler 1-10 fps, default 3"]
  SMP --> MB["Mailbox size 1, drop older than 2 s"]
  MB --> DRR["Fair queue: tenant, then camera"]
  DRR --> INF["YOLOX-Tiny 416 f32, OpenVINO or ORT"]
  INF --> TRK["Tracker, per-camera ids"]
  TRK --> RUL["Zone FSM, line crossing"]
  RUL --> EP["Episode FSM, cooldown, dedupe"]
  EP --> SP["Spool 500 MB or 24 h"]
  SP -->|"lease token + fence"| API["Internal API"]
  API --> EVT[("events + outbox")]
  API --> SNP["Snapshot via evidence slot"]
  EVT --> NOT["Notifications, SSE"]
  INF -.->|"hash or golden test fails"| MI["model_invalid, no leases"]
  DRR -.->|"overload 10 s"| BP["lower fps, then release lease: waiting_capacity"]
  SP -.->|"5xx or transport error"| OG["continue up to 15 min"]
  SP -.->|"409 fence lost"| ST["stop, new owner adopts within 85 s"]
```

**Failure handling and capacity.** Model load = sha256 + 20 warm-ups + golden IoU > .9, else model_invalid and no leases. Dedupe: source_key unique, same rule +-5 s, cooldown, storm guard 60 events/h. A config change closes open episodes (config_changed). A 4 vCPU host runs 2 processes x 2 threads; admission units = floor(min(0.6 / p95_infer, (vCPU x 0.6 - decode_cpu_sum) / cpu_per_inference)); at 34.2 ms f32 that is about 17 inferences/s, about 5 cameras at 3 fps per process (estimate). Overload for 10 s: fps x 0.8 down to the module minimum; still over after 60 s: release the newest lease, waiting_capacity, platform alert.

**Leases (D-180).** TTL 30 s, renew + keep-alive every 10 s; on transport error or 5xx continue up to 15 min; on 409 stop. After recovery: 45 s exclusive renewal, orphan close suspended until 90 s after recovery; adopt window 85 s; orphans close at 90 s (worker_lost). Same az first, another az after 30 s. Disabling a worker denylists its ai ticket and kicks (D-028).

**Model updates (D-182).** P6: one seeded full rollout plus rollback to the previous model at next renew. Shadow and canary DEFERRED(P10); bf16 and int8 are separately evaluated variants. Metrics carry no tenant label; per-tenant meters come from /ai/runtime counters.

**Real-inference gate (D-193).** RTSP -> edge -> cloud -> worker; checks inference counters, model sha256 and provenance; empty scene gives 0 events; zeroed weights make the worker refuse. Fake detectors live only in tests/support.

## 2. Gap rows closed by this design (11)

Brief-B sections: 13. Full matrix: [GAP_MATRIX.md](delivery/GAP_MATRIX.md).

#### AI-B13.1+B13.13: AI pipeline from ingest to notification, with real inference in final acceptance

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P6 core (● core gate of this phase)
- **Capability status:** SIMULATED-ONLY(P6); HARDWARE-DEPENDENT(P9)
- **Gap:** Stages designed; no guard against a fake detector in final acceptance
- **Solution:** Full RTSP > edge > cloud > worker path; provenance (model sha, counters) on every event; fake detector only in tests/support; empty-scene control 0 events, zeroed-weights worker refuses; result.json inference=real
- **Where (components, DB, API, UI):** ai-engine, backend, media agent; events.model_version_id, details.provenance; POST /internal/v1/ai/events; EventDetail provenance panel
- **Acceptance tests:** AC-12 (T-SCL-12, T-AI-25, T-AI-26, T-MEDIA-03)
- **External dependencies and risk:** None; the source stays a licensed clip, so status caps at PASS-SIMULATED

#### AI-B13.2+B13.3: Processing FPS, frame sampling, queues, back-pressure and frame dropping

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P6 core (● core gate of this phase)
- **Capability status:** PLANNED(P6)
- **Gap:** Fixed default 3 fps; no stale-age drop or load-shed policy
- **Solution:** Camera fps = max of active configs (1-10), module min, capacity clamp; capture-time token sampler; mailbox drops frames older than 2 s; shed lowers to module min, then releases the newest lease (waiting_capacity)
- **Where (components, DB, API, UI):** worker sampler, mailbox; ai_configurations.sampling_fps, ai_camera_runtime fps_actual, state; POST /internal/v1/ai/runtime; AiStatusChip
- **Acceptance tests:** AIM-10 (T-AI-28, T-AI-29, T-AI-30)
- **External dependencies and risk:** None; asymmetric recover rate avoids oscillation

#### AI-B13.4: Worker concurrency and horizontal scaling

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P6 core; P11b (worker-level lease) (● core gate of this phase)
- **Capability status:** PLANNED(P6); CLOUD-DEPENDENT(P11b)
- **Gap:** Single-worker design; no worker inventory, fairness or drain
- **Solution:** platform.ai_workers with capacity, devices, models_ready, state; fair sticky claim joined on tenant home_region = worker region, same az first, other az after 30 s; per-camera leases with batch renew; worker lease above 200/s
- **Where (components, DB, API, UI):** worker, internal API, admin; platform.ai_workers, app.ai_camera_leases; POST /internal/v1/ai/workers/register, /leases/claim; /admin/v1/ai-workers
- **Acceptance tests:** AIM-11, ISO-17, CAP-04 (T-AI-30, T-AI-31, T-AI-44)
- **External dependencies and risk:** Multi-node hosts for L4; multi-worker scale not claimed until P11b

#### AI-B13.5: Model loading and warm-up

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P6 core (● core gate of this phase)
- **Capability status:** PLANNED(P6)
- **Gap:** Hash check only; no compile, warm-up or golden check
- **Solution:** sha256 check on every start, compile, 20 warm-ups, golden detection assert; failure gives no leases, state model_invalid and a metric
- **Where (components, DB, API, UI):** worker model_store; platform.ai_workers models_ready, state; GET /internal/v1/ai/models/manifest; admin worker detail
- **Acceptance tests:** AIM-02 (T-AI-04, T-AI-34)
- **External dependencies and risk:** None; cold-start time is measured

#### AI-B13.6: GPU/CPU selection and batching

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P6 completion; P9 (L4-B); P10 (variants)
- **Capability status:** PLANNED(P6); CLOUD-DEPENDENT(P9)
- **Gap:** Config flag only; precision defaults differ per host
- **Solution:** Measured auto-select between OpenVINO and ORT, precision pinned f32; bf16/int8 only as separately evaluated variants (P10); GPU batch 4-8 with 15 ms wait; no CPU-before-GPU order or GPU purchase before L4-B
- **Where (components, DB, API, UI):** worker detect/factory; catalog.ai_evaluations runtime; admin worker detail; docs/capacity/model.json
- **Acceptance tests:** AIM-02, CAP-04 (T-AI-35, T-AI-34, T-AI-44)
- **External dependencies and risk:** Rented GPU host; bf16 on AMX hosts changes scores

#### AI-B13.7: Event deduplication and cooldown

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P6 core (● core gate of this phase)
- **Capability status:** PLANNED(P6)
- **Gap:** Cooldown kept in memory and lost on worker takeover
- **Solution:** Claim returns resume[] restoring cooldown and adopting the open event; source_key unique, same rule +-5 s merge, engine merge gap, cooldown; storm guard 60/h per camera and rule
- **Where (components, DB, API, UI):** worker, jobs ai_claim; app.events source_key, rule_id; POST /internal/v1/ai/leases/claim
- **Acceptance tests:** AIM-11 (T-AI-31)
- **External dependencies and risk:** None material

#### AI-B13.8: Worker failure handling and fencing

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P6 core (● core gate of this phase)
- **Capability status:** PLANNED(P6)
- **Gap:** Open events never closed when a worker died; an internal API outage stopped all AI within 30 s
- **Solution:** Lease TTL 30 s, renew 10 s; fence on events (advanced fence: triggered_at <= lx + 5 s); offline grace 15 min on 5xx; 45 s exclusive renewal after recovery; adopt 85 s; orphans close at 90 s as worker_lost
- **Where (components, DB, API, UI):** worker, jobs ai.close_orphans; events.end_reason, lease_fence; PATCH /internal/v1/ai/events/{id}, /internal/v1/ai/leases/renew; EventDetail
- **Acceptance tests:** AIM-11 (T-AI-31, T-AI-32, T-AI-33, T-AI-45)
- **External dependencies and risk:** None; a crash leaves a detection gap of up to 35 s, documented

#### AI-B13.9: Model update strategy

- **Status in first plan:** MISSING
- **Phase:** P6 completion (rollback); P10 (shadow, canary)
- **Capability status:** PLANNED(P6); DEFERRED(P10)
- **Gap:** No rollout or rollback model
- **Solution:** platform.ai_rollouts resolved in ai_claim; P6 has one seeded full row plus rollback-to-previous (workers pick it up on next renew); shadow and canary with gates and auto-rollback DEFERRED(P10) until >= 20 real cameras
- **Where (components, DB, API, UI):** platform, internal API, worker; platform.ai_rollouts; GET /admin/v1/ai-rollouts, POST /admin/v1/ai-rollouts/{id}/rollback
- **Acceptance tests:** AIM-12 (T-AI-40)
- **External dependencies and risk:** Real cameras for canary evidence; two model sessions need extra RAM

#### AI-B13.10: AI processing metrics and per-tenant usage

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P6 completion
- **Capability status:** PLANNED(P6)
- **Gap:** Worker metrics listed; only ai_camera_seconds per tenant
- **Solution:** Prometheus metric set; meters ai_camera_seconds, ai_frames, ai_infer_ms, ai_cpu_ms, ai_gpu_ms with (lease,seq) idempotency; runtime row written only on change or 60 s; GPU meter n/a without source
- **Where (components, DB, API, UI):** worker, usage jobs; billing.usage_metrics, ai_camera_runtime.counters; POST /internal/v1/ai/runtime, GET /admin/v1/usage; /usage
- **Acceptance tests:** BIL-06 (T-AI-42, T-SAAS-28)
- **External dependencies and risk:** None; shared batch time is attributed proportionally

#### AI-B13.11+B13.F: Accuracy evaluation on labelled clips and on real cameras

- **Status in first plan:** MISSING
- **Phase:** P6 core (WP 6.5b); P9 (field) (● core gate of this phase)
- **Capability status:** SIMULATED-ONLY(P6); HARDWARE-DEPENDENT(P9)
- **Gap:** Golden regression only; no labels, precision/recall, false-alarm rate or field protocol
- **Solution:** WP 6.5b: blind labels by agent B (hash committed before inference), dev/sealed split, event and box P/R with Wilson CI, FA/h, INDICATIVE if N < 20; field run >= 24 camera-hours, >= 3 scenes, consent (L2)
- **Where (components, DB, API, UI):** ai-engine eval, docs/evidence/eval; catalog.ai_evaluations kind accuracy, validation_level; POST /admin/v1/ai-evaluations
- **Acceptance tests:** AIM-09a, AIM-13 (T-AI-37, T-AI-38, T-AI-43)
- **External dependencies and risk:** Extra CC BY clips and consented field footage; small N gives wide intervals

#### AI-B11/13.N: Non-biometric AI policy

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P6 completion
- **Capability status:** PLANNED(P6)
- **Gap:** Written posture only; nothing enforced in schema or CI
- **Solution:** Model task CHECK (detect, keypoint), no embedding fields, dependency denylist, track ids unlinkable across cameras, no person search; regulatory_class per module; ai_use attestation with critical-infrastructure flag
- **Where (components, DB, API, UI):** catalog, contracts, CI, web; catalog.ai_models.task, ai_modules.regulatory_class, consent_records kind ai_use; POST /api/v1/ai/modules/{key}/activate
- **Acceptance tests:** AIM-03 (T-AI-41, T-AI-07)
- **External dependencies and risk:** Legal review; customer use can change the legal category

## 3. API operations (28)

Areas: ai, internal-ai. ● = core. Full fields are in [API_SPECIFICATION.md](API_SPECIFICATION.md).

| Operation | Permission | Phase | Core | Summary |
|---|---|---|---|---|
| `PATCH /api/v1/ai-rules/{rule_id}` | ai.manage | P6 |  | Quick toggle; bumps config_version |
| `POST /api/v1/ai/configurations/{ai_config_id}/{activate\|pause}` | ai.manage | P6 | ● | Start (reserves ai.cameras.max) or pause [x-profile: pause protect] |
| `GET,PUT /api/v1/ai/module-defaults/{module_key}` | ai.read \| ai.manage | P6 |  | Tenant or site defaults (tenant row needs scope all) |
| `GET /api/v1/ai/modules` | ai.read | P6 | ● | 12 modules with tenant status |
| `GET /api/v1/ai/modules/{module_key}` | ai.read | P6 | ● | Detail, schemas (available only), evidence |
| `POST /api/v1/ai/modules/{module_key}/{activate\|deactivate}` | ai.manage + scope all | P6 | ● | Tenant-wide activate (attestation) or deactivate [x-profile: deactivate protect] |
| `GET /api/v1/ai/quality` | ai.read | P7 |  | False-positive ratios and suggestions from the tenant's own event_actions (never auto-applied; not platform.ai_quality_daily) |
| `GET /api/v1/ai/status` | ai.read | P6 | ● | AI status per visible camera |
| `GET /api/v1/cameras/{camera_id}/ai` | ai.read | P6 | ● | Full layout, versions, suitability, runtime |
| `GET /api/v1/cameras/{camera_id}/ai-effective/{module_key}` | ai.read | P6 |  | Effective value with source |
| `DELETE /api/v1/cameras/{camera_id}/ai-effective/{module_key}/overrides/{param_key}` | ai.manage | P6 |  | Remove camera override; new revision |
| `PUT /api/v1/cameras/{camera_id}/ai-layout` | ai.manage | P6 | ● | Atomic replace of configurations, zones, rules |
| `POST /api/v1/cameras/{camera_id}/ai/geometry-confirm` | ai.manage | P6 |  | Accept zones on changed stream |
| `GET /api/v1/cameras/{camera_id}/ai/revisions` | ai.read | P6 |  | Revision list |
| `GET /api/v1/cameras/{camera_id}/ai/revisions/{version}` | ai.read \| event.read | P6 | ● | Immutable bundle; event.read gets zones and rules only |
| `POST /api/v1/cameras/{camera_id}/ai/revisions/{version}/restore` | ai.manage | P6 |  | Re-apply as new version |
| `POST /internal/v1/ai/events` | @service + lease (ai) | P6 | ● | Submit event; fence rule D-186 (advanced fence: triggered_at <= lx+5 s); snapshots via /internal/v1/evidence/slots |
| `PATCH /internal/v1/ai/events/{event_id}` | @service + lease (ai) | P6 | ● | Update, keep-alive or close |
| `POST /internal/v1/ai/frames/claim` | @service ai_worker | P6 | ● | Claim manual and reference frames; lease only; tenant home_region = worker region |
| `POST /internal/v1/ai/frames/{snapshot_id}/{complete\|fail}` | @service + lease (ai or frame) | P6 | ● | Finish any snapshot (event, manual, reference); magic check, store checksum = declared sha256 |
| `POST /internal/v1/ai/leases/claim` | @service ai_worker | P6 | ● | Fair, sticky claim with resume; tenant home_region = worker region; same az first, other az after 30 s unclaimed |
| `POST /internal/v1/ai/leases/release` | @service + lease (ai) | P6 | ● | Release leases |
| `POST /internal/v1/ai/leases/renew` | @service + lease (ai) | P6 | ● | Batch renew; new bundle or ticket when due |
| `GET /internal/v1/ai/models/manifest` | @service ai_worker | P6 | ● | Approved model versions needed |
| `GET /internal/v1/ai/models/{model_version_id}/artifact` | @service ai_worker | P6 | ● | Short-lived artifact URL |
| `POST /internal/v1/ai/runtime` | @service + lease (ai) | P6 | ● | Per-camera truth and cumulative meters, 15 s; runtime row written on change or 60 s |
| `POST /internal/v1/ai/shadow-reports` | @service ai_worker | P10 |  | DEFERRED(P10): shadow agreement statistics |
| `POST /internal/v1/ai/workers/register` | @service ai_worker | P6 | ● | Register worker, devices, models; region and az come from the service account |

## 4. Data model (16 tables)

Full columns, keys and policies are in [DATABASE_SCHEMA.md](DATABASE_SCHEMA.md).

| Table | Migration | Phase | Purpose | RLS / erasure |
|---|---|---|---|---|
| `app.ai_camera_leases` | 0011; 0026 | P6 core; worker_session column P11b (0026) | Fenced camera ownership by a worker | T+D +E |
| `app.ai_camera_runtime` | 0011 | P6 core | Latest worker report per camera | T +E |
| `app.ai_config_revisions` | 0011 | P6 core | Immutable bundle per camera config version | T (INSERT, SELECT; UPDATE superseded_at only)+D(SELECT, named columns) +E |
| `app.ai_configurations` | 0011 | P6 core | Camera-level processing settings per module; NULL = inherit | T+D(SELECT, named columns) +E |
| `app.ai_module_defaults` | 0011 | P6 core | Tenant and site default AI parameters | T+D(SELECT, named columns) +E |
| `app.ai_rules` | 0011 | P6 core | One evaluable rule; target of events.rule_id | T+D(SELECT, named columns) +E |
| `app.ai_zones` | 0011 | P6 core | Named polygon or line of a camera | T+D(SELECT, named columns) +E |
| `app.tenant_ai_modules` | 0011 | P6 core | Tenant activation of a module | T+D(SELECT, named columns) +E |
| `catalog.ai_evaluations` | 0011 | P6 core | Latency, accuracy and field results | G (no customer data) |
| `catalog.ai_model_versions` | 0011 | P6 core | Immutable weights pinned by sha256 | G |
| `catalog.ai_models` | 0011 | P6 core | Model family, licence and dataset lineage | G |
| `catalog.ai_module_versions` | 0011 | P6 core | Versioned behaviour, schema and evidence links of a module | G |
| `catalog.ai_modules` | 0011 | P6 core | 12 customer modules and global availability | G (platform write) |
| `platform.ai_quality_daily` | 0024 | P10 (DEFERRED with shadow/canary) | Counts per module and model version for canary gates | P+D (counts only); erasure delete via purge_step |
| `platform.ai_rollouts` | 0011 | P6 core (1 seeded full row + rollback-to-previous); shadow/canary DEFERRED(P10) | Which model version serves a capability | P+D (read by jobs.ai_claim) |
| `platform.ai_workers` | 0011; 0026 lease cols | P6 core | Worker inventory, capacity and lease liveness | P+D |

## 5. Acceptance rows (8)

| Id | Title | Phase | Level | Here (stand-in) | Best status here | Pass criterion | Evidence artefact | Covers |
|---|---|---|---|---|---|---|---|---|
| AIM-01 | 12-module registry, evidence gate, no fake controls | P6 core | L1 contract, db, e2e | yes. No stand-in | PASS-LOCAL | 12 keys; released version has an evaluator and vice versa; status matrix as tabled, downgrade pauses rows; released/available without evaluation ids violates CHECK, admin 409 evidence_missing; 10 non-available modules at G6-core (9 if line_crossing released), counted from the registry seed, give 409/422 on activate, layout, rule, ingest; 0 interactive controls on their cards | report, DOM scan | T-AI-01, T-AI-02, T-AI-03, T-AI-06, T-SCL-39, T-FE-18; B11 |
| AIM-02 | Model integrity, parity, device selection | P6 core | L1 ai | partial. No GPU | PASS-LOCAL; GPU AWAITING-HARDWARE | Flipped byte or wrong size = model_invalid, 0 leases, metric; OV vs ORT IoU >0.95 and score delta <0.02 on golden frames, f32 reported; auto picks lowest p95 with parity; absent GPU falls back with reason | parity JSON | T-AI-04, T-AI-34, T-AI-35; B11, B13 |
| AIM-03 | Licence, non-biometric, activation, jurisdiction gates | P6 | L1 repo, integration | yes. No stand-in | PASS-LOCAL (counsel AWAITING-OWNER) | Approve fails on empty lineage, mirror-only hash, blocklisted family; SBOM clean; no embedding/face/reid field or package, task CHECK, track_ref resets per epoch; activation without ai_use consent 422, success audited; gate evaluates the site country and subdivision: biometric class blocked for a US-IL site 409 module_restricted; unreviewed country labelled | SBOM scan, db report | T-AI-05, T-AI-07, T-AI-41, T-SEC-47; B11, B21 |
| AIM-10 | Sampling, mailbox, back-pressure, fairness | P6 core | L1 | yes. Stand-in: slowed detector | PASS-LOCAL | Rate within 5 %, mailbox never >1, frames >2 s never inferred; overload lowers fps to module minimum then releases newest lease with degraded/waiting_capacity, never running, and recovers; 10-camera tenant cannot starve 1-camera tenant (share within 10 %) | metrics JSON | T-AI-28, T-AI-29, T-AI-30; B13 |
| AIM-11 | Lease fencing, takeover, orphan close, spool replay | P6 core | L1 fault | yes. Stand-in: process kills | PASS-LOCAL | Killed worker replaced <=35 s in the same az (another az of the home_region claims after 30 s unclaimed), stale fence 409, no duplicate in cooldown, open event adopted (adopt window 85 s from last keep-alive); no worker: closed at 90-120 s worker_lost; internal API outage of 20 s and 5 min: worker continues (offline grace 15 min), events accepted on unchanged fence, close_orphans suspended until 90 s after recovery; partitioned worker superseded by another claim: its events rejected and its ai ticket kicked; overload drops frames, not cameras | timeline | T-AI-31, T-AI-32, T-AI-33, T-AI-45, T-SCL-41; B13 |
| AIM-09a | Labelled accuracy run: presence and intrusion (release evidence) | P6 core (WP 6.5b) | L1 ai | yes. Stand-in: 2 approved clips; inference real | PASS-SIMULATED (INDICATIVE) | Labels by agent B (no inference) with label hash committed before model output; dev/sealed/negative manifest; accuracy and latency ai_evaluations rows for person_detection 1.0.0 and restricted_zone_intrusion 1.0.0; every sealed event matched within 2 s, 0 on negatives; P/R/F1 with Wilson CI and N per scene, INDICATIVE when N<20; `aiv ai release` uses the admin release service | ai_evaluations rows, label commit proof | T-AI-23, T-AI-37, T-AI-38; D-239; B11, B13 |
| AIM-09b | Labelled accuracy run: entry/exit and line clips | P6 completion | L1 ai | partial. Needs approved extra clips | PARTIAL (INDICATIVE) | Ground truth committed before model output; entry/exit and line events matched within 2 s, 0 on negatives; line_crossing needs >=8 labelled crossings and 0 wrong directions, else stays planned; P/R/F1 with Wilson CI, INDICATIVE when N<20 | ai_evaluations row, commit proof | T-AI-24, T-AI-37 (extra clips); B11, B13 |
| AIM-13 | Field evaluation on real recorders | P9 | L2 | no. Needs consented footage | AWAITING-HARDWARE | >=24 camera-hours, >=3 scenes, day and night: event P/R and false alarms per hour with CI stored as field evaluation; until then no accuracy wording in UI | ai_evaluations row | T-AI-43; B13.F, B26.L2 |

## Decisions referenced in this document

Full text from the decision log, which is authoritative.

- **D-001 Precedence** (P0): Order: owner brief B, lead rulings L1-L17, this log, area annexes, critic section 6, earlier designs, research, original plan. Where an annex, table, endpoint list or test text differs from this log, this log wins; use the alias list. *Why:* One source of truth for the merge. *Replaces:* All area decision lists as separate authorities.
- **D-028 MediaRevocation** (P4, P6): One service called in the same transaction by logout, session revoke, role, scope or group change, camera disable or remove, schedule stop, device revoke, tenant profile change, grant revoke or expiry, AI lease lost or released, ai_enabled off, edge allow_ai off, ai_use consent withdrawn, module deactivated, worker disabled (ai ticket jti denylisted plus kick). Ends viewer rows and inserts media.revocations; kick <= 5 s when the agent is synced. Revoke responses return media_ack {state: pending|confirmed, nodes[]} computed from node sync_version; after 60 s unconfirmed the UI shows 'not confirmed by media node' and an alert fires. *Why:* Open video and AI reads must stop on access loss (critic H4). *Replaces:* Ticket-expiry-only revocation; name ViewerRevocation.
- **D-168 Layout save** (P6): PUT /cameras/{id}/ai-layout with If-Match replaces configurations, zones and rules atomically and writes an immutable ai_config_revisions row. POST ai-configurations and PUT zones are removed; activate and pause stay. *Why:* No half-applied zones. *Replaces:* Closes ai-C4; from ai-D4.
- **D-173 Detector** (P0, P6): YOLOX-Tiny 416, OpenVINO or ORT by benchmark, precision pinned f32. Approve is blocked while hash_origin=mirror; hash the first-party file and require equality. *Why:* Clean lineage; verified bytes. *Replaces:* Closes ai-C11; from ai-D8.
- **D-174 Coordinates** (P6): Stored 0..1 of the coded frame, 5 decimals, origin top-left. Distances, hysteresis and band are computed in (x*DAR, y). *Why:* 0..1 space is anisotropic. *Replaces:* from ai-D9.
- **D-175 Zone canvas** (P6): SVG viewBox 1000 x 1000/DAR with preserveAspectRatio meet and container aspect = DAR; normalise only on save. *Why:* viewBox 0 0 1 1 distorts handles and arrow normal. *Replaces:* Closes frontend-C2; from frontend-D5; replaces AI annex viewBox.
- **D-176 Zone data** (P6): kind polygon|line; color_token zone-1..zone-8 with dash pattern; no exclude kind; rules and direction live on ai_rules. Limits: 10 zones, 20 rules, 3-32 points, gap >= .002, area >= .0005, line >= .05, name 1-60. *Why:* Tokens are theme and colour-blind safe; one validator. *Replaces:* Closes frontend-C5; from frontend-D7; replaces hex colour, ai_zones.rules[], FE 16 zones.
- **D-177 Line semantics** (P6): Exactly P1,P2. s=(x2-x1)(qy-y1)-(y2-y1)(qx-x1); A is s<0, B is s>0; direction a_to_b, b_to_a, both. Shared vectors lock TypeScript and Python. *Why:* Sign survives positive scaling. *Replaces:* from frontend-D6.
- **D-179 Stream change** (P6): stream_signature compare: identical ok; size change within 2 % DAR rescaled; DAR > 2 % review (keeps running, events flagged, banner); channel, rotation or orientation change invalid (rules paused, alert). Confirm via geometry-confirm. *Why:* Never silently disabled or trusted. *Replaces:* from ai-D10; replaces FE 'invalid on > 2 %', stream_config_hash.
- **D-180 Takeover** (P6): Lease TTL 30 s, renew 10 s with keep-alive; on renew transport error or 5xx the worker continues up to AIV_AI_OFFLINE_GRACE=15 min; on 409 it stops. Claim returns resume[]; cooldown restored, open events adopted. After internal API/DB readiness returns, existing owners get 45 s exclusive renewal and ai.close_orphans is suspended until 90 s after recovery. Adopt window = 85 s from server receipt of the last keep-alive; orphans close at 90 s as worker_lost. *Why:* State was memory-only. *Replaces:* from ai-D11.
- **D-182 Model rollout** (P6, P10): platform.ai_rollouts: draft, shadow, canary, full, superseded, rolled_back, resolved in ai_claim. P6 has one seeded full rollout row plus rollback-to-previous-model; shadow and canary DEFERRED(P10) until >= 20 real cameras. *Why:* Brief B 13. *Replaces:* from ai-D13.
- **D-184 Non-biometric** (P6): Model task CHECK (detect, keypoint), no embedding fields, dependency denylist, track ids unlinkable across cameras, no search by person. Modules carry regulatory_class; not legal advice. *Why:* Policy text alone is not a control. *Replaces:* from ai-D16.
- **D-185 Module activation** (P6): Activate and deactivate need ai.manage and scope all. Attestation is a consent_records row of kind ai_use referenced by tenant_ai_modules.consent_id. *Why:* Activation is tenant-wide; L6. *Replaces:* Closes ai-C12; replaces attestation jsonb.
- **D-186 Events from old config** (P6): Accepted if the config revision exists and triggered_at <= superseded_at + 30 s, else 422. Lease-token rule: event accepted if token.fence = current fence and now < token exp (24 h); if the fence advanced, triggered_at <= lx + 5 s. Event detail draws zones of that revision. *Why:* In-flight events must not be lost or misdrawn. *Replaces:* Closes ai-C6; extends H2.
- **D-188 Benchmarks** (P6-P9): Every registry benchmark cell stays 'not measured yet' until an ai_evaluations row exists. GPU values are HARDWARE/CLOUD-DEPENDENT. N < 20 is labelled INDICATIVE; no accuracy wording in UI before P9. *Why:* No GPU here; no unsupported claims. *Replaces:* Closes ai-C9.
- **D-193 Real inference** (P6): Acceptance runs RTSP to edge to cloud to worker and checks inference counters, model sha and provenance; empty-scene control = 0 and zeroed-weights control = worker refuses. Fake detectors live only in tests/support. *Why:* Brief B 13. *Replaces:* none (new).
- **D-239 Module release path** (P6): WP 6.5b (P6 core) produces the dev/sealed/negative manifest, labels (by agent B, who runs no inference; label hash committed before inference), accuracy and latency ai_evaluations rows for person_detection 1.0.0 and restricted_zone_intrusion 1.0.0, and the release through `aiv ai release`. Results with N < 20 are INDICATIVE. P0-4/B4 use synthetic frames only. *Why:* Release evidence must exist before G6-core. *Replaces:* Closes CF-01; release evidence after G6-core.
