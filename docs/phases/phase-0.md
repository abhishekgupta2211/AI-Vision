# Phase 0 report: audit, plan, spikes

> **Status: PHASE 0 DONE, G0-core CLOSED (2026-11-27; owner accepted decisions C-1 to C-3; local tag `phase-0-core`).** Branch `build/poc-phases-0-8`, local git only, nothing pushed. Phase 1 has not started. Every status below is capped by `tests/acceptance/max_status.py`: a run with any simulated component claims at most PASS-SIMULATED.

**In one paragraph.** The toolchain was installed from the owner-approved manifest only (commit 7ef947b): 7 tools, 31 Python wheels, 50 npm packages, every pin verified, PostgreSQL attestation verified. The RAM and disk guards and the heavy-job lock were built and tested before any heavy work. Nine spikes ran one at a time. Seven pass (one at PASS-LOCAL, six at PASS-SIMULATED, one of them a recorded fact). Two fail one proof each (P0-3a, P0-6); the owner accepted their fallback ADRs, so they record FALLBACK-ADR. P0-8 showed that the whole M1 stack fits this 7.97 GB PC: frame age p95 0.63 s, at least 589 MB RAM free. An independent review then found 27 issues, mostly about documentation honesty. The fixable ones were fixed in the close-out commit. The owner then accepted decisions C-1 to C-3, which closed G0-core; five decisions (C-4 to C-8) remain open (section 11).

## 1. Implemented

| Work package | What exists now | State |
|---|---|---|
| WP 0.0 repo and guards | `scripts/aiv.ps1` CLI (env, guard, heavy, preflight, verify-locks, bootstrap, audit, doctor, test); per-process environment that keeps TEMP, caches and tool data inside `D:\AI Vision`; heavy lock with RAM guard (warn < 700 MB, refuse < 200 MB or > 90 % commit) and disk guard (refuse < 8 GiB heavy, < 10 GiB bootstrap); lock wait 480 s then exit 75; uv workspace with six stub packages | done |
| WP 0.1 bootstrap | Pre-install gates (live metadata for every pin, lock files unchanged since 7ef947b), verified download and extraction of 7 tools, `uv pip sync --require-hashes` of 31 wheels, frozen pnpm install of exactly 50 packages with scripts disabled | done |
| WP 0.2 documents | 87 design documents (commit 7644e8b), updated at this close-out | done |
| WP 0.3 spikes | P0-1, P0-2, P0-3a, P0-3b, P0-4, P0-6, P0-8 with evidence JSON and ADR findings | done (two owner-accepted fallbacks) |
| WP 0.4 web spikes | P0-5 (Next.js build RAM), P0-7 (service worker fact) | done |
| WP 0.5 capacity | `docs/capacity/model.py` and `model.json`, f32 default, bf16 sensitivity row, measured PC values (tag M) | review (price classes and node budgets open) |

No product feature is implemented. Phase 0 builds tooling, measurements and decisions only (roadmap P0 objective).

## 2. Files

- **Scripts:** `scripts/aiv.ps1`, `AivEnv.ps1`, `Heavy.ps1`, `Preflight.ps1`, `VerifyLocks.ps1`, `Bootstrap.ps1`, `Audit.ps1`, `Doctor.ps1`, `tests/Guard.Tests.ps1`, `py/amend_p0_evidence.py`, `py/fill_wp_sizes.py`.
- **Locks (frozen since 7ef947b):** `scripts/toolchain.lock.json`, `scripts/locks/*`.
- **Database:** `infrastructure/db/bootstrap.sql` (8 roles).
- **Workspace:** `pyproject.toml` plus `contracts/`, `backend/`, `edge-connector/`, `ai-engine/`, `media/agent/`, `simulators/` stubs; `frontend/` skeleton.
- **Tests:** `tests/acceptance/max_status.py`; `tests/repo/test_repo.py`, `test_capacity.py`; `tests/spikes/` (one test per spike plus helpers: mock recorder, cloud/edge configs, TCP shaper, WHEP client, footprint stand-ins, detector worker).
- **Evidence:** `docs/evidence/spikes/P0-*.json`, `ram.json`, `GOV-01/`, `GOV-02/`, `GOV-04/` row results, `guard/`, `doctor/`, `preflight/`, `bootstrap/`.
- **Decisions:** ADR 0002, 0004, 0005, 0007, 0013, 0014 updated with findings; `docs/delivery/APPROVALS.md`; OWNER_DECISIONS section 0; REVIEW_LOG section 8.
- **Git-ignored on this PC:** `.tools/` (754 MB), `.local/` (venv, caches, spike runs, heavy-lock run records, raw samples).

