# Archived critique

> Superseded where docs/DECISIONS_LOG.md differs.

# Adversarial review: saas-core (A), video-ai (B), delivery (C)

**Checked read-only today**
- MediaMTX v1.21.4 sources and openapi.
- The theseus PG 18.7 manifest: `pg_dump.exe`, `pg_restore.exe` and pgcrypto are present.
- This machine:
  - 807 MB free RAM, 11.8 GB commit free.
  - Dynamic TCP ports 49152-65535.
  - `*.localhost` resolves to `::1` first, then `127.0.0.1`, in both Python and Node.
  - Windows Developer Mode is on.

Nothing was executed.

## 1. Blockers

| ID | Where | Problem | Resolution |
|---|---|---|---|
| B1 | B 1.6, 4.3 step 4 | The MediaMTX hook never sends `rtsps`. `auth/request.go` defines only rtsp, rtmp, hls, webrtc, srt and moq. `servers/rtsp/session.go` sends `ProtocolRTSP` for TLS and plain alike. "publish requires rtsps" and `prot:["rtsps"]` would deny every publish. | Ticket `prot`: publish `["rtsp"]`, ai `["rtsp"]`, view `["webrtc","hls"]`. TLS for publish is enforced three ways: (1) the plain `rtspAddress` binds loopback or private only, asserted at agent start; (2) the agent kicks any publisher whose path `source.type != "rtspsSession"` within one 5 s poll; (3) in prod the hook denies publish from `AIV_AGENT_PRIVATE_READER_CIDRS`. Test: `test_plain_rtsp_publish_kicked`. |
| B2 | A 8, B 2.2/4.2/6.1, C 1 | Three layouts. A and B give four packages the top-level import name `app`, which collides in one uv workspace venv. | Adopt C's tree and unique import names. A's module split and B's file split go inside them. Add `test_unique_import_names`. |
| B3 | A 3.2/3.3/5, B 1.3-1.8 | Two complete but incompatible wire protocols (paths, types, commands, tickets, internal API, desired/reported shapes). | Section 6 is binding. Write `contracts/` from it before any edge, media or AI code. No other module may define a wire model. |
| B4 | C 2.1, 5.1 | `aiv up` and the heavy lock refuse below 700 MB free, and the machine has 807 MB with the browser open. Profiles B, C and D would never start. A 20-minute lock wait exceeds the 10-minute tool-call limit. | Guard warns below 700 MB. It refuses only below 200 MB available or above 90 % commit. Lock wait is capped at 480 s, then exit code 75. Every suite is split to under 8 min or run in background with a log file. Ask the owner to close Chrome before Gate 4 and Profiles C/D. |

## 2. High

