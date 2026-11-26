# Archived design track: video-ai

> Superseded where docs/DECISIONS_LOG.md differs.

# VIDEO + EDGE + AI PIPELINE DESIGN

Root `R = D:\AI Vision`. All paths below are relative to R. Nothing was run. Items marked **AV** are AWAITING VALIDATION. I read the v1.21.4 sources and `openapi.yaml` (read-only HTTP) to confirm the API facts used here.

## 0. Contradictions and refinements to the settled decisions

| # | Finding | Decision |
|---|---|---|
| F1 | MediaMTX forward and RTSP sources have no track filter. `internal/forward/rtsp/dest.go` publishes every media, so "audio off" (T5) cannot be met by native forward. | `audio_policy=reject` by default. (a) The canary SDP detects audio. (b) If audio is present, use FfmpegPump (`-an`) if installed, otherwise status `stream_unavailable/audio_present` with "disable audio on the recorder sub-stream". (c) The cloud agent kicks any publisher whose `tracks2` holds a non-video codec, so it fails closed. Tenant opt-in `audio_policy=allow` exists in the schema, but the API rejects it in v1. |
| F2 | T7/PyAV 18.1.1 was chosen for Python 3.11. T1 moved to 3.13, so PyAV 19.0.2 (`cp312-abi3-win_amd64`, 28.15 MB, requires >=3.12; built on FFmpeg 9.1 per the research, where `tls_verify` defaults to 1) is usable. | Pin `av==19.0.2`. Contract test for `packet.get_sidedata("prft")`. Rollback 18.1.1. |
| F3 | T9 "MediaMTX digest mock" cannot emulate per-IP lockout, 403-on-wrong-password, Basic-only, 3xx, 453, stalls, or Dahua query URLs. | An asyncio RTSP facade terminates auth on 10554 and fronts a credential-less loopback MediaMTX on 10555. |
| F4 | Forward `typeSpecific` is null until RECORD succeeds, and then exposes `transport` and `remoteAddr`. `error` state persists for the full 5 s pause. | Connected = `typeSpecific != null and transport == "TCP"`. Healthy = `outboundBytes` delta. A 1 s poll during start and 2 s afterwards cannot miss a failure. A wrong password costs exactly 1 attempt if the path is deleted within the 5 s pause. |
| F5 | PATCHing forward to rotate tickets breaks the stream. The hook only runs at session start, so live sessions never need rotation. | Lazy rotation: the edge keeps the newest 24 h ticket in memory (refreshed at 12 h plus jitter) and applies it only when a forward is re-established anyway. Admission is revoked by denylist, epoch and kick, not by ticket expiry. |
| F6 | FfmpegPump output URL is in argv. Dev self-signed certificates cannot be verified by Schannel without touching a trust store. | FFmpeg tickets have 120 s admission TTL, one path, one device. Dev may use `-tls_verify 0` only when the ingest host is loopback and `EDGE_DEV_INSECURE_TLS=1`. Verified FFmpeg TLS is **AV**. |
| F7 | Strict fencing would drop real events spooled during a backend outage. | A stale-fence event is accepted if `triggered_at <= current.fence_started_at + 5 s` and no same-rule event lies within ±5 s. Otherwise 409. |
| F8 | `alwaysAvailable` is not allowed on regex paths (confirmed). | Only explicit mock paths use it. Fallback is a PyAV remux publisher (no ffmpeg.exe). |
| F9 | The dev machine has no ffmpeg and needs none, because fixtures are encoded with PyAV/libx264 (`bf=0`). | The BtbN LGPL zip (73 MB) is only needed for FfmpegPump spikes; ask the owner before download. |

---

## 1. packages/contracts

`packages/contracts/src/aivision_contracts/`: `ids.py, enums.py, versions.py, errors.py, pairing.py, sealing.py, edge/{envelope,messages,commands,desired,reported}.py, media/{tickets,hook,agent_api}.py, ai/{worker_api,events,rules,modules}.py, testing/vectors.json`. Pydantic only, no I/O, plus `cryptography`/`PyJWT` for pure sign, verify and seal helpers.

### 1.1 Identifiers
- Entities are UUIDv7.
- Media path = `t/{b32(tenant_id)}/s/{path_key}`, regex `^t/[0-9a-hjkmnp-tv-z]{26}/s/[0-9a-hjkmnp-tv-z]{26}$`. `b32` = lowercase Crockford of 16 bytes. `stream.path_key` = Crockford of `secrets.token_bytes(16)`, UNIQUE, never reused.
- Local edge path = `ch_{path_key[:12]}`.
- Camera stability: `recorder.device_uid` (serial, else ONVIF EndpointReference, else MAC, else `manual:{uuid}`). `channel_key` = `hik:{n}|dahua:{n}|onvif:{SourceToken}|tmpl:{n}`. UNIQUE `(tenant_id, recorder_id, channel_key)`.

### 1.2 Enums (text)

| Enum | Values |
|---|---|
| StreamTestStatus (brief) | connected, authentication_failed, stream_unavailable, unsupported_recorder, network_unreachable, streaming |
| EdgeChannelState | idle, waiting_recorder, canary, starting, live, stalled, backoff, auth_blocked, session_limited, unsupported, stopping |
| LiveState (cloud-derived) | disabled, edge_offline, connecting, streaming, stalled, upload_failed, auth_failed, network_unreachable, stream_unavailable, unsupported, session_limited, policy_blocked, unknown |
| DeviceStatus | pending_confirm, active, revoked |
| DeviceConnectivity | online, offline, never_connected |
| CommandState | queued, sent, acked, running, succeeded, failed, expired, superseded |
| VideoCodec | h264, h265, other |
| StreamProfile | main, sub |
| PumpKind | forward, ffmpeg |
| EventSeverity | low, medium, high, critical |
| EventState | open, closed |
| ModuleAvailability | implemented, planned, disabled |
| ClipStatus | pending, extracting, ready, partial, failed |
| TsSource | prft, rtcp, recv |

### 1.3 Edge WebSocket
`GET /edge/v1/ws`, subprotocol `edge.v1.json`, header `Authorization: Bearer <device access token>`.

Envelope: `{v:1, type:str, id:uuid7, ts:rfc3339, seq:int, epoch:int, corr:uuid|null, payload:{}}`.

- Max frame 256 KiB. The edge rate limit is 20 msg/s.
- Two-phase decode: parse the envelope, then `MODEL_BY_TYPE[type]`. An unknown type gets a non-fatal `error{unsupported_type}`.
- Receivers use `extra="ignore"`. Producers are tested with `extra="forbid"`.

| Dir | type | Payload |
|---|---|---|
| E→C | hello | agent_version, proto_min, proto_max, boot_id, os, hostname, capabilities[], last_command_seq, reported_version, applied_desired_version, clock_offset_ms |
| C→E | welcome | proto, epoch, server_time, session_id, heartbeat_s=15, desired_version, features{} |
| E→C | heartbeat | uptime_s, cpu_pct, rss_mb, disk_free_mb, ws_rtt_ms, mediamtx{running,pid,restarts,version}, streams[StreamStat], recorders[RecorderStat], net{ifaces[]} |
| C→E | heartbeat_ack | server_time |
| C→E | desired | DeviceDesiredV1. If >200 KiB: `{version, fetch:true}`, then GET /edge/v1/desired |
| E→C | reported | ReportedV1{version, applied_desired_version, channels[], recorders[], errors[]}. Sent on change (500 ms debounce) and in full every 60 s |
| C→E | command | CommandV1 |
| E→C | command_ack / command_progress / command_result | {command_id, state, code?, message?, result?} |
| E→C | ticket_request | items[{stream_id, purpose: forward or ffmpeg}] |
| C→E | ticket_grant | items[{stream_id, ticket, exp, epoch}], denied[{stream_id, code}] |
| E→C | edge_event | kind (recorder_unreachable, recorder_restored, auth_circuit_open/closed, media_restarted, stream_state_changed, config_error), data, occurred_at |
| E→C | log_batch | lines[≤200, redacted], dropped |
| C→E | reconnect | after_s (0-60), reason |
| C→E | revoked | reason, then close 4403 |
| both | error | code, message, retryable |

Sub-models:
- `StreamStat{stream_id, state, inbound_bytes, outbound_bytes, in_kbps, out_kbps, rtp_lost, rtp_jitter, forward_transport, reconnects_1h, last_error_code, last_media_at, pump}`.
- `DeviceDesiredV1{version, settings{log_level, heartbeat_s, allow_remote_recorder_mgmt}, recorders[RecorderDesired], streams[StreamDesired]}`.
- `RecorderDesired{recorder_id, host, http_port, https, rtsp_port, adapter, template?, credential_version, sealed_credential?}`.
- `StreamDesired{stream_id, camera_id, recorder_id, channel_key, profile, enabled, epoch, ingest{node_id, host, port, path, cert_fingerprint?}, pump: auto|forward|ffmpeg, audio_policy, max_kbps}`.