## 3. Database (P0-1 proof, no product schema yet)

PostgreSQL 18.7 on 127.0.0.1:15432, started and stopped by the spike. Proven: RLS ENABLE + FORCE with `app.tenant_id()` from a transaction-local setting; zero rows without tenant context; the 8 roles with no runtime superuser or BYPASSRLS; a SECURITY DEFINER function without a matching policy affects 0 rows (the D-221 risk is real, so the DEFINER_ACCESS generator is needed); `GRANT app_definer TO app_owner WITH INHERIT FALSE, SET TRUE`; definer functions live in schema `authn`; `uuidv7()`; dump and restore as `app_backup`. Migrations 0001-0026 are still design only (P1 onward).

## 4. APIs

None. Phase 0 has no product endpoint by design. Stand-ins used only inside P0-8: a minimal FastAPI app with RLS-checked reads, and an auth-hook stub for MediaMTX.

## 5. Frontend (spike only)

P0-5: Next.js 16.4.6 with TypeScript 7.0.2, Tailwind 4.3.5 and Biome 2.6.9 builds a 4-route spike app. Peak process-tree private memory 1,934 MB at default workers and 1,412 MB with workers capped at 2 (MB = 10^6 bytes); TypeScript 7 runs inside `next build`. P0-7: a push-only service worker does **not** register under the untrusted dev CA with `ignore_https_errors` alone; it does with `--ignore-certificate-errors-spki-list` (recorded fact, no web-push decision).

## 6. Edge (spike only)

No Edge Connector code yet (P3). The P0-3a and P0-6 spikes ran an edge-side MediaMTX on loopback and compared the two pumps (section 7).

## 7. Media

- **P0-2:** the mock recorder (MediaMTX serving a looped synthetic H.264 file on 127.0.0.77) behaves like a camera: exact 0.1 s RTP steps across loop points, no sequence loss.
- **P0-3a:** RTSPS ingest with pinning works (wrong fingerprint refused in the handshake). The 1.21.4 native forward is **not TCP-only**: it binds UDP on all interfaces before falling back to TCP. It needs `udpMaxPayloadSize` of at least the RTP packet size plus 10. Its debug log leaks credentials. The FFmpeg pump is TCP-only but cannot pin. The auth hook allows on any 2xx, checks only at session start, and reports `rtsp` for RTSPS. Revocation = kick + deny.
- **P0-6:** after a 30 s link cut the native forward is live again in 0.55 s and the FFmpeg pump in 8.7 s; both meet the G4 recovery rule. Neither gives usable video under a sustained throttle below bitrate. The rtt250 case ran on a harsher link than specified (one-way p50 137-138 ms).
- **P0-3b:** WHEP playback in the installed Edge: first frame 1.56 s, 300 of 300 frames decoded, ICE on loopback.

## 8. AI

P0-4 on synthetic frames (no camera footage): YOLOX-Tiny 416 f32, model hash equal to the pin, tensor names checked. p50 on this PC: OpenVINO 81.1 / 46.2 / 23.3 ms at 1 / 2 / 4 threads; ONNX Runtime 76.0 / 47.8 / 39.2 ms. OpenVINO is preferred at 4 threads; the final choice comes from the P6 evaluation rows. Inside the full P0-8 stack the AI stand-in sampled 3 fps from a 10 fps pipe (deviation recorded).

## 9. Tests run

