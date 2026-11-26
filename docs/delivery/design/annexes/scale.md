# Archived gap-closure annex: scale

> Superseded where docs/DECISIONS_LOG.md differs.

# SCL annex: capacity, validation, phases, delivery

Labels: **[L]** list price or published figure fetched 2026-11-25; **[E]** estimate, not measured; **[M]** measured (none yet). Nothing here claims capacity. It sizes budgets and the tests that replace the estimates.

## 1 Capacity model

### 1.1 Assumptions
| Item | Value | Kind |
|---|---|---|
| Per tenant at S10 / S100 / S1000 | 1.2/2.0/2.5 sites, 16/24/32 connected channels; per site 1.0/1.0/1.1 edges and 1.0/1.2/1.3 recorders | E |
| Forwarded / AI share | 0.60 of connected; AI on 0.50 of forwarded | E |
| Sub-stream | 512 kbps, 640x360, 10 fps; wire x1.08 (RTP+TLS) | E |
| Viewers per tenant | 2 concurrent, x0.6 coincidence, 6 tiles, 10 viewer-h/day | E |
| CPU detector (YOLOX-Tiny 416, OpenVINO, 2 threads) | 12.9 ms bf16 on AMX Xeon; 34.2 ms FP32 | L, one blog |
| GPU detector on T4, TensorRT FP16 | YOLOX-Tiny 717 FPS b1, 1143 b32; RF-DETR-S 3.5 ms, M 4.4 ms (b1, not sustained). Other GPUs, and YOLOX on this CPU: unknown | L |
| AI pipeline | 3 fps, GPU derate x0.40, 0.04 vCPU per camera for decode+track, 60 % target load | E |
| Events | 8 per AI camera per day, 275 KB images, 15 s clip 0.98 MB, evidence 30 d, event rows 180 d | E |
| Media node, 8 vCPU | Reference: LiveKit (Go/Pion, 16 vCPU) 560,962 pkt/s out at 92 % = 35k pps/vCPU [L]. x0.30 derate x0.60 load = 50k pps [E]. Planning cap 300 publishers + 300 WHEP, below that bound [E]. No official MediaMTX benchmark found; a blog cites 100-200 WebRTC viewers, so cap 150 is in the sensitivity run | |
| Spare, hours, overhead | N+1 (10 % above 10 nodes), 730 h, +15 % (monitoring, backup, staging) | E |

Formulas: ingest = fwd x kbps x 1.08. Egress GB = viewer-h x tiles x kbps x 1.08 x 0.45/1000. Nodes = max(fwd/300, tiles/300, pps/50k). CPU cams/node = 4 vCPU x 0.6 / (fps x ms x 2 threads + 0.04) = 20. GPU cams = min(717 x 0.4/fps, hostvCPU x 0.6/0.04).

### 1.2 Results (computed)
| | S10 | S100 | S1000 |
|---|---|---|---|
| Sites / edges / recorders | 12/12/12 | 200/200/240 | 2,500/2,750/3,250 |
| Connected > forwarded > AI cameras | 160 > 96 > 48 | 2,400 > 1,440 > 720 | 32,000 > 19,200 > 9,600 |
| Ingest Mbps, TB/month (inbound free at listed providers) | 53, 17 | 796, 262 | 10,617, 3,488 |
| Uplink per site, Mbps | 4.4 | 4.0 | 4.2 |
| Peak tiles, egress Mbps, TB/month | 72, 40, 4.5 | 720, 398, 45 | 7,200, 3,981, 454 |
| Media nodes needed (provisioned) | 1 (2) | 5 (6) | 64 (71) |
| Inferences/s | 144 | 2,160 | 28,800 |
| AI CPU nodes (4 vCPU AMX, 20 cams) | 4 | 40 | 517 |
| T4-class GPUs: CPU decode 60 cams / NVDEC 95 / NVDEC+batch 190 | 2/2/2 | 14/9/5 | 176/112/57 |
| Snapshots / clips at 30 d, GB | 3 / 11 | 48 / 169 | 634 / 2,256 |
| Rolling buffer 60 min, all streams (AI only), GB | 22 (11) | 332 (166) | 4,424 (2,212) |
| Optional continuous, 20 % of forwarded, 7 d / 30 d, TB | 0.7/3.2 | 11/48 | 149/637 |
| Events/day, DB rows/day, 180 d GB | 384, 4.6k, 0.6 | 5,760, 69k, 9 | 76,800, 922k, 119 |
| State UPDATE/s: naive > coalesced | 28 > 4 | 421 > 55 | 5,623 > 736 |
| WebSockets (edge), SSE | 12, 18 | 200, 180 | 2,750, 1,800 |
| Reconnect storm over 60 s: WS/s, publish tickets/s | <1, 2 | 3, 24 | 46, 320 |
| DB client connections | 29 direct | 71 direct | 200 > PgBouncer 64 + 16 direct |
| DB host class | on VM | 8 vCPU/32 GB + standby | 8 vCPU/64 GB + standby, 3k IOPS [E] |

