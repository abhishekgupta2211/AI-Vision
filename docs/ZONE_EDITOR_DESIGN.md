# Zone and rule editor design

> **Status: DESIGN.** Generated on 2026-11-26 from the reviewed blueprint v2. Nothing described here is implemented or tested yet; every capability is PLANNED, SIMULATED-ONLY, HARDWARE-DEPENDENT, PROVIDER-DEPENDENT, CLOUD-DEPENDENT, DEFERRED or UNAVAILABLE until its named test passes.
> Phase(s): P6. Where this document and [DECISIONS_LOG.md](DECISIONS_LOG.md) differ, the decision log wins (D-001).

## Contents

1. Design
2. Gap rows closed by this design
3. API operations
4. Data model
5. Acceptance rows
6. Decisions referenced

## 1. Design

This area has no separate narrative; its design is the set of gap-row solutions below, the operations, tables and acceptance rows listed in this document, and the decisions referenced.

## 2. Gap rows closed by this design (7)

Brief-B sections: 12. Full matrix: [GAP_MATRIX.md](delivery/GAP_MATRIX.md).

#### AI-B12.1+B12.3: Zone editor: polygon draw, edit, delete, multiple zones, rename, colour, camera-specific

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P6 core (● core gate of this phase)
- **Capability status:** PLANNED(P6)
- **Gap:** Polygon tool only; zones hung under one config per module; no colour tokens, zone list, undo or conflict handling
- **Solution:** Zones belong to the camera, rules reference zones; SVG editor with vertex table, keyboard, undo 100, color_token zone-1..8 with dash patterns; 10 zones, 20 rules, 3-32 points; If-Match merge dialog
- **Where (components, DB, API, UI):** packages/zone-editor, backend ai; app.ai_zones, ai_rules; GET /api/v1/cameras/{id}/ai, PUT /cameras/{id}/ai-layout; /cameras/[id]/ai
- **Acceptance tests:** AIM-04 (T-AI-09, T-AI-10, T-AI-13, T-FE-19)
- **External dependencies and risk:** None; colour never carries meaning alone (label and dash required)

#### AI-B12.2: Editor drawn over camera video

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P6 core (● core gate of this phase)
- **Capability status:** SIMULATED-ONLY(P6)
- **Gap:** Snapshot backdrop only; no live video or sample-aspect handling
- **Solution:** VideoBackdrop live or still; container aspect = DAR, SVG viewBox 1000 x 1000/DAR; reference frame (snapshot purpose zone_reference) stored on every save
- **Where (components, DB, API, UI):** zone-editor, player, snapshots; app.snapshots, ai_configurations.scene_ref; POST /api/v1/cameras/{id}/snapshots; VideoBackdrop
- **Acceptance tests:** AIM-05 (T-AI-12)
- **External dependencies and risk:** None; overlay alignment checked by a test-pattern pixel test

#### AI-B12.4+FE-B12-2: Entry, exit and line-crossing rules with line tool and direction

- **Status in first plan:** MISSING
- **Phase:** P6 completion
- **Capability status:** SIMULATED-ONLY(P6)
- **Gap:** No entry/exit semantics, line geometry, direction rule or UI
- **Solution:** Rule types zone_entry/zone_exit on the zone FSM (observed outside first); two-point line, side s=(x2-x1)(qy-y1)-(y2-y1)(qx-x1), direction a_to_b|b_to_a|both, arrow and flip key; offered only if ui_capabilities lists it
- **Where (components, DB, API, UI):** worker rules, contracts, zone-editor LineTool; app.ai_rules type, params.direction; PUT /api/v1/cameras/{id}/ai-layout; RulePanel
- **Acceptance tests:** AIM-08, AIM-09b (T-AI-22, T-AI-24, T-FE-20)
- **External dependencies and risk:** Extra approved clips; doors inside a polygon need the documented option

#### AI-B12.5: Restricted-zone rule with schedule, cooldown, minimum duration, multi-frame confirmation

- **Status in first plan:** COVERED
- **Phase:** P6 core (rule params); P6 completion (schedules) (● core gate of this phase)
- **Capability status:** PLANNED(P6)
- **Gap:** Per-rule scope and schedule editor detail missing
- **Solution:** ai_rules carry severity, schedule_id, min_duration, confirm_n/m, cooldown; RuleForm from JSON Schema ranges; WeekScheduleEditor 7x48 cells with site-timezone label and next-change preview
- **Where (components, DB, API, UI):** worker, contracts, web; app.ai_rules, time_schedules; PUT /api/v1/cameras/{id}/ai-layout; RuleForm, WeekScheduleEditor
- **Acceptance tests:** AIM-04, AIM-08 (T-AI-09, T-AI-25, T-FE-21)
- **External dependencies and risk:** None; DST confusion mitigated by next-change preview

