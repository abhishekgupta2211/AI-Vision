# Archived gap-closure annex: ai

> Superseded where docs/DECISIONS_LOG.md differs.

## AI-1 Registry model (brief B 11)

Three layers: **model** (weights) -> **capability** (`person`) -> **module** (rules sold to customers). All person modules on one camera share ONE inference.

Global `availability`: `planned | unavailable | available`. `unavailable` = no approved/validated model, or recalled. The platform cannot set `available` unless `current_version_id` points to a `released` version, and `released` needs an accuracy row, a latency row and a worker evaluator of that name (DB CHECK + T-AI-01/03).

`effective_module_status(module, entitlement, tenant, activation)`:

| # | Condition | Status | Control |
|---|---|---|---|
|1|availability=planned|planned(phase)|none|
|2|availability=unavailable|unavailable(reason)|none|
|3|entitlement `ai.module.<key>` false|not_in_plan|link to subscription|
|4|not activated|available|Activate (CA, attestation)|
|5|activated|active|camera setup|
|6|tenant restricted/suspended|paused(reason)|none|

Planned/unavailable cards show name, reason, limitations, phase only. API: 409 `module_not_available`; plan: 409 `entitlement_exceeded`.

### AI-1.1 Filled registry (benchmark of EVERY row: NOT MEASURED YET; FPS/px values are engineering starting points)

Model M1 = `yolox_tiny_416` v0.1.1rc0, code+weights Apache-2.0, trained from scratch on COCO 2017 (annotations CC BY 4.0, images mixed Flickr terms: counsel review PENDING), 20,219,662 B, sha256 427cc366..b0f7 (third-party mirror; re-hash the first-party file), 6.45 GFLOPs. Planning guess on this CPU 25-60 ms. Third-party anchor (2-vCPU Xeon, not ours): ORT 37.5-39, OpenVINO FP32 34, INT8 17-19 ms.

| Module | Model / version | Licence; dataset | Input | FPS min/rec | Compute |
|---|---|---|---|---|---|
|person_detection|M1 class 0|see M1|416|2/3|CPU ok|
|restricted_zone_intrusion|M1|M1|416, zone crop|2/3 (entry/exit 3/5)|CPU|
|line_crossing|M1|M1|416, crop|3/5|CPU|
|loitering_detection|M1|M1|416|1/2|CPU|
|crowd_detection|yolox_s_640 0.1.1rc0, sha c5c2d13e..8063|Apache-2.0; COCO|640|1/2|26.8 GFLOPs, GPU preferred|
|vehicle_detection|M1 classes 1,2,3,5,7|M1|416|5/8|CPU, ~2x person load|
|helmet_detection|own fine-tune of M1/S (no weights exist)|base Apache-2.0; Hardhat CC0-1.0, SHEL5K CC BY 4.0|640|1/2|GPU train; GPU preferred|
|safety_vest_detection|same fine-tune|Construction-PPE CC BY 4.0 (partly AI-generated images; pin archive)|640|1/2|GPU|
|ppe_compliance|composite helmet+vest|as above|640|1/2|GPU|
|fire_detection|own fine-tune YOLOX-S|D-Fire CC0 (third-party image caveat)|640|1/2|GPU|
|smoke_detection|same|D-Fire|640|1/2|GPU|
|fall_detection|yoloxpose_tiny 416 (Apache-2.0 repo; COCO, init from YOLOX) + temporal rule|COCO; eval CaucaFall CC BY 4.0, GMDCSA24 MIT|416|5/8|CPU/GPU|

Excluded: SH17, UR Fall, Le2i, OmniFall (NC); Ultralytics weights (AGPL); CrowdHuman/MOT17-derived.

| Module | Config keys | Threshold | Tracking | Event rule | False-positive handling | Camera profile | Status / phase |
|---|---|---|---|---|---|---|---|
|person_detection|C,T,S|balanced .50|yes|`presence`: >=1 INSIDE track, zone or full frame|N-of-M, min_box_h|V1|Planned -> Available P6 core|
|restricted_zone_intrusion|C,T,S,Z|.50|yes|`intrusion` (1.0.0); `zone_entry`,`zone_exit` (1.1.0)|+ hysteresis, merge, foot point|V1|Available P6 core; 1.1.0 P6 completion|
|line_crossing|C,S,L|.50|required|AI-3.3|band, 2-frame confirm, segment test|V1, >=5 fps source|Available P6 completion only if its L1 gate passes|
|loitering|C,S,Z,dwell 60-1800 s|.50|long continuity|dwell + stitch|occupancy stitching|V1|Planned P10|
|crowd|C,S,Z,count|.45|no|median count>=N for T|median, MAE gate|V1, 1280x720|Planned P10|
|vehicle|C,S,Z|.50|yes|zone/line variants|parked-vehicle mask|V1|Planned P10|
|helmet / vest / ppe|C,S,Z|tbd|yes, vote per track|missing item in head/torso region 5 of 8 frames|person >=0.20 frame height|V2|Planned P10|
|fire / smoke|C,S|tbd|no|persistence >=3 s + growth|static-light mask; assistive only|V1, colour|Unavailable (no certified validation)|
|fall|C,S,Z|tbd|yes|posture drop then prone >=5 s|human confirm|V2, indoor|Unavailable (no validation)|

