# Phase 0 download manifest

> **Status: AWAITING OWNER APPROVAL. Nothing listed here has been downloaded, installed, extracted or executed.** Every value comes from publisher metadata read on 2026-11-26: the GitHub release API, the PyPI JSON API and npm registry packuments. Five independent reviewers re-verified it against the same sources and against product documentation, again using metadata only.

Sizes use decimal units: 1 MB = 1,000,000 bytes. Disk and RAM ranges are estimates unless marked exact.

## 1. Totals

| | Download | Disk on D: after setup |
|---|---|---|
| Tools and model (7 files) | 231,846,775 bytes (231.8 MB), exact | 0.59-0.86 GB extracted (estimate); +0.23 GB if the verified archives are kept for re-verification (recommended) |
| Python wheels (31) | 166,397,709 bytes (166.4 MB), exact | 0.41-0.69 GB virtual environment (27 wheels exact = 32.9 MB, 4 large wheels estimated) |
| npm packages (50) | about 130-200 MB (estimate: the registry publishes no compressed size), plus about 30 MB of registry metadata | 515,567,966 bytes unpacked (515.6 MB), exact; 0.53-0.55 GB with the pnpm store and hard-linked node_modules |
| Phase 0 working data | none | PostgreSQL scratch data 0.06-0.20 GB, Next build output 0.02-0.10 GB, logs, synthetic test video and benchmark traces 0.05-0.30 GB |
| **Total** | **about 530-600 MB** | **about 1.9-2.9 GB expected (worst case about 3.7 GB); plus 0.3-0.5 GB temporarily during installation** |

Drive D: free space was re-measured with PowerShell on 2026-11-26 at 16:57 IST: **158,248,349,696 bytes free (147.38 GiB) of 249,024,212,992 bytes (231.92 GiB)**, 36.5 % used, NTFS, healthy. Two readings about 30 minutes earlier showed only 13.7 GiB free, so about 134 GiB was freed in between (the pagefile allocation stayed at 17,408 MB). The original audit's figure of about 144 GB matches today's reading. Because free space can change, the bootstrap re-measures D: first and refuses to start below 10 GiB free: about 3.7 GB worst case for Phase 0, plus 6.5 GB headroom for the system-managed pagefile on D:, which can grow.

## 2. Administrator rights, background services, ports and network

**Administrator rights: none required.** The read-only pre-flight checks on 2026-11-26 found:

| Check | Result |
|---|---|
| Account | Standard user, no admin; nothing in Phase 0 needs elevation |
| Visual C++ 2015-2022 runtime (needed by ONNX Runtime and PostgreSQL) | Present: msvcp140.dll, vcruntime140.dll and vcruntime140_1.dll, version 14.51.36247 |
| Smart App Control | Off (VerifiedAndReputablePolicyState = 0), so the unsigned portable tools can run |
| PowerShell execution policy | CurrentUser RemoteSigned, so local scripts run without changing any setting |
| Long paths | LongPathsEnabled = 1 |
| Planned ports | All free; none in Windows' reserved ranges (only TCP/UDP 50000-50059 are reserved) |

These conditions keep administrator rights unnecessary. Each is enforced by the scripts and configuration written in WP 0.0/0.1:

1. **Loopback only.** Every listener binds explicitly to 127.0.0.1, ::1 or 127.0.0.77. If a program listened on all interfaces, Windows would show a firewall prompt that a standard user cannot accept, and would create persistent block rules that only an administrator can remove. Hence:
   - MediaMTX: unused servers are switched off (HLS, RTMP, SRT, MoQ, playback, pprof); RTSP is TCP only; `webrtcIPsFromInterfaces: false` and `webrtcAdditionalHosts: [127.0.0.1]`.
   - Caddy: `auto_https disable_redirects`, `default_bind 127.0.0.1 ::1`, protocols h1 and h2 only (no UDP/QUIC).
   - Next.js: `next start -H 127.0.0.1`.
   - RTSP clients (FFmpeg, MediaMTX sources) use TCP transport only, so they open no UDP sockets.
2. **Everything stays under `D:\AI Vision`.** Environment variables set by `aiv.ps1`:
   - `UV_CACHE_DIR`, `UV_PYTHON_INSTALL_DIR` and `UV_PYTHON_BIN_DIR` point under `.tools`/`.local`.
   - `UV_PYTHON_NO_REGISTRY=1` (no per-user registry entry) and `UV_PYTHON_INSTALL_BIN=0` (no PATH change).
   - `UV_PYTHON_INSTALL_MIRROR` points at the GitHub release, so uv uses the official source instead of its default releases.astral.sh mirror. The bytes and SHA-256 are the same either way.
   - pnpm `store-dir`, `cache-dir` and `state-dir` live under `.local`. The existing `D:\.pnpm-store` (3 MB, from earlier use) is neither used nor changed.
   - `XDG_DATA_HOME` and `XDG_CONFIG_HOME` point under `.local`, so Caddy's local CA key and config stay in the project.
   - `PLAYWRIGHT_BROWSERS_PATH` points to `.local\ms-playwright`, so any Playwright registry file stays in the project.
   - `TEMP` and `TMP` are set to `.local\tmp` for every child process, so temporary files, including Playwright's throwaway Edge profile, stay in the project too.
   - A before/after audit checks that nothing else changed. A read-only baseline was recorded on 2026-11-26T11:20:57Z in git-ignored `.local\preflight`, covering services, scheduled tasks, Run keys, the Startup folder, user and machine environment variables, firewall rules, HKCU Python registry keys and user-profile tool folders. The same snapshot is taken after setup and after Phase 0, and any difference is reported.
3. **No trust-store, PATH, service or registry changes.**
   - Caddy runs with `skip_install_trust` and `persist_config off`; `caddy trust` is never run.
   - `playwright install` is never run. Its `msedge` variant would overwrite the system Edge and needs admin rights; Playwright uses the installed Edge 158 via `channel="msedge"`.
   - `pg_ctl register` is never run.
   - The system PATH is not modified; each script sets PATH for its own process only.
4. **No telemetry.** `NEXT_TELEMETRY_DISABLED=1` is set. uv, MediaMTX, Caddy and PostgreSQL send nothing by default. OpenVINO's telemetry needs explicit consent, which is never given.

**Background services: none.** No Windows service, scheduled task, start-up entry or system-wide registry change is created. Each spike starts its processes as the current user and stops them when it ends. The table lists every process that may run:

