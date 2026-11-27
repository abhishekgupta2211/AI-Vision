# Media streaming design

> **Status: DESIGN.** Generated on 2026-11-26 from the reviewed blueprint v2. Nothing described here is implemented or tested yet; every capability is PLANNED, SIMULATED-ONLY, HARDWARE-DEPENDENT, PROVIDER-DEPENDENT, CLOUD-DEPENDENT, DEFERRED or UNAVAILABLE until its named test passes.
> Phase(s): P4, P8, P9. Where this document and [DECISIONS_LOG.md](DECISIONS_LOG.md) differ, the decision log wins (D-001).

## Contents

1. Design
2. Gap rows closed by this design
3. API operations
4. Data model
5. Acceptance rows
6. Decisions referenced

## 1. Design

**Status.** Design only. P4 core (G4-core): RTSPS ingest, tickets, WHEP on 2 channels, kill-link recovery, revoke kick, wrong-tenant ticket denied. G4-full: LL-HLS, 1/4/9/16 grid, quality stats, placement budgets. P7: event clips. P10: continuous recording, with no stub routes or controls before. Historical NVR playback: SPI designed, no route until per-model L2 evidence. Latency figures are unmeasured targets.

**Path and targets.** Recorder -> edge (RTSP on LAN) -> edge pump -> RTSPS over TCP 443 -> MediaMTX 1.21.4 node -> WHEP, then LL-HLS, to the browser; the AI worker reads the same path over private RTSP. Enable to live <= 15 s; first frame p95 <= 4 s loopback, <= 6 s remote; WHEP p95 <= 1.5 s at GOP <= 2 s; live again <= 30 s after link restore (gate); revoke to kick <= 5 s with a synced agent.

**Protocol matrix**

| Case | Transport | Phase |
|---|---|---|
| N1 outbound 443 open, NAT, CGNAT, 4G | RTSPS/TCP direct: native forward with fingerprint from signed desired state, or MediaRelay (P8, F18); the FFmpeg pump only as the loopback fallback (ADR 0004, owner decision C-1) | P4 core |
| N2 explicit proxy | MediaRelay: CONNECT, then TLS verified with bundled roots and host check | P8 simulated (F20), L3 P9 |
| N3 TLS-inspecting proxy | MediaRelay RTSP-in-WSS after the local Accept switch | spike F21 P8, build P9 |
| N4 low or lossy uplink | uplink check, lower sub-stream bitrate; SRT only after P9 data | P5-full; SRT DEFERRED |
| N5 WHIP ingest | none | UNAVAILABLE |
| Viewer | WHEP UDP 8189, then ICE-TCP 8189, then LL-HLS 443; TURNS only if > 5 % fall to HLS | P4 core, HLS G4-full, TURNS DEFERRED(P11b) |

**Codec policy (D-141, D-142)**

| Input | Status |
|---|---|
| H.264 without B-frames, GOP <= 2 s | ok (2-4 s: ok + warning) |
| GOP 4-10 s, 10.0 s included | degraded(long_gop), slower start |
| GOP > 10 s, B-frames, H.265, MJPEG, encrypted | unsupported; H.265 record_ai_only P9, GPU transcode P11b |
| Audio | never forwarded or stored; FFmpeg strips it, else unsupported(audio_present) |

The cloud agent probes 4 s of loopback RTSP (pure-Python NAL parser) on each new publish, codec or size change, and after 2 player codec errors.

**Tickets and admission.** ES256 mt+jwt, aud media, node-bound, header only: publish 24 h, view and support 12 min, ai 6 h (D-149). Hook p50 <= 3 ms, p99 <= 10 ms. The agent pins the first client IP per viewer session for life; 2 media sessions per viewer session; 64 readers per path. Placement checks publishers, readers (WHEP + HLS + AI), ingress, egress and disk at 70 %, reserving a reader when AI is on (D-146). Player join and renew timeout = max(8 s, gop_ms + 3 s) (D-236). Bitrate guard: worst streams only go unsupported(bitrate) above 8,000 kbps or node ingress > 90 % (D-234).

