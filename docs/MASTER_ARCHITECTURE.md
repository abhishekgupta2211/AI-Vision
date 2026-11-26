# Master architecture

> **Status: DESIGN.** Generated on 2026-11-26 from the reviewed blueprint v2. Nothing described here is implemented or tested yet; every capability is PLANNED, SIMULATED-ONLY, HARDWARE-DEPENDENT, PROVIDER-DEPENDENT, CLOUD-DEPENDENT, DEFERRED or UNAVAILABLE until its named test passes.
> Phase(s): P0 design (core doc); as-built updates at P4, P6, P8. Where this document and [DECISIONS_LOG.md](DECISIONS_LOG.md) differ, the decision log wins (D-001).

## System overview

**Status.** Design only; nothing is implemented. Each component is PLANNED with the phase that builds it. The first proof is M1-SIM (G0-core..G7-core, L1 on this PC, mock recorder, loopback node). The brief section 28 milestone is claimed only by M1-REAL (G9-core: real recorder, remote network).

**Services and ownership**

| Service | Host, dev port | DB role | Owns | Phase |
|---|---|---|---|---|
| web, admin (Next 16.4.6) | app.<d> 3100, admin.<d> 3101 | none | UI only; all data from FastAPI on the same origin | P1 shells |
| api | app.<d>, api.<d>; 8000 | app_api | /api/v1 tenant API; /edge/v1 gateway module (pairing, device token, WS control, desired state, commands); SSE; viewer sessions, media tickets; MediaRevocation | P1-P8 |
| platform | admin.<d>; 8010 | app_platform | /admin/v1; column allowlist only (D-035) | P2 |
| internal | private bind; 8001; never in Caddy | app_worker | /internal/v1 for media agents and AI workers | P4, P6 |
| worker | none | app_worker; erasure queue = app_eraser | outbox relay, 5 s status sweeper, 10 s schedule tick, 5 min metering, notifications, the only export builder (D-068), retention, billing jobs | P1+ |
| PostgreSQL 18.7 | 15432 | 8 roles; no runtime role is superuser or BYPASSRLS | all state; RLS ENABLE+FORCE | P1 |
| Object store | fs dev, S3 prod | runtime key cannot delete | snapshots, clips, exports; recordings P10 | P6 |
| Media node | <node>-<region>.ingest / .media.<d> | none (agent is DB-less) | MediaMTX 1.21.4 ingest, WHEP, LL-HLS, private RTSP; agent: auth hook, sync, 5 s status, codec probe, bitrate guard, clip cut | P4 |
| AI worker | health 8030 | none | decode, inference, tracking, rules, events, snapshots | P6 |
| Edge Connector | customer Windows PC | none | recorder access and forwarding (section 4) | P3 |
| Simulators | 127.0.0.77, fault proxy | none | mock NVR, shaper; dev and CI only | P3 |

**Ownership rules**
- `aivision_contracts` is the only home of ids, enums, errors, permissions, entitlement keys, timings, tickets, schedule and geometry, with shared Python/TypeScript vectors (D-009).
- One owner per fact (D-017): node state and drain belong to MEDIA, AI runtime counters to AI; SaaS and admin screens only read. `ops.component_heartbeats` is the only process-health source; stale = unknown, never green (D-076).
- Tenant never comes from a request body: browser = session membership, edge = device token, agent = assignment row, AI worker = lease token (D-150, D-220).
- Gateway is a backend module, not an app. The media agent holds no object-store credentials.
- Production ingress: HAProxy SNI passthrough with PROXY protocol on 443. Media nodes use their own hostname and public IP, never a load balancer or NAT (D-099).

```mermaid
flowchart LR
  subgraph SITE["Customer site LAN"]
    REC["DVR / NVR keeps local recording"] -->|"RTSP, ONVIF"| EDGE["Edge Connector"]
  end
  subgraph CELL["Cloud cell, one region in v1"]
    HAP["HAProxy SNI passthrough 443"]
    CAD["Caddy TLS"]
    WEB["web + admin apps"]
    API["api: /api/v1, /edge/v1, SSE"]
    PLT["platform: /admin/v1"]
    INT["internal: /internal/v1"]
    WRK["worker incl. erasure queue"]
    PG[("PostgreSQL 18.7 RLS")]
    OS[("Object store")]
    MTX["MediaMTX node"]
    AGT["media agent"]
    AIW["AI worker"]
  end
  BR["Browser"]
  EDGE -->|"control WSS"| HAP
  EDGE -->|"media RTSPS"| HAP
  HAP --> CAD
  HAP -->|"SNI ingest"| MTX
  CAD --> WEB
  CAD --> API
  CAD --> PLT
  BR -->|"HTTPS"| HAP
  BR -->|"WHEP + ICE 8189"| MTX
  MTX -->|"auth hook"| AGT
  AGT -->|"sync, status"| INT
  AIW -->|"private RTSP"| MTX
  AIW -->|"leases, events, slots"| INT
  API --- PG
  PLT --- PG
  INT --- PG
  WRK --- PG
  AGT -->|"signed PUT"| OS
  AIW -->|"signed PUT"| OS
  WRK --> OS
```