| Suite | Command | Result |
|---|---|---|
| Repo tests | `.local\.venv\Scripts\python.exe -m pytest tests\repo -q -p no:cacheprovider` | see section 10 |
| Guard (fast) | `scripts\aiv.ps1 test guard` | 18/18 (decisions use injected readings: PASS-SIMULATED) |
| Guard (real 480 s lock wait) | `scripts\aiv.ps1 test guard -Full480` | exit 75 after 480.6 s (PASS-LOCAL) |
| Doctor | `scripts\aiv.ps1 doctor -Strict` | 18/18 ok |
| Pre-install gates | `scripts\aiv.ps1 verify-locks` | 89 checks, 0 failures; PostgreSQL attestation verified |
| Spikes | `scripts\aiv.ps1 heavy -Label <id> -- python -m pytest tests\spikes\test_p0_*.py` | table in section 10 |

## 10. Test results

| Spike | Status | Proofs | Peak private MB | Min available MB | Heavy min | Evidence |
|---|---|---|---|---|---|---|
| P0-1 PostgreSQL and RLS | PASS-LOCAL | 17/17 | 71 | see run record | 11 | spikes/P0-1.json |
| P0-2 mock recorder | PASS-SIMULATED | 9/9 | 209 | 57 (other programs; two 4 s dips) | 8 | spikes/P0-2.json |
| P0-3a RTSPS forward and hook | FALLBACK-ADR (ADR 0004, accepted C-1) | 12/13 | 291 | see run record | 10 | spikes/P0-3a.json |
| P0-3b WHEP in Edge | PASS-SIMULATED | 7/7 | 626 | 688 | 3 | spikes/P0-3b.json |
| P0-4 detector benchmark | PASS-SIMULATED | 13/13 | 451 | see run record | 14 | spikes/P0-4.json |
| P0-5 Next.js build | PASS-SIMULATED | 4/4 | 1,934 | 657 | 1 | spikes/P0-5.json |
| P0-6 throttled uplink | FALLBACK-ADR (ADR 0005, accepted C-2) | 13/14 | 387 | 335 | 55 | spikes/P0-6.json |
| P0-7 service worker | PASS-SIMULATED (fact recorded) | 9/9 | 399 | see run record | 2 | spikes/P0-7.json |
| P0-8 M1 footprint (GOV-04) | PASS-SIMULATED | 17/17 | 1,195 | 589 | 21 | spikes/P0-8.json, ram.json |

Acceptance rows: GOV-01 PASS-SIMULATED (after the owner accepted C-1 and C-2), GOV-02 PARTIAL, GOV-04 PASS-SIMULATED (accepted for G0-core, C-3) (docs/evidence/GOV-*/result.json). Repo tests at the close-out commit: 33 passed, 0 failed (the 27 earlier tests, including the 3 capacity tests, plus 6 close-out checks). After the owner acceptance: 35 passed, 0 failed (two more checks: GOV-01 is derived from the spike statuses; row history and per-gate values match the committed records and the cap).

**Resource use.** Heavy-lock time in Phase 0: about 129 minutes. The highest stack peak was 1,195 MB private (P0-8, whole run). The lowest available memory in a passing window was 589 MB. Disk inside `D:\AI Vision`, measured with du (hard links counted once): `.tools` 754 MB, `.local` 1,436 MB (venv, caches, node_modules, spike runs and raw samples), docs 6 MB; about 2.2 GB in total without .git. D: still had about 145 GiB free.

## 11. Gates

**G0-core: CLOSED on 2026-11-27** (owner accepted C-1 to C-3; docs/delivery/APPROVALS.md A-4)