| ID | Where | Problem | Resolution |
|---|---|---|---|
| H1 | A 5.1 row 13 | "source streaming, media absent" maps to `degraded`, which dashboards count as online. This is false online (AC20). | Row 13 becomes `offline(upload_failed)`, or `offline(stalled)` if the path is ready without bytes. Only `live` and `degraded` count as online, and both require fresh cloud bytes. |
| H2 | B 1.8 | One shared `AI_WORKER_SECRET` plus a small integer fence lets any worker inject events for any tenant's camera. A's 60 s lease token breaks B's spool replay after an outage. | Use per-worker service accounts. Lease token (ES256): `{tid,channel_id,site_id,fence,cfg_ver,lx}`, exp 24 h, reissued at each renewal with a new `lx` (lease expiry). Renew and runtime calls need `fence == current`. Event POST is accepted if `iat-30s <= triggered_at <= lx+5s`, deduplicated by `source_key` and by same-rule ±5 s. This replaces B F7. |
| H3 | B 1.3, A recorders PATCH | The private-IP guard covers only remote discover/probe. A desired-state host change sends stored credentials to a new LAN target. `allow_remote_recorder_mgmt` is cloud-controlled, so it does not protect against the cloud. | `target_policy` runs on every connection (desired, local, probe, MediaMTX source). Credentials are bound to `device_uid`, or to host:port if unidentified. A host change whose unauthenticated identify does not match gives `needs_reentry`. The remote-management switch and extra CIDRs live in the Setup UI only. Hosts must be IP literals; a typed hostname is resolved once, checked and stored as an IP. Residual Basic-downgrade risk between canary and MediaMTX is documented, with a firewall egress rule AWAITING VALIDATION. |
| H4 | A C3, C 3.6, B 8.6 | Not all access loss kicks open video. Membership disable, role or site change, camera disable/remove, tenant block and grant revoke rely on ticket expiry (12 min) or client-side destroy. | One service, `ViewerRevocation.revoke(selector)`, is called in the same transaction by logout, session revoke, membership change, camera disable/remove, device revoke, tenant block, and grant revoke/expiry. It ends the `viewer_sessions` rows and inserts `media.revocations`. Target ≤5 s. One test per trigger. |
| H5 | B 4.3 step 9 vs A 3.3 | Publish admission with stale agent state: B allows 24 h, A 15 min. | view/ai: deny if last sync >120 s. publish: deny if >900 s. Never synced: deny all. Existing sessions continue. |
| H6 | B F1/F9 vs C 4 | Native forward cannot drop audio, so `audio_policy=reject` fails every recorder with audio unless FFmpeg is present. B says FFmpeg is not needed; C requires it. | FFmpeg LGPL n9.0.2-39 stays in the approval list as the edge audio-strip and fallback pump. `pump=auto` chooses ffmpeg when the SDP has audio. Fixtures are made with PyAV/libx264/libx265 (dev only), because the LGPL build has no x264/x265 for the B-frame and H.265 negative fixtures. |
| H7 | A 1.4/4/1.5 | `registration_complete` (app_definer) writes companies, subscriptions, usage_counters, retention and notification rules. Those tables lack `definer_access` or do not exist until 0011/0012. `session_resolve` (0003) reads `membership_sites` (0005). | Create each authn function in the migration that creates the last table it touches. `registration_complete` writes tenant, user, credential, membership, company, subscription, usage_counters and chain_head only. Add INSERT-only `definer_access` to those tables. Retention and notification defaults are computed, not inserted. |
| H8 | A 1.4 vs 3.1 | `GET /audit-logs/verify` runs as app_api, but `audit.verify` is granted only to worker and platform. | Add `audit.verify_self(from_seq,to_seq)` (tenant from context), EXECUTE to app_api. |
| H9 | C Phase 6 vs 7 | Event ingest and the zone editor need ObjectStore, snapshots and manual frame tasks, which C schedules in Phase 7. | New WP6.0: objectstore (fs+s3), snapshots, retention tables, frame-task API. Phase 7 keeps clips, gallery, lifecycle and downloads. |
| H10 | A recorders/camera_channels vs B 1.1 | `UNIQUE(recorder,channel_no)` cannot represent ONVIF SourceTokens. `device_uid` and `channel_key` are missing. | `recorders.device_uid text NULL`, partial UNIQUE(tenant_id, site_id, device_uid) WHERE deleted_at IS NULL. `camera_channels.channel_key text NOT NULL`, UNIQUE(tenant_id, recorder_id, channel_key). `channel_no int NULL` is display only. |
| H11 | B 1.3, 1.4 vs A | The sealed credential appears in `RecorderDesired`, so it would persist in `edge_state.desired`. | Only in the `recorder.set_credentials` command payload, scrubbed on ack or expiry. Desired carries `credential_version` only. |
| H12 | C 5.2, 6 | The internal API has no port, compose service or exposure rule. In C it could sit behind `/api`. | Separate ASGI app `apps/internal.py`, `AIV_INTERNAL_PORT=8001`, loopback/private bind, role app_worker, never in Caddy. Test: `test_internal_not_routed`. |
| H13 | A live_view_main, B desired, C 3.7 | "Main stream in single view" is unimplementable: only one profile is forwarded per camera. | v1: exactly one forwarded profile per camera (`live_profile`, default sub), changed by camera.manage. Cut `live.view_main` and the viewer `profile` parameter. |
| H14 | A 7 vs B 6.8 | A's clip runs after event *end* + post-roll (up to 5 min long). B's runs from the trigger. | Window `[max(started_at-pre, triggered_at-30s), triggered_at+post]`, capped at 60 s. Claimable at `triggered_at+post+4s`. The `video_clips` row is the queue (no jobs row). |
| H15 | C 2.1 HAProxy, B 4.1 | Behind SNI passthrough every edge shares HAProxy's IP, so B's 30/min failure bucket locks out all publishers. | v1.21.4 has `rtspTrustedProxies` (PROXY protocol, also used for auth IP). Add it to the template; HAProxy uses `send-proxy`. Empty-credential calls never count as failures. Trusted-proxy IPs are never bucketed. |
| H16 | B 2.9 vs A | A has no edge-side recorder/channel registration. B has it but leaves tenant rules open. | Keep B's `/edge/v1/recorders*`. Server derives tenant and site from the device, ignores foreign ids, enforces entitlements, audits actor=device, and creates channels with `forwarding_enabled=false`. Forwarding needs dashboard `camera.manage`. |

