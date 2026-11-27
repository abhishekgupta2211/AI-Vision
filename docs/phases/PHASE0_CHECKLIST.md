# Phase 0 execution checklist

> **Status: DONE 2026-11-27; G0-core closed after the owner accepted decisions C-1 to C-3 (docs/delivery/OWNER_DECISIONS.md section 0). Report: docs/phases/phase-0.md.** Historical text below (written before the start): Prepared on 2026-11-26 from docs/DEVELOPMENT_ROADMAP.md (P0), docs/delivery/WORKPACKAGES.md, docs/delivery/gates.yaml (G0-core, G0-full) and docs/delivery/OWNER_DECISIONS.md. No download and no Phase 0 implementation happens until the owner approves the download manifest in section 5.

## 1. Preconditions (verified 2026-11-26)

| Check | Result |
|---|---|
| Repository | `D:\AI Vision`, git initialised, branch `build/poc-phases-0-8`, no remote |
| Documentation baseline | Commit `7644e8b`; 87 files (gap matrix, decision log, schema, API catalogue, roadmap, WPs, gates, acceptance matrix, risk register, owner decisions, ADR records) |
| Consistency review | docs/delivery/REVIEW_LOG.md section 7: all automated checks pass |
| Present tools (no download) | Python 3.11.3 (not used for the project), Node 24.13, pnpm 11.11, git 2.51, Microsoft Edge 158 (for WHEP and Playwright `channel: msedge`) |
| Missing tools | uv, Python 3.13, PostgreSQL, MediaMTX, FFmpeg, Caddy, detector weights, Python and npm packages (section 5) |
| Hardware | i5-1135G7 (4 cores, 8 threads), 7.97 GB RAM (about 0.8-1.2 GB free), Iris Xe, **147.38 GiB free on D:** (re-measured 2026-11-26 16:57 IST; an earlier reading the same day showed 13.7 GiB, so free space fluctuates and the bootstrap requires at least 10 GiB free). Pagefile on D:. No GPU, no Docker, no admin rights, no recorder |

## 2. Gate G0 (from gates.yaml)

| Gate | Work packages | Acceptance rows |
|---|---|---|
| G0-core | 0.0, 0.1, 0.2, 0.3, 0.4 | GOV-01, GOV-02, GOV-04 |
| G0-full | 0.5 | CAP-01, GOV-01, GOV-02, NOT-05 (recorded as not started: P9) |

**G0-core acceptance (P0.accept_core):**
- P0-1..P0-6 and P0-8 each pass or have a fallback ADR. P0-8 passes when frame-age p95 <= 1.0 s and >= 300 MB stay available over 10 min. If P0-8 fails, M1-SIM runs as 3 stages on one DB and one run id.
- `aiv doctor -Strict` exits 0, and every pinned hash is verified.
- The 8 core documents, gates.yaml, GAP_MATRIX, REVIEW_LOG and spike ADR stubs are committed.
- The heavy lock refuses below 200 MB free or above 90 % commit, and exits 75 after 480 s.
- The RAM guard marks a heavy run PARTIAL when available memory stays below 200 MB for more than 10 s.

**G0-full acceptance (P0.accept_full):**
- P0-7 is recorded as a fact.
- T-SCL-55 (full set) and T-SCL-56 are green.
- 30 documents carry a Status header.
- The external needs list names each item, its phase and what it unblocks.
- The extra-download request is answered, or line_crossing is marked planned.

## 3. Work packages, dependencies and order