Close codes: 4400 bad protocol, 4401 auth, 4403 revoked, 4408 hello timeout (10 s), 4409 superseded epoch, 4426 upgrade required, 4429 slow down (`{"ra":30}`), 1012 drain.

Commands: `{command_id, seq, kind, args, issued_by, expires_at}`. Unique `(device_id, seq)` and `(device_id, idempotency_key)`. The edge caches 7 days of results in SQLite and replays them on redelivery.

| kind | args → result |
|---|---|
| discover | {iface_ids?, timeout_s=3} → devices[] |
| probe_recorder | {host, ports, adapter?} → DeviceInfo |
| put_credentials | {recorder_id, version, sealed} → {stored:true} |
| enumerate_channels | {recorder_id} → channels[] |
| stream_test | {recorder_id, channel_key, profile} → StreamTestResult |
| stream_reconnect / recorder_reconnect / media_restart / service_restart | ids → {} |
| retry_auth | {recorder_id}, resets circuit under the hard cap → {next_allowed_at} |
| snapshot | {recorder_id, channel_key}, recorder HTTP snapshot → uploaded via PUT /edge/v1/uploads/{id} |
| diagnostics_run | {scope} → DiagnosticsReport |
| bandwidth_test | {seconds=10} → {up_kbps_p50, rtt_ms, loss_pct?} |
| logs_upload | {since, level} → {upload_id} |
| rotate_key | {} → signed new JWK |
| update_apply | designed; returns `update_disabled` unless EDGE_UPDATES_ENABLED |

Remote `probe_recorder` and `discover` guard: the host must be a private/link-local address inside a currently connected interface subnet, ports in {80,443,554,8000,8080,8554,8899,10554} or operator-configured, max 10 per minute, logged locally and audited in the cloud.

### 1.4 HTTP for edge (device token unless noted)

| Method | Path | Purpose |
|---|---|---|
| POST | /edge/v1/pair/start (none) | {code, sig_jwk, seal_jwk, hostname, version, client_nonce} → {pairing_id, challenge, expires_at} |
| POST | /edge/v1/pair/prove (none) | {pairing_id, signature} over SHA-256(`"aivision-pair-v1"`\|challenge\|client_nonce\|selector\|jkt_sig\|jkt_seal) → {state, sas6} |
| POST | /edge/v1/pair/poll (none) | {pairing_id, ts, signature} → {pending, confirmed{device_id, tenant_name, site_name, issuer}, rejected, expired} |
| POST | /edge/v1/oauth/token (none) | private_key_jwt → {access_token, expires_in:600, server_time} (server_time also on 401) |
| GET | /edge/v1/desired | ETag=version |
| POST | /edge/v1/recorders | register or refresh recorder by device_uid (no secrets) → recorder_id |
| POST | /edge/v1/recorders/{id}/channels | channel inventory |
| POST | /edge/v1/recorders/{id}/register | {channels:[{channel_key, profile, name}]} → camera/stream ids. Plan limit returns 409 `limit_reached` |
| PUT | /edge/v1/uploads/{id} | one-time upload slot issued by a command (JPEG ≤2 MB, log zip ≤5 MB) |
| POST | /edge/v1/bandwidth-sink | ≤32 MB, discarded, rate limited 1 per 5 min |

SAS6 = `int.from_bytes(HMAC-SHA256(challenge, client_nonce|jkt_sig|jkt_seal)[:4]) % 10**6`.

### 1.5 Sealed recorder credentials
- **Scheme:** ECIES P-256. Ephemeral ECDH → HKDF-SHA256(salt=epk‖recipient_pub, info=`aivision/recorder-cred/v1`) → AES-256-GCM. AAD=`device_id|recorder_id|version`.
- **JSON:** `{v:1, kid, epk, iv, ct}`. Plaintext `{"u","p"}`.
- **Key:** the edge holds a separate `seal` P-256 key, not the ES256 key, published at pairing.
- **Why:** WebCrypto supports it natively and Python `cryptography` has all the primitives. HPKE is not in WebCrypto.
- **Residual risk (documented):** a malicious cloud could substitute the public key. The dashboard shows the seal-key fingerprint, which must match the Setup UI.
- **Transport:** the sealed blob travels via `put_credentials`, and the cloud deletes it after `stored:true`. Test vectors are shared by pytest and vitest.

### 1.6 Media ticket (ES256 JWT, `typ: mt+jwt`, `kid`)
Common claims: `iss, aud="media", jti, iat, nbf, exp, v=1, kind, act, path, tid, sid, node, aep, prot[]`.

| kind | act | prot | Extra | MediaMTX user | TTL | Hook reply |
|---|---|---|---|---|---|---|
| publish | publish | rtsps | did, pump | `pub` | 24 h (ffmpeg 120 s) | `{}` |
| view | read | webrtc, hls | vs, usid (session hash prefix), gid? (support grant) | = vs | 12 min (support ≤60 s) | `{"expireAt":"…Z"}` |
| ai | read | rtsp, rtsps | wid, fence | `ai` | 6 h | `{"expireAt":"…Z"}` |

### 1.7 Media agent ↔ backend
`/internal/v1/media`, private listener (`INTERNAL_BIND`), bearer `MEDIA_NODE_SECRET` (sha256 stored).

| Endpoint | Payload |
|---|---|
| POST /nodes/register | {node_id, region, agent_version, mediamtx_version, endpoints{ingest_host,ingest_port,whep_base,hls_base}, cert_sha256, capacity} |
| GET /nodes/{id}/sync?cursor=&wait=20 | long poll → {full:bool, cursor, jwks, assignments[{path,sid,tid,did,aep,enabled,audio_policy}], assignment_removed[path], deny_add[{kind,value,until}], deny_remove[], kicks[{id, selector{path or vs or did}}]}. A stale cursor returns a full snapshot |
| POST /nodes/{id}/status | {at, paths[PathStatus], node{cpu,rss,disk_free}}. Every 5 s and immediately on transition |
| POST /nodes/{id}/sessions | open/close records: {proto, mtx_id, kind, path, vs?, did?, opened_at, closed_at?, bytes} |
| POST /clip-jobs/claim | {node_id, max} → jobs[{clip_id, path, start, end, trigger_at, lease_token, upload{method,url,headers}}] |
| POST /clip-jobs/{id}/complete, /fail | {lease_token, status, actual_start, duration_s, size, sha256, gaps[]} |

`PathStatus{path, online, online_since, in_bytes, in_kbps, last_byte_at, codec, profile, width, height, has_audio, readers, transport, policy_violation?}`.

### 1.8 AI worker ↔ backend
`/internal/v1/ai`, bearer `AI_WORKER_SECRET`. Tenant is always derived from camera and lease, never from the body.

| Endpoint | Payload |
|---|---|
| POST /workers/register | {worker_id, version, backend, capacity_units, modules[]} → {lease_ttl_s:30, renew_s:10} |
| POST /leases/claim | {worker_id, free_units} → Lease[] |
| POST /leases/renew | [{camera_id, fence, config_version, stats}] → [{camera_id, ok, config?, ticket?}] |
| POST /leases/release | [{camera_id, fence}] |
| POST /events | EventSubmitV1 → 201 / 200 (duplicate) / 409 stale_fence / 422 |
| PATCH /events/{id} | {fence, ended_at?, peak_confidence, max_tracks, state} |
| PUT /events/{id}/snapshots/{clean or overlay} | image/jpeg ≤1.5 MB, `X-SHA256` → 201/200 |
| POST /tasks/claim, PUT /tasks/{id}/result, POST /tasks/{id}/fail | kind=`manual_snapshot` |
| POST /metrics | worker and camera metrics, 15 s |

- `Lease{camera_id, fence, expires_at, stream{path, rtsp_url_base, ticket, codec}, config_version, site_tz, rules[RestrictedZoneConfigV1], sampling_fps, weight}`.
- `EventSubmitV1{event_id, camera_id, rule_id, fence, module="restricted_zone_intrusion", module_version, model{name,sha256,backend}, severity, started_at, triggered_at, ts_source, confidence, tracks[{track_id,box,score}], zone_id, frame{w,h}, stream_epoch, config_version}`.
- `event_id = uuid5(NS, camera|rule|stream_epoch|episode_seq|started_at_ms)`, persisted in the spool before the first send.

### 1.9 Versioning rules
1. Adding optional fields or new types is minor.
2. Removing or renaming fields or changing meaning bumps `v` and the subprotocol (`edge.v2.json`). The server supports N and N-1. `4426` is sent below proto_min.
3. Enums: receivers map unknown values to `unknown`.
4. JSON Schemas are generated to `packages/contracts/schema/*.json`. The CI test `test_schema_snapshot` fails on an unreviewed diff.
5. `RestrictedZoneConfigV1.schema_version` is stored with the config. Migrations are pure functions.

---

## 2. Edge Connector

### 2.1 Process model