## 3. Medium

| ID | Where | Problem | Resolution |
|---|---|---|---|
| M1 | A 2 | "No request model has tenant_id" contradicts `POST /auth/switch-tenant {tenant_id}`. | Body is `{membership_id}`. |
| M2 | A 1.3 | TP column lists are undefined. | app_platform may read: sites(id,tenant_id,name,status); edge_devices(id,tenant_id,site_id,status,agent_version,os); edge_sessions; recorders(id,tenant_id,manufacturer,model,firmware,reported_state,compat_id); subscriptions; usage_metrics. Never host, templates, credentials, channels, events, evidence or users. Rename C's test to match. |
| M3 | A `media.revoke` | Free-text subject under tenant context. | The function verifies that the device, stream, viewer, session or membership row belongs to `app.tenant_id()`, else 42501. |
| M4 | all | The viewer ticket is reusable by anyone for its TTL. | Agent allows at most 2 concurrent sessions per `vs` (renewal overlap), same client IP, else 403. Ticket in memory only. Nonce CSP `connect-src` is limited to self plus the media origin. |
| M5 | C 3.5 | Login `next` is an open-redirect risk. | Accept only `^/(?![/\\])`. |
| M6 | A rules | `recipients jsonb` allows mail to arbitrary addresses. | v1 recipients are membership ids only. |
| M7 | B 4.1 | `webrtcAllowOrigins` is enforced on POST. `handlerOrigin` returns 403 to cross-site POSTs not listed. | Template lists exact app **and** admin origins including port, for WebRTC and HLS. |
| M8 | B 4.1 prod proxy | The suffix matcher uses `.m4s`, which the server does not serve, and misses `.ts` and `.mp`. | `/t/*` with `.m3u8 .mp4 .mp .ts` to HLS, `/whep` and `/whep/*` to WebRTC, else 404. Delete the query string in access logs. Use the same routing in dev. |
| M9 | B 4.1 dev | ICE bound to 127.0.0.1 in Chromium is unproven. | Spike P0-3 proves it. Fallback `:8189` plus LAN host (firewall prompt needs the owner). |
| M10 | T5 record | All streams are buffered 1 h with no purge on removal. | Agent calls `DELETE /v3/recordings/segments/delete` for removed, revoked or blocked streams. Document as a transient buffer, not a customer feature. |
| M11 | A 1.3 vs B 6.6 | `enabled`, `status` and `ai_enabled` overlap. Roll values are global vs per config. | `camera_channels.ai_enabled` is the master switch, plus `ai_configurations.status(draft/active/paused/invalid)`; drop `enabled`. `rule_id = ai_configuration_id`. Extra fields live in `params{hysteresis,exit_grace_s,merge_gap_s,max_episode_s,min_box_h,pre_roll_s,post_roll_s}`. |
| M12 | A snapshots vs B | No overlay or thumb, no lease columns. Three snapshot mechanisms (A frame-tasks, B tasks, B edge snapshot). | `snapshots` gains `variant(clean/overlay)`, `group_id`, `thumb_key`, `lease_owner`, `lease_until`, `attempts`. AI engine uploads clean, overlay and a 320 px thumb. Manual = snapshots row `requested`, claimed through `/internal/v1/ai/frames/claim`. Cut the edge snapshot command. No worker within 30 s gives `failed(no_frame_source)`. |
| M13 | A events id vs B uuid5 | Two id schemes. | `events.id` = uuidv7 server-side. `source_key` = B's uuid5 string. |
| M14 | B `log_batch` vs A | Streaming logs have no table. | Cut `log_batch`/`log_hint`. On-demand redacted bundles only. |
| M15 | A, C UI | Stub risks: `subscription/change-request`, tenant `close`, `/releases`, unspecified `settings`, `recording_seconds=0`, edge update button. | Cut change-request, close and `/releases`. Settings are an allowlist of consumed keys only: `signup.enabled`, `banner.text`, `edge.min_version`, `viewer.ttl_s`. Omit the recording meter. The edge version tab shows "Remote update not enabled" with no button. |
| M16 | B 1.3 | `rotate_key`, `update_apply`, `media_restart`, `bandwidth_test`, `edge.wipe` lack endpoints or overlap. | Cut. Re-pair replaces rotation; bandwidth is part of diagnostics; revocation wipes. `edge.restart` succeeds only when hello arrives with a new `boot_id`. |
| M17 | A sealing | Version and credential id are needed before sealing. | `GET /edges/{edge_id}/sealing-key?recorder_id=` returns `{kid,jwk,fingerprint,tenant_id,site_id,device_id,next_version}`. PUT with a stale version gives 409. Pairing `confirmed` returns tenant_id and site_id. |
| M18 | A pooling | Principal (SystemSession) plus TenantSession can deadlock a small pool. | `session_resolve` runs in its own closed `async with` before TenantSession opens. Test with pool_size=1. |
| M19 | A, B | B's offline 45 s and 50 s test vs A's 75 s. B's edge freshness of 45 s vs a 60 s full report. | Timings in section 6. Heartbeat carries stream and recorder state, so freshness uses heartbeat. |
| M20 | A/B agent API | A has 4 endpoints; B has delta sync with a change log. | One versioned **full snapshot** long poll. `media.media_nodes.sync_version` is bumped by a definer in the same transaction. No delta log, no kicks list (the agent diffs and reconciles). |
| M21 | C roles vs A | Viewer evidence.read differs. | Viewer: site.read, camera.read, live.view, event.read, notification.read only. Otherwise A's matrix. No `overview.read`; use site.read. |
| M22 | C Gate 1 | `downgrade base` with definer-owned functions costs more than it proves. | Gate = upgrade from empty, `alembic check`, and the catalog meta-test. Definer functions only through helper `create_definer_function()` (grant CREATE, create, ACL, ALTER OWNER, revoke CREATE); replacement is drop and recreate. |
| M23 | C CF1-CF6 | Freezing all contracts and DDL in Phase 1 invites churn. | Freeze ids, errors, enums, permissions, envelope and ticket now. DDL and OpenAPI freeze per phase. |
| M24 | A/C PG port | 55432 is inside this machine's dynamic port range. | `AIV_PG_PORT=15432`. DSNs use 127.0.0.1, never `localhost`. |
| M25 | C Caddy | `*.localhost` gives `::1` first, so a v4-only bind causes slow fallback. Wildcard binds and HTTP/3 trigger firewall prompts. | `bind 127.0.0.1 [::1]`, `protocols h1 h2`. Dev edge uses `https://api.localhost:8443` with `AIV_EDGE_CA_FILE`. Ingest host is literal 127.0.0.1. |
| M26 | C Next standalone | pnpm plus standalone needs symlinks. Developer Mode is on, so it probably works. | Spike P0-5. Fallback: `AIV_NEXT_STANDALONE=1` only in Docker/CI, local `next build` and `next start`. |
| M27 | A C1 vs C F6 | Insecure cookie path vs none. | HTTPS only in dev. No `aiv_sid` code path. |
| M28 | A audit, revoked-tenant UX | Failed logins go only to the platform chain. | Accept; document. Tenant chain records successful login and tenant selection. |
| M29 | B 5 vs A | Support view TTL of 60 s forces constant WHEP renegotiation. | Same TTL as view; `expireAt = min(ticket, grant.expires_at)`; revoke kicks. |