C = `sensitivity`(high .35/balanced .50/strict .65, remapped per model version; *uncalibrated* until evaluated) or `min_confidence`, `sampling_fps`, `roi_mode`. T = `min_duration_s, confirm_n/m, cooldown_s, merge_gap_s, max_episode_s, exit_grace_s, min_box_h`. S = schedule, severity. Z = polygon + `hysteresis`. L = line + `direction, band, confirm_frames, rearm_s`.
V1: fixed H.264 sub-stream 640x360..1280x720, tilt 10-50 deg, person >=0.10 of frame height (warn below), no fisheye/top-down. V2: V1 and >=0.20.

**Why this P6 split.** Presence, intrusion, entry/exit and line crossing are pure functions over the same tracks and testable on short CC clips. Loitering needs 60+ s continuity that a no-ReID tracker with 3 s lost TTL does not give, and no licensed long-dwell clip is confirmed. Crowd needs count-error ground truth and a better model than 416. If clips give <8 ground-truth crossings, line_crossing stays `planned`.

## AI-2 Zone and rule contract (brief B 12)

**Zone** `{zone_id|ref, kind:"polygon"|"line", name(1-60, unique/camera), color:"#RRGGBB", points:[[x,y]..]}`. x,y in 0..1 of the coded frame, 5 decimals, origin top-left.
**Rule** `{rule_id|ref, module_key, type, zone_id|zone_ref|null, name, severity, enabled, params, schedule}`.
**Schedule** `{"mode":"always"|"weekly","weekly":{"mon":[["20:00","24:00"],["00:00","06:00"]]},"exceptions":[{"date":"2026-12-25","mode":"always|never"}]}`; site IANA tz; evaluated UTC->local so DST is unambiguous; overnight spans split on save.

Params (JSON Schema per type in contracts, `additionalProperties:false`, published by `GET /ai/modules/{key}`):

| Type | Params (default; range) |
|---|---|
|all|sensitivity balanced; min_confidence null (.30-.95); min_box_h .05 (0-1); cooldown_s 60 (0-3600); anchor bottom_center/center|
|presence, intrusion|confirm_n 3, confirm_m 5 (1<=n<=m<=15); min_duration_s 1.5 (0-60); hysteresis .02 (0-.1); exit_grace_s 3 (1-30); merge_gap_s 5 (1-30); max_episode_s 300 (30-3600)|
|zone_entry|above + count_first_seen_inside false|
|zone_exit|above + count_lost_at_edge false|
|line_crossing|direction a_to_b/b_to_a/both; band .015 (.005-.1); confirm_frames 2 (1-5); rearm_s 2; merge_gap_s 5; cooldown_s 10|

**Server validation (422 + pointer):** polygon 3-32 points, finite, in range, consecutive gap >=.002, simple, area >=.0005, orientation normalised; line exactly 2 points, iso length >=.05; <=10 zones, <=20 rules/camera; rule type matches zone kind; n<=m; sampling_fps >= module minimum (`fps_below_module_minimum`); max 8 intervals/day, no overlap, `24:00` end only; <=60 exceptions; `zone_in_use`; module status = active. Reference frame: same camera, ready, <=15 min old, signature = current, else 409 `reference_frame_stale`. `If-Match` = config_version, else 412.

**Data path**
1. Editor `/cameras/[id]/ai`: backdrop Live (LivePlayer) or Still (`POST /cameras/{id}/snapshots {purpose:"zone_reference"}`). Container aspect = DAR, `object-fit:fill`, SVG `viewBox 0 0 1 1`; `x=(clientX-left)/width`. No letterbox maths, SAR-safe.
2. `PUT /api/v1/cameras/{id}/ai-layout` replaces configurations+zones+rules atomically. One tx: lock channel, validate, upsert/soft-delete, `ai_config_version+1`, immutable `ai_config_revisions` row (canonical JSON + sha256), audit, outbox.
3. Worker sends `config_version` in each renew (10 s); server returns the full `AiCameraBundleV1` only when newer. Applied at a frame boundary; worker reports `applied_config_version`. UI: "Saved v13, applied v12 (pending)" until equal; target <=12 s.
4. Rule FSM state survives if `state_hash` (type, geometry, direction, anchor, confirm, duration, threshold) is unchanged; otherwise open episodes close with `config_changed`.
5. Events carry `config_version`. Accepted if that revision exists and `triggered_at <= superseded_at+30 s`, else 422. Event detail draws the zone of *that* revision.