```mermaid
sequenceDiagram
  participant E as Edge pump
  participant M as MediaMTX node
  participant A as Media agent
  participant C as Cloud API
  participant W as AI worker
  participant O as Object store
  participant B as Browser
  C->>E: desired state over WSS, forward on, ingest host, epoch
  E->>M: RTSPS publish with 24 h ticket
  M->>A: auth hook
  A-->>M: allow, ticket epoch and node match
  B->>C: POST viewer-sessions
  C-->>B: view ticket 12 min, whep_url, gop_ms
  B->>M: WHEP offer, ticket in header
  M-->>B: answer, then video
  W->>M: private RTSP read, ai ticket
  W->>C: event with lease token and fence
  W->>C: evidence slot for snapshot
  W->>O: single PUT with sha256 checksum
  Note over A,C: clip claimable at trigger + post + 4 s
  A->>C: clips/claim, lease 120 s
  A->>M: cut window from 60 min buffer
  A->>O: PUT clip through evidence slot
  A->>C: complete, store checksum equals declared sha256
  C-->>B: SSE hint, evidence ready
```

**Three recording capabilities**

| Capability | Design | Phase |
|---|---|---|
| A. Local DVR/NVR recording | the customer recorder keeps managing it; adapters read-only; UI shows only "Reported by recorder" facts or "Not reported", never a control | facts P9, HARDWARE-DEPENDENT |
| B. Event clips | rolling buffer in the media node, cut per event, stored in object storage | P7 |
| C. Continuous cloud recording | optional, per camera, off by default, priced, quota-bound | P10 |

**B. Event clips.** pathDefaults.record=false; the agent hot-adds record:true paths only for buffer or continuous cameras and re-adds them within 10 s after a MediaMTX restart (F17, first task of WP 7.5; fallback record:true + purge + disclosure). Buffer 60 min. Window [max(start - pre, trigger - 30 s), trigger + post], max 60 s, pre 5 s, post 15 s. claim_deadline = triggered_at + buffer_min - 5 min (min 4 min), then buffer_expired; lease 120 s x 3; node-bound. Short or split = partial with gaps.

**C. Continuous recording (P10 design).** MediaMTX writes 60 s fMP4 files; the agent uploads them byte-identical through per-object signed URLs; spool 24 h; one row per file UNIQUE(stream, run, seq). Playback session window <= 2 h; HLS VOD with byte ranges and one discontinuity per file; each segment rechecks session, scope and window, then redirects to a 60 s URL. Quota: delete_oldest (never below 24 h) or stop_new, hard stop 110 %. Per-site consent. 512 kbps = 5.53 GB/day.

**Evidence.** Buckets per class and region; random server-chosen keys under the tenant prefix, asserted by ObjectStore. Single-use slot: PUT with x-amz-checksum-sha256, exact length, If-None-Match:* (D-155); 1 % daily re-hash. URLs live 5 min; S3 URLs are not session-bound (documented residual). Consent event_evidence gates snapshots and clips (D-070). Retention = min(configured, plan cap, country cap). Exports only by the backend worker, ES256 JWS manifest (D-068). No legal hold, no legal-admissibility claim.

## 2. Gap rows closed by this design (10)

Brief-B sections: 8. Full matrix: [GAP_MATRIX.md](delivery/GAP_MATRIX.md).

#### MEDIA-B8-01+B8-02+B8-03: End-to-end CCTV-to-browser flow with separate control, media and playback planes

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P4 core; P6 core (AI path); P10 core (recorded plane) (● core gate of this phase)
- **Capability status:** PLANNED(P4)
- **Gap:** Flow existed as sequences; no per-hop plane contract, isolation tests or recorded-playback plane
- **Solution:** Plane table (host, protocol, auth, owner, failure effect, timing) per hop; separate hosts, credentials, failure domains; agent fails closed (view and ai 120 s, publish 900 s stale); AI reads private RTSP with ai ticket
- **Where (components, DB, API, UI):** edge, MediaMTX, media agent, API, player; app.viewer_sessions.mode; docs/MEDIA_STREAMING_DESIGN.md; camera Health tab
- **Acceptance tests:** MED-01, AC-12 (T-MEDIA-01, T-MEDIA-02, T-MEDIA-03, T-SCL-32)
- **External dependencies and risk:** Public hosts at P9; a shared uplink couples the planes

#### MEDIA-B8-04+B8-13: Media plane: stream authentication, health, reconnection and interruption recovery

