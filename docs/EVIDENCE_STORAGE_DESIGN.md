# Evidence storage design

> **Status: DESIGN.** Generated on 2026-11-26 from the reviewed blueprint v2. Nothing described here is implemented or tested yet; every capability is PLANNED, SIMULATED-ONLY, HARDWARE-DEPENDENT, PROVIDER-DEPENDENT, CLOUD-DEPENDENT, DEFERRED or UNAVAILABLE until its named test passes.
> Phase(s): P6 (snapshots), P7. Where this document and [DECISIONS_LOG.md](DECISIONS_LOG.md) differ, the decision log wins (D-001).

## Contents

1. Design
2. Gap rows closed by this design
3. API operations
4. Data model
5. Acceptance rows
6. Decisions referenced

## 1. Design

This area has no separate narrative; its design is the set of gap-row solutions below, the operations, tables and acceptance rows listed in this document, and the decisions referenced.

## 2. Gap rows closed by this design (8)

Brief-B sections: 16. Full matrix: [GAP_MATRIX.md](delivery/GAP_MATRIX.md).

#### MEDIA-B16-01: Snapshot capture

- **Status in first plan:** COVERED
- **Phase:** P6 core (● core gate of this phase)
- **Capability status:** PLANNED(P6)
- **Gap:** None in scope; revised upload path binds checksum and size (SEC-R12).
- **Solution:** AI worker writes clean, overlay, thumb at event time; manual and reference frames via frames/claim; each object one checksum-bound PUT from /internal/v1/evidence/slots (D-155); event_evidence consent gate (D-070).
- **Where (components, DB, API, UI):** AI worker, internal API; app.snapshots, event_evidence; /internal/v1/ai/frames/*, /internal/v1/evidence/slots, /api/v1/cameras/{camera_id}/snapshots; /events/[id]
- **Acceptance tests:** T-MEDIA-43, T-SCL-14 (AC-14), T-SEC-58 (EVD-05)
- **External dependencies and risk:** None locally; S3 provider must support conditional PUT and checksum (open item, P9)

#### MEDIA-B16-06: Event clips stored as evidence

- **Status in first plan:** COVERED
- **Phase:** P7 completion (F17 opens WP 7.5)
- **Capability status:** PLANNED(P7)
- **Gap:** Covered in P7; buffer scope, per-row deadline and verified upload were undefined.
- **Solution:** Media agent cuts [max(start-pre, trigger-30 s), trigger+post] <= 60 s from buffer; claim at trigger+post+4 s; claim_deadline per row; lease 120 s x 3; short = partial with gaps; upload via evidence slots, checksum verified.
- **Where (components, DB, API, UI):** media agent, worker sweeper; app.video_clips, event_evidence; /internal/v1/media/clips/{claim,complete,fail}, /internal/v1/evidence/slots; /events/[id]
- **Acceptance tests:** T-MEDIA-24, T-MEDIA-25, T-SCL-15 (AC-15), EVD-01
- **External dependencies and risk:** None locally; media node loss inside the buffer window loses the clip (node_lost)

#### MEDIA-B16-09: Optional continuous recording as an evidence source

- **Status in first plan:** DEFERRED
- **Phase:** P10 (paid use needs G11a-core)
- **Capability status:** DEFERRED(P10)
- **Gap:** Original plan cut it; brief needs design and integration points now.
- **Solution:** Off by default per camera; recording_configs with continuous_recording consent per site; 60 s fMP4 segments uploaded by the agent via signed slots; playback via viewer_sessions mode=playback; no stub routes before P10 (D-156).
- **Where (components, DB, API, UI):** media agent, worker; app.recording_configs, recording_segments, recording_days; /api/v1/cameras/{camera_id}/recording, playback-sessions; /recordings
- **Acceptance tests:** T-MEDIA-27..31, RCD-02, RCD-03
- **External dependencies and risk:** Object storage and pricing; storage cost may exceed price (RK-21)

#### MEDIA-B16-02: Secure preview and signed download access (incl. 19 secure evidence access)

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P6 core preview; P7 batch and download (● core gate of this phase)
- **Capability status:** PLANNED(P6)
- **Gap:** TTL conflict 5 vs 15 min; scope checked only at mint; no batch thumbs, bulk-view alert or download permission.
- **Solution:** 5 min URLs minted per open with tenant and camera scope rechecked at mint and fs redeem; access-batch <= 100 thumbs, one audit row; download needs evidence.download; nosniff, CSP sandbox; > 500 views/day alerts company admins.
- **Where (components, DB, API, UI):** evidence module, ObjectStore; audit_logs; /api/v1/evidence/{kind}/{id}/access, /evidence/access-batch, /evidence/content/{token}; EvidenceViewer
- **Acceptance tests:** T-MEDIA-44, T-SEC-19, ISO-13
- **External dependencies and risk:** S3; presigned GET not session-bound for 5 min (accepted residual RK-23)

#### MEDIA-B16-03: Evidence retention and deletion

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P7 completion; replicas P8
- **Capability status:** PLANNED(P7)
- **Gap:** Expiry named; no versioned delete, eraser principal, tombstones or retention change rules.
- **Solution:** evidence.expire (10 min) sets deleting; worker --queue erasure (app_eraser, S3 eraser key) removes all versions, tombstone 90 d; retention min(configured, plan cap, country cap), shortening in 24 h; DELETE needs [R] and reason.
- **Where (components, DB, API, UI):** worker (erasure queue), ObjectStore; snapshots, video_clips, retention_policies; DELETE /api/v1/evidence/{kind}/{id}, /retention-policies; /evidence
- **Acceptance tests:** T-MEDIA-32, T-MEDIA-46, T-EVT-28, EVD-02, T-SEC-58
- **External dependencies and risk:** S3 versioning; provider replicas may keep deleted objects up to 35 d (disclosed)

#### MEDIA-B16-07: Evidence export

- **Status in first plan:** MISSING
- **Phase:** P7 completion
- **Capability status:** PLANNED(P7)
- **Gap:** Only CSV export existed; no evidence bundle, manifest or integrity proof; agent-built bundles rejected.
- **Solution:** export_jobs kind evidence_bundle built only by the backend worker: streaming zipfile from ObjectStore, every object re-hashed, manifest from DB rows signed ES256 JWS (manifest key); [I,R]; limits D-067; file 7 d; scope rechecked.
- **Where (components, DB, API, UI):** worker export queue; app.export_jobs; POST /api/v1/exports, /exports/{export_id}/access; /exports, /evidence
- **Acceptance tests:** T-MEDIA-40, T-SEC-20, EVD-03, ISO-14
- **External dependencies and risk:** None; large bundles strain PC RAM, so the zip is streamed

#### MEDIA-B16-08: Evidence audit trail and integrity

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P6 core hash; P7 audit; P8 re-hash (● core gate of this phase)
- **Capability status:** PLANNED(P6)
- **Gap:** Access audit existed; integrity was self-declared and never re-verified.
- **Solution:** sha256 declared at slot issue; complete requires store checksum = declared (integrity ok); hash written to audit at ready; every preview, download and export audited; 1 % daily re-hash with mismatch alert; verify action P8.
- **Where (components, DB, API, UI):** evidence module, worker reconcile job; snapshots, video_clips integrity columns, audit.audit_logs; POST /api/v1/evidence/{kind}/{id}/verify
- **Acceptance tests:** T-MEDIA-45, T-SEC-17, T-SEC-58
- **External dependencies and risk:** None; no legal-admissibility claim; DB/object divergence found only by re-hash

#### MEDIA-B16-04: Object storage abstraction: local filesystem in dev, S3-compatible in production

- **Status in first plan:** COVERED
- **Phase:** P6 core (● core gate of this phase)
- **Capability status:** PLANNED(P6)
- **Gap:** None for the abstraction; bucket classes, replicas and delete rights were missing.
- **Solution:** One ObjectStore contract for fs (exclusive create, hash) and S3; buckets per class and region incl. replicas (D-152); tenant-first random keys with prefix assert; runtime key has no delete; providers without conditional PUT fail.
- **Where (components, DB, API, UI):** infra/objectstore; catalog.regions.buckets; bucket and object_key columns; PUT /internal/v1/evidence/uploads/{token} (fs)
- **Acceptance tests:** T-MEDIA-47, ISO-15
- **External dependencies and risk:** Managed S3 with conditional PUT and checksum; provider choice open until P9

## 3. API operations (13)

Areas: evidence, exports, internal-evidence. ● = core. Full fields are in [API_SPECIFICATION.md](API_SPECIFICATION.md).

| Operation | Permission | Phase | Core | Summary |
|---|---|---|---|---|
| `POST /api/v1/cameras/{camera_id}/snapshots` | evidence.capture (zone_reference: ai.manage) | P6 | ● | Manual or zone-reference frame |
| `GET /api/v1/evidence` | evidence.read | P7 |  | Gallery list |
| `POST /api/v1/evidence/access-batch` | evidence.read | P7 |  | Thumbnail URLs <= 100 |
| `GET /api/v1/evidence/content/{token}` | @session + token | P6 | ● | fs provider only; same session; Range |
| `DELETE /api/v1/evidence/{evidence_kind}/{evidence_id}` | evidence.delete | P7 |  | Delete object, keep tombstone |
| `GET /api/v1/evidence/{evidence_kind}/{evidence_id}` | evidence.read (own zone_reference: ai.manage) | P6 | ● | Metadata and status (kind snapshot\|clip) |
| `POST /api/v1/evidence/{evidence_kind}/{evidence_id}/access` | evidence.read inline \| evidence.download attachment | P6 | ● | Signed preview or download URL |
| `POST /api/v1/evidence/{evidence_kind}/{evidence_id}/verify` | evidence.read | P8 |  | Re-hash object |
| `GET,PUT /api/v1/retention-policies` | retention.manage | P7 |  | Tenant and site retention with effective value and limiter |
| `GET,POST /api/v1/exports` | by kind: event.export, report.export, audit.read, evidence.download, recording.export, tenant.export | P7 |  | List own (CA all); create any export kind; built by the backend worker (D-068) [x-profile protect: CA may export in blocked and closing] |
| `GET,DELETE /api/v1/exports/{export_id}` | requester or company_admin | P7 |  | Status; cancel or delete file |
| `POST /api/v1/exports/{export_id}/access` | as kind | P7 |  | Signed URL; scope rechecked [x-profile protect] |
| `POST /internal/v1/evidence/slots` | @service + lease (D-225: purpose = route, sub = account) | P6 | ● | One single-use PUT per object after capture (D-155); final random key |

## 4. Data model (4 tables)

Full columns, keys and policies are in [DATABASE_SCHEMA.md](DATABASE_SCHEMA.md).

| Table | Migration | Phase | Purpose | RLS / erasure |
|---|---|---|---|---|
| `app.export_jobs` | 0015; 0024 | P7 completion; tenant_data P8 | All asynchronous exports | T+D +E |
| `app.retention_policies` | 0010; 0015; 0016; 0024 | P6 core schema; code P7 | Tenant and site retention; defaults are computed | T +E |
| `app.snapshots` | 0010 | P6 core | Images; row is its own capture queue | T+D +E |
| `app.video_clips` | 0010 | P6 core schema; code P7 | Event and saved clips; row is its own queue | T+D +E |

## 5. Acceptance rows (5)

| Id | Title | Phase | Level | Here (stand-in) | Best status here | Pass criterion | Evidence artefact | Covers |
|---|---|---|---|---|---|---|---|---|
| EVD-01 | Buffer only when required and purged (F17 use) | F17 first task of WP 7.5; use P7 | L1 media | yes. Stand-in: mock NVR | PASS-SIMULATED | View-only camera writes 0 bytes; add, patch, delete of record conf drops no publisher or viewer, recording starts <=GOP+2 s; MediaMTX kill with 300 paths restores record <=15 s and record paths are re-added <=10 s after any restart with a gap reason; disable, revoke, consent withdrawal delete files <=60 s; fallback = record:true + purge + disclosure by ADR | file scan, spike JSON | T-MEDIA-12, T-MEDIA-23, T-SCL-35, F17; B9.B, B27.n |
| EVD-02 | Retention and deletion | P7; caps P8 | L1 | yes. Stand-in: fake clock | PASS-LOCAL | Effective = min(configured, plan, country cap), limiter named, caps empty by default; shortening delayed 24 h and cancellable, plan clamp 7 d notice; deletion runs on the erasure queue (app_eraser, S3 eraser key) removing all versions, objects before rows, crash leaves no orphan, audit count = deleted; tombstone 90 d, access 404; lower cap expires next run | deletion ledger | T-MEDIA-32, T-MEDIA-46, T-SEC-45, T-EVT-28; B14, B16, B21 |
| EVD-03 | Integrity checks and signed evidence bundle | P7 bundle; P8 re-hash | L1 | yes. No stand-in | PASS-LOCAL | Bit flip = mismatch + alert, missing object = missing, audit hash = stored hash; bundle built by the backend worker from DB rows re-hashing every object; ZIP opens, every hash equals manifest, ES256 JWS (manifest key purpose) verifies, one flipped byte, missing file or other-key signature fails; gaps listed; expires 7 d | verifier output | T-MEDIA-45, T-SEC-20, T-MEDIA-40 (bundle); B16, B21 |
| EVD-04 | Consent and legal acceptance records | P2 tos; P6 core event_evidence; P8 | L1 | yes. Stand-in: draft texts | PASS-LOCAL (texts AWAITING-OWNER) | Outdated text 409; rows immutable except withdraw; audited; consent FK carries a fixed kind (and site_id), so a wrong-kind or other-site consent is rejected; withdrawn_at re-checked in the same transaction; without event_evidence consent evidence_mode = none and no slot issued; new version prompts re-acceptance; drafts marked draft | rows, audit | T-MEDIA-42, T-SEC-46; B9, B16, B21 |
| EVD-05 | Upload integrity and versioned erasure | P6 core (upload integrity); P7 (expiry erasure); P8 (replicas) | L1 security | partial. Stand-in: fs and versioned moto | PASS-SIMULATED; real S3 AWAITING-CLOUD | Evidence slot PUT bound to x-amz-checksum-sha256, exact Content-Length and If-None-Match:*: second PUT, wrong hash and wrong size rejected; complete sets integrity ok only when the store checksum equals the declared sha256; fs provider exclusive create plus hash; customer delete, expiry and purge leave zero versions and delete markers in primary and replica buckets; runtime S3 key has no delete | contract suite report, moto version listing | T-SEC-58; D-155, D-222; B16, B19 |

## Decisions referenced in this document

Full text from the decision log, which is authoritative.

- **D-001 Precedence** (P0): Order: owner brief B, lead rulings L1-L17, this log, area annexes, critic section 6, earlier designs, research, original plan. Where an annex, table, endpoint list or test text differs from this log, this log wins; use the alias list. *Why:* One source of truth for the merge. *Replaces:* All area decision lists as separate authorities.
- **D-067 Export limits** (P7): 2 running per tenant, 5 per hour per member; rows <= 100k, 100 MB, 366 d; tenant_data 1 running and 1 full per 7 d with re-auth. Files: 72 h for csv/jsonl, 7 d for bundles, ranges and tenant data. Scope rechecked at run and download. *Why:* Three areas gave different limits. *Replaces:* ops 10/day, media 10/h, saas 15 min URL.
- **D-068 Export execution** (P7 (recording_range P10)): All export kinds (csv, jsonl, evidence_bundle, tenant_data; recording_range in P10) run in the backend worker: streaming stdlib zipfile from ObjectStore, every object re-hashed; manifest built from DB rows and audited hashes and signed by the worker with the manifest key purpose (ES256 JWS). The media agent has no export role. fmp4.py is pure Python, shared via contracts. No PyAV in backend. *Why:* One export path; manifest built from DB rows. *Replaces:* Closes media-C9; from media-D17, secops-D8; replaces Ed25519 signature and agent-built bundles.
- **D-070 Consent gates** (P6): event_evidence consent gates snapshots and clips; without it evidence_mode = none. continuous_recording per site gates P10. Enforced in API and upload-slot issue; withdrawal stops recording <= 60 s. Consent API for event_evidence is P6 core. Texts are drafts. *Why:* M1-SIM and M1-REAL need a snapshot; brief 9 and 21. *Replaces:* from media-D21; moves /consents from P7 to P6.
- **D-152 Object layout** (P6): Buckets per class and region in catalog.regions.buckets {evidence, recordings, exports, logs, artifacts, replicas[]}; tenant-first server-chosen random keys; ObjectStore asserts the tenant prefix. The runtime S3 key has no delete; expiry and purge iterate every bucket incl. replicas (version lifecycle <= 35 d) with the eraser key (D-222). fs in dev, S3 in production, same contract tests. *Why:* Plan change needs no copy. *Replaces:* Closes media-C5; from media-D18.
- **D-155 Evidence integrity** (P6-P8): Evidence slots are issued after capture: POST /internal/v1/evidence/slots {lease_token,purpose,variant,size,sha256} returns one PUT with x-amz-checksum-sha256, exact Content-Length and If-None-Match:* at the final key; complete requires the store checksum = declared sha256 (integrity ok at write); fs provider does exclusive create plus hash. Export re-hashes every object; 1 % daily re-hash; mismatch alerts. Providers without conditional PUT + checksum fail the ObjectStore contract suite. No legal-admissibility claim. *Why:* Brief B 16. *Replaces:* from secops-D8; replaces self-declared integrity and reusable presigned PUT.
- **D-156 Continuous recording** (P10): Design and integration points now, build P10, off by default per camera. No stub routes, meters or controls before P10; Recording tab shows Planned. Permissions and entitlement keys reserved in contracts only. *Why:* Brief B 9.C without fake controls. *Replaces:* Closes media-C3, media-C10; from media-D25.
- **D-222 Eraser principal** (P1 helper, P7 expiry, P8 purge): Erasure (evidence expiry, customer evidence delete, tenant purge) runs only in `worker --queue erasure` with DB role app_eraser (LOGIN, NOBYPASSRLS; AIV_DB_ERASER_DSN) and S3 eraser key (AIV_S3_ERASER_KEY_FILE: DeleteObject, DeleteObjectVersion, ListBucketVersions, AbortMultipartUpload on t/* in every bucket incl. replicas). Every tenant_id table gets erase_select and erase_delete TO app_eraser (tenant predicate) and grants; class P/D via listed definers. The runtime S3 key has no delete. expected_catalog.py classifies every table delete|anonymise|retain; unlisted = CI failure. *Why:* A definer purge could certify an erasure that did not happen; the runtime key cannot delete versions. *Replaces:* Closes SEC-R02, SEC-R03; replaces purge allowlist and runtime canary.
- **D-225 Token typing and key purposes** (P3-P8): Every JWT/JWS has typ and aud: device dt+jwt aud edge; lease lease+jwt aud internal with purpose ai|frame|clip, sub=service_account_id, fence or job id; media mt+jwt aud media; manifest; probe; RevocationNotice rev+jws. Verifiers require typ, aud, purpose = route and sub = authenticated account. Keyring purposes device_token, lease, media_ticket, manifest, probe, revocation; each process loads only the purposes it signs. The revocation key certificate (120 d validity, 90 d rotation) is signed by one of the 2 pinned offline Ed25519 update keys; online keys cannot extend the chain. *Why:* Blocks cross-type replay; online keys cannot extend wipe authority. *Replaces:* Closes SEC-R13; folds the RevocationNotice key overlap.
