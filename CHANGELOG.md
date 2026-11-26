# Changelog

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