Pool budget S1000: api 8x10, gateway 4x6, internal 6x10, worker 6x5, platform 2x3. PgBouncer transaction mode never supports SET or LISTEN [L], so context uses only `set_config(...,true)`; LISTEN and migrations go direct. Pooler trigger: more than 100 client connections.

### 1.3 Monthly cost, USD list (total; per forwarded camera; per tenant)
| Price class | S10 | S100 | S1000 |
|---|---|---|---|
| Hyperscaler US (egress .09/.085/.07/.05) | 1,839; 19.2; 184 | 13,760; 9.56; 138 | 133,651; 6.96; 134 |
| Hyperscaler Mumbai (.1093/.085/.082/.08) | 1,948; 20.3; 195 | 13,819; 9.60; 138 | 145,688; 7.59; 146 |
| Flat-rate VPS (0.01/GiB, GPU median 0.84/h) | 1,174; 12.2; 117 | 11,408; 7.92; 114 | 127,451; 6.64; 127 |

S100 US before overhead: AI 5,212, egress 3,901, media 1,564, DB 625, control 589, SSD 67, objects 8. Lean non-HA S10, about 1,220. AI per camera: CPU 6.37, T4 CPU-decode 6.40, T4+NVDEC 4.02. Continuous recording per camera 30 d: 166 GB = 3.82 (S3) or 2.49 (R2) plus PUTs. One 6-tile viewer-hour = 1.49 GB = 0.134 (US) or 0.014 (flat). Excluded: tax, staff, discounts, SMS/email, TURN. Akamai overage 0.005/GB and GEX45 (EUR 214, 1 Gbps unmetered, HEL) are evaluation candidates only.

### 1.4 Sensitivity (S100 US, base 9.56 per forwarded camera)
AI share 20/100 %: -25/+43 %. fps 1/5: -20/+5. Motion gate 70 % idle: -21. GPU NVDEC -15, +batch -28. RF-DETR-S: +14. Bitrate 256/1024/2048: -16/+38/+111. Viewer-h 2/24: -26/+38. 16 tiles: +49. Node cap 150/600: +11/-4. Continuous 20 % x 7 d +3, 20 % x 30 d +10, 100 % x 30 d +49. Events x6 or retention 90 d: under 1.
**Top levers:** (1) AI compute: motion gate, NVDEC+batched GPU, per-module fps. (2) Viewer egress: provider class (3,901 > 423), stop hidden tiles, 2-concurrent-session limit. (3) Bitrate and forwarding mode: sub-stream default, on-demand forwarding for cameras without AI (P10).