`AiCameraBundleV1 {schema,camera_id,config_version,site_tz,stream{signature,w,h,sar,profile},geometry_state,capabilities[{capability,model_version_id,sha256,input,precision,score_floor,operating_points}],sampling_fps,roi_mode,zones[],rules[],resume[{rule_id,last_event_at,open_event_id}]}`

**Stream-change policy.** `signature = sha256(channel_key|profile|w|h|sar|rotation)[:16]`; `geometry_compat(ref,cur)`:

| Change | Result | Runtime |
|---|---|---|
|identical|ok|run|
|size changes, DAR within 2 %|rescaled|run, logged|
|DAR >2 % (main 16:9 to D1 sub: squeeze or crop unknown)|review|keep running, banner, notify ai.manage, events `geometry_review=true`|
|channel_key, rotation or orientation changes|invalid|rules paused, alert|

`POST .../ai/geometry-confirm {snapshot_id}` stores the new scene_ref. Never silently disabled, never silently trusted.

## AI-3 Rule algorithms (pure, clock = capture_ts)

**3.1 Point.** foot=((x1+x2)/2W, min(y2/H,.9999)). Distances use iso space (x*DAR, y): unit = frame height. Box bottom >=.985: ignored for line/entry/exit commits.

**3.2 Zone FSM.** Vote per processed frame: True/False; unmatched = None for 2 frames, then False. OUTSIDE -> CANDIDATE -> INSIDE when N of last M True and ts-first>=min_duration; stays inside within +hysteresis; OUTSIDE after exit_grace. Entry = INSIDE after a confirmed outside observation. Exit = INSIDE then 2 of 3 *observed* outside (a lost track is not an exit). Episode FSM as designed (IDLE/OPEN/COOLDOWN).

**3.3 Line crossing**
```
d(p)=cross(L2-L1, p-L1)/|L|   # image y down: >0 = B (right of P1->P2), <0 = A
if |d|<band: return
s = B if d>0 else A
if side is None: after 2 equal -> side=s (no event)
elif s==side: k=0; old=(t,p)
else: k+=1
  if k>=confirm_frames or |d|>=3*band:
     hit = first trail segment old..p intersecting [L1-e*u, L2+e*u], e=.02
     prev,side = side,s
     if hit and t-old.t<=3 s and dir(prev,s) allowed and rearm ok
        and no same-dir emission within 1.5 s and .10 iso: emit(t interpolated)
```
Walking round the end commits the side without an event. Arrow in the editor = A->B; shared vectors lock TS and Python (T-AI-14).

## AI-4 Pipeline (brief B 13)

| Item | Design |
|---|---|
|Processing FPS|camera fps = max over active configs, clamp 1-10 (default 3, line/entry/exit 5), <= capacity|
|Queues|per-camera mailbox 1 (latest wins); frames older than 2.0 s dropped; submit queue 256 -> disk spool (500 MB/24 h)|
|Concurrency|asyncio main; 1 decode thread/camera; 1 inference thread/device; tracker+rules in that thread; scale out by processes|
|ROI|auto: union of zones + max(20 %, .10 frame) if <60 % of area, else full frame; boxes mapped back|
|Model load|manifest -> cache -> sha256 -> compile -> 20 warm-ups -> golden image IoU>.9 -> `ready`; otherwise no leases claimed|
|Device|`AIV_AI_DEVICE=auto/cpu/igpu/cuda`; auto = lowest measured p95 with parity in `benchmark.json` (host fingerprint + sha + runtime); missing = run it, start on CPU. Dev: cpu, 2 threads|
|Precision|pinned f32 (AMX hosts default to bf16). bf16/int8 = separate runtime variant needing its own evaluation|
|Batching|CPU 1; GPU 4-8, 15 ms max wait, re-exported dynamic-batch ONNX = new model version|
|Admission|`units=floor(0.6/p95_s)`; claim while sum(fps*cost)<=units|
|Back-pressure|util>.85 or cycle p95>1/fps for 10 s -> fps*0.8 down to module min; +0.2/30 s. Still over 60 s at min -> release newest lease, state `waiting_capacity`, platform alert|
|Fairness|deficit round robin tenants, then cameras|
|Dedup|track FSM, episode FSM, rule cooldown, `source_key` unique, same-rule +-5 s, notification dedupe|
|Takeover|TTL 30 s; `resume[]` restores cooldown and adopts an open event within merge_gap+TTL|
|Orphans|open events kept alive every 30 s; job closes after 90 s silence (`worker_lost`)|
|Targets (unmeasured)|capture to decision p95 <=1.0 s; event to dashboard <=5 s; takeover <=35 s|