## 4. Low

| Item | Resolution |
|---|---|
| PyAV 19.0.2 (B) vs 18.1.1 (C) | 18.1.1 (prft verified there); contract test; revisit later. |
| numpy 2.4.6 (C; that was the cp311 pin) | 2.5.5 (`<2.6`, Python 3.13). |
| pnpm 11.29 auto-download; Node 24.22 | Pin installed pnpm 11.11.0 and Node 24.13; upgrade is an owner option. |
| `"respx-equivalent or …"` in deps | Use httpx2 `MockTransport`. Run pyright as a pnpm dev dependency. |
| SeaweedFS in dev compose | Loopback only: `-master.telemetry=false -webdav=false -admin.ui=false -s3.autoCreateBucket=false`. |
| MediaMTX `/list` times containing `+` | Send UTC `Z` only. |
| Mock ports: B 10080 vs C 18080 | C's ports. B's RTSP facade on 127.0.0.77:10554, inner MediaMTX on 10555. |
| PowerShell and `[id]` directories | `-LiteralPath` everywhere. |
| SETUP_PORT 0 vs 18180 | 18180 dev; 0 means auto in service mode. |
| SSE cursor (A) vs `seq` (C) | A's. Unknown `Last-Event-ID` sends `resync`. |
| Spike ids collide (C S1-6, B S0-16) | C becomes P0-1..P0-6, B becomes F0..F16. |
| Edge autostart not testable without admin | Optional per-user logon task for AC3, only after owner consent. Service remains AWAITING VALIDATION. |
| S3 presigned GET not session-bound | 5 min TTL, documented. Filesystem tokens stay session-bound. Evidence responses: `nosniff`, `CSP: sandbox`. |
| FFmpeg ticket and loopback password in argv | Accept: 120 s single-path ticket, same-user visibility only. Verified TLS AWAITING VALIDATION. |

