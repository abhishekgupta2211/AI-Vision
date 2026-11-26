# Changelog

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
