# AI module registry

> **Status: DESIGN.** Generated on 2026-11-26 from the reviewed blueprint v2. Nothing described here is implemented or tested yet; every capability is PLANNED, SIMULATED-ONLY, HARDWARE-DEPENDENT, PROVIDER-DEPENDENT, CLOUD-DEPENDENT, DEFERRED or UNAVAILABLE until its named test passes.
> Phase(s): P6, P10. Where this document and [DECISIONS_LOG.md](DECISIONS_LOG.md) differ, the decision log wins (D-001).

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

## 2. Gap rows closed by this design (13)

Brief-B sections: 11. Full matrix: [GAP_MATRIX.md](delivery/GAP_MATRIX.md).

#### AI-B11.1+B11.11: AI module registry of 12 modules; unreleased ones Planned/Unavailable, no fake controls

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P6 core (● core gate of this phase)
- **Capability status:** PLANNED(P6)
- **Gap:** Ten other keys, three status vocabularies, no versions; DB could mark a module available without evidence
- **Solution:** 12 canonical keys seeded; availability planned|unavailable|available; available needs a released version with accuracy and latency rows and evaluator (CHECK); cards without controls; 409 module_not_available on every write
- **Where (components, DB, API, UI):** catalog, backend modules/ai, worker registry; catalog.ai_modules, ai_module_versions; GET /api/v1/ai/modules, /admin/v1/ai-modules; /ai ModuleCatalog
- **Acceptance tests:** AIM-01 (T-AI-01, T-AI-02, T-AI-03, T-AI-06, T-FE-18)
- **External dependencies and risk:** None; users expect 12 modules, card text states why each is unavailable

#### AI-B11.2: Model and model version per module

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P6 core (● core gate of this phase)
- **Capability status:** PLANNED(P6)
- **Gap:** models.lock.json only; no DB record, so events could not reference a model version
- **Solution:** ai_models and ai_model_versions with sha256, format, input; YOLOX-Tiny 416 pinned f32; approve blocked while hash_origin=mirror; worker pulls manifest and artifact by sha256; events store model_version_id
- **Where (components, DB, API, UI):** catalog, ObjectStore, worker model_store; catalog.ai_models, ai_model_versions; /internal/v1/ai/models/manifest, /artifact; admin model versions
- **Acceptance tests:** AIM-02 (T-AI-04, T-AI-34)
- **External dependencies and risk:** First-party download to re-hash; upstream publishes no hash

#### AI-B11.3: Licensing per module incl. code, weights and dataset lineage

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P6 completion
- **Capability status:** PLANNED(P6)
- **Gap:** Licences researched but not stored or gated in the product
- **Solution:** code_license, weights_license, dataset_lineage[], commercial_review on ai_models; approve blocked unless complete; CI dependency blocklist and SBOM gate
- **Where (components, DB, API, UI):** catalog, admin, CI; catalog.ai_models; POST /admin/v1/ai-model-versions/{id}/approve; admin lineage panel
- **Acceptance tests:** AIM-03 (T-AI-05)
- **External dependencies and risk:** Counsel opinion on COCO-trained weights; unsettled law stays a residual risk

#### AI-B11.4+B11.6: Input, resolution, FPS, CPU/GPU and tracking requirements per module

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P6 core (requirements); P6 completion (tracking) (● core gate of this phase)
- **Capability status:** PLANNED(P6)
- **Gap:** Only general detector notes; modules did not declare their tracking needs
- **Solution:** requirements jsonb on module version: min_fps, rec_fps, input, min_person_h, compute, tracking none|short|long_continuity; enforced at layout save and lease admission; long_continuity refused on tracker v1
- **Where (components, DB, API, UI):** catalog, backend ai validation, worker admission; catalog.ai_module_versions.requirements; GET /api/v1/ai/modules/{key}; ModuleRequirements
- **Acceptance tests:** AIM-01 (T-AI-01, T-AI-09, T-AI-29)
- **External dependencies and risk:** None; values are starting points until benchmarked

#### AI-B11.5: Configuration, confidence threshold and event rules per module

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P6 core (● core gate of this phase)
- **Capability status:** PLANNED(P6)
- **Gap:** Only RestrictedZoneConfigV1; a raw threshold is not portable across models
- **Solution:** Versioned JSON Schema per rule type; presets high/balanced/strict mapped by operating_points per model version, 'uncalibrated' until evaluated; numeric override flagged on model change; editor offers only ui_capabilities
- **Where (components, DB, API, UI):** contracts, backend ai, web RulePanel; ai_module_versions.config_schema, operating_points; GET /api/v1/ai/modules/{key}, PUT /cameras/{id}/ai-layout
- **Acceptance tests:** AIM-04 (T-AI-09)
- **External dependencies and risk:** None; presets stay labelled uncalibrated until evaluation