### 1.5 Binding scale rules
- **R1** No load balancer or NAT in the media path (NLCU alone 1.6k at S100, 20.9k at S1000). Assignment returns the node hostname; each node has a public IP.
- **R2** AI worker and its media node share a zone. Cross-zone at 0.01/GB each way adds 2.6k / 34.9k. Lease claim filters on `az`.
- **R3** Continuous segments 60 s: PUT 0.22 per camera-month vs 1.31 at 10 s.
- **R4** Node status POST stays 5 s, but the DB writes one `media_nodes` row plus only streams whose state changed or whose row is older than 60 s. "Bytes fresh" = node report under 20 s and state `flowing`; the agent flips to `stalled` after 12 s without bytes.
- **R5** `record:false` in pathDefaults. The agent adds an explicit path with `record:true` only for AI, clip or continuous cameras. v1.21.4 source allows this as a hot reload; spike F17 proves it.
- **R6** Placement: active node, same region, report under 20 s, `assigned < max_publishers`, kbps under 70 % of max; lowest load wins, sticky. None: camera `pending(no_capacity)` plus a platform alert. Alert at 70 % region fill.
- **R7** AI lease rows renew per worker, not per camera, once more than 200 lease updates/s.
- **R8** Valkey for fan-out when outbox relay lag p95 exceeds 2 s or API replicas exceed 8.

## 2 Benchmark plan (results in `docs/evidence/bench/<id>.json`: env, commit, raw samples, slope, R²)
| ID | Where | Method | Replaces |
|---|---|---|---|
| B1 | PC, P4/P8 | 1,2,4,8 RTSPS publishers at 512 kbps; CPU-ms/Mbps and RSS per path; slope only | pps/vCPU shape |
| B2 | PC | 1,4,8,16 WHEP readers: a third MediaMTX pulling `whep://` with `whepBearerToken`; 1-4 real msedge tiles | reader cost |
| B3 | PC | Hook 10/50/100 calls/s, p99 | hook budget 250 ms |
| B4 | PC, P0/P6 | YOLOX-Tiny OV/ORT at 1/2/4 threads; decode CPU per stream; 1-4 cameras at 3 fps, 10 min | 12.9/34.2 ms, 0.04 vCPU |
| B5 | PC | 1000-tenant data: EXPLAIN plus status batch, heartbeat and event writers at S100 rate, 10 min | row rates |
| B6 | PC partial | 200 edge WS + 100 SSE, RSS per connection, reconnect storm | WS sizing |
| B7 | PC | Clip extract time, bytes/s per stream, buffer purge | storage |
| L4-A | Rented, P9 | 1 node 8 vCPU + 2 generators; 50 > 600 publishers, 0.5/1/2 readers; stop at CPU 70 %, WHEP loss 0.5 %, join p95 3 s, hook p99 250 ms | caps 300/300 |
| L4-B | Rented, P9 | CPU AMX, T4 and L4 hosts; YOLOX-Tiny, RF-DETR-S; CPU decode vs NVDEC | cams per node |
| L4-C | Rented, P9 | 8 vCPU DB; S1000 write mix, pooler, failover | DB class |
| L4-D | Rented, P11 | Two-region WHEP viewers with loss | egress, join time |
| L4-E | Rented, P11 | 72 h: 1,000 streams, 100 tenants, 500 AI cams, chaos hourly | S100 claim |

List cost: A 9, B 9, C 5, D under 5 (48 GB), E about 250 USD. PC runs show regressions and slopes, never capacity.

## 3 Four levels and master matrix
L1 simulated (PC/CI), L2 real hardware, L3 remote network, L4 production scale. Feature status = highest level with dated evidence; `max_status.py` blocks higher values. **Y** runs on this PC, **p** partial, **-** impossible here.
| Feature area | L1 | L2 | L3 | L4 |
|---|---|---|---|---|
| Signup, lifecycle, billing states | Y | n/a | - real email | - 100 tenants |
| Tenant/site/camera isolation | Y every route, path, SSE, URL | n/a | - cloud stack | - concurrent |
| Super admin, support grants | Y | n/a | - allow-list host | - |
| Pairing, control WS, commands | Y | - always-on PC | - NAT, proxy | p 200 WS |
| Edge service, installer, update | p unit + PyInstaller | - admin PC | - update over WAN | - fleet ring |
| Discovery, auth, channels | Y mock | - each model | - VLAN, multicast | n/a |
| Recorder lockout, restart, session limit | Y mock 453/401 | - | n/a | n/a |
| RTSPS ingest, tickets, kick | Y 2-4 streams | - | - 443, loss, ISP cut | - L4-A |
| WHEP/HLS, renewal, viewers | Y loopback, 1-16 readers | - codec variants | - second network | - L4-A/D |
| H.264/H.265/B-frame handling | Y fixtures | - smart codec | - Safari, iOS | n/a |
| AI pipeline and rules | Y 4 clips, 1-2 cams | - site footage | - | - L4-B/E |
| Zone editor, schedules | Y | p aspect/rotation | n/a | n/a |
| Events, snapshots, clips | Y | - | - | - growth |
| Notifications | Y in-app, file sink | n/a | - SMTP/SMS/WhatsApp | - storm |
| Continuous recording (P10) | p 2 cams x 1 h | - | - | - quota |
| Evidence store | Y fs + moto | n/a | - managed S3 | - |
| Usage, quota, cost | Y synthetic vs counters | - | - invoice check | - |
| Backup, restore, DR | Y local restore | n/a | - offsite | - RPO/RTO drill |
| Observability | p `/metrics`, rules lint | n/a | - paging | - |
| Compose, CI, HAProxy, TLS | p static only | n/a | - | - |