| Criterion | Verdict |
|---|---|
| P0-1, P0-2, P0-3b, P0-4, P0-5, P0-8 pass | met (P0-1 PASS-LOCAL, the rest PASS-SIMULATED) |
| P0-3a and P0-6 pass or have a fallback ADR | met: owner-accepted fallbacks in ADR 0004 (C-1) and ADR 0005 (C-2); evidence status FALLBACK-ADR |
| P0-8: frame-age p95 <= 1.0 s and >= 300 MB available over 10 min | met at PASS-SIMULATED, with 4 recorded deviations; accepted by the owner (C-3) |
| aiv doctor -Strict exits 0; every pinned hash verified | met |
| Heavy lock and guards | met (real 480 s wait; decisions with injected readings) |
| 8 core documents, gates.yaml, GAP_MATRIX, REVIEW_LOG, ADRs committed and current | met (README refreshed with the acceptance commit). GOV-02 row: its G0-core part is met by the agent's assessment, checked by the repo tests (gate_status G0-core PASS-LOCAL; not an owner decision); the row stays PARTIAL only for its G0-full part |
| WORKPACKAGES size and heavy minutes | met (estimates; owner time-box check is decision C-7) |

**G0-full:** partial. Done: P0-7 fact, capacity model reproducible (T-SCL-56), external-needs refreshed. Open: the extra-download request (decision C-8, awaiting the owner; recommended 'not now', line_crossing stays PLANNED), SCALABILITY_PLAN tables generated from model.json, price classes and the 5 node budgets in the model, the 30-file T-SCL-55 full set, the B4 part of CAP-01 (moved to WP 6.2).

**Owner decisions** (docs/delivery/OWNER_DECISIONS.md section 0): C-1, C-2 and C-3 accepted on 2026-11-27 (rtt250 re-measure in WP 4.5 chosen for C-2). Still open: C-4 native-forward UDP binds for WP 4.0; C-5 remove the two firewall rules (admin); C-6 delete one pnpm state file and helper files outside the project; C-7 time box; C-8 Table B downloads later.

## 12. Known issues

1. **Firewall rules.** Two inbound Block rules for `mediamtx.exe` were created by Windows during P0-3a. Removing them needs an administrator (docs/external-needs.md).
2. **Native forward UDP binds** (MediaMTX 1.21.4): every attempt first binds UDP on all interfaces. **FFmpeg pump cannot pin** (schannel), so it is a loopback-only tool.
3. **MediaMTX auth hook:** any 2xx allows, even with an empty body. The media agent must answer 401/403 for everything not allowed.
4. **P0-6 shaper:** the in-order jitter model biases delay upward; the exact rtt250 case is not yet measured.
5. **Under a sustained throttle below bitrate** neither pump gives usable live video; the edge must detect and report a degraded uplink (P4/P5).
6. **pnpm 11** wrote a state file under `%LOCALAPPDATA%` during the npm bootstrap; redirect fixed for the future, not re-proven with an install.
7. **Reproducibility:** raw samples, heavy-lock run records and exploration scripts are git-ignored in `.local/`; the committed evidence cites them.
8. **Doctor** re-verifies tool archives by hash but wheels and npm packages by name and version only.
9. **Local residue:** spike credentials and the Caddy dev CA keys stay in git-ignored `.local/`; an `aiv clean phase0` step is proposed for WP 1.3.
10. **Evidence edits after runs** are listed in each file's `amendments` field; the P0-8 hand patch is recorded retroactively.
11. **Git identity:** commits carry the machine's global git identity; set a project or noreply identity before any push.

## 13. Hardware needs

None for Phase 0. From P9: a real DVR with a coax camera, NVRs (Hikvision family, Dahua family, generic ONVIF) with PoE cameras, an always-on Windows PC with admin rights. 16 GB RAM is optional; P0-8 showed M1-SIM fits in 7.97 GB if heavy apps are closed.

## 14. Cloud needs

None for Phase 0. From P9: provider and region decision, a VM with public IPv4 and UDP 8189, a domain with DNS control, a second network, S3-compatible buckets with conditional PUT and checksum support (docs/external-needs.md).

## 15. Next

Phase 1 does **not** start until the owner says so. When it does: settle decisions C-4 to C-8 where they block (C-7 before P1; C-4 and C-5 before WP 4.0); then WP 1.0 contract freeze, WP 1.1 migrations 0001-0004 with the DEFINER_ACCESS generator (P0-1 showed it is needed), WP 1.2 app shells, WP 1.3 tooling (including `aiv clean phase0` and deeper doctor checks). The pump choice (decision C-4) is needed before WP 4.0.