## 5. Over-engineering to cut

| Cut | Keep instead |
|---|---|
| `app.health_samples` partitions and the ensure/drop owner functions | status_transitions, stream_runtime, usage_metrics |
| billing_customers, billing_events, usage_events | subscriptions, usage_counters, usage_metrics |
| audit.anchors, Object Lock anchoring | chain plus verifier job |
| legal_hold, evidence hold endpoints, `evidence.hold` | retention and delete |
| Zone kind `exclude`, profile `third`, private camera groups, user_preferences | include, main/sub, shared groups, localStorage |
| report_runs; 6 reports | Streamed CSV: events and camera uptime |
| Update A/B runtime, rollback promotion | Ed25519 manifest verify and staging unit tests; rest "designed" |
| F15 60-min soak, 100-tenant Locust, Grafana dashboards | 15-min soak, 4 streams; 10-tenant functional plus 1000-tenant EXPLAIN; `/metrics`, prometheus.yml, alerts |
| HLS batch session API, VRAM/GPU configs beyond a flag | per-tile sessions |

Never cut: the list in C section 9.

## 6. CANONICAL DECISIONS

| Topic | Decision |
|---|---|
| Layout and imports | C: `contracts, backend, edge-connector, ai-engine, media/agent, simulators`; `aivision_{contracts,backend,edge,ai,media_agent,sim}` |
| Backend apps | `apps/{api,platform,internal,worker,dev}.py`; gateway inside api; `dev` = api + internal + worker in one process with separate engines |
| Migrations | `backend/migrations`: 0001 schemas/helpers, 0002 catalog, 0003 platform+identity, 0004 audit+jobs+ops, 0005 companies+sites, 0006 billing+registration, 0007 edge, 0008 recorders+cameras+streams, 0009 media, 0010 snapshots+clips+retention, 0011 ai, 0012 events, 0013 notifications, 0014 support. Roles only in `infrastructure/db/bootstrap.sql` |
| Table names | A's schemas and plural names |
| Env prefix | `AIV_` everywhere: `AIV_EDGE_*`, `AIV_AGENT_*`, `AIV_AI_*`, `AIV_MTX_*`; agent secret `AIV_AGENT_LOCAL_SECRET` |
| Ports | C's table plus `AIV_INTERNAL_PORT` 8001 and PG 15432 |
| Cookies, CSRF | `__Host-aiv_sid`, `__Host-aiv_adm`; header `X-AIV-Request: 1` |
| Path prefixes | `/api/v1`, `/edge/v1`, `/internal/v1`, `/admin/v1` (admin host only). Public `api.` host exposes only `/edge/v1/*` |
| Session, permissions | `GET /api/v1/auth/session` (no `/me` for permissions); add `GET /api/v1/onboarding/state` |
| Realtime | `GET /api/v1/realtime/stream` (SSE) |
| Live | `POST /api/v1/cameras/{camera_id}/viewer-sessions`; `POST /api/v1/viewer-sessions/{id}/renew`; `DELETE` same |
| Ids | UUIDv7. `camera_id` in APIs and contracts equals `channel_id` in the DB |
| Media path | `t/{b32(tenant_id)}/s/{path_key}`; path_key = Crockford of 16 random bytes; B's regex. No `media_key` |
| Stream epoch | Only `stream_assignments.epoch` (drop `streams.epoch`, `streams.desired`) |
| Adapter keys | `onvif, hikvision, dahua, generic_rtsp` |
| Pairing endpoints | `/edge/v1/pairing/{start,prove,poll}`; fields `sign_jwk`, `enc_jwk` |
| Pairing PoP | SHA-256 over `"aivision-pair-v1"`, challenge, client_nonce, selector, jkt_sign, jkt_enc, joined by `\|` |
| Confirm | 6-digit code shown on the edge, typed in the dashboard: `POST /edge-pairings/{id}/confirm {match_code}`; 3 wrong = rejected |
| Device token | `POST /edge/v1/oauth/token`; aud = issuer; assertion 60 s; token 600 s; 401 carries server_time |
| WebSocket | `GET /edge/v1/ws`, `edge.v1.json`, 256 KiB, Bearer header |
| E→C types | hello, heartbeat, reported, command_ack, command_progress, command_result, ticket_request, edge_event, error |
| C→E types | welcome, heartbeat_ack, desired, command, ticket_grant, reconnect, revoked, error |
| Close codes | 4400 protocol, 4401 auth, 4403 revoked, 4408 hello timeout, 4409 superseded, 4413 too big, 4426 upgrade, 4429 slow, 1012 drain. Re-auth uses `reconnect` |
| Commands | discovery.start, recorder.probe, recorder.set_credentials, recorder.enumerate, recorder.retry_auth, recorder.forget, stream.test, stream.reconnect, edge.restart, edge.diagnostics, edge.collect_logs |
| CommandState | queued, sent, acked, running, succeeded, failed, expired, superseded, cancelled |
| Desired, reported | B's models without sealed data; add `restart_nonce` and `stop_reason` from A; reported per-stream `state` = B EdgeChannelState |
| Sealing | ECIES P-256, HKDF-SHA256 (salt epk‖recipient_pub, info `aiv-seal-v1`), AES-256-GCM, AAD `aiv-seal-v1\|tenant\|site\|device\|recorder\|version\|kid` |
| Edge uploads | `PUT /edge/v1/log-bundles/{command_id}` ≤5 MB gzip; `POST /edge/v1/bandwidth-sink` ≤25 MB, 1 per 10 min |
| Media ticket | ES256, header `typ: mt+jwt`, `aud="media"`, claims iss, jti, iat, nbf, exp, kind(publish/view/ai/support), act, path, tid, sid, node, aep, prot, plus did, vs, sess, gid, wid as applicable |
| Ticket TTL | publish 24 h (ffmpeg 120 s), lazily re-applied; view and support 12 min; ai 6 h. expireAt for all but publish |
| Denylist kinds | device, stream, viewer, session, tenant, worker, jti; table `media.revocations` |
| Agent API | `POST /internal/v1/media/nodes/register`; `GET …/nodes/{id}/sync?version&wait=20`; `POST …/nodes/{id}/status` (5 s, includes sessions); `POST …/clips/claim`, `…/clips/{id}/complete`, `…/clips/{id}/fail` |
| AI API | `/internal/v1/ai/{workers/register, leases/claim, leases/renew, leases/release, runtime, events, events/{id}, events/{id}/snapshots/{clean,overlay,thumb}, frames/claim, frames/{id}/complete, frames/{id}/fail}` |
| Service auth | `Authorization: Service <id>.<secret>`, one account per node or worker |
| Timings (s) | heartbeat 15; online ≤35; unstable ≤60; offline >60; clean-disconnect grace 20; edge state fresh 45; node fresh 20; bytes fresh 12; start grace 45. Tests: silent loss ≤65 s, process kill ≤30 s |
| Edge status | never_connected, online, unstable, reconnecting, offline, revoked |
| CameraStatus | removed, suspended, disabled, unsupported, policy_blocked, live, degraded, unknown, pending, edge_offline, connecting, auth_failed, network_unreachable, stream_unavailable, offline (+reason) |
| StreamTestStatus | Edge scope: connected = DESCRIBE ok; streaming = ≥1 IDR and ≥2 s RTP **at the edge**. UI labels it "recorder to edge". Cloud truth is CameraStatus |
| Severity | info, low, medium, high, critical (info for system events only) |
| Event status | open, acknowledged, resolved, false_positive; ongoing = `ended_at IS NULL` |
| Snapshot, clip status | snapshots: requested, uploading, ready, failed, deleted. clips: pending, extracting, ready, partial, failed, deleted |
| Module availability | available, planned, disabled |
| Compat tested_status | A's five values with the CHECK; only `supported` renders as supported |
| Error codes | RFC 9457; `entitlement_exceeded` 409 (no `limit_reached`, no 402) |
| Stale agent | view/ai 120 s, publish 900 s, unsynced deny all |
| AI table queue | `snapshots` and `video_clips` rows are their own queues; no `ai_tasks`, no clip job kind |
| HTTP client, decode | httpx2; PyAV 18.1.1 in cloud AI and simulators only |
| Single-VM ingest | HAProxy SNI passthrough plus PROXY protocol, `rtspTrustedProxies`; second IP is the documented alternative. AWAITING VALIDATION |
| Tests | C's tree and status vocabulary; A's catalog allowlist and API matrix; B's `Stack` fixture in `tests/support/stack.py` |
| Phase spikes | P0-1 PG, P0-2 mock NVR loop, P0-3 forward + hook + loopback WHEP, P0-4 detectors, P0-5 Next build, P0-6 throttle. F0-F16 is the Phase 4 entry gate |

