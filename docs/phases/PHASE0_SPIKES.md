# Phase 0 spikes: specification and run rules

> **Status: DONE 2026-11-27** (results in docs/phases/phase-0.md; P0-3a and P0-6 FALLBACK-ADR: one failed proof each, covered by the owner-accepted fallbacks in ADR 0004 and 0005). Rule deviation: P0-3a caused two Windows firewall rules (see the No system changes rule below and docs/external-needs.md). These are the executable specifications for WP 0.3 and WP 0.4. Spike code is throwaway and lives in `.local\spikes\<id>\` (git-ignored). The main script of each spike is also copied to `docs\evidence\spikes\<id>\` so the evidence can be reproduced.

## 1. Rules for every spike (owner approval, commit 7ef947b)

- **Use only installed, approved software.** That means:
  - the 7 tools in `.tools`;
  - the 31 wheels in `.local\.venv`;
  - after the npm step, the 50 npm packages in `.local\spikes\web`;
  - existing system tools: Windows PowerShell 5.1, `tar.exe`, `curl.exe`, Git and the OpenSSL bundled with Git, Node 24.13 / pnpm 11.11, and Microsoft Edge 158.
- **No other software, ever.** No `pip install`, `uv add`, `uvx`, `npx`, `pnpm add` or `dlx`, global installs or browser downloads. If something is missing, stop and report it; do not work around it.
- **Environment.** Dot-source the project environment first: `. scripts\AivEnv.ps1; Initialize-AivEnvironment`. It keeps TEMP, caches and tool data inside `D:\AI Vision`.
- **Heavy work.** Every heavy run (database, media, AI, browser, build) goes through `scripts\aiv.ps1 heavy -Label <id>-<step> -- <exe> <args>`, one at a time. A guard refusal (exit 76 or 77) or a lock timeout (75) stops the spike, and the spike reports it.
- **Loopback only.**
  - Every listener binds to `127.0.0.1` (the mock recorder uses `127.0.0.77`).
  - MediaMTX instances switch off every unused server (`hls`, `rtmp`, `srt`, `moq`, `playback`, `pprof`, plus `webrtc` where unused), use `rtspTransports: [tcp]`, and set `pathDefaults` `rtspTransport: tcp`.
  - RTSP clients use TCP (`ffmpeg -rtsp_transport tcp`).
  - Caddy uses `auto_https disable_redirects`, `default_bind 127.0.0.1 ::1`, protocols h1 h2, `skip_install_trust` and `persist_config off`.
  - Next.js runs with `-H 127.0.0.1`.
- **No system changes.** No trust-store changes, no services, no scheduled tasks, no registry or system or user environment changes, no firewall rules. Never run `caddy trust`, `playwright install` or `pg_ctl register`.
- **Ports.** Use only the ports in docs/phases/PHASE0_DOWNLOAD_MANIFEST.md section 2.
- **Clean-up.** Stop every process you start (PostgreSQL with `pg_ctl stop -m fast`). Leave no listener running.
- **No camera footage.** P0 uses synthetic video only (FFmpeg `testsrc2` encoded with `libopenh264`), and P0-4 uses synthetic frames only.
- **Honest status.** A spike passes, fails, or records a fallback ADR; numbers are reported as measured. Status is capped by `tests\acceptance\max_status.py`: any simulated component (mock recorder, synthetic video, loopback node) means PASS-SIMULATED at most.

## 2. Evidence format

`docs\evidence\spikes\<id>.json` (UTF-8):

```json
{"id": "P0-1", "question": "...", "status": "PASS-LOCAL | PASS-SIMULATED | FAIL | FALLBACK-ADR", "level": "L1",
 "commit": "<git short hash>", "started": "<utc>", "ended": "<utc>",
 "env": {"os": "Windows 11", "ram_total_mb": 7971, "tools": {"...": "versions"}},
 "simulated": ["components that are simulated"], "proofs": [{"name": "...", "pass": true, "detail": "..."}],
 "measurements": {}, "resource": {"runs": [".local/runs/<label>-<utc>.json"], "peak_tree_private_mb": 0, "min_available_mb": 0},
 "verdict": "...", "adr": "docs/adr/....md or null", "notes": "..."}
