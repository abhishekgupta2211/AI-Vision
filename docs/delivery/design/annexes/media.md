# Archived gap-closure annex: media

> Superseded where docs/DECISIONS_LOG.md differs.


# MEDIA annex: streaming, recording, evidence (brief B 8, 9, 16)

Nothing has been executed. **Read today:** MediaMTX v1.21.4 source (`recorder/*`, `recordcleaner`, `playback/*`, `core/path*.go`, `openapi.yaml`, docs 25-rtsp), AWS price-list API (published 2026-11-21), R2 and B2 pricing pages.

Source facts the design depends on:

| Id | Fact |
|---|---|
| Fa | A recorded fMP4 file is self-contained: `ftyp+moov+(moof+mdat per ≥1 s part)`. `moov/udta/mtxi` carries StreamID, SegmentNumber, DTS, NTP. tfdt restarts at 0 in each file. `mvhd.duration` is written only on close (0 = torn file). |
| Fb | Files start on a keyframe and end at the first keyframe ≥ `recordSegmentDuration`. Parts are **not** keyframe-aligned. |
| Fc | `Record*` fields are hot-updatable. An explicit path conf added over a live regex path is hot-reloaded if only Record*/Forward differ. A toggle restarts the recorder (new StreamID). |
| Fd | The cleaner deletes by age only, uploaded or not. |
| Fe | `/get` stops silently at the first non-concatenable file. Drift >5 s resets the recorder. |
| Ff | The RTSP(S) listener auto-accepts RTSP-over-WebSocket and RTSP-over-HTTP tunnels. |
| Fg | The API gives RTP lost/jitter per RTSP session, framesInError per path, framesDiscarded per WebRTC session. It gives no fps. |

## 1. Three planes

| | Control | Media | Playback (live) | Playback (recorded) |
|---|---|---|---|---|
| Host | `api.` 443 | `ingest-{node}.` 443 (dev 8322) | `media-{node}.` 443 + UDP/TCP 8189 | `app.` + object store |
| Protocol | WSS `edge.v1.json` | RTSPS/TCP, one connection per stream | WHEP, then LL-HLS | HLS VOD (fMP4), MP4 |
| Auth | ES256 device token 600 s | publish ticket 24 h + assignment epoch | view ticket 12 min, `expireAt` | browser session + playback session + 60 s signed object URL |
| Owner | gateway | edge pump, MediaMTX, agent hook | agent + player | API + object store |

| Plane down | Effect |
|---|---|
| Control | Video continues; new publishes allowed while agent sync ≤900 s |
| Agent | New sessions fail closed; existing continue |
| Backend/DB | Existing viewers run until ticket expiry |
| Object store | Live unaffected; clips retry; recordings spool 24 h |
| AI | Live unaffected |

The customer NVR keeps recording locally in every case.

## 2. End-to-end flow (targets to measure, not claims)

1. Enable forwarding → assignment(epoch, node) → desired++ → edge DESCRIBE canary → path add → RTSPS ANNOUNCE → hook 401 then 200 → bytes → `live`. Target ≤15 s.
2. Viewer POST → RBAC + scope + plan + node capacity → ticket → WHEP → hook `expireAt` → first frame. Target p95 ≤3 s at GOP ≤2 s.
3. AI worker reads private RTSP 8554 with an `ai` ticket. It never uses a second recorder session.
4. Event → snapshot PUT (AI worker) → clip claim (agent) → object store → SSE.
5. Revoke → kick ≤5 s. Cut link 30 s → live again ≤20 s.

## 3. Protocol decision matrix