| Process | Role |
|---|---|
| `edge-host.exe` (pywin32 ServiceFramework, `edge-connector/host/`) | SCM integration, Job Object KILL_ON_CLOSE, starts `versions\<current>\edge.exe run`, reads the heartbeat pipe, A/B rollback. No network, no secrets |
| `edge.exe run [--console]` | Edge core (one asyncio loop, Proactor). No pywin32 imports except in `platform/windows/*` |
| `mediamtx.exe` | Child via `subprocess.Popen(CREATE_NO_WINDOW)` plus reader thread, assigned to the Job Object. Inherited `MTX_*` env is stripped |
| `ffmpeg.exe` | Only per channel when pump=ffmpeg |
| Setup UI server | Separate package `app/setup_ui`. Same process, uvicorn.Server task, talks to core only through the `CoreFacade` Protocol. `EDGE_SETUP_ENABLED=false` removes it |

### 2.2 Layout
```
edge-connector/
  pyproject.toml
  host/{service.py,job.py,ab_pointer.py,console.py}
  app/
    __main__.py cli.py config.py container.py facade.py
    core/{supervisor.py,reconciler.py,commands.py,clock.py,events.py}
    control/{ws_client.py,token_manager.py,pairing_client.py,http_api.py,backoff.py}
    identity/{keys.py,secret_store.py,sealing.py}
    platform/{base.py,windows/{dpapi.py,acl.py,job.py,icmp.py},linux/{keyfile.py,systemd.py}}
    state/{db.py,schema.sql,repos.py}
    recorders/{base.py,errors.py,registry.py,manager.py,auth_circuit.py,target_policy.py,
               http_digest.py,hikvision.py,dahua.py,onvif.py,generic_rtsp.py,xmlsafe.py}
    discovery/{interfaces.py,ws_discovery.py,fingerprint.py}
    rtsp/{message.py,digest.py,client.py,sdp.py,h264.py,canary.py}
    media/{pump.py,mtx_manager.py,mtx_api.py,forward_pump.py,ffmpeg_pump.py,stream_supervisor.py,stats.py,ticket_cache.py}
    diagnostics/{runner.py,reachability.py,bandwidth.py,report.py}
    logs/{setup.py,redact.py,shipper.py}
    update/{manifest.py,store.py,applier.py}
    setup_ui/{server.py,security.py,routes.py,static/{index.html,app.js,views/*.js,style.css}}
  packaging/{edge.spec,host.spec,installer.iss,install_service.ps1,linux/aivision-edge.service}
  tests/{unit,integration}/
```

### 2.3 Env and config (prefix `EDGE_`, no secrets in env)
`DATA_DIR, CLOUD_URL, SETUP_PORT(0=auto), SETUP_ENABLED, LOG_LEVEL, PUMP(auto|forward|ffmpeg), MEDIAMTX_BIN, MEDIAMTX_SHA256, FFMPEG_BIN, WSD_PORT(3702), ALLOW_LOOPBACK_RECORDERS(0), ALLOW_INSECURE_LOOPBACK(0), DEV_INSECURE_TLS(0), EXTRA_RECORDER_CIDRS, UPDATES_ENABLED(0)`. Data dir: `%ProgramData%\AIVisionEdge` (service), `%LOCALAPPDATA%\AIVisionEdge` (console).

### 2.4 Local state
`state.db` (SQLite WAL): `kv(k,v)`, `desired(version,json)`, `recorder(recorder_id,device_uid,host,ports_json,adapter,info_json)`, `channel(recorder_id,channel_key,profile,uri_nocred,codec_json)`, `secret(recorder_id,version,nonce,ct)`, `auth_circuit(recorder_id,cred_version,state,opened_at,failures_json,next_allowed_at)`, `command_result(command_id,state,json,at)`, `event_outbox(id,json,at)`, `log_spool(id,line,at)` cap 20 MB.

Files: `identity.bin` (DPAPI(PKCS8 sig+seal)), `dek.bin`, `entropy.bin`, `mediamtx.yml`, `current.json`.

Secrets: DEK 32 B, DPAPI-wrapped (user scope, UI_FORBIDDEN, entropy). Per-secret AES-256-GCM, AAD=`recorder_id|version`. If `CryptUnprotectData` fails, the device state becomes `credentials_lost`: the Setup UI asks for re-pairing or re-entry, with no silent fallback. LOCAL_MACHINE fallback exists behind `EDGE_DPAPI_SCOPE=machine` (**AV**). Linux: 0600 keyfile or systemd credential.

### 2.5 asyncio task topology (root TaskGroup; a crash restarts that component with backoff, 5 crashes in 10 min exits nonzero)
ControlClient, TokenManager, Reconciler(queue), MtxManager, StatsPoller(1-2 s), RecorderManager×M, StreamSupervisor×N, CommandDispatcher(global 4, serial per recorder), TicketCache(refresh at 50 % TTL + jitter), LogShipper, DiagnosticsScheduler, SetupServer, HostHeartbeat. Blocking work (WS-Discovery sockets, DPAPI, ICMP) runs in `asyncio.to_thread`.

### 2.6 Pairing client FSM
`UNPAIRED → KEYGEN → STARTED → PROVED(sas shown) → POLLING(2 s) → CONFIRMED → PAIRED | REJECTED | EXPIRED | FAILED`. Keys persist before `/start`. Re-pair requires local confirmation and wipes desired and tickets. Recorder secrets survive only if device_uid and tenant match.

### 2.7 Reconciler
Level-triggered: `diff(desired, actual)` → ops in order: stop streams → update recorders → start streams. Runs on desired change, MediaMTX restart (API config is memory-only), a 30 s tick, and a config-file mtime change. Never reads back from the MediaMTX API as the source of truth. Desired persists locally, but tickets do not, so after a reboot with no cloud, streams stay `waiting_ticket`.

### 2.8 Recorder adapter interface
```python
class RecorderAdapter(Protocol):
    key: str                                   # hikvision|dahua|onvif|generic_rtsp
    async def identify(self, t: Target) -> Fingerprint | None            # no credentials
    async def device_info(self, t: Target, c: Credential) -> DeviceInfo  # exactly 1 credentialed call
    async def channels(self, t: Target, c: Credential) -> list[ChannelInfo]
    async def stream_uris(self, t: Target, c: Credential, ch: ChannelInfo, p: StreamProfile) -> list[RtspCandidate]  # no userinfo, ordered
    async def snapshot(self, t: Target, c: Credential, ch: ChannelInfo) -> bytes
    classify_http: Callable[[int, Mapping[str, str], bytes], EdgeErrorCode | None]
```
`ChannelInfo{channel_key, number, name, online: bool|None, profiles:{main,sub}->{codec,w,h,fps,kbps,smart_codec,gop}}`. Every adapter call goes through `RecorderManager.call(op, credentialed=True)`, which owns the semaphore (2), 300 ms spacing and the auth circuit.

| Code | Trigger | Brief status |
|---|---|---|
| ok_media | ≥1 IDR and ≥2 s of RTP received | streaming |
| ok_describe | DESCRIBE 200, PLAY not run | connected |
| auth_failed | credentialed 401 not stale (Hik/ONVIF/RTSP); HTTP 403 Dahua; RTSP 403 | authentication_failed |
| auth_locked | vendor lock body, or circuit open | authentication_failed (+next_allowed_at) |
| basic_only, redirect_refused | Basic-only challenge, any 3xx | unsupported_recorder |
| not_found (404), no_video, channel_offline, session_limit (453/503), audio_present, media_timeout | | stream_unavailable |
| unsupported_codec (H.265 or other), b_frames, protocol_error | | unsupported_recorder |
| dns, timeout, refused, unreachable, target_not_allowed | | network_unreachable |

### 2.9 Discovery and ONVIF
- **Interfaces:** psutil net_if_addrs, up, IPv4, not loopback/virtual by default.
- **WS-Discovery:** one blocking UDP socket per interface, bind(iface,0), TTL 1. Probe `dn:NetworkVideoTransmitter` ×2 then `tds:Device` ×2 over 3 s. Unicast probe for a manual IP. Dedupe by EndpointReference. XAddr hosts outside the sender IP are replaced by the sender IP.
- **ONVIF:** `GetSystemDateAndTime` (anon) → offset. `GetServices` (fallback GetCapabilities), `GetDeviceInformation`, Media2 then Media1 `GetProfiles`, `GetVideoSources`, `GetStreamUri`, `GetSnapshotUri`. HTTP Digest first. WSSE PasswordDigest only on 400 + `ter:NotAuthorized`. Both draw from one budget. Group by SourceToken, largest area = main, next = sub. Rewrite host, drop userinfo, keep path and query.
- **XML:** defusedxml with forbid_dtd, entities and external. 1 MiB, 10 s, no redirects.

### 2.10 Vendor adapters