- **Status in first plan:** COVERED
- **Phase:** P4 core (● core gate of this phase)
- **Capability status:** PLANNED(P4)
- **Gap:** Transport not recorded per session; a single 60 s backoff could not meet the 30 s recovery gate
- **Solution:** Tickets, epochs and supervisor FSM kept; stream_sessions.transport; backoff by cause (transport cap 8 s plus staggered 0-3 s on network change, denial cap 60 s); recovery <= 30 s after link restore
- **Where (components, DB, API, UI):** edge pump, media agent; app.stream_sessions.transport, status_transitions; POST /internal/v1/media/nodes/{id}/status; Health tab
- **Acceptance tests:** AC-09, AC-17 (T-MEDIA-04, T-MEDIA-05, T-EDGE-59b)
- **External dependencies and risk:** Real ISP cut proof at P9; shared uplink congestion

#### MEDIA-B8-05+B8-06: Browser playback: WebRTC/WHEP, HLS/LL-HLS fallback and playback token renewal

- **Status in first plan:** COVERED
- **Phase:** P4 core (WHEP, renewal); P4 completion (HLS); P9 (remote NAT) (● core gate of this phase)
- **Capability status:** PLANNED(P4); CLOUD-DEPENDENT(P9)
- **Gap:** Fixed 8 s join timeout shorter than the supported GOP
- **Solution:** Ladder UDP > ICE-TCP > LL-HLS; view ticket 12 min, make-before-break renewal from exp - max(90 s, 3x timeout), timeout max(8 s, gop_ms + 3 s); no HLS fallback while bytes flow; RBAC rechecked on renew
- **Where (components, DB, API, UI):** packages/player, MediaMTX, API; app.viewer_sessions; POST /api/v1/cameras/{id}/viewer-sessions, /viewer-sessions/{id}/renew; /live/[id]
- **Acceptance tests:** MED-02, ISO-12 (T-MEDIA-06, T-MEDIA-07, T-MEDIA-08, T-SEC-13)
- **External dependencies and risk:** Remote network for NAT proof; restrictive networks fall back to HLS

#### MEDIA-B8-07: Multiple concurrent viewers

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P4 core (caps); P4 completion (fan-out); P9 (L4-A) (● core gate of this phase)
- **Capability status:** PLANNED(P4); CLOUD-DEPENDENT(P9)
- **Gap:** Per-path and per-ticket caps existed; no node egress admission, reader budget or fan-out test
- **Solution:** maxReaders 64 per path, 2 media sessions per viewer session; placement checks max_readers (WHEP+HLS+AI) and max_egress_kbps at 70 %; 409 media_capacity; plan viewers.concurrent.max; read replicas P11b
- **Where (components, DB, API, UI):** API, media agent; media.media_nodes max_readers, max_egress_kbps; POST /api/v1/cameras/{id}/viewer-sessions; limit error card
- **Acceptance tests:** MED-03, CAP-03 (T-MEDIA-09, T-FE-15, T-SCL-70)
- **External dependencies and risk:** Rented host for L4-A; more viewers of one camera unsupported until read replicas

#### MEDIA-B8-08: Stream quality monitoring

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P4 core (guard); P4 completion (viewer stats); P5 completion (rollup); P8 completion (chart) (● core gate of this phase)
- **Capability status:** PLANNED(P4); PLANNED(P5)
- **Gap:** Live counters only; no history, grade, viewer QoE or bitrate guard
- **Solution:** Agent 5 s samples with kbps_60s and bitrate guard (1.5x estimate for 5 min = degraded; hard 8,000 kbps); stream_stats_5m rollup 14 d; good/fair/poor rules; viewer stats every 30 s (4/min) into qoe aggregates
- **Where (components, DB, API, UI):** media agent quality.py, player stats.ts; media.stream_stats_5m, app.stream_runtime, viewer_sessions.qoe; /viewer-sessions/{id}/stats, /cameras/{id}/stream-quality
- **Acceptance tests:** MED-04 (T-MEDIA-10, T-MEDIA-10b, T-MEDIA-11, T-MEDIA-52, T-FE-17)
- **External dependencies and risk:** None; fps is labelled by source because MediaMTX does not measure it

#### MEDIA-B8-09+B8-10: Keep MediaMTX unless tests show it insufficient; validate RTSPS ingest and authentication