| Order | WP | Class | Goal | Depends on | Owned paths | Gate command |
|---|---|---|---|---|---|---|
| 1 | 0.0 | core | `aiv.ps1` CLI, `Heavy.ps1` heavy-job lock and RAM guard (first, per owner instruction), repo skeleton, uv/pnpm workspace files | none | root files, `scripts/**` | `aiv doctor` |
| 2 | 0.1 | core | Bootstrap: download each approved item, verify size and SHA-256, write `scripts/toolchain.lock.json` and manifest | 0.0, owner approval | `.tools/**`, `scripts/toolchain.lock.json` | `aiv bootstrap -Accept; aiv doctor -Strict` |
| (done) | 0.2 | core | Documents v0: core part done in commit `7644e8b`; the size, heavy-minutes and critical columns in WORKPACKAGES.md are still to be filled before P1 | 0.0 | `docs/**` (except evidence, capacity, external-needs, ADR 0004/0005/0007) | `aiv test repo -k 'docs_present or gates or gap_matrix'` |
| 3 | 0.3 | core | Spikes P0-1, P0-2, P0-3, P0-6, P0-4, P0-8, **one at a time**, each with spike JSON and an ADR | 0.1 | `.local/spikes/**` (except web), `docs/evidence/spikes/**`, `docs/evidence/ram.json`, ADR 0004/0005/0007 | `aiv heavy -Label spikes -- aiv test spikes` |
| 4 | 0.4 | core (P0-5), full (P0-7) | P0-5 Next build RAM; P0-7 service worker under the dev CA (fact only) | 0.1; no heavy overlap with 0.3 | `.local/spikes/web/**` | `aiv heavy -Label web-spike -- aiv test spikes -k web` |
| 5 | 0.5 | full | Capacity model (f32 AI default, bf16 sensitivity row), external-needs refresh, extra-download request | 0.2 | `docs/capacity/**`, `docs/external-needs.md` | `aiv test repo -k capacity` |

Spikes are throwaway code under `.local/spikes/` (git-ignored). Only evidence JSON, ADRs and the scripts in `scripts/` are committed.

## 4. Spikes: question, pass criterion, evidence, RAM plan

| Spike | Question | Pass criterion (or fallback ADR) | Evidence | Browser | Runs with |
|---|---|---|---|---|---|
| P0-1 | PostgreSQL 18.7 roles and RLS | initdb `C.UTF-8`; bootstrap roles. Prove: RLS FORCE, definer ownership, no tenant context returns zero rows, a definer without a policy reads 0 rows, old recovery CHECK rejects (NULL, NULL), `uuidv7()`, `pg_dump`/`pg_restore` round trip as `app_backup` | `docs/evidence/spikes/P0-1.json` | open | PG only |
| P0-2 | Mock NVR loop | MediaMTX `alwaysAvailableFile` with digest and slash paths, else FFmpeg `-stream_loop`; synthetic H.264 encoded with libopenh264 or h264_mf (LGPL FFmpeg has no libx264) | `P0-2.json` | open | MediaMTX, FFmpeg |
| P0-3 | RTSPS forward, auth hook, loopback WHEP | Edge MediaMTX forward over RTSPS with fingerprint; wrong fingerprint refused; TCP-only sockets proven. Record the real hook protocol and id values (protocol is `rtsp`, never `rtsps`) and the hook's fail-open behaviour on malformed JSON. WHEP decode in msedge on loopback ICE | `P0-3.json`, ADR 0004 | **closed** (Playwright drives Edge) | 2 MediaMTX, hook stub |
| P0-6 | Throttled uplink | Throttle below bitrate and count teardowns per minute for native forward vs FFmpeg pump. Add a 10 min rtt250 case (125 ms one-way + 20 ms jitter, 1 and 4 sub-streams, uplink 2x bitrate). L1 only, no capacity claim | `P0-6.json`, ADR 0005 (pump) | closed | 2 MediaMTX, FFmpeg, shaper |
| P0-4 | Detector benchmark | YOLOX-Tiny 416 in OpenVINO and ONNX Runtime on **synthetic frames only**: check tensor names and file hash; record p50/p95 (f32) at 1, 2 and 4 threads | `P0-4.json`, ADR 0007 (AI runtime) | closed | Python only |
| P0-5 | Next build RAM | Peak RAM of `next build` with TS 7 and Biome; fallback TS 6.0.3 | `P0-5.json` | **closed** | Node only |
| P0-8 | M1 footprint (Profile M) | 10 min run of PG, API stand-in, Caddy, 2 MediaMTX, hook agent stand-in, edge forward, mock, `next start`, AI at 3 fps, one msedge WHEP tile, pytest + Playwright. Pass = frame-age p95 <= 1.0 s and >= 300 MB available | `P0-8.json`, `docs/evidence/ram.json` | only the test Edge window | everything (staged fallback) |
| P0-7 (full) | Service worker under dev CA | Registers or not, recorded as a fact; the dev CA is never installed in any trust store | `P0-7.json` | test window | Caddy, Next |