| | Hikvision ISAPI | Dahua CGI |
|---|---|---|
| Identify | `WWW-Authenticate` realm / `Server` / ISAPI 401 XML | `Server`, realm `Login to …` |
| Info | `/ISAPI/System/deviceInfo` | `magicBox.cgi?action=getSystemInfoNew` → `getSystemInfo`, getSoftwareVersion, getSerialNo |
| Channels | `/ISAPI/System/Video/inputs/channels` (analog) + `/ISAPI/ContentMgmt/InputProxy/channels` (IP) + `/status`; profiles `/ISAPI/Streaming/channels` | `configManager.cgi?…name=ChannelTitle` (0-based), `name=Encode`, `MaxRemoteInputChannels` |
| RTSP port | `/ISAPI/Security/adminAccesses` | `name=RTSP` |
| RTSP | 1 `/ISAPI/Streaming/channels/{ch*100+s}`, 2 `/Streaming/Channels/{…}` | `/cam/realmonitor?channel={n}&subtype={0\|1}` (1-based) |
| Snapshot | `/ISAPI/Streaming/channels/{id}/picture` | `snapshot.cgi?channel={n}` |
| Auth fail | 401 | HTTP 403, or 401 after one full retry with a fresh nonce |

Generic template placeholders `{ch}{ch0}{ch02}{s0}{s1}{stream}`, validated allowlist, channel count given by the operator. Registry seeds: CP Plus = Dahua-compatible unverified, Prama = Hikvision-compatible unverified, Uniview template unverified. `tested_status` ∈ {unverified, simulated, lab_validated, field_validated}. Only the last two display "supported".

### 2.11 RTSP canary (`app/rtsp`)
TCP only. OPTIONS → DESCRIBE (anon) → parse challenge → DESCRIBE (Digest MD5 or SHA-256, qop=auth or none, stale retry once) → SDP → SETUP video interleaved → PLAY sample 4 s → TEARDOWN.

- Refuses Basic-only, any 3xx, and a Content-Base host different from the target.
- Limits: 64 KiB header, 256 KiB SDP, 5 s connect, 8 s read.
- **H.264:** from sprop-parameter-sets or in-band SPS, take profile_idc, level, w×h (cropping), VUI fps, `max_num_reorder_frames`. From the sample, NAL/FU-A reassembly gives slice_type (B = 1 or 6), IDR interval, marker-bit fps and kbps.
- **H.265:** codec and VPS/SPS presence only.

`CanaryResult{code, status, codec, profile, level, w, h, fps, kbps, gop_s, has_b_frames, has_audio, server, rtt_ms, describe_ms, first_idr_ms}`. Every MediaMTX path add is preceded by a DESCRIBE-only canary for that channel. Full PLAY runs for `stream_test`, first registration, and after 3 media failures.

### 2.12 Auth circuit (per recorder, credential_version)

| State | Event → next |
|---|---|
| UNKNOWN | first use → CANARY (one channel only, others wait) |
| CANARY | ok → OK; auth_failed → OPEN(1); transient → UNKNOWN |
| OK | any auth_failed on HTTP, ONVIF, RTSP or MediaMTX lastError (contains 401/403/authentication) → OPEN, delete all paths of that recorder |
| OPEN | now ≥ opened_at+2100 s and auto_retry_used=0 → CANARY; new credential_version → UNKNOWN; operator retry_auth → CANARY if caps allow |
| caps | ≤2 credentialed failures per rolling 1800 s, ≤6 per day, persisted across restarts |

### 2.13 MediaPump
```python
class MediaPump(Protocol):
    async def start(self, s: PumpSpec) -> None      # PumpSpec: local_path, source_uri_with_userinfo, dest_uri, fingerprint
    async def update_dest(self, s: PumpSpec) -> None
    async def stop_dest(self, local_path: str) -> None
    async def stop(self, local_path: str) -> None
    async def sample(self, local_path: str) -> PumpSample  # in_bytes,out_bytes,src_connected,dst_connected,dst_transport,src_error,dst_error
```
- **MtxManager:** random free loopback ports, password `secrets.token_urlsafe(32)` via `MTX_AUTHINTERNALUSERS_0_PASS`. yml `pass` is a different random non-empty value. Self-test: wrong password → 401, correct → 200, `/v3/info` version == pinned, binary sha256 == pinned. Otherwise refuse to start. Restart backoff 1-30 s.
- **MtxApi:** typed. `forward_dests()` drops `conf` before returning. Never logs bodies. Allowlisted write fields only: `source, rtspTransport, sourceOnDemand, forward`. `logLevel` forced to info.
- **ForwardPump:** POST `/v3/config/paths/add/{p}` `{source, rtspTransport:"tcp", sourceOnDemand:false, forward:[{dest, destFingerprint?}]}`; PATCH `{forward:[…]}`; stop_dest = PATCH `{forward:[]}`; DELETE. Userinfo percent-encoded with `quote(safe="")`, which turns `$` into `%24` and blocks `$G1` (tested). Transport != TCP → stop and error `udp_negotiated`.
- **FfmpegPump:** path added without forward (loopback RTSP on, user `edgeread`), plus `ffmpeg -nostdin -hide_banner -loglevel warning -rtsp_transport tcp -timeout 5000000 -i rtsp://edgeread:…@127.0.0.1:P/ch -map 0:v:0 -an -c copy -f rtsp -rtsp_transport tcp -tls_verify 1 -progress pipe:1 rtsps://pub:…`. Watchdog: `total_size` static 10 s → kill.

### 2.14 StreamSupervisor FSM

| State | Entry / action | Transitions |
|---|---|---|
| IDLE | desired off | enabled → WAITING |
| WAITING | need recorder TCP ok, circuit not OPEN, ticket, semaphore | ready → CANARY; OPEN → AUTH_BLOCKED |
| CANARY | DESCRIBE | ok → STARTING; auth → AUTH_BLOCKED; 453/503 → SESSION_LIMITED (300 s); codec/audio/b-frame → UNSUPPORTED; else BACKOFF(src) |
| STARTING | pump.start, poll 1 s, 15 s deadline | src bytes and dst_connected and out_bytes>0 → LIVE; src auth error → open circuit and delete path; dst error → BACKOFF(dst); timeout → BACKOFF |
| LIVE | poll 2 s | in delta 0 for 10 s → STALLED; dst error or out delta 0 for 10 s → BACKOFF(dst) |
| STALLED | delete path | → BACKOFF(src) |
| BACKOFF(src) | full jitter base 2 s cap 120 s | → CANARY; reset after 60 s stable LIVE |
| BACKOFF(dst) | stop_dest, keep source up to 15 min, base 1 s cap 60 s, newest ticket; `ticket_denied` → WAITING | → update_dest → STARTING |
| AUTH_BLOCKED / UNSUPPORTED | delete path | credential_version, config, or operator retry |
| STOPPING | stop, confirm path gone | IDLE |

3 forward teardowns in 10 min whose error contains "write queue is full", with pump=auto and ffmpeg present → switch that stream to ffmpeg for 24 h and emit `edge_event`.

### 2.15 Control client
Token (assertion `aud`=issuer, exp 60 s) → WS → hello within 10 s → welcome. websockets 17, ping 20/20 s, max_size 256 KiB. Reconnect full jitter base 1 s cap 120 s, reset after 5 min healthy, honours `reconnect.after_s` and 4429. 4403/revoked → stop all streams, wipe tickets and desired, state REVOKED (keys kept, re-pair required). Clock offset from server_time (applied if |skew|>2 s). Frames with an old epoch are ignored.