#### AI-B11.7: Performance benchmarks per module

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P6 core (WP 6.5b); P9 (L4-B GPU) (● core gate of this phase)
- **Capability status:** PLANNED(P6); CLOUD-DEPENDENT(P9)
- **Gap:** One benchmark script; no stored result, sustained or multi-stream run
- **Solution:** Benchmark protocol; ai_evaluations kind latency produced in WP 6.5b; release requires it; cells show 'not measured yet' until a row exists; f32 34.2 ms pinned in the capacity model; GPU rows at L4-B
- **Where (components, DB, API, UI):** ai-engine bench, catalog; catalog.ai_evaluations; GET,POST /admin/v1/ai-evaluations; admin evaluation table; docs/capacity/model.json
- **Acceptance tests:** CAP-01, CAP-04 (T-AI-36, T-AI-03, T-SCL-71)
- **External dependencies and risk:** Rented GPU host for L4-B; laptop throttling, so a sustained run is included

#### AI-B11.8: Supported camera profiles per module

- **Status in first plan:** MISSING
- **Phase:** P6 completion
- **Capability status:** PLANNED(P6); HARDWARE-DEPENDENT(P9)
- **Gap:** Heuristics existed in research only
- **Solution:** Profiles V1/V2 in supported_profiles; worker accumulates person-height median, source fps and frame age; suitability ok/warn/unsupported with reasons shown in the zone editor
- **Where (components, DB, API, UI):** worker stats, backend ai; ai_module_versions.supported_profiles, ai_camera_runtime.stats; GET /api/v1/cameras/{id}/ai; SuitabilityBadge
- **Acceptance tests:** AIM-04 (T-AI-13)
- **External dependencies and risk:** Real cameras for L2; thresholds heuristic until field data

#### AI-B11.9+B13.12: False-positive handling per module and feedback from event status

- **Status in first plan:** MISSING
- **Phase:** P6 completion (fp_policy); P7 completion (reason codes); P10 (quality view)
- **Capability status:** PLANNED(P7); DEFERRED(P10)
- **Gap:** No per-module policy or reason codes; false_positive status had no use
- **Solution:** fp_policy per module version; false_positive needs reason_code on event_actions (422 reason_required); counts drive suggestions never auto-applied; ai_quality_daily and GET /ai/quality DEFERRED(P10)
- **Where (components, DB, API, UI):** backend events and ai; ai_module_versions.fp_policy, app.event_actions.reason_code; POST /api/v1/events/{id}/false-positive; FalsePositiveDialog
- **Acceptance tests:** EVN-01 (T-AI-39)
- **External dependencies and risk:** None; low counts give weak hints, so a minimum n applies

#### AI-B11.10: Module enablement per platform, plan and tenant

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P6 core (● core gate of this phase)
- **Capability status:** PLANNED(P6)
- **Gap:** Entitlement key existed; no tenant activation or acceptable-use attestation
- **Solution:** Order: platform availability, plan entitlement ai.module.<key>, tenant activation (ai.manage, scope all, ai_use consent row), camera; downgrade pauses, never deletes; deactivation calls MediaRevocation
- **Where (components, DB, API, UI):** backend ai, billing entitlements; app.tenant_ai_modules, consent_records; POST /api/v1/ai/modules/{key}/{activate|deactivate}; ActivateModuleDialog
- **Acceptance tests:** AIM-03 (T-AI-06, T-AI-07)
- **External dependencies and risk:** None; attestation is evidence, not enforcement of lawful use

#### AI-B11.M1+B11.M6: Initial tested modules: Person Detection and Restricted Zone Intrusion

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P6 core (● core gate of this phase)
- **Capability status:** SIMULATED-ONLY(P6); HARDWARE-DEPENDENT(P9)
- **Gap:** Detector existed but not as modules with own rule, version or release evidence
- **Solution:** person_detection 1.0.0 (presence, zone optional) and restricted_zone_intrusion 1.0.0 share inference; released in WP 6.5b via aiv ai release with labelled accuracy and latency rows (INDICATIVE when N < 20)
- **Where (components, DB, API, UI):** worker rules, contracts, aimodules service; catalog.ai_module_versions, ai_evaluations, app.ai_rules; PUT /api/v1/cameras/{id}/ai-layout
- **Acceptance tests:** AC-12, AIM-09a (T-AI-25, T-AI-26, T-AI-27, T-AI-37)
- **External dependencies and risk:** Approved CC clips only; COCO recall is weak on small or occluded people

#### AI-B11.M12: Line Crossing module

- **Status in first plan:** MISSING
- **Phase:** P6 completion
- **Capability status:** SIMULATED-ONLY(P6)
- **Gap:** Planned-only and 409 in the plan; no line geometry or release gate
- **Solution:** Line zone kind with direction on ai_rules; side-of-line algorithm with shared vectors; line_crossing 1.0.0 released only after its own L1 gate (>= 8 ground-truth crossings), else it stays planned
- **Where (components, DB, API, UI):** worker rules, zone-editor, contracts; app.ai_zones kind=line, ai_rules; PUT /api/v1/cameras/{id}/ai-layout; LineTool
- **Acceptance tests:** AIM-09b, AIM-08 (T-AI-23, T-AI-21, T-AI-14)
- **External dependencies and risk:** Owner approval of an extra clip; missed crossings at 3 FPS, 5 FPS recommended

