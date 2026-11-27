# Recording architecture

> **Status: DESIGN.** Generated on 2026-11-26 from the reviewed blueprint v2. Nothing described here is implemented or tested yet; every capability is PLANNED, SIMULATED-ONLY, HARDWARE-DEPENDENT, PROVIDER-DEPENDENT, CLOUD-DEPENDENT, DEFERRED or UNAVAILABLE until its named test passes.
> Phase(s): P7 (event clips), P10 (continuous recording); designed in P0. Where this document and [DECISIONS_LOG.md](DECISIONS_LOG.md) differ, the decision log wins (D-001).

## Contents

1. Design
2. Gap rows closed by this design
3. API operations
4. Data model
5. Acceptance rows
6. Decisions referenced

## 1. Design

**Status.** Design only. P4 core (G4-core): RTSPS ingest, tickets, WHEP on 2 channels, kill-link recovery, revoke kick, wrong-tenant ticket denied. G4-full: LL-HLS, 1/4/9/16 grid, quality stats, placement budgets. P7: event clips. P10: continuous recording, with no stub routes or controls before. Historical NVR playback: SPI designed, no route until per-model L2 evidence. Latency figures are unmeasured targets.

**Path and targets.** Recorder -> edge (RTSP on LAN) -> edge pump -> RTSPS over TCP 443 -> MediaMTX 1.21.4 node -> WHEP, then LL-HLS, to the browser; the AI worker reads the same path over private RTSP. Enable to live <= 15 s; first frame p95 <= 4 s loopback, <= 6 s remote; WHEP p95 <= 1.5 s at GOP <= 2 s; live again <= 30 s after link restore (gate); revoke to kick <= 5 s with a synced agent.

**Protocol matrix**

| Case | Transport | Phase |
|---|---|---|
| N1 outbound 443 open, NAT, CGNAT, 4G | RTSPS/TCP direct: native forward with fingerprint from signed desired state, or MediaRelay (P8, F18); the FFmpeg pump only as the loopback fallback (ADR 0004, owner decision C-1) | P4 core |
| N2 explicit proxy | MediaRelay: CONNECT, then TLS verified with bundled roots and host check | P8 simulated (F20), L3 P9 |
| N3 TLS-inspecting proxy | MediaRelay RTSP-in-WSS after the local Accept switch | spike F21 P8, build P9 |
| N4 low or lossy uplink | uplink check, lower sub-stream bitrate; SRT only after P9 data | P5-full; SRT DEFERRED |
| N5 WHIP ingest | none | UNAVAILABLE |
| Viewer | WHEP UDP 8189, then ICE-TCP 8189, then LL-HLS 443; TURNS only if > 5 % fall to HLS | P4 core, HLS G4-full, TURNS DEFERRED(P11b) |

**Codec policy (D-141, D-142)**

| Input | Status |
|---|---|
| H.264 without B-frames, GOP <= 2 s | ok (2-4 s: ok + warning) |
| GOP 4-10 s, 10.0 s included | degraded(long_gop), slower start |
| GOP > 10 s, B-frames, H.265, MJPEG, encrypted | unsupported; H.265 record_ai_only P9, GPU transcode P11b |
| Audio | never forwarded or stored; FFmpeg strips it, else unsupported(audio_present) |

The cloud agent probes 4 s of loopback RTSP (pure-Python NAL parser) on each new publish, codec or size change, and after 2 player codec errors.

**Tickets and admission.** ES256 mt+jwt, aud media, node-bound, header only: publish 24 h, view and support 12 min, ai 6 h (D-149). Hook p50 <= 3 ms, p99 <= 10 ms. The agent pins the first client IP per viewer session for life; 2 media sessions per viewer session; 64 readers per path. Placement checks publishers, readers (WHEP + HLS + AI), ingress, egress and disk at 70 %, reserving a reader when AI is on (D-146). Player join and renew timeout = max(8 s, gop_ms + 3 s) (D-236). Bitrate guard: worst streams only go unsupported(bitrate) above 8,000 kbps or node ingress > 90 % (D-234).