### 2.16 Diagnostics and logs
- **DiagnosticsReport:** per recorder TCP 80/443/554 RTT, ICMP (IcmpSendEcho2), ONVIF anon, RTSP OPTIONS. Cloud DNS, TCP, TLS, token and WS RTT. Upload test (2 conns, 10 s, drop first 2 s; aborts if any LIVE stream's out_kbps falls >30 %). Per stream kbps, loss, jitter, reconnects, interruptions. `fps_measured` is the last canary sample, labelled with its time. Per-socket TCP retransmit via SIO_TCP_INFO is designed, not built.
- **Redaction:** structlog processor for `rtsps?://[^@/\s]+@`, Authorization, JWT pattern, keys {password,pass,ticket,token,code,verifier,sealed,nonce,dek}, plus a registry of live secret values. A hypothesis property test covers it.
- Ship at ≥INFO, ≤1 batch per 5 s.

### 2.17 Update/rollback
- **Implemented now:** Ed25519 manifest verify (2 pinned keys, monotonic seq, expiry, size, sha256), `versions/<v>` staging, atomic `current.json` flip, host health promotion (10 min) and auto-revert after 2 crash loops, all unit-tested with local fake releases.
- **Designed only:** Authenticode publisher pin (WinVerifyTrust), signing, hosted channel, elevated updater helper (**AV**, needs certificate and admin).
- PyInstaller onedir, Inno Setup (virtual account `NT SERVICE\AIVisionEdge`, sidtype unrestricted, failure actions, icacls). Scripts are written; compile and install **AV**.
- **Linux:** systemd unit, `LoadCredentialEncrypted`, keyfile provider; unit tests only.

### 2.18 CLI
`edge run --console | pair [--code] | status | doctor | discover | test-stream --recorder --channel --profile | credentials set (getpass, never argv) | unpair | version`. `doctor` exits non-zero on failure and prints redacted JSON.

### 2.19 Setup UI
Static ES modules, no build. Pages: Welcome/Status, Pair (code, SAS, fingerprints), Network, Discover/Manual IP, Recorder sign-in, Channels (profile, codec badges), Stream test (six statuses), Register, Streams/Health, Diagnostics, Logs, About.

- **API:** `/api/status, /api/pair/*, /api/interfaces, /api/discover, /api/recorders[/…], /api/channels, /api/stream-test, /api/register, /api/streams, /api/diagnostics, /api/logs`.
- **Gate order:** Host == `127.0.0.1:PORT` (`localhost` gets a redirect on GET and 421 otherwise) → Sec-Fetch-Site ∈ {same-origin, none, absent} → Origin equality on non-GET → JSON only → bearer → rate limit. CSP `default-src 'self'; frame-ancestors 'none'; base-uri 'none'`, no-store, no CORS, secrets write-only.
- **Bootstrap:** the launcher shows an 8-char one-time code in a per-user ACL'd file or console (60 s, single use). The user types it, then `POST /api/session` → 30 min in-memory bearer. No token in argv.

---

## 3. Spike plan for MediaMTX forward (Phase 4 entry gate)

Files: `tools/spikes/forward/{run_spike.py,README.md,results/*.json}`, `tools/netfault/shaper.py` (asyncio TCP proxy: rate, latency, jitter, blackhole, RST, half-close, HTTP control), `tools/fixtures/make_fixtures.py` (PyAV).

Topology: facade:10554 → edge MediaMTX → shaper:18322 → cloud MediaMTX RTSPS:8322. psutil sampling at 1 Hz. Fixtures: 640x360@10 500 kbps GOP 2 s; 1080p 4 Mbps GOP 2 s with ≥400 KB IDR; a clip with audio.

| ID | Experiment | Pass |
|---|---|---|
| S0 | Boot, wrong/empty password, capture real JSON of paths, static-sources, forward-dests, sessions, /list | 401 on wrong; pydantic models parse; `conf` contains a ticket, so the dropper is needed |
| S1 | 4 subs, 30 min, no fault | 0 teardowns; RSS slope <2 MB/10 min; edge CPU <10 % of one core per 4 streams |
| S2 | Transport: netstat/psutil + `typeSpecific.transport` | TCP only, no UDP to 8004/8005; also prove the server default [udp,…] is not TCP-safe |
| S3 | Throttle 1.5×, 1.0×, 0.7×, 0.5× bitrate, 5 min each | 1.5×: 0 teardowns; ≤1.0×: teardown count and recovery recorded; after clearing, live ≤15 s |
| S4 | 1080p big IDR through 8 Mbps shaper, 50 ms latency, 10 min | ≤1 teardown |
| S5 | Blackhole 5/30/120 s; RST; half-open | recovery ≤15 s after restore for 30 s; no stuck forward; handle count stable after 20 cycles |
| S6 | Kill and restart cloud MediaMTX; stop the agent (hook down) | reconnect ≤15 s; hook down = fail closed |
| S7 | Wrong recorder password; password change mid-stream; 453; 3xx; Basic-only | ≤1 failed credentialed attempt seen by the facade; others refused with none |
| S8 | PATCH forward [] / new ticket / same dest | source not reopened (facade session count unchanged); gap measured (target ≤GOP+3 s); same dest no-op |
| S9 | Audio source | audio appears in cloud tracks2 (confirms F1); agent kick works |
| S10 | destFingerprint wrong; expired cert; rotate cert files under load | wrong refused; certificate reload behaviour recorded |
| S11 | expireAt 20 s viewer; hook returns malformed JSON | closed at 20±2 s; confirms fail-open, so serializer test required |
| S12 | Touch yml; corrupt yml | API paths wiped/process exits as expected; reconciler restores ≤35 s |
| S13 | /list and /get across a gap and across a 60 s boundary | behaviour captured; algorithm 4.5 passes |
| S14 | FfmpegPump repeat of S1, S3, S4, S5 (needs approved binary) | same metrics |
| S15 | 8 streams 60 min soak, chaos every 2 min | all recover, no leak |
| S16 | WHEP: POST without OPTIONS, CORS exposes Location, OPTIONS+POST hook ids; mock `alwaysAvailableFile` loop | captured |

| Result | Default |
|---|---|
| S1, S2, S5, S6, S7, S15 pass and S3@1.5×=0 and S4 ≤1 | forward default; ffmpeg optional per stream |
| S4 fails only | forward for sub-streams; main-stream forwarding blocked unless ffmpeg present |
| S5 or S15 leak/stuck | ffmpeg default (download approval needed), forward experimental |
| S2 cannot guarantee TCP | stop, ffmpeg default |
| Both fail | MtxManager restarts the media child per incident; document; escalate to a patched build with WriteQueueSize |

---

## 4. Media gateway

### 4.1 `media/config/mediamtx.cloud.yml.tmpl` (rendered by `media/scripts/render.py`, `string.Template`, fails on an unset var; `--profile dev|prod`)
```yaml
logLevel: info
logDestinations: [stdout]
logStructured: true
readTimeout: 10s
writeTimeout: 10s
writeQueueSize: 1024
authMethod: http
authHTTPAddress: http://127.0.0.1:${AGENT_HOOK_PORT}/mtx/auth
authHTTPExclude: []
api: true
apiAddress: 127.0.0.1:${MTX_API_PORT}
apiAllowOrigins: []
metrics: true
metricsAddress: 127.0.0.1:${MTX_METRICS_PORT}
playback: true
playbackAddress: 127.0.0.1:${MTX_PLAYBACK_PORT}
playbackAllowOrigins: []
rtsp: true
rtspTransports: [tcp]            # INVARIANT, asserted by agent at start
rtspEncryption: optional         # plain only on private bind for AI readers
rtspAddress: ${MTX_RTSP_PRIVATE_BIND}      # dev 127.0.0.1:8554
rtspsAddress: ${MTX_RTSPS_BIND}            # dev 127.0.0.1:8322, prod :8322 behind 443
rtspServerKey: ${CERT_DIR}/ingest.key
rtspServerCert: ${CERT_DIR}/ingest.crt
rtspAuthMethods: [basic]
rtmp: false
srt: false
moq: false
hls: true
hlsAddress: ${MTX_HLS_BIND}                # dev 127.0.0.1:8887
hlsVariant: lowLatency
hlsAllowOrigins: ${WEB_ORIGINS_YAML}
hlsTrustedProxies: ${TRUSTED_PROXIES_YAML}
webrtc: true
webrtcAddress: ${MTX_WEBRTC_BIND}          # dev 127.0.0.1:8889
webrtcAllowOrigins: ${WEB_ORIGINS_YAML}
webrtcTrustedProxies: ${TRUSTED_PROXIES_YAML}
webrtcLocalUDPAddress: ${MTX_ICE_UDP_BIND} # dev 127.0.0.1:8189 avoids the firewall prompt
webrtcLocalTCPAddress: ${MTX_ICE_TCP_BIND}
webrtcIPsFromInterfaces: false
webrtcAdditionalHosts: ${ICE_HOSTS_YAML}
pathDefaults:
  source: publisher
  overridePublisher: true
  maxReaders: 64
  record: true
  recordFormat: fmp4
  recordPath: ${REC_DIR}/%path/%Y-%m-%d_%H-%M-%S-%f_%z
  recordPartDuration: 1s
  recordSegmentDuration: 60s
  recordDeleteAfter: 1h
  alwaysAvailable: false
paths:
  "~^t/[0-9a-hjkmnp-tv-z]{26}/s/[0-9a-hjkmnp-tv-z]{26}$": {}
```
**Edge yml** (`app/media/mtx_manager.py` renders): authMethod internal, user `edgectl` {api, metrics}, user `edgeread` {read `~^ch_`} only if ffmpeg; everything on 127.0.0.1; rtsp false unless ffmpeg; rtmp/hls/webrtc/srt/moq/playback false; `paths: {}`.

**Prod reverse proxy:** one media host per node. Route by suffix, no prefix rewriting, so Location stays valid: `*/whep` and `*/whep/*` → WebRTC; `*.m3u8, *.mp4, *.m4s` under `/t/*` → HLS; everything else 404 (hides built-in pages). Query string stripped from logs.

### 4.2 Agent layout
`media/agent/app/{main.py,config.py,hook.py,tickets.py,state.py,sync.py,mtx_api.py,poller.py,reconcile.py,kick.py,clips.py,mp4probe.py,ratelimit.py,invariants.py}`. One uvicorn process, no DB, binds 127.0.0.1. `state.json` snapshot (jwks, assignments, denylist) atomically persisted. Env: `MEDIA_NODE_ID, MEDIA_NODE_SECRET, BACKEND_INTERNAL_URL, AGENT_HOOK_PORT, AGENT_LOCAL_SECRET, MTX_*`.

### 4.3 Hook `POST /mtx/auth` (no network, no disk)
1. user, password and token all empty → 401.
2. action ∈ {api, metrics, pprof, playback}: allow only ip loopback, user=`agent`, `compare_digest(pass, AGENT_LOCAL_SECRET)`. Else 401.
3. Per-IP failure bucket (30/min) exceeded → 401 without crypto.
4. Path regex, action ∈ {publish, read}, protocol allowlist, else 403. Protocols srt, rtmp, moq are always denied; publish requires `rtsps`.
5. Raw ticket = password if set, else token. LRU (sha256 → verified claims, 4096 entries, 60 s) else ES256 verify (alg pinned, kid known, iss, aud, typ, required claims, leeway 30 s).
6. `claims.act==action`, `claims.path==path`, `protocol in prot`, `node==MEDIA_NODE_ID`, user matches kind (`pub`, vs, `ai`).
7. Assignment exists, enabled, `aep==assignment.aep`; publish also `did==assignment.did`.
8. Denylist check on jti, did, sid, tid, vs, usid, wid.
9. State freshness: never synced and no snapshot → deny. Snapshot >24 h → deny. view denies if the last sync is >10 min old.
10. If id != null, record Session(protocol,id,claims,opened_at) (keep later ids too; RTSP DESCRIBE id ≠ SETUP id).
11. Reply: view/ai → `Response(content=b'{"expireAt":"YYYY-mm-ddTHH:MM:SSZ"}')` from one function; publish → `b'{}'`.

Target p99 <5 ms, histogram exported. Tests: `test_hook_expireat_bytes_exact`, `test_hook_naive_datetime_impossible`, `test_hook_empty_creds_401`, `test_hook_no_io_on_hot_path`, plus a matrix test of 40 deny cases.

### 4.4 Sync, reconcile, kick
- Long-poll 20 s, exponential backoff on failure. Applied changes are immediate: `deny_add` or `assignment_removed` triggers `kick.run()`.
- **Reconcile** (60 s + on change): list rtsp, rtsps, webrtc and hls sessions and paths. Kick if: path unknown or disabled; publisher epoch or did mismatch; denylisted; view/ai with `expiresAt` null or past; session id never seen by the hook and older than 10 s (agent restart grace: 120 s, re-learn by path and user); `tracks2` contains non-video while policy=reject; codec not H264 unless `allow_h265`.
- **Revocation on publish:** kick source id; the edge retry is denied by the denylist.
- **Startup invariants:** GET config/global → rtspTransports==[tcp], rtmp/srt/moq false, authMethod http, MediaMTX version ≥1.21.4. Else agent unhealthy and register refused. A wrong `AGENT_LOCAL_SECRET` self-test must return 401.

### 4.5 Clip extraction (`clips.py`)
1. `want=[start-3 s, end+1 s]`. Wait until `now ≥ end+4 s` (last part flushed).
2. `GET /list?path&start&end` → spans. None → `failed: no_recording`.
3. Choose the span containing `trigger_at`. If want is inside one span → `/get?path&start&duration&format=mp4`. Otherwise clamp to the span intersect and mark `partial` with `gaps[]`. No stitching in v1.
4. Stream to temp file (cap 200 MB, 60 s timeout). `mp4probe` (pure Python: ftyp/moov/mvhd/trak/mdhd/hdlr/stsd) gives duration, codec, track types.
5. Accept `ready` if duration ≥ requested−1.5 s and the trigger lies inside `[actual_start, actual_start+duration]`. Shorter → re-list once after 3 s → `partial`. Audio track present while policy=reject → `failed: audio_policy`.
6. SHA-256, upload to `upload.url` (S3 presigned PUT, or HMAC-signed backend URL for the filesystem store), complete with lease token. 3 attempts, then `failed`. Disk watermark: <10 % free raises an alert and the node stops accepting new assignments.

`actual_start` = span start of the GOP, so clips may begin up to one GOP early. Stored and displayed. Clock: MediaMTX receive time on the media node; NTP required in prod.

### 4.6 Certificates and nodes
Dev: `tools/dev-certs/make.py` (cryptography; leaf SAN localhost/127.0.0.1). The fingerprint is sent by the agent at register and delivered to the edge through the authenticated desired doc. Prod: public CA, fingerprint null (Go default verification). Node liveness: status >20 s old → `stale`. Assignment: single node in PoC. `stream_assignment(stream_id, tenant_id, region, node_id, epoch, lease_until)`; epoch++ on node change, re-pair, or disable→enable.

### 4.7 LiveState derivation (backend pure function `derive_live_state`)
Inputs: D desired, O device online, E edge state (fresh ≤45 s), N node fresh ≤20 s, B last_byte_at ≤10 s. First match wins:

| Order | Condition | State |
|---|---|---|
| 1 | !D | disabled |
| 2 | policy_violation | policy_blocked |
| 3 | N and B | streaming (flag `control_offline` if !O) |
| 4 | !O | edge_offline |
| 5 | E auth_blocked | auth_failed |
| 6 | E unsupported, session_limited, or network/stream error code | matching state |
| 7 | E live and !N | unknown ("media node status unavailable") |
| 8 | E live, path online, no bytes ≥10 s | stalled |
| 9 | E BACKOFF(dst) or (E live and path offline ≥30 s) | upload_failed |
| 10 | else | connecting |

Streaming is never shown from edge claims or MediaMTX flags alone. `state_since` updates only on change, and `stream_state_history` rows are written on transition.

---

## 5. Player: `packages/live-player/src` (TS, framework-free) + thin React hook

| File | Responsibility |
|---|---|
| whepClient.ts | recvonly video transceiver, no audio, no data channel, no OPTIONS, wait ICE gathering complete ≤1.5 s, POST `application/sdp` `Authorization: Bearer ${vs}:${ticket}`, resolve Location, authenticated DELETE. MIT notice for derived parts |
| hlsClient.ts | hls.js 1.7.4, xhrSetup Bearer, lowLatencyMode, backBufferLength 10, reload on 401/404 with a new ticket |
| ticketProvider.ts | POST `/api/v1/live/sessions`, `/{id}/renew`, DELETE; `:batch` ≤16; single-flight |
| playerController.ts | FSM: idle→authorizing→connecting→playing→renewing→reconnecting→hls→error |
| renewal.ts | at exp−90 s−rand(0..30): new PC with new ticket → wait first frame (requestVideoFrameCallback, ≤8 s) → swap → DELETE old; ≤2 concurrent renewals per page; failure keeps the old until exp−10 s, then hard reconnect |
| stats.ts | getStats 2 s: fps, framesDecoded delta, w×h, kbps, loss, jitter, RTT, candidate type. framesDecoded static 5 s → stall |
| codec.ts | H.264 always; H.265 only via getCapabilities + mediaCapabilities.decodingInfo powerEfficient (v1 cloud blocks H.265 anyway) |
| tileScheduler.ts | max 16 live tiles, ≤4 concurrent connects, stop when off-screen 2 s, or document.hidden >30 s, resume staggered 150 ms |
| useLivePlayer.ts, LiveTile.tsx | React binding: muted, autoplay, playsInline; badges for LiveState |

Fallback ladder: WHEP UDP → ICE-TCP (same offer) → after 2 failures or 8 s without a frame, HLS → error card. Error kinds: `offline` (404, shows LiveState text), `unauthorized`, `revoked`, `limit`, `codec_unsupported`, `ice_failed`, `timeout`. Reconnect full jitter 1-15 s.

H.265/B-frame UX: the channel picker shows "Not viewable: switch recorder sub-stream to H.264, B-frames off" with detected values. No transcode is offered. iPhone floor iOS 17.1 (**AV**).

---

## 6. AI engine

### 6.1 Layout
```
ai-engine/app/
  main.py config.py worker.py health.py metrics.py
  backend_client.py lease_loop.py spool.py tasks.py
  stream/{reader.py,opencv_reader.py,clock.py,sampler.py,mailbox.py}
  detect/{base.py,yolox.py,openvino_backend.py,ort_backend.py,factory.py,model_store.py}
  track/{kalman.py,assignment.py,tracker.py}
  rules/{geometry.py,schedule.py,track_fsm.py,episode_fsm.py,engine.py}
  events/{builder.py,snapshot.py,submitter.py}
  modules/{registry.py,restricted_zone.py}
ai-engine/scripts/{fetch_model.py,benchmark_detectors.py,replay_clip.py}
ai-engine/tests/{unit,regression}/  ai-engine/models/manifest.json
```

### 6.2 Worker process
One process, separate from the backend:
- asyncio main: lease claim 5 s, renew 10 s, health, submitter.
- One decode thread per camera.
- One inference thread round-robining over camera mailboxes.
- Graceful SIGTERM: stop readers, close episodes, flush the spool, release leases.

Lease loss → stop the camera within 1 s. Backend unreachable: keep processing until `expires_at` + 0, then stop inference. Spooled events persist.

`spool.db`: `event(event_id, json, state, attempts, next_at)` and JPEGs on disk. Cap 500 MB or 24 h, oldest dropped with a metric and log.

### 6.3 Stream reader
- PyAV, `rtsp_transport=tcp`, `timeout=5000000`, `fflags=+nobuffer`, av timeout (5,10), thread_count=1.
- **Timestamps:** `capture_ts` = prft if present and |prft−recv|<2 s (`prft`); else `base/1e6+t` if start_time_realtime is set and |skew|<2 s (`rtcp`); else recv. Recheck every 60 s. On source flip reset `due`. Force monotonic `max(prev+1ms, ts)`. Documented: with useAbsoluteTimestamp=false this is gateway time, not recorder time.
- EOF, exception and normal generator exit all count as a disconnect: full jitter 1-30 s, reset after 30 s of frames. `stream_epoch++` per (re)connect; tracker reset.
- **Sampler:** token by `capture_ts`, drop before reformat. Frames converted to bgr24 at native size, capped at 1280 wide. Mailbox holds exactly 1 frame and counts drops. skip_frame NONREF when decode CPU >80 %.

### 6.4 Detector
```python
class Detector(Protocol):
    info: DetectorInfo                       # name, sha256, backend, input_size
    def infer(self, bgr: np.ndarray) -> np.ndarray  # [N,5] xyxy,score in input pixels, person only
```
- Shared `yolox.py`: top-left letterbox pad 114, BGR 0-255 no normalisation, grid/stride decode, obj×cls[0], threshold 0.10, NMS 0.45.
- `model_store`: size and sha256 must match the manifest. The test asserts input `images` [1,3,416,416], output `output` [1,3549,85], and raw-not-decoded.
- `openvino_backend`: `core.read_model(onnx)`, CPU, PERFORMANCE_HINT=LATENCY, INFERENCE_NUM_THREADS from config.
- `ort_backend`: intra 2, inter 1, spinning 0, sequential, `disable_telemetry_events()`.
- `openvino-telemetry` removed through a uv `override-dependencies` marker; the import smoke test guards it.
- `benchmark_detectors.py`: threads {1,2,4} × backend, 20 warmup + 100 runs on real frames; p50/p95, RSS, parity (IoU>0.95 and |Δscore|<0.02 on matched boxes). Writes `docs/benchmarks/detectors.json`. Picks lowest p95 with parity; the tie (<10 %) goes to OpenVINO. `capacity_units = floor(0.6 / p95_s)`. Sampling FPS default 3, clamped to capacity. GPU path: `AI_BACKEND=ort_cuda|openvino_gpu` config only (**AV**).

### 6.5 Tracker
State `[cx,cy,w,h,vx,vy,vw,vh]`, `F(dt)` with real dt.

- `Q` per axis = `(σa·h)² [[dt⁴/4, dt³/2],[dt³/2, dt²]]`, σa=1.0 (size axes 0.3). `R = diag((0.05h)²)·(2−score)`. Init P: pos (0.1h)², vel (1.0h)².
- Predict with dt clamped to ≤1.5 s.
- **Stage 1:** high (≥0.5) vs tracks, cost=1−bIoU, box expand 0.3, accept ≤0.8 and center distance ≤1.5·h. **Stage 2:** low (0.1-0.5) vs unmatched active tracks, expand 0.5, accept ≤0.5. New track at score ≥0.6. Confirm after 3 hits. Lost TTL 3 s.
- Assignment: own Hungarian (numpy, n≤64, above that greedy), so no `lap` dependency. No ReID, ids ephemeral per (camera, epoch).

### 6.6 RestrictedZoneConfigV1

| Field | Default | Range |
|---|---|---|
| zones[] {zone_id, polygon} | – | 3-32 pts 0..1, simple, area>0.0005 |
| min_confidence | 0.50 | 0.3-0.95 |
| sampling_fps | 3 | 1-10 |
| confirm_n / confirm_m | 3/5 | 1≤n≤m≤15 |
| min_duration_s | 1.5 | 0-60 |
| hysteresis | 0.02 | 0-0.1 |
| exit_grace_s | 3 | 1-30 |
| cooldown_s | 60 | 0-3600 |
| merge_gap_s | 5 | 1-30 |
| max_episode_s | 300 | 30-3600 |
| min_box_h | 0.05 | 0-1 |
| severity | high | enum |
| schedule {tz from site, weekly{mon..sun:[[HH:MM,HH:MM]]}, exceptions[{date, mode: always/never}]} | always | `24:00` allowed, overnight spans split |
| pre_roll_s / post_roll_s | 5/15 | 0-30 / 5-60 |

### 6.7 Rule engine (pure functions, injected clock = capture_ts)
- **Geometry:** foot point=(cx, y2). Enter uses the polygon; staying inside uses the polygon offset outward by hysteresis (signed edge distance ≤ h). Ray cast with boundary inclusive.
- **Track FSM:** OUTSIDE –inside→ CANDIDATE(first_inside_ts, deque M) –(N of M and ts−first ≥ min_duration)→ INSIDE –outside for exit_grace→ OUTSIDE. Candidate that drops below 1 of M → OUTSIDE. Lost track = outside from last_seen. Score < min_confidence or height < min_box_h does not count as an inside vote.
- **Episode FSM per rule:** IDLE –any INSIDE and schedule active→ OPEN(emit open) –no INSIDE for merge_gap_s or >max_episode_s or schedule ends→ emit close → COOLDOWN(cooldown_s, suppressed_count++) → IDLE. A new track during OPEN updates max_tracks only (absorbs ID switches). Schedule becoming active with someone already INSIDE opens immediately.
- **Signature:** `step(state, frame: FrameObs, cfg) -> (state, list[Effect])`, `Effect ∈ {OpenEvent, UpdateEvent(≥5 s apart), CloseEvent}`. State survives a config change only if the zone hash is unchanged.

### 6.8 Event, snapshot, clip
On open: keep the exact triggering frame. JPEG q85 clean, plus overlay (zone outline, boxes, score, UTC and site-local timestamps, camera name) drawn by OpenCV. Spool → POST event → PUT clean → PUT overlay. Each is idempotent with retry (full jitter 1-60 s; 409/422 final).

The backend, in one transaction: event + `jobs(kind=clip)` with `run_at = triggered_at + post_roll + 4 s`, window `[started_at−pre, triggered_at+post]`, plus the outbox notification.

`manual_snapshot` tasks: one-shot PyAV keyframe decode, 10 s deadline, so it works for cameras without AI.

### 6.9 Back-pressure, fairness, metrics, modules
- Deficit round robin over tenants then cameras, weight=1. If cycle p95 > 1/fps budget for 10 s, multiply all fps by 0.8 (min 1), recover +0.2 per 30 s. State `degraded` reported. Never drops a camera silently; excess leases are not claimed.
- Metrics: decode_fps, sampled_fps, infer_ms, mailbox_drops, frame_age_ms, reconnects, tracks, episodes, spool_depth.
- `modules/registry.py`: `ModuleManifest{key,name,version,availability,requires_model,config_schema,limitations[]}`. Implemented: `restricted_zone_intrusion`. Planned, not runnable and API returns 409 `module_not_available`: line_crossing, loitering, crowd_density, ppe_helmet, fire_smoke, fall, vehicle_zone, abandoned_object, camera_tamper.

### 6.10 Tests
- **Unit:** `test_kalman_dt_invariance`, `test_tracker_two_crossing_people`, `test_tracker_low_fps_fast_mover`, `test_zone_boundary_hysteresis`, `test_n_of_m_rejects_flicker`, `test_dwell_not_met`, `test_id_switch_single_episode`, `test_cooldown_suppresses`, `test_schedule_overnight_dst`, `test_schedule_24_00`, `test_event_id_deterministic`, `test_reader_eof_backs_off`, `test_ts_uses_base_plus_t`, `test_stale_fence_policy`, `test_spool_replay_idempotent`, `test_planned_module_cannot_run`.
- **Regression** (`-m model`): Intel 3 clips and the CC0 walkway with fixed polygons. Golden JSON {event_count, first trigger ±1 s}, plus a negative test (empty zone → 0 events) and an out-of-schedule test → 0.

No accuracy claim is made beyond these clips. Attribution CC BY 4.0 in `THIRD_PARTY_NOTICES`.

---

## 7. tools/mock-recorder
`tools/mock-recorder/mock_recorder/{app.py,state.py,digest.py,isapi.py,dahua.py,onvif.py,wsdiscovery.py,rtsp_facade.py,publisher.py,fault_api.py,profiles/{hik_dvr16.yml,dahua_nvr8.yml,onvif_generic.yml}}`

| Part | Design |
|---|---|
| Media | MediaMTX loopback 10555, paths `ch{n}_main/_sub`, alwaysAvailableFile. Fallback `publisher.py` (PyAV remux loop) |
| RTSP facade 10554 | Own digest (MD5/SHA-256/stale/Basic-only), vendor URL map (Hik two forms, Dahua query, template), rewrites request URI, Content-Base, RTP-Info and SDP control, passes `$` frames. Counts sessions and credentialed failures per IP |
| ISAPI 10080 | deviceInfo, System/Video/inputs/channels, InputProxy/channels[+status], Streaming/channels[/id], adminAccesses, picture. 401 digest; lock after 7 (admin) / 5 for 1800 s (compressible `time_scale`) |
| Dahua 10081 | magicBox, configManager (ChannelTitle 0-based, Encode, RTSP), snapshot.cgi; wrong password 403; lock 3/1800 |
| ONVIF 10082 | device + media1 + media2, Digest or WSSE-only mode (400+ter:NotAuthorized), clock skew, wrong-host XAddr, shared SourceToken quirk |
| WS-Discovery | responder on configurable port (default 13702 for tests; 3702 optional, may be owned by a Windows service) |
| Fault API 10090 | POST `/faults` {wrong_password, rotate_password, lock, session_limit, stall(ch), rst(ch), latency_ms, redirect, basic_only, offline(ch), codec_h265(ch), b_frames(ch), audio(ch), down}; GET `/counters`; POST `/reset` |

Always labelled `manufacturer="SIMULATED"`, so the registry shows `simulated`.

---

## 8. Sequences and timings

1. **Pairing:** user creates code (tenant+site bound) → edge `/pair/start` (selector lookup by definer fn, HMAC compare, attempts++) → challenge → `/pair/prove` → sas6 on both sides + hostname + IP → user confirms in dashboard → device row active, code consumed, audit → edge poll → token → WS hello → online.
2. **Discovery:** command or Setup UI → WS-Discovery or manual IP → fingerprint → credentials to the edge (local or sealed) → CANARY → device_info → channels → inventory POST → user selects → register → cameras+streams (enabled=false until chosen) → stream_test.
3. **Start stream:** enable → assignment(epoch) + node change row + desired version++ → edge reconcile → ticket_request/grant → DESCRIBE canary → path add → RTSPS ANNOUNCE (hook 401, then 200) → agent sees bytes → status → LiveState streaming.
4. **View:** POST /live/sessions (RBAC, site scope, camera tenant, limit) → ticket + endpoints → WHEP POST → hook → expireAt → frame. Audit `live.view_started`.
5. **Renewal:** see 5. The renewed ticket has the same vs and a new jti; the backend re-checks RBAC, session and grant each time.
6. **Revoke device:** status=revoked → deny(did)+assignment removal committed → NOTIFY hint → sync → kick publisher and readers; WS `revoked`+4403; token endpoint refuses; the edge wipes tickets. Reconnect denied by hook.
7. **Internet outage:** WS drops and forward errors → edge BACKOFF(dst) keeps source, cloud: bytes stop → stalled (10 s) → edge_offline (after 45 s); restored → WS, tickets, forward, streaming. Viewers get a 404 and the offline card, then auto-retry. Footage during the outage is not buffered in the cloud (documented limitation; the recorder keeps its own).
8. **AI event:** frame → detect → track → INSIDE → OpenEvent → event row (RLS tenant from lease) → outbox → dashboard SSE/notification; snapshot PUT; clip job → agent → upload → `clip.ready` update.

| Item | Value | Item | Value |
|---|---|---|---|
| Heartbeat / offline | 15 s / 45 s | WS ping/timeout | 20/20 s |
| Device token / assertion | 600 s / 60 s | Pair code / poll | 15 min / 2 s |
| Publish ticket / refresh | 24 h / 12 h+jitter | View ticket / renew | 12 min / −90 s |
| AI ticket | 6 h | Agent sync / status | 20 s long poll / 5 s |
| Node stale / no-bytes | 20 s / 10 s | Reconcile session | 60 s |
| Revoke → media stop target | ≤5 s | Outage recovery target (30 s cut) | ≤20 s after restore |
| RTSP connect/read | 5/8 s | Stall | 10 s |
| LAN/cloud backoff cap | 120/60 s | Auth retry | 2100 s |
| Lease TTL/renew | 30/10 s | Clip ready target | trigger+post+15 s |
| Desired → streaming target | ≤15 s | Event → dashboard target | ≤5 s after confirm |

Targets are acceptance numbers to measure, not claims.

### DB needed from the backend lens
`media_node, media_node_change(node_id, seq, kind, payload)`, `media_denylist(kind,value,until)`, `stream_assignment`, `stream_runtime`, `stream_state_history`, `stream_sessions`, `edge_session(epoch,gateway)`, `device_shadow`, `edge_command`, `edge_pairing_tokens(selector, verifier_hmac, attempts, …)`, `edge_pairings`, `edge_jti` (unlogged), `recorder_channels`, `camera_lease(camera_id, tenant_id, owner, fence, fence_started_at, expires_at)`, `ai_tasks`, `clip jobs`. Cross-tenant claims (`ai.claim_leases`, `media.node_sync`, `authn.device_lookup`, `authn.pairing_claim`) are definer functions; all other writes are tenant-scoped.

---

## 9. Local integration plan (`tests/e2e_stack/`, pytest, headless)
`conftest.py` `Stack` fixture: Postgres (portable), backend, agent+MediaMTX, shaper, mock recorder, edge (`run --console`, temp DATA_DIR), optional AI worker. Random ports, log capture, teardown via Job Object. Markers: `media`, `ai`, `browser`, `slow`. Binaries verified by sha256 in `tools/binaries/manifest.json`.

| PoC | Test | Profile |
|---|---|---|
| 2 | test_two_channels_selected_only (14 others never opened; facade session count==2) | B |
| 4 | test_pairing_binds_tenant_site; reuse, expiry, 5 wrong burns, wrong-tenant confirm denied | B |
| 5 | test_ws_discovery_unicast_and_manual_ip | B |
| 6 | test_recorder_auth_ok / wrong_password_single_attempt / circuit_survives_restart / no_plaintext_on_disk_or_logs (greps data dir, logs, DB dump, process argv) | B |
| 7 | test_enumerate_hikvision/dahua/onvif (offsets, 0-based, SourceToken) | B |
| 8 | test_rtsp_acquisition_bytes; six-status matrix via faults | B |
| 9 | test_forward_rtsps_tcp_only, wrong_fingerprint_refused, forged/expired/other-path ticket refused | B |
| 10 | test_cloud_ingest_state_streaming_by_bytes; false-green test (path online, bytes stopped → stalled) | B |
| 11 | test_hls_playback_headless (httpx Bearer → PyAV decode ≥10 frames); test_whep_msedge (harness page, framesDecoded>30, renewal with no >1 s freeze, expiry closes) | B / D |
| 12-15 | test_intrusion_end_to_end: event, 2 JPEGs decode, clip MP4 probe contains trigger, partial-clip case | C |
| 16 | test_notification_delivered_to_dashboard_channel (API/SSE); Playwright toast | C / D |
| 17 | test_uplink_blackhole_30s_recovers, cloud_restart, backend_restart_spool_replay | B |
| 18 | test_media_tenant_isolation: tenant B ticket on A path, B device publish to A, B lists A sessions, A's clip URL from B, AI event for a foreign camera → all denied | B |
| 19 | test_revoke_stops_media_and_ws ≤5 s, reconnect denied, token denied | B |
| 20 | test_offline_status_clear: kill edge → edge_offline ≤50 s, node kill → unknown, never streaming | B |
| – | test_clock_skew_300s_pairing_works, test_agent_restart_keeps_viewers_safe, test_denylist_persisted | B |

Each run writes `docs/evidence/e2e/<date>.json` (timings, versions, RSS). Profile C and D run alone because of RAM.

**AWAITING VALIDATION**

| Item | Needs |
|---|---|
| 1, 2, 6, 7, 8 on real DVR/NVR; vendor lockout numbers, SDP/RTCP quirks, session limits, SHA-256 digest | hardware |
| 3 24×7 edge PC; service install, virtual account DPAPI across reboot, installer, signing, updater | admin + PC + cert |
| 5 real multicast discovery through Windows Firewall/VLANs | LAN |
| 11 separate network playback, ICE-UDP/TCP through NAT, public CA cert, 443 ingest, TLS-inspecting proxies | server + domain |
| 9 at real WAN loss/RTT; 17 with real ISP cuts | site |
| Safari/iOS, Firefox, H.265 | devices |
| ffmpeg verified TLS, GPU backends, Linux service, docker compose | CI/server |
| Detection accuracy at night, IR, distance, overhead | site footage |
| >8 streams per edge, multi-node migration | load lab |

### Build order
1. contracts + vectors
2. mock recorder + fixtures + shaper
3. edge rtsp/canary/adapters/circuit (unit)
4. Spike S0-S16 and ADR-forward
5. agent hook + config
6. pairing + WS + reconciler
7. supervisor + E2E B
8. player + harness
9. detector benchmark → AI engine
10. clips/snapshots
11. chaos, isolation and revocation suites, then packaging scripts

### Critical Files for Implementation
- D:\AI Vision\packages\contracts\src\aivision_contracts\edge\messages.py
- D:\AI Vision\edge-connector\app\media\stream_supervisor.py
- D:\AI Vision\edge-connector\app\rtsp\canary.py
- D:\AI Vision\media\agent\app\hook.py
- D:\AI Vision\ai-engine\app\rules\engine.py