- **Status in first plan:** COVERED
- **Phase:** P4 core; P8 core (leak matrix) (● core gate of this phase)
- **Capability status:** PLANNED(P4)
- **Gap:** Spikes needed for record hot-add and tunnels; hook budget was 50x too loose; per-IP limits too small
- **Solution:** MediaMTX 1.21.4 kept; F0-F16 P4 entry gate; RTSPS TCP 443 only, plain RTSP publishers kicked <= 5 s; hook p99 <= 10 ms; per-IP 300 conn/10 s; F17 hot-add at WP 7.5; F18-F21 per D-015
- **Where (components, DB, API, UI):** MediaMTX, media agent hook, edge pump, HAProxy; GET /internal/v1/media/nodes/{id}/sync; docs/adr pump ADR
- **Acceptance tests:** GOV-01, AC-09, ISO-11 (T-MEDIA-14, T-SEC-27, T-MEDIA-50)
- **External dependencies and risk:** None; MediaMTX is replaced only if spikes fail (pump ADR)

#### MEDIA-B8-11: TCP and firewall compatibility; no single protocol for every network

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P4 completion (N1); P8 completion (N2 spike); P9 (N3); P11b (SRT)
- **Capability status:** SIMULATED-ONLY(P8); CLOUD-DEPENDENT(P9); DEFERRED(P11b)
- **Gap:** Proxy-only and TLS-inspected networks had no design; SRT had no switch rule
- **Solution:** Matrix N1 direct RTSPS 443, N2 CONNECT relay (F20), N3 RTSP-in-WSS (F21 spike P8, build P9), SRT only per stream after P9 data, WHIP ingest UNAVAILABLE; same ticket rules on tunnels
- **Where (components, DB, API, UI):** edge net/relay, media agent hook; app.streams.srt_enabled, stream_sessions.transport; desired-state stream settings; Setup UI Network page
- **Acceptance tests:** NET-04, NET-05 (T-MEDIA-13, T-MEDIA-15, T-EDGE-13)
- **External dependencies and risk:** Corporate proxy and TLS-inspection site; proxies may rewrite WSS headers

#### MEDIA-B8-12: Codec compatibility: H.264, H.265, B-frames, GOP, encrypted streams, audio

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P4 core; P9 (H.265, real recorders) (● core gate of this phase)
- **Capability status:** PLANNED(P4); HARDWARE-DEPENDENT(P9)
- **Gap:** H.264 gate only; no GOP thresholds, B-frame or encryption detection, probe producer or audio rule
- **Solution:** H.264 without B-frames; agent 4 s loopback probe writes gop_ms, has_b_frames, fps; GOP <= 2 s ok, 2-4 warn, 4-10 degraded, > 10 unsupported; 409 codec_unsupported; audio stripped; H.265, encrypted reported
- **Where (components, DB, API, UI):** media agent probe, contracts/media NAL parser, player codec.ts; app.streams gop_ms, has_b_frames, codec_policy; viewer-sessions; codec badges
- **Acceptance tests:** MED-05 (T-MEDIA-16, T-MEDIA-17, T-MEDIA-51, T-SCL-33)
- **External dependencies and risk:** Real recorders and HEVC browsers; record_ai_only and GPU transcode later (P9, P11b)

#### MEDIA-B8-14: Latency and packet-loss validation

- **Status in first plan:** MISSING
- **Phase:** P4 core (L1); P9 (L3) (● core gate of this phase)
- **Capability status:** PLANNED(P4); CLOUD-DEPENDENT(P9)
- **Gap:** No measurement method or pass numbers
- **Solution:** Epoch-ms bit-block channel decoded on a player canvas gives glass-to-glass latency; shaper for rate, latency and rtt250; netem loss matrix on a Linux VM at P9; targets stated only for GOP <= 2 s
- **Where (components, DB, API, UI):** simulators, player harness, shaper; tests/e2e_live harness page
- **Acceptance tests:** MED-06, NET-05 (T-MEDIA-18, T-MEDIA-19, T-SCL-34)
- **External dependencies and risk:** Linux VM with netem and a remote site; loopback numbers are not WAN numbers