| # | Network | Transport | Fallback | Built |
|---|---|---|---|---|
| N1 | Outbound TCP 443 open, NAT/CGNAT/4G | RTSPS/TCP direct | edge FFmpeg pump | **P4 core**; L1 here, L3 P9 |
| N2 | Explicit proxy, CONNECT allowed | **Edge relay**: loopback TLS listener (per-start self-signed cert, pinned with `destFingerprint`) → HTTP CONNECT → TLS to ingest, chain and host verified in Python | N3 | P8 (simulated proxy), L3 P9 |
| N3 | Proxy with TLS inspection | Same relay, RTSP-in-WebSocket (`wss`, subprotocol `rtsp.onvif.org`) using Ff. Corporate CA only if imported in Setup UI, with a warning that the proxy operator can see video | none: status `network_unreachable/proxy_inspection` | spike F18 P8; build P9 |
| N4 | Goodput <1.5× bitrate, or forward teardown ≥3/10 min | (1) nearest-region ingest, (2) sub profile / lower bitrate, (3) SRT caller UDP 8890, explicit path, passphrase, AES-256, latency = max(4×RTT, 500 ms) | snapshot-only mode DEFERRED(P11) | SRT DEFERRED(P9 spike, P11). Hook denies `srt` until a stream has `srt_enabled` |
| N5 | WHIP ingest | Rejected: needs ICE, no benefit for recorder H.264 | – | UNAVAILABLE |
| N6 | Private link / VPN tenant | WireGuard per site | – | DEFERRED(P11) |
| V1–V4 | Viewer | WHEP UDP 8189 → ICE-TCP 8189 → LL-HLS 443 → TURNS 443 only if >5 % of sessions fall to HLS | error card | V1–V3 P4; V4 DEFERRED(P11) |

`transport` is stored per stream session and shown in Health.

## 4. Codec policy (`streams.support`, decided by canary; rechecked by agent)

| Input | Live | AI | Record/clip | v1 status |
|---|---|---|---|---|
| H.264, no B, GOP ≤2 s | yes | yes | yes | ok |
| GOP 2–4 s | yes | yes | yes | ok + warning |
| GOP 4–10 s (smart codec) | slow start | yes | pre-roll up to one GOP longer | `degraded(long_gop)` |
| GOP >10 s | no | no | no | unsupported(long_gop) |
| H.264 + B-frames | WHEP errors | yes | yes | unsupported(b_frames), one rule everywhere |
| H.265 | not universal | yes | HEVC browsers only | unsupported_codec. `codec_policy=record_ai_only` HARDWARE-DEPENDENT(P9); on-demand GPU transcode DEFERRED(P11) |
| MJPEG, MPEG-4, encrypted stream | no | no | no | unsupported |
| Audio | stripped by FFmpeg pump, or agent kicks | – | never stored | `allow` UNAVAILABLE (needs separate legal consent) |
| SPS change mid-stream | in-band | reader reopens | new run, discontinuity | handled |

## 5. Node and agent

- **Node states:** `registering → active ⇄ draining → down → retired`. Fresh ≤20 s. `down` at >60 s **and** edge forwards to it failing; otherwise only `unknown`.
- **Placement:** region = tenant media_region; state active; projected ingest <70 % of capacity; disk free >20 %; least loaded; sticky. A move = epoch+1. The old node denies the stale epoch.
- **Drain:** no new assignments; moves ≤5 streams/s.
- **Viewer admission:** node egress ≥85 % → 409 `media_capacity`; plan limit → 409 `entitlement_exceeded`; ≤16 tiles/browser; ≤2 sessions per `vs`; maxReaders 64/path.
- **New agent modules:** `pathconf.py` (record flags), `quality.py`, `recording/{watcher,uploader,windows,journal}.py`, `exports.py`, `fmp4.py` (pure-Python parse, concat, frag index). Agent stays DB-less and holds **no object-store credentials** (per-object signed URLs only).
- **Recording flag:** `pathDefaults.record: false`. Agent adds an explicit conf `{record:true, recordDeleteAfter: 1h | 24h}` only when sync says `rec.mode = buffer | continuous`. Spike F17 proves no publisher drop and measures 300 adds. If it fails: `record:true` globally (old design).
- **Sync addition per assignment:** `"rec":{"mode":"off|buffer|continuous","windows":[["2026-11-25T18:30:00Z","…"]],"spool_h":24,"cfg_ver":7}`, 24 h ahead.

## 6. Quality and viewers

Agent 5 s sample → `stream_runtime`; 5-min rollup → `stream_stats_5m` (14 d; also the source of ingest/egress meters, replacing the cut usage_events).