```mermaid
sequenceDiagram
  participant E as Edge pump
  participant M as MediaMTX node
  participant A as Media agent
  participant C as Cloud API
  participant W as AI worker
  participant O as Object store
  participant B as Browser
  C->>E: desired state over WSS, forward on, ingest host, epoch
  E->>M: RTSPS publish with 24 h ticket
  M->>A: auth hook
  A-->>M: allow, ticket epoch and node match
  B->>C: POST viewer-sessions
  C-->>B: view ticket 12 min, whep_url, gop_ms
  B->>M: WHEP offer, ticket in header
  M-->>B: answer, then video
  W->>M: private RTSP read, ai ticket
  W->>C: event with lease token and fence
  W->>C: evidence slot for snapshot
  W->>O: single PUT with sha256 checksum
  Note over A,C: clip claimable at trigger + post + 4 s
  A->>C: clips/claim, lease 120 s
  A->>M: cut window from 60 min buffer
  A->>O: PUT clip through evidence slot
  A->>C: complete, store checksum equals declared sha256
  C-->>B: SSE hint, evidence ready
```

**Three recording capabilities**

| Capability | Design | Phase |
|---|---|---|
| A. Local DVR/NVR recording | the customer recorder keeps managing it; adapters read-only; UI shows only "Reported by recorder" facts or "Not reported", never a control | facts P9, HARDWARE-DEPENDENT |
| B. Event clips | rolling buffer in the media node, cut per event, stored in object storage | P7 |
| C. Continuous cloud recording | optional, per camera, off by default, priced, quota-bound | P10 |

**B. Event clips.** pathDefaults.record=false; the agent hot-adds record:true paths only for buffer or continuous cameras and re-adds them within 10 s after a MediaMTX restart (F17, first task of WP 7.5; fallback record:true + purge + disclosure). Buffer 60 min. Window [max(start - pre, trigger - 30 s), trigger + post], max 60 s, pre 5 s, post 15 s. claim_deadline = triggered_at + buffer_min - 5 min (min 4 min), then buffer_expired; lease 120 s x 3; node-bound. Short or split = partial with gaps.

**C. Continuous recording (P10 design).** MediaMTX writes 60 s fMP4 files; the agent uploads them byte-identical through per-object signed URLs; spool 24 h; one row per file UNIQUE(stream, run, seq). Playback session window <= 2 h; HLS VOD with byte ranges and one discontinuity per file; each segment rechecks session, scope and window, then redirects to a 60 s URL. Quota: delete_oldest (never below 24 h) or stop_new, hard stop 110 %. Per-site consent. 512 kbps = 5.53 GB/day.

**Evidence.** Buckets per class and region; random server-chosen keys under the tenant prefix, asserted by ObjectStore. Single-use slot: PUT with x-amz-checksum-sha256, exact length, If-None-Match:* (D-155); 1 % daily re-hash. URLs live 5 min; S3 URLs are not session-bound (documented residual). Consent event_evidence gates snapshots and clips (D-070). Retention = min(configured, plan cap, country cap). Exports only by the backend worker, ES256 JWS manifest (D-068). No legal hold, no legal-admissibility claim.

## 2. Gap rows closed by this design (12)

Brief-B sections: 9. Full matrix: [GAP_MATRIX.md](delivery/GAP_MATRIX.md).

#### MEDIA-B9A-01: Customer recorder keeps local recording; never claim control of its schedule

- **Status in first plan:** MISSING
- **Phase:** P3 core (read-only test); P5 completion (labels); P9 (reported facts) (● core gate of this phase)
- **Capability status:** PLANNED(P3); HARDWARE-DEPENDENT(P9)
- **Gap:** No wording rule or enforcement of read-only recorder access
- **Solution:** Read-only adapters with a verb-allowlist repo test; no billing, suspension or revocation touches the NVR; local recording shown 'Reported by recorder' or 'not reported'; status recorder_managed_not_reported
- **Where (components, DB, API, UI):** edge adapters; app.recorders local_recording(_at) (0023); GET /api/v1/recorders/{id}; RecorderStorageCard, /cameras/[id]
- **Acceptance tests:** REC-02 (T-SAAS-25, T-MEDIA-21, T-EVT-06)
- **External dependencies and risk:** Real NVR for reported facts; customers may assume we control the NVR schedule

#### MEDIA-B9A-02: Historical playback from the recorder is separate and validated per model