**RAM rules (D-012):**
- One heavy job at a time through `aiv heavy`.
- The guard warns below 700 MB free and refuses below 200 MB free or above 90 % commit.
- The lock wait is capped at 480 s, then the job exits with code 75.
- The guard samples memory every 2 s.
- Each spike records peak RSS per process and minimum available memory.
- If the combined P0-8 workload does not fit, M1-SIM is planned as staged execution (3 stages on one persisted DB), recorded by ADR.

**Owner pauses:** I will ask you to close your browser before P0-3, P0-5, P0-6, P0-4 and P0-8.

## 5. Download manifest for owner approval

> **Superseded by [PHASE0_DOWNLOAD_MANIFEST.md](PHASE0_DOWNLOAD_MANIFEST.md).** That document is the complete, independently verified manifest: every item with URL, size, SHA-256 or SHA-512, licence, disk, RAM, reason and mandatory flag, plus the corrected totals, admin, services and ports. The summary below is kept for history. Where the two differ, the manifest wins. In particular it corrects the FFmpeg licence to LGPL-3.0-or-later, corrects the npm count to 50 packages, and corrects the totals and the D: free space. It also **excludes `av` (PyAV)** on the owner's instruction (2026-11-26): P0-8 decodes RTSP through the LGPL FFmpeg instead, leaving 31 wheels. All pins are in [scripts/locks/](../../scripts/locks/README.md) and [scripts/toolchain.lock.json](../../scripts/toolchain.lock.json).

Nothing below has been downloaded. All sizes and SHA-256 values come from the publishers' release metadata, read on 2026-11-26. All files go into `D:\AI Vision\.tools` (binaries) or `D:\AI Vision\.local` (caches, venv, node_modules). Nothing is installed system-wide, no admin rights are used, and nothing touches `D:\Technobren`.

**How each file is verified.** Every hash is pinned in `scripts/toolchain.lock.json` before the download starts.
1. Download the file to a quarantine folder.
2. Check the exact byte size.
3. Compute SHA-256 with `Get-FileHash -Algorithm SHA256`.
4. Compare the hash with both the GitHub release-asset digest and the publisher's own checksum file, where one exists.
5. Extract the archive into its own new, empty folder.

Any mismatch deletes the file and stops the bootstrap.

**Python wheels.**
- `uv` records the PyPI SHA-256 of every wheel in `uv.lock` and refuses any file that does not match.
- `exclude-newer = 2026-11-20` gives a release-age cooldown of at least 7 days.
- After `uv lock`, I compare the resolved set with this table. If any package or version differs, I stop and report before anything is downloaded.

**npm packages.**
- `pnpm-lock.yaml` records the registry SHA-512 integrity of every package, and pnpm verifies each tarball against it.
- `minimumReleaseAge` stays at 1440 min.
- Browser downloads are disabled (`PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1`).

### 5.1 Tools and model (GitHub releases)