- **fps source order:** AI decode → segment sample count → viewer → canary, always labelled with its source.
- **poor:** kbps <25 % of probe, ≥3 interruptions/10 min, RTP loss >2 %/60 s, or edge out <0.9× edge in for 60 s.
- **fair:** loss >0.2 % or gap >2×GOP. **good:** otherwise. Poor feeds `degraded(low_bitrate|flapping|packet_loss|uplink_congested|long_gop)`.
- **Viewer QoE:** beacon every 30 s; only aggregates kept on `viewer_sessions.qoe {startup_ms, transport, stalls, frozen_ms, fps, loss_pct, rtt_ms, ladder_steps}`.

## 7. Validation plan

| Topic | Method | Pass | Level here |
|---|---|---|---|
| Latency | `latency` sim channel encodes epoch-ms bit blocks; player reads them in requestVideoFrameCallback | WHEP p95 ≤1.5 s, LL-HLS p95 ≤6 s at GOP 2 s | L1 yes; WAN L3 |
| Throttle | shaper 1.5/1.0/0.7/0.5× bitrate | 0 teardowns at 1.5×; recover ≤15 s | L1 |
| Interruption | blackhole 5/30/120 s, RST, half-open, node/agent/API kill | recover ≤15–20 s, no stuck forward | L1 |
| Packet loss | netem 0.1/1/3 % at 50/150/250 ms RTT | goodput table → N4 thresholds | no: Linux VM, P9 |
| Firewall/proxy | simulated CONNECT proxy; 443-only | N2 plays, TLS verified | L1; inspection L3 |
| Viewers | 6 WHEP tiles + 20 RTSP readers; limits | no publisher impact; 21st denied when cap=20 | L1; 500/node L4 |
| Codec | H.265, B-frame, audio, long-GOP fixtures | exact statuses | L1; vendors L2 |

## 8. Recording

### A. Local NVR
Adapters are **read-only** (test enumerates HTTP verbs; no config writes). UI may show only `recorders.local_recording {disk_state, capacity_gb, oldest_at, newest_at, schedule_mode, source, checked_at}`, labelled "Reported by recorder, read-only". When unknown: "Not reported by this recorder". Never "NVR is recording" and no controls. Built P9 (HARDWARE-DEPENDENT).

**Historical NVR playback SPI (DEFERRED: validate P9, build P10+; no route or command exists until then):**
```python
class HistoricalPlayback(Protocol):
  async def capabilities(t,c)->PlaybackCaps      # search, replay, max_sessions, clock utc|local|unknown
  async def search(t,c,ch,start,end)->list[RecordedSpan]
  async def replay(t,c,ch,start,end)->list[RtspCandidate]  # uri_nocred, headers, range
```

| Adapter | Search | Replay | Unproven |
|---|---|---|---|
| ONVIF Profile G | Recording Search service | GetReplayUri, RTSP `Require: onvif-replay`, `Range: clock=` | MediaMTX can send a clock Range, not Require, so an edge-native client is needed |
| Hikvision | ISAPI ContentMgmt search | `/Streaming/tracks/{ch}01?starttime=` (not found in the vendor page checked earlier) | path, timezone, session limits |
| Dahua | mediaFileFind.cgi | `/cam/playback?…starttime=` (community knowledge) | all |

Future flow: command `playback.open` → one replay session per recorder, ≤300 s → path class `t/…/p/…` (record off) → normal ticketed player. Outage backfill from NVR uses the same SPI: DEFERRED(P11).

### B. Event clips (P7)
- **Window:** `[max(started−pre, triggered−30 s), triggered+post]`, ≤60 s, pre 5 / post 15. Claimable at `triggered+post+4 s`. Deadline `triggered+55 min`.
- **Steps:** `/list` → `/get` → probe duration and tracks → sha256 → signed PUT → HEAD size check → `ready`. Short or split → `partial` with `gaps[]`. Audio track → `failed(audio_policy)`. Lease 120 s, 3 attempts.
- **Node loss:** claims are node-bound. Node down >5 min → rebuild from cloud segments if continuous recording covers the window (`source='recording'`, any agent), else `failed(node_lost)`. The snapshot survives (uploaded by the AI worker). Open part loss ≤1 s (Fa).
- **Move mid-window:** node at trigger time is used → `partial`.
- Buffer is on only if an active AI config has `params.evidence_mode='snapshot_clip'` or recording is on. On disable, revoke or removal the agent deletes segments.