## 4 Phases
Fields: **O** objective, **F** features ([C] core for M1, [+] completion), **B** backend, **FE** frontend, **DB**, **E** edge, **M** media, **AI**, **S** security, **D** depends, **T** tests, **AC** acceptance, **L** limits, **DV** deliverables, **X** complexity. Every phase has two gates: `Gn-core` then `Gn-full`.

**P0 Audit, plan, spikes.** O remove technical unknowns. F [C] toolchain, 30 docs, P0-1..6. B stub packages. FE build-RAM spike. DB roles, RLS, pg_restore rehearsal. E forward and throttle spikes. M hook, loopback WHEP, F17. AI B4 detector run. S pinned hashes, secret scan, licence gate. D download approval. T spike JSON, `tests/repo`. AC each spike passes or has a fallback ADR. L numbers hold for this PC. DV ADRs, `aiv` CLI, WORKPACKAGES. X M.

**P1 Foundation.** O one safe skeleton. F [C] contracts, jobs/outbox, audit chain, four apps, health; [+] CI and Compose files. B settings, problem+json, limits, redaction. FE two shells, tokens, generated client. DB 0001-0004. E, AI package skeletons. M config render. S role split, definer helper, HTTPS-only dev, CSP. D P0. T catalog, roles, RLS, pool reuse. AC upgrade from empty, `alembic check`, internal API unrouted, `next build`. L Docker unrun. DV Profile A. X L.

**P2 Tenant, company, site, user.** O isolated customers. F [C] register, verify, default company, login, site, role and site scope, admin TOTP, suspend; [+] invitations, recovery, camera scope, upgrade/downgrade/renewal/grace, support tickets, export and closure, admin screens. B identity, tenancy, billing core, platform. FE auth, company, sites, users, admin tenants/plans. DB 0005-0006 plus lifecycle additions. E, M, AI none. S sessions, CSRF, lockout, auto-enumerated route matrix. D P1. T matrix, enumeration, entitlement. AC other-tenant ids return 404 on every route; both suspend modes proven. L mail to file, no payments. DV lifecycle at L1. X XL.

**P3 Edge connector MVP.** O trusted device on the LAN. F [C] pairing, device keys, WS, commands, manual add, ONVIF + one vendor adapter, canary/circuit, channels, stream test, Setup UI; [+] second vendor, WS-Discovery, proxy, bandwidth and LAN diagnostics, log bundle, signed-update verify/rollback, service scripts. B edge, recorders, gateway. FE pairing, wizard, edge list. DB 0007-0008. E all core modules. M, AI none. S DPAPI store, target policy, revoke. D P2-core. T pair/discover/enumerate, breaker, redaction. AC full chain on mock NVR; at most 1 bad login. L every vendor SIMULATED-ONLY. DV connector dev build. X XL.

**P4 Live video (top priority).** O cloud live view. F [C] RTSPS ingest, tickets, camera status, WHEP renewal, kill-link recovery, revoke kick; [+] HLS fallback, 1/4/9/16 grid, quality stats, placement budget (R6). B streams, live, R4 writes. FE player, grid. DB 0009. E pump, supervisor. M agent, hook, reconcile. AI private-read test only. S ViewerRevocation, TLS invariant. D P3-core, F0-F17. T media, e2e-live, fault, B1-B3. AC 2 channels decode in msedge, recovery under 30 s after restore, wrong-tenant ticket 401, kick within 5 s; HLS for G4-full. L loopback ICE, 4 streams max. DV Profile B. X XL.