```

## 3. Spikes

| Id | Question | Method and pass criterion | Heavy | Browser |
|---|---|---|---|---|
| P0-1 | PostgreSQL 18.7 roles and RLS | Scratch cluster `.local\pg\p0-1`. Settings: initdb `--locale-provider=builtin --builtin-locale=C.UTF-8 -E UTF8`, `listen_addresses='127.0.0.1'`, port 15432, `shared_buffers=64MB`, `max_connections=20`, `min_wal_size=32MB`, `max_wal_size=128MB`, scram-sha-256 with random passwords kept in `.local`. Roles: app_owner, app_migrator, app_definer (NOLOGIN NOBYPASSRLS), app_api, app_worker, app_platform, app_backup, app_eraser. Prove: (1) RLS ENABLE+FORCE, so even the owner sees only tenant rows; (2) no tenant context (`app.tenant_id()` = `nullif(current_setting('app.tenant_id', true), '')::uuid`) returns 0 rows; (3) `set_config(..., true)` is transaction-local; (4) a SECURITY DEFINER function owned by app_definer with no matching policy reads 0 rows, and reads rows once a `definer_select` policy exists; (5) the naive two-approver CHECK `a <> b` accepts (NULL, NULL), and the corrected CHECK rejects it; (6) `uuidv7()` works and sorts by time; (7) `pg_dump -Fc` as app_backup and `pg_restore` give equal row counts | yes | no |
| P0-2 | Mock recorder loop | Make a 30 s synthetic H.264 640x360 10 fps clip (libopenh264, GOP 20, no B-frames). Mock MediaMTX on `127.0.0.77:10554` with RTSP Digest auth and slash paths (`Streaming/Channels/101`, `102`). Use `alwaysAvailableFile` if MediaMTX supports it, else FFmpeg `-stream_loop -1 -re` publishing over TCP. Prove: an authenticated TCP read decodes H.264 with no B-frames; a wrong password is rejected (401); the loop runs 120 s with no gap above 2 s; binding 127.0.0.77 works | yes | no |
| P0-3a | RTSPS forward and auth hook (no browser) | Cloud MediaMTX: RTSP 8554 private, RTSPS 8322 with a self-signed cert from Git's OpenSSL, API 9997, metrics 9998. Edge MediaMTX: 18554, 19997, 19998. Read the documented `mediamtx.yml` for the forward/push option and fingerprint settings. Prove: edge forwards the mock stream to the cloud over RTSPS with the correct fingerprint; a wrong fingerprint is refused; only TCP sockets are used for RTSP (netstat). The HTTP auth hook stub on 127.0.0.1:8020 records the real protocol and id values (expect `rtsp`, never `rtsps`), and the behaviour for a malformed hook response is recorded | yes | no |
| P0-6 | Throttled uplink | A Python asyncio TCP shaper on 127.0.0.1:18322 sits between edge and cloud RTSPS (rate limit, one-way delay, jitter). Throttle below the bitrate and count teardowns per minute for native MediaMTX forward vs FFmpeg pump (`-rtsp_transport tcp -an -c copy` to RTSPS). Add the rtt250 case: 125 ms one-way + 20 ms jitter, uplink 2x bitrate, 1 and 4 sub-streams, 10 min. Result feeds ADR 0005 (edge pump). L1 only; no capacity claim | yes | no |
| P0-4 | Detector benchmark | YOLOX-Tiny 416 on synthetic frames only. Check the file hash equals the pin; record input and output tensor names and shapes; p50/p95 latency (f32) at 1, 2 and 4 threads for OpenVINO and for ONNX Runtime, one backend per process; peak private memory. Feeds ADR 0007 (AI runtime) | yes | no |
| P0-3b | WHEP playback in Edge | Cloud MediaMTX WebRTC on 127.0.0.1:8889, ICE UDP 127.0.0.1:8189, `webrtcIPsFromInterfaces: false`, `webrtcAdditionalHosts: [127.0.0.1]`. Playwright (Python) launches the installed Edge (`channel="msedge"`, headless, temporary profile) on the MediaMTX WHEP reader page for the forwarded path. Prove: video plays (videoWidth > 0, currentTime advancing) and record first-frame time; only a loopback ICE candidate is used | yes | **closed** |
| P0-5 | Next build RAM | Minimal Next 16.4.6 app in `.local\spikes\web` (TS 7, Tailwind 4, Biome). Measure peak process-tree private memory of `next build` at defaults and with `experimental.cpus=2` + `TURBO_TASKS_AVAILABLE_PARALLELISM=2`. If Next's type-check step cannot use TypeScript 7, record that and the fallback need (TS 6.0.3 would need a separate approval) | yes | **closed** |
| P0-8 | M1 footprint (Profile M) | 10 min run of PostgreSQL, an API stand-in (FastAPI + SQLAlchemy/asyncpg), Caddy, cloud MediaMTX, edge MediaMTX, mock recorder (inner MediaMTX + FFmpeg source), hook stub, `next start`, an AI stand-in (FFmpeg pipe decode at 3 fps + OpenVINO YOLOX-Tiny), one Edge WHEP tile via Playwright, and pytest. Pass = frame-age p95 <= 1.0 s and >= 300 MB available. Otherwise write a fallback ADR: M1-SIM runs as 3 stages on one DB | yes | **closed** |
| P0-7 (G0-full) | Service worker under the dev CA | Caddy local CA (never trusted by the OS). Record whether a push-only service worker registers in Edge. Fact only | light | test window |