| Process | Started by | Lifetime |
|---|---|---|
| postgres.exe (postmaster, backends, 3 I/O workers) | `pg_ctl start` | P0-1 and P0-8 only; always stopped with `pg_ctl stop -m fast` |
| mediamtx.exe, up to 3 (cloud node, edge, mock recorder) | aiv spike runner | Per spike |
| ffmpeg.exe (synthetic source, fallback pump) | aiv spike runner | Per spike |
| caddy.exe | `caddy run` (foreground; never `caddy start`) | P0-7 and P0-8 |
| python.exe (uvicorn stand-ins, hook stub, shaper, AI stand-in, pytest) | aiv | Per spike |
| node.exe (next build or start; Playwright's bundled Node 26 driver) | aiv / Playwright | P0-5, P0-8; P0-3 driver |
| msedge.exe tree (headless, temporary profile, talks to Playwright over a pipe with no debug port) | Playwright | P0-3, P0-8 |

**Ports** (all TCP unless stated; nothing listens on a non-loopback address):

| Component | Address and ports | Spikes |
|---|---|---|
| PostgreSQL | 127.0.0.1:15432 | P0-1, P0-8 |
| Cloud MediaMTX | 127.0.0.1: 8554 RTSP (private), 8322 RTSPS (`rtspEncryption: optional`, TCP only), 8889 WHEP, **UDP** 8189 WebRTC ICE (TCP 8189 only if TCP ICE is enabled), 9997 API, 9998 metrics. HLS (8888), RTMP (1935), SRT (UDP 8890), MoQ (8892/8893), playback (9996) and pprof (9999) are explicitly off | P0-3, P0-6, P0-8 |
| Edge MediaMTX | 127.0.0.1: 18554 RTSP, 19997 API, 19998 metrics; all other servers off | P0-3, P0-6, P0-8 |
| Mock recorder | 127.0.0.77:10554 RTSP facade; 127.0.0.1:10555 inner MediaMTX RTSP; 127.0.0.1:29997 inner API | P0-2, P0-8 |
| Auth hook / media-agent stub | 127.0.0.1:8020 | P0-3, P0-8 |
| Fault proxy and shaper | 127.0.0.1: 18322 media, 18900 control, 18443 API | P0-6 |
| API stand-in | 127.0.0.1:8000 | P0-8 |
| AI stand-in health | 127.0.0.1:8030 | P0-8 |
| next start | 127.0.0.1:3100 | P0-7, P0-8 |
| Caddy | 127.0.0.1:8443 and [::1]:8443 (HTTPS h1/h2); admin API 127.0.0.1:2019 | P0-7, P0-8 |
| Playwright to Edge | Pipe (stdio), no TCP port | P0-3, P0-8 |

**Outbound network, during setup only:**
- github.com and release-assets.githubusercontent.com (tools, model, CPython);
- pypi.org and files.pythonhosted.org (wheels);
- registry.npmjs.org (npm).

The spikes themselves make no outbound connections.

## 3. Tools and model (7 files, GitHub releases)

**SHA-256 verification method:**
1. Every expected SHA-256 below is written into `scripts/toolchain.lock.json` before any download starts.
2. Each file is downloaded to a quarantine folder.
3. Its exact byte size is checked.
4. Its SHA-256 is computed locally with `Get-FileHash -Algorithm SHA256`.
5. That value must equal both the GitHub release-asset digest and the publisher's own checksum file. For YOLOX, it must equal the three-mirror value.
6. Only then is the archive extracted, with `tar.exe` into its own new, empty folder.

Any mismatch deletes the file and stops the bootstrap.

### T1. uv 0.13.10

| Field | Value |
|---|---|
| 1. Name and version | uv 0.13.10 (`uv-x86_64-pc-windows-msvc.zip`) |
| 2. Official download URL | https://github.com/astral-sh/uv/releases/download/0.13.10/uv-x86_64-pc-windows-msvc.zip |
| 3. File size | 15,641,577 bytes (15.6 MB), exact |
| 4. Licence | MIT OR Apache-2.0 |
| 5. SHA-256 | `297b3881fe1adfb922becc2c1613202abb41dc83ea5ff43d472aa087ca1f8683` (equals the GitHub release-asset digest; publisher checksum file: uv-x86_64-pc-windows-msvc.zip.sha256 (release asset)) |
| 6. Disk after extraction | 42-60 MB (uv.exe, uvx.exe, uvw.exe) |
| 7. RAM during installation and execution | Extraction 10-40 MB (tar.exe). Running: 100-450 MB peak during `uv lock`/`uv sync`; not resident afterwards |
| 8. Why Phase 0 needs it | Python toolchain manager: installs CPython 3.13.18, creates the venv, hash-locks and verifies every wheel (WP 0.0/0.1) |
| 9. Mandatory or optional | Mandatory |
| Release age | Published 2026-11-24, two days before this manifest. It is pinned by exact hash, but it is newer than the 7-day cooldown used for wheels. Owner decision: section 8 |

### T2. CPython (python-build-standalone) 3.13.18+20261124 install_only_stripped

| Field | Value |
|---|---|
| 1. Name and version | CPython (python-build-standalone) 3.13.18+20261124 install_only_stripped (`cpython-3.13.18+20261124-x86_64-pc-windows-msvc-install_only_stripped.tar.gz`) |
| 2. Official download URL | https://github.com/astral-sh/python-build-standalone/releases/download/20261124/cpython-3.13.18%2B20261124-x86_64-pc-windows-msvc-install_only_stripped.tar.gz |
| 3. File size | 22,380,134 bytes (22.4 MB), exact |
| 4. Licence | PSF-2.0 (CPython); bundles OpenSSL (Apache-2.0), SQLite (public domain) and others; build scripts MPL-2.0 |
| 5. SHA-256 | `a455077dd29dd8637b3ab6d745fc0a210d3504a0dd6bd31195ce1e11a81ec9ae` (equals the GitHub release-asset digest; publisher checksum file: SHA256SUMS (release asset)) |
| 6. Disk after extraction | 70-115 MB (includes `__pycache__` written on first use) |
| 7. RAM during installation and execution | Extraction under 150 MB (by uv). Running: 15-30 MB per idle interpreter; spike processes in section 6 |
| 8. Why Phase 0 needs it | Project runtime for all Phase 0 spikes and tests (decision: Python 3.13 via uv) |
| 9. Mandatory or optional | Mandatory |
| Note | uv 0.13.10's built-in download table maps CPython 3.13.18 to exactly this build and SHA-256. `UV_PYTHON_INSTALL_MIRROR` makes uv fetch it from GitHub rather than releases.astral.sh |
| Release age | Published 2026-11-24, two days before this manifest. It is pinned by exact hash, but it is newer than the 7-day cooldown used for wheels. Owner decision: section 8 |

### T3. PostgreSQL portable (theseus-rs community build) 18.7.0

| Field | Value |
|---|---|
| 1. Name and version | PostgreSQL portable (theseus-rs community build) 18.7.0 (`postgresql-18.7.0-x86_64-pc-windows-msvc.zip`) |
| 2. Official download URL | https://github.com/theseus-rs/postgresql-binaries/releases/download/18.7.0/postgresql-18.7.0-x86_64-pc-windows-msvc.zip |
| 3. File size | 49,797,717 bytes (49.8 MB), exact |
| 4. Licence | PostgreSQL License (community build by theseus-rs; dev only) |
| 5. SHA-256 | `64948bd862b2f9c253067d3476e971b8b31291376fb004c5c7d5d016509401f7` (equals the GitHub release-asset digest; publisher checksum file: postgresql-18.7.0-x86_64-pc-windows-msvc.zip.sha256 (release asset)) |
| 6. Disk after extraction | 140-260 MB extracted, plus a 60-200 MB scratch cluster (WAL capped: min_wal_size 32MB, max_wal_size 128MB) |
| 7. RAM during installation and execution | Extraction 10-40 MB; initdb about 50 MB. Running: 100-220 MB total (postmaster, backends, 3 I/O workers; shared_buffers 64MB, max_connections 20), measured as private bytes |
| 8. Why Phase 0 needs it | P0-1 proves roles, RLS ENABLE+FORCE, definer policies, NULL-CHECK, uuidv7, pg_dump/pg_restore round trip; database for the P0-8 footprint |
| 9. Mandatory or optional | Mandatory |

### T4. MediaMTX v1.21.4

| Field | Value |
|---|---|
| 1. Name and version | MediaMTX v1.21.4 (`mediamtx_v1.21.4_windows_amd64.zip`) |
| 2. Official download URL | https://github.com/bluenviron/mediamtx/releases/download/v1.21.4/mediamtx_v1.21.4_windows_amd64.zip |
| 3. File size | 28,846,750 bytes (28.8 MB), exact |
| 4. Licence | MIT |
| 5. SHA-256 | `835645b2700ffce4d2b6cb04bfa0aadce95335da6dfc0d7c2114e6da585734f8` (equals the GitHub release-asset digest; publisher checksum file: checksums.sha256 (release asset)) |
| 6. Disk after extraction | 80-100 MB (mediamtx.exe + mediamtx.yml) |
| 7. RAM during installation and execution | Extraction 10-40 MB. Running: 25-40 MB idle per instance, 50-150 MB with 2-8 streams; up to 3 instances |
| 8. Why Phase 0 needs it | P0-2 mock recorder RTSP loop, P0-3 RTSPS forward + auth hook + WHEP, P0-6 throttled uplink, P0-8 footprint |
| 9. Mandatory or optional | Mandatory |

### T5. FFmpeg LGPL shared (BtbN build, repository now under the FFmpeg-Builds organisation) n9.0.2-39-g7adfbe40dc (autobuild-2026-10-31-12-59)

| Field | Value |
|---|---|
| 1. Name and version | FFmpeg LGPL shared (BtbN build, repository now under the FFmpeg-Builds organisation) n9.0.2-39-g7adfbe40dc (autobuild-2026-10-31-12-59) (`ffmpeg-n9.0.2-39-g7adfbe40dc-win64-lgpl-shared-9.0.zip`) |
| 2. Official download URL | https://github.com/FFmpeg-Builds/FFmpeg-Builds/releases/download/autobuild-2026-10-31-12-59/ffmpeg-n9.0.2-39-g7adfbe40dc-win64-lgpl-shared-9.0.zip |
| 3. File size | 76,576,818 bytes (76.6 MB), exact |
| 4. Licence | LGPL-3.0-or-later build (`--enable-version3`, ships COPYING.LGPLv3; no GPL components, x264/x265 excluded; libopenh264 included); build scripts MIT |
| 5. SHA-256 | `e907b01fa4783913151237e37df2a10fa97d99a1598a021bf59d4ae62ffed4c0` (equals the GitHub release-asset digest; publisher checksum file: checksums.sha256 (release asset)) |
| 6. Disk after extraction | 190-240 MB (bin with DLLs, include, lib, doc) |
| 7. RAM during installation and execution | Extraction 10-40 MB. Running: 20-40 MB per `-c copy` pump; 40-90 MB while encoding the synthetic 640x360 H.264 stream |
| 8. Why Phase 0 needs it | Creates the synthetic H.264 test stream (no camera footage in P0); P0-6 FFmpeg-pump comparison; P0-2 loop fallback; decodes RTSP frames into raw images for the P0-8 AI stand-in (replaces the excluded PyAV wheel) |
| 9. Mandatory or optional | Mandatory |
| Note | The BtbN/FFmpeg-Builds repository was transferred to the FFmpeg-Builds organisation (same repository id, 292087234); github.com/BtbN/FFmpeg-Builds redirects there. The last build of each month is kept for two years |

### T6. Caddy v2.11.9

| Field | Value |
|---|---|
| 1. Name and version | Caddy v2.11.9 (`caddy_2.11.9_windows_amd64.zip`) |
| 2. Official download URL | https://github.com/caddyserver/caddy/releases/download/v2.11.9/caddy_2.11.9_windows_amd64.zip |
| 3. File size | 18,384,117 bytes (18.4 MB), exact |
| 4. Licence | Apache-2.0 |
| 5. SHA-256 | `ad93112d335ee687100c4c9f11bced16ca590377976b7fe7883882b9e797e472` (equals the GitHub release-asset digest; publisher checksum file: caddy_2.11.9_checksums.txt (SHA-512, cosign-signed; release asset)) |
| 6. Disk after extraction | 50-65 MB (caddy.exe), plus a few KB of local CA data under `.local` |
| 7. RAM during installation and execution | Extraction 10-40 MB. Running: 25-60 MB |
| 8. Why Phase 0 needs it | HTTPS front (app, admin, media .localhost on 127.0.0.1:8443) in the P0-8 footprint; local dev CA for P0-7 with skip_install_trust (never added to any trust store) |
| 9. Mandatory or optional | Mandatory (P0-8 Profile M includes Caddy; P0-7) |

### T7. YOLOX-Tiny ONNX model 0.1.1rc0

| Field | Value |
|---|---|
| 1. Name and version | YOLOX-Tiny ONNX model 0.1.1rc0 (`yolox_tiny.onnx`) |
| 2. Official download URL | https://github.com/Megvii-BaseDetection/YOLOX/releases/download/0.1.1rc0/yolox_tiny.onnx |
| 3. File size | 20,219,662 bytes (20.2 MB), exact |
| 4. Licence | Apache-2.0 (YOLOX repository); weights trained on COCO, whose dataset lineage is an open counsel item; GitHub marks release 0.1.1rc0 as a pre-release |
| 5. SHA-256 | `427cc366d34e27ff7a03e2899b5e3671425c262ea2291f88bb942bc1cc70b0f7` (no GitHub digest exists for this 2021 upload; three independent Hugging Face uploads of identical size carry this LFS SHA-256: hr16/yolox-onnx, Heliosoph/yolox-onnx and inference4j/yolox-tiny; memescreamer/yolox-onnx is a clone of hr16 and does not count. No conflicting copy was found) |
| 6. Disk after extraction | 20.2 MB (single file, not extracted) |
| 7. RAM during installation and execution | No installation. Running: OpenVINO 250-450 MB at compile peak (200-350 MB steady); ONNX Runtime 150-250 MB; 350-650 MB if both are loaded in one process |
| 8. Why Phase 0 needs it | P0-4 detector benchmark on synthetic frames; P0-8 AI stand-in at 3 fps |
| 9. Mandatory or optional | Mandatory |

## 4. Python wheels (31, PyPI, CPython 3.13 win_amd64)

Resolution rules:
- 10 direct packages are pinned exactly; `sqlalchemy` is requested with its `[asyncio]` extra. The optional `av` (PyAV) wheel is **excluded** on the owner's instruction: it has no dependencies of its own, so excluding it removes exactly one wheel.
- The other 21 are their dependencies, evaluated for CPython 3.13 on Windows AMD64.
- Release cooldown: only files uploaded before 2026-11-20T00:00Z.
- An independent reviewer re-derived the same set (32 including av) and found nothing missing and nothing unneeded. Each transitive version is the highest one eligible. The only newer release, packaging 26.4 (2026-11-23), is excluded by the cutoff.

**SHA-256 verification method:** `uv lock` records the PyPI SHA-256 of every wheel. Before `uv sync` downloads anything, I compare the lock with this table (names, versions and SHA-256), and any difference stops the process. `uv sync` then refuses any file whose hash differs. The lock uses `exclude-newer = 2026-11-20T00:00:00Z`.

**RAM during installation:** `uv sync` uses 100-450 MB at peak, from parallel unpacking.

**Disk:** installed sizes marked exact are the sums of each wheel's RECORD file, from wheelodex.org metadata. The four largest wheels were too big for that service, so their figures are estimates. All files go into `D:\AI Vision\.local\.venv`, hard-linked from the uv cache on the same drive.

| # | Package | Version | Direct / required by | File size (bytes) | SHA-256 | Licence | Disk after install | RAM | Why Phase 0 needs it | Mandatory |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | annotated-doc | 0.0.7 | required by fastapi | 5,286 | `6bc31bbbec6dfaaedc1676dbc11dbda96fe22a2b5c400e9ebad113fec44a9dc6` | MIT | 8,786 bytes, exact | Negligible (loaded inside its parent's process) | Dependency of fastapi | Mandatory (dependency) |
| 2 | annotated-types | 0.8.0 | required by pydantic | 13,427 | `f072f4d804ea359e4eaf198b1af7a8b0943881a87f31bb764f8bf219bb9419e0` | MIT | 35,762 bytes, exact | Negligible (loaded inside its parent's process) | Dependency of pydantic | Mandatory (dependency) |
| 3 | anyio | 4.16.0 | required by fastapi, starlette | 134,521 | `c66ae634e0b8228396b801741beb3294326d4b6102f7bba4041c0dfb58c29026` | MIT | 548,785 bytes, exact | Negligible (loaded inside its parent's process) | Dependency of fastapi, starlette | Mandatory (dependency) |
| 4 | asyncpg | 0.32.0 | direct | 625,571 | `38640b106705fef8b0f46cdb5fd9dcf6a638eed5cadb0f441714a21405ca8a0a` | Apache-2.0 | 1,759,503 bytes, exact | In-process: adds 5-15 MB | PostgreSQL driver chosen by the design | Mandatory |
| 5 | click | 8.5.1 | required by uvicorn | 126,163 | `8bb5376d2006950386f8c6427613334a2acadc5f559cb80e638d00b4df957e37` | BSD-3-Clause | 448,199 bytes, exact | Negligible (loaded inside its parent's process) | Dependency of uvicorn | Mandatory (dependency) |
| 6 | colorama | 0.4.6 | required by pytest | 25,335 | `4f1d9991f5acc0ca119f9d443620b77f9d6b33703e51011c16baf57afb285fc6` | BSD-3-Clause | 76,297 bytes, exact | Negligible (loaded inside its parent's process) | Dependency of pytest | Mandatory (dependency) |
| 7 | fastapi | 0.165.0 | direct | 159,475 | `896f48462042bb4f162147eb8fac7e858753dc1f486765709baf105d70e4fc5b` | MIT | 938,856 bytes, exact | Per server process: 40-70 MB with its dependencies | P0-3 hook endpoint and P0-8 API stand-in (the real backend stack) | Mandatory |
| 8 | flatbuffers | 25.12.19 | required by onnxruntime | 26,661 | `7634f50c427838bb021c2d66a3d1168e9d199b0607e6329399f04846d42e20b4` | Apache-2.0 | 31,682 bytes, exact | Negligible (loaded inside its parent's process) | Dependency of onnxruntime | Mandatory (dependency) |
| 9 | greenlet | 3.5.6 | required by playwright, sqlalchemy | 324,086 | `5b602b4201b965a8354d74e232364a66ff243dd142e350d035f46169bb36e13d` | MIT AND PSF-2.0 | 850,933 bytes, exact | Negligible (loaded inside its parent's process) | Dependency of playwright, sqlalchemy | Mandatory (dependency) |
| 10 | h11 | 0.16.0 | required by uvicorn | 37,515 | `63cf8bbe7522de3bf65932fda1d9c2772064ffb3dae62d55932da54b31cb6c86` | MIT | 102,691 bytes, exact | Negligible (loaded inside its parent's process) | Dependency of uvicorn | Mandatory (dependency) |
| 11 | idna | 3.20 | required by anyio | 69,583 | `ab7ae7122974553370f0bdb919e1a960b2cd1bc1ef0276416d896db81c14582c` | BSD-3-Clause | 340,906 bytes, exact | Negligible (loaded inside its parent's process) | Dependency of anyio | Mandatory (dependency) |
| 12 | iniconfig | 2.3.1 | required by pytest | 7,552 | `9121e2c1fdb355232495be3194c8dfe87ccc2d5dee45947b78e68f499790d7a7` | MIT | 17,554 bytes, exact | Negligible (loaded inside its parent's process) | Dependency of pytest | Mandatory (dependency) |
| 13 | numpy | 2.5.5 | direct | 12,573,354 | `e0608d1585557b68dcb6a70a41654f7536567960afad79d91752d2863b242b68` | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0; the wheel bundles OpenBLAS (BSD-3-Clause) and libgfortran (GPL-3.0 with the GCC runtime exception) | 40-57 MB (estimate) | In-process: adds 20-40 MB | Tensors for P0-4 and P0-8 | Mandatory |
| 14 | onnxruntime | 1.32.0 | direct | 16,697,937 | `c7f9aa98036ba2a47aa041a4a8c6d0a1f7bfe1bde44c131dcd15ce334f2f148d` | MIT | 43-50 MB (estimate) | In-process: adds 100-200 MB with the model loaded | P0-4 ONNX Runtime backend (the upstream repository vanished on 2026-11-17, so it is hash-pinned and never the only option) | Mandatory |
| 15 | opentelemetry-api | 1.45.2 | required by fastapi | 60,335 | `2cbd737377e710ee740d261c94e93fa0f08e6d037c18f17513cc0a2d94479a34` | Apache-2.0 | 192,497 bytes, exact | Negligible (loaded inside its parent's process) | Dependency of fastapi | Mandatory (dependency) |
| 16 | openvino | 2026.4.1 | direct | 84,964,362 | `37c270c99d6de23439965e97cb5106389d3c8985f3b8bb90909a6ea0270db3f2` | Apache-2.0 | 221-255 MB (estimate) | In-process: adds 150-300 MB once the model is compiled | P0-4 OpenVINO backend; P0-8 AI stand-in | Mandatory |
| 17 | openvino-telemetry | 2025.2.0 | required by openvino | 25,227 | `bcb667e83a44f202ecf4cfa49281715c6d7e21499daec04ff853b7f964833599` | Apache-2.0 | 67,768 bytes, exact | Negligible | Dependency of openvino (no data sent without consent) | Mandatory (dependency) |
| 18 | packaging | 26.3 | required by onnxruntime, pytest | 129,956 | `d7193f7c8e4e93f444fde0262bf90af30e16fa0ad0ad44cb553c87339b23cd1c` | Apache-2.0 OR BSD-2-Clause | 531,307 bytes, exact | Negligible (loaded inside its parent's process) | Dependency of onnxruntime, pytest | Mandatory (dependency) |
| 19 | playwright | 1.65.2 | direct | 42,673,865 | `d0aec9e1c97b6f497f3d9f2ad6e1b7f299968e61239d71f100298b0690f3c776` | Apache-2.0 | 114-118 MB (estimate: node.exe 100.1 MB + driver 14.0 MB) | Separate driver process 50-90 MB, plus the Edge tree 250-550 MB | Drives the installed Edge for the WHEP checks in P0-3 and P0-8; no browser download. Bundles its own Node.js 26.13.1 driver and does not use the system Node | Mandatory |
| 20 | pluggy | 1.7.0 | required by pytest | 27,082 | `7dd7b0d8832ba3cb632c306926ded123429211b83641b35dc5c41ad2d34f9bec` | MIT | 80,671 bytes, exact | Negligible (loaded inside its parent's process) | Dependency of pytest | Mandatory (dependency) |
| 21 | protobuf | 7.36.2 | required by onnxruntime | 456,514 | `a300819d441e078a5608c0d3c709796bb548136058fda017ae51d425b44fd353` | BSD-3-Clause | 1,705,663 bytes, exact | Negligible (loaded inside its parent's process) | Dependency of onnxruntime | Mandatory (dependency) |
| 22 | psutil | 7.2.2 | direct | 137,737 | `eb7e81434c8d223ec4a219b5fc1c47d0417b12be7ea866e24fb5ad6e84b3d988` | BSD-3-Clause | 449,834 bytes, exact | Negligible | 2-second RAM and process sampling for `ram.json` and the per-spike evidence | Mandatory (evidence) |
| 23 | pydantic | 2.14.4 | required by fastapi | 494,865 | `653a2ad9f6d8858529c77c72717d0ea991d6c6837fe683246b2f4b2bbfc3fadc` | MIT | 1,981,477 bytes, exact | Negligible (loaded inside its parent's process) | Dependency of fastapi | Mandatory (dependency) |
| 24 | pydantic-core | 2.50.5 | required by pydantic | 2,268,229 | `d34c0d4dd4a318f2be788a60a972c3a1ed5da0155a7c06d6dd810dc5d60ad704` | MIT | 6,149,192 bytes, exact | Negligible (loaded inside its parent's process) | Dependency of pydantic | Mandatory (dependency) |
| 25 | pygments | 2.21.0 | required by pytest | 1,250,147 | `2363c69b61c4a97c838da3b130dcd6468f4848992b21a82f2a63ec34377137d9` | BSD-2-Clause | 4,592,255 bytes, exact | Negligible (loaded inside its parent's process) | Dependency of pytest | Mandatory (dependency) |
| 26 | pytest | 9.2.0 | direct | 411,776 | `07acdcf88ec174f907dc01af70bf52d49b014bbab03faeeade31c96b18c2e588` | MIT | 1,441,590 bytes, exact | pytest process 50-100 MB | Runner for `aiv test spikes` and the repository tests (gate commands) | Mandatory |
| 27 | sqlalchemy | 2.1.9 | direct | 2,442,705 | `7fa9e073eaabcd9286fd60ec587a9e0d7a2ff10136056df954c50639815785c6` | MIT | 9,722,080 bytes, exact | In-process: adds 15-30 MB | P0-8 API stand-in sessions (with the asyncio extra) | Mandatory |
| 28 | starlette | 1.10.0 | required by fastapi | 80,571 | `478c0ab3b4ced6e82719849c118fa406f0278a3499c1a898cd15cd31bdc38ce4` | BSD-3-Clause | 272,292 bytes, exact | Negligible (loaded inside its parent's process) | Dependency of fastapi | Mandatory (dependency) |
| 29 | typing-extensions | 4.16.0 | required by anyio, fastapi, opentelemetry-api, pydantic, pydantic-core, sqlalchemy, typing-inspection | 45,571 | `481caa481374e813c1b176ada14e97f1f67a4539ce9cfeb3f350d78d6370c2e8` | PSF-2.0 | 182,340 bytes, exact | Negligible (loaded inside its parent's process) | Dependency of anyio, fastapi, opentelemetry-api, pydantic, pydantic-core, sqlalchemy, typing-inspection | Mandatory (dependency) |
| 30 | typing-inspection | 0.4.5 | required by fastapi, pydantic | 14,874 | `bc210535442b39e1bf2805e0c7a17dfd6a4ace760c84c7f7d16245d23a6b1c39` | MIT | 54,482 bytes, exact | Negligible (loaded inside its parent's process) | Dependency of fastapi, pydantic | Mandatory (dependency) |
| 31 | uvicorn | 0.54.0 | direct | 87,427 | `505bdb0f318731d45f1f712071fc781a8981f6847a31c902c9f5e652d4f67faf` | BSD-3-Clause | 289,863 bytes, exact | Included above | ASGI server for the stand-ins | Mandatory |

Total: 166,397,709 bytes downloaded. Installed: about 440-530 MB before bytecode, 460-575 MB with compiled `.pyc` files (estimate). Download URLs are the `files.pythonhosted.org` addresses below, as listed by PyPI.

<details><summary>Exact download URLs for the 31 wheels</summary>

- https://files.pythonhosted.org/packages/5e/b1/9530d6bee606979d54501adcc767d958a38929827f11a524b0d93429d2ad/annotated_doc-0.0.7-py3-none-any.whl
- https://files.pythonhosted.org/packages/99/91/8acff4f5e50511b911bbccb72b8628a49c68ce14148cd9f6431094859a90/annotated_types-0.8.0-py3-none-any.whl
- https://files.pythonhosted.org/packages/a9/16/7757fb84c819accc7d7e9af5291b261e4abb8627ee040f99e7d35ef2457a/anyio-4.16.0-py3-none-any.whl
- https://files.pythonhosted.org/packages/ee/46/0a4e92f4310da644b28595b22ef2fff1ffd3dab84953dc8b4c5eef72b764/asyncpg-0.32.0-cp313-cp313-win_amd64.whl
- https://files.pythonhosted.org/packages/31/7d/164b7ffc8624fe9efb4221bf9af485d5c1e41b9ae118045d2b6dc5457d8b/click-8.5.1-py3-none-any.whl
- https://files.pythonhosted.org/packages/d1/d6/3965ed04c63042e047cb6a3e6ed1a63a35087b6a609aa3a15ed8ac56c221/colorama-0.4.6-py2.py3-none-any.whl
- https://files.pythonhosted.org/packages/c4/c1/3b74c030262a1b38b1fee180f80b4007bbc11c9ac12028cb18c7bcecaec9/fastapi-0.165.0-py3-none-any.whl
- https://files.pythonhosted.org/packages/e8/2d/d2a548598be01649e2d46231d151a6c56d10b964d94043a335ae56ea2d92/flatbuffers-25.12.19-py2.py3-none-any.whl
- https://files.pythonhosted.org/packages/86/da/b7669b09586365654083a62bd0724cf06cb74bd5085a15cdd161271f992f/greenlet-3.5.6-cp313-cp313-win_amd64.whl
- https://files.pythonhosted.org/packages/04/4b/29cac41a4d98d144bf5f6d33995617b185d14b22401f75ca86f384e87ff1/h11-0.16.0-py3-none-any.whl
- https://files.pythonhosted.org/packages/58/a2/bb081bab032533a855d44de1d56f8e8426114ff1ba5d1f07a438a0a654f8/idna-3.20-py3-none-any.whl
- https://files.pythonhosted.org/packages/56/43/4ca9e49d27a1fcf6bece6f6aec0ea46bb9112489b93d4b688fb415457bdb/iniconfig-2.3.1-py3-none-any.whl
- https://files.pythonhosted.org/packages/45/74/bb9161943fb65caf24e4bb04c788f5c7815e6cb78ac595e7f46781033c82/numpy-2.5.5-cp313-cp313-win_amd64.whl
- https://files.pythonhosted.org/packages/6f/ee/a776ccc71ba54de3739c20c7c815d9695c55db1d08e2b3c621452676c23f/onnxruntime-1.32.0-cp313-cp313-win_amd64.whl
- https://files.pythonhosted.org/packages/a9/2d/610db864d7513158cebb8f36cc88e67e73bd6c7aa1905ef18d89e1281c81/opentelemetry_api-1.45.2-py3-none-any.whl
- https://files.pythonhosted.org/packages/35/e2/917952cd8d21351d10bf0ce694421de92a2b14a6269f0ba13d2504fcf6a9/openvino-2026.4.1-22982-cp313-cp313-win_amd64.whl
- https://files.pythonhosted.org/packages/3b/ac/5ab0ca0aa269ad3c73f7bfc3801b10e5f56f75a31bf68c1ae8bd51cf70a4/openvino_telemetry-2025.2.0-py3-none-any.whl
- https://files.pythonhosted.org/packages/63/34/ba1c580383c9eada3711951fef0795c80b829a078d72188184bcab9dd527/packaging-26.3-py3-none-any.whl
- https://files.pythonhosted.org/packages/51/9b/f071a3f3250017941a9d0ae27b8fe4deb141ce37b6b9fa176ff5bf8f34df/playwright-1.65.2-py3-none-win_amd64.whl
- https://files.pythonhosted.org/packages/40/9e/2b38731e0fc536806f16490e1a12d7f0dc2a1235aa8cc07bcc75416a7daa/pluggy-1.7.0-py3-none-any.whl
- https://files.pythonhosted.org/packages/8a/55/b77bda4e5e5f5971fb51b07663694690e9afdb9402136c16a522bd621cad/protobuf-7.36.2-cp310-abi3-win_amd64.whl
- https://files.pythonhosted.org/packages/b4/90/e2159492b5426be0c1fef7acba807a03511f97c5f86b3caeda6ad92351a7/psutil-7.2.2-cp37-abi3-win_amd64.whl
- https://files.pythonhosted.org/packages/8a/8c/824a686c4ba815ddb0722f9e66272088bccd4e1ae1d2f7015375e4a4fc7f/pydantic-2.14.4-py3-none-any.whl
- https://files.pythonhosted.org/packages/7b/08/2759efbffc5643787a5a0a6e19b98805d102346a8e52ad2a181a92bd55ea/pydantic_core-2.50.5-cp313-cp313-win_amd64.whl
- https://files.pythonhosted.org/packages/71/46/17f022dd3e953bf20a04a028a21ec746d942f8d2af30fa0f124fa0e6a684/pygments-2.21.0-py3-none-any.whl
- https://files.pythonhosted.org/packages/51/39/1f5d8c8877a0fa327db959c19341d4be61660de1ab6b7391f9eb805bcd67/pytest-9.2.0-py3-none-any.whl
- https://files.pythonhosted.org/packages/41/1e/1b81e7d1ea49e099ac0881117ab411eab9bd3bb3d6202b54a82bd42e6e86/sqlalchemy-2.1.9-cp313-cp313-win_amd64.whl
- https://files.pythonhosted.org/packages/88/2e/947cfe02def9371c07cd5bf5b6b61c829e9aecb9904db02a66cfafbc1eec/starlette-1.10.0-py3-none-any.whl
- https://files.pythonhosted.org/packages/49/d3/b8441a820a491ddfc024b0b0cf0393375b75ea13866d9c66727e54c2fc80/typing_extensions-4.16.0-py3-none-any.whl
- https://files.pythonhosted.org/packages/de/0c/ea2544850a7c135e15033a5c7a8e7211136184b7ae63e2239d557c2b3019/typing_inspection-0.4.5-py3-none-any.whl
- https://files.pythonhosted.org/packages/38/0c/b54a4fdd7f90a3af8b02ebc9ce6712c2c208b7926a2f7bad95c33ebbe943/uvicorn-0.54.0-py3-none-any.whl

</details>

## 5. npm packages (50, registry.npmjs.org) for P0-5 and `next start`

Resolution rules:
- Root manifest: next 16.4.6, react and react-dom 19.3.1, typescript 7.0.2, @biomejs/biome 2.6.9, tailwindcss and @tailwindcss/postcss 4.3.5, @types/react 19.3.3, @types/react-dom 19.3.0, @types/node 24.19.4.
- Tools: the installed pnpm 11.11 and Node 24.13.
- Only win32-x64 platform packages install; pnpm skips 79 packages for other platforms (it reads their metadata but fetches no tarballs).
- Bundled dependencies come inside their parent's tarball.
- No peer dependency needs auto-installing.
- No package has an install or postinstall script.
- An independent reviewer re-derived exactly the same 50 packages using npm's own semver library, and every field matched the registry.

**Hash method:**
- The npm registry publishes **no SHA-256 and no compressed size** for package tarballs. It provides only the SHA-512 `integrity` value, which pnpm verifies on download, and a SHA-1 `shasum`.
- A SHA-256 can only be computed after downloading, so each package's full SHA-512 integrity value is listed below instead.
- `pnpm install --lockfile-only` first writes `pnpm-lock.yaml` from metadata only. I compare it with this table, and any difference stops the process.
- The install then runs with `--frozen-lockfile`, and pnpm rejects any tarball whose SHA-512 differs.

**Timing:** pnpm's `minimumReleaseAge` (1440 minutes) is measured from the moment of install. @types/node 24.19.4 and @types/react 19.3.3 were published 2026-11-25 at 11:36Z and 14:37Z, so the npm step must not run before **2026-11-26 14:38 UTC (20:08 IST)**.

**RAM during installation:** `pnpm install` uses 150-600 MB at peak.

**Disk:** unpacked sizes are exact registry values. They live in the pnpm store at `D:\AI Vision\.local\pnpm-store`, and node_modules is hard-linked from it on the same drive, so there is one copy.

| # | Package | Version | Required by | Unpacked bytes (exact) | SHA-512 integrity (registry; no SHA-256 published) | Licence | RAM | Why | Mandatory |
|---|---|---|---|---|---|---|---|---|---|
| 1 | @alloc/quick-lru | 5.3.0 | @tailwindcss/postcss@4.3.5 | 16,601 | `sha512-U4+70Pc5ZS9osnCBCE5Jha/ciHM+Yp+CNMNC/7HvYbNRk1Ldd+f7qO65W5qfhu/TCv+/ozljlXXe9Nj8419DMA==` | MIT | Inside the build total | Dependency of the Tailwind toolchain | Optional (with Tailwind) |
| 2 | @biomejs/biome | 2.6.9 | (root) | 1,175,456 | `sha512-RelCBDzTXu4DBU8c35P4iMrDO80SUjW0OgjDA7CT1z3UcCU5IclWTZ2XnMelI4frQL//xg2K2BQxAhcOKxdPQA==` | MIT OR Apache-2.0 | 50-120 MB while running | Lint and format, part of the planned build profile measured in P0-5 | Mandatory |
| 3 | @biomejs/cli-win32-x64 | 2.6.9 | @biomejs/biome@2.6.9 | 120,832,024 | `sha512-mwarNc4GEg5JknsRaJDyJDFr4kICD7snsGM8yYFOoIHimSU1ekWNbcZ44QDa6/30fUZC9077wbBpXE8fp03aug==` | MIT OR Apache-2.0 | Inside the Biome figure | Native Biome binary for Windows x64 | Mandatory (dependency) |
| 4 | @img/colour | 1.1.0 | sharp@0.35.5 | 73,264 | `sha512-Td76q7j57o/tLVdgS746cYARfSyxk8iEfRxewL9h4OMzYhbW4TAcppl0mT4eyqXddh6L/jwoM75mo7ixa/pCeQ==` | MIT | 0 MB unless used | Dependency of sharp | Optional (installed automatically) |
| 5 | @img/sharp-win32-x64 | 0.35.5 | sharp@0.35.5 | 19,812,379 | `sha512-x76eH0vEiHlcMQu8Y8IenntaACtddpT6W0wmXtWrnKcnKI7ME5DdgqhAD6SEWOEl1v2zDvkZDhFA9KnURwpfqg==` | Apache-2.0 AND LGPL-3.0-or-later (libvips LGPL part; dev only) | 0 MB unless used | Native sharp/libvips for Windows x64, pulled in with sharp | Optional (installed automatically) |
| 6 | @jridgewell/gen-mapping | 0.3.13 | @jridgewell/remapping@2.3.5 | 93,797 | `sha512-2kkt/7niJ6MgEPxF0bYdQ6etZaA+fQvDcLKckhy1yIQOzaoKjBBjSj63/aLVjYE3qhRt5dvM+uUyfCg6UKCBbA==` | MIT | Inside the build total | Dependency of the Tailwind toolchain | Optional (with Tailwind) |
| 7 | @jridgewell/remapping | 2.3.5 | @tailwindcss/node@4.3.5 | 59,366 | `sha512-LI9u/+laYG4Ds1TDKSJW2YPrIlcVYOwi2fUC6xB43lueCjgxV4lffOCZCtYFiH6TNOX+tQKXx97T4IKHbhyHEQ==` | MIT | Inside the build total | Dependency of the Tailwind toolchain | Optional (with Tailwind) |
| 8 | @jridgewell/resolve-uri | 3.1.3 | @jridgewell/trace-mapping@0.3.31 | 53,365 | `sha512-lhTtjtoEArWBjismtfS761S9Hlyn+nIZqOZVYoZ1Xn82PMNMVnk+jj/NhC4fAXGTs7ydONcJiR5vyQBTMDu27g==` | MIT | Inside the build total | Dependency of the Tailwind toolchain | Optional (with Tailwind) |
| 9 | @jridgewell/sourcemap-codec | 1.6.0 | @jridgewell/gen-mapping@0.3.13, @jridgewell/trace-mapping@0.3.31, magic-string@1.4.5 | 96,626 | `sha512-T7jf+5zgsZHwNJ4lvQ7/aezbyk0nNX+zJVWpmHA7VYsEx7a7qr5Rg5IbtJFqkgze5Y2sruq1RUY8Q837Od7iFw==` | MIT | Inside the build total | Dependency of the Tailwind toolchain | Optional (with Tailwind) |
| 10 | @jridgewell/trace-mapping | 0.3.31 | @jridgewell/gen-mapping@0.3.13, @jridgewell/remapping@2.3.5 | 146,724 | `sha512-zzNR+SdQSDJzc8joaeP8QQoCQr8NuYx2dIIytl1QeBEZHJ9uW6hebsrYgbz8hJwUQao3TWCMtmfV8Nu1twOLAw==` | MIT | Inside the build total | Dependency of the Tailwind toolchain | Optional (with Tailwind) |
| 11 | @next/env | 16.4.6 | next@16.4.6 | 11,895 | `sha512-SunBjJ6t+oBtecS3dTjdVuMhUogP5wD/vrGL5EVuQYM1iS4O5ilL51HkiJ3sPjMzRHiCChvr4dbaSJbR7F3lxA==` | MIT | Inside its parent's process | Dependency of next | Mandatory (dependency) |
| 12 | @next/swc-win32-x64-msvc | 16.4.6 | next@16.4.6 | 110,267,909 | `sha512-3ZG15/5WIdlTQsIEvc9sPTTSL5XFrlLklIKmfF4fwsDnoAhu6NcBDXsk3mbGxNyo6aVLEGex+fHCv2MahY7a9g==` | MIT | Inside the next build total | Native compiler used by next on Windows x64 | Mandatory (dependency) |
| 13 | @swc/helpers | 0.5.23 | next@16.4.6 | 282,322 | `sha512-5lSsMOTXURePglDfvuAQUqkGek9Hg2kksOYay2m0+XR++b2NWYL/4sWyuvVBIs8oKnJaxkdi9whaL/sqN13afw==` | Apache-2.0 | Inside its parent's process | Dependency of next | Mandatory (dependency) |
| 14 | @tailwindcss/node | 4.3.5 | @tailwindcss/postcss@4.3.5 | 130,749 | `sha512-yT53FzV4ke0cr/BguDxhWMpm5MJu1O2muzk+tKw6lKHjODAsYArBbWwFbJiaksfzFv1tpkO9QHGzmfs1hJT66g==` | MIT | Inside the build total | Dependency of the Tailwind toolchain | Optional (with Tailwind) |
| 15 | @tailwindcss/oxide | 4.3.5 | @tailwindcss/postcss@4.3.5 | 29,783 | `sha512-PynqGLZsZvwM9tqD/CUxkOIfyd6K5elZ2MooauzJryP/UqXYgi3yYbtt3N0Xe+MHV/eFKPFQCEfIKAqlAS1CBg==` | MIT | Inside the build total | Dependency of the Tailwind toolchain | Optional (with Tailwind) |
| 16 | @tailwindcss/oxide-wasm32-wasi | 4.3.5 | @tailwindcss/oxide@4.3.5 | 6,561,250 | `sha512-OJhFmlEfdzMr+avACdi40RPtnkW0B6hXyxL/8r+tnEHBWZji36CYRjEXrrvgBmaYsD3oEOBqwYFRKsYvzFe7Bw==` | MIT | Inside the build total | Dependency of the Tailwind toolchain (WASM fallback; pnpm installs it because its package declares no platform) Bundles: @emnapi/core, @emnapi/runtime, @emnapi/wasi-threads, @napi-rs/wasm-runtime, @tybys/wasm-util, tslib. | Optional (with Tailwind) |
| 17 | @tailwindcss/oxide-win32-x64-msvc | 4.3.5 | @tailwindcss/oxide@4.3.5 | 3,246,765 | `sha512-XiKFfIy1RWe7qK4WqByxNW7Oz1/nkOy8o/BWhHminyV1PmpUd8Eedj5v2A8h2kpqeVlz6xRnwk9Fr/ZXNLcZfg==` | MIT | Inside the build total | Dependency of the Tailwind toolchain | Optional (with Tailwind) |
| 18 | @tailwindcss/postcss | 4.3.5 | (root) | 101,328 | `sha512-FAV37Tlx9wBiT/hkfgVD0Q6CWsP2oUX3lf28nrfjW8+ksILjnpuFulUqWDfNR4/ZiEHHDRBX8DUTzD1Rys687A==` | MIT | Inside the build total | Tailwind's PostCSS integration for Next | Optional (recommended) |
| 19 | @types/node | 24.19.4 | (root) | 2,615,153 | `sha512-s04odlR3ksJrLu7QLi+pddkWLD0RmSbcP9KuWn2/ozQKAp/YgwBC/6x9kJj8yAzZnGPfxePm7zm7nysVPCRagw==` | MIT | Inside the type-check figure | Types for the build | Mandatory |
| 20 | @types/react | 19.3.3 | (root) | 408,472 | `sha512-K8uWpJc4teiuOPdiP1umjeA9rGMgVPiXuoL66fcS1QlwBT1WMqY8PORmub9FadopIs+RCW6siYEs7Lpq+vDlog==` | MIT | Inside the type-check figure | Types for the build | Mandatory |
| 21 | @types/react-dom | 19.3.0 | (root) | 32,862 | `sha512-ZI7bU42mZXXKHn/qNLEw2IrbiINU7X5+vfgdixBHkCNpYWXjKgfQ/P+uyGb5CjOLB9UcnTeg3rylQtV2hym44Q==` | MIT | Inside the type-check figure | Types for the build | Mandatory |
| 22 | @typescript/typescript-win32-x64 | 7.0.2 | typescript@7.0.2 | 28,365,027 | `sha512-0BQ3HkAHHlKLSp1qRvf3SUhGpGsDuhB/jgFw75guyqbxJqEaS0Cw/VFO8i2nHglJUzQCRtMMR/IBAKE3ETMC4g==` | Apache-2.0 | Inside the type-check figure | Native TypeScript 7 compiler for Windows x64 | Mandatory (dependency) |
| 23 | baseline-browser-mapping | 2.11.39 | next@16.4.6 | 137,401 | `sha512-Q9buOYhr2ggrEZpImICecZTJHCCd8yXkRUokFlUEQ8uiD6oP82F4W4jWnhOHZYV+wlvrC51V7Wy0ULyWjil5Wg==` | Apache-2.0 | Inside its parent's process | Dependency of next | Mandatory (dependency) |
| 24 | caniuse-lite | 1.0.30001828 | next@16.4.6 | 235,517 | `sha512-7MWeT+3DlrpuDybTWHl4Zb1Z80Z1fLLnOXuBjDXebzDVcqnEWUlV8JcbASg8B8BhcW8QT2UiR1KAtzYFIZHZYA==` | CC-BY-4.0 | Inside its parent's process | Dependency of next | Mandatory (dependency) |
| 25 | client-only | 0.0.1 | styled-jsx@5.1.6 | 611 | `sha512-IV3Ou0jSMzZrd3pZ48nLkT9DA7Ag1pnPzaiQhpW7c3RbcqqzvzzVu+L8gfqMp/8IM2MQtSiqaCxrrcfu8I8rMA==` | MIT | Inside its parent's process | Dependency of styled-jsx | Mandatory (dependency) |
| 26 | csstype | 3.2.4 | @types/react@19.3.3 | 1,346,277 | `sha512-PoKaoPzQapnEoqUSnHx1u6W6ku8CVEgKsnpmmzU3m1nwkidpPBQ8V/Zq2+bWNrsOKoKLwTGdbx6xF7BXP1zLVQ==` | MIT | Inside its parent's process | Dependency of @types/react | Mandatory (dependency) |
| 27 | detect-libc | 2.1.2 | lightningcss@1.33.0, sharp@0.35.5 | 26,437 | `sha512-Btj2BOOO83o3WyH59e8MgXsxEQVcarkUOpEYrubB0urwnN10yQ364rsiByU11nZlqWYZm05i/of7io4mzihBtQ==` | Apache-2.0 | Inside the build total | Dependency of the Tailwind toolchain | Optional (with Tailwind) |
| 28 | enhanced-resolve | 5.27.0 | @tailwindcss/node@4.3.5 | 545,286 | `sha512-Do6BB2xzlcc/odFg+XEYyneAx4T/WfywO71yw9ePS2tVfRsf7JVR4mUeELadIeHzixkzbG5DpluiEFPi2WGfYQ==` | MIT | Inside the build total | Dependency of the Tailwind toolchain | Optional (with Tailwind) |
| 29 | graceful-fs | 4.2.12 | enhanced-resolve@5.27.0 | 33,272 | `sha512-iuyGF2E4oafQfPsRrG2wtY2ILupMhvtdrhzrxB+0VcjsPpSPttpfYdjnGFGsTi5MaJFjI1jOKHPQ6UTbTj9TAw==` | BlueOak-1.0.0 | Inside the build total | Dependency of the Tailwind toolchain | Optional (with Tailwind) |
| 30 | jiti | 2.7.0 | @tailwindcss/node@4.3.5 | 1,751,293 | `sha512-AC/7JofJvZGrrneWNaEnJeOLUx+JlGt7tNa0wZiRPT4MY1wmfKjt2+6O2p2uz2+skll8OZZmJMNqeke7kKbNgQ==` | MIT | Inside the build total | Dependency of the Tailwind toolchain | Optional (with Tailwind) |
| 31 | lightningcss | 1.33.0 | @tailwindcss/node@4.3.5 | 513,814 | `sha512-WkUDrojuJs0xkgGf2udWxa3yGBRxPtxUkB79i6aCZLRgc7PM8fZe9TosfPDcvEpQZbuFASnHYmRLBLUbmLOIIA==` | MPL-2.0 | Inside the build total | Dependency of the Tailwind toolchain | Optional (with Tailwind) |
| 32 | lightningcss-win32-x64-msvc | 1.33.0 | lightningcss@1.33.0 | 9,501,288 | `sha512-OlEICDx/Xl0FqSp4bry8zFnCvGpig3Gl4gCquvYwHuqJKEC1+n9NgDniFvqHGmMv1ZkqDJrDqKKSykTDX+ehuA==` | MPL-2.0 | Inside the build total | Dependency of the Tailwind toolchain | Optional (with Tailwind) |
| 33 | magic-string | 1.4.5 | @tailwindcss/node@4.3.5 | 104,305 | `sha512-oLLC2+YvQUfAa+vxoufE/yc1icb87M9iXIRqAoR/2EhE/8cb3SF/+Gi0c2By1B+5Vz2e2vQtUvHiu1+63Znh+w==` | MIT | Inside the build total | Dependency of the Tailwind toolchain | Optional (with Tailwind) |
| 34 | nanoid | 3.3.20 | postcss@8.5.23, postcss@8.5.33 | 26,808 | `sha512-uKdg2G3GNCKQn9byYOpxbGqrT2fGO5KRt5J/8b3pok8rT6qxGWF6hxMyJiEYtAf+FVyYuD9hRaDqX5uPFYJ4ZQ==` | MIT | Inside its parent's process | Dependency of postcss | Mandatory (dependency) |
| 35 | next | 16.4.6 | (root) | 192,293,410 | `sha512-QZJiYhaZLJMo2KpkQGQIwvmd79WVsAWeYIU554a8d7zArS3si/IRy3lBNV/rtYhE70oLwdLYhPAXLPx8HwcwtA==` | MIT | `next build` 900-2,500 MB peak for the process tree at defaults (700-1,300 MB with `experimental.cpus` 1-2 and `TURBO_TASKS_AVAILABLE_PARALLELISM=2`); `next start` 100-250 MB | P0-5 build-memory measurement; P0-8 `next start` | Mandatory |
| 36 | picocolors | 1.1.1 | postcss@8.5.23, postcss@8.5.33 | 6,373 | `sha512-xceH2snhtb5M9liqDsmEw56le376mTZkEX/jEb/RxNFyegNul7eNslCXP9FDj/Lcu0X8KEyMceP2ntpaHrDEVA==` | ISC | Inside its parent's process | Dependency of postcss | Mandatory (dependency) |
| 37 | postcss | 8.5.23 | next@16.4.6 | 216,017 | `sha512-g50586zr4bZmwFiTlflMu8E0bDTb5I5gertgwAKmsdUlTQIhZtunzUlD1WSzwcVWPoAVpsrA6vlfCD7oXvRwgg==` | MIT | Inside its parent's process | Dependency of next | Mandatory (dependency) |
| 38 | postcss | 8.5.33 | @tailwindcss/postcss@4.3.5 | 221,284 | `sha512-RVHEU9/Pp1Fnjr/MpAJsZoADukCKhfIi15OunEYiGktIkYLkPVvC1sioWolGDS7XByMTx9m/IGbro0Js13zhnQ==` | MIT | Inside its parent's process | Dependency of @tailwindcss/postcss | Mandatory (dependency) |
| 39 | react | 19.3.1 | (root) | 178,663 | `sha512-QNhWdt7nrgVWWQG58QuGsAR3jv3Hbe4mb4vz7w2csnHavciZJgda1CPNaldF6eVxv90ud3jUXpKlHL69gO38yw==` | MIT | Inside the next processes | UI runtime | Mandatory |
| 40 | react-dom | 19.3.1 | (root) | 8,067,632 | `sha512-Y0bARz53lhEC1NMCASs0/j+faB/zqt3R8hpvg1e8+61ZVJ4UL0UdC4cBbXfZMcIuhrfgeILTLe+ZeBCavQPtKQ==` | MIT | Inside the next processes | UI runtime | Mandatory |
| 41 | scheduler | 0.28.0 | react-dom@19.3.1 | 82,659 | `sha512-juorfCmIkIw8tT+p5BXSm6PJjQF/ycEYmKyzURCIt/RaZIhL+PulbQ9Yu2z1HdOJDdqDTlxA1+xKBmHXJsczAw==` | MIT | Inside its parent's process | Dependency of react-dom | Mandatory (dependency) |
| 42 | semver | 7.8.6 | sharp@0.35.5 | 118,657 | `sha512-9lpSSU4Mly3mrtruwLs1eLK6+gzbzqeBFwRNjIjE+9LuDpWdYctrQlQ3ej1Ilgi7gknpsTRnPoLP8DpCHqHIJw==` | ISC | 0 MB unless used | Dependency of sharp | Optional (installed automatically) |
| 43 | sharp | 0.35.5 | next@16.4.6 | 962,168 | `sha512-Ywn4OnzGukp7CDMrp08RQ50YKmuwG47brZgIVPTvBaaAfQlRlygrRqSrxdCiL9M+LlzLBiJ68IR1QqvzHyjC7g==` | Apache-2.0 | 0 MB unless images are optimised | Installed automatically as an optional dependency of next (image optimisation). Not used by the P0 app; skipping it would also skip next's native compiler | Optional (installed automatically) |
| 44 | source-map-js | 1.2.4 | @tailwindcss/node@4.3.5, postcss@8.5.23, postcss@8.5.33 | 149,907 | `sha512-J7ZjMvHd9O1fcT/5V09QWaaSl2BbWx3F6O08spde82Namf9UB0GxRVIPiNbVsdKkoizHiSpTodo3vp2bAy91MA==` | BSD-3-Clause | Inside its parent's process | Dependency of @tailwindcss/node | Mandatory (dependency) |
| 45 | styled-jsx | 5.1.6 | next@16.4.6 | 1,032,395 | `sha512-qSVyDTeMotdvQYoHWLNGwRFJHC+i+ZvdBRYosOFgC+Wg1vx4frN2/RG/NA7SYqqvKNLf39P2LSRA2pu6n0XYZA==` | MIT | Inside its parent's process | Dependency of next | Mandatory (dependency) |
| 46 | tailwindcss | 4.3.5 | (root), @tailwindcss/node@4.3.5, @tailwindcss/postcss@4.3.5 | 787,200 | `sha512-FcQk9BuffmEHJP2G0XmB2SplU1aLTI7j07Kunk+U74Ny+XiWOtzXz9aujFZ/avntw1e2cOv/3PkgzflQ7gX2vQ==` | MIT | Inside the build total | Planned CSS framework; makes the build measurement realistic | Optional (recommended) |
| 47 | tapable | 2.3.4 | enhanced-resolve@5.27.0 | 110,043 | `sha512-NHFiWnAbMJxNNpBwiO7jJVGDuqMxT9/oV8v57RR+fgBQShkJil5inGD8/xWy0hjLyHQyX1tu27QANhlz3KBqCg==` | MIT | Inside the build total | Dependency of the Tailwind toolchain | Optional (with Tailwind) |
| 48 | tslib | 2.9.1 | @swc/helpers@0.5.23 | 92,088 | `sha512-a4Ux9VKuIMHsOS7ENbEq6hK2ZGYIT27Rtl0E4eD9KqwxhKiQeMZE/9xb3IdYwWaSOyIBQLExhQgXDTYoiCxnWA==` | 0BSD | Inside its parent's process | Dependency of @swc/helpers | Mandatory (dependency) |
| 49 | typescript | 7.0.2 | (root) | 2,497,498 | `sha512-8FYau96o3NKOhbjKi/qNvG/W5jhzxkbdm5sj9AbZ/5T5sWqn3hJgLfGx27sRKZWTvyzCP8dLRBTf5tBTSRVUNA==` | Apache-2.0 | 200-500 MB during the type-check step, inside the build total | TypeScript 7 type check inside the build (fallback 6.0.3 if P0-5 fails, which would be a separate approval) | Mandatory |
| 50 | undici-types | 7.24.6 | @types/node@24.19.4 | 116,546 | `sha512-WRNW+sJgj5OBN4/0JpHFqtqzhpbnV0GuB+OozA9gCL7a993SmU+1JBZCzLNxYsbMfIeDL+lTsphD5jN5N+n0zg==` | MIT | Inside its parent's process | Dependency of @types/node | Mandatory (dependency) |

Total unpacked: 515,567,966 bytes in 11,660 files (exact). Compressed download: about 130-200 MB (estimate, by content type; see section 1).

<details><summary>Exact tarball URLs for the 50 packages</summary>

- https://registry.npmjs.org/@alloc/quick-lru/-/quick-lru-5.3.0.tgz
- https://registry.npmjs.org/@biomejs/biome/-/biome-2.6.9.tgz
- https://registry.npmjs.org/@biomejs/cli-win32-x64/-/cli-win32-x64-2.6.9.tgz
- https://registry.npmjs.org/@img/colour/-/colour-1.1.0.tgz
- https://registry.npmjs.org/@img/sharp-win32-x64/-/sharp-win32-x64-0.35.5.tgz
- https://registry.npmjs.org/@jridgewell/gen-mapping/-/gen-mapping-0.3.13.tgz
- https://registry.npmjs.org/@jridgewell/remapping/-/remapping-2.3.5.tgz
- https://registry.npmjs.org/@jridgewell/resolve-uri/-/resolve-uri-3.1.3.tgz
- https://registry.npmjs.org/@jridgewell/sourcemap-codec/-/sourcemap-codec-1.6.0.tgz
- https://registry.npmjs.org/@jridgewell/trace-mapping/-/trace-mapping-0.3.31.tgz
- https://registry.npmjs.org/@next/env/-/env-16.4.6.tgz
- https://registry.npmjs.org/@next/swc-win32-x64-msvc/-/swc-win32-x64-msvc-16.4.6.tgz
- https://registry.npmjs.org/@swc/helpers/-/helpers-0.5.23.tgz
- https://registry.npmjs.org/@tailwindcss/node/-/node-4.3.5.tgz
- https://registry.npmjs.org/@tailwindcss/oxide/-/oxide-4.3.5.tgz
- https://registry.npmjs.org/@tailwindcss/oxide-wasm32-wasi/-/oxide-wasm32-wasi-4.3.5.tgz
- https://registry.npmjs.org/@tailwindcss/oxide-win32-x64-msvc/-/oxide-win32-x64-msvc-4.3.5.tgz
- https://registry.npmjs.org/@tailwindcss/postcss/-/postcss-4.3.5.tgz
- https://registry.npmjs.org/@types/node/-/node-24.19.4.tgz
- https://registry.npmjs.org/@types/react/-/react-19.3.3.tgz
- https://registry.npmjs.org/@types/react-dom/-/react-dom-19.3.0.tgz
- https://registry.npmjs.org/@typescript/typescript-win32-x64/-/typescript-win32-x64-7.0.2.tgz
- https://registry.npmjs.org/baseline-browser-mapping/-/baseline-browser-mapping-2.11.39.tgz
- https://registry.npmjs.org/caniuse-lite/-/caniuse-lite-1.0.30001828.tgz
- https://registry.npmjs.org/client-only/-/client-only-0.0.1.tgz
- https://registry.npmjs.org/csstype/-/csstype-3.2.4.tgz
- https://registry.npmjs.org/detect-libc/-/detect-libc-2.1.2.tgz
- https://registry.npmjs.org/enhanced-resolve/-/enhanced-resolve-5.27.0.tgz
- https://registry.npmjs.org/graceful-fs/-/graceful-fs-4.2.12.tgz
- https://registry.npmjs.org/jiti/-/jiti-2.7.0.tgz
- https://registry.npmjs.org/lightningcss/-/lightningcss-1.33.0.tgz
- https://registry.npmjs.org/lightningcss-win32-x64-msvc/-/lightningcss-win32-x64-msvc-1.33.0.tgz
- https://registry.npmjs.org/magic-string/-/magic-string-1.4.5.tgz
- https://registry.npmjs.org/nanoid/-/nanoid-3.3.20.tgz
- https://registry.npmjs.org/next/-/next-16.4.6.tgz
- https://registry.npmjs.org/picocolors/-/picocolors-1.1.1.tgz
- https://registry.npmjs.org/postcss/-/postcss-8.5.23.tgz
- https://registry.npmjs.org/postcss/-/postcss-8.5.33.tgz
- https://registry.npmjs.org/react/-/react-19.3.1.tgz
- https://registry.npmjs.org/react-dom/-/react-dom-19.3.1.tgz
- https://registry.npmjs.org/scheduler/-/scheduler-0.28.0.tgz
- https://registry.npmjs.org/semver/-/semver-7.8.6.tgz
- https://registry.npmjs.org/sharp/-/sharp-0.35.5.tgz
- https://registry.npmjs.org/source-map-js/-/source-map-js-1.2.4.tgz
- https://registry.npmjs.org/styled-jsx/-/styled-jsx-5.1.6.tgz
- https://registry.npmjs.org/tailwindcss/-/tailwindcss-4.3.5.tgz
- https://registry.npmjs.org/tapable/-/tapable-2.3.4.tgz
- https://registry.npmjs.org/tslib/-/tslib-2.9.1.tgz
- https://registry.npmjs.org/typescript/-/typescript-7.0.2.tgz
- https://registry.npmjs.org/undici-types/-/undici-types-7.24.6.tgz

</details>

## 6. Expected RAM per step (process-tree sum, private bytes)

| Step | Peak RAM | Fits in the about 1.0 GB available now? |
|---|---|---|
| Toolchain bootstrap (download, hash, tar.exe extract) | 50-200 MB | Yes |
| `uv sync` | 100-450 MB | Yes |
| `pnpm install` | 150-600 MB | Yes |
| P0-1 PostgreSQL roles, RLS, dump and restore | 160-360 MB | Yes |
| P0-2 mock recorder loop | 140-300 MB | Yes |
| P0-3 RTSPS forward, auth hook, WHEP in Edge | 475-1,070 MB | Borderline; close Chrome first |
| P0-4 detector benchmark | 250-450 MB per backend; 350-650 MB if both are loaded in one process | Yes |
| P0-5 next build | 900-2,500 MB at defaults; 700-1,300 MB with workers capped at 2 | **No; close Chrome first, and run capped as well as default** |
| P0-6 throttled uplink | 160-420 MB | Yes |
| P0-7 Caddy local CA (G0-full) | 65-160 MB | Yes |
| P0-8 Profile M: everything together | **1,060-2,270 MB** | **No.** Free at least 2.5-3 GB first. Chrome alone uses 1.8 GB right now. Otherwise the documented staged fallback applies |

Memory is measured as private bytes or unique set size per process tree, and the heavy-job guard samples available memory every 2 s. Totals are then not understated by Windows trimming working sets or by shared PostgreSQL buffers being counted twice. Windows will page to `D:\pagefile.sys` when a step exceeds free RAM; the guard records this and marks the run PARTIAL if available memory stays below 200 MB for more than 10 s.

## 7. Not requested for Phase 0

| Item | Reason |
|---|---|
| Airport_moving_walkway.webm (CC0), people-detection.mp4 (CC BY 4.0) | Moved to WP 6.5b. Phase 0 uses synthetic video, so no model sees evaluation clips before they are labelled |
| 4 CC BY 4.0 evaluation clips, yolox_nano, yolox_s | Not used by any Phase 0 spike (G0-full request later) |
| age, promtool, HAProxy, hadolint, Inno Setup | Phase 8 tooling |
| Node 24.22.3, pnpm 11.29.0 | The installed Node 24.13 and pnpm 11.11 satisfy Next 16.4.6 |
| Playwright browsers | Never downloaded; the installed Edge is used |
| av (PyAV) 19.0.2, 28,150,949 bytes | Excluded on owner instruction: not essential for Phase 0, and its bundled FFmpeg is effectively GPL. P0-8 uses the LGPL FFmpeg pipe instead |

## 8. Owner decisions requested with this approval

| # | Decision | Recommendation |
|---|---|---|
| 1 | Approve the downloads in sections 3-5 | Approve |
| 2 | Accept uv 0.13.10 and CPython 3.13.18+20261124 although they are only 2 days old (pinned by exact hash from the official publisher) | Accept. The alternative is to wait until 2026-12-01 for a 7-day cooldown |
| 3 | The optional `av` (PyAV) wheel | **Excluded** (owner instruction, 2026-11-26). It is not essential: P0-8 decodes RTSP through the LGPL FFmpeg (T5) into numpy at 3 fps. PyAV is reconsidered in Phase 6 with its own approval |
| 4 | Keep the 7 verified archives (0.23 GB) in `.tools\cache` for re-verification | Keep |
| 5 | Close Chrome (or free at least 2.5-3 GB of RAM) before P0-3, P0-5 and P0-8 | Required for meaningful P0-5 and P0-8 results |

## 9. Verification record

- **Resolution:** this manifest's dependency trees were derived from PyPI and npm metadata with exact marker and semver evaluation.
- **Independent review:** five reviewers checked the tools, the Python wheels, the npm packages, the disk and RAM estimates, and the admin, services and ports claims, using read-only metadata and documentation requests.
- **Agreement:** all URLs, sizes, hashes and both dependency trees matched exactly.
- **Corrections applied:**
  - FFmpeg licence is LGPL-3.0-or-later.
  - The `av` wheel is GPL in effect and is now excluded; numpy's bundled runtime is noted.
  - The CPython mirror is pinned to GitHub.
  - Mirrors and the pre-release flag are noted for YOLOX.
  - MediaMTX and Caddy defaults that bind all interfaces are overridden, and Caddy's port-80 redirect and QUIC are turned off.
  - `next start` binds loopback, and telemetry is off.
  - uv, pnpm and Caddy data are kept under `D:\AI Vision`.
  - The npm install time is fixed by release age.
  - RAM ranges are corrected upwards, with the Profile M total now 1.06-2.27 GB.
  - D: free space re-measured: 147.38 GiB free at 16:57 IST after an earlier dip to 13.7 GiB. The bootstrap re-checks it and needs at least 10 GiB free. The pagefile is noted.
- **Pre-flight results:** VC++ runtime present; Smart App Control off; no reserved-port conflicts.

## 10. Provenance of the PostgreSQL and FFmpeg builds (checked 2026-11-26)

All facts below come from the GitHub REST API, the build scripts in each repository, the official project download pages and the Sigstore attestation API. No release asset was fetched.

### PostgreSQL 18.7.0: theseus-rs/postgresql-binaries

| Aspect | Evidence |
|---|---|
| Publisher | GitHub organisation `theseus-rs` ("Theseus", created 2023-12-09; not a verified organisation; no public members). Repository `theseus-rs/postgresql-binaries` (id 746919647, created 2024-01-22, 83 stars, active, not a fork). A community project, not the PostgreSQL Global Development Group, so it is used for development only (production database choice: P11a) |
| Source | `scripts/fetch-source.sh` clones the official repository `https://git.postgresql.org/git/postgresql.git` over verified TLS. It checks that the checked-out commit equals the release tag's commit, and records a SHA-256 of the source archive and of any patch in `source-input.json` |
| Build | Public GitHub Actions workflow (`release.yml` calling `build.yml`) on a Windows runner. It compiles with MSVC and meson (`scripts/build-windows.sh`), with dependencies from vcpkg. The release author is `github-actions[bot]` |
| Signed provenance | **Two Sigstore-signed attestations exist for this exact file digest.** One is an SPDX SBOM attestation whose subject is `postgresql-18.7.0-x86_64-pc-windows-msvc.zip`, sha256 `64948bd8…01f7`. The other is a SLSA v1 build-provenance attestation: workflow `.github/workflows/release.yml` at `refs/tags/18.7.0`, builder `build.yml@refs/tags/18.7.0`, source commit `37a2683dfc8293d6a82df271a2edc8a0e78c57cf`, run 43269105625. Both carry a Sigstore certificate and a transparency-log entry. The repository's own `verify-public.yml` runs `gh attestation verify` on its releases |
| Licence files | Repository `LICENSE`: PostgreSQL License. `build-windows.sh` copies upstream `COPYRIGHT` (the PostgreSQL licence) and `source-input.json` into the packaged folder. The release also publishes `.zip.spdx.json` (SBOM listing bundled third-party licences) and `.zip.manifest.json` (file manifest). After extraction I confirm that `COPYRIGHT` is present and record it in the evidence |
| SHA-256 sources | (1) The GitHub release-asset digest, computed by GitHub at upload. (2) The publisher's `postgresql-18.7.0-x86_64-pc-windows-msvc.zip.sha256` asset. (3) The Sigstore attestations, which name the same digest. All three agree on `64948bd862b2f9c253067d3476e971b8b31291376fb004c5c7d5d016509401f7` |
| Why chosen | The alternatives from postgresql.org are EDB's: the interactive installer (needs admin, installs a Windows service, pgAdmin and StackBuilder) or EDB's binaries zip, which is about 371.5 MB with no published checksum. Building from source needs the multi-GB Visual Studio build tools, and Docker/WSL is unavailable without admin. theseus-rs gives an exact 18.7.0 build in 49.8 MB, built in public CI from the official source with commit checks, a published checksum, an SBOM and signed SLSA provenance, and it runs without admin. After download and before extraction, the signed provenance is also checked with `gh attestation verify <zip> --repo theseus-rs/postgresql-binaries`, using the GitHub CLI already on this PC to read public data only |

### FFmpeg n9.0.2-39-g7adfbe40dc LGPL shared: FFmpeg-Builds/FFmpeg-Builds (formerly BtbN/FFmpeg-Builds)

| Aspect | Evidence |
|---|---|
| Publisher | Repository id 292087234, created 2020-09-01 under the GitHub user `BtbN` (12,046 stars), and transferred to the new organisation `FFmpeg-Builds` (created 2026-11-07; not verified; no public members). `github.com/BtbN/FFmpeg-Builds` redirects to it. Every recent commit, including those after the transfer (2026-11-07 to 2026-11-25), is authored by `BtbN`, so the same maintainer continues. ffmpeg.org's official download page lists "Windows builds by BtbN" and links to `github.com/BtbN/FFmpeg-Builds/releases`. FFmpeg's MAINTAINERS file names Timo Rothenpieler (widely known as BtbN) as a maintainer and security-report contact |
| Pinned asset | Published 2026-10-31 by `github-actions[bot]`, **before** the transfer, while the repository was still under BtbN; the release notes still link to BtbN URLs. GitHub's asset digest is fixed at upload and is unaffected by the transfer. Month-end builds are kept for two years |
| Source | `build.sh` clones the official mirror `https://github.com/FFmpeg/FFmpeg.git`. `addins/9.0.sh` selects branch `release/9.0`. The version `n9.0.2-39-g7adfbe40dc` is commit `7adfbe40dcde598f93a6963d2f7b22cd75202ccc` (2026-10-30) in FFmpeg/FFmpeg, 39 commits ahead of tag `n9.0.2` and 0 behind, so it sits on the release branch |
| Build | Public GitHub Actions workflow `build.yml` (daily schedule), all build scripts public. `checksums.sha256` is produced with `sha256sum` in the same release job |
| Licence files | Repository `LICENSE`: MIT (build scripts). `variants/defaults-lgpl.sh` sets `--enable-version3` and `LICENSE_FILE="COPYING.LGPLv3"`, and `build.sh` copies that file into the package as `LICENSE.txt`, so the binaries are LGPL-3.0-or-later. The `lgpl` variants omit GPL-only libraries such as libx264 and libx265 (README). After extraction I confirm that `LICENSE.txt` is the LGPLv3 text and that `ffmpeg -version` shows no `--enable-gpl` |
| SHA-256 sources | (1) The GitHub release-asset digest. (2) The publisher's `checksums.sha256`. Both agree on `e907b01fa4783913151237e37df2a10fa97d99a1598a021bf59d4ae62ffed4c0`, and the same value was recorded in the earlier research. **No Sigstore attestation exists** (the API returns 404), so these sources protect against corruption and mirror tampering but not against a compromised publisher |
| Why chosen | ffmpeg.org publishes source only and lists two Windows builders. gyan.dev builds are GPLv3 (they include x264/x265), which conflicts with the project's LGPL-only rule for code that may reach the edge, and are not served as immutable GitHub release assets. BtbN's builds are the officially linked option with an LGPL shared variant, public reproducible scripts, a two-year retained month-end URL and published checksums. Building FFmpeg ourselves needs a cross-compilation toolchain that is not justified for Phase 0 |
| Residual risk and mitigation | The new organisation has no public members and the builds are not signed. In Phase 0, FFmpeg is used only locally (synthetic test video, fallback pump, frame decoding) and is never redistributed. Edge packaging in Phase 8 re-evaluates the source, for example by building our own LGPL FFmpeg from the same public scripts. Risk recorded for the register |

## 11. Install gates: re-verification immediately before installation, and nothing outside the manifest

Each install step starts with a fresh check and fails closed. The gates run in this order and stop at the first failure, with a report to the owner:

1. **Pre-flight (read-only).** D: free space at least 10 GiB; available RAM recorded; no planned port in use or reserved; VC++ runtime present; system baseline snapshot taken.
2. **Live lock re-verification.** All 88 pins in `scripts/toolchain.lock.json`, `scripts/locks/phase0-python.lock.txt` and `scripts/locks/phase0-npm-expected.json` are re-checked against live publisher metadata: GitHub asset size and digest, PyPI file SHA-256 (not yanked, uploaded before the cutoff), and npm integrity with no install scripts. The lock files must also be unchanged since this approval (git diff against the approved commit). Any difference stops everything.
3. **Tools.** Only the 7 URLs in `toolchain.lock.json` are fetched, and only from github.com / release-assets.githubusercontent.com. Each file is checked for size and SHA-256 against all of its listed sources before `tar.exe` extracts it into its own empty folder under `.tools`. PostgreSQL's attestation is checked with `gh attestation verify` (public data). CPython is installed by uv from the verified GitHub archive, and uv checks the same built-in SHA-256.
4. **Python.** `uv pip sync --require-hashes --only-binary :all: --index-url https://pypi.org/simple` runs with `UV_NO_CONFIG=1`, so no user or system config can add an index. This refuses any package or file not listed with its SHA-256, and builds nothing from source. Afterwards, `uv pip freeze` must list exactly the 31 approved name==version pairs. Any extra or missing package deletes the virtual environment and stops.
5. **npm** (not before 2026-11-26 14:38 UTC):
   1. Run `pnpm install --lockfile-only` with `--registry https://registry.npmjs.org/`. `npm_config_userconfig` points to an empty project file, so the user's `.npmrc` cannot redirect the registry. This step reads metadata only.
   2. Compare the generated `pnpm-lock.yaml` with `phase0-npm-expected.json`: exactly 50 name@version pairs with the same SHA-512 integrity.
   3. Run `pnpm install --frozen-lockfile --ignore-scripts`.
   4. Check that the installed `node_modules/.pnpm` contents equal the same 50 entries. Anything else deletes `node_modules` and stops.
6. **Post-install audit.** The system snapshot must match the baseline: services, scheduled tasks, Run keys, the Startup folder, user and machine environment variables, firewall rules (still 0 for `D:\AI Vision`) and HKCU Python registry keys. No new tool folders may appear in the user profile. Results are written to `docs/evidence/` and reported.

**Never used in Phase 0:**
- `pip install`, `uv tool install`, `uvx`, `npx` or `pnpm dlx`;
- global installs (`-g`);
- `playwright install`, `caddy trust` or `pg_ctl register`;
- `winget`, `choco` or any installer `.exe`/`.msi`;
- any package registry other than PyPI and npmjs;
- any URL not in the lock files.

If a spike turns out to need anything not in this manifest, for example the TypeScript 6.0.3 fallback, I stop and ask for a separate approval with the same level of detail.