#### MEDIA-B8-15: Media node model: placement, capacity, drain and failover

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P4 completion (placement); P8 completion (drain); P11b (multi-node)
- **Capability status:** PLANNED(P4); CLOUD-DEPENDENT(P11b)
- **Gap:** Assignment and epoch existed; placement budgets, drain and down rule undefined
- **Solution:** Node FSM registering/active/draining/down/retired; down only if report > 60 s and edge forwards fail; placement checks 5 budgets at 70 % (rehome 90 %); pending(no_capacity); rehome p95 <= 120 s
- **Where (components, DB, API, UI):** media agent, API assignments job; media.media_nodes, app.stream_assignments; GET,PATCH /admin/v1/media-nodes, /admin/v1/capacity; admin /media
- **Acceptance tests:** MED-07 (T-MEDIA-20, T-SCL-57)
- **External dependencies and risk:** Multi-node cloud; failover proven only in P11b

## 3. API operations (12)

Areas: internal-media, live. ● = core. Full fields are in [API_SPECIFICATION.md](API_SPECIFICATION.md).

| Operation | Permission | Phase | Core | Summary |
|---|---|---|---|---|
| `PUT /internal/v1/evidence/uploads/{token}` | one-time token | P6 | ● | fs provider target for evidence slots: exclusive create plus hash on write (S3 uses checksum-bound conditional PUT) |
| `POST /internal/v1/media/clips/claim` | @service media_agent | P7 |  | Claim own-node buffer clips (recording source P10); lease only, upload via /internal/v1/evidence/slots |
| `POST /internal/v1/media/clips/{clip_id}/{complete\|fail}` | @service + lease (clip) | P7 |  | Finish or fail with lease; store checksum must equal declared sha256 |
| `POST /internal/v1/media/nodes/register` | @service media_agent | P4 | ● | Agent registration; region and az come from the service account (body value ignored) |
| `POST /internal/v1/media/nodes/{node_id}/status` | @service media_agent | P4 | ● | 5 s report; written on change or 60 s |
| `GET /internal/v1/media/nodes/{node_id}/sync` | @service media_agent | P4 | ● | Full snapshot long poll |
| `POST /internal/v1/media/recordings/complete` | @service media_agent | P10 |  | Batch completion, HEAD check, meters |
| `POST /internal/v1/media/recordings/upload-slots` | @service media_agent | P10 |  | Idempotent segment PUT slots |
| `POST /api/v1/cameras/{camera_id}/viewer-sessions` | live.view | P4 | ● | Open live view (also after client IP change) |
| `DELETE /api/v1/viewer-sessions/{viewer_session_id}` | live.view (owner) | P4 | ● | End and kick readers |
| `POST /api/v1/viewer-sessions/{viewer_session_id}/renew` | live.view (owner) | P4 | ● | New ticket; permission, scope, profile rechecked; extends idle |
| `POST /api/v1/viewer-sessions/{viewer_session_id}/stats` | live.view (owner) | P4 |  | QoE sample every 30 s; aggregates kept |

## 4. Data model (8 tables)

Full columns, keys and policies are in [DATABASE_SCHEMA.md](DATABASE_SCHEMA.md).

| Table | Migration | Phase | Purpose | RLS / erasure |
|---|---|---|---|---|
| `app.stream_assignments` | 0009 | P4 core; rec_mode used P7 | Where a stream publishes; the only stream epoch | T+D +E |
| `app.stream_runtime` | 0009 | P4 core | Latest cloud-measured stream facts | TR+D +E |
| `app.stream_sessions` | 0009 | P4 core | Publish session history; proves node ownership | TR+D +E |
| `app.streams` | 0008 | P3 core | Profile of a camera and its stable media path | T+D(SELECT, named columns) +E |
| `app.viewer_sessions` | 0009; 0019 FK | P4 core; playback use P10 | Live and recorded playback sessions; single revocation path | T+D +E |
| `media.media_nodes` | 0009 | P4 core; drain P8 | Media node, placement budget and drain state | G (worker column UPDATE; platform UPDATE state and budgets) |
| `media.revocations` | 0009 | P4 core | Denylist feed for agents | D; erasure delete via purge_step |
| `media.stream_stats_5m` | 0014 | P5 completion | Only media statistics table; quality history and metering source | T (api SELECT grant, worker DML) +E |

## 5. Acceptance rows (9)