| # | Item, exact version | Official source | Bytes | SHA-256 | Licence | Why Phase 0 needs it |
|---|---|---|---|---|---|---|
| 1 | uv 0.13.10, `uv-x86_64-pc-windows-msvc.zip` | github.com/astral-sh/uv/releases/tag/0.13.10 | 15,641,577 | `297b3881fe1adfb922becc2c1613202abb41dc83ea5ff43d472aa087ca1f8683` (+ publisher `.sha256`) | MIT OR Apache-2.0 | Python toolchain, workspace and hash-locked installs (WP 0.0/0.1) |
| 2 | CPython 3.13.18 (python-build-standalone 20261124, `install_only_stripped`) | github.com/astral-sh/python-build-standalone/releases/tag/20261124 | 22,380,134 | `a455077dd29dd8637b3ab6d745fc0a210d3504a0dd6bd31195ce1e11a81ec9ae` (+ `SHA256SUMS`) | PSF-2.0 | Project runtime for spikes and tests (decision: Python 3.13 via uv) |
| 3 | PostgreSQL 18.7.0 portable (theseus-rs community build, dev only) | github.com/theseus-rs/postgresql-binaries/releases/tag/18.7.0 | 49,797,717 | `64948bd862b2f9c253067d3476e971b8b31291376fb004c5c7d5d016509401f7` (+ `.sha256`) | PostgreSQL License | P0-1 roles, RLS, definer and backup proofs; P0-8 footprint |
| 4 | MediaMTX v1.21.4, `mediamtx_v1.21.4_windows_amd64.zip` | github.com/bluenviron/mediamtx/releases/tag/v1.21.4 | 28,846,750 | `835645b2700ffce4d2b6cb04bfa0aadce95335da6dfc0d7c2114e6da585734f8` (+ `checksums.sha256`) | MIT | P0-2 mock loop, P0-3 RTSPS forward, hook and WHEP, P0-6, P0-8 (cloud and edge instances) |
| 5 | FFmpeg n9.0.2-39-g7adfbe40dc win64 LGPL shared (autobuild-2026-10-31-12-59) | github.com/FFmpeg-Builds/FFmpeg-Builds/releases/tag/autobuild-2026-10-31-12-59 (the BtbN repository has moved to this organisation) | 76,576,818 | `e907b01fa4783913151237e37df2a10fa97d99a1598a021bf59d4ae62ffed4c0` (+ `checksums.sha256`) | LGPL-2.1-or-later build (no x264/x265) | Synthetic H.264 test streams (libopenh264/h264_mf), P0-6 fallback pump, P0-2 loop fallback |
| 6 | Caddy 2.11.9, `caddy_2.11.9_windows_amd64.zip` | github.com/caddyserver/caddy/releases/tag/v2.11.9 | 18,384,117 | `ad93112d335ee687100c4c9f11bced16ca590377976b7fe7883882b9e797e472` (+ signed `checksums.txt`) | Apache-2.0 | HTTPS front in the P0-8 footprint; dev CA for P0-7 (never added to a trust store) |
| 7 | YOLOX-Tiny ONNX 0.1.1rc0, `yolox_tiny.onnx` | github.com/Megvii-BaseDetection/YOLOX/releases/tag/0.1.1rc0 | 20,219,662 | `427cc366d34e27ff7a03e2899b5e3671425c262ea2291f88bb942bc1cc70b0f7`. GitHub has no digest for this 2021 upload; three Hugging Face mirrors of identical size agree on this hash | Apache-2.0 (weights trained on COCO; dataset lineage is a counsel item) | P0-4 detector benchmark; P0-8 AI at 3 fps |

### 5.2 Python wheels (PyPI, CPython 3.13, win_amd64); 11 direct, about 22 transitive, about 194.6 MB