**Data flows**

| Flow | Path | Credential |
|---|---|---|
| Control | edge to api.<d> /edge/v1 WSS | ES256 device token 600 s |
| Media | edge pump to ingest, RTSPS over TCP 443 | publish ticket 24 h + assignment epoch |
| Live playback | browser to api (viewer session), then WHEP to the node | view ticket 12 min, header only |
| AI input | node private RTSP to AI worker | ai ticket 6 h + lease token |
| Evidence | worker or agent to POST /internal/v1/evidence/slots, then one PUT | lease token + sha256 checksum |
| Realtime | DB transaction to jobs.outbox to SSE hints | session; audience filter (D-026) |
| Notifications | outbox to notify.evaluate to deliveries | provider secrets from files only |
| Usage | agent and AI counters to 5 min metering transaction | - |

**Failure isolation (D-136)**

| Down | Effect |
|---|---|
| Control channel | video keeps flowing; new publishes allowed while the agent is synced |
| Agent cannot sync | new view and AI sessions denied after 120 s, new publish after 900 s; all sessions kicked after 900 s |
| API or DB | viewers run until ticket expiry; AI worker continues up to 15 min offline grace |
| Object store | live unaffected; evidence uploads retry |
| AI worker | live unaffected; lease taken over by another worker |

In every case the customer DVR/NVR keeps recording: adapters are read-only and a repo test fails on any recorder write (D-045).

## Tenant hierarchy (summary)

Platform → Tenant → Company → Site → Edge → Recorder → Channel. Details, cardinalities and the permission model: [MULTI_TENANT_ARCHITECTURE.md](MULTI_TENANT_ARCHITECTURE.md).

## Area documents

- [Multi-tenant architecture](MULTI_TENANT_ARCHITECTURE.md)
- [Tenant isolation](TENANT_ISOLATION_DESIGN.md)
- [Customer lifecycle](CUSTOMER_LIFECYCLE.md)
- [Subscription and usage](SUBSCRIPTION_AND_USAGE_DESIGN.md)
- [Super Admin](SUPER_ADMIN_DESIGN.md)
- [Edge Connector](EDGE_CONNECTOR_DESIGN.md)
- [Networking](NETWORKING_ARCHITECTURE.md)
- [Recorder compatibility and cameras](RECORDER_COMPATIBILITY.md)
- [Media streaming](MEDIA_STREAMING_DESIGN.md)
- [Recording](RECORDING_ARCHITECTURE.md)
- [AI processing](AI_PROCESSING_DESIGN.md)
- [AI module registry](AI_MODULE_REGISTRY.md)
- [Zone editor](ZONE_EDITOR_DESIGN.md)
- [Events and notifications](EVENT_AND_NOTIFICATION_DESIGN.md)
- [Evidence storage](EVIDENCE_STORAGE_DESIGN.md)
- [Security](SECURITY_DESIGN.md)
- [Cloud deployment](CLOUD_DEPLOYMENT_DESIGN.md)
- [Observability and DR](OBSERVABILITY_AND_DISASTER_RECOVERY.md)
- [Scalability](SCALABILITY_PLAN.md)
- [Frontend](FRONTEND_ARCHITECTURE.md)
- [Database schema](DATABASE_SCHEMA.md)
- [API specification](API_SPECIFICATION.md)
- [Testing strategy](TESTING_STRATEGY.md)
- [Roadmap](DEVELOPMENT_ROADMAP.md)

## Decisions referenced in this document

Full text from the decision log, which is authoritative.