## 7. Recommended first 15 steps

1. `git init -b main`; commit ignore/attributes/README; branch `build/poc-phases-0-8`; write this table to `docs/delivery/DECISIONS_LOG.md` and ADR stubs.
2. `scripts/aiv.ps1`, `lib/Heavy.ps1` (guard per B4), `toolchain.lock.json`; `aiv doctor`.
3. Gate G0: show the owner every file, source and size, including Python 3.13 (uv), wheels, pnpm store, model and clips. Wait for a yes, then bootstrap with sha256 and `gh attestation verify`.
4. uv and pnpm workspaces, lockfiles, ruff/pyright/biome, repo tests (unique imports, edge closure, banned Next features, quoted paths, secret scan).
5. P0-1: initdb, `bootstrap.sql`, definer deploy helper, pg_dump/restore as app_backup, `uuidv7()`.
6. P0-2, P0-3, P0-6: mock NVR loop, RTSPS forward with fingerprint, stub hook (record real `protocol` and `id` values, confirm B1), WHEP in msedge on loopback. ADR-0004 and ADR-0005.
7. P0-4 detector benchmark and P0-5 Next build RAM, run alone. ADR-0007.
8. `contracts/`: ids, enums, errors, permissions, timings, envelope, commands, tickets, sealing, lease token, JSON Schema snapshot, shared vectors (pytest and vitest).
9. Migrations 0001-0004 plus TestCatalogAllowlist, TestRoles, TestFunctions, TestRlsBehaviour, TestPoolReuse, TestOwnerBackfill.
10. Backend core: settings, sessions, problem errors, redaction, jobs/outbox, rate limit, audit append and `verify_self`, four ASGI apps, `test_internal_not_routed`.
11. Frontend shells, tokens, UI kit, api-client codegen, Caddy HTTPS dev (both loopback families), dev CA, Profile A.
12. Migrations 0005-0006; registration, login, sessions, CSRF, RBAC, SiteScope, sites, users, invitations, entitlements; API matrix harness from the first router.
13. Platform app with TOTP, tenants and suspend, column-limited reads, platform audit; web and admin screens; Gate 2.
14. Simulators (facade, ISAPI, Dahua, ONVIF, WSD, fault proxy, fixtures) by a different author than the adapters; in parallel pairing, device token, WS gateway, shadow, commands and revocation (0007-0008).
15. Edge core, secret store, target policy, canary, auth circuit, adapters, Setup UI; Gate 3 `test_pair_discover_enumerate`; then F0-F16 before any Phase 4 media code.

### Critical Files for Implementation
- D:\AI Vision\contracts\src\aivision_contracts\ (ids, enums, edge, media, ai)
- D:\AI Vision\infrastructure\db\bootstrap.sql
- D:\AI Vision\backend\tests\isolation\expected_catalog.py
- D:\AI Vision\media\agent\src\aivision_media_agent\hook.py
- D:\AI Vision\docs\delivery\DECISIONS_LOG.md
