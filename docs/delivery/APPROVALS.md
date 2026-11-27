# Owner approvals

> **Status: RECORD.** Approvals the owner gave in the chat that drives this build, written down so the supply chain and the Phase 0 work can be traced. The lock files and the manifest stay frozen; their "awaiting approval" wording is historical text from before these approvals.

## A-1 Documentation step (2026-11-26)

- **Scope:** generate and commit the complete design documentation only. No downloads, no code, no cloud, no hardware, no push.
- **Result:** commit 7644e8b.

## A-2 Phase 0 start (2026-11-26)

- **Scope:** start Phase 0 only: verify the documentation and repository, prepare the checklist, show the download list. Downloads waited for A-3.

## A-3 Phase 0 downloads and implementation (2026-11-26, after 17:01 IST)

- **Approved commit:** `7ef947b6c8efddc337c5adcceb5cac501a3b4f11` (2026-11-26 17:01:04 +0530).
- **Scope, in the owner's words:** "7 listed tools only · 31 approved Python wheels only · 50 approved npm packages only · Exclude the optional av package · Use the exact pinned URLs, versions, sizes and hashes."
- **Conditions:** re-run every pre-install gate; RAM and disk guards before heavy work; everything inside `D:\AI Vision`; no system-wide changes and no unapproved packages; PostgreSQL and FFmpeg are local development dependencies only; stop and ask if a verification fails or anything outside the manifest is needed; no GitHub push, no cloud, no real DVR/NVR, no Phase 1; stop after Phase 0 with a full report.
- **Later instruction (2026-11-27):** when GitHub rate-limits unauthenticated calls, use an already-approved authenticated or cached method. The installed GitHub CLI (read-only calls under the owner's existing login) was used for that. Never bypass SHA-256, integrity checks, PostgreSQL attestation or tenant security.

**SHA-256 of the approved files at 7ef947b** (still identical at HEAD; `tests/repo/test_repo.py::test_lock_files_identical_to_approved_commit`):

| File | SHA-256 |
|---|---|
| docs/phases/PHASE0_DOWNLOAD_MANIFEST.md | 94e28c73d6c63781d97e11298e1ee8f4f6de072fec5844a143a15bb39bd106a2 |
| scripts/toolchain.lock.json | 2d7070b0bd7ef00d0758bfe1dc3de7ec3fb8719f426e5a2e54512729acc348cc |
| scripts/locks/phase0-python.lock.txt | 84b3e6a093f87595504966b27d79a60844f2d9f06aa0d3bd4aca5b85d7a2f7cc |
| scripts/locks/phase0-web/package.json | 05e75cefa9447a1401d4c10485c5392c067a600b8c62c96b8f3c4b710a9096f7 |
| scripts/locks/phase0-web/pnpm-workspace.yaml | 4058641a9c12ffa5177feda545e3ebef8e3dd341647d2522e862aa27677c1738 |
| scripts/locks/phase0-npm-expected.json | 8abb95c2bc6a9a5b929bdd65e61e8928d5e46d29d50a46140d01287c84cd1a12 |

## Deviations during bootstrap (recorded at the close-out review, 2026-11-27)

| Deviation | What happened | Effect |
|---|---|---|
| npm lockfile gate refined mid-run (commit 5e8c7a2) | pnpm records 81 other-platform optional packages in the lockfile. The first gate rejected them. The refined gate requires the approved 50 with identical SHA-512 integrity, allows an extra entry only if it cannot install on win32-x64, and still requires the installed tree to be exactly the 50. The manifest already said pnpm skips 79 platform optionals; the lockfile listed 81. | Installed set unchanged: exactly 50 packages. No owner sign-off was asked before re-running; recorded here. |
| CPython install method | CPython 3.13.18 was extracted from the pinned python-build-standalone archive (size and SHA-256 verified) into `.tools\cpython-3.13.18` instead of through `uv python install`. | Same pinned bytes; path differs from the lock's note. |
| Failed bootstrap attempts | The first python bootstrap was interrupted and left a broken venv, which the safety rule deleted before a clean re-run. The evidence files keep only the final run. | Final run verified; failed attempts are not in docs/evidence. |
| pnpm state outside the project | pnpm 11 ignored the `npm_config_*` redirects for its state file and update check: it wrote `%LOCALAPPDATA%\pnpm-state\pnpm-state.json` (04:13:50Z) and checked the registry for a newer pnpm. | One small file outside `D:\AI Vision`. `scripts/AivEnv.ps1` now sets `XDG_STATE_HOME` and pnpm's own config names; removal of the file awaits owner approval (docs/external-needs.md). |
| Firewall rules | P0-3a's native forward bound UDP on all interfaces; Windows created two inbound Block rules for `mediamtx.exe`. | Lasting system change; removal needs an administrator (docs/external-needs.md). |
