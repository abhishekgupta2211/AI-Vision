# Changelog

> **Status: RECORD.** One entry per work package or milestone, newest first. Labels follow the capped status vocabulary (D-003, D-238).

## Unreleased: P1 events, AI zone editor, notifications and live reconnect in the web app (2026-12-02)

- **Added (web app, frontend/apps/web):** Events list (status and camera filters in the URL, exact `(occurred_at, id)` paging) and event detail (snapshot behind `evidence.read`, Acknowledge and Resolve behind `event.ack`); in-app notifications bell (15 s poll while visible) and page; AI detection card and zone editor per camera (`/cameras/[id]/ai`: polygon over the live video, drag, keyboard and coordinate table, client checks equal to the API's, crossing edges refused); "Open events" on the dashboard; the live player reconnects by itself (new viewer session, capped backoff, gives up after 2 min) when a playing stream drops.
- **Changed:** person detection honours an optional zone (ai-engine rules.py; intrusion still needs one); events API takes an optional `before_id` cursor and refuses zones with crossing edges.
- **Tests run:** web e2e suite (tests/e2e) in Microsoft Edge against the real local stack, including a new events test that drives the AI ingest through the internal API, tenant isolation and viewer-role gating; ai-engine unit tests. Exact counts: docs/phases/phase-1-progress.md.
- **Label:** PASS-SIMULATED at best (mock recorder, loopback media node; inference real, events posted by a test AI worker)

## Unreleased: P1 security review, two fix rounds (2026-12-02)

- **Changed after an adversarial review (23 confirmed findings) and two verified fix rounds:** separate signing keys and per-component service tokens (each process loads only what it uses; production refuses weak or shared tokens); short, purpose-bound AI leases re-checked against the camera at ingest; publish tickets bound to edge device and a per-camera publish epoch (revoked edge tickets refused, stale publishers kicked, ticket-expiry kicks, overridePublisher off); viewer sessions tied to the login session and ended on logout, session revoke, access loss and expiry (10 s grace), at most 2 media sessions per viewer session; media agent restart sweep with retries; AI reads optionally limited to listed worker addresses; tickets and recorder passwords kept off FFmpeg command lines where FFmpeg allows it (stdin); client address taken only from trusted proxies (right-to-left walk) and a Caddyfile template for production; body limits on every app, bounded edge reports; login and registration limits that count refused requests, constant-work password checks, global registration ceilings; NUL and control characters answer 422 instead of 500; recorder adoption pinned to edges paired after the recorder lost its owner.
- **Added:** migrations 0010-0013 (applied to the dev database), `scripts/py/gen_service_token.py`, docs/deployment/client-address-and-keys.md, infrastructure/caddy/, the Edge Connector FFmpeg pump as the default for `run` (`--pump logging` keeps the decisions-only forwarder), `scripts/py/demo.py` (local demo data through the public interfaces).
- **Deferred with reasons (owner decisions):** the edge publish ticket is still on FFmpeg's command line (FFmpeg takes output URLs only as arguments); an email-wide login lockout from unknown addresses needs an unlock-mail flow; the 'cameras' scope mode stays defined but resolves to deny (D-020/D-021); the daily publish-ticket renewal drops viewers for 1-3 s (the player now reconnects); sizing of the global registration ceiling.
- **Tests run:** backend, media agent, ai-engine, edge pump, tests/edge (with AIV_EDGE_HEAVY=1), tests/repo, tests/media (MediaMTX + FFmpeg + Edge) under the heavy lock; every fix has a regression test that fails on the old code. Exact counts: docs/phases/phase-1-progress.md.
- **Label:** PASS-SIMULATED at best; review residuals listed above

## Unreleased: Phase 1 foundation (2026-11-27 to 2026-12-02, commits 245b55c..dd6eaf9)

- **Added:** backend and PostgreSQL foundation (migrations 0001-0009, RLS on every tenant table, definer functions, audit hash chain), registration with mailbox proof, login, sessions and re-auth, sites, edge pairing with a 6-digit match code, recorders and cameras, live video through MediaMTX with node-local tickets and revocation kicks, the AI pipeline with real YOLOX-Tiny on the live stream (zone intrusion, snapshots, events, in-app notifications), the one-command local stack (`scripts/py/devstack.py`), the customer web app (Next 16) and the Edge Connector foundation (DPAPI vault, pairing CLI, target policy, agent loop) with the mock recorder simulator.
- **Label:** PASS-SIMULATED at best (no real recorder, no cloud)

## Unreleased: G0-core closed (2026-11-27)

- **Changed:** the owner accepted decisions C-1, C-2 and C-3 ("Haan, accept"; docs/delivery/APPROVALS.md A-4):
  - ADR 0004 P0-3a fallback Accepted (C-1); ADR 0005 P0-6 rtt250 fallback Accepted (C-2: exact rtt250 re-measured in WP 4.5 after the WP 3.3 fault proxy is corrected); the P4 default pump stays Proposed until C-4;
  - P0-3a and P0-6 evidence now record FALLBACK-ADR (proofs unchanged), through `scripts/py/amend_p0_evidence.py --owner-acceptance`;
  - GOV-01 PARTIAL -> PASS-SIMULATED; GOV-04 PASS-SIMULATED accepted for G0-core (C-3);
  - WP 0.3 done; WP 3.3 and WP 4.5 carry the C-2 follow-ups; WP 4.0, 4.1 and 4.4 carry the C-1 conditions; AC-17 now asserts the realised rtt250 link;
  - design documents (MEDIA_STREAMING_DESIGN, RECORDING_ARCHITECTURE, RK-06) state that the FFmpeg pump is loopback-only (C-1); README refreshed;
  - local annotated tag `phase-0-core`.
- **Tests run:** repo tests 35 passed, 0 failed (new checks: GOV-01 derived from the spike statuses; FALLBACK-ADR needs the accepting decision id; row history and per-gate values), each new check mutation-tested; acceptance script re-run twice, second run changed nothing.
- **Verified:** two read-only verification workflows checked this change (3 reviewers + critic, then a fix confirmer + fresh skeptic); every finding was fixed before the commit (REVIEW_LOG 8.1).
- **Label:** G0-core CLOSED (PASS-SIMULATED at best); G0-full PARTIAL; Phase 1 NOT STARTED

## Unreleased: Phase 0 close-out (2026-11-27)

- **Changed after an independent read-only review** (3 reviewers: evidence integrity, G0 gate table, security and footprint; findings in docs/delivery/REVIEW_LOG.md section 8):
  - evidence amended by `scripts/py/amend_p0_evidence.py`, every change recorded in an `amendments` field: P0-5 and P0-7 now declare their stand-in apps, so their status is capped at PASS-SIMULATED; the guard fast suite declares its injected readings (PASS-SIMULATED); P0-3a records the lasting firewall side effect; P0-1 no longer contains the Windows account name; P0-8 and ram.json state four deviations from the Profile M spec and one peak definition;
  - ADR 0004 and ADR 0005 made consistent with each other and with D-111 (Proposed fallbacks; the native forward's UDP binds need an owner decision before WP 4.0; the accidental firewall rules are not a mitigation);
  - WORKPACKAGES Size and Heavy-min filled for all 75 packages (estimates; P0 heavy minutes measured) with per-gate sums for the owner's time-box check;
  - capacity model: bf16 sensitivity row and Phase 0 measured values (tag M, PC only);
  - `scripts/AivEnv.ps1` redirects pnpm's state dir with pnpm's own names and `XDG_STATE_HOME`; `scripts/Audit.ps1` checks `%LOCALAPPDATA%\pnpm-state` and fails on missing protected keys;
  - repo tests: rtsps in the secret scan, a check for user-profile paths and account names, status headers, PROJECT_STATUS vs evidence.
- **Added:** docs/delivery/APPROVALS.md (owner approvals with SHA-256 of the approved files and the bootstrap deviations), docs/phases/phase-0.md (Phase 0 report), docs/evidence/GOV-01, GOV-02, GOV-04 result.json.
- **Tests run:** repo tests and capacity tests (results in docs/phases/phase-0.md section 10).
- **Label:** PHASE 0 DONE; G0-core then AWAITING-OWNER (closed by the next entry)

## Unreleased: WP 0.3 and 0.4 spikes (2026-11-26 to 2026-11-27)

- **Added:** spike tests under `tests/spikes/`, evidence under `docs/evidence/spikes/`, findings in ADR 0002, 0004, 0005, 0007, 0013 and 0014. One spike at a time under the heavy lock.

| Spike | Result | Proofs | Peak private (MB) | Commit |
|---|---|---|---|---|
| P0-1 PostgreSQL, RLS, definer, restore | PASS-LOCAL | 17/17 | 71 | d3d9659 |
| P0-2 mock recorder loop | PASS-SIMULATED | 9/9 | 209 | 219cfa6 |
| P0-3a RTSPS forward and auth hook | FAIL (native forward not TCP-only), now FALLBACK-ADR (ADR 0004, accepted C-1) | 12/13 | 291 | 3012657 |
| P0-6 throttled uplink and rtt250 | FAIL (rtt250 not realised exactly), now FALLBACK-ADR (ADR 0005, accepted C-2) | 13/14 | 387 | f903ce4 |
| P0-4 detector benchmark | PASS-SIMULATED | 13/13 | 451 | 4b64445 |
| P0-5 Next.js build RAM | PASS-SIMULATED (after close-out cap) | 4/4 | 1,934 default, 1,412 capped | b769dec |
| P0-3b WHEP playback in Edge | PASS-SIMULATED | 7/7 | 626 | 78a5134 |
| P0-8 M1 footprint, Profile M | PASS-SIMULATED, frame-age p95 0.629 s, min available 589 MB | 17/17 | 1,195 | d0cb6aa |
| P0-7 service worker under the dev CA | fact recorded, PASS-SIMULATED (after close-out cap) | 9/9 | 399 | 7702779 |

- **Tests run:** the spike suites above, each under `scripts\aiv.ps1 heavy`; heavy-lock minutes measured: about 129 in total.
- **Label:** PASS-SIMULATED at best (stand-ins: mock recorder, loopback network, spike web app)

## Unreleased: WP 0.5 capacity model (2026-11-27)

- **Added:** `docs/capacity/model.py` and `model.json` (L/E/M tags, f32 default), `tests/repo/test_capacity.py` (3 tests). Commit 8a730e3.
- **Label:** PASS-LOCAL (repo test); price classes and node budgets still open (G0-full)

## Unreleased: WP 0.0 and 0.1 guards and bootstrap (2026-11-26)

- **Added:** `scripts/aiv.ps1` (env, guard, heavy, preflight, verify-locks, bootstrap, audit, doctor, test), the heavy lock with RAM and disk guards (D-012), pre-install gates, the uv workspace with six stub packages, `tests/acceptance/max_status.py` and the repo tests.
- **Installed:** the approved manifest only (7 tools, 31 wheels, 50 npm packages), every pin re-verified before install (89 checks), PostgreSQL attestation verified.
- **Tests run:** guard suite 18/18 plus the real 480 s lock wait (exit 75); doctor -Strict 18/18; repo tests.
- **Label:** PASS-LOCAL (real lock wait); guard decisions PASS-SIMULATED (injected readings)

## Unreleased: Phase 0 clarifications (2026-11-26)

- **Changed:** D: free space re-measured with PowerShell: 158,248,349,696 bytes (147.38 GiB) free at 16:57 IST, after an earlier same-day reading of 13.7 GiB. The bootstrap requires at least 10 GiB free.
- **Added to the manifest:**
  - section 10: provenance of the theseus-rs PostgreSQL build (official git source with commit check, public CI, Sigstore-signed SLSA provenance and SBOM attestations for the exact digest) and of the FFmpeg-Builds build (official FFmpeg release/9.0 commit, public CI, published before the repository transfer, no signed attestation);
  - section 11: install gates that re-verify all 88 pins against live metadata immediately before installation and block anything outside the manifest.
- **Tests run:** none (metadata only, no downloads).
- **Label:** AWAITING OWNER APPROVAL

## Unreleased: Phase 0 final safety review (2026-11-26)

- **Added:** hash-pinned lock files, as data only:
  - `scripts/toolchain.lock.json`: 7 tools, with exact size and SHA-256;
  - `scripts/locks/phase0-python.lock.txt`: 31 wheels, exact version and SHA-256, for `uv pip sync --require-hashes`;
  - `scripts/locks/phase0-web/` (package.json and pnpm-workspace.yaml): every one of the 50 npm packages pinned exactly through direct versions and overrides;
  - `scripts/locks/phase0-npm-expected.json`: SHA-512 integrity values.
- **Added:** a read-only system baseline (counts and hashes only) in git-ignored `.local/preflight` for the before/after audit.
- **Changed:** `av` (PyAV) is excluded on the owner's instruction; P0-8 decodes through the LGPL FFmpeg. The manifest now covers 31 wheels (166,397,709 bytes), about 530-600 MB of downloads and about 1.9-2.9 GB on disk. TEMP, TMP and the Playwright path are redirected under `.local`.
- **Tests run:** lock-file verification against live publisher metadata. 88 pins checked, 0 failures; no npm install scripts.
- **Label:** AWAITING OWNER APPROVAL

## Unreleased: Phase 0 download manifest (2026-11-26)

- **Added:** `docs/phases/PHASE0_DOWNLOAD_MANIFEST.md`, the complete manifest:
  - 7 tools and model files, 32 Python wheels and 50 npm packages, each with URL, size, SHA-256 (npm: SHA-512, since the registry publishes no SHA-256), licence, disk, RAM, reason and mandatory flag;
  - totals, administrator requirements, background processes, ports and outbound hosts;
  - the results of five independent metadata-only reviews and the read-only pre-flight checks.
- **Changed:** PHASE0_CHECKLIST now points to the manifest. D: free space corrected to 13.7 GiB.
- **Tests run:** none (no downloads, no code).
- **Label:** AWAITING OWNER APPROVAL

## Unreleased: Phase 0 preparation (2026-11-26)

- **Added:** `docs/phases/PHASE0_CHECKLIST.md`: G0 gates, work packages and dependencies, spike pass criteria, RAM plan, the download manifest with publisher SHA-256 values awaiting owner approval, blockers and stop conditions.
- **Changed:** evaluation clips moved out of the Phase 0 download (needed only in WP 6.5b), so that P0 spikes use synthetic frames.
- **Tests run:** none (no code yet).
- **Label:** PREPARED

## Unreleased: documentation baseline (2026-11-26)

- **Added:** complete design documentation set generated from the reviewed blueprint v2: gap matrix (273 rows), decision log (239 decisions), database schema (144 tables), API specification and `contracts/api_catalogue.yaml` (341 operations), roadmap (P0-P11b), work packages, `gates.yaml`, acceptance matrix (157 rows), risk register, external needs, owner decisions, ADR records, archived design inputs.
- **Changed:** nothing (first commit).
- **Tests run:** documentation consistency checks only (see docs/delivery/REVIEW_LOG.md section 7). No application test exists yet.
- **Label:** DESIGN