#### AI-B11.M2,3,7,8,9,11: Helmet, vest, vehicle, PPE, crowd and loitering modules

- **Status in first plan:** DEFERRED
- **Phase:** P10 completion
- **Capability status:** DEFERRED(P10)
- **Gap:** No licence-clean PPE weights, labelled evaluation, long-continuity tracker or count ground truth
- **Solution:** Registry rows planned with candidates, datasets and rules recorded; evaluator interfaces ready; vehicle first (same weights), PPE after fine-tune on CC0/CC BY plus consented data; release only through the evidence gate
- **Where (components, DB, API, UI):** registry, worker rules, future training CI; catalog.ai_modules (planned); Planned cards on /ai
- **Acceptance tests:** AIM-01 (T-AI-02, T-AI-05)
- **External dependencies and risk:** GPU training, labelled clips and consented site images; dataset provenance

#### AI-B11.M4,5,10: Fire, smoke and fall detection modules

- **Status in first plan:** DEFERRED
- **Phase:** P10 completion (review only)
- **Capability status:** UNAVAILABLE
- **Gap:** Life-safety implication; no validated model
- **Solution:** Marked unavailable with reason; candidates recorded (fall: YOLOX-Pose tiny); assistive-only after independent validation and legal review; no controls or detections
- **Where (components, DB, API, UI):** registry; catalog.ai_modules (unavailable); Unavailable cards on /ai
- **Acceptance tests:** AIM-01 (T-AI-02)
- **External dependencies and risk:** Independent validation and legal review; liability if marketed as an alarm system

## 3. API operations (12)

Areas: admin-ai. ● = core. Full fields are in [API_SPECIFICATION.md](API_SPECIFICATION.md).

| Operation | Permission | Phase | Core | Summary |
|---|---|---|---|---|
| `GET,POST /admin/v1/ai-evaluations` | admin.ai_module.manage | P6 | ● | List; register benchmark or accuracy result |
| `GET /admin/v1/ai-model-versions` | admin.ai_module.manage | P6 | ● | List with lineage and hash origin (added) |
| `POST /admin/v1/ai-model-versions/{model_version_id}/{approve\|block}` | admin.ai_module.manage | P6 | ● | Approve or block weights |
| `POST /admin/v1/ai-module-versions/{module_version_id}/release` | admin.ai_module.manage | P6 | ● | Release with evaluation ids; `aiv ai release` (WP 6.5b) calls the same service |
| `GET /admin/v1/ai-modules` | admin.ai_module.manage | P6 | ● | Modules, versions, evidence |
| `PATCH /admin/v1/ai-modules/{module_key}` | admin.ai_module.manage | P6 | ● | Set availability, reason, current version |
| `GET /admin/v1/ai-rollouts` | admin.ai_module.manage | P6 |  | List rollouts (P6: one seeded full row per capability) |
| `POST /admin/v1/ai-rollouts` | admin.ai_module.manage | P10 |  | DEFERRED(P10): create shadow or canary rollout |
| `POST /admin/v1/ai-rollouts/{rollout_id}/advance` | admin.ai_module.manage (full: owner) | P10 |  | DEFERRED(P10): advance shadow or canary (full: owner) |
| `POST /admin/v1/ai-rollouts/{rollout_id}/rollback` | admin.ai_module.manage | P6 |  | Roll back to the previous model version; workers pick it up on next renew |
| `GET /admin/v1/ai-workers` | admin.ai_worker.read | P6 |  | Worker health and capacity |
| `PATCH /admin/v1/ai-workers/{worker_id}` | admin.ai_module.manage | P6 |  | Drain or activate |

## 4. Data model (0 tables)

No table is owned by this document; see [DATABASE_SCHEMA.md](DATABASE_SCHEMA.md).

## 5. Acceptance rows (2)

| Id | Title | Phase | Level | Here (stand-in) | Best status here | Pass criterion | Evidence artefact | Covers |
|---|---|---|---|---|---|---|---|---|
| AIM-07 | Config apply, revisions, four-level settings | P6 | L1 integration | yes. No stand-in | PASS-LOCAL | Applied reported <=12 s, UI pending until then; severity change keeps OPEN episode, polygon change closes config_changed; previous-revision event within 30 s accepted and drawn with it, unknown 422; restore = version+1 same sha; source right at 4 levels, default change reaches lease <=15 s, override unaffected | report | T-AI-17, T-AI-18, T-AI-19, T-AI-20, T-EVT-15; B10, B12, B13 |
| AIM-12 | Shadow, canary, rollback | DEFERRED(P10) | L1 integration | no before P10. Needs >=20 real cameras; Nano vs Tiny | NOT-STARTED (DEFERRED P10) | Needs >= 20 real cameras. Shadow emits 0 events; canary picks stable camera subset; forced gate breach rolls back by next renew; numeric thresholds flagged for review; platform sees counts only | rollout log | T-AI-40; B13.9 |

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