**P5 Recorder and camera management.** O operate cameras. F [C] select channels, enable forwarding, profile, truthful status; [+] rename, group, search, filter, schedules, reconnect, remove, camera scope UI, sealed dashboard credentials, compatibility registry, usage counters. B recorders, cameras, compat, usage. FE lists, details, grid, onboarding. DB groups, schedules, counters. E desired apply, credential command. M republish on profile change. AI master switch. S no-plaintext test, camera-scope matrix. D P4-core. T `cameras.spec`, sealing vectors. AC every brief section 10 field live or explicitly unknown. L registry holds simulator rows only. DV dashboard. X L.

**P6 AI engine.** O real detections. F [C] decode, sample, detect, track, zone intrusion, leases, event + snapshot, polygon editor; [+] entry/exit, line crossing, multi-zone colour, model versions and staged rollout, admin availability. B ai module, internal AI API, object store. FE registry, config, zone editor. DB 0010 (snapshots), 0011, 0012 (ingest). E none. M AI tickets. AI whole engine. S worker accounts, fenced lease token. D P4 gate, P0-4. T FSM, replay, parity, B4. AC clip gives the golden events, empty zone gives 0; planned modules 409. L 4 public clips, 1-2 cameras, no accuracy claim. DV bench JSON. X XL.

**P7 Events, evidence, notifications, reports.** O act on detections. F [C] event list/detail, snapshot view, in-app alert; [+] clips, ack/resolve/export, email, preferences, escalation, cooldown, delivery attempts and dead letters, web push per notification annex, retention, CSV reports. B events, evidence, notifications, reports. FE events, gallery, inbox, reports. DB 0010 clips, 0012-0013. E none. M clip extract, R5 recording. AI snapshot variants. S signed access, download audit. D P6-core. T clip duration, dedupe, CSV escaping, B7. AC M1 chain passes; clip within 1 s or flagged partial. L mail file sink. DV Profile C. X L.

**P8 Security, reliability, observability.** O harden and measure. F [+] support grants, limits, fault matrix, revocation, backup/restore, metrics/alerts, capacity page, PyInstaller, deployment files. B support, capacity summary. FE admin health, usage, capacity. DB 0014, `media_nodes` budget columns. E package, service scripts. M chaos, soak 15 min. AI worker kill, backpressure. S threat tests, SBOM. D G2-G7 full. T all suites, B5-B6, 10-tenant functional, 1000-tenant plans. AC 20 items emit capped status; isolation green; restore verified; no red gate. L no Docker, CI, cloud or scale proof. DV acceptance report. X XL.

**P9 Real hardware and remote network (L2-L3).** O replace simulation with evidence. F recorder runs, Windows service, pilot VM, L4-A/B/C. B region and node config. FE compat evidence upload, diagnostics fixes. DB compat evidence rows. E installer signing, proxy, VLAN. M 443 SNI, real ICE. AI site footage review. S pen test scoping, firewall egress rule. D hardware, admin PC, VM, DNS, certificate. T T-SCL-01..03, 05-08, 10, 11, 17 on hardware. AC at least 3 recorder families dated; 72 h soak; measured caps replace [E]. L only listed firmware supported. DV registry, updated model. X L plus lead time.

**P10 Commercial features.** O sellable extras. F continuous recording with timeline, schedule, quota, export; payment provider; SMS/WhatsApp; more modules; motion gate, NVDEC path; on-demand forwarding. B recordings, payments webhooks. FE timeline, billing, invoices. DB recordings and billing additions. E on-demand publish. M 60 s segments to object store. AI per-module benchmark and licence file. S webhook signature, export audit. D P9, provider contracts, legal. T quota, auto-delete, idempotent webhook. AC quota never exceeded by over 1 segment; billing failure never stops local CCTV. L provider-dependent. DV priced SKUs from measured cost. X XL.