- **Status in first plan:** MISSING
- **Phase:** P5 completion (labels); P9 (validate); P10 completion (build)
- **Capability status:** UNAVAILABLE; HARDWARE-DEPENDENT(P9); DEFERRED(P10)
- **Gap:** Not in the plan; UI never distinguished recorder recording, cloud recording and recorder playback
- **Solution:** HistoricalPlayback SPI designed (ONVIF Profile G, ISAPI, Dahua); no route or command until per-model L2 evidence; camera page shows three labelled panels, On-recorder tab UNAVAILABLE
- **Where (components, DB, API, UI):** edge recorders/playback (future); catalog.recorder_compatibility historical_*; GET /api/v1/compatibility; /cameras/[id]
- **Acceptance tests:** RCD-01 (T-MEDIA-22, T-SCL-37, T-FE-29)
- **External dependencies and risk:** Real recorders per model; vendor playback APIs vary widely

#### MEDIA-B9B-01+B9B-03: Rolling video buffer and event-clip durability

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P7 completion (F17, buffer); P10 core (rebuild from segments) (● core gate of this phase)
- **Capability status:** PLANNED(P7); DEFERRED(P10)
- **Gap:** Every stream buffered 1 h regardless of need or consent; node loss had no state or recovery
- **Solution:** pathDefaults.record=false; agent hot-adds record path only for rec_mode buffer/continuous (F17), re-adds <= 10 s after restart; 60 min buffer; claim_deadline = trigger + buffer - 5 min, else buffer_expired; node_lost
- **Where (components, DB, API, UI):** media agent pathconf.py, MediaMTX, sweeper; app.stream_assignments.rec_mode, video_clips claim_deadline, fail_reason; GET /internal/v1/media/nodes/{id}/sync
- **Acceptance tests:** EVD-01, AC-15, RCD-06 (T-MEDIA-12, T-MEDIA-23, T-MEDIA-25, T-MEDIA-26)
- **External dependencies and risk:** None; clips inside the window are lost on node loss until P10 rebuild

#### MEDIA-B9B-02+B9B-04: Event clip: pre/post-event capture, object storage, link to event, camera, site, tenant

- **Status in first plan:** COVERED
- **Phase:** P7 completion
- **Capability status:** PLANNED(P7)
- **Gap:** Upload integrity was self-declared and upload URLs reusable
- **Solution:** Window [max(start-pre, trigger-30 s), trigger+post] <= 60 s, pre 5, post 15; lease-only claim; POST /internal/v1/evidence/slots gives one PUT bound to sha256 checksum; composite FKs and event_evidence link
- **Where (components, DB, API, UI):** media agent clips.py, ObjectStore; app.video_clips, event_evidence; /internal/v1/media/clips/claim, /clips/{id}/complete, /internal/v1/evidence/slots
- **Acceptance tests:** AC-15, EVD-05 (T-MEDIA-24, T-SEC-58)
- **External dependencies and risk:** S3 provider with conditional PUT and checksum for production

#### MEDIA-B9C-01+B9C-13: Optional continuous cloud recording per camera, off by default and consent-gated

- **Status in first plan:** DEFERRED
- **Phase:** P6 core (event_evidence consent); P10 core (● core gate of this phase)
- **Capability status:** PLANNED(P6, consent gate); DEFERRED(P10)
- **Gap:** Plan cut it; no consent record, preconditions or enable flow
- **Solution:** recording_configs enabled=false; PUT needs entitlement recording.continuous, site continuous_recording consent (composite FK), forwarding on, acknowledged estimate; withdrawal stops <= 60 s; paid use needs G11a-core
- **Where (components, DB, API, UI):** API, media agent; app.recording_configs, consent_records; GET,PUT /api/v1/cameras/{id}/recording, /api/v1/consents; RecordingConfigForm
- **Acceptance tests:** RCD-02, EVD-04 (T-MEDIA-27, T-MEDIA-28, T-MEDIA-42)
- **External dependencies and risk:** Managed S3, owner pricing and legal texts; withdrawal must stop recording fast

#### MEDIA-B9C-02+B9C-07: Recording segment pipeline, recording health and gap reporting