- **D-001 Precedence** (P0): Order: owner brief B, lead rulings L1-L17, this log, area annexes, critic section 6, earlier designs, research, original plan. Where an annex, table, endpoint list or test text differs from this log, this log wins; use the alias list. *Why:* One source of truth for the merge. *Replaces:* All area decision lists as separate authorities.
- **D-009 Contracts package** (P1): aivision_contracts is the only home of ids, enums, errors, permissions, entitlement keys, timings, envelopes, tickets, schedule and geometry with shared vectors. Freeze at P1; DDL and OpenAPI freeze per phase. *Why:* Two incompatible wire protocols existed (critic B3, M23). *Replaces:* Any wire model in other packages.
- **D-017 Cross-area ownership** (P4-P8): ops.error_groups is created once in P8. Media node state, drain and AI runtime counters belong to MEDIA and AI. SAAS and admin screens only read them. *Why:* No duplicate services. *Replaces:* Closes saas-C13.
- **D-026 Outbox audience and SSE filter** (P1): jobs.outbox has audience (scope|member|tenant), membership_id (required iff member), site_id, channel_id, required_permission and correlation_id from 0004. member = that membership, or holders of the topic's named read_all permission. tenant = any active member, with a payload carrying no ids. scope = channel rule; NULL channel uses the site rule; NULL site needs scope all. Each topic declares its audience in contracts. *Why:* Prevents hints for other cameras of a site; recipients are expressible. *Replaces:* Closes ops-C7; from L3.
- **D-035 Super-admin data view** (P2): app_platform sees only the column allowlist of SAAS annex 11 (adds companies, billing accounts, tickets to critic M2). Names of cameras, hosts, IPs, users, events, evidence stay hidden. expected_catalog.py must match exactly; canary test. *Why:* Super Admin must not see customer private data. *Replaces:* Closes saas-C8; from saas-D21; extends M2.
- **D-045 Local recording safety** (P3): Recorder adapters are read-only; a repo test fails on any recorder write or record-control call. No billing, suspension or revocation state changes local DVR/NVR recording. Edge text: 'Your recorder keeps recording.' *Why:* Makes brief B 9 and 17 promises structural. *Replaces:* from saas-D10.
- **D-068 Export execution** (P7 (recording_range P10)): All export kinds (csv, jsonl, evidence_bundle, tenant_data; recording_range in P10) run in the backend worker: streaming stdlib zipfile from ObjectStore, every object re-hashed; manifest built from DB rows and audited hashes and signed by the worker with the manifest key purpose (ES256 JWS). The media agent has no export role. fmp4.py is pure Python, shared via contracts. No PyAV in backend. *Why:* One export path; manifest built from DB rows. *Replaces:* Closes media-C9; from media-D17, secops-D8; replaces Ed25519 signature and agent-built bundles.
- **D-076 Component heartbeats** (P1): ops.component_heartbeats is the single process-health source. AI worker lease state lives on platform.ai_workers. Stale = unknown, never green. *Why:* One health source. *Replaces:* from secops-D21; replaces jobs.worker_heartbeats.
- **D-099 Media path network** (P4-P11b): Media nodes are addressed by own hostname and public IP, never behind an L7/L4 cloud load balancer or NAT. AI worker and its media node should share a zone; lease claim prefers the same az; after 30 s unclaimed, another az in the same home_region may claim (metric ai_cross_az_claims, cost flag). HAProxy on a single VM does SNI passthrough only. *Why:* ICE, node-bound tickets and cost. *Replaces:* from secops-D15, scale-D4.
- **D-136 Planes** (P4): Control, media, live playback and recorded playback use separate hosts, credentials and failure domains. Agent fails closed: new view and ai sessions are denied after 120 s stale, new publish after 900 s, unsynced = deny all. All existing sessions (publish, view, support, ai) are kicked after 900 s stale. Revocation bound = 5 s synced, 900 s unsynced, stated in UI and timings. *Why:* Brief B 8. *Replaces:* from media-D1; keeps H5.
- **D-150 Internal API** (P1): apps/internal.py on AIV_INTERNAL_PORT, loopback or private bind, role app_worker, never in Caddy. Auth 'Service <id>.<secret>' per node or worker. Tenant only from lease token or assignment, never from body. *Why:* H2, H12 kept. *Replaces:* Shared worker secret.
- **D-220 HTTP conventions** (P1): RFC 9457 errors; 404 for foreign or out-of-scope ids; 422 invalid_reference for body refs; 409 entitlement_exceeded; 412 stale If-Match; cursor paging; Idempotency-Key on marked POSTs; extra fields forbidden; no tenant_id in requests. *Why:* Critic section 6 kept. *Replaces:* 402, limit_reached.