#### AI-B12.6: Normalised coordinates that survive resolution change

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P6 core (● core gate of this phase)
- **Capability status:** SIMULATED-ONLY(P6)
- **Gap:** 0..1 polygon only; distances anisotropic; aspect, SAR and stream change unhandled
- **Solution:** Points 0..1 of the coded frame, 5 decimals; distances in (x*DAR, y); stream_signature compare: identical ok, <= 2 % DAR rescaled, > 2 % review banner, rotation or channel change invalid; geometry-confirm
- **Where (components, DB, API, UI):** contracts geometry, worker, backend; ai_configurations.scene_ref, geometry_state; POST /api/v1/cameras/{id}/ai/geometry-confirm; GeometryBanner
- **Acceptance tests:** AIM-05, AIM-06 (T-AI-11, T-AI-15, T-AI-16, T-FE-22)
- **External dependencies and risk:** Real sub-streams for L2; crop vs squeeze unknowable without a user check

#### AI-B12.7+B12.9: Documented frontend-to-backend-to-worker zone path with validation

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P6 core (● core gate of this phase)
- **Capability status:** PLANNED(P6)
- **Gap:** Renew carried config; no atomic save, revision, apply acknowledgement or full error list
- **Solution:** PUT ai-layout with If-Match writes config_version and revision atomically; renew delta to the worker; applied_config_version shown pending/applied (<= 12 s); RFC 9457 422 codes; shared TS/Python vectors
- **Where (components, DB, API, UI):** web, backend, internal API, worker; ai_config_revisions, ai_camera_runtime.applied_config_version; PUT /api/v1/cameras/{id}/ai-layout, /internal/v1/ai/leases/renew
- **Acceptance tests:** AIM-07, AIM-04 (T-AI-17, T-AI-18, T-AI-09, T-AI-11)
- **External dependencies and risk:** None; apply delay up to 12 s is shown to the user

#### AI-B12.8: Zone versioning so past events stay explainable

- **Status in first plan:** MISSING
- **Phase:** P6 core (revisions, event view); P6 completion (list, restore) (● core gate of this phase)
- **Capability status:** PLANNED(P6)
- **Gap:** Editing a zone changed the meaning of old events
- **Solution:** Immutable ai_config_revisions; event keeps config_version and its detail draws that revision; old-config events accepted until superseded_at + 30 s; restore creates a new version
- **Where (components, DB, API, UI):** backend ai and events, web; app.ai_config_revisions, events.config_version; GET /api/v1/cameras/{id}/ai/revisions[/{version}], POST .../restore
- **Acceptance tests:** AIM-07 (T-AI-19, T-AI-20)
- **External dependencies and risk:** None; revisions are purged after event retention

## 3. API operations (0)

No operation area is owned by this document; see [API_SPECIFICATION.md](API_SPECIFICATION.md).

## 4. Data model (0 tables)

No table is owned by this document; see [DATABASE_SCHEMA.md](DATABASE_SCHEMA.md).

## 5. Acceptance rows (4)

| Id | Title | Phase | Level | Here (stand-in) | Best status here | Pass criterion | Evidence artefact | Covers |
|---|---|---|---|---|---|---|---|---|
| AIM-08 | Rule engine vectors | P6 core presence/intrusion; completion others | L1 unit | yes. Stand-in: synthetic tracks (unit only) | PASS-LOCAL | Line: cross, jitter, U-turn, walk round, fast walker 3 FPS, parallel, ID switch, gap >3 s exact counts; born inside no entry, lost inside no exit, hysteresis none; presence opens once per episode, respects schedule and cooldown; confirm n/m and min duration honoured | vector report | T-AI-21, T-AI-22, T-AI-27; B12, B13 |
| AIM-04 | Layout validation, atomic save, editor operations | P6 core polygon; rest completion | L1 | yes. No stand-in | PASS-LOCAL | >=40 invalid layouts give exact code and JSON pointer, valid round-trip to 5 decimals; second editor 412 and both versions kept; failing rule changes nothing; draw, rename, colour token, duplicate, delete, undo/redo by mouse and keyboard; axe clean; suitability warning for small people | reducer and API report | T-AI-09, T-AI-10, T-AI-13, T-FE-19; B12 |
| AIM-05 | Geometry parity and overlay alignment | P6 core | L1 contract, e2e-live | partial. Stand-in: test pattern 16:9 and 704x576 | PASS-SIMULATED | Point-in-polygon, signed side and simple-polygon equal for all shared vectors (64 lines at 4:3, 16:9, 9:16), same at 640x360 and 1920x1080; arrow perpendicular within 1 degree and equals worker side in 8 orientations; vertex within 1 % of frame size | vectors, screenshots | T-AI-11, T-AI-12, T-AI-14, T-FE-20, T-SCL-40; B12 |
| AIM-06 | Stream change handling | P6 | L1 integration | yes. Stand-in: mock profile switch | PASS-SIMULATED | 14 signature pairs give ok, rescaled, review, invalid; 640x360 to 1280x720 keeps running; DAR change >2 % = review: keeps running, banner, events flagged, confirm clears; channel, rotation or orientation change = invalid: rules paused, alert | matrix report | T-AI-15, T-AI-16, T-FE-22; B12 |

## Decisions referenced in this document

Full text from the decision log, which is authoritative.

- **D-001 Precedence** (P0): Order: owner brief B, lead rulings L1-L17, this log, area annexes, critic section 6, earlier designs, research, original plan. Where an annex, table, endpoint list or test text differs from this log, this log wins; use the alias list. *Why:* One source of truth for the merge. *Replaces:* All area decision lists as separate authorities.