| Package | Version | Wheel bytes | SHA-256 (prefix) | Licence | Why Phase 0 needs it |
|---|---|---|---|---|---|
| openvino (+ openvino-telemetry 2025.2.0) | 2026.4.1 | 84,964,362 | `37c270c9…` | Apache-2.0 | P0-4 OpenVINO backend |
| onnxruntime (+ protobuf 7.36.2, flatbuffers 25.12.19, packaging 26.3) | 1.32.0 | 16,697,937 | `c7f9aa98…` | MIT | P0-4 ONNX Runtime backend (upstream repo vanished 2026-11-17: hash-pinned, not a sole dependency) |
| numpy | 2.5.5 | 12,573,354 | `e0608d15…` | BSD-3-Clause and others | P0-4 tensors |
| av (PyAV) | 19.0.2 | 28,150,949 | `3ce5a1d7…` | BSD-3-Clause; the wheel bundles FFmpeg with x264/x265 (GPL). Local cloud-side spike only, never at the edge | P0-8 AI stand-in decodes RTSP at 3 fps (the planned cloud decoder) |
| playwright (+ pyee, greenlet) | 1.65.2 | 42,673,865 | `d0aec9e1…` | Apache-2.0 | Drives the installed Edge for the WHEP checks (P0-3, P0-8); no browser download |
| fastapi (+ starlette 1.10.0, pydantic 2.14.4, pydantic-core 2.50.5, anyio 4.16.0, idna 3.20, typing-extensions 4.16.0, typing-inspection 0.4.5, annotated-types 0.8.0, annotated-doc 0.0.7, opentelemetry-api 1.45.2) | 0.165.0 | 159,475 | `896f4846…` | MIT | P0-3 hook endpoint and the P0-8 API stand-in |
| uvicorn (+ h11 0.16.0, click 8.5.1, colorama 0.4.6) | 0.54.0 | 87,427 | `505bdb0f…` | BSD-3-Clause | ASGI server for the stand-ins |
| sqlalchemy (+ greenlet 3.5.6) | 2.1.9 | 2,442,705 | `7fa9e073…` | MIT | P0-8 API stand-in session queries |
| asyncpg | 0.32.0 | 625,571 | `38640b10…` | Apache-2.0 | PostgreSQL driver chosen by the design |
| psutil | 7.2.2 | 137,737 | `eb7e8143…` | BSD-3-Clause | 2 s RSS and available-memory sampling for `ram.json` |
| pytest (+ pluggy 1.7.0, iniconfig 2.3.1, pygments 2.21.0) | 9.2.0 | 411,776 | `07acdcf8…` | MIT | `aiv test spikes` and repository tests |

Full SHA-256 values for all 33 wheels are written to `scripts/toolchain.lock.json` and `uv.lock` before anything is downloaded.

### 5.3 npm packages (registry.npmjs.org) for P0-5 and `next start`; about 45 packages, about 510 MB unpacked, roughly 200 MB download (estimate)

| Package | Version | Unpacked bytes | Licence | Why |
|---|---|---|---|---|
| next (+ @next/swc-win32-x64-msvc 16.4.6, 110 MB; @next/env, styled-jsx 5.1.6, @swc/helpers, postcss, caniuse-lite [CC-BY-4.0], baseline-browser-mapping) | 16.4.6 | 192,293,410 | MIT | P0-5 build RAM, P0-8 `next start` |
| react, react-dom (+ scheduler 0.28.0) | 19.3.1 | 178,663 / 8,067,632 | MIT | App runtime |
| typescript (+ @typescript/typescript-win32-x64 7.0.2, 28 MB) | 7.0.2 | 2,497,498 | Apache-2.0 | Type-check inside the build (fallback 6.0.3) |
| @biomejs/biome (+ @biomejs/cli-win32-x64, 121 MB) | 2.6.9 | 1,175,456 | MIT OR Apache-2.0 | Lint and format, part of the build profile |
| tailwindcss, @tailwindcss/postcss (+ @tailwindcss/node, @tailwindcss/oxide-win32-x64-msvc, lightningcss-win32-x64-msvc [MPL-2.0], jiti, enhanced-resolve, magic-string) | 4.3.5 | 787,200 / 101,328 | MIT | Realistic CSS build cost |
| @types/react 19.3.3, @types/react-dom 19.3.0, @types/node 24.19.4 (+ csstype, undici-types) | as listed | about 3 MB | MIT | Types for the build |
| sharp 0.35.5 (+ @img/sharp-win32-x64, 20 MB) | optional dependency of next | about 21 MB | Apache-2.0; native part LGPL-3.0-or-later (libvips) | Installed by Next for image optimisation; dev only |

Node 24.13 and pnpm 11.11 are already installed and stay as they are. Upgrading to Node 24.22.3 and pnpm 11.29.0, as the research recommends, is not needed in Phase 0 and is not requested.