### C. Continuous cloud recording (P10, OFF by default, per camera)

| Segmenter option | Verdict |
|---|---|
| MediaMTX fMP4 60 s files + agent uploader | **Chosen**: no extra reader, CPU or auth path; same buffer as clips |
| Separate FFmpeg/PyAV recorder | Rejected: second reader and process per camera, same upstream failure domain |
| Write directly to mounted bucket | Rejected: partial writes, credentials on node |
| Edge store-and-forward | DEFERRED(P11): only option that survives WAN outages |

Recorded profile = the forwarded profile (default sub). UI states this. Main-while-sub needs a second forward: DEFERRED(P11).

- **Uploader:** scan configured paths every 5 s → closed file (`mvhd.duration>0`, or torn and idle 30 s) → parse init_len, run_id, seq, NTP, codec, `frag_index` (parts whose first sample is sync, merged to ≥4 s) → window filter → sha256 → `upload-slots` (batch ≤32, idempotent on stream+run+seq) → PUT (clips first, ≤8 parallel) → `complete`. Journal in SQLite. Files are stored byte-identical.
- **Durability (estimate):** normal exposure = open file (≤60 s + GOP) + lag (target p95 ≤90 s from file close). During a store outage = outage length, up to 24 h spool on a persistent volume.
- **Disk guard:** <15 % free → spool 6 h; <10 % → no new assignments.
- **Clock:** gateway receive time (NTP on nodes), shown to users.
- **Gaps:** contiguous iff same run and seq+1, or ≤1.5 s. Reason from status_transitions, else `node_lost | upload_lost | clock_reset | unknown`. Schedule-off is not a gap.
- **Schedule:** AI schedule JSON, site timezone, rounded outward to whole files (≤60 s extra).
- **Status (first match):** off, blocked_billing, blocked_plan, blocked_consent, blocked_quota, unsupported, scheduled_off, interrupted(camera status), unknown, degraded(no_segments >180 s | upload_backlog >600 s | gaps <98 %/h), recording.
- **Retention:** `min(channel ?? site ?? tenant, plan cap, retention_caps[country])`, ≥1 day. Caps ship **empty** until legal review. Shortening takes effect after 24 h with a deletion preview. `recordings.expire` every 10 min, 1000 keys/batch; bucket lifecycle (max+7 d) is the safety net.
- **Quota `recording.storage_gb`:** warn 80/95 %. At 100 %: `delete_oldest` (never below 24 h) or `stop_new`; hard stop 110 %. Evidence has its own quota and upload priority.
- **Billing:** active/past_due/grace record. `restricted`: new recording stops after 72 h and two notices; playback and export stay. Local NVR never touched. Downgrade: tenant picks cameras; default keeps earliest-enabled N; excess → blocked_plan, footage kept until min(retention, 30 d).
- **Consent:** `consent_records` C1 event evidence, C2 continuous recording (per site: signage and legal basis confirmed, text version + hash), C3 support, C4 audio (unavailable). Withdrawal stops recording ≤60 s.
- **Playback:** playback session ≤2 h window → VOD playlist with, per file, `EXT-X-DISCONTINUITY`, `PROGRAM-DATE-TIME`, `EXT-X-MAP` BYTERANGE, `EXT-X-BYTERANGE` fragments → `seg/{id}.mp4` rechecks cookie, scope, window and revocation → 302 to a 60 s signed URL (fs: Range stream). Fallback if hls.js fails on per-file discontinuity: size-preserving tfdt rebase from mtxi.DTS before hashing.
- **Search:** timeline ≤24 h, month calendar, events with `has_recording`. Object/attribute search DEFERRED.
- **Preserve:** "Save clip" ≤300 s creates a `video_clips` row (`source=recording`). No legal hold (still cut).
- **Export:** ≤60 min MP4 per run + manifest + Ed25519 signature, ZIP, 7 d, executed by an agent.

