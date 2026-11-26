# Recorder compatibility and camera management

> **Status: DESIGN.** Generated on 2026-11-26 from the reviewed blueprint v2. Nothing described here is implemented or tested yet; every capability is PLANNED, SIMULATED-ONLY, HARDWARE-DEPENDENT, PROVIDER-DEPENDENT, CLOUD-DEPENDENT, DEFERRED or UNAVAILABLE until its named test passes.
> Phase(s): P5, P9. Where this document and [DECISIONS_LOG.md](DECISIONS_LOG.md) differ, the decision log wins (D-001).

## Contents

1. Design
2. Gap rows closed by this design
3. API operations
4. Data model
5. Acceptance rows
6. Decisions referenced

## 1. Design

This area has no separate narrative; its design is the set of gap-row solutions below, the operations, tables and acceptance rows listed in this document, and the decisions referenced.

### Compatibility status today

No recorder model, firmware or vendor has been validated. Every compatibility claim requires a passing L2 run on the same firmware (see the Compatibility claims row in the plan comparison and the Recorders acceptance rows). Until P9, rows show *untested*.

## 2. Gap rows closed by this design (14)

Brief-B sections: 7, 10. Full matrix: [GAP_MATRIX.md](delivery/GAP_MATRIX.md).

#### EDGE-B7-1+B7-4: ONVIF discovery, manual IP, ONVIF auth, profiles, RTSP acquisition, stream test, main/sub

- **Status in first plan:** COVERED
- **Phase:** P3 core; P9 (L2) (● core gate of this phase)
- **Capability status:** SIMULATED-ONLY(P3); HARDWARE-DEPENDENT(P9)
- **Gap:** None in design; vendor behaviour unproven on hardware
- **Solution:** Kept: discovery, ONVIF auth order, unauthenticated identity check before any credential, one canary per recorder with auth circuit, profile enumeration, stream.test, one forwarded profile per camera (live_profile, default sub)
- **Where (components, DB, API, UI):** edge discovery, recorders/onvif, rtsp/canary; commands discovery.start, recorder.probe, recorder.enumerate, stream.test; recorder wizard
- **Acceptance tests:** AC-05, AC-06, AC-08 (T-EDGE-03, T-EDGE-44, T-EDGE-60)
- **External dependencies and risk:** Hardware for L2; vendor SOAP quirks

#### EDGE-B7-2: Extensible vendor adapters: generic ONVIF/RTSP, Hikvision, Dahua

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P3 core (onvif, generic, hikvision); P3 completion (dahua); P9 (L2) (● core gate of this phase)
- **Capability status:** SIMULATED-ONLY(P3); HARDWARE-DEPENDENT(P9)
- **Gap:** Protocol only; no versioned SPI, capability flags, conformance suite or loading rule
- **Solution:** Keys onvif, hikvision, dahua, generic_rtsp; SPI v1 with caps(), identity(), clock(); in-tree signed adapters only, each passing adapter_contract_suite; read-only verbs by repo test; dahua plus simulator in WP 3.7
- **Where (components, DB, API, UI):** edge recorders/base, registry, simulators; catalog.recorder_compatibility.adapter_key; adapter badge on recorder page
- **Acceptance tests:** REC-01, REC-02 (T-EDGE-43, T-SAAS-25)
- **External dependencies and risk:** Real recorders for claims; adapters first validated only against own simulator