**P11 Production cloud, scale, DR (L4).** O proven scale. F staging/prod, HA DB, multi-node media and AI, PgBouncer, autoscale, DR, second region. B drain, region routing. FE status page. DB partitions (30M-row trigger), replicas. E ring updates. M drain, node-loss rehome. AI GPU pool, AZ affinity. S pen test, secret rotation drill. D P9-P10, budget. T L4-D/E, DR drill. AC S100 for 72 h at 30 % headroom; node loss rehomed within 60 s; RPO/RTO measured. L no multi-region or S1000 claim before its own run. DV scale report. X XL.

## 5 M1 critical path and order
P0-1/2/3/4 > contracts freeze > 0001-0004 > identity + site core (0005-0006) > pairing + WS + manual recorder + ONVIF (0007-0008) > F0-F17 > agent + tickets + pump + WHEP (0009) > G4-core > channel enable (P5 core) > snapshots + leases + intrusion (0010-0012 core) > event list + in-app alert > **T-SCL-21**. Only P1 shells, simulators and Setup UI run in parallel (3 agents, one heavy job).
**After M1, still P2-P8:** C1 HLS, grid, quality. C2 clips, email, retention, reports. C3 invitations, recovery, camera scope, plan changes, tickets, export/closure, admin screens. C4 second vendor, WS-Discovery, diagnostics, sealed credentials, registry. C5 entry/exit, line crossing, model rollout. C6 P8. Never deferred: isolation matrix, revocation, TLS, secret handling, truthful offline.

## 6 Documentation map (created P0 as "designed"; owner phase turns text to as-built)
P0: MASTER_ARCHITECTURE, PROJECT_OVERVIEW, DEVELOPMENT_ROADMAP, RISK_AND_COMPATIBILITY_REGISTER, DECISIONS_LOG, PROJECT_STATUS, CHANGELOG. P1: DATABASE_SCHEMA, API_SPECIFICATION, TESTING_STRATEGY, FRONTEND_ARCHITECTURE. P2: MULTI_TENANT_ARCHITECTURE, TENANT_ISOLATION_DESIGN, CUSTOMER_LIFECYCLE, SUBSCRIPTION_AND_USAGE_DESIGN, SUPER_ADMIN_DESIGN. P3: EDGE_CONNECTOR_DESIGN, NETWORKING_ARCHITECTURE. P4: MEDIA_STREAMING_DESIGN. P5: RECORDER_COMPATIBILITY. P6: AI_PROCESSING_DESIGN, AI_MODULE_REGISTRY, ZONE_EDITOR_DESIGN. P7: EVENT_AND_NOTIFICATION_DESIGN, EVIDENCE_STORAGE_DESIGN. P8: SECURITY_DESIGN, OBSERVABILITY_AND_DISASTER_RECOVERY, SCALABILITY_PLAN, CLOUD_DEPLOYMENT_DESIGN (files; as-built P11). P10: RECORDING_ARCHITECTURE (design now). Total 30, plus README, DEPLOYMENT_GUIDE, TROUBLESHOOTING. `test_docs_present` checks names, `Status:` header and that "implemented" cites a test id.

## 7 Acceptance index (full rows in `tests`)
T-SCL-01..20 = AC1-AC20. T-SCL-21 = M1 chain. T-SCL-22..57 = brief B sections 1-29. T-SCL-60..66 = B1-B7. T-SCL-70..74 = L4-A..E. Best here: AC4, 9, 12-16, 18-20 L1 PASS-LOCAL; AC2, 5-8, 17 PASS-SIMULATED; AC3, 10, 11 partial; AC1 needs hardware.

**Sources:** AWS price files and ELB/EC2 pages, DigitalOcean droplet and bandwidth pages, Cloudflare R2 pricing, hetzner.com GEX45, amcompute.com L4 (Oct 2026), docs.livekit.io benchmark, arXiv 2209.02976 Table 1, rfdetr.roboflow.com benchmarks, blog.nashtechglobal.com (2026-11-03), pgbouncer.org/features, MediaMTX v1.21.4 `path_manager.go`, `openapi.yaml`.