AI status (first match): off, suspended, not_configured, blocked, geometry_invalid, no_stream, waiting_capacity, stale (report >30 s), error/model_unavailable, degraded (fps<min), running. Never `running` without a fresh report.

Metrics: `aiv_ai_{decode_fps,sampled_fps,infer_seconds,frame_age_seconds,mailbox_drops_total,stale_drops_total,fps_scale,leases,reconnects_total,spool_depth,model_load_seconds,model_invalid_total,warmup_failures_total}`; labels worker, device, model (no tenant). Per-tenant meters via `/ai/runtime` counters keyed (lease, seq): `ai.camera_seconds, ai.inferences, ai.device_ms.{cpu,gpu}`.

## AI-5 Model rollout

draft -> shadow -> canary 5 -> 25 -> full; any -> rolled_back. Resolver in `jobs.ai_claim`: canary if `crc32(channel_id)%100<percent` and selector matches, else full. N-1 stays cached; rollback = one row, applied at next renew (<=10 s) with tracker reset; OPEN episodes kept.
- Shadow (no events): 10 % of frames if spare >30 %; agreement F1@.5, p95, errors. Gate: >=50k frames, F1>=.90 or eval-explained, p95<=1.2x.
- Canary gate: >=72 h, alerts/camera-day 0.5-1.5x, FP ratio <=1.2x. Auto-rollback: crash, p95>1.5x 10 min, event rate >3x 1 h.
- Custom thresholds do not transfer: on model change presets remap, numeric overrides get `review`.
- L1 proof: Nano vs Tiny with compressed windows.

## AI-6 Benchmark, accuracy, feedback

**Benchmark** (`bench/run.py`, heavy lock, mains power): {OpenVINO, ORT} x threads {1,2,4} x {Nano, Tiny, S}; 20 warm-up + 3x100 runs p50/p95/p99, RSS; 10-min sustained (throttling); 1/2/4 streams frame age; parity IoU>.95 and score delta<.02. Output JSON + `ai_evaluations` row with host, power, commit.

**Accuracy** (`eval/run.py`): manifest {clip, url, licence, sha256, scene tags}; split dev/sealed, tuned on dev only. Labels are made from frames before any model run (git order checked), two passes. GT: boxes 1/s + events {rule,t_enter,t_exit}. Match: same rule, |t_pred-t_expected|<=2 s, one-to-one; extra = FP. Report P/R/F1 with Wilson 95 % CI and N, per scene and box-height bucket (<.10,.10-.25,>.25), FA/camera-hour, coverage %. P6 gate: every GT event in sealed clips found, 0 events on negatives; with N<20 label INDICATIVE (18/20 = CI .70-.97). Field accuracy = P9 (>=24 camera-hours, >=3 scenes, consent). No accuracy wording in the UI before that.

**Feedback.** `false-positive` requires `reason_code`: no_person, animal, reflection_shadow, poster_mannequin, vehicle, authorised_person, wrong_zone, duplicate, other. `GET /ai/quality` per rule 7/30 d: events, FP ratio, confidence quartiles. Deterministic suggestions, never auto-applied: >=3 no_person -> threshold = p90 of FP scores; authorised_person -> schedule; reflection -> min_box_h/zone; duplicate -> merge/cooldown. Customer images are never used for training (opt-in programme P10).

**Non-biometric, enforced:** model `task` CHECK (detect, keypoint); no embedding field in contracts; denylist of face/ReID packages in SBOM; track ids `{epoch}-{n}`, per camera, unlinkable; no search by person; activation attestation (no identification, no worker-performance evaluation, critical-infrastructure flag). Not legal advice.

**Real-inference gate:** fake detectors live only in `tests/support`; event provenance = model sha256, backend, precision, worker id, frame sha256; AC12/13 run RTSP -> edge -> cloud -> worker and check inference counters, sha match, empty-scene control = 0 and zeroed-weights control = worker refuses. Source is simulated and labelled so; inference is real.