| Id | Title | Phase | Level | Here (stand-in) | Best status here | Pass criterion | Evidence artefact | Covers |
|---|---|---|---|---|---|---|---|---|
| MED-01 | Plane separation | P4 core | L1 fault | yes. Stand-in: process kills | PASS-SIMULATED | Kill gateway, agent, API, object store in turn: behaviour equals the plane table, no false live; WS blocked 5 min: frames keep arriving, also on an audio channel (FFmpeg -an -c copy to loopback ch_x_v, no ticket in argv) with a 30 s uplink cut, live <=30 s; media blocked: heartbeat and commands work; FFmpeg RSS recorded for D-129 tiers | kill matrix | T-MEDIA-02, T-EDGE-59, T-EDGE-59b, T-SCL-32; B5, B8 |
| MED-02 | WHEP, HLS fallback and ticket renewal | P4 core WHEP; HLS G4-full | L1 e2e-live | yes. Stand-in: port blocking on loopback | PASS-SIMULATED | UDP blocked to ICE-TCP (G4-core); both blocked to LL-HLS (G4-full), exact error kinds; join and renew timeout max(8 s, gop_ms + 3 s), renewal from exp - max(90 s, 3 x timeout); at GOP 6 s and 10 s renewal freeze <=1 s and no HLS fallback while ICE is connected and bytes flow; unrenewed closes at expireAt +-2 s; membership change ends viewing <=5 s | getStats, ladder log | T-MEDIA-06, T-MEDIA-08, T-MEDIA-16; B8 |
| MED-03 | Multiple viewers and live grid limits | G4-full; L4 in P9 | L1; L4 | partial. Stand-in: 6 WHEP + 20 RTSP readers; 4 tiles | PARTIAL | Publisher unaffected; path, plan and node caps return exact codes (cap set to 20 in test: 21st denied); 4 tiles 30 min heap <=120 MB, growth <=10 MB/10 min, PCs <= tiles+2, renewal gap 0 s in >=95 %; hidden 30 s or off-screen 2 s stops; 16 tiles on another PC | heap CSV | T-MEDIA-09, T-FE-15; B8, B10 |
| MED-04 | Stream quality and player statistics | P4 stats G4-full (T-MEDIA-11); rollup P5 (T-MEDIA-10); charts P8 (T-MEDIA-10b) | L1 | yes. Stand-in: shaper | PASS-SIMULATED | 0.7x throttle = poor(uplink_congested) <=90 s; 5-min row bytes within 2 % of shaper; bitrate guard: >1.5x estimate for 5 min = degraded(bitrate_high), >plan max for 15 min = alert + over_limit, >8,000 kbps or node ingress >90 % = unsupported(bitrate) for the worst streams only; a tenant flooding bitrate leaves the other tenant's framesDecoded growing with no reconnects; one accepted sample per 30 s, none after DELETE; foreign session 404; oversize 422; 4/min; only aggregates stored; idle not extended | stats rows | T-MEDIA-10, T-MEDIA-10b, T-MEDIA-11, T-FE-17; B8.8 |
| MED-05 | Codec gate, bitrate guard and no audio | P4 core; P9 | L1; L2 | partial. Stand-in: PyAV fixtures | PASS-SIMULATED; vendor AWAITING-HARDWARE | H.265, B-frames, audio, GOP 3/6/12 s, encrypted give the exact support value and reason, never a black tile; GOP exactly 10.0 s = degraded(long_gop) (boundary vector); 4 s loopback probe writes gop_ms, has_b_frames and fps (fps_source=probe); B-frames switched mid-stream give unsupported(b_frames) <=15 s and 409 codec_unsupported for new viewers, live again <=20 s after switching back; one tenant flooding bitrate leaves the other with rising framesDecoded and no reconnects, the flooding stream degraded(bitrate_high), then unsupported(bitrate) above 8,000 kbps or node ingress > 90 %; audio never stored; H.264 plays | fixture table | T-MEDIA-16, T-MEDIA-51, T-MEDIA-52, T-SCL-33; B8.12 |
| MED-06 | Glass-to-glass latency | P4; WAN P9 | L1; L3 | partial. Stand-in: bit-block channel, 50 ms shaper | PARTIAL | WHEP p95 <=1.5 s, LL-HLS p95 <=6 s at GOP 2 s (targets, recorded; stated only for GOP <= 2 s); 4 msedge tiles + 16 readers stable 10 min; P9 with 1 % loss recorded, not asserted | latency CSV | T-MEDIA-18, T-SCL-34; B8.14 |
| MED-07 | Placement, no-capacity, drain and failover logic | P4 placement G4-full; P8 drain; P11b multi-node | L1; L4 | partial. Stand-in: two local nodes | PASS-SIMULATED (logic only) | max_publishers=2: third stream pending(no_capacity) plus alert; placement checks 5 budgets at 70 % with one reader reserved when ai_enabled, concurrent placement never exceeds cap, rehome may fill to 90 % (failover flag); node A kill (report >60 s and forwards failing): epoch+1 on B, live p95 <=120 s from kill and <=30 s from the down decision; stale publisher denied on A; drain moves all, no split recording | timeline | T-MEDIA-20, T-SCL-57; B8.15, B27.l |
| MED-08 | MediaRelay direct (F18) and shaped (F19) | P8 with F20/F21 (before G4-core only if P0-6 shows both pumps fail recovery) | L1 spike | yes. Stand-in: shaper | PASS-SIMULATED | Forward and FFmpeg publish through relay at 8 and 16 streams, TLS chain and SNI verified with bundled roots and host check, wrong cert refused, foreign PID refused, source rtspsSession; 400 KB IDR at 8 Mbps: teardowns <= native, memory <=32 MiB, >8 s backlog reconnects; CPU at 4-8 streams recorded; relay ADR | spike JSON, ADR | T-EDGE-12, T-EDGE-19, F18, F19, P0-6; B5, B8.11 |
| MED-09 | Residency binding and no silent transfer | P4; P8; P11b | L1 db; L3 | partial. Stand-in: two simulated regions | PARTIAL; AWAITING-CLOUD | Bucket by tenant region; tenant X never gets node or bucket Y (schema FK and claim filter proven in ISO-17); default alert mail has no image; region_locked tenant cannot enable image mail; second region only in P11b | db report | T-SEC-44, T-SCL-50; B21 |