### 5.4 Totals

| | Download | On disk after extraction (estimate) |
|---|---|---|
| Tools and model (5.1) | 231.8 MB | about 650 MB |
| Python wheels (5.2) | 194.6 MB | about 650 MB in `.local/.venv` |
| npm (5.3) | about 200 MB (estimate) | about 510 MB in the pnpm store |
| **Total** | **about 626 MB** (corrected in the manifest: about 560-630 MB) | **about 1.8 GB** (corrected in the manifest: 1.9-2.9 GB expected, 147.38 GiB free at re-measurement) |

### 5.5 Not needed in Phase 0 (deferred; not requested now)

| Item | Earlier status | Moved to | Reason |
|---|---|---|---|
| Airport_moving_walkway.webm (CC0, 11.3 MB), people-detection.mp4 (CC BY 4.0, 5.5 MB) | Approved in plan Table A | WP 6.5b (Phase 6) | P0 uses synthetic video so that no model sees evaluation clips before labels exist (P0.ai) |
| 4 CC BY 4.0 evaluation clips, yolox_nano, yolox_s | Table B | WP 6.5b / G0-full request | Not used by any P0 core spike |
| age, promtool, HAProxy, hadolint, Inno Setup | Table B | WP 8.6 | P8 tooling |
| Node 24.22.3, pnpm 11.29.0 | Research recommendation | Before P1 if needed | Installed versions satisfy Next 16.4.6 (engines `node >=20.9`) |

## 6. Blockers and risks for Phase 0

| # | Item | Effect | Handling |
|---|---|---|---|
| 1 | **Owner approval of section 5** | Blocks WP 0.1 and every spike | Waiting for your explicit approval |
| 2 | RAM: about 0.8-1.6 GB free | P0-8 may fail its >= 300 MB criterion | Heavy lock, browser closed, staged M1-SIM fallback by ADR |
| 3 | LGPL FFmpeg has no libx264 | Test streams cannot use `-c:v libx264` | Encode with libopenh264 or h264_mf; verified in P0-2 |
| 4 | ONNX Runtime upstream repository vanished on 2026-11-17 | Supply-chain risk | Hash-pinned PyPI 1.32.0 (uploaded 2026-11-13); OpenVINO is the other benchmarked backend |
| 5 | FFmpeg builds repository moved (BtbN to FFmpeg-Builds organisation) | Provenance check needed | Digest `e907b01f…` matches the value recorded in the research before the move |
| 6 | No first-party hash for yolox_tiny.onnx | Weak provenance | Size plus SHA-256 agreed by three mirrors; recorded as a residual risk |
| 7 | No admin rights | Windows Firewall prompts if a service binds to a non-loopback address | All P0 services bind to 127.0.0.1 only |
| 8 | TypeScript 7 native packaging | P0-5 may fail | Documented fallback to TS 6.0.3 (a separate approval if it needs a download) |
| 9 | WORKPACKAGES size, heavy-minutes and critical-time columns are TBD | Needed for the core time-box check before P1 | Filled during Phase 0 (open item "core scope time box") |
| 10 | Git identity | Commits use this machine's global git identity | Tell me if a repository-local identity should be set instead |

**Missing documentation:** none blocks Phase 0. The remaining P0 deliverables are created by Phase 0 itself: `aiv.ps1`, `Heavy.ps1`, `toolchain.lock.json`, spike evidence, `ram.json`, final versions of ADR 0004/0005/0007, `docs/capacity/` (G0-full) and `docs/phases/phase-0.md`.

## 7. Stop conditions

- Any hash or size mismatch: delete the file, stop the bootstrap and report.
- `uv lock` or the pnpm lockfile resolves a package or version not in section 5: stop and report before downloading.
- A spike would need anything not in section 5: stop and ask.
- After G0-core (and G0-full where possible): stop and send the Phase 0 report, test results, commit hash, resource usage and remaining issues. **Phase 1 does not start automatically.**