#### EDGE-B7-3: Channel mapping

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P3 core (mapping); P5 completion (duplicate check) (● core gate of this phase)
- **Capability status:** SIMULATED-ONLY(P3)
- **Gap:** Duplicate-image and shared SourceToken risk noted, not designed; deleted channels could revive
- **Solution:** channel_key unique per recorder (partial UNIQUE WHERE deleted_at IS NULL), channel_no display only; missing channel = stream_unavailable(not_found), never auto-deleted; snapshot dHash <= 4 flags same picture
- **Where (components, DB, API, UI):** edge recorders/*, setup_ui; app.camera_channels.channel_key; POST /edge/v1/recorders/{id}/channels; channel picker thumbnails
- **Acceptance tests:** AC-07 (T-EDGE-45, T-EDGE-46)
- **External dependencies and risk:** None; dark scenes look alike, so the check only warns

#### EDGE-B7-5+B7-6: Compatibility registry with evidence, validation status and unsupported-model diagnostics

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P5 completion; P9 (L2 evidence)
- **Capability status:** PLANNED(P5); HARDWARE-DEPENDENT(P9)
- **Gap:** No auth behaviour, stream profiles, evidence runs, firmware retest rule or customer-readable reports
- **Solution:** Five tested_status values plus validation_level; append-only recorder_test_runs; trigger: supported needs a passing L2 run on the same firmware; CompatProbeReport with reason codes, redacted, opt-in attach to a ticket
- **Where (components, DB, API, UI):** platform compat, diagnostics/report; catalog.recorder_compatibility, recorder_test_runs, edge_diagnostics kind=compat; /admin/v1/compatibility*, /api/v1/compatibility
- **Acceptance tests:** REC-03 (T-EDGE-47, T-EDGE-48, T-EDGE-49, T-SCL-31)
- **External dependencies and risk:** Real hardware; firmware variety keeps coverage sparse

#### OPS-B10-1+B10-2: Stable camera ID, customer name, site, recorder, channel number, group, location

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P5 core (identity); P5 completion (groups, labels) (● core gate of this phase)
- **Capability status:** PLANNED(P5)
- **Gap:** Recorder-side and customer names were one field; no floor label; deleted channels could revive
- **Solution:** UUIDv7 id; channel_key identity, a re-enumerated deleted channel gets a new id; user name editable, recorder name kept; shared groups across sites; location_label and floor_label text with facets
- **Where (components, DB, API, UI):** cameras module; app.camera_channels, camera_groups, camera_group_members; GET /api/v1/cameras/{id}, /cameras/facets, /camera-groups; /cameras/[id], /camera-groups
- **Acceptance tests:** CAM-01, ISO-07 (T-EVT-01, T-EVT-07, T-EVT-08)
- **External dependencies and risk:** None; a recorder serial change on swap creates new cameras

#### OPS-B10-3+B10-7: Online/offline status, stream status, last successful frame and last error

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P4 core (derive); P5 core (UI) (● core gate of this phase)
- **Capability status:** PLANNED(P4); PLANNED(P5)
- **Gap:** No separate online dimension, per-value freshness, frame kind or layered last-error record
- **Solution:** Independent online and stream (CameraStatus) dimensions; online only from fresh cloud bytes; any status older than 60 s shows Unknown; last frame from stream_runtime and AI frame age; last error from status_transitions
- **Where (components, DB, API, UI):** domain/status.py, sweeper; camera_channels.status_cached, stream_runtime.last_bytes_at, status_transitions; GET /api/v1/cameras, /cameras/{id}/status-history
- **Acceptance tests:** AC-20, CAM-01, FEX-03 (T-EVT-02, T-EVT-03, T-EVT-04, T-FE-05)
- **External dependencies and risk:** None; cached filters lag up to 10 s; bytes are not frames and are labelled so

#### OPS-B10-4: Resolution, codec, FPS, bitrate and main/sub-stream per camera

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P4 core (probe); P5 completion (display)
- **Capability status:** PLANNED(P5); HARDWARE-DEPENDENT(P9)
- **Gap:** No rule for declared vs measured values; MediaMTX reports no fps
- **Solution:** Every value {value,source,as_of,stale}; ranking cloud probe, AI decode, edge probe; fps null when unmeasured; agent loopback probe writes fps and gop_ms; kbps_60s from agent; live_profile shown
- **Where (components, DB, API, UI):** media agent, AI worker, edge canary; app.streams declared_*, stream_runtime; GET /api/v1/cameras/{id}; SourceBadge
- **Acceptance tests:** CAM-01 (T-EVT-04, T-SCL-38)
- **External dependencies and risk:** Real recorder for declared values; VUI fps is often wrong on real devices

#### OPS-B10-5+AI-B10/11.S: Honest AI status per camera

- **Status in first plan:** MISSING
- **Phase:** P6 core (● core gate of this phase)
- **Capability status:** PLANNED(P6)
- **Gap:** Only idle/starting/running/no_stream/error; no rule order or freshness
- **Solution:** Ordered derivation not_enabled, blocked(reason), scheduled_off, waiting_stream, waiting_capacity, starting, running, degraded, error, unknown(stale_report); fresh = worker last_seen <= 45 s and frame_age <= 15 s
- **Where (components, DB, API, UI):** domain/status.py, AI leases; app.ai_camera_runtime, camera_channels.ai_status_cached; GET /api/v1/ai/status, /cameras/{id}/ai; AiStatusChip
- **Acceptance tests:** AC-20, AIM-10 (T-EVT-05, T-AI-29, T-AI-31)
- **External dependencies and risk:** None; worker silence must show unknown, not error

#### OPS-B10-6: Recording status per camera

- **Status in first plan:** MISSING
- **Phase:** P5 completion (static); P10 core (continuous) (● core gate of this phase)
- **Capability status:** PLANNED(P5); DEFERRED(P10)
- **Gap:** No status model separating recorder, event-clip and continuous recording
- **Solution:** recording{local=recorder_managed_not_reported, event_clips on|off, cloud_continuous}; continuous shows not enabled until P10, then the recording status vocabulary with reasons
- **Where (components, DB, API, UI):** status service; camera_channels.recording_status_cached (0024); GET /api/v1/cameras/{id}; RecordingStatusCard
- **Acceptance tests:** REC-02 (T-EVT-06)
- **External dependencies and risk:** None; 'not enabled' could be read as NVR not recording, so text is explicit

#### OPS-B10-8: Rename, forwarding and AI on/off, stream profile, reconnect, remove

- **Status in first plan:** COVERED
- **Phase:** P4 core (PATCH, reconnect); P5 core (DELETE) (● core gate of this phase)
- **Capability status:** PLANNED(P4); PLANNED(P5)
- **Gap:** Remove side effects on scope rows, AI, rule targets and open video unlisted; removed cameras could revive
- **Solution:** One PATCH edit path (forwarding or AI off kicks via MediaRevocation, media_ack); DELETE in one transaction clears scope rows, group members, rule targets, pauses AI (geometry invalid); never revived
- **Where (components, DB, API, UI):** cameras, ai, media services; app.camera_channels, membership_cameras; PATCH,DELETE /api/v1/cameras/{id}, POST /cameras/{id}/{stream-test|reconnect}
- **Acceptance tests:** CAM-03, ISO-09 (T-EVT-09, T-EVT-01, T-SEC-07)
- **External dependencies and risk:** None; evidence of a removed camera stays until retention

#### OPS-B10-9+B10-10: Camera search, filters and bulk operations

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P5 completion
- **Capability status:** PLANNED(P5)
- **Gap:** List named without filter contract, cursor rules or RLS-safe indexes; no bulk actions
- **Solution:** URL filter contract, keyset cursor, tenant/site btrees, bounded LIKE with leakproof predicates (no pg_trgm under RLS); POST /cameras/bulk <= 200 ids, per-item savepoint result, staggered reconnects, typed confirm
- **Where (components, DB, API, UI):** cameras repo and service; camera_channels search_text, name_norm; GET /api/v1/cameras, /cameras/facets, POST /cameras/bulk; CameraFilterBar, BulkActionBar
- **Acceptance tests:** CAM-02 (T-EVT-10, T-EVT-11, T-EVT-12, T-FE-13)
- **External dependencies and risk:** None; tenants above 10k cameras need a search service later

#### OPS-B10-11: Camera schedules for forwarding and AI

- **Status in first plan:** MISSING
- **Phase:** P5 completion (forwarding); P6 completion (AI)
- **Capability status:** PLANNED(P5)
- **Gap:** Schedules existed only inside AI configuration; no shared object or scope rule
- **Solution:** app.time_schedules with ScheduleV1 evaluator (TS port); 10 s tick; cloud enforces stop by assignment, epoch and kick even if control is down; override <= 24 h; writes need all references in scope (403 schedule_out_of_scope)
- **Where (components, DB, API, UI):** schedule.py, DesiredStateBuilder, media agent; app.time_schedules, camera_channels forwarding/ai_schedule_id; /api/v1/schedules, PUT /cameras/{id}/schedules
- **Acceptance tests:** CAM-04 (T-EVT-13, T-EVT-14, T-FE-21, T-SEC-06)
- **External dependencies and risk:** None; wrong site timezone mitigated by showing the next change in site time

#### OPS-B10-12: Camera-specific AI settings

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P6 completion
- **Capability status:** PLANNED(P6)
- **Gap:** One config per camera and module; no tenant or site defaults, inheritance or reset
- **Solution:** Four-level effective value: module default, tenant, site (ai_module_defaults), camera (NULL = inherit), then rule params; API returns value and source per field and can delete an override
- **Where (components, DB, API, UI):** ai module, worker lease config; app.ai_module_defaults, ai_configurations; /api/v1/ai/module-defaults/{key}, /cameras/{id}/ai-effective/{key}; /cameras/[id]/ai
- **Acceptance tests:** AIM-07 (T-EVT-15)
- **External dependencies and risk:** None; a default change affects many cameras, so the preview shows the count

#### OPS-B10-13: Responsive camera grid and detailed single-camera view

- **Status in first plan:** COVERED
- **Phase:** P4 core (single view); P4 completion (grid); P5 core (camera pages) (● core gate of this phase)
- **Capability status:** SIMULATED-ONLY(P4); PLANNED(P5)
- **Gap:** Detail lacked a fact sheet with sources; live grid had no device-adaptive limits
- **Solution:** Single-camera live view with stats, overlay, snapshot and events rail; LiveGrid 1/4/9/16 capped by deviceMemory with auto-reduce on dropped frames; /cameras card grid and tabbed detail
- **Where (components, DB, API, UI):** apps/web, packages/player; GET /api/v1/cameras/{id}, viewer-sessions; /live, /live/[id], /cameras, /cameras/[id]
- **Acceptance tests:** CAM-05, MED-03 (T-EVT-16, T-FE-16, T-FE-14, T-FE-15)
- **External dependencies and risk:** None; low client RAM caps the grid (gate uses 4 tiles)

## 3. API operations (30)

Areas: admin-compat, cameras, recorders, schedules. ● = core. Full fields are in [API_SPECIFICATION.md](API_SPECIFICATION.md).

| Operation | Permission | Phase | Core | Summary |
|---|---|---|---|---|
| `GET,POST /admin/v1/compatibility` | admin.compat.manage | P5 |  | List; create entry |
| `GET,PATCH /admin/v1/compatibility/{compat_id}` | admin.compat.manage | P5 |  | Detail; edit or publish |
| `GET,POST /admin/v1/compatibility/{compat_id}/test-runs` | admin.compat.manage | P5 |  | Append-only evidence runs |
| `GET /api/v1/cameras` | camera.read | P4 | ● | List, search, filter (basic P4, all filters P5) |
| `POST /api/v1/cameras/bulk` | camera.manage (ai: ai.manage, reconnect: camera.reconnect) | P5 |  | Bulk action <= 200, per-item result [x-profile: off actions protect] |
| `GET /api/v1/cameras/facets` | camera.read | P5 |  | Filter counts |
| `DELETE /api/v1/cameras/{camera_id}` | camera.manage | P5 | ● | Remove: clears membership_cameras, group members, rule targets; pauses AI configs; MediaRevocation; never revived (new id on re-enumeration) |
| `GET /api/v1/cameras/{camera_id}` | camera.read | P4 | ● | Detail; each value {value,source,as_of,stale}; streams[] per profile |
| `PATCH /api/v1/cameras/{camera_id}` | camera.manage (ai_enabled: ai.manage) | P4 | ● | Name, labels, forwarding, profile, ai_enabled (one edit path) [x-profile: forwarding or AI off protect] |
| `GET /api/v1/cameras/{camera_id}/commands/{command_id}` | camera.read | P4 | ● | Result of a camera command without edge.read (added) |
| `POST /api/v1/cameras/{camera_id}/forwarding-override` | camera.manage | P5 |  | Force on or off <= 24 h, or clear [x-profile: force_off protect] |
| `PUT /api/v1/cameras/{camera_id}/schedules` | camera.manage | P5 |  | Assign forwarding and AI schedules; a site-bound schedule of another site = 422 invalid_reference |
| `GET /api/v1/cameras/{camera_id}/status-history` | camera.read | P5 |  | Transitions per dimension |
| `GET /api/v1/cameras/{camera_id}/stream-quality` | camera.read | P5 |  | 5-min quality series and current grade |
| `POST /api/v1/cameras/{camera_id}/{stream-test\|reconnect}` | recorder.manage \| camera.reconnect | P4 | ● | Recorder-to-edge test, or reconnect |
| `GET /api/v1/compatibility` | recorder.read | P5 |  | Published registry |
| `GET /api/v1/recorders` | recorder.read | P3 | ● | List |
| `POST /api/v1/recorders` | recorder.manage | P5 |  | Add manually; edge probes |
| `GET /api/v1/recorders/{recorder_id}` | recorder.read | P3 | ● | Detail with compat match |
| `PATCH,DELETE /api/v1/recorders/{recorder_id}` | recorder.manage | P5 |  | Edit (host change re-identifies) or remove |
| `POST /api/v1/recorders/{recorder_id}/address/confirm` | recorder.manage | P5 |  | Accept or reject pending address |
| `GET /api/v1/recorders/{recorder_id}/channels` | recorder.read | P3 | ● | Enumerated channels and policy mirror |
| `POST /api/v1/recorders/{recorder_id}/channels/register` | camera.manage | P3 | ● | Create cameras, forwarding off |
| `POST /api/v1/recorders/{recorder_id}/compat-report` | recorder.manage | P5 |  | Build redacted unsupported-model report |
| `PUT /api/v1/recorders/{recorder_id}/credentials` | recorder.credentials | P5 |  | Relay sealed candidate credential |
| `POST /api/v1/recorders/{recorder_id}/reassign` | recorder.manage + edge.manage | P5 |  | Move to other edge of same site |
| `POST /api/v1/recorders/{recorder_id}/relocate` | recorder.manage | P5 |  | Search for moved recorder |
| `POST /api/v1/recorders/{recorder_id}/{test\|enumerate\|retry-auth}` | recorder.manage | P3 | ● | Probe, list channels, reset auth circuit under cap |
| `GET,POST /api/v1/schedules` | camera.read \| camera.manage | P5 |  | List; create ScheduleV1; site_id NULL needs scope all; used_by outside scope is null |
| `GET,PUT,DELETE /api/v1/schedules/{schedule_id}` | camera.read \| camera.manage | P5 |  | Read, replace, delete; writes need every reference in scope (D-228) |

## 4. Data model (12 tables)

Full columns, keys and policies are in [DATABASE_SCHEMA.md](DATABASE_SCHEMA.md).

| Table | Migration | Phase | Purpose | RLS / erasure |
|---|---|---|---|---|
| `app.camera_channels` | 0008; 0024 | P3 core | Logical camera; camera_id = channel id | T+D(SELECT, named columns) +E |
| `app.camera_daily_stats` | 0015 | P7 completion | Uptime and AI activity per camera and site-local day | TR +E |
| `app.camera_group_members` | 0008 | P3 core schema; UI P5 | Cameras of a group | T+D(SELECT, named columns) +E |
| `app.camera_groups` | 0008 | P3 core schema; UI P5 | Shared groups; access groups can grant scope | T +E |
| `app.recorder_credentials` | 0008; 0014 candidate | P3 core; rotation P5 | Credential metadata only, no secret column | T +E |
| `app.recorders` | 0008; 0014; 0023 | P3 core; relocation P5; local facts P9 | DVR or NVR at a site | TP(make, model, firmware, state only)+D +E |
| `app.support_grant_cameras` | 0019 | P8 completion | Cameras of a support grant (1-16) | TS+D +E |
| `app.time_schedules` | 0008 | P3 core schema; UI P5 | Reusable ScheduleV1 for forwarding, AI, rules and recording | T+D(SELECT, named columns) +E |
| `catalog.recorder_compatibility` | 0008; 0014; 0023 | P3 core; evidence rules P5; playback facts P9 | Registry per manufacturer, model and firmware | G; repository returns review_status=published to tenants |
| `catalog.recorder_test_runs` | 0014 | P5 completion | Append-only evidence behind every support claim | G; grants to app_platform only |
| `identity.membership_camera_groups` | 0008 | P3 core schema; UI P5 | Access-group allow-list | T+D(SELECT, INSERT, DELETE) +E |
| `identity.membership_cameras` | 0008 | P3 core schema; UI P5 | Direct camera allow-list for scope_mode cameras | T+D(SELECT, INSERT, DELETE) +E |

## 5. Acceptance rows (9)

| Id | Title | Phase | Level | Here (stand-in) | Best status here | Pass criterion | Evidence artefact | Covers |
|---|---|---|---|---|---|---|---|---|
| CAM-01 | Stable identity and field provenance | P5 core | L1 | partial. Stand-in: mock values | PASS-SIMULATED | Same id after rename and re-enumeration; a removed camera is never revived: re-enumeration of its channel_key creates a new id with forwarding and AI off and no scope rows; a channel missing from enumeration becomes stream_unavailable(not_found) and is never auto-deleted; every brief 10 field shows value, source, as_of, stale or 'unknown'; fps null when unmeasured; operations audited | field table | T-EVT-01, T-EVT-04, T-SCL-38; B10 |
| CAM-02 | List, search, filter, groups, bulk | P5 | L1 db, e2e-ui | yes. Stand-in: generated 10k-camera tenant | PASS-LOCAL | Each filter alone and in pairs equals oracle, unicode and % _ escaped, paging stable; index plan and p95 <=150 ms for 10k cameras as app_api (measured here); 201 ids 422, one foreign id fails alone, reconnects >=2 s apart, replay same body; URL filters survive reload; typed remove | EXPLAIN, Playwright trace | T-EVT-10, T-EVT-11, T-EVT-12, T-FE-13; B10 |
| CAM-03 | Forwarding and AI switches, cloud and edge-local | P5 core toggle; local policy WP 5.6 (delegated only before) | L1 media | yes. Stand-in: mock NVR | PASS-SIMULATED | Disable or remove kicks publisher and viewers <=5 s (media_ack), releases lease and counter, evidence stays; remove also clears membership_cameras, group members and rule targets and pauses AI configs; edge-disallowed channel 409 edge_policy_denied (local policy from WP 5.6), forged desired ignored, AI lease refused; local off stops <=5 s | timeline | T-EVT-09, T-EDGE-40; B6, B10 |
| CAM-04 | Schedules with DST and control-plane loss | P5 | L1 | yes. Stand-in: fake clock, WS block | PASS-SIMULATED | Python and TypeScript vectors equal incl. 24:00, overnight, DST gap/fold in 4 zones, exceptions; WS blocked: publisher kicked <=15 s after boundary, re-publish denied, no offline alarm; override <=24 h never beats master switch; editor keyboard operable | vectors, timeline | T-EVT-13, T-EVT-14, T-FE-21; B10, B12 |
| CAM-05 | Camera detail and single view UI | P5; overlay P6 | L1 e2e-live | yes. Stand-in: test-pattern channel | PASS-SIMULATED | Loading, empty, error, stale, forbidden rendered; no serious axe issue at 360 and 1440 px; overlay vertex within 2 px at 3 sizes; stalled video shows last-frame time; no_frame_source handled | screenshots | T-EVT-16, T-FE-16; B10 |
| REC-01 | Adapter contract suite | P3 core (onvif + one vendor); all P3 completion | L1 contract | yes. Stand-in: vendor-fact fixtures by another author | PASS-SIMULATED | onvif, hikvision, dahua, generic_rtsp pass: no credentials in identify, 1 credentialed call in device_info, host rewrite, no userinfo in URLs, SPI v1 caps; standalone Wi-Fi cameras not offered | suite report | T-EDGE-43; B4.3, B7 |
| REC-02 | Read-only recorder access and honest local-recording text | P3 core; P5; P9 | L1 repo; L2 | partial. Stand-in: mock call log | PASS-SIMULATED; L2 AWAITING-HARDWARE | Allowlist of methods and URLs is read-only; mock logs 0 writes through all service profiles; UI audit finds no NVR recording claim, local = recorder_managed_not_reported, cloud recording off with Planned text and no toggle; P9 repeats on a real NVR | call log, text audit | T-SAAS-25, T-MEDIA-21, T-EVT-06; B9.A, B17.10 |
| REC-03 | Compatibility registry and unsupported-model diagnostics | P5 completion | L1 db, security | yes. Stand-in: simulator rows only | PASS-LOCAL (rows SIMULATED-ONLY) | supported without a passing dated L2 run on the same firmware rejected by trigger; unknown firmware shows untested; newer failed run downgrades; UI shows simulated label; duplicate-picture fixture flagged, distinct not; unsupported report has codecs, auth scheme, codes, next steps, no host/user/serial; ticket attach only on explicit id | db report, report sample | T-EDGE-46, T-EDGE-47, T-EDGE-48, T-EDGE-49, T-SCL-31; B7 |
| REC-04 | TP-DVR (coax) and TP-NVR (PoE) and vendor codec runs | P9 | L2 | no. Needs recorders and cameras | AWAITING-HARDWARE | All mandatory steps with evidence per model: coax loss detected <=30 s and 24 h run; PoE camera IP reachability recorded, all channels via NVR LAN IP, unplug code <=30 s; smart codec, H.265 sub and SPS change recorded; local viewer and recording unaffected | run JSON, redacted captures, registry rows | T-EDGE-50, T-EDGE-51, T-MEDIA-17; B4, B7, B26.L2 |

## Decisions referenced in this document

Full text from the decision log, which is authoritative.

- **D-001 Precedence** (P0): Order: owner brief B, lead rulings L1-L17, this log, area annexes, critic section 6, earlier designs, research, original plan. Where an annex, table, endpoint list or test text differs from this log, this log wins; use the alias list. *Why:* One source of truth for the merge. *Replaces:* All area decision lists as separate authorities.
- **D-228 Shared tenant objects** (P5): Writing or deleting a schedule or notification rule requires every current reference and target to be in the caller's AccessScope (403 schedule_out_of_scope / rule_out_of_scope). site_id NULL, all_targets or multi-site targets need scope all. used_by and targets outside scope are hidden (null). A site-bound schedule may be referenced only by objects of that site (422 invalid_reference). *Why:* Site-scoped managers must not edit tenant-wide objects. *Replaces:* Closes SEC-R10.