## 9. Evidence

- **Buckets** per class and region: evidence, recordings, exports. Keys: `t/{tid26}/ev/{yyyy}/{mm}/{rand26}.{jpg|mp4}`, `t/{tid26}/rec/{cid26}/{yyyy}/{mm}/{dd}/{HH}/{start_ms}_{rand6}.mp4`, `t/{tid26}/exp/{id26}.zip`. Server chooses every key. fs dev = `{FS_ROOT}/{bucket}/{key}`.
- **Lifecycle:** requested → uploading/extracting → ready|partial|failed → deleting → deleted (metadata tombstone 90 d).
- **Integrity:** sha256 at capture, written into the hash-chained audit at `ready`; HEAD size on complete; 1 % daily re-hash; mismatch → `integrity='mismatch'` + alert. No legal-admissibility claim.
- **Access:** preview inline, download = attachment permission; URL TTL 5 min; fs tokens session-bound; S3 URLs not session-bound (documented). Thumbs: `access-batch` ≤100, one audit row. Headers `nosniff`, `CSP: sandbox`.
- **Cross-tenant:** RLS + composite FK + tenant-prefix assert in ObjectStore + scope repository + agent gets per-object URLs + random keys + 404 on foreign ids.
- **fs vs S3:** same Protocol and contract test (moto). S3 adds SSE, versioning (delete all versions), CORS GET/Range for the app origin, abort-multipart 1 d.

## 10. Storage and cost

`GB/day = kbps × 0.0108 × hours/24 × 1.01` (container overhead <1 %, estimate; table omits it). Buffer disk = `kbps × 0.00045 GB/h`. Clip MB = `kbps × s / 8000`.

| kbps | GB/day | 7 d | 30 d | Buffer 1 h | Spool 24 h |
|---|---|---|---|---|---|
| 300 | 3.24 | 22.7 | 97.2 | 0.14 | 3.2 |
| 512 | 5.53 | 38.7 | 165.9 | 0.23 | 5.5 |
| 800 | 8.64 | 60.5 | 259 | 0.36 | 8.6 |
| 1000 | 10.8 | 75.6 | 324 | 0.45 | 10.8 |
| 2000 | 21.6 | 151 | 648 | 0.90 | 21.6 |
| 4000 | 43.2 | 302 | 1296 | 1.80 | 43.2 |

Month cost per camera = `GB × $/GB-mo + 43 200 PUT + egress`. 512 kbps, 30 d, list prices, steady state, computed: S3 Mumbai $0.025 → $4.15 + $0.22; Frankfurt $0.0245 → $4.06 + $0.23; R2 $0.015 → $2.49 + $0.19; B2 $6.95/TB → $1.15. Playback 1 h/day: 6.9 GB → $0.76 (S3 Mumbai $0.1093/GB), R2 $0. Excludes node, transfer and tax.

Index: 1440 rows/camera-day ≈0.3 KB each (estimate). 400 cameras × 30 d = 17.3 M rows ≈5.5 GB. At 30 M rows compact to hourly manifests (P11). Event ≈1.5 MB (20 s clip + 3 images at 512 kbps, estimate).

## 11. UI
`/live`, `/cameras/[id]` tabs Live, **Playback**, **Recording**, AI, Health; `/playback`; `/evidence`; `/exports`; `/settings/{recording,retention,consents}`. Admin `/media-nodes`, `/storage`, `/retention-caps`. Components: `TimelineBar` (spans, gaps by reason, event ticks, pending zone), `RecordedPlayer`, `RecordingConfigForm` (estimate must be acknowledged), `QualityChart`, `EvidenceViewer`, `ExportDialog`. Before P10 the Recording tab shows "Planned" with no controls.

### Critical Files for Implementation
- D:\AI Vision\media\agent\src\aivision_media_agent\hook.py
- D:\AI Vision\media\agent\src\aivision_media_agent\fmp4.py
- D:\AI Vision\media\config\mediamtx.cloud.yml.tmpl
- D:\AI Vision\backend\src\aivision_backend\infra\objectstore\base.py
- D:\AI Vision\contracts\src\aivision_contracts\media\agent_api.py