- **Status in first plan:** MISSING
- **Phase:** P10 core (● core gate of this phase)
- **Capability status:** DEFERRED(P10)
- **Gap:** No segmenter, storage pipeline, health status or gap detection
- **Solution:** MediaMTX fMP4 60 s files uploaded by the agent via per-object signed URLs (no store credentials), idempotent on stream+run+seq, 24 h spool; recording status with reasons; gaps by run/seq; recording_days coverage
- **Where (components, DB, API, UI):** media agent recording/*; app.recording_segments, recording_days, camera_channels.recording_status_cached; /internal/v1/media/recordings/{upload-slots,complete}
- **Acceptance tests:** RCD-03 (T-MEDIA-29, T-MEDIA-30, T-MEDIA-35)
- **External dependencies and risk:** S3 for production; an object-store outage relies on the 24 h spool

#### MEDIA-B9C-03: Continuous recording schedules

- **Status in first plan:** MISSING
- **Phase:** P10 core (● core gate of this phase)
- **Capability status:** DEFERRED(P10)
- **Gap:** No recording schedule model
- **Solution:** time_schedules (ScheduleV1, one evaluator) in site timezone; backend expands 24 h of UTC windows into agent sync rec.windows; whole-file rounding <= 60 s; DST vectors
- **Where (components, DB, API, UI):** API schedule.py, media agent windows.py; app.time_schedules, recording_configs.schedule_id; PUT /api/v1/cameras/{id}/recording; shared schedule editor
- **Acceptance tests:** RCD-03 (T-MEDIA-31)
- **External dependencies and risk:** None; DST handled by site-timezone tests

#### MEDIA-B9C-04+B9C-08: Retention settings with plan and legal caps, and automatic deletion

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P7 completion (evidence); P10 core (recordings) (● core gate of this phase)
- **Capability status:** PLANNED(P7); DEFERRED(P10)
- **Gap:** Snapshot and clip days only; no recording class, caps, safe shortening or segment expiry
- **Solution:** Effective = min(configured, plan cap, country cap); shortening after 24 h with preview; expiry in 1000-key batches by app_eraser with the S3 eraser key over all buckets incl. replicas; lifecycle safety net
- **Where (components, DB, API, UI):** retention service, worker --queue erasure; app.retention_policies, catalog.retention_caps, recording_segments; /api/v1/retention-policies, /admin/v1/retention-caps
- **Acceptance tests:** EVD-02, RCD-04 (T-MEDIA-32, T-MEDIA-36, T-EVT-28)
- **External dependencies and risk:** Counsel on country caps (ship empty); provider version deletion support

#### MEDIA-B9C-05+B9C-06: Storage estimation and storage quota with over-quota behaviour

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P10 core (● core gate of this phase)
- **Capability status:** DEFERRED(P10)
- **Gap:** No estimate formula; evidence quota only, no recording quota or over-quota policy
- **Solution:** GB/day = kbps x 0.0108 x hours/24 x 1.01 from measured p50 (else probe, else default), acknowledged; separate recording quota, 80/95 % warn, delete_oldest (>= 24 h kept) or stop_new, 110 % hard stop
- **Where (components, DB, API, UI):** API, worker storage.enforce; media.stream_stats_5m, billing.usage_counters, recording_configs.over_quota_policy; POST /api/v1/recording/estimate; usage bar
- **Acceptance tests:** RCD-04 (T-MEDIA-33, T-MEDIA-34)
- **External dependencies and risk:** None; VBR scenes exceed the estimate, so p95 is shown too

#### MEDIA-B9C-09+B9C-10: Playback timeline and historical search by time and event

- **Status in first plan:** MISSING
- **Phase:** P10 core (● core gate of this phase)
- **Capability status:** DEFERRED(P10)
- **Gap:** No timeline, recorded-playback authorisation or search
- **Solution:** Timeline API and VOD playlist with EXT-X-MAP byte ranges; viewer_sessions.mode=playback; each segment rechecks session, scope and window, then 302 to a 60 s URL; window <= 2 h; event search with coverage
- **Where (components, DB, API, UI):** API, hls.js player; app.recording_segments, viewer_sessions; /api/v1/cameras/{id}/recordings/timeline, /playback-sessions, /recordings/search; /recordings
- **Acceptance tests:** RCD-05 (T-MEDIA-37, T-MEDIA-38, T-MEDIA-39, T-FE-29)
- **External dependencies and risk:** S3 CORS; DST and gap rendering errors

#### MEDIA-B9C-11: Video export of event clips and recording ranges

- **Status in first plan:** MISSING
- **Phase:** P7 completion (bundles); P10 core (ranges) (● core gate of this phase)
- **Capability status:** PLANNED(P7); DEFERRED(P10)
- **Gap:** Not designed; the first design put bundle building on the media agent
- **Solution:** All export kinds run in the backend worker: streaming zip from ObjectStore, every object re-hashed, ES256 JWS manifest from DB rows; evidence_bundle P7, recording_range P10 with pure-Python fmp4.py; 7 d files
- **Where (components, DB, API, UI):** exports module, worker, ObjectStore; app.export_jobs; POST /api/v1/exports, /exports/{id}/access; ExportDialog, /exports
- **Acceptance tests:** EVD-03, RCD-06 (T-MEDIA-40, T-SEC-20)
- **External dependencies and risk:** None; worker CPU and disk bounded by 2 running exports per tenant

#### MEDIA-B9C-12: Recording usage tracking and pricing implications

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P10 core (● core gate of this phase)
- **Capability status:** DEFERRED(P10)
- **Gap:** Recording meter removed; cost model absent
- **Solution:** Meters recording_seconds, storage_bytes.recording, upload and playback bytes, export minutes; cost table with dated sources; meters absent (n/a) before P10; prices only after L4 data
- **Where (components, DB, API, UI):** worker usage jobs; billing.usage_metrics, media.stream_stats_5m; GET /api/v1/usage/metrics, /admin/v1/usage; /usage
- **Acceptance tests:** RCD-04 (T-MEDIA-41)
- **External dependencies and risk:** Owner pricing; provider list prices change

## 3. API operations (12)

Areas: recording. ● = core. Full fields are in [API_SPECIFICATION.md](API_SPECIFICATION.md).

| Operation | Permission | Phase | Core | Summary |
|---|---|---|---|---|
| `POST /api/v1/cameras/{camera_id}/playback-sessions` | recording.play | P10 |  | Open window <= 2 h |
| `GET,PUT /api/v1/cameras/{camera_id}/recording` | recording.read \| recording.manage | P10 |  | Config, status, retention, estimate |
| `DELETE /api/v1/cameras/{camera_id}/recordings` | recording.delete | P10 |  | Delete range (async) |
| `POST /api/v1/cameras/{camera_id}/recordings/clips` | evidence.capture + recording.play | P10 |  | Save clip <= 300 s |
| `GET /api/v1/cameras/{camera_id}/recordings/days` | recording.read | P10 |  | Calendar coverage |
| `GET /api/v1/cameras/{camera_id}/recordings/timeline` | recording.read | P10 |  | Spans, gaps, event markers |
| `DELETE /api/v1/playback-sessions/{playback_id}` | recording.play (creator) | P10 |  | End playback |
| `GET /api/v1/playback-sessions/{playback_id}/index.m3u8` | recording.play (creator) | P10 |  | VOD playlist, relative URIs |
| `GET /api/v1/playback-sessions/{playback_id}/seg/{segment_id}.mp4` | recording.play (creator) | P10 |  | Recheck, then 302 to 60 s URL (fs: Range) |
| `POST /api/v1/recording/estimate` | recording.read | P10 |  | Storage estimate |
| `GET /api/v1/recording/status` | recording.read | P10 |  | Recording health list |
| `GET /api/v1/recordings/search` | recording.read + event.read | P10 |  | Events with recording coverage |

## 4. Data model (3 tables)

Full columns, keys and policies are in [DATABASE_SCHEMA.md](DATABASE_SCHEMA.md).

| Table | Migration | Phase | Purpose | RLS / erasure |
|---|---|---|---|---|
| `app.recording_configs` | 0024 | P10 | Continuous recording settings per camera, off by default | T +E |
| `app.recording_days` | 0024 | P10 | Coverage calendar, gaps and usage | TR +E |
| `app.recording_segments` | 0024 | P10 | Index of cloud recording files | TR +E |

## 5. Acceptance rows (6)

| Id | Title | Phase | Level | Here (stand-in) | Best status here | Pass criterion | Evidence artefact | Covers |
|---|---|---|---|---|---|---|---|---|
| RCD-01 | Recorder historical playback absent and honest | P5; P9+ | L1; L2 | yes for absence | PASS-LOCAL (capability DEFERRED) | No playback.open command, route, nav item or control; registry column unknown until per-model L2 evidence | route and nav scan | T-MEDIA-22, T-SCL-37; B9.A |
| RCD-02 | Continuous recording off by default, consent and preconditions | P10 | L1 | yes in P10. Stand-in: mock NVR | NOT-STARTED (P10); later PASS-LOCAL | New tenants and cameras 0 segments; each missing precondition returns its code; no continuous_recording consent 409 and slot skip; withdrawal stops uploads <=60 s | segment count | T-MEDIA-27, T-MEDIA-28; B9.C, B21 |
| RCD-03 | Segment pipeline, schedules, gaps and outage spool | P10 | L1 | yes in P10. Stand-in: compressed clock, store outage | NOT-STARTED (P10); later PASS-LOCAL | Agent crash at every step: no duplicate rows, no orphan >24 h, bytes equal; store down 30 min = degraded(upload_backlog), all ready after restore, clips first; overnight, DST, exceptions upload only intersecting files, backend down 2 h still follows; injected faults give gap reason +-2 s, schedule off is no gap | index diff | T-MEDIA-29, T-MEDIA-30, T-MEDIA-31, T-MEDIA-35; B9.C |
| RCD-04 | Estimate, quota, deletion and usage | P10 | L1 | yes in P10. Stand-in: CBR fixture, moto | NOT-STARTED (P10); later PASS-LOCAL | Estimate within 5 % for 1 h CBR; 80/95/100/110 % transitions exact, delete_oldest keeps >=24 h, event clips still stored; expired objects and rows gone <=20 min incl. versions; range delete reauth + audit; recording_bytes = sum of ready objects, no double count | quota log | T-MEDIA-33, T-MEDIA-34, T-MEDIA-36, T-MEDIA-41; B9.C, B18 |
| RCD-05 | Timeline, recorded playback authorisation, search | P10 | L1 e2e | partial. Timeline vectors earlier | NOT-STARTED (P10); later PASS-LOCAL | hls.js plays 5 files, a gap, an SPS change, seek error <=1 GOP, PDT within 1 s, else tfdt fallback ADR; other user, tenant, scope, window or revoked session 404/410 at next segment, URL dead after 60 s; index plan at 17M rows; 23 h/25 h days right; 4-camera drift <=500 ms | player trace, EXPLAIN | T-MEDIA-37, T-MEDIA-38, T-MEDIA-39, T-FE-29; B9.C, B19, B25 |
| RCD-06 | Range export, clip rebuild and 24 h soak | P10; soak P10-P11b | L1; L2/L4 | partial. Soak needs 16 cameras | NOT-STARTED (P10); soak AWAITING-HARDWARE | Node killed after event with recording on: clip ready source=recording; range ZIP hashes and ES256 manifest verify, gaps listed; 2 cameras x 1 h correct; 16 cameras 24 h coverage >=99 % of live time, backlog p95 <=120 s | manifest, soak CSV | T-MEDIA-26, T-MEDIA-40 (range), T-MEDIA-49, T-SCL-36; B9.C |

## Decisions referenced in this document

Full text from the decision log, which is authoritative.

- **D-001 Precedence** (P0): Order: owner brief B, lead rulings L1-L17, this log, area annexes, critic section 6, earlier designs, research, original plan. Where an annex, table, endpoint list or test text differs from this log, this log wins; use the alias list. *Why:* One source of truth for the merge. *Replaces:* All area decision lists as separate authorities.
- **D-068 Export execution** (P7 (recording_range P10)): All export kinds (csv, jsonl, evidence_bundle, tenant_data; recording_range in P10) run in the backend worker: streaming stdlib zipfile from ObjectStore, every object re-hashed; manifest built from DB rows and audited hashes and signed by the worker with the manifest key purpose (ES256 JWS). The media agent has no export role. fmp4.py is pure Python, shared via contracts. No PyAV in backend. *Why:* One export path; manifest built from DB rows. *Replaces:* Closes media-C9; from media-D17, secops-D8; replaces Ed25519 signature and agent-built bundles.
- **D-070 Consent gates** (P6): event_evidence consent gates snapshots and clips; without it evidence_mode = none. continuous_recording per site gates P10. Enforced in API and upload-slot issue; withdrawal stops recording <= 60 s. Consent API for event_evidence is P6 core. Texts are drafts. *Why:* M1-SIM and M1-REAL need a snapshot; brief 9 and 21. *Replaces:* from media-D21; moves /consents from P7 to P6.
- **D-141 Codec rules** (P4): H.264 without B-frames. GOP <= 2 s ok, 2-4 warn, 4-10 degraded(long_gop), > 10 unsupported. B-frames unsupported everywhere in v1. H.265 and encrypted detected and reported; record_ai_only and GPU transcode later (P9, P11b). GOP exactly 10.0 s = degraded(long_gop). Producer: the cloud agent takes a 4 s loopback RTSP sample (pure-Python NAL parser in contracts/media) on each new publish session, on codecProps or resolution change, and after >= 2 player codec_unsupported errors. It writes streams.gop_ms, has_b_frames and fps (fps_source=probe). b_frames gives unsupported(b_frames) <= 15 s and 409 codec_unsupported for new viewer sessions. *Why:* One testable rule; WHEP fails on B-frames. *Replaces:* Closes media-C8; from media-D6.
- **D-142 Audio** (P4): Never forwarded or stored in v1. FFmpeg pump strips it (`ffmpeg -an -c copy` from edge loopback path ch_x to loopback path ch_x_v, local user, no ticket; native forward or MediaRelay publishes ch_x_v), else unsupported(audio_present); agent kicks or fails closed. Any change needs separate legal consent. *Why:* Legal risk and codec breakage. *Replaces:* from media-D7; keeps H6.
- **D-146 Placement and reader limits** (P4): Same region, active, report < 20 s, least loaded, sticky. Placement checks max_publishers, max_readers (WHEP+HLS+AI), max_ingress_kbps, max_egress_kbps and max_disk_gb (buffer + continuous spool) in the locked transaction, each at 70 %, reserving one reader when ai_enabled; rehome may fill to 90 % (failover flag on the capacity page). None = pending(no_capacity). Model nodes = ceil(max(fwd/(300x0.7), (tiles+ai_readers)/(300x0.7), pps/50k)) with one node failed. maxReaders 64 per path and 2 sessions per vs; more viewers of one camera unsupported until read replicas (P11b). *Why:* Documented limits, not claims. *Replaces:* Closes scale-C10; from scale R6.
- **D-149 Media tickets** (P4): ES256 mt+jwt, aud media, node-bound. publish 24 h for every pump; tickets never appear in argv; view and support 12 min, ai 6 h; expireAt for all but publish. Path t/{b32}/s/{path_key}. prot publish and ai [rtsp], view [webrtc, hls]. Header only, memory only. *Why:* Critic section 6 kept. *Replaces:* A 15 min and /pub /view names.
- **D-155 Evidence integrity** (P6-P8): Evidence slots are issued after capture: POST /internal/v1/evidence/slots {lease_token,purpose,variant,size,sha256} returns one PUT with x-amz-checksum-sha256, exact Content-Length and If-None-Match:* at the final key; complete requires the store checksum = declared sha256 (integrity ok at write); fs provider does exclusive create plus hash. Export re-hashes every object; 1 % daily re-hash; mismatch alerts. Providers without conditional PUT + checksum fail the ObjectStore contract suite. No legal-admissibility claim. *Why:* Brief B 16. *Replaces:* from secops-D8; replaces self-declared integrity and reusable presigned PUT.
- **D-234 Bitrate guard** (P4): 60 s average kbps per stream. > 1.5x est_kbps for 5 min: update est_kbps, degraded(bitrate_high), no live re-placement. > plan stream.kbps.max for 15 min: customer alert + over_limit usage; stream keeps running. > AIV_MTX_HARD_KBPS (default 8,000) or node ingress > 90 %: only the streams furthest above their estimate go to unsupported(bitrate) and the edge stops them. *Why:* One flooding stream must not starve other tenants. *Replaces:* Closes review MED-19.
- **D-236 GOP-aware player** (P4): viewer-session create and renew return gop_ms. Join and renewal timeouts = max(8 s, gop_ms + 3 s); renewal starts at exp - max(90 s, 3 x timeout). No HLS fallback while ICE is connected and bytes flow ('waiting for key frame'). Latency targets are stated only for GOP <= 2 s. *Why:* A fixed 8 s timeout was shorter than the supported GOP. *Replaces:* Closes review MED-17; fixed 8 s join timeout.