## Decisions referenced in this document

Full text from the decision log, which is authoritative.

- **D-001 Precedence** (P0): Order: owner brief B, lead rulings L1-L17, this log, area annexes, critic section 6, earlier designs, research, original plan. Where an annex, table, endpoint list or test text differs from this log, this log wins; use the alias list. *Why:* One source of truth for the merge. *Replaces:* All area decision lists as separate authorities.
- **D-015 Spike ids** (P0-P8): P0-1..P0-6 as critic (P0-1 adds the definer-without-policy and NULL-CHECK proofs); P0-7 = service worker under dev CA, recorded fact only; P0-8 = M1 footprint (G0-core). F0-F16 = P4 entry gate before G4-core; F7 uses 8 channels per recorder. F17 = record hot-add, first task of WP 7.5 (before G7-full). F18/F19 run before G4-core only if P0-6 shows both native forward and FFmpeg pump fail the G4 recovery criterion; otherwise in P8 with F20/F21. Names: F18 relay direct, F19 relay shaped, F20 CONNECT, F21 RTSP in WSS. *Why:* EDGE and MEDIA reused F17-F18 for different spikes. *Replaces:* EDGE F17-F20 and MEDIA F17-F18 numbering.
- **D-068 Export execution** (P7 (recording_range P10)): All export kinds (csv, jsonl, evidence_bundle, tenant_data; recording_range in P10) run in the backend worker: streaming stdlib zipfile from ObjectStore, every object re-hashed; manifest built from DB rows and audited hashes and signed by the worker with the manifest key purpose (ES256 JWS). The media agent has no export role. fmp4.py is pure Python, shared via contracts. No PyAV in backend. *Why:* One export path; manifest built from DB rows. *Replaces:* Closes media-C9; from media-D17, secops-D8; replaces Ed25519 signature and agent-built bundles.
- **D-070 Consent gates** (P6): event_evidence consent gates snapshots and clips; without it evidence_mode = none. continuous_recording per site gates P10. Enforced in API and upload-slot issue; withdrawal stops recording <= 60 s. Consent API for event_evidence is P6 core. Texts are drafts. *Why:* M1-SIM and M1-REAL need a snapshot; brief 9 and 21. *Replaces:* from media-D21; moves /consents from P7 to P6.
- **D-129 Edge limits** (P3): 8 recorders; 8/16/32 streams by host tier, default max_streams 16; per recorder session_budget = 4 while max_sessions_observed is NULL, +1 after each clean 10 min run without 453, cap 8; editable by recorder.manage with a warning. All estimates until measured. *Why:* Protects recorder and uplink. *Replaces:* from edge-D21.
- **D-141 Codec rules** (P4): H.264 without B-frames. GOP <= 2 s ok, 2-4 warn, 4-10 degraded(long_gop), > 10 unsupported. B-frames unsupported everywhere in v1. H.265 and encrypted detected and reported; record_ai_only and GPU transcode later (P9, P11b). GOP exactly 10.0 s = degraded(long_gop). Producer: the cloud agent takes a 4 s loopback RTSP sample (pure-Python NAL parser in contracts/media) on each new publish session, on codecProps or resolution change, and after >= 2 player codec_unsupported errors. It writes streams.gop_ms, has_b_frames and fps (fps_source=probe). b_frames gives unsupported(b_frames) <= 15 s and 409 codec_unsupported for new viewer sessions. *Why:* One testable rule; WHEP fails on B-frames. *Replaces:* Closes media-C8; from media-D6.
- **D-142 Audio** (P4): Never forwarded or stored in v1. FFmpeg pump strips it (`ffmpeg -an -c copy` from edge loopback path ch_x to loopback path ch_x_v, local user, no ticket; native forward or MediaRelay publishes ch_x_v), else unsupported(audio_present); agent kicks or fails closed. Any change needs separate legal consent. *Why:* Legal risk and codec breakage. *Replaces:* from media-D7; keeps H6.
- **D-146 Placement and reader limits** (P4): Same region, active, report < 20 s, least loaded, sticky. Placement checks max_publishers, max_readers (WHEP+HLS+AI), max_ingress_kbps, max_egress_kbps and max_disk_gb (buffer + continuous spool) in the locked transaction, each at 70 %, reserving one reader when ai_enabled; rehome may fill to 90 % (failover flag on the capacity page). None = pending(no_capacity). Model nodes = ceil(max(fwd/(300x0.7), (tiles+ai_readers)/(300x0.7), pps/50k)) with one node failed. maxReaders 64 per path and 2 sessions per vs; more viewers of one camera unsupported until read replicas (P11b). *Why:* Documented limits, not claims. *Replaces:* Closes scale-C10; from scale R6.
- **D-149 Media tickets** (P4): ES256 mt+jwt, aud media, node-bound. publish 24 h for every pump; tickets never appear in argv; view and support 12 min, ai 6 h; expireAt for all but publish. Path t/{b32}/s/{path_key}. prot publish and ai [rtsp], view [webrtc, hls]. Header only, memory only. *Why:* Critic section 6 kept. *Replaces:* A 15 min and /pub /view names.
- **D-155 Evidence integrity** (P6-P8): Evidence slots are issued after capture: POST /internal/v1/evidence/slots {lease_token,purpose,variant,size,sha256} returns one PUT with x-amz-checksum-sha256, exact Content-Length and If-None-Match:* at the final key; complete requires the store checksum = declared sha256 (integrity ok at write); fs provider does exclusive create plus hash. Export re-hashes every object; 1 % daily re-hash; mismatch alerts. Providers without conditional PUT + checksum fail the ObjectStore contract suite. No legal-admissibility claim. *Why:* Brief B 16. *Replaces:* from secops-D8; replaces self-declared integrity and reusable presigned PUT.
- **D-234 Bitrate guard** (P4): 60 s average kbps per stream. > 1.5x est_kbps for 5 min: update est_kbps, degraded(bitrate_high), no live re-placement. > plan stream.kbps.max for 15 min: customer alert + over_limit usage; stream keeps running. > AIV_MTX_HARD_KBPS (default 8,000) or node ingress > 90 %: only the streams furthest above their estimate go to unsupported(bitrate) and the edge stops them. *Why:* One flooding stream must not starve other tenants. *Replaces:* Closes review MED-19.
- **D-236 GOP-aware player** (P4): viewer-session create and renew return gop_ms. Join and renewal timeouts = max(8 s, gop_ms + 3 s); renewal starts at exp - max(90 s, 3 x timeout). No HLS fallback while ICE is connected and bytes flow ('waiting for key frame'). Latency targets are stated only for GOP <= 2 s. *Why:* A fixed 8 s timeout was shorter than the supported GOP. *Replaces:* Closes review MED-17; fixed 8 s join timeout.
