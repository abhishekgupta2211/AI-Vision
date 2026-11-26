# Technobren AI Vision: revised architecture and implementation blueprint (v2)

> **Status: design only.** No code has been written and nothing extra has been downloaded. Every capability below is PLANNED, SIMULATED-ONLY, HARDWARE-DEPENDENT, PROVIDER-DEPENDENT, CLOUD-DEPENDENT, DEFERRED or UNAVAILABLE until its named test passes.
>
> **This file is the approval version.** It covers all 15 required deliverables. The complete design is about 750 KB, so long fields are shortened here and end in "…". Shortened fields include gap solutions, request/response bodies, table columns, test criteria, mitigations and decision rationale. The full versions are written into the repository in step 1 after approval (section 21). I then **pause for you to review them before any download or code**.

## Scope of the current approval: documentation only (owner instruction, 2026-11-26)

**Authorised now:**
1. `git init` in `D:\AI Vision`, with branch `build/poc-phases-0-8`. Local commits only.
2. Generate and commit the complete design documentation and every promised annex:
   - `GAP_MATRIX.md` with all 273 rows and all fields;
   - the database schema for all 144 tables;
   - the API catalogue and API specification for all 341 operations;
   - the architecture, networking, Edge Connector, media, AI, frontend, security and deployment documents;
   - the phase roadmap, work packages, `gates.yaml`, acceptance matrix, risk register, external needs and decision log;
   - `PROJECT_STATUS.md` and `CHANGELOG.md`.

   All of it is generated from the reviewed design outputs, with no silent change to any decision. Where generation finds a mismatch, it is fixed only by applying an existing decision, and every fix is listed in `REVIEW_LOG.md`.
3. Run a consistency review of every generated document. It checks:
   - cross-references between documents;
   - API names against the permission keys;
   - foreign keys and migrations against the table list;
   - phase dependencies against the work packages;
   - test ids against the acceptance matrix;
   - for retired terms.

   Then fix the findings and commit.
4. Write the owner lists to `docs/delivery/OWNER_DECISIONS.md`:
   - decisions needing your approval;
   - decisions needing legal or security review;
   - hardware-dependent items;
   - cloud-dependent items;
   - provider-dependent items;
   - technical assumptions that still need experimental validation.
5. **Stop.** Report the complete file list, the commit hash, a documentation summary and the unresolved decisions.

**Not authorised:**
- downloads of any kind;
- application code or Phase 0 implementation work;
- changes to `D:\Technobren`;
- cloud resources;
- real DVR/NVR connections;
- pushing to any remote.

Implementation, starting with the Table A downloads, waits for your explicit approval. The RAM guard and the core-first strategy are kept unchanged in every document.

## 0. Context

Technobren Infotech is building **Technobren AI Vision**, an international multi-tenant AI CCTV SaaS:
- Customers keep their existing DVR/NVR.
- A Windows **Edge Connector** on the customer's LAN reads selected channels and pushes them **outbound** to the Technobren cloud.
- The cloud provides live view (WebRTC/WHEP, with LL-HLS fallback), AI analytics, events, snapshots, clips, optional cloud recording, notifications, reports and billing.
- A separate **Super Admin** panel manages all tenants.
- Tenant isolation must hold for 10, 100 and 1,000+ tenants.

The first plan was rejected because it listed decisions without closing the architectural gaps. This version closes every gap in owner brief B (Parts A–K, sections 1–32). Each gap now has one of two outcomes:
- a concrete design covering components, data model, API, UI, phase, acceptance tests, external dependencies and risk; or
- an explicit deferral.

Good decisions from the first plan are kept: MediaMTX, the outbound edge, RLS isolation, opaque sessions, recorder secrets kept only on the edge, the simulated recorder and the RAM guard.

**How it was produced:**
1. Five research areas were checked against upstream sources.
2. Three design tracks were written, then eight gap-closure annexes, one per area.
3. These were consolidated into one decision log, schema, API catalogue, phase plan and test matrix.
4. Three independent adversarial reviews produced 64 findings. 68 of those resolutions were accepted, 1 item stays open, and 128 corrections were applied.
5. A final consistency pass checked for leftover references to removed items.

**Owner choices already made:**
- portable tools on D: without admin rights (no Docker);
- no recorder hardware yet, so a mock recorder is used;
- build Phases 0–8 in this run;
- local git with a commit per gate on a branch, never pushed.

## 0.1 Executive summary

| Measure | Value |
|---|---|
| Brief-B requirements traced | **273 gap rows** over 32 sections. In the first plan: 29 covered, 175 partially covered, 62 missing, 7 deferred. Every row now has a solution, phase, tests and capability status |
| Architecture decisions | **239** (D-001 to D-239), plus 17 lead rulings (L1–L17) |
| Database | **144 tables** in 9 schemas, migrations 0001–0026. **133 are built in P0–P8**; the M1-SIM chain (0001–0013) creates 89 |
| API | **341 operations** across 4 apps. 313 are built in P0–P8. 106 are core: needed for M1-SIM or for isolation, revocation, TLS, secrets and truthful status |
| Acceptance matrix | **157 rows**, covering every source test id, at levels L1–L4 |
| Risks · external needs | **55** risks · **44** external hardware, cloud, provider and legal items |
| Phases | **P0–P8 in this run**. Later: P9 hardware and remote validation, P10 commercial features, P11a production baseline, P11b fleet scale. 75 work packages |

**Main changes from the first plan** (full comparison in section 1):

- **Core-first delivery.**
  - Each phase has a core gate (Gn-core) and a full gate (Gn-full).
  - **M1-SIM** = G0-core…G7-core: signup → site → edge pairing → mock recorder → live WHEP → zone → real inference → event → snapshot → in-app alert. It runs as one automated run with no seeded rows.
  - The brief's section 28 milestone is claimed only as **M1-REAL** (G9-core, P9), on a real recorder from a remote network. There, "remote playback" means live playback from another network. Historical playback from the NVR is a separate feature, validated per recorder model on real hardware.
- **Full hierarchy and permissions.**
  - Platform → Tenant → Company → Site → Edge → Recorder → Channel, with composite tenant keys and RLS on every table.
  - Access scope can be all, sites or cameras, with access groups. Custom roles come in P8.
  - Super Admin is a separate app, process, DB role and cookie, with TOTP. It has no video access unless the tenant grants time-boxed support.
- **Customer lifecycle 1–17.**
  - The password is set only after mailbox proof, which blocks account pre-hijack.
  - Trial, plans, and service profiles: full, limited, paused, read-only, blocked, closing, closed.
  - Suspension is separate from closure. Closure ends in a purge with a deletion certificate.
  - Local NVR recording is never stopped.
- **Edge Connector as a product.**
  - Setup app plus Windows service.
  - Pairing with a code, proof of possession and a 6-digit confirm.
  - Recorder secrets stay only on the edge, protected by DPAPI.
  - A canary login and a recorder-wide lockout circuit protect the recorder.
  - Proxy support, diagnostics, log bundles, uninstall, and a signed revocation notice.
  - Signed A/B updates with rollback in P8 (test key); production signing needs a certificate in P9.
- **Media.**
  - RTSPS over TCP 443, outbound only. A DB-free media agent checks ES256 tickets.
  - **MediaRevocation** stops viewers, support sessions, publishers and AI readers within 5 s of access loss.
  - Recording is off by default; event clips come in P7.
  - Continuous cloud recording (timeline, quota, export, pricing) is designed now and built in P10.
  - Historical NVR playback is designed as an SPI and stays UNAVAILABLE until a recorder model passes on real hardware.
- **AI.**
  - A 12-module registry. Only Person Detection and Restricted Zone Intrusion are built.
  - They are released only with evaluation evidence (WP 6.5b). The other modules show as planned or unavailable, with no fake controls.
  - The capacity model now uses f32, which roughly doubles the earlier AI cost estimate.
- **Honest notifications and billing.**
  - In-app alerts are core; email comes in P7.
  - Web push, SMS and WhatsApp are PROVIDER-DEPENDENT and never show a fake "delivered".
  - Billing uses a payment SPI plus a manual ledger in P5–P8; a real payment provider comes in P10.
  - Non-payment can lower a tenant to "restricted" at most.
- **Security.**
  - Opaque browser sessions and step-up re-auth.
  - A dedicated `app_eraser` role, plus a replay ledger so erasures survive restores.
  - Token type and audience are kept separate.
  - Isolation meta-tests fail on any table or route not on the allowlist.
- **Cloud.**
  - Provider evaluation; dev, staging and prod; DR with proposed RPO/RTO; immutable `home_region` for data residency.
  - P11a (production safety baseline) comes before any live revenue; P11b (fleet scale) comes last.
  - No compliance or certification claim is made.
- **Truthful status.**
  - Capability status and test result are separate.
  - `max_status.py` caps any run that used a simulator at PASS-SIMULATED.
  - L4 scale results can never be written by a local script.

**What approval authorises, in two steps:**
1. **Immediately:** `git init` in `D:\AI Vision` on branch `build/poc-phases-0-8`, then the full design annexes written to `docs/delivery/` and committed. No downloads, no code. Then I stop so you can review them.
2. **After you confirm the annexes:**
   - the Table A downloads in section 18 (about 1.1 GB, each SHA-256 verified, into `.tools` and `.local`);
   - building P0–P8 core-first (section 16), with local commits only;
   - a stop for your review after G8.

**Not authorised by this approval:**
- Table B downloads (I will ask separately, before WP 6.5b and WP 8.6);
- any cloud resource, real device or signing key;
- real payments, or SMS or email to real people;
- pushing to any remote.

**Nothing blocks the start.** Three owner decisions have proposed defaults that apply unless you change them:
- Jurisdiction "review" status only flags the tenant; there is no manual approval gate.
- The Viewer role has no `evidence.read`.
- The core scope time box is checked after WP 0.2.

All open items are in section 23.

## 0.2 Where each required deliverable is

| # | Deliverable | Here | Full version written in step 1 |
|---|---|---|---|
| 1 | Original vs revised plan comparison | Section 1 | (complete here) |
| 2 | Complete gap analysis | Section 2 | `docs/delivery/GAP_MATRIX.md` |
| 3 | Revised system architecture | Sections 3, 9, 11, 12 | `docs/ARCHITECTURE.md` and area documents |
| 4 | Revised database ER diagram | Section 4 | `docs/delivery/DB_SCHEMA.md` |
| 5 | Revised networking diagram | Section 5 | `docs/NETWORKING.md` |
| 6 | Revised Edge Connector architecture | Section 6 | `docs/EDGE_CONNECTOR.md` |
| 7 | Revised media streaming architecture | Section 7 | `docs/MEDIA_STREAMING.md` |
| 8 | Revised AI processing architecture | Section 8 | `docs/AI_ENGINE.md` |
| 9 | Revised frontend and Super Admin architecture | Section 10 | `docs/FRONTEND.md` |
| 10 | Complete API plan | Section 15 | `contracts/api_catalogue.yaml`, `docs/API_SPECIFICATION.md` |
| 11 | Revised development phases | Section 16 | `docs/delivery/PHASES.md`, `WORKPACKAGES.md`, `gates.yaml` |
| 12 | Detailed acceptance test matrix | Section 17 (validation levels in section 14) | `docs/delivery/ACCEPTANCE_MATRIX.md` |
| 13 | External hardware and infrastructure requirements | Section 18 | `docs/delivery/EXTERNAL_NEEDS.md` |
| 14 | Technical risk register | Section 19 | `docs/delivery/RISK_REGISTER.md` |
| 15 | Final architecture decision log | Section 20 | `docs/delivery/DECISIONS_LOG.md` (with rationale, vocabularies, timings, aliases) |

Final file names follow the brief-B document list (section 16.5).

## 1. Original plan versus revised plan

| Topic | Original plan | Revised plan | Reason |
|---|---|---|---|
| Phase span | Phases 0-8; Phase 9 out of scope | P0-P11b (P11 split into P11a production baseline before live revenue and P11b fleet scale); this run builds P0-P8; P9-P11b fully defined with 15 fields | Commercial product needs hardware, commercial and production phases designed now; no live revenue before G11a-core |
| Gate model | One gate per phase | Gn-core and Gn-full taken only from gates.yaml and x-core; core packages first; M1-SIM = G0..G7-core; the brief milestone is M1-REAL (G9-core) | Live video first without dropping completion work (L5) |
| Gate 4 | WHEP + HLS fallback + grid + recovery all required | G4-core WHEP on 2 channels, recovery, revoke, wrong-tenant after F0-F16; HLS, grid, stats, placement G4-full; F17 opens WP 7.5; F18/F19 in P8 unless P0-6 shows both pumps fail | Shortest path; HLS still required to close P4 |
| First milestone | Event, snapshot, clip, notification in Phase 7 | M1-SIM = signup to in-app alert on a mock recorder and loopback node (T-SCL-21), never called the brief milestone; M1-REAL (P9) on real equipment is; event ingest and snapshot in P6-core | Brief B section 28 chain without overclaiming simulated evidence |
| Tenant hierarchy | Tenant with sites; company implicit | Platform, Tenant, Company (default), Site, Edge, Recorder, Channel with composite keys | Brief B section 1 cardinalities without re-keying later |
| Camera-level permission | Site scope only (SiteScope) | scope_mode all/sites/cameras, access groups with re-auth, AccessScope on every repository, outbox channel_id and audience, shared-object scope rule | Brief B 3 and 10; stops SSE and alert leaks between cameras |
| Open video on access loss | Ticket expiry mostly | MediaRevocation in the same transaction for viewer, support, publish and AI sessions; kick <= 5 s when the agent is synced; media_ack pending/confirmed; every session kicked after 900 s stale | Immediate, honest revocation |
| Viewer ticket IP | API-side or pin-on-renew variants | Agent pins first-seen IP; IP change opens new audited session | CGNAT/dual-stack honesty without weakening |
| Recording flag | record for all streams, 60 min buffer | record false by default; hot-add only for clip or continuous cameras (F17 first task of WP 7.5, re-add after MediaMTX restart); continuous off by default | Consent, cost and privacy (L1) |
| Continuous recording | Cut, absent | Designed now, built P10: schedule, quota, timeline, export, gaps, usage; paid use after G11a-core | Brief B 9.C must be designed |
| Event rules | rule_id = ai_configuration_id; single config | app.ai_rules per camera; severity, schedule, cooldown, confirm on rules; layout saved atomically | Several rules per camera (L2) |
| AI scope in build | One implemented module | person_detection + restricted_zone_intrusion core with release evidence from WP 6.5b; entry/exit rules and line crossing gated; 10 non-available modules at G6-core (9 if line_crossing is released), counted from the registry seed, with DB-enforced evidence chain | Testable, no fake controls; release evidence inside G6-core |
| AI availability words | available/planned/disabled | planned \| unavailable \| available plus tenant view | Brief B 11 vocabulary |
| Zone storage | viewBox 0..1, hex colour | 0..1 of coded frame with DAR-aware distances, colour tokens, shared TS/Python vectors | Resolution and DAR change must not corrupt zones |
| Snapshots and evidence gates | Phase 7 | objectstore, checksum-bound evidence slots, snapshots and consent gate P6-core; clips, gallery, exports P7-full | M1-SIM needs a snapshot; consent is core to evidence |
| Notification channels | In-app and email adapter | in-app core; email P7; web push PROVIDER-DEPENDENT(P9); SMS/WhatsApp P10 sandbox 'not_configured'; webhook deferred | Provider honesty (L7) |
| Exports | CSV only, multiple export tables | One export_jobs (events, report, audit, evidence bundle, recording range, tenant data) built only by the backend worker from DB rows, every object re-hashed, manifest with ES256 JWS | No duplicate tables; signed evidence export off the exposed media host |
| Support access | support grants only | Ticket + grant (cameras in support_grant_cameras, no offered state, admin withdraw), reauth, 1-16 cameras, max 4 h, cross-border consent derived from admin country, 403 grant_inactive, both audit chains, no impersonation | Brief B 3 and 21 |
| Billing | Subscription and entitlements, billing 'cut' | service_profile, usage metering (0014), quotes/changes via definers, invoices and dunning in P5-P7, provider in P10 with live keys after G11a-core; local recording never stopped | Commercial SaaS with safe failure modes |
| Metering store | usage_events plus health_samples | usage_checkpoints + usage_metrics fed by media.stream_stats_5m, exactly once | One stats table (L6) |
| Suspension | suspend/activate only | Profiles full/limited/paused/read_only/blocked/closing/closed; single writer; human-only non-payment stop; suspension orthogonal to closure with a legal_order guard instead of a purge hold; protect actions allowed in restricted profiles | Consistent enforcement; suspension cannot be escaped by closure |
| Edge network path | MediaMTX forward over RTSPS, FFmpeg fallback | Plus MediaRelay interface (direct only if P0-6 shows both pumps fail, else P8 with CONNECT; WSS P9); production media TLS verified by fingerprint or relay, never the OS store; proxy resolution; TLS-inspection detection with update_only mode | Firewalled and proxied sites |
| Edge updates | Remote update button cut | Signed A/B update and rollback in P8 with test key (additive N/N-1 state.db, rollback keeps the live file); trust_bundle releases and update_only mode; signing certificate P9; update-only mode for old protocol | Brief B 6 lifecycle; a CA change cannot strand the fleet |
| Edge components | Single process with Setup UI | edge-setup launcher, service core, updater split; operator pipe; privileges NT SERVICE\AIVisionEdge | Two logical components without duplicate secret handling |
| Recorder uniqueness | UNIQUE(edge, host, port) | device_uid per site, channel_key per recorder, nullable edge with reassignment and relocation | IP swaps and multi-edge sites |
| Local edge permissions | None | allow_forwarding and allow_ai per channel, local or delegated, enforced both sides; local mode offered only after WP 5.6 | Brief B 6 customer control |
| Compatibility claims | Labels in registry | Trigger requires passing L2 run on the same firmware; append-only test runs; untested firmware shown | No unsupported claim |
| Status vocabulary | PASS-* labels | Capability status and test result are separate, capped by max_status.py (simulated[] caps at PASS-SIMULATED) and validation level L1-L4 | Overclaim impossible (L17) |
| Region and residency | Undecided | home_region chosen at registration, immutable, enforced by composite FKs and claim filters; site country and subdivision; jurisdictions.yaml, cell model, UAE blocked | Brief B 20-21; residency enforced by schema |
| Database migrations | 0001-0014 in critic order | Linear 0001-0026, 0001-0013 = M1-SIM chain, expand/contract lint, no down-migration, definer policies and erasure class per table | Core-first build order |
| Admin application | Screens as listed | Page registry, admin paths map, capacity, dunning, support queue, edge releases; column-grant canary; admin activation and TOTP reset by single-use token only | Brief B 3 and 25 |
| RAM guard | Refuse below 700 MB, 20 min lock wait | Warn 700, refuse 200 MB or 90 % commit; 480 s then exit 75; P0-8 Profile M footprint with staged M1-SIM fallback; browser closed for G4/G6 | PC has about 1 GB free; M1 must fit or run staged |
| Documents | 22 documents | 30 canonical + README, DEPLOYMENT_GUIDE, TROUBLESHOOTING, phase reports, ADRs, gates.yaml, GAP_MATRIX, REVIEW_LOG, external-needs, runbooks; 8 core documents in G0-core; 3 pointer files | Brief B section 29 list, no duplicate content |
| Scale and cost | Not modelled | Capacity model with L/E/M tags (f32 AI default, 5 node budgets, N+1 at 70 %), B1-B7 on PC, L4-A/B/C P9, L4-D/E P11b; no capacity claim | Brief B section 27 |

## 2. Gap analysis (every brief-B requirement)

Each row gives:
- its status in the first plan: **C** covered, **P** partially covered, **M** missing, **D** deferred;
- the requirement;
- the solution (shortened);
- the phase (● = core, needed for M1-SIM or for safety);
- the capability status;
- the acceptance tests.

Rows merged during review keep all their source ids, joined with `+`. In `GAP_MATRIX.md`, each row also lists where the solution lives (components, DB, API, UI) and its external dependencies and risk.

### 2.1 Summary by brief section

| Section | C | P | M | D | Note |
|---|---|---|---|---|---|
| 1 Multi-client architecture | 0 | 3 | 1 | 0 | Isolation base and hierarchy are core in P1-P2 and i18n is P1 completion; growth beyond 10 tenants stays CLOUD-DEPENDENT until L4-D/E in P11b. |
| 2 Customer lifecycle | 0 | 5 | 5 | 0 | Signup to live is core in P2-P6, with the password set only at /register/complete; renewal, plan change, export, closure, recovery and tickets are P5-P8 completion. |
| 3 Super Admin and customer admin | 0 | 8 | 1 | 0 | Admin API, token activation, data boundary and camera-level scope are core from P2; admin screens come later; support video only through P8 grants; the two-app split is carried by FE-B25-1. |
| 4 Recorder integration scope | 1 | 1 | 1 | 0 | Recorder-only scope is core in P3; DVR video loss is simulated in WP 3.7; coax and PoE behaviour is HARDWARE-DEPENDENT(P9). |
| 5 Customer networking | 1 | 5 | 5 | 0 | Outbound-only stance, target policy, WSD and plane split are core; proxy, TLS inspection, VLAN and DHCP land in P5-P8; long-haul row EDGE-B5-15 added from MED-21 and CF-16. |
| 6 Edge Connector | 1 | 13 | 2 | 0 | Identity, pairing, revocation, credential store and version negotiation are core in P3; service, installer, updates, uninstall and Linux are P8; code signing is PROVIDER-DEPENDENT(P9). |
| 7 Recorder discovery and compatibility | 1 | 3 | 0 | 0 | Discovery, adapter SPI and channel mapping are core in P3 (Dahua in WP 3.7); evidence registry in P5; no vendor is marked supported before an L2 run in P9. |
| 8 Live streaming | 3 | 6 | 1 | 0 | WHEP, renewal, codec gate, recovery, bitrate guard and L1 latency are G4-core; HLS, grid, placement and tunnels follow in P4-P9; SRT is DEFERRED(P11b). |
| 9 Recording management | 1 | 4 | 6 | 1 | Recorder stays read-only from P3; event clips are P7 with backend-worker export; continuous recording is P10 core, off by default, paid use only after G11a-core. |
| 10 Camera management | 2 | 5 | 3 | 0 | Identity, status dimensions, AI status, edit/remove and camera views are core in P4-P6; search, bulk, schedules and settings inheritance are completion. |
| 11 AI module registry | 0 | 8 | 3 | 2 | Evidence-gated 12-module registry is core in P6; only person and intrusion are released via WP 6.5b; line crossing is gated; the rest are DEFERRED(P10) or UNAVAILABLE. |
| 12 Zone and rule editor | 1 | 4 | 2 | 0 | Polygon editor, normalised geometry, atomic layout save and revisions are core in P6; entry, exit and line tools are P6 completion. |
| 13 AI processing pipeline | 0 | 9 | 2 | 0 | Real-inference pipeline, sampling, leases, fencing and labelled accuracy run are core in P6; GPU and metrics are completion; shadow/canary DEFERRED(P10); field accuracy P9. |
| 14 Event management | 1 | 5 | 0 | 0 | Event record and ingest are P6 core and the filtered list is P7 core; ack/resolve, history, export and storm guard are P7 completion. |
| 15 Notifications | 1 | 5 | 2 | 1 | In-app alert is P7 core; email is P7 completion with real delivery PROVIDER-DEPENDENT; SMS/WhatsApp PROVIDER-DEPENDENT(P10); web push PROVIDER-DEPENDENT(P9). |
| 16 Evidence management | 3 | 3 | 1 | 1 | MEDIA-B16-05 merged into SEC-B19-16 and SEC-B19-13 into MEDIA-B16-02; uploads via evidence slots (D-155), exports only in the backend worker (D-068); gallery UI is FE-B16-1. |
| 17 Subscription and billing | 0 | 6 | 2 | 1 | B17.2, B17.5 and FE-B17-1/2/3 merged; plan changes via definers (D-046), invoices P7, provider SPI P10 with live keys only after G11a-core (D-237); local CCTV never stopped (D-045). |
| 18 Usage and cost management | 0 | 3 | 2 | 1 | FE-B18-1 merged into SAAS-B18.1; AI meters P6, GPU meter CLOUD-DEPENDENT, cost pools P11b; recording usage DEFERRED(P10). |
| 19 Security architecture | 6 | 7 | 2 | 0 | B19-02/03 merged; B19-13 moved to MEDIA-B16-02, B19-15 to SEC-B20-10; FE-B3-2, OPS-B2/B19-EVT and SEC-B20-08 merged in; step-up, MediaRevocation and secrets always core. |
| 20 Cloud infrastructure and deployment | 1 | 6 | 1 | 0 | B20-03/04 merged; B20-07 merged into SEC-B22-03, B20-08 into SEC-B19-14, SCALE-A-scale into B20-06; production baseline P11a before revenue, fleet P11b; no multi-region claim. |
| 21 Data residency and compliance | 0 | 5 | 3 | 0 | Residency bound by composite region FKs (D-036, ISO-17); cross-border derived from admin country plus consent (D-065); checklist generated from jurisdictions.yaml, no legal claim. |
| 22 Reliability and observability | 1 | 5 | 1 | 0 | SEC-B22-06 merged into SEC-B20-10, SEC-B20-07 into B22-03, FE-B22-1 into B22-07; stale health = unknown; dead jobs only via definers without payload. |
| 23 Database architecture | 0 | 12 | 0 | 0 | Rows added per CF-12 (no area covered B23); audit logs see SEC-B19-12, RLS see SEC-B19-06; recordings tables DEFERRED(P10); definer matrix D-221 and eraser classes D-222. |
| 24 API specifications | 0 | 7 | 0 | 0 | Rows added per CF-12; api_catalogue.yaml is the single source; per-endpoint limits, audit and leak tests sit in SEC-B19-11, B19-12, B19-16; ORC-B32.10 merged into API-B24.01. |
| 25 Frontend applications | 1 | 18 | 3 | 0 | FE rows merged per page (B25-3, B25-9, B10-3, B8-1, B12-x, B15-x, B9-2/3, B2-3, B25-15/16, B-RAM); subscription and usage pages sit in sections 17/18; FE-B1-1 i18n stays in section 1. |
| 26 Four levels of validation | 1 | 4 | 1 | 0 | EDGE-B26 and B26.L2b merged into L2, SCALE-A-P9 and A-MT10 into L4; status caps per D-238; M1-REAL (G9-core) is the first L2+L3 proof. |
| 27 Scalability targets | 1 | 2 | 7 | 0 | B27.b/j merged into B27.a, B27.m into B27.g, B27.n into B27.f; all figures regenerated by model.py with f32 default and stay estimates until L4-A/B/C. |
| 28 Revised phases 0-8 | 1 | 3 | 1 | 0 | B28.b and ORC-B32.11 merged into B28.a; new ORC-B28.f separates M1-SIM (G7-core) from the brief milestone M1-REAL (G9-core); P11 split into P11a/P11b (D-237). |
| 29 Project documentation | 1 | 2 | 0 | 0 | 8 core documents at G0-core, rest at G0-full; CF-11 adds GAP_MATRIX, REVIEW_LOG, external-needs and runbooks; the B32 status-per-feature rule is merged into B29.c. |
| 30 Gap analysis | 0 | 0 | 1 | 0 | Row added per CF-12; ORC-B32.2 merged; matrix generated in WP 0.2 with dead-name check before owner approval. |
| 31 Adversarial review | 0 | 0 | 2 | 0 | Rows added per CF-12; three reviews resolved into D-221..D-239 with 18 owned open items and residual risks. |
| 32 Final deliverables | 0 | 8 | 1 | 0 | Items 2, 10, 11 merged into ORC-B30.1, API-B24.01 and SCALE-B28.a; items 5, 7, 8 grouped into B32.3 and B32.6; SCALE-A20 merged into B32.12. |

### 2.2 Gap matrix

#### B1 Multi-client architecture

| Id | Was | Requirement | Solution | Phase | Status | Tests |
|---|---|---|---|---|---|---|
| SAAS-B1.1+B1.5 | P | Independent per-customer resources; no customer ever sees another's data… | Shared schema, RLS ENABLE+FORCE, composite (tenant_id,id) FKs, NOBYPASSRLS roles; DEFINER_ACCESS-generated… | P1 core; P2 core; extended every… ● | PLANNED(P1); PLANNED(P2) | ISO-01, ISO-02… |
| SAAS-B1.2+B1.3 | P | Hierarchy Platform>Tenant>Company>Site>Edge>Recorder>Channel with… | Tenant 1..n companies (partial unique default), sites.company_id composite FK, site 0..n edges, edge 0..8… | P0 core (docs); P2 core; P3 core… ● | PLANNED(P0); PLANNED(P2) | TEN-01 |
| SAAS-B1.4 | P | 10 customers now, architecture scalable to 100 and 1,000+ companies | Checkpointed 5-min meters; lifecycle jobs batched 500 tenants per run; 4 running jobs per tenant; 1000-tenant… | P5 completion; P8 completion… | PLANNED(P5)… | CAP-02, CAP-07 |
| FE-B1-1 | M | International use: language, locale, timezone, RTL, address, number and… | use-intl with ICU namespaces; en plus pseudo and RTL locales in tests; logical CSS; UTC on the wire, site… | P1 completion; P2 (time display) | PLANNED(P1) | FEX-05 |

#### B2 Customer lifecycle

| Id | Was | Requirement | Solution | Phase | Status | Tests |
|---|---|---|---|---|---|---|
| SAAS-B2.1-4+B2.18 | P | Registration, email verification, company and company-admin creation… | POST /auth/register stores request only (home_region, subdivision, accepted_documents sha256), uniform 202… | P2 core (register, complete… ● | PLANNED(P2) | TEN-02, SCY-06 |
| SAAS-B2.5 | P | Trial or subscription activation | Trial from setting signup.plan_version_id (503 signup_unavailable if none published)… | P2 core (trial at signup); P2… ● | PLANNED(P2) | BIL-03 |
| SAAS-B2.6-11+B2.12-13 | P | Journey steps 6-13: site, edge, recorder, channels, AI, live, alerts… | GET /onboarding/state computes steps[{key,status,blocked_by,href}] from rows only; PATCH stores dismissed… | P2 core (state API); P3 core… ● | SIMULATED-ONLY(P3)… | TEN-03, BIL-06 |
| SAAS-B2.14+B2.15 | M | Subscription renewal, upgrade and downgrade | 15-min quote via billing.quote_change from plan_prices; confirm and cancel definers; apply_change by worker… | P5 completion (changes); P7… | PLANNED(P5); PLANNED(P7) | BIL-02, BIL-03 |
| SAAS-B2.16 | P | Suspension and reactivation | platform_owner only, re-auth, typed ref, reason; suspend_mode orthogonal to closure; recompute_profile writes… | P2 core (API); P2 completion… ● | PLANNED(P2) | TEN-04 |
| SAAS-B2.17a | M | Customer data export | export_jobs kind tenant_data in the backend worker: streaming zip from ObjectStore, each object re-hashed… | P7 completion (export_jobs); P8… | PLANNED(P8) | ISO-14 |
| SAAS-B2.17b | M | Account deletion (company closure and purge) | /company/closure with typed ref and re-auth, 30 d cooling-off (min 7), cancel to status_before_closing… | P8 completion | PLANNED(P8) | TEN-06, OPS-01 |
| SAAS-B2.19 | P | Invitation workflows | Invite with role or custom role and scope{mode,site_ids,camera_ids,group_ids}; re-auth; resend 3/day; scope… | P2 completion | PLANNED(P2) | ISO-06, TEN-05 |
| SAAS-B2.20 | M | Account recovery when the last company admin loses access | Uniform 202 opens a case; out-of-band check; two different platform admins (CHECK approved_by<>handled_by)… | P8 completion | PLANNED(P8) | TEN-07 |
| SAAS-B2.21 | M | Customer support requests (tickets) | support_tickets with public/internal messages; refs the customer explicitly shares (support_ticket_refs) with… | P7 completion; P8 completion… | PLANNED(P7) | ADM-03 |

#### B3 Super Admin and customer admin

| Id | Was | Requirement | Solution | Phase | Status | Tests |
|---|---|---|---|---|---|---|
| SAAS-B3.1 | P | Super Admin: view all customer companies, activate and suspend customers | tenant_overview definer returns tenant, companies, profile and counts within the D-035 column allowlist… | P2 core (API, TOTP, activation)… ● | PLANNED(P2) | ADM-01, TEN-04, SCY-06 |
| SAAS-B3.2 | P | Super Admin: manage subscriptions and plans | Plan versions immutable after publish (publish fails if a required key is missing); plan_prices per interval… | P2 completion (plans); P5… | PLANNED(P5)… | BIL-02, BIL-04 |
| SAAS-B3.3+B3.4 | P | Super Admin: platform usage, camera and recorder totals, edge, media and… | /admin/v1/overview and /usage?group=tenant&meter&top with as_of; edge-health from edge_sessions; media-nodes… | P3-P6 completion (edge, nodes… | PLANNED(P5) | ADM-02, MED-07 |
| SAAS-B3.5 | P | Super Admin: manage AI module availability and the compatibility registry | availability planned\|unavailable\|available; release needs accuracy and latency rows plus evaluator (aiv ai… | P5 completion (compatibility); P6… ● | PLANNED(P6) | AIM-01, REC-03 |
| SAAS-B3.6+B3.7 | P | Super Admin: system errors, platform audit logs and global settings | ops.error_groups by fingerprint (class, route template, count, last request_id; no bodies) plus dead jobs via… | P2 completion (settings, audit)… | PLANNED(P2); PLANNED(P8) | ADM-02, SCY-03 |
| SAAS-B3.8 | M | Super Admin: manage support requests | Admin queue with assignment, internal notes (visibility column under RLS), canned status, SLA timer by… | P7 completion; P8 completion… | PLANNED(P7) | ADM-03 |
| SAAS-B3.9 | P | No unrestricted Super Admin video access; support viewing explicit… | Column allowlist; no admin stream without active grant (403 grant_inactive); grant per ticket, 1-16 cameras… | P2 core (data boundary); P8… ● | PLANNED(P2); PLANNED(P8) | ADM-01, ADM-04 |
| SAAS-B3.10+B3.11 | P | Customer Admin manages own company, sites, users, roles, devices, AI… | Every page bound to a permission via page.meta.ts; custom roles from delegable permissions only (FK to… | P2-P7 completion (pages); P8… | PLANNED(P2); PLANNED(P8) | TEN-05, ISO-07 |
| SAAS-B3.12 | P | Permissions at tenant, site and camera level on every API, list, SSE… | scope_mode all\|sites\|cameras; AccessScope required in every repository, ticket, SSE, notification and export… | P2 core (modes, matrix); P5 core… ● | PLANNED(P2); PLANNED(P5) | ISO-06, ISO-08, ISO-09 |

#### B4 Recorder integration scope

| Id | Was | Requirement | Solution | Phase | Status | Tests |
|---|---|---|---|---|---|---|
| EDGE-B4-1 | P | DVR: analog coax cameras read through the network channel streams the DVR… | camera_channels.input_kind analog\|ip; vendor video-loss status maps to stream_unavailable(video_loss)… | P3 completion (WP 3.7 sim); P5… | SIMULATED-ONLY(P3)… | AC-07, REC-04 |
| EDGE-B4-2 | M | NVR: Ethernet/PoE cameras, possibly isolated PoE network; test each… | Read only the NVR LAN interface, never route or bridge to PoE ports (target_policy); TP-NVR procedure stored… | P5 completion (registry); P9… | HARDWARE-DEPENDENT(P9) | REC-04, REC-03 |
| EDGE-B4-3 | C | Standalone Wi-Fi camera integration is not first-release scope | Adapters require a recorder entity; wizard text says recorders only; no camera-direct flow; such a device… | P3 core ● | PLANNED(P3) | REC-01 |

#### B5 Customer networking

| Id | Was | Requirement | Solution | Phase | Status | Tests |
|---|---|---|---|---|---|---|
| EDGE-B5-1+B5-4 | P | Private LAN addressing, NAT, outbound-only edge; no port forwarding; cloud… | Edge opens only outbound TCP 443 to api, ingest and dl hosts; zero non-loopback listeners, no UPnP… | P3 core; P9 (NAT at L3) ● | PLANNED(P3)… | NET-01, NET-05 |
| EDGE-B5-2 | M | Ethernet and Wi-Fi handling on the edge PC | IfType detection, recorder RTT/loss sampling, NET-WIFI and LAN-ISOLATED codes, Ethernet recommended in the… | P8 completion | PLANNED(P8)… | NET-02 |
| EDGE-B5-3 | M | Subnets, VLANs, network isolation and dual-NIC edge placements | Placements PA camera VLAN, PB routed VLAN with ACL and manual IP, PC dual NIC without routing; GetBestRoute2… | P3 completion (policy); P8… | PLANNED(P8)… | NET-02 |
| EDGE-B5-5+B5-14 | P | Firewall requirements and network failure diagnosis with customer-readable… | Customer endpoint table; read-only INetFwPolicy2 reader and Winsock error map; ordered tree yields one… | P3 completion (map, core codes)… | PLANNED(P3); PLANNED(P8) | NET-02, NET-05 |
| EDGE-B5-6 | M | DNS design for edge connectivity | OS resolver, A/AAAA happy-eyeballs, private-answer and captive-portal detection, NET-DNS codes, no DoH… | P3 completion | PLANNED(P3) | NET-02 |
| EDGE-B5-7+B5-8 | P | DHCP: edge PC lease change and recorder address change | NotifyIpInterfaceChange plus 10 s poll rebinds discovery and redials; recorder relocation by EPR+MAC… | P5 completion (recorder); P8… | SIMULATED-ONLY(P5)… | NET-02, EDG-07 |
| EDGE-B5-9+B5-10 | M | Proxy support for control and media paths | Control: direct, system (WinHTTP machine + PAC) or manual, explicit proxy per client, Basic only. Media… | P4 (F18/F19 only if P0-6 fails)… | SIMULATED-ONLY(P8)… | NET-03, NET-04, MED-08 |
| EDGE-B5-11 | P | TLS-inspection handling | Chain valid only in OS store = inspected: blocked; local audited Accept switch allows control, media then… | P8 completion; P9 (issuance gate… | SIMULATED-ONLY(P8)… | NET-03 |
| EDGE-B5-12 | P | Multicast discovery behaviour and fallbacks | Per-NIC ephemeral sockets, probes at 0 and 1 s, unicast probe, manual IP always offered, opt-in same-/24… | P3 core (WSD in G3-core) ● | SIMULATED-ONLY(P3)… | AC-05 |
| EDGE-B5-13 | C | Separate control and media communication paths | Different host, socket and credential per plane; control loss keeps media running; independent backoff by… | P4 core ● | PLANNED(P4) | MED-01 |
| EDGE-B5-15 | M | Customer in USA, cloud in another region: long-haul RTT, loss and uplink… | Fault-proxy rtt250 (125 ms one-way + 20 ms jitter) in P0-6 and AC-17; 10 s single-TLS-flow check to the… | P0 core (rtt250); P5 completion… ● | PLANNED(P5)… | GOV-01, AC-17, NET-05 |

#### B6 Edge Connector

| Id | Was | Requirement | Solution | Phase | Status | Tests |
|---|---|---|---|---|---|---|
| EDGE-B6-1+B6-8 | P | Setup App and Background Service as separate components; IPC, privileges… | edge-setup.exe unprivileged launcher; Setup UI served by the service on 127.0.0.1 with 60 s code via named… | P3 core (console UI, profile); P8… ● | PLANNED(P3)… | EDG-01, EDG-09 |
| EDGE-B6-2+B6-3 | P | Setup App: pair, discover, add, test, enumerate, select; diagnostics and… | Local flows kept: pair, discover, manual add, credentials entered locally, test, enumerate, select channels… | P3 core (flows); P3 completion… ● | SIMULATED-ONLY(P3)… | AC-05, AC-08, EDG-09 |
| EDGE-B6-4 | M | Setup App: configure forwarding and AI permissions | Per-channel allow_forwarding and allow_ai held at edge, mirrored and enforced both sides (409… | P5 completion (WP 5.6) | PLANNED(P5) | CAM-03 |
| EDGE-B6-5 | P | Windows service: install, auto-start, continuous run, safe restart… | Delayed-auto service, SCM recovery 5/30/60 s, host watchdog (30 s silence restarts core), Job Object… | P3 completion (console host); P8… | SIMULATED-ONLY(P8)… | AC-03, EDG-10 |
| EDGE-B6-6 | C | Service: device auth, recorder connect, RTSP read, forward, heartbeat… | Kept; LIVE supervisor deletes non-running paths before the MediaMTX 5 s retry (D-233); FFmpeg strips audio to… | P3 core; P4 core ● | SIMULATED-ONLY(P3)… | AC-08, MED-01, EDG-08 |
| EDGE-B6-7+B6-21 | P | Signed installer and official HTTPS distribution; chat apps only for a… | PyInstaller onedir + Inno Setup, every PE signed (OV SHA-256 + RFC 3161); unsigned builds refuse the… | P3 (CapabilityNotice only); P8… | PLANNED(P8)… | EDG-05, EDG-10 |
| EDGE-B6-9+B6-10 | P | Encrypted recorder credentials and credential rotation | DPAPI store (LOCAL_MACHINE+entropy fallback by lab test); cloud keeps version and masked hint only; candidate… | P3 core (store); P5 completion… ● | PLANNED(P3)… | EDG-01, EDG-02, EDG-10 |
| EDGE-B6-11+B6-12 | P | Device identity, pairing expiry and device key rotation | Two P-256 keys, dt+jwt device token via private_key_jwt; pairing code 15 min, single use, burn at 5, 6-digit… | P3 core (identity, expiry); P8… ● | PLANNED(P3); PLANNED(P8) | AC-04, EDG-03 |
| EDGE-B6-13+B1/B6 | P | Re-pair, hardware replacement and recorder reassignment between edges | Before P8: revoke + new pairing + reassign (epoch+1, credentials superseded, 409… | P5 completion (reassign); P8… | PLANNED(P5); PLANNED(P8) | EDG-06 |
| EDGE-B6-14 | P | Device revocation and local wipe | Crypto-erase only on rev+jws RevocationNotice bound to device_id and jkt (key certified by an offline update… | P3 core (notice); P4 core (media… ● | PLANNED(P3); PLANNED(P4) | AC-19, ISO-09 |
| EDGE-B6-15 | P | Upload bandwidth test and network diagnostics | edge.bandwidth_test: two POSTs sharing test_id, 10 s or 25 MB, once per 10 min, p50/p10/RTT inflation… | P5 completion (ingest check); P8… | PLANNED(P8)… | NET-02 |
| EDGE-B6-16 | P | Multiple recorders and channels per edge with limits | 8 recorders; 8/16/32 streams by host tier (default 16); session_budget 4 while unmeasured, +1 per clean 10… | P3-P4 completion; P9 (scale) | PLANNED(P4)… | EDG-08 |
| EDGE-B6-17+B6-18 | P | Edge-cloud version compatibility, signed updates and rollback | Cloud accepts N and N-1 (180 d notice), frozen bootstrap API, update_only mode, golden transcripts… | P3 core (negotiate); P8 core… ● | PLANNED(P3)… | EDG-04, EDG-05 |
| EDGE-B6-19 | P | Structured edge logging | JSON-lines schema, 10 MB x 10 files, 14 d, Windows Event Log ids 1000-1099, redaction property test; bundle… | P3 completion | PLANNED(P3) | EDG-09 |
| EDGE-B6-20 | M | Customer-controlled uninstall | Offline-safe uninstaller with keep/wipe choice, crypto-erase DEK first, deregister, remove firewall rules and… | P8 completion; P9 (install proof) | PLANNED(P8)… | EDG-09 |
| EDGE-B6-22 | P | Linux edge support as a planned capability | Hardened systemd unit, .deb, LoadCredentialEncrypted, netlink watcher, same update manifest with os=linux… | P8 completion (unit tests); P9… | PLANNED(P8)… | EDG-10 |

#### B7 Recorder discovery and compatibility

| Id | Was | Requirement | Solution | Phase | Status | Tests |
|---|---|---|---|---|---|---|
| EDGE-B7-1+B7-4 | C | ONVIF discovery, manual IP, ONVIF auth, profiles, RTSP acquisition, stream… | Kept: discovery, ONVIF auth order, unauthenticated identity check before any credential, one canary per… | P3 core; P9 (L2) ● | SIMULATED-ONLY(P3)… | AC-05, AC-06, AC-08 |
| EDGE-B7-2 | P | Extensible vendor adapters: generic ONVIF/RTSP, Hikvision, Dahua | Keys onvif, hikvision, dahua, generic_rtsp; SPI v1 with caps(), identity(), clock(); in-tree signed adapters… | P3 core (onvif, generic… ● | SIMULATED-ONLY(P3)… | REC-01, REC-02 |
| EDGE-B7-3 | P | Channel mapping | channel_key unique per recorder (partial UNIQUE WHERE deleted_at IS NULL), channel_no display only; missing… | P3 core (mapping); P5 completion… ● | SIMULATED-ONLY(P3) | AC-07 |
| EDGE-B7-5+B7-6 | P | Compatibility registry with evidence, validation status and… | Five tested_status values plus validation_level; append-only recorder_test_runs; trigger: supported needs a… | P5 completion; P9 (L2 evidence) | PLANNED(P5)… | REC-03 |

#### B8 Live streaming

| Id | Was | Requirement | Solution | Phase | Status | Tests |
|---|---|---|---|---|---|---|
| MEDIA-B8-01+B8-02+B8-03 | P | End-to-end CCTV-to-browser flow with separate control, media and playback… | Plane table (host, protocol, auth, owner, failure effect, timing) per hop; separate hosts, credentials… | P4 core; P6 core (AI path); P10… ● | PLANNED(P4) | MED-01, AC-12 |
| MEDIA-B8-04+B8-13 | C | Media plane: stream authentication, health, reconnection and interruption… | Tickets, epochs and supervisor FSM kept; stream_sessions.transport; backoff by cause (transport cap 8 s plus… | P4 core ● | PLANNED(P4) | AC-09, AC-17 |
| MEDIA-B8-05+B8-06 | C | Browser playback: WebRTC/WHEP, HLS/LL-HLS fallback and playback token… | Ladder UDP > ICE-TCP > LL-HLS; view ticket 12 min, make-before-break renewal from exp - max(90 s, 3x… | P4 core (WHEP, renewal); P4… ● | PLANNED(P4)… | MED-02, ISO-12 |
| MEDIA-B8-07 | P | Multiple concurrent viewers | maxReaders 64 per path, 2 media sessions per viewer session; placement checks max_readers (WHEP+HLS+AI) and… | P4 core (caps); P4 completion… ● | PLANNED(P4)… | MED-03, CAP-03 |
| MEDIA-B8-08 | P | Stream quality monitoring | Agent 5 s samples with kbps_60s and bitrate guard (1.5x estimate for 5 min = degraded; hard 8,000 kbps)… | P4 core (guard); P4 completion… ● | PLANNED(P4); PLANNED(P5) | MED-04 |
| MEDIA-B8-09+B8-10 | C | Keep MediaMTX unless tests show it insufficient; validate RTSPS ingest and… | MediaMTX 1.21.4 kept; F0-F16 P4 entry gate; RTSPS TCP 443 only, plain RTSP publishers kicked <= 5 s; hook p99… | P4 core; P8 core (leak matrix) ● | PLANNED(P4) | GOV-01, AC-09, ISO-11 |
| MEDIA-B8-11 | P | TCP and firewall compatibility; no single protocol for every network | Matrix N1 direct RTSPS 443, N2 CONNECT relay (F20), N3 RTSP-in-WSS (F21 spike P8, build P9), SRT only per… | P4 completion (N1); P8 completion… | SIMULATED-ONLY(P8)… | NET-04, NET-05 |
| MEDIA-B8-12 | P | Codec compatibility: H.264, H.265, B-frames, GOP, encrypted streams, audio | H.264 without B-frames; agent 4 s loopback probe writes gop_ms, has_b_frames, fps; GOP <= 2 s ok, 2-4 warn… | P4 core; P9 (H.265, real… ● | PLANNED(P4)… | MED-05 |
| MEDIA-B8-14 | M | Latency and packet-loss validation | Epoch-ms bit-block channel decoded on a player canvas gives glass-to-glass latency; shaper for rate, latency… | P4 core (L1); P9 (L3) ● | PLANNED(P4)… | MED-06, NET-05 |
| MEDIA-B8-15 | P | Media node model: placement, capacity, drain and failover | Node FSM registering/active/draining/down/retired; down only if report > 60 s and edge forwards fail… | P4 completion (placement); P8… | PLANNED(P4)… | MED-07 |

#### B9 Recording management

| Id | Was | Requirement | Solution | Phase | Status | Tests |
|---|---|---|---|---|---|---|
| MEDIA-B9A-01 | M | Customer recorder keeps local recording; never claim control of its… | Read-only adapters with a verb-allowlist repo test; no billing, suspension or revocation touches the NVR… | P3 core (read-only test); P5… ● | PLANNED(P3)… | REC-02 |
| MEDIA-B9A-02 | M | Historical playback from the recorder is separate and validated per model | HistoricalPlayback SPI designed (ONVIF Profile G, ISAPI, Dahua); no route or command until per-model L2… | P5 completion (labels); P9… | UNAVAILABLE… | RCD-01 |
| MEDIA-B9B-01+B9B-03 | P | Rolling video buffer and event-clip durability | pathDefaults.record=false; agent hot-adds record path only for rec_mode buffer/continuous (F17), re-adds <=… | P7 completion (F17, buffer); P10… ● | PLANNED(P7); DEFERRED(P10) | EVD-01, AC-15, RCD-06 |
| MEDIA-B9B-02+B9B-04 | C | Event clip: pre/post-event capture, object storage, link to event, camera… | Window [max(start-pre, trigger-30 s), trigger+post] <= 60 s, pre 5, post 15; lease-only claim; POST… | P7 completion | PLANNED(P7) | AC-15, EVD-05 |
| MEDIA-B9C-01+B9C-13 | D | Optional continuous cloud recording per camera, off by default and… | recording_configs enabled=false; PUT needs entitlement recording.continuous, site continuous_recording… | P6 core (event_evidence consent)… ● | DEFERRED(P10) | RCD-02, EVD-04 |
| MEDIA-B9C-02+B9C-07 | M | Recording segment pipeline, recording health and gap reporting | MediaMTX fMP4 60 s files uploaded by the agent via per-object signed URLs (no store credentials), idempotent… | P10 core ● | DEFERRED(P10) | RCD-03 |
| MEDIA-B9C-03 | M | Continuous recording schedules | time_schedules (ScheduleV1, one evaluator) in site timezone; backend expands 24 h of UTC windows into agent… | P10 core ● | DEFERRED(P10) | RCD-03 |
| MEDIA-B9C-04+B9C-08 | P | Retention settings with plan and legal caps, and automatic deletion | Effective = min(configured, plan cap, country cap); shortening after 24 h with preview; expiry in 1000-key… | P7 completion (evidence); P10… ● | PLANNED(P7); DEFERRED(P10) | EVD-02, RCD-04 |
| MEDIA-B9C-05+B9C-06 | P | Storage estimation and storage quota with over-quota behaviour | GB/day = kbps x 0.0108 x hours/24 x 1.01 from measured p50 (else probe, else default), acknowledged; separate… | P10 core ● | DEFERRED(P10) | RCD-04 |
| MEDIA-B9C-09+B9C-10 | M | Playback timeline and historical search by time and event | Timeline API and VOD playlist with EXT-X-MAP byte ranges; viewer_sessions.mode=playback; each segment… | P10 core ● | DEFERRED(P10) | RCD-05 |
| MEDIA-B9C-11 | M | Video export of event clips and recording ranges | All export kinds run in the backend worker: streaming zip from ObjectStore, every object re-hashed, ES256 JWS… | P7 completion (bundles); P10 core… ● | PLANNED(P7); DEFERRED(P10) | EVD-03, RCD-06 |
| MEDIA-B9C-12 | P | Recording usage tracking and pricing implications | Meters recording_seconds, storage_bytes.recording, upload and playback bytes, export minutes; cost table with… | P10 core ● | DEFERRED(P10) | RCD-04 |

#### B10 Camera management

| Id | Was | Requirement | Solution | Phase | Status | Tests |
|---|---|---|---|---|---|---|
| OPS-B10-1+B10-2 | P | Stable camera ID, customer name, site, recorder, channel number, group… | UUIDv7 id; channel_key identity, a re-enumerated deleted channel gets a new id; user name editable, recorder… | P5 core (identity); P5 completion… ● | PLANNED(P5) | CAM-01, ISO-07 |
| OPS-B10-3+B10-7 | P | Online/offline status, stream status, last successful frame and last error | Independent online and stream (CameraStatus) dimensions; online only from fresh cloud bytes; any status older… | P4 core (derive); P5 core (UI) ● | PLANNED(P4); PLANNED(P5) | AC-20, CAM-01, FEX-03 |
| OPS-B10-4 | P | Resolution, codec, FPS, bitrate and main/sub-stream per camera | Every value {value,source,as_of,stale}; ranking cloud probe, AI decode, edge probe; fps null when unmeasured… | P4 core (probe); P5 completion… | PLANNED(P5)… | CAM-01 |
| OPS-B10-5+AI-B10/11.S | M | Honest AI status per camera | Ordered derivation not_enabled, blocked(reason), scheduled_off, waiting_stream, waiting_capacity, starting… | P6 core ● | PLANNED(P6) | AC-20, AIM-10 |
| OPS-B10-6 | M | Recording status per camera | recording{local=recorder_managed_not_reported, event_clips on\|off, cloud_continuous}; continuous shows not… | P5 completion (static); P10 core… ● | PLANNED(P5); DEFERRED(P10) | REC-02 |
| OPS-B10-8 | C | Rename, forwarding and AI on/off, stream profile, reconnect, remove | One PATCH edit path (forwarding or AI off kicks via MediaRevocation, media_ack); DELETE in one transaction… | P4 core (PATCH, reconnect); P5… ● | PLANNED(P4); PLANNED(P5) | CAM-03, ISO-09 |
| OPS-B10-9+B10-10 | P | Camera search, filters and bulk operations | URL filter contract, keyset cursor, tenant/site btrees, bounded LIKE with leakproof predicates (no pg_trgm… | P5 completion | PLANNED(P5) | CAM-02 |
| OPS-B10-11 | M | Camera schedules for forwarding and AI | app.time_schedules with ScheduleV1 evaluator (TS port); 10 s tick; cloud enforces stop by assignment, epoch… | P5 completion (forwarding); P6… | PLANNED(P5) | CAM-04 |
| OPS-B10-12 | P | Camera-specific AI settings | Four-level effective value: module default, tenant, site (ai_module_defaults), camera (NULL = inherit), then… | P6 completion | PLANNED(P6) | AIM-07 |
| OPS-B10-13 | C | Responsive camera grid and detailed single-camera view | Single-camera live view with stats, overlay, snapshot and events rail; LiveGrid 1/4/9/16 capped by… | P4 core (single view); P4… ● | SIMULATED-ONLY(P4)… | CAM-05, MED-03 |

#### B11 AI module registry

| Id | Was | Requirement | Solution | Phase | Status | Tests |
|---|---|---|---|---|---|---|
| AI-B11.1+B11.11 | P | AI module registry of 12 modules; unreleased ones Planned/Unavailable, no… | 12 canonical keys seeded; availability planned\|unavailable\|available; available needs a released version with… | P6 core ● | PLANNED(P6) | AIM-01 |
| AI-B11.2 | P | Model and model version per module | ai_models and ai_model_versions with sha256, format, input; YOLOX-Tiny 416 pinned f32; approve blocked while… | P6 core ● | PLANNED(P6) | AIM-02 |
| AI-B11.3 | P | Licensing per module incl. code, weights and dataset lineage | code_license, weights_license, dataset_lineage[], commercial_review on ai_models; approve blocked unless… | P6 completion | PLANNED(P6) | AIM-03 |
| AI-B11.4+B11.6 | P | Input, resolution, FPS, CPU/GPU and tracking requirements per module | requirements jsonb on module version: min_fps, rec_fps, input, min_person_h, compute, tracking… | P6 core (requirements); P6… ● | PLANNED(P6) | AIM-01 |
| AI-B11.5 | P | Configuration, confidence threshold and event rules per module | Versioned JSON Schema per rule type; presets high/balanced/strict mapped by operating_points per model… | P6 core ● | PLANNED(P6) | AIM-04 |
| AI-B11.7 | P | Performance benchmarks per module | Benchmark protocol; ai_evaluations kind latency produced in WP 6.5b; release requires it; cells show 'not… | P6 core (WP 6.5b); P9 (L4-B GPU) ● | PLANNED(P6)… | CAP-01, CAP-04 |
| AI-B11.8 | M | Supported camera profiles per module | Profiles V1/V2 in supported_profiles; worker accumulates person-height median, source fps and frame age… | P6 completion | PLANNED(P6)… | AIM-04 |
| AI-B11.9+B13.12 | M | False-positive handling per module and feedback from event status | fp_policy per module version; false_positive needs reason_code on event_actions (422 reason_required); counts… | P6 completion (fp_policy); P7… | PLANNED(P7); DEFERRED(P10) | EVN-01 |
| AI-B11.10 | P | Module enablement per platform, plan and tenant | Order: platform availability, plan entitlement ai.module.<key>, tenant activation (ai.manage, scope all… | P6 core ● | PLANNED(P6) | AIM-03 |
| AI-B11.M1+B11.M6 | P | Initial tested modules: Person Detection and Restricted Zone Intrusion | person_detection 1.0.0 (presence, zone optional) and restricted_zone_intrusion 1.0.0 share inference… | P6 core ● | SIMULATED-ONLY(P6)… | AC-12, AIM-09a |
| AI-B11.M12 | M | Line Crossing module | Line zone kind with direction on ai_rules; side-of-line algorithm with shared vectors; line_crossing 1.0.0… | P6 completion | SIMULATED-ONLY(P6) | AIM-09b, AIM-08 |
| AI-B11.M2,3,7,8,9,11 | D | Helmet, vest, vehicle, PPE, crowd and loitering modules | Registry rows planned with candidates, datasets and rules recorded; evaluator interfaces ready; vehicle first… | P10 completion | DEFERRED(P10) | AIM-01 |
| AI-B11.M4,5,10 | D | Fire, smoke and fall detection modules | Marked unavailable with reason; candidates recorded (fall: YOLOX-Pose tiny); assistive-only after independent… | P10 completion (review only) | UNAVAILABLE | AIM-01 |

#### B12 Zone and rule editor

| Id | Was | Requirement | Solution | Phase | Status | Tests |
|---|---|---|---|---|---|---|
| AI-B12.1+B12.3 | P | Zone editor: polygon draw, edit, delete, multiple zones, rename, colour… | Zones belong to the camera, rules reference zones; SVG editor with vertex table, keyboard, undo 100… | P6 core ● | PLANNED(P6) | AIM-04 |
| AI-B12.2 | P | Editor drawn over camera video | VideoBackdrop live or still; container aspect = DAR, SVG viewBox 1000 x 1000/DAR; reference frame (snapshot… | P6 core ● | SIMULATED-ONLY(P6) | AIM-05 |
| AI-B12.4+FE-B12-2 | M | Entry, exit and line-crossing rules with line tool and direction | Rule types zone_entry/zone_exit on the zone FSM (observed outside first); two-point line, side… | P6 completion | SIMULATED-ONLY(P6) | AIM-08, AIM-09b |
| AI-B12.5 | C | Restricted-zone rule with schedule, cooldown, minimum duration… | ai_rules carry severity, schedule_id, min_duration, confirm_n/m, cooldown; RuleForm from JSON Schema ranges… | P6 core (rule params); P6… ● | PLANNED(P6) | AIM-04, AIM-08 |
| AI-B12.6 | P | Normalised coordinates that survive resolution change | Points 0..1 of the coded frame, 5 decimals; distances in (x*DAR, y); stream_signature compare: identical ok… | P6 core ● | SIMULATED-ONLY(P6) | AIM-05, AIM-06 |
| AI-B12.7+B12.9 | P | Documented frontend-to-backend-to-worker zone path with validation | PUT ai-layout with If-Match writes config_version and revision atomically; renew delta to the worker… | P6 core ● | PLANNED(P6) | AIM-07, AIM-04 |
| AI-B12.8 | M | Zone versioning so past events stay explainable | Immutable ai_config_revisions; event keeps config_version and its detail draws that revision; old-config… | P6 core (revisions, event view)… ● | PLANNED(P6) | AIM-07 |

#### B13 AI processing pipeline

| Id | Was | Requirement | Solution | Phase | Status | Tests |
|---|---|---|---|---|---|---|
| AI-B13.1+B13.13 | P | AI pipeline from ingest to notification, with real inference in final… | Full RTSP > edge > cloud > worker path; provenance (model sha, counters) on every event; fake detector only… | P6 core ● | SIMULATED-ONLY(P6)… | AC-12 |
| AI-B13.2+B13.3 | P | Processing FPS, frame sampling, queues, back-pressure and frame dropping | Camera fps = max of active configs (1-10), module min, capacity clamp; capture-time token sampler; mailbox… | P6 core ● | PLANNED(P6) | AIM-10 |
| AI-B13.4 | P | Worker concurrency and horizontal scaling | platform.ai_workers with capacity, devices, models_ready, state; fair sticky claim joined on tenant… | P6 core; P11b (worker-level lease) ● | PLANNED(P6)… | AIM-11, ISO-17, CAP-04 |
| AI-B13.5 | P | Model loading and warm-up | sha256 check on every start, compile, 20 warm-ups, golden detection assert; failure gives no leases, state… | P6 core ● | PLANNED(P6) | AIM-02 |
| AI-B13.6 | P | GPU/CPU selection and batching | Measured auto-select between OpenVINO and ORT, precision pinned f32; bf16/int8 only as separately evaluated… | P6 completion; P9 (L4-B); P10… | PLANNED(P6)… | AIM-02, CAP-04 |
| AI-B13.7 | P | Event deduplication and cooldown | Claim returns resume[] restoring cooldown and adopting the open event; source_key unique, same rule +-5 s… | P6 core ● | PLANNED(P6) | AIM-11 |
| AI-B13.8 | P | Worker failure handling and fencing | Lease TTL 30 s, renew 10 s; fence on events (advanced fence: triggered_at <= lx + 5 s); offline grace 15 min… | P6 core ● | PLANNED(P6) | AIM-11 |
| AI-B13.9 | M | Model update strategy | platform.ai_rollouts resolved in ai_claim; P6 has one seeded full row plus rollback-to-previous (workers pick… | P6 completion (rollback); P10… | PLANNED(P6); DEFERRED(P10) | AIM-12 |
| AI-B13.10 | P | AI processing metrics and per-tenant usage | Prometheus metric set; meters ai_camera_seconds, ai_frames, ai_infer_ms, ai_cpu_ms, ai_gpu_ms with… | P6 completion | PLANNED(P6) | BIL-06 |
| AI-B13.11+B13.F | M | Accuracy evaluation on labelled clips and on real cameras | WP 6.5b: blind labels by agent B (hash committed before inference), dev/sealed split, event and box P/R with… | P6 core (WP 6.5b); P9 (field) ● | SIMULATED-ONLY(P6)… | AIM-09a, AIM-13 |
| AI-B11/13.N | P | Non-biometric AI policy | Model task CHECK (detect, keypoint), no embedding fields, dependency denylist, track ids unlinkable across… | P6 completion | PLANNED(P6) | AIM-03 |

#### B14 Event management

| Id | Was | Requirement | Solution | Phase | Status | Tests |
|---|---|---|---|---|---|---|
| OPS-B14-1+B14-2 | P | Event record: tenant, site, camera, recorder, module, rule, type… | events carry ref, site, channel, recorder, edge, rule_id (ai_rules), zone, module_key+version… | P6 core (fields, snapshot); P7… ● | PLANNED(P6); PLANNED(P7) | AC-13, AC-14, EVN-01 |
| OPS-B14-3+B14-4 | P | Event status, acknowledgement, resolution information and event history | State machine with If-Match (412 on race), idempotent repeats, resolution_code, reopen rule, system… | P7 completion | PLANNED(P7) | EVN-01 |
| OPS-B14-5 | P | Event search with date, site, camera, module and severity filters | Keyset paging, default 24 h, max 400 d, capped totals, leakproof predicates, AccessScope filter (no existence… | P7 core (list, filters) ● | PLANNED(P7) | EVN-02 |
| OPS-B14-6 | P | Event export | export_jobs kind events (csv/jsonl) in the backend worker; 2 running per tenant, 5/h per member, <= 100k… | P7 completion | PLANNED(P7) | ISO-14 |
| OPS-B14-7 | P | Event deduplication, storm protection and outage correlation | Storm guard 60 events/h per camera and rule with suppressed_count and one event_storm notice; edge or… | P7 completion | PLANNED(P7) | EVN-03 |
| OPS-B14-8 | C | Event retention | event_days >= max(snapshot, clip days); evidence deleted first in batches by app_eraser; audit summary per run | P7 completion | PLANNED(P7) | EVD-02 |

#### B15 Notifications

| Id | Was | Requirement | Solution | Phase | Status | Tests |
|---|---|---|---|---|---|---|
| OPS-B15-1+B15-12 | P | Provider-independent notification adapters; credentials outside source… | NotificationProvider SPI with typed SendResult and contract suite; platform.notification_providers holds… | P7 completion | PLANNED(P7) | NOT-01, NOT-02 |
| OPS-B15-2+FE-B15-1 | C | In-app notification channel and live alerts | notifications UNIQUE(tenant,event,member,type) committed with event fan-out; outbox audience and channel_id… | P7 core ● | PLANNED(P7) | AC-16, ISO-08 |
| OPS-B15-3 | P | Email notification channel | File sink in dev; stdlib smtplib adapter (4 threads, TLS verified) reporting accepted, never delivered; login… | P7 completion; P10 completion… | PLANNED(P7)… | NOT-01, NOT-06 |
| OPS-B15-4+B15-5 | D | SMS and WhatsApp notification channels | SPI plus sandbox adapter recording not_configured, never delivered; contact_points with OTP and opt-out… | P10 completion | PROVIDER-DEPENDENT(P10) | NOT-07, NOT-02 |
| OPS-B15-6+FE-B15-3 | M | Web push notification channel | Designed in-house (RFC 8030/8291/8292, own VAPID key, push-only service worker, generic payload, endpoint… | P9 | PROVIDER-DEPENDENT(P9) | NOT-05, NOT-06 |
| OPS-B15-7+B15-8+B15-13 | P | Customer, site and camera notification preferences and rules, incl. quiet… | notification_settings (tenant, site) and member notification_preferences with mandatory critical and quiet… | P7 completion | PLANNED(P7) | NOT-03, NOT-04 |
| OPS-B15-9 | M | Severity-based escalation | Steps per rule (wait, target, channel) snapshotted at start; notification_escalations is its own queue; ack… | P7 completion | PLANNED(P7) | NOT-03 |
| OPS-B15-10 | P | Notification cooldown and duplicate prevention | Cooldown keyed (rule, camera, event_type) by atomic conditional upsert; content dedupe key without rule id… | P7 completion | PLANNED(P7) | NOT-04 |
| OPS-B15-11 | P | Retry, delivery status and failed-delivery handling | Delivery FSM (accepted is not delivered); attempts table; per-channel expiry (email 6 tries, expires 6 h)… | P7 completion | PLANNED(P7) | NOT-04 |

#### B16 Evidence management

| Id | Was | Requirement | Solution | Phase | Status | Tests |
|---|---|---|---|---|---|---|
| MEDIA-B16-01 | C | Snapshot capture | AI worker writes clean, overlay, thumb at event time; manual and reference frames via frames/claim; each… | P6 core ● | PLANNED(P6) | T-MEDIA-43, T-SCL-14 |
| MEDIA-B16-06 | C | Event clips stored as evidence | Media agent cuts [max(start-pre, trigger-30 s), trigger+post] <= 60 s from buffer; claim at trigger+post+4 s… | P7 completion (F17 opens WP 7.5) | PLANNED(P7) | T-MEDIA-24… |
| MEDIA-B16-09 | D | Optional continuous recording as an evidence source | Off by default per camera; recording_configs with continuous_recording consent per site; 60 s fMP4 segments… | P10 (paid use needs G11a-core) | DEFERRED(P10) | T-MEDIA-27..31… |
| MEDIA-B16-02 | P | Secure preview and signed download access (incl. 19 secure evidence access) | 5 min URLs minted per open with tenant and camera scope rechecked at mint and fs redeem; access-batch <= 100… | P6 core preview; P7 batch and… ● | PLANNED(P6) | T-MEDIA-44, T-SEC-19… |
| MEDIA-B16-03 | P | Evidence retention and deletion | evidence.expire (10 min) sets deleting; worker --queue erasure (app_eraser, S3 eraser key) removes all… | P7 completion; replicas P8 | PLANNED(P7) | T-MEDIA-32… |
| MEDIA-B16-07 | M | Evidence export | export_jobs kind evidence_bundle built only by the backend worker: streaming zipfile from ObjectStore, every… | P7 completion | PLANNED(P7) | T-MEDIA-40, T-SEC-20… |
| MEDIA-B16-08 | P | Evidence audit trail and integrity | sha256 declared at slot issue; complete requires store checksum = declared (integrity ok); hash written to… | P6 core hash; P7 audit; P8 re-hash ● | PLANNED(P6) | T-MEDIA-45, T-SEC-17… |
| MEDIA-B16-04 | C | Object storage abstraction: local filesystem in dev, S3-compatible in… | One ObjectStore contract for fs (exclusive create, hash) and S3; buckets per class and region incl. replicas… | P6 core ● | PLANNED(P6) | T-MEDIA-47, ISO-15 |

#### B17 Subscription and billing

| Id | Was | Requirement | Solution | Phase | Status | Tests |
|---|---|---|---|---|---|---|
| SAAS-B17.1 | P | Pricing dimensions and monthly/annual plans without hardcoded prices | catalog.plan_prices per plan version: component bound to a feature or meter, flat, per_unit_licensed or… | P5 completion | PLANNED(P5) | T-SAAS-13, T-SAAS-14… |
| SAAS-B17.3 | P | Trial, expiry, suspension, grace periods and restriction policy | States trialing..cancelled feed service_profile (only billing.recompute_profile writes); non-payment caps at… | P2 core (trial, suspend API… ● | PLANNED(P2) | T-SAAS-06, T-SAAS-08… |
| FE-B17-1 | P | Upgrade, downgrade and renewal: change engine and subscription screens | Quote (15 min) via billing.quote_change from plan_prices, then confirm_change; upgrade now, downgrade at… | P5 completion | PLANNED(P5) | T-SAAS-14, T-SAAS-15… |
| SAAS-B17.4 | M | Invoices and payment history | billing.invoices and invoice_lines with gapless number per series at issue; credit notes; HTML view P7, PDF… | P7 completion | PLANNED(P7) | T-SAAS-20, T-SAAS-21… |
| SAAS-B17.6 | M | Usage alerts | usage.eval every 15 min compares usage with limits at configurable thresholds (1-5, default 70/90/100 %) in… | P5 in-app; P7 email | PLANNED(P5) | T-SAAS-26, BIL-07 |
| SAAS-B17.7 | P | Over-limit handling | Entitlements checked only on create, enable, invite, accept, confirm and export; never on reconnect, renew… | P2 core (create checks); P5… ● | PLANNED(P2) | T-SAAS-12, T-SAAS-16… |
| SAAS-B17.8 | P | Illustrative Starter, Business, Enterprise; no hardcoded prices or limits | Dev seed rows flagged illustrative without prices; signup uses setting signup.plan_version_id, none published… | P2 core ● | PLANNED(P2) | T-SAAS-13, T-SAAS-06 |
| SAAS-B17.9 | D | Payment provider abstraction; real payment integration deferred | BillingProvider SPI with ManualBillingProvider (P5-P8), no card data; P10 hosted checkout and… | P10 (sandbox after G9-core; live… | PROVIDER-DEPENDENT(P10) | T-SAAS-23, T-SAAS-24… |
| SAAS-B17.10 | P | Billing failure never terminates customer local CCTV recording | Recorder adapters read-only; repo test fails on any recorder write or record-control call; billing and… | P3 core; L2 proof P9 ● | PLANNED(P3)… | T-SAAS-09, T-SAAS-25… |

#### B18 Usage and cost management

| Id | Was | Requirement | Solution | Phase | Status | Tests |
|---|---|---|---|---|---|---|
| SAAS-B18.1 | P | Track cameras, streams, bandwidth, storage, clips, users, edges, sites per… | Every 5 min one transaction reads agent counters, advances usage_checkpoints and writes media.stream_stats_5m… | P5 completion | PLANNED(P5) | T-SAAS-27, T-SAAS-28… |
| SAAS-B18.2 | M | Stream bitrate, AI processing time and GPU usage | Agent kbps_60s gives ingest avg and peak; /internal/v1/ai/runtime carries cumulative ai_camera_seconds… | P5 bitrate; P6 AI meters; GPU P10 | PLANNED(P6)… | T-SAAS-28, T-AI-42… |
| SAAS-B18.3 | D | Continuous recording usage | recording_seconds and storage_bytes.recording reserved in contracts; rows written only once P10 recording… | P10 | DEFERRED(P10) | T-SAAS-28… |
| SAAS-B18.4 | M | Cost attribution per customer | platform.cost_rates (dated, basis invoice\|list_price\|estimate) x meters = direct cost (P8); missing rate… | P8 direct; P11b shared pools | PLANNED(P8) | T-SAAS-43, BIL-06 |
| SAAS-B18.5 | P | Configurable quotas | Typed catalog.features; plan_entitlements int, bool or text plus overage_policy; metered features with a… | P2 limits; P5 metered quotas | PLANNED(P5) | T-SAAS-12, T-SAAS-26… |
| SAAS-B18.6 | P | Platform admins identify which customer consumes which resources | GET /admin/v1/usage ranks tenants per meter (storage_bytes, ingest, AI time) with drill to site and channel… | P5 completion | PLANNED(P5) | T-SAAS-28, T-SAAS-29… |

#### B19 Security architecture

| Id | Was | Requirement | Solution | Phase | Status | Tests |
|---|---|---|---|---|---|---|
| SEC-B19-01 | P | Authentication strengthened: step-up re-auth, admin and member MFA | sessions.reauth_at + POST /auth/reauth (10 min, TOTP when enrolled, 403 reauth_required); REAUTH_OPS from… | P2 core (step-up, admin TOTP); P8… ● | PLANNED(P2) | T-SEC-01, T-SEC-02… |
| SEC-B19-02 | C | Session management and CSRF protection | Opaque sessions, __Host- cookies, idle 12 h / 14 d, stage mfa\|full (admin enroll\|mfa\|full); CSRF =… | P2 core ● | PLANNED(P2) | T-SEC-03, T-SEC-04… |
| SEC-B19-04 | C | RBAC and site-level permissions | Permission catalogue (noun.verb, level, delegable) with require(); AccessScope sites mode on every repository… | P2 core ● | PLANNED(P2) | T-SEC-05, ISO-06… |
| SEC-B19-05 | M | Camera-level permissions on every API, SSE, notification, export and media… | scope_mode all\|sites\|cameras (<=500) via AccessScope on every repo; outbox audience scope\|member\|tenant with… | P2 core (scope, deny); P5 cameras… ● | PLANNED(P2) | T-SEC-06..09… |
| SEC-B19-06 | C | PostgreSQL RLS and composite tenant keys | RLS ENABLE+FORCE, composite (tenant_id,id) keys, roles without superuser incl. app_eraser; definer policies… | P1 core ● | PLANNED(P1) | T-SEC-10, ISO-01… |
| SEC-B19-07 | C | Device identity and pairing tokens | Pairing code 15 min, single use, burn at 5; two P-256 keys with proof of possession; 6-digit match typed in… | P3 core ● | PLANNED(P3) | T-SEC-11, T-EDGE-21… |
| SEC-B19-08 | C | Recorder credential encryption | Edge vault AES-GCM under a DPAPI-wrapped key; core entry in the edge Setup UI; dashboard entry sealed in… | P3 core; P5 sealed entry and… ● | PLANNED(P3) | T-SEC-12, EDG-02… |
| SEC-B19-09 | P | Media authentication and short-lived playback tickets | ES256 mt+jwt, aud media, node-bound: view and support 12 min, ai 6 h, publish 24 h, memory only; agent pins… | P4 core ● | PLANNED(P4) | T-SEC-13, T-SEC-14… |
| SEC-B19-10 | C | Device revocation | Revoke ends WS and media in one transaction via MediaRevocation; crypto-erase only on rev+jws… | P3 core notice; P4 core media kick ● | PLANNED(P4) | T-SEC-15, T-EDGE-24… |
| SEC-B19-11 | P | Rate limits | DB counters (ops.rate_limits) for security kinds only, in-process token bucket for general API, viewer create… | P2 core; P4 media; P8 full table ● | PLANNED(P2) | T-SEC-16, T-MEDIA-50… |
| SEC-B19-12 | P | Audit logging coverage | Hash-chained audit_logs with category and correlation_id; display labels in audit.actor_labels outside the… | P1 core chain; P8 coverage; P11a… ● | PLANNED(P1) | T-SEC-17, SCY-03 |
| SEC-B19-14 | M | Secret rotation, key management and secrets management (incl. 20 secrets) | Keyring AIV_KEYS_DIR/<purpose>/<kid> pending\|active\|retiring, reload <= 30 s; each process loads only… | P1 core keyring; P8 rotation… ● | PLANNED(P1) | T-SEC-21, T-SEC-22… |
| SEC-B19-16 | P | Test every API and media access path for cross-tenant leakage | Matrix auto-enumerates every route of 4 ASGI apps x 5 principals (404, byte-identical); MEDIA_SURFACES diffed… | P2 core, extended every phase to… ● | PLANNED(P2) | T-SEC-05, T-SEC-06… |
| SEC-B19-17 | P | Super Admin video support access separately authorised, time-limited… | Grant needs ticket and company-admin [R]; 1-16 rows in support_grant_cameras, max 4 h, 2 streams, narrowing… | P8 completion | PLANNED(P8) | T-SAAS-32, T-SAAS-33… |
| SEC-B19-18 | P | Threat model, security headers and supply chain | STRIDE table over 12 trust boundaries; exact nonce CSP, HSTS and Permissions-Policy with snapshot test; CSP… | P1 core headers; P8 full; P11a… ● | PLANNED(P1) | T-SEC-29, T-SEC-30… |

#### B20 Cloud infrastructure and deployment

| Id | Was | Requirement | Solution | Phase | Status | Tests |
|---|---|---|---|---|---|---|
| SEC-B20-01 | P | Development, staging and production environments | Dev profiles on this PC (A, M) with HTTPS dev CA; AIV_ENV guard: production start fails on dev-only flags… | P1 dev; P8 deploy files; P11a… | PLANNED(P1)… | T-SEC-31, SCY-05 |
| SEC-B20-02 | M | Cloud provider evaluation and region selection | Provider matrix with list prices; recommendation only: single flat-egress VM in an Indian region for PoC… | P9 | CLOUD-DEPENDENT(P9) | T-SEC-32, OPS-05 |
| SEC-B20-03 | P | DNS, TLS certificates and reverse proxy with ingest on 443 | Hosts app., api., admin., dl., <node>-<region>.ingest/.media; CAA+DNSSEC; ACME renew at 1/3 life, alert < 25… | P8 files; P9 run | CLOUD-DEPENDENT(P9) | T-SEC-14, T-SEC-33… |
| SEC-B20-05 | P | API, media gateway, AI worker, PostgreSQL and object storage deployment | P9 single VM: HAProxy, Caddy, API, MediaMTX+agent pair, AI worker, self-hosted PG 18.7, managed S3; P11a… | P9 single VM; P11a production… | CLOUD-DEPENDENT(P9) | T-SEC-34, T-SEC-35… |
| SEC-B20-06 | P | Load balancing and horizontal scaling of API, media, AI, jobs… | API stateless least-conn; media nodes never behind an LB, placed by budgets and drained via PATCH (epoch+1)… | P4 placement; P8 drain; P11b fleet | CLOUD-DEPENDENT(P11b) | T-SEC-36, T-MEDIA-20… |
| SEC-B20-09 | P | CI/CD with environments, approvals, migrations and rollback | Build once and sign; staging, approval, restore point, expand migration, rolling deploy, canary… | P1 lint core; P8 files; P11a run… | CLOUD-DEPENDENT(P11a) | T-SEC-38, T-SEC-39… |
| SEC-B20-10 | P | Backup, backup encryption and verification, PITR, DR with RPO/RTO proposals | P8 pg_dump piped to age (2 recipients), weekly scratch restore with catalog test, audit verify and… | P8 dump and restore test; P9… | PLANNED(P8)… | T-SEC-24, T-SEC-25… |
| SEC-B20-11 | C | No multi-region production readiness claim until implemented and tested | One cell per region (DB, API, workers, media, AI, buckets, keys); v1 runs one cell, no cross-cell identity… | P2 parser; P11b cells | DEFERRED(P11b) | T-SEC-41, T-SCL-50 |

#### B21 Data residency and compliance

| Id | Was | Requirement | Solution | Phase | Status | Tests |
|---|---|---|---|---|---|---|
| SEC-B21-01 | P | Customer country and cloud processing region | Register takes country, subdivision and home_region from GET /regions; sites.country NOT NULL and subdivision… | P2 core ● | PLANNED(P2) | T-SAAS-04, T-SEC-42… |
| SEC-B21-02 | M | Data residency binding of media, AI, evidence and backups | home_region immutable; composite FKs stream_assignments(tenant_id,region)->tenants(id,home_region) and… | P2 core FKs; P4 core claim… ● | PLANNED(P4)… | ISO-17, T-SEC-44… |
| SEC-B21-03 | M | Cross-border video transfer rules | Signup writes cross_border consent when region country differs from tenant country; grant definer derives… | P2 signup consent; P8 support… | PLANNED(P8) | T-SEC-44, T-SEC-28… |
| SEC-B21-04 | P | Retention and deletion: country caps, user and tenant erasure | Effective retention = min(configured, plan cap, country cap) from catalog.retention_caps; erasure by… | P7 caps; P8 erasure and closure | PLANNED(P7) | T-MEDIA-32, T-SEC-45… |
| SEC-B21-05 | M | Consent, notices and legal acceptance | app.consent_records (tos, dpa, privacy, aup, event_evidence, continuous_recording, support_access… | P2 legal acceptance; P6 core… ● | PLANNED(P2) | T-MEDIA-42, T-SEC-46… |
| SEC-B21-06 | P | Access logs | Audit category access for evidence views, downloads, exports, support grant use and logins (no separate… | P8 completion | PLANNED(P8) | T-SEC-18, SCY-03 |
| SEC-B21-07 | P | Evidence export and customer data ownership | export_jobs kind tenant_data (full\|metadata\|evidence) with [R]: 1 running and 1 full per 7 d, file 7 d… | P7 exports; P8 tenant_data | PLANNED(P8) | T-SAAS-35, T-SAAS-36… |
| SEC-B21-08 | P | Compliance review checklist: GDPR, DPDP, US states and other jurisdictions | SECURITY_DESIGN section 'Data residency and compliance checklist (not legal advice)' generated from… | P2 file; P8 pages | PLANNED(P2) | T-SEC-47, T-SCL-55 |

#### B22 Reliability and observability

| Id | Was | Requirement | Solution | Phase | Status | Tests |
|---|---|---|---|---|---|---|
| SEC-B22-01 | C | Edge, recorder, camera and stream health | Pure status derivation with reason, since and freshness; agent posts 5 s, DB writes changed or > 60 s old… | P3-P5 core ● | PLANNED(P4) | T-SEC-48, T-EVT-02… |
| SEC-B22-02 | P | Media gateway, AI worker, database and storage health | ops.component_heartbeats for every instance; synthetic probes: hook self-test, S3 put/get on a probe prefix… | P8 completion | PLANNED(P8) | T-SEC-48, T-SCL-51… |
| OPS-B22-N | P | Notification delivery health and dead-letter visibility | Delivery metrics by channel and outcome, circuit state, oldest queued age and dead count; accepted is not… | P7 deliveries; P8 metrics and… | PLANNED(P7) | T-EVT-44, T-EVT-48… |
| SEC-B22-03 | P | Structured logs, metrics, tracing, SLIs and alerts (incl. 20 monitoring) | JSON logs redacted, with correlation_id from P1; /metrics without tenant labels; OTel no-op unless endpoint… | P1 core logs; P8 rules; P11a stack ● | PLANNED(P1)… | T-SEC-37, T-SEC-49… |
| SEC-B22-04 | P | Reconnection and circuit breakers | Backoff by cause: transport cap 8 s plus staggered retry on network change, admission denial cap 60 s, WS 10… | P3 edge WS; P4 core media; P8… ● | PLANNED(P4) | T-MEDIA-05… |
| SEC-B22-05 | P | Job retries and dead-letter handling | jobs.jobs keeps error_class, dead_at and resolution; admin list, retry and discard only via definers… | P8 completion | PLANNED(P8) | T-SEC-51, OPS-03 |
| SEC-B22-07 | M | Incident diagnostics, correlation ids and client error reporting | request_id and correlation_id carried through API, outbox, jobs, agents; correlation lookup API… | P1 ids; P8 lookup and client… | PLANNED(P8) | T-SEC-52, T-FE-42… |

#### B23 Database architecture

| Id | Was | Requirement | Solution | Phase | Status | Tests |
|---|---|---|---|---|---|---|
| DB-B23.01 | P | Tenants, companies and sites | platform.tenants (home_region immutable, service_profile, suspend_mode orthogonal to closure); app.companies… | P1-P2 core ● | PLANNED(P2) | T-SAAS-03, T-SCL-22… |
| DB-B23.02 | P | Users, roles, permissions, memberships and invitations | identity.users; memberships (scope_mode, status); invitations; catalog.roles, permissions (level, delegable)… | P1-P3 core; P8 custom roles ● | PLANNED(P2) | T-SAAS-10, T-SAAS-11… |
| DB-B23.03 | P | Plans, subscriptions, entitlements and usage metrics | catalog.features, plans, plan_versions, plan_entitlements, plan_prices; billing.subscriptions… | P1-P2 core; P5 and P7 completion ● | PLANNED(P2) | T-SAAS-12, T-SAAS-13… |
| DB-B23.04 | P | Edge devices, pairing tokens, recorders, compatibility, channels, streams… | edge_devices, keys, pairing tokens; recorders device_uid per site, nullable edge; channel_key partial UNIQUE… | P3-P4 core; P5 completion ● | PLANNED(P3) | T-EDGE-60, T-EDGE-47… |
| DB-B23.05 | P | AI modules, model versions, configurations, zones and rules | catalog.ai_modules, ai_module_versions, ai_models, ai_model_versions, ai_evaluations; app.ai_configurations… | P6 core ● | PLANNED(P6) | T-AI-01, T-AI-17… |
| DB-B23.06 | P | Events, evidence, snapshots, video clips, recordings and retention policies | app.events (source_key unique, rule_id -> ai_rules), append-only event_actions, event_evidence links… | P6 core; P7 completion; P10… ● | PLANNED(P6); DEFERRED(P10) | T-EVT-17, T-EVT-18… |
| DB-B23.07 | P | Notifications, notification preferences and delivery attempts | app.notifications inbox (0013, end of M1 chain); 0016 settings, preferences, rules with targets, steps… | P7 core inbox; P7 completion… ● | PLANNED(P7) | T-EVT-30, T-EVT-38… |
| DB-B23.08 | P | Support tickets and support grants | app.support_tickets, support_ticket_messages (visibility), support_ticket_refs (typed, per-kind permission)… | P7 tickets; P8 grants and ref open | PLANNED(P7) | T-SAAS-30, T-SAAS-31… |
| DB-B23.09 | P | Relationships, foreign keys, indexes and unique constraints | STD PK (tenant_id,id); composite fk/fk3 FKs; ON DELETE NO ACTION default, CASCADE only for pure children… | P0 design; P1 core ● | PLANNED(P1) | T-SCL-52, ISO-01… |
| DB-B23.10 | P | Migrations | One linear chain 0001-0026 (0001-0013 = M1 chain); expand, contract or data headers linted; contract at least… | P0 map; P1 core tooling ● | PLANNED(P1) | T-SEC-38, T-SCL-52… |
| DB-B23.11 | P | Deletion behaviour and data retention | Each table classed delete\|anonymise\|retain in expected_catalog.py (unlisted = CI failure)… | P1 helper; P7 expiry; P8 purge ● | PLANNED(P1) | TEN-06, T-SAAS-38… |
| DB-B23.12 | P | No unnecessary tables without a clear use case | 13 tables removed (D-075) and 36 rejected designs mapped to replacements; each new table states why_new… | P0 | PLANNED(P0) | T-SCL-52, GAP_MATRIX… |

#### B24 API specifications

| Id | Was | Requirement | Solution | Phase | Status | Tests |
|---|---|---|---|---|---|---|
| API-B24.01 | P | Per-endpoint spec: method, schemas, auth, authz, ownership, errors… | contracts/api_catalogue.yaml is the only source: method, path, request, response, x-permission, own, rl… | P1 core tool; frozen per phase ● | PLANNED(P1) | T-FE-01… |
| API-B24.02 | P | Authentication, authorization and tenant ownership per API surface | Prefixes /api, /edge, /internal, /admin each own app, DB role, host and scheme; ownership codes (T, S, C, C+… | P1-P2 core ● | PLANNED(P2) | T-SEC-05, T-SEC-06… |
| API-B24.03 | P | Validation, error codes, idempotency, concurrency and paging | RFC 9457 with codes from contracts/errors.py, extra fields forbidden; Idempotency-Key stored 24 h… | P1 core; P2 idempotency ● | PLANNED(P1) | T-FE-44, T-SEC-57 |
| API-B24.04 | P | Customer onboarding, tenancy and user APIs | POST /auth/register (no password) and /register/complete; GET /regions, /legal/documents; GET… | P2 core; P3 onboarding page… ● | PLANNED(P2) | T-SAAS-04, T-SAAS-05… |
| API-B24.05 | P | Edge pairing, recorder, camera and streaming APIs | Pairing codes and confirm (secret once), /edge/v1/pairing/{start,prove,poll}, oauth/token, ws, desired… | P3-P4 core; P5 completion ● | PLANNED(P3) | T-EDGE-21, T-EDGE-63… |
| API-B24.06 | P | AI, events, evidence and notification APIs incl. internal worker APIs | /ai/modules, PUT /cameras/{id}/ai-layout (If-Match, atomic, revision); internal ai leases claim, renew… | P6 core; P7 core list and inbox… ● | PLANNED(P6) | T-AI-01, T-AI-09… |
| API-B24.07 | P | Subscription, usage and Super Admin APIs | /subscription, /plans, /entitlements, /subscription/changes(/preview), /invoices, /payments, /usage/*… | P2 core (admin auth, tenants… ● | PLANNED(P2) | T-SAAS-13, T-SAAS-15… |

#### B25 Frontend applications

| Id | Was | Requirement | Solution | Phase | Status | Tests |
|---|---|---|---|---|---|---|
| FE-B2-1 | P | Login, registration, verification, reset, invitation and account recovery… | /register collects country, subdivision, home_region (GET /regions) and accepted documents; password and name… | P2 core; P8 recovery ● | PLANNED(P2) | T-FE-08, T-SAAS-04… |
| FE-B2-2 | P | Onboarding wizard from signup to live video and AI | Wizard renders server-computed steps from GET /onboarding/state with blocked(code); PATCH stores only… | P2 API; P3 core page ● | SIMULATED-ONLY(P3) | T-FE-09, T-SAAS-07… |
| FE-B25-7 | P | Company settings, sites, data export and closure pages | SiteForm with IANA timezone, country prefilled, subdivision; delete [R], 409 lists edges, recorders, cameras… | P2 core sites; P6 consents; P8… ● | PLANNED(P2) | T-FE-10, T-FE-34… |
| FE-B25-8 | P | Edge management and recorder management pages | Edge tabs status, recorders, commands, diagnostics, logs, version; pairing dialog with countdown and 6-digit… | P3 core; P5 sealed entry; P8… ● | SIMULATED-ONLY(P3) | T-FE-11, T-FE-12… |
| FE-B10-1 | P | Camera management pages | CameraTable with section 10 fields as {value, source, as_of}; URL filters and facets; groups; schedules tab… | P4 list core; P5 core detail and… ● | SIMULATED-ONLY(P5) | T-FE-13, T-EVT-10… |
| FE-B10-2 | P | Live monitoring: single view, grid, renewal, fallback and quality stats | WhepClient with timeout max(8 s, gop_ms+3 s), make-before-break renewal, no HLS fallback while ICE flows… | P4 core single view; G4-full grid… ● | SIMULATED-ONLY(P4) | T-FE-14, T-FE-15… |
| FE-B11-1 | P | AI modules catalogue and zone and rule editor pages | ModuleCatalog cards (no controls when planned or unavailable); /cameras/[id]/ai: SVG in DAR viewBox… | P6 core; line and entry/exit P6… ● | PLANNED(P6) | T-FE-18, T-FE-19… |
| FE-B14-1 | P | Events and alerts pages: list, detail, inbox, preferences, rules… | /events with URL filters and virtual rows; detail with zones of its revision and ActionTimeline; bell, inbox… | P7 core list and inbox; P7… ● | PLANNED(P7) | T-FE-23, T-FE-24… |
| FE-B16-1 | P | Evidence page: secure preview, signed download, delete and export | Gallery fetches a fresh access URL per open (no URL lists), lightbox, partial and expired tiles, 'No evidence… | P6 core preview in event detail… | PLANNED(P7) | T-FE-28, T-MEDIA-44… |
| FE-B9-1 | M | Recording playback, settings and local NVR versus cloud recording… | Camera page shows three panels: recorder local recording ('Reported by recorder'), event clips, continuous… | P5 three panels; P10 timeline and… | PLANNED(P5); DEFERRED(P10) | T-FE-29, T-MEDIA-22… |
| FE-B25-10 | P | Reports page | Report cards events_summary, camera_uptime, ai_activity and usage from camera_daily_stats; ranges in site… | P7 completion | PLANNED(P7) | T-FE-30, T-EVT-46… |
| FE-B3-1 | P | Users and roles pages with tenant, site and camera scope | ScopePicker all/sites/cameras with access groups (cameras mode P5); effective-access preview; read-only role… | P2 completion; P5 cameras mode… | PLANNED(P2) | T-FE-31, T-SAAS-10… |
| FE-B2-4 | M | Support pages: tickets, shared references, grant approval | /support list, new ticket (category, priority, shared refs to camera, event, diagnostic, log bundle, export)… | P7 completion; P8 grants | PLANNED(P7) | T-FE-35, T-FE-36… |
| FE-B25-11 | P | Admin: customer management, subscription management, platform overview | Admin login, TOTP and activation screens; tenants list and detail (allowlisted columns); SuspendDialog… | P2 full (WP 2.5); P5 overview; P7… | PLANNED(P2) | T-FE-37, T-FE-27… |
| FE-B25-12 | P | Admin: edge health, media health, AI usage and storage usage | /edge-health (P3), /media with node budgets, fill and drain (P4 read, P8 actions), /ai workers, modules… | P3-P8 | PLANNED(P5) | T-FE-37, T-SCL-57… |
| FE-B25-13 | P | Admin: recorder compatibility, system configuration, audit logs, support… | RegistryEditor disables supported without a passing L2 run; /config typed settings, retention caps, legal… | P2 settings, audit; P5 registry… | PLANNED(P2) | T-FE-37, T-FE-36… |
| FE-B25-1 | C | Two distinct applications (customer and Super Admin) | apps/web on app.<d> and apps/admin on admin.<d> with separate cookies (__Host-aiv_sid, __Host-aiv_adm)… | P1 core ● | PLANNED(P1) | T-FE-01, T-FE-27… |
| FE-B25-2 | P | Page structure, navigation and component hierarchy | page.meta.ts per route (permission, scope, operationIds, phase) generates nav, gates and sitemap; route… | P1 core ● | PLANNED(P1) | T-FE-01, T-FE-02… |
| FE-B25-4 | P | Loading, empty, error, stale and forbidden states and error mapping | QueryBoundary kit: skeleton at 150 ms, cached data kept on error, status older than 60 s Unknown, no API call… | P1 core kit; P4 core stale rule ● | PLANNED(P1) | T-FE-04, T-FE-05… |
| FE-B25-5 | M | Responsive behaviour on phone, tablet, desktop and wall; low-RAM budgets | Breakpoints 768 and 1024, mobile bottom bar, wall mode; zone editor read-only with coordinate table below… | P1 kit; P4 budgets; P5 visual… | PLANNED(P1) | T-FE-06, T-FE-15… |
| FE-B25-6 | P | Real API integration (no frontend-only demo) and realtime updates | page.meta API list checked against committed OpenAPI; mock libraries banned outside tests; e2e asserts… | P1 core; P2 core SSE ● | PLANNED(P1) | T-FE-01, T-FE-05… |
| FE-B25-14 | P | Accessibility | WCAG 2.2 AA target: non-drag zone editing (2.5.7), focus-scoped shortcuts, 24 px targets, idle warning 2 min… | P1 kit; P2-P6 checks | PLANNED(P1) | T-FE-40, T-FE-41… |

#### B26 Four levels of validation

| Id | Was | Requirement | Solution | Phase | Status | Tests |
|---|---|---|---|---|---|---|
| SCALE-B26.a | P | Every feature carries a stated validation level (L1-L4) | Level on every matrix row and result.json; max_status.py caps by level: simulated[] non-empty =… | P0 rule; P1 core tool; every phase ● | PLANNED(P1) | T-SCL-55, GOV-02 |
| SCALE-B26.L1 | C | Level 1 simulated testing: mock DVR/NVR, channels, test video, mock network | Mock NVR RTSP facade, ISAPI, ONVIF, WSD, 401 and fault proxy (rtt250 profile) in core; Dahua, 453 and… | P3-P8 core ● | SIMULATED-ONLY(P3) | T-SCL-02… |
| SCALE-B26.L2 | P | L2 real recorder: credentials, discovery, RTSP, main/sub, restart, session… | tests/hardware runbook: operator run.json (make, model, firmware, low-privilege user); reruns AC-01… | P9 core (WP 9.0 smoke whenever… ● | HARDWARE-DEPENDENT(P9) | T-SCL-01… |
| SCALE-B26.L3 | P | Level 3 remote network: site edge, NAT, firewall, outbound only, remote… | Pilot VM plus second ISP or LTE: TP-REMOTE with NAT, allow-only firewall, outbound-only edge, remote browser… | P9 core ● | CLOUD-DEPENDENT(P9) | T-SCL-10, T-SCL-11… |
| SCALE-B26.L4 | M | L4 production scale: tenants, sites, edges, streams, viewers, AI, storage… | L4-A media node, L4-B AI throughput, L4-C database on rented hosts in P9; L4-D remote viewers and L4-E 72 h… | P8 PC slices; P9 L4-A/B/C; P11b… | CLOUD-DEPENDENT(P9)… | T-SCL-64… |
| SCALE-B26.env | P | State which tests run on the current PC and which need external resources | runnable_here on every matrix row; pytest markers hardware, network, cloud, lab auto-skip with a reason; aiv… | P1 core ● | PLANNED(P1) | T-SCL-55, GOV-02 |

#### B27 Scalability targets

| Id | Was | Requirement | Solution | Phase | Status | Tests |
|---|---|---|---|---|---|---|
| SCALE-B27.a | M | Capacity model for 10/100/1,000 tenants, sites, recorders, channels… | docs/capacity/model.py: scenario dims per tenant (sites, recorders per site, channels, forwarded streams)… | P0 full; refreshed P8, P9 | PLANNED(P0) | T-SCL-56, T-SCL-64… |
| SCALE-B27.c | M | Bandwidth estimates: customer uplink, ingest and egress | model.py computes ingest, egress peak and monthly TB and per-site uplink (E9 formula); onboarding runs a 10 s… | P0 model; P5 full uplink check… | PLANNED(P5) | T-SCL-46, T-SCL-60… |
| SCALE-B27.d | M | Media gateway capacity | Planning cap 300 publishers + 300 readers per 8 vCPU tagged E until L4-A; hook p99 <= 10 ms caps… | P4 model and budgets; P9 L4-A… | CLOUD-DEPENDENT(P9) | T-SCL-60, T-SCL-61… |
| SCALE-B27.l | M | Runtime capacity enforcement and placement | Placement in one locked transaction: same region, active, report < 20 s, below 70 % of max_publishers… | P4 completion (G4-full); P8 drain… | PLANNED(P4) | T-SCL-57, T-MEDIA-20… |
| SCALE-B27.e | P | AI worker throughput and GPU requirements | Model defaults to pinned f32 latency 34.2 ms, bf16 a sensitivity row needing its own ai_evaluations variant… | P0 bench; P6 PC; P9 L4-B; P10… | CLOUD-DEPENDENT(P9) | T-SCL-63, T-SCL-71… |
| SCALE-B27.f | M | Storage estimates: snapshots, clips, buffer, continuous; buffer scope | model.py rows for snapshots, 21 s clips, buffer and continuous GB per camera-day; record=false by default… | P0 model; P7 buffer; P10… | PLANNED(P7) | T-SCL-35, T-SCL-36… |
| SCALE-B27.g | P | Database rows, IOPS, connections, pooling and control-plane write load | Agent posts 5 s but DB writes one node row plus changed or > 60 s old streams; AI runtime row on change or 60… | P4 core; P6 AI; P11b pooler and… ● | PLANNED(P4) | T-SCL-64, T-SCL-72… |
| SCALE-B27.h | M | Concurrent viewers and WebSocket and SSE connections | Model gives peak tiles, edge WS and SSE per scenario; per-process limits for SSE and WS; full-jitter… | P4 limits; P8 storm test; P11b… | PLANNED(P8)… | T-SCL-61, T-SCL-65… |
| SCALE-B27.i | M | Cloud cost estimates with explicit price classes and levers | model.py prices 3 provider classes per scenario and per forwarded camera, tornado and levers (AI compute… | P0 full; P9 refresh | PLANNED(P0) | T-SCL-56 |
| SCALE-B27.k | C | No capacity claims from tenant-count tests alone | The 1,000-tenant run is data volume plus EXPLAIN only, with a report header saying so asserted by test… | P8 completion | PLANNED(P8) | T-SCL-64, CAP-02 |

#### B28 Revised phases 0-8

| Id | Was | Requirement | Solution | Phase | Status | Tests |
|---|---|---|---|---|---|---|
| SCALE-B28.a | P | Preserve Phases 0-8, extend to P9-P11b, 15 fields per phase | P0-P8 kept; P9 real hardware, P10 commercial, P11a staging and one-region production baseline before revenue… | P0 ● | PLANNED(P0) | T-SCL-55 |
| SCALE-B28.c | P | Keep the first complete connectivity milestone as the highest priority | Gn-core/Gn-full from api_catalogue x-core and gates.yaml (generated lists, mismatch test); no completion… | P0 ● | PLANNED(P0) | gates.yaml repo test… |
| ORC-B28.f | P | Milestone chain signup to alert proven: M1-SIM locally, M1-REAL with… | M1-SIM = G0-core..G7-core + row M1-SIM (mock recorder, loopback; never called the brief milestone), staged on… | G7-core (M1-SIM); G9-core… ● | SIMULATED-ONLY(P7)… | T-SCL-21, M1-SIM… |
| SCALE-B28.d | M | Expensive features scheduled later with designed integration points | Integration points frozen: rec_mode and record path, reserved meters, recording tables 0024, payment SPI and… | P10; P11a/P11b | DEFERRED(P10) | T-SCL-36, T-SCL-45… |
| SCALE-B28.e | C | Execution fits the 7.8 GB development PC | One heavy job at a time; guard warns below 700 MB, refuses below 200 MB or 90 % commit; P0-8 runs Profile M… | P0 core ● | PLANNED(P0) | GOV-04, aiv doctor |

#### B29 Project documentation

| Id | Was | Requirement | Solution | Phase | Status | Tests |
|---|---|---|---|---|---|---|
| SCALE-B29.a | P | Create or update the 28 named documents plus PROJECT_STATUS and CHANGELOG | 30 canonical files with owner phase (D-008); 8 core documents at G0-core, the rest v0 at G0-full; 3 pointer… | P0 core and full; as-built per… ● | PLANNED(P0) | T-SCL-55 |
| SCALE-B29.b | C | Maintain PROJECT_STATUS.md and CHANGELOG.md | Acceptance table in PROJECT_STATUS generated between markers from result.json with capped status and level… | P0 onward ● | PLANNED(P0) | T-SCL-55 |
| SCALE-B29.c | P | Docs never claim planned work as done; every feature has status and phase | Capability status (PLANNED, SIMULATED-ONLY, HARDWARE-, PROVIDER-, CLOUD-DEPENDENT, DEFERRED, UNAVAILABLE)… | P0 rule; P1 core test ● | PLANNED(P1) | T-SCL-55, T-SEC-41 |

#### B30 Gap analysis

| Id | Was | Requirement | Solution | Phase | Status | Tests |
|---|---|---|---|---|---|---|
| ORC-B30.1 | M | Gap matrix: status per requirement and full gap fields for non-covered… | WP 0.2 generates docs/delivery/GAP_MATRIX.md: ids <area>-<ref>, aliases applied, phase and core from… | P0 core (before owner approval) ● | PLANNED(P0) | GAP_MATRIX dead-name… |

#### B31 Adversarial review

| Id | Was | Requirement | Solution | Phase | Status | Tests |
|---|---|---|---|---|---|---|
| ORC-B31.1 | M | Independent adversarial review of the revised architecture | Three reviews of the consolidated design (security and isolation SEC-R01..22, media and network MED-01..22… | P0; every gate ● | PLANNED(P0) | T-SCL-55 |
| ORC-B31.2 | M | Resolve review issues or document why they remain open | 69 findings resolved (accepted or modified) into D-221..D-239 and patch ops overriding annexes; 18 open items… | P0 ● | PLANNED(P0) | T-SCL-55, GAP_MATRIX… |

#### B32 Final deliverables

| Id | Was | Requirement | Solution | Phase | Status | Tests |
|---|---|---|---|---|---|---|
| ORC-B32.1 | M | Original plan versus revised plan comparison | 34-topic table (phase span, gate model, M1, hierarchy, scope, revocation, recording, AI scope, notifications… | P0 | PLANNED(P0) | T-SCL-55 |
| ORC-B32.3 | P | Revised system architecture and networking diagram | MASTER_ARCHITECTURE: control, media, live and recorded playback planes, trust boundaries, isolation layers… | P0 design; as-built P4, P6, P8 ● | PLANNED(P0) | T-SCL-55 |
| ORC-B32.4 | P | Revised database ER diagram | Six ER diagrams (identity and tenancy, billing, edge to media, AI, events and evidence, notifications… | P0 design; P1 per migration | PLANNED(P0) | T-SCL-52 |
| ORC-B32.6 | P | Revised Edge Connector, media streaming and AI processing architectures | EDGE_CONNECTOR_DESIGN (launcher, service, updater, pump, relay, store), MEDIA_STREAMING_DESIGN (ingest… | P0 design; as-built P3, P4, P6 | PLANNED(P0) | T-SCL-55 |
| ORC-B32.9 | P | Revised frontend and Super Admin architecture | FRONTEND_ARCHITECTURE (two apps, page registry, sitemaps, component tree, state kit, realtime, i18n, a11y)… | P0 design; P1, P2, P8 updates | PLANNED(P0) | T-FE-01, T-FE-27… |
| SCALE-B32.12 | P | Detailed acceptance test matrix | Matrix rows GOV, AC-01..20, M1-SIM, M1-REAL, ISO-01..18, TEN, BIL, ADM, NET, EDG, REC, CAM, MED, RCD, EVD… | P0 matrix; G8-core run ● | PLANNED(P0) | AC-01..AC-20, M1-SIM… |
| SCALE-B32.13 | P | External hardware and infrastructure requirements | docs/external-needs.md lists 40 items (recorders, PCs, networks, VMs, buckets, code signing, providers… | P0 | PLANNED(P0) | T-SCL-55 |
| ORC-B32.14 | P | Technical risk register | RISK_AND_COMPATIBILITY_REGISTER: RK-01..RK-54 with likelihood, impact, mitigation, trigger and phase… | P0 core; P9 compatibility update ● | PLANNED(P0) | T-SCL-55 |
| ORC-B32.15 | P | Final architecture decision log | DECISIONS_LOG D-001..D-239 with supersedes and from tags, alias list for retired names, open items with… | P0 core; every change ● | PLANNED(P0) | T-SCL-55, GAP_MATRIX… |

## 3. Revised system architecture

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

### 3.1 Tenant hierarchy, cardinalities and permission model

**Status.** Design only. Schema in migrations 0001-0008 (P1-P3); cameras-mode UI in P5; custom roles in P8.

**Cardinalities and constraints**

| Parent to child | Cardinality | Enforced by |
|---|---|---|
| Platform to Tenant | 1:n | uuidv7 id, unique ref, home_region FK + immutable trigger (D-036) |
| Tenant to Company | 1:1..n (v1 exactly 1) | partial UNIQUE default company; POST company P10 (D-018) |
| Company to Site | 1:n | sites.company_id NOT NULL, composite FK |
| Site to Edge device | 1:n | edge bound to (tenant, site) for life; moving = revoke and re-pair |
| Site to Recorder | 1:n | fk3 (tenant_id, site_id, id); device_uid unique per site among non-deleted |
| Edge to Recorder | 0..1 : 0..8 | edge_device_id NULL = unassigned; one active edge, same site; reassign stops streams, epoch+1, credential superseded (D-019, D-129) |
| Recorder to Camera channel | 1:n | channel_key partial UNIQUE WHERE deleted_at IS NULL; a deleted channel is never revived (D-122) |
| Channel to Stream | 1:1..2 | main/sub; exactly one forwarded profile, default sub (D-143) |
| Edge to forwarded streams | 8/16/32 by host tier | default max_streams 16 (D-129) |
| Channel to AI configuration | 1:0..n | UNIQUE(tenant, channel, module) |
| User to Tenant | n:n | memberships UNIQUE(tenant_id, user_id) |
| Membership to scope | one mode | all, sites, or cameras (max 500 resolved, D-023) |
| Tenant to Subscription | 1 open + history | partial UNIQUE |
| Support ticket to Grant | 1:n | ticket_id NOT NULL; 1-16 cameras |

Isolation base (D-034, D-221, D-222): shared schema, composite (tenant_id, id) keys, RLS ENABLE+FORCE on every tenant table, no runtime superuser or BYPASSRLS, definer policies generated from one access matrix, separate app_eraser role. RLS is tenant-only; site and camera scope is enforced by AccessScope.

```mermaid
classDiagram
  direction LR
  class Tenant {
    ref unique
    home_region immutable
    service_profile
  }
  class Membership {
    role_key or custom_role_id
    scope_mode
  }
  class CameraChannel {
    channel_key unique per recorder
    forwarding_enabled
  }
  Platform "1" --> "0..*" Tenant
  Tenant "1" --> "1..*" Company : v1 exactly 1
  Company "1" --> "0..*" Site
  Site "1" --> "0..*" EdgeDevice
  Site "1" --> "0..*" Recorder
  EdgeDevice "0..1" --> "0..8" Recorder : serves, same site
  Recorder "1" --> "0..*" CameraChannel
  CameraChannel "1" --> "1..2" Stream : main or sub
  CameraChannel "1" --> "0..*" AiConfiguration : one per module
  User "1" --> "0..*" Membership
  Tenant "1" --> "0..*" Membership
  Membership "0..*" --> "0..*" Site : sites mode
  Membership "0..*" --> "0..500" CameraChannel : cameras mode
  Membership "0..*" --> "0..*" CameraGroup : access groups only
  CameraGroup "0..*" --> "0..*" CameraChannel
```

**Built-in roles** (levels T tenant, S site, C camera)

| Role | Scope modes | Main rights |
|---|---|---|
| company_admin | all | every T key: users, roles, billing, audit, retention, evidence.delete, tenant.export, tenant.close, support grants |
| site_manager | all, sites | site, edge, recorder, camera, AI, notification rules, exports |
| security_operator | all, sites, cameras | live, event ack/resolve, evidence read/download/capture, reports, normal groups |
| viewer | all, sites, cameras | camera.read, live.view, event.read, notification.read; no evidence.read (D-029) |

**Enforcement chain per request**
1. Opaque session cookie to `authn.session_resolve`: membership, scope_mode, site_ids, channel_ids.
2. GET /auth/session returns effective_permissions already reduced by role and scope; the UI only looks keys up (D-033).
3. The operation checks `x-permission`, `x-reauth` (re-auth within 10 min, D-078) and `x-profile` against the tenant service_profile (D-227).
4. AccessScope is a required repository argument: out of scope = 404 or absent, also in totals; body references = 422 invalid_reference (D-022).
5. RLS tenant predicate is the floor.

**Special rules**
- Access groups (D-024): only `is_access_group=true` grants scope (FK includes the flag); member edits need user.manage + re-auth, are audited and call MediaRevocation.
- Cameras mode (D-027): site, edge, recorder, AI-config and report pages are hidden; counts outside scope are null.
- Custom roles, P8 (D-030): delegable keys only; any T key other than company.read and support_ticket.create needs scope all (422 scope_incompatible).
- Every role, scope, group or camera change calls MediaRevocation in the same transaction: kick within 5 s with a synced agent (D-028).
- Platform roles: platform_owner, platform_ops, platform_support, platform_billing; keys prefixed `admin.`; residency change is owner-only (D-032). The platform reads a column allowlist: no camera names, hosts, IPs, users, events or evidence (D-035).
- Support video only through a grant: ticket, company-admin re-auth, 1-16 cameras, max 4 h, inline only, max 2 streams; no impersonation, no break-glass (D-064, D-091).

**Permission seed (built-in roles).**

Levels: (T) tenant, (S) site, (C) camera. CA=company_admin, SM=site_manager (scope all|sites), SO=security_operator, V=viewer.
CA,SM,SO,V: company.read(T); site.read(S); camera.read, live.view, event.read, notification.read (C).
CA,SM,SO: support_ticket.create(T); edge.read, recorder.read (S); ai.read, camera.reconnect, event.ack, event.resolve, evidence.read, evidence.download, evidence.capture, report.read, group.manage (non-access groups), recording.read*, recording.play* (C).
CA,SM: site.update, edge.pair, edge.manage, edge.revoke, edge.restart, edge.diagnose, edge.logs, recorder.manage, recorder.credentials (S); camera.manage, ai.manage (activate/deactivate also needs scope all), event.export, report.export, notification.manage, recording.manage*, recording.export* (C).
CA only (T): company.update, site.create, site.delete, user.read, user.manage (also access groups), role.read, role.manage (P8), audit.read, usage.read, subscription.read, subscription.manage, invoice.read, support_grant.manage, support_ticket.read_all, retention.manage, evidence.delete, tenant.export, tenant.close; recording.delete* (C).
* = reserved, disabled until P10. Removed: live.view_main, evidence.hold, overview.read. Export permission by kind: events=event.export, report=report.export, audit/access_log=audit.read, evidence_index/evidence_bundle=evidence.download, recording_range=recording.export, tenant_data=tenant.export + re-auth. Consents, security policy and billing contact use company.update / subscription.manage. Custom roles (P8): any S or C key plus delegable company.read, user.read, audit.read, usage.read, subscription.read, invoice.read, support_ticket.create; V may gain evidence.read only this way.
Platform keys (prefix admin.): admin.tenant.read, admin.usage.read (owner, ops, support, billing); admin.tenant.suspend, admin.tenant.close, admin.settings.manage, admin.admins.manage, admin.audit.read, admin.cost.manage, admin.recovery.approve (owner); admin.plan.manage, admin.subscription.manage, admin.invoice.manage, admin.payment.record, admin.cost.read (owner, billing); admin.edge_health.read, admin.media.read, admin.ai_worker.read, admin.system.read (owner, ops, support); admin.capacity.read, admin.media.manage, admin.job.retry, admin.compat.manage, admin.ai_module.manage, admin.release.manage, admin.notify_provider.manage, admin.service_account.manage (owner, ops); admin.ticket.read, admin.ticket.reply, admin.grant.request, admin.grant.use, admin.recovery.handle (owner, support). ai rollout to full, plan publish and purge hold: owner with re-auth.

**Entitlement keys.** catalog.features keys. Limits: companies.max, sites.max, edges.max, recorders.max, cameras.max, users.max, streams.forwarding.max, ai.cameras.max, viewers.concurrent.max, stream.kbps.max (warn only), storage.gb (evidence: snapshots + clips), retention.snapshot_days.max, retention.clip_days.max, retention.event_days.max, clip.seconds.max, export.gb.max; P10: recording.cameras.max, recording.storage.gb, retention.recording_days.max. Metered per month: egress_gb.month, ai.camera_hours.month, viewer_hours.month, notify.email.month, notify.web_push.month; P10: notify.sms.month, notify.whatsapp.month. overage_policy block_new | bill | notify_only. Boolean: ai.module.<module_key>, reports.export, notify.email, notify.web_push, roles.custom (P8); P10: recording.continuous, notify.sms, notify.whatsapp, notify.webhook. Enum: support.tier. Effective = unexpired override ?? plan value + add-on quantity. Publish fails if a required key is missing. Removed: live.main_stream. Meters (billing.usage_metrics): sites, edges, recorders, users, cameras_connected, streams_active, ingest_bytes, ingest_kbps_avg, ingest_kbps_peak, egress_bytes, viewer_seconds, ai_camera_seconds, ai_frames, ai_infer_ms, ai_cpu_ms, ai_gpu_ms (P9), storage_bytes.{snapshot,clip,export,recording P10}, events, snapshots, clips, recording_seconds (P10), notify.<channel>.

## 4. Database: rules, migrations and ER diagrams

Design only; no SQL has been run. Target: self-hosted PostgreSQL 18.7.

- **144 tables in 9 schemas:** app 62, platform 20, catalog 18, identity 14, billing 14, ops 6, audit 4, media 3, jobs 3. A tenth schema, `authn`, holds functions only.
- **Built per phase:** P1 34 · P2 8 · P3 18 · P4 7 · P5 9 · P6 21 · P7 22 · P8 14 (P0–P8 = 133) · P9 1 · P10 7 · P11a 2 · P11b 1.
- **Conventions:**
  - Each tenant table has `tenant_id`, a `uuidv7()` id and `PRIMARY KEY(tenant_id, id)`.
  - Foreign keys are composite. Statuses are `text CHECK`, not enums. Money is stored as bigint minor units plus `char(3)`.
  - No plaintext secret column exists anywhere.
- **RLS:** ENABLE + FORCE on every tenant table. Every table sits in exactly one RLS class in `expected_catalog.py`, and an unknown relation fails the meta-test.

**Roles.** There are 8, and none of them is a runtime superuser.

| Role | Purpose |
|---|---|
| `app_owner` | NOLOGIN; owns the objects |
| `app_migrator` | Runs migrations via SET ROLE `app_owner` |
| `app_definer` | NOLOGIN, NOBYPASSRLS; owns the SECURITY DEFINER functions |
| `app_api` | Tenant, edge and gateway traffic |
| `app_worker` | Jobs and the internal API |
| `app_platform` | Admin process, through a column allowlist |
| `app_backup` | Backups |
| `app_eraser` | LOGIN, NOBYPASSRLS. The only role allowed to DELETE for expiry, customer delete and tenant purge. It pairs with a separate S3 eraser key; the runtime object-store key cannot delete (D-222) |

**Erasure and restore (D-059, D-060, D-222).**
- Tenant purge runs `platform.purge_step` as `app_eraser`. It is resumable and records `{pre, deleted, post}` counts per table, which become the deletion certificate.
- Step 0 refuses while `suspend_reason = legal_order`. There is no purge hold.
- `platform.replay_ledger` re-applies erasures after any restore, and a restore fence stops a restored backup from bringing deleted data back.
- Each tenant table carries an erasure class: `+E`, `+E(retain)`, or a P/D class handled through `purge_step`.

**Definer policies (D-221).** One access matrix, `DEFINER_ACCESS`, generates the narrow `definer_<cmd>` policies. A catalog test fails if any SECURITY DEFINER function lacks a matching policy.

### Migrations (one linear chain; no down-migrations; expand/contract lint)

| Id | Phase | Contents |
|---|---|---|
| 0001 | P1 core | Schemas, app.tenant_id()/user_id()/membership_id(), create_definer_function helper (generates definer_<cmd> policies and column grants from DEFINER_ACCESS, D-221), RLS… |
| 0002 | P1 core | catalog.roles, permissions(level, delegable; incl. admin.tenant.residency), role_permissions, regions(country NOT NULL, buckets jsonb incl. replicas[]), features, plans… |
| 0003 | P1 core | platform.tenants(home_region with UNIQUE(id,home_region), residency_mode, service_profile, closure incl. status_before_closing and closure_requested_by_kind… |
| 0004 | P1 core | audit.audit_logs(category, correlation_id; labels outside the hash), actor_labels, chain_heads, verify_self; jobs.jobs, outbox(audience, membership_id, site_id… |
| 0005 | P2 core | app.companies(is_default, onboarding), sites(company_id, country, subdivision), idempotency_keys(PK tenant_id, principal_id, operation_id, key; resource_id)… |
| 0006 | P2 core | billing.subscriptions, entitlement_overrides, usage_counters; billing.recompute_profile; authn.registration_complete (consumes other open requests, writes cross_border… |
| 0007 | P3 core | app.edge_devices(policy_mode, proto_version), edge_device_keys, edge_pairing_tokens, edge_sessions, edge_state, edge_commands, edge_diagnostics, edge_log_bundles… |
| 0008 | P3 core (group, schedule and scope UI… | catalog.recorder_compatibility; app.time_schedules, recorders(device_uid, edge_device_id NULL), recorder_credentials, camera_channels(channel_key partial UNIQUE WHERE… |
| 0009 | P4 core | media.media_nodes(region FK, UNIQUE(id,region), az, budgets max_publishers, max_readers, max_ingress_kbps, max_egress_kbps, max_disk_gb, capacity_source), revocations… |
| 0010 | P6 core (clip and retention code P7) | app.snapshots(purpose, variant, integrity, stream_signature), video_clips(claim_deadline), retention_policies. No legal_hold |
| 0011 | P6 core | catalog.ai_modules(availability, regulatory_class), ai_module_versions, ai_models, ai_model_versions, ai_evaluations; platform.ai_rollouts, ai_workers(region… |
| 0012 | P6 core | app.events, event_actions (append-only, reason_code), event_evidence |
| 0013 | P7 core (end of M1-SIM chain) | app.notifications (in-app inbox, dedupe_key, event_id, channel_id) |
| 0014 | P5 completion | billing.usage_metrics, usage_checkpoints, usage_alerts; media.stream_stats_5m; catalog.plan_prices; billing.subscription_items, subscription_changes (app_api SELECT… |
| 0015 | P7 completion | app.export_jobs, camera_daily_stats; catalog.retention_caps; retention_policies pending columns |
| 0016 | P7 completion | platform.notification_providers, definer notify_provider_counts; app.notification_settings, notification_preferences, notification_rules, notification_rule_targets… |
| 0017 | P7 completion | billing.invoices, invoice_lines, payments (partial uniques; manual payments tenant-keyed), invoice_sequences; auth_tokens kind billing_email_verify; definer… |
| 0018 | P7 completion | app.support_tickets, support_ticket_messages, support_ticket_refs |
| 0019 | P8 completion | app.support_grants(ticket_id, cross_border consent FK with consent_kind; no channel_ids, no offered), support_grant_cameras, viewer_sessions.support_grant FK… |
| 0020 | P8 completion | identity.custom_roles, custom_role_permissions, user_totp, user_recovery_codes; memberships and invitations custom_role_id; auth_tokens kinds; service_accounts rotation… |
| 0021 | P8 completion | platform.tenant_purges(counts {pre, deleted, post}), account_recoveries (two-admin CHECK), replay_ledger (renamed from erasure_ledger; kind, subject_ids), cost_rates… |
| 0022 | P8 completion | catalog.edge_releases(kind binary\|trust_bundle); edge_devices update and retire columns; edge_pairing_tokens.replaces_device_id (API field replaces_edge_id, replacement… |
| 0023 | P9 | app.recorders local_recording, local_recording_at; recorder_compatibility historical_search, historical_replay, playback_notes; app.push_subscriptions (web push… |
| 0024 | P10 | app.recording_configs(consent_kind continuous_recording, consent FK incl. site_id), recording_segments, recording_days; support_grants.scope_recording; retention… |
| 0025 | P10 | billing.provider_events; app.contact_points; ops.provider_callbacks |
| 0026 | P11a (audit.anchors… | audit.anchors; platform.security_incidents, cost_allocations; ai_workers lease columns; events partition swap and segment manifests only when their 30M-row triggers fire |

### ER diagrams (key columns only)

#### 1. Identity and tenancy

```mermaid
erDiagram
  REGIONS ||--o{ TENANTS : home_region
  REGIONS ||--o{ REGISTRATION_REQUESTS : home_region
  TENANTS ||--|{ COMPANIES : has
  COMPANIES ||--o{ SITES : owns
  USERS ||--o| USER_CREDENTIALS : password
  USERS ||--o| USER_TOTP : mfa_P8
  USERS ||--o{ USER_RECOVERY_CODES : codes_P8
  USERS ||--o{ SESSIONS : signs_in
  USERS ||--o{ AUTH_TOKENS : mail_tokens
  USERS ||--o{ MEMBERSHIPS : joins
  TENANTS ||--o{ MEMBERSHIPS : has
  TENANTS ||--o{ INVITATIONS : sends
  ROLES |o--o{ MEMBERSHIPS : built_in
  ROLES ||--o{ ROLE_PERMISSIONS : grants
  PERMISSIONS ||--o{ ROLE_PERMISSIONS : listed_in
  CUSTOM_ROLES |o--o{ MEMBERSHIPS : custom_P8
  CUSTOM_ROLES ||--o{ CUSTOM_ROLE_PERMISSIONS : grants
  PERMISSIONS ||--o{ CUSTOM_ROLE_PERMISSIONS : delegable_only
  MEMBERSHIPS ||--o{ MEMBERSHIP_SITES : sites_mode
  SITES ||--o{ MEMBERSHIP_SITES : in_scope
  MEMBERSHIPS ||--o{ MEMBERSHIP_CAMERAS : cameras_mode
  CAMERA_CHANNELS ||--o{ MEMBERSHIP_CAMERAS : in_scope
  MEMBERSHIPS ||--o{ MEMBERSHIP_CAMERA_GROUPS : cameras_mode
  CAMERA_GROUPS ||--o{ MEMBERSHIP_CAMERA_GROUPS : access_group_only
  LEGAL_DOCUMENTS ||--o{ CONSENT_RECORDS : text_version
  TENANTS ||--o{ CONSENT_RECORDS : gives
  MEMBERSHIPS ||--o{ CONSENT_RECORDS : accepted_by
  SITES ||--o| SITE_PRIVACY_PROFILES : facts_P8
  ADMIN_USERS ||--o| ADMIN_CREDENTIALS : set_at_activation
  ADMIN_USERS ||--o{ ADMIN_TOKENS : activate_reset
  ADMIN_USERS ||--o{ ADMIN_SESSIONS : signs_in
  ADMIN_USERS ||--o{ ADMIN_RECOVERY_CODES : codes
  TENANTS {
    uuid id PK
    text ref UK
    text status
    text suspend_mode
    text status_before_closing
    text service_profile
    text home_region FK
  }
  MEMBERSHIPS {
    uuid tenant_id PK
    uuid id PK
    uuid user_id FK
    text role_key FK
    uuid custom_role_id FK
    text scope_mode
    timestamptz last_seen_at
  }
  SITES {
    uuid tenant_id PK
    uuid id PK
    uuid company_id FK
    char country
    text timezone
  }
  ADMIN_TOKENS {
    uuid id PK
    text kind
    bytea token_hash UK
    uuid admin_user_id FK
    uuid approved_by FK
    timestamptz expires_at
  }
```

#### 2. Billing, entitlements and usage

```mermaid
erDiagram
  PLANS ||--|{ PLAN_VERSIONS : versions
  PLAN_VERSIONS ||--o{ PLAN_ENTITLEMENTS : limits
  FEATURES ||--o{ PLAN_ENTITLEMENTS : defines
  PLAN_VERSIONS ||--o{ PLAN_PRICES : prices
  TENANTS ||--o{ SUBSCRIPTIONS : has
  PLAN_VERSIONS ||--o{ SUBSCRIPTIONS : on
  SUBSCRIPTIONS ||--o{ SUBSCRIPTION_ITEMS : addons
  FEATURES ||--o{ SUBSCRIPTION_ITEMS : component
  SUBSCRIPTIONS ||--o{ SUBSCRIPTION_CHANGES : changes_via_definers
  TENANTS ||--o{ ENTITLEMENT_OVERRIDES : overrides
  FEATURES ||--o{ ENTITLEMENT_OVERRIDES : key
  TENANTS ||--o| BILLING_ACCOUNTS : billed_to
  COMPANIES |o--o{ BILLING_ACCOUNTS : legal_entity
  SUBSCRIPTIONS ||--o{ INVOICES : bills
  INVOICES ||--|{ INVOICE_LINES : lines
  INVOICES ||--o{ PAYMENTS : paid_by
  INVOICES |o--o{ INVOICES : credit_note_of
  INVOICE_SEQUENCES ||--o{ INVOICES : numbers
  TENANTS ||--o{ USAGE_COUNTERS : live_limits
  TENANTS ||--o{ USAGE_METRICS : daily
  TENANTS ||--o{ USAGE_CHECKPOINTS : deltas
  TENANTS ||--o{ USAGE_ALERTS : thresholds
  COST_RATES ||--o{ COST_ALLOCATIONS : priced_P11b
  SUBSCRIPTIONS {
    uuid tenant_id PK
    uuid id PK
    uuid plan_version_id FK
    text status
    date period_end
    timestamptz service_stop_at
  }
  INVOICES {
    uuid tenant_id PK
    uuid id PK
    text series UK
    text number UK
    text status
    bigint total_minor
  }
  USAGE_METRICS {
    uuid tenant_id PK
    date day PK
    text meter PK
    text dim_kind PK
    uuid dim_id PK
    bigint qty
  }
```

#### 3. Edge, recorder, camera and media

```mermaid
erDiagram
  SITES ||--o{ EDGE_DEVICES : hosts
  SITES ||--o{ RECORDERS : has
  SITES ||--o{ EDGE_PAIRING_TOKENS : pairs
  EDGE_DEVICES ||--|{ EDGE_DEVICE_KEYS : keys
  EDGE_DEVICES ||--o| EDGE_SESSIONS : connected
  EDGE_DEVICES ||--o| EDGE_STATE : desired_reported
  EDGE_DEVICES ||--o{ EDGE_COMMANDS : receives
  EDGE_DEVICES ||--o{ EDGE_DIAGNOSTICS : reports
  EDGE_DEVICES ||--o{ EDGE_LOG_BUNDLES : uploads
  EDGE_DEVICES |o--o{ RECORDERS : serves_same_site
  RECORDER_COMPATIBILITY |o--o{ RECORDERS : matched
  RECORDER_COMPATIBILITY ||--o{ RECORDER_TEST_RUNS : evidence
  RECORDERS ||--o{ RECORDER_CREDENTIALS : metadata_only
  RECORDERS ||--o{ CAMERA_CHANNELS : exposes
  TIME_SCHEDULES |o--o{ CAMERA_CHANNELS : forwarding_and_ai
  CAMERA_GROUPS ||--o{ CAMERA_GROUP_MEMBERS : contains
  CAMERA_CHANNELS ||--o{ CAMERA_GROUP_MEMBERS : member
  CAMERA_CHANNELS ||--|{ STREAMS : main_sub
  STREAMS ||--o| STREAM_ASSIGNMENTS : assigned
  MEDIA_NODES ||--o{ STREAM_ASSIGNMENTS : node_id_and_region
  TENANTS ||--o{ STREAM_ASSIGNMENTS : tenant_id_and_home_region
  REGIONS ||--o{ MEDIA_NODES : located
  REGIONS |o--o{ SERVICE_ACCOUNTS : agent_region
  STREAMS ||--o| STREAM_RUNTIME : now
  STREAMS ||--o{ STREAM_SESSIONS : publishes
  STREAMS ||--o{ STREAM_STATS_5M : history
  CAMERA_CHANNELS ||--o{ VIEWER_SESSIONS : viewed
  MEMBERSHIPS |o--o{ VIEWER_SESSIONS : member
  SUPPORT_GRANTS |o--o{ VIEWER_SESSIONS : support
  TENANTS ||--o{ REVOCATIONS : denylist
  CAMERA_CHANNELS ||--o{ STATUS_TRANSITIONS : history
  SERVICE_ACCOUNTS |o--o| MEDIA_NODES : agent
  RECORDERS {
    uuid tenant_id PK
    uuid id PK
    uuid site_id FK
    uuid edge_device_id FK
    text device_uid UK
    text adapter_key
  }
  CAMERA_CHANNELS {
    uuid tenant_id PK
    uuid id PK
    uuid recorder_id FK
    text channel_key UK
    timestamptz deleted_at
    bool forwarding_enabled
    bool edge_allow_forwarding
  }
  STREAM_ASSIGNMENTS {
    uuid tenant_id PK
    uuid stream_id PK
    uuid node_id FK
    text region FK
    bigint epoch
    text rec_mode
  }
  MEDIA_NODES {
    uuid id PK
    text region FK
    int max_publishers
    int max_readers
    int max_ingress_kbps
    int max_egress_kbps
    int max_disk_gb
  }
```

#### 4. AI registry, configuration and runtime

```mermaid
erDiagram
  AI_MODELS ||--o{ AI_MODEL_VERSIONS : weights
  AI_MODULES ||--o{ AI_MODULE_VERSIONS : versions
  AI_MODULE_VERSIONS ||--o{ AI_EVALUATIONS : evidence
  AI_MODEL_VERSIONS ||--o{ AI_EVALUATIONS : measured
  AI_MODEL_VERSIONS ||--o{ AI_ROLLOUTS : rolled_out
  SERVICE_ACCOUNTS ||--o{ AI_WORKERS : runs_as
  REGIONS ||--o{ AI_WORKERS : region_from_account
  TENANTS ||--o{ TENANT_AI_MODULES : activates
  AI_MODULES ||--o{ TENANT_AI_MODULES : activated
  CONSENT_RECORDS ||--o{ TENANT_AI_MODULES : ai_use_kind_fk
  AI_MODULES ||--o{ AI_MODULE_DEFAULTS : tenant_site_defaults
  CAMERA_CHANNELS ||--o{ AI_CONFIGURATIONS : per_module
  CAMERA_CHANNELS ||--o{ AI_ZONES : geometry
  AI_CONFIGURATIONS ||--o{ AI_RULES : rules
  AI_ZONES |o--o{ AI_RULES : used_by
  TIME_SCHEDULES |o--o{ AI_RULES : active_when
  CAMERA_CHANNELS ||--o{ AI_CONFIG_REVISIONS : immutable_versions
  CAMERA_CHANNELS ||--o| AI_CAMERA_LEASES : leased
  AI_WORKERS |o--o{ AI_CAMERA_LEASES : holds
  CAMERA_CHANNELS ||--o| AI_CAMERA_RUNTIME : reports
  AI_MODEL_VERSIONS ||--o{ AI_QUALITY_DAILY : counts_P10
  AI_MODULES {
    text key PK
    text availability
    uuid current_version_id FK
    text regulatory_class
  }
  AI_MODULE_VERSIONS {
    uuid id PK
    text status
    uuid accuracy_evaluation_id FK
    uuid latency_evaluation_id FK
    text evaluator_key
  }
  AI_RULES {
    uuid tenant_id PK
    uuid id PK
    uuid channel_id FK
    uuid zone_id FK
    uuid schedule_id FK
    text type
    text severity
  }
```

#### 5. Events, evidence, recording and export

```mermaid
erDiagram
  CAMERA_CHANNELS |o--o{ EVENTS : occurred_at
  RECORDERS |o--o{ EVENTS : source
  EDGE_DEVICES |o--o{ EVENTS : source
  AI_RULES |o--o{ EVENTS : rule_id
  AI_CONFIGURATIONS |o--o{ EVENTS : configuration
  AI_ZONES |o--o{ EVENTS : zone
  AI_MODEL_VERSIONS |o--o{ EVENTS : model
  EVENTS |o--o{ EVENTS : parent
  EVENTS ||--o{ EVENT_ACTIONS : append_only_history
  EVENTS ||--o{ EVENT_EVIDENCE : has
  SNAPSHOTS |o--o{ EVENT_EVIDENCE : image
  VIDEO_CLIPS |o--o{ EVENT_EVIDENCE : clip
  CAMERA_CHANNELS ||--o{ SNAPSHOTS : captured
  CAMERA_CHANNELS ||--o{ VIDEO_CLIPS : clipped
  MEDIA_NODES ||--o{ VIDEO_CLIPS : extracts
  SITES |o--o{ RETENTION_POLICIES : policy
  RETENTION_CAPS ||--o{ RETENTION_POLICIES : country_bound
  CAMERA_CHANNELS ||--o| RECORDING_CONFIGS : opt_in_P10
  CONSENT_RECORDS ||--o{ RECORDING_CONFIGS : continuous_recording_same_site
  TIME_SCHEDULES |o--o{ RECORDING_CONFIGS : when
  CAMERA_CHANNELS ||--o{ RECORDING_SEGMENTS : footage_P10
  CAMERA_CHANNELS ||--o{ RECORDING_DAYS : coverage_P10
  CAMERA_CHANNELS ||--o{ CAMERA_DAILY_STATS : reports
  MEMBERSHIPS ||--o{ EXPORT_JOBS : requests
  EVENTS |o--o{ STATUS_TRANSITIONS : caused
  EVENTS {
    uuid tenant_id PK
    uuid id PK
    text source_key UK
    text ref UK
    uuid rule_id FK
    uuid model_version_id FK
    bigint config_version
    timestamptz expires_at
  }
  SNAPSHOTS {
    uuid tenant_id PK
    uuid id PK
    text purpose
    text status
    bytea sha256
    timestamptz expires_at
  }
  EXPORT_JOBS {
    uuid tenant_id PK
    uuid id PK
    text kind
    text state
    jsonb scope_snapshot
  }
```

#### 6. Notifications, support, audit and operations

```mermaid
erDiagram
  MEMBERSHIPS ||--o{ NOTIFICATIONS : inbox
  EVENTS |o--o{ NOTIFICATIONS : about
  TENANTS ||--o{ NOTIFICATION_SETTINGS : channel_choices
  MEMBERSHIPS ||--o{ NOTIFICATION_PREFERENCES : sets
  NOTIFICATION_RULES ||--o{ NOTIFICATION_RULE_TARGETS : targets
  NOTIFICATION_RULES ||--|{ NOTIFICATION_RULE_STEPS : steps
  NOTIFICATION_RULE_STEPS ||--o{ NOTIFICATION_RULE_RECIPIENTS : to
  NOTIFICATION_RULES ||--o{ NOTIFICATION_COOLDOWNS : tracks
  TIME_SCHEDULES |o--o{ NOTIFICATION_RULES : active_when
  EVENTS ||--o{ NOTIFICATION_ESCALATIONS : triggers
  NOTIFICATION_RULES |o--o{ NOTIFICATION_ESCALATIONS : from_rule
  NOTIFICATION_ESCALATIONS |o--o{ NOTIFICATION_DELIVERIES : creates
  NOTIFICATION_DELIVERIES ||--o{ NOTIFICATION_ATTEMPTS : logs
  NOTIFICATION_PROVIDERS |o--o{ NOTIFICATION_DELIVERIES : sent_by
  MEMBERSHIPS ||--o{ PUSH_SUBSCRIPTIONS : browsers_P9
  PUSH_SUBSCRIPTIONS |o--o{ NOTIFICATION_DELIVERIES : target_P9
  MEMBERSHIPS ||--o{ CONTACT_POINTS : phones_P10
  NOTIFICATION_PROVIDERS ||--o{ PROVIDER_CALLBACKS : receipts_P10
  TENANTS ||--o{ SUPPORT_TICKETS : opens
  SUPPORT_TICKETS ||--o{ SUPPORT_TICKET_MESSAGES : conversation
  SUPPORT_TICKETS ||--o{ SUPPORT_TICKET_REFS : shared_objects
  SUPPORT_TICKETS ||--o{ SUPPORT_GRANTS : justifies
  SUPPORT_GRANTS ||--|{ SUPPORT_GRANT_CAMERAS : cameras_1_16
  CAMERA_CHANNELS ||--o{ SUPPORT_GRANT_CAMERAS : granted
  ADMIN_USERS ||--o{ SUPPORT_GRANTS : requests
  CONSENT_RECORDS |o--o{ SUPPORT_GRANTS : cross_border_kind_fk
  TENANTS ||--o{ AUDIT_LOGS : chain
  CHAIN_HEADS ||--o{ AUDIT_LOGS : head_of
  TENANTS ||--o{ ACTOR_LABELS : labels
  ACTOR_LABELS |o--o{ AUDIT_LOGS : label_outside_hash
  AUDIT_LOGS ||--o{ ANCHORS : anchored_P11a
  TENANTS ||--o{ OUTBOX : hints
  MEMBERSHIPS |o--o{ OUTBOX : member_audience
  TENANTS |o--o{ JOBS : work
  TENANTS ||--o| TENANT_PURGES : purged_by
  TENANT_PURGES |o--o{ REPLAY_LEDGER : erasure_rows
  TENANTS |o--o{ ACCOUNT_RECOVERIES : case
  COMPONENT_HEARTBEATS ||--o{ ERROR_GROUPS : same_component
  NOTIFICATION_DELIVERIES {
    uuid tenant_id PK
    uuid id PK
    text dedupe_key UK
    text status
    timestamptz next_attempt_at
  }
  SUPPORT_GRANTS {
    uuid tenant_id PK
    uuid id PK
    uuid ticket_id FK
    text status
    text consent_kind
    timestamptz expires_at
  }
  SUPPORT_GRANT_CAMERAS {
    uuid tenant_id PK
    uuid grant_id PK
    uuid channel_id PK
    uuid site_id FK
  }
  AUDIT_LOGS {
    uuid tenant_id PK
    bigint seq PK
    text category
    bytea prev_hash
    bytea hash
  }
```

### Tables by schema (migration, phase)

- **app** (62): `ai_camera_leases` 0011/P6, `ai_camera_runtime` 0011/P6, `ai_config_revisions` 0011/P6, `ai_configurations` 0011/P6, `ai_module_defaults` 0011/P6, `ai_rules` 0011/P6, `ai_zones` 0011/P6, `camera_channels` 0008/P3, `camera_daily_stats` 0015/P7, `camera_group_members` 0008/P3, `camera_groups` 0008/P3, `companies` 0005/P2, `consent_records` 0005/P2, `contact_points` 0025/P10, `edge_commands` 0007/P3, `edge_device_keys` 0007/P3, `edge_devices` 0007/P3, `edge_diagnostics` 0007/P3, `edge_log_bundles` 0007/P3, `edge_pairing_tokens` 0007/P3, `edge_sessions` 0007/P3, `edge_state` 0007/P3, `event_actions` 0012/P6, `event_evidence` 0012/P6, `events` 0012/P6, `export_jobs` 0015/P7, `idempotency_keys` 0005/P2, `notification_attempts` 0016/P7, `notification_cooldowns` 0016/P7, `notification_deliveries` 0016/P7, `notification_escalations` 0016/P7, `notification_preferences` 0016/P7, `notification_rule_recipients` 0016/P7, `notification_rule_steps` 0016/P7, `notification_rule_targets` 0016/P7, `notification_rules` 0016/P7, `notification_settings` 0016/P7, `notifications` 0013/P7, `push_subscriptions` 0023/P9, `recorder_credentials` 0008/P3, `recorders` 0008/P3, `recording_configs` 0024/P10, `recording_days` 0024/P10, `recording_segments` 0024/P10, `retention_policies` 0010/P6, `site_privacy_profiles` 0020/P8, `sites` 0005/P2, `snapshots` 0010/P6, `status_transitions` 0009/P4, `stream_assignments` 0009/P4, `stream_runtime` 0009/P4, `stream_sessions` 0009/P4, `streams` 0008/P3, `support_grant_cameras` 0019/P8, `support_grants` 0019/P8, `support_ticket_messages` 0018/P7, `support_ticket_refs` 0018/P7, `support_tickets` 0018/P7, `tenant_ai_modules` 0011/P6, `time_schedules` 0008/P3, `video_clips` 0010/P6, `viewer_sessions` 0009/P4
- **audit** (4): `actor_labels` 0004/P1, `anchors` 0026/P11a, `audit_logs` 0004/P1, `chain_heads` 0004/P1
- **billing** (14): `billing_accounts` 0014/P5, `entitlement_overrides` 0006/P2, `invoice_lines` 0017/P7, `invoice_sequences` 0017/P7, `invoices` 0017/P7, `payments` 0017/P7, `provider_events` 0025/P10, `subscription_changes` 0014/P5, `subscription_items` 0014/P5, `subscriptions` 0006/P2, `usage_alerts` 0014/P5, `usage_checkpoints` 0014/P5, `usage_counters` 0006/P2, `usage_metrics` 0014/P5
- **catalog** (18): `ai_evaluations` 0011/P6, `ai_model_versions` 0011/P6, `ai_models` 0011/P6, `ai_module_versions` 0011/P6, `ai_modules` 0011/P6, `edge_releases` 0022/P8, `features` 0002/P1, `permissions` 0002/P1, `plan_entitlements` 0002/P1, `plan_prices` 0014/P5, `plan_versions` 0002/P1, `plans` 0002/P1, `recorder_compatibility` 0008/P3, `recorder_test_runs` 0014/P5, `regions` 0002/P1, `retention_caps` 0015/P7, `role_permissions` 0002/P1, `roles` 0002/P1
- **identity** (14): `auth_tokens` 0003/P1, `custom_role_permissions` 0020/P8, `custom_roles` 0020/P8, `invitations` 0003/P1, `membership_camera_groups` 0008/P3, `membership_cameras` 0008/P3, `membership_sites` 0005/P2, `memberships` 0003/P1, `registration_requests` 0003/P1, `sessions` 0003/P1, `user_credentials` 0003/P1, `user_recovery_codes` 0020/P8, `user_totp` 0020/P8, `users` 0003/P1
- **jobs** (3): `jobs` 0004/P1, `outbox` 0004/P1, `schedules` 0004/P1
- **media** (3): `media_nodes` 0009/P4, `revocations` 0009/P4, `stream_stats_5m` 0014/P5
- **ops** (6): `backup_runs` 0021/P8, `component_heartbeats` 0004/P1, `error_groups` 0021/P8, `provider_callbacks` 0025/P10, `rate_limits` 0004/P1, `replay_jti` 0004/P1
- **platform** (20): `account_recoveries` 0021/P8, `admin_credentials` 0003/P1, `admin_recovery_codes` 0003/P1, `admin_sessions` 0003/P1, `admin_tokens` 0003/P1, `admin_users` 0003/P1, `ai_quality_daily` 0024/P10, `ai_rollouts` 0011/P6, `ai_workers` 0011/P6, `cost_allocations` 0026/P11b, `cost_rates` 0021/P8, `idempotency_keys` 0003/P1, `legal_documents` 0003/P1, `notification_providers` 0016/P7, `replay_ledger` 0021/P8, `security_incidents` 0026/P11a, `service_accounts` 0003/P1, `settings` 0003/P1, `tenant_purges` 0021/P8, `tenants` 0003/P1

## 5. Networking architecture

**Status.** Design only. P3 core: LAN discovery, manual IP, outbound control channel. P4 core: RTSPS ingest. P8: proxy support and MediaRelay CONNECT tested against a SIMULATED proxy; WSS tunnel spike. P9: real NAT, VLAN, PoE, proxy and TLS-inspection proof (HARDWARE-DEPENDENT, L3).

**Example site** (illustrative addresses; customer in the USA, cloud in another region)

| Device | Address | Role |
|---|---|---|
| Router, NAT, firewall | 192.168.1.1 | DHCP, DNS forwarder, NAT; only outbound TCP 443 is needed |
| NVR | 192.168.1.100, DHCP reservation advised | RTSP 554, ONVIF/HTTP 80/443 (real ports read from the device) |
| Edge PC | 192.168.1.50, wired preferred | reads the NVR; zero non-loopback listeners; no UPnP or port-forward code |
| PoE cameras | NVR-internal subnet | never routed or bridged; read only through the NVR LAN port |
| Remote browser | any network | app.<d> 443; WHEP to the media node 443 + UDP/TCP 8189 |

The cloud stores `recorders.host` as data only; no cloud code dials it (D-108). Every dial runs `target_policy`: IP literal, private, inside a connected subnet or a CIDR added in Setup (D-133).

```mermaid
flowchart LR
  subgraph LAN["Customer LAN 192.168.1.0/24, illustrative"]
    CAM["IP cameras on isolated PoE subnet"] --> NVR["NVR 192.168.1.100"]
    NVR -->|"RTSP 554, ONVIF 80"| EDGE["Edge PC 192.168.1.50"]
    EDGE -.->|"WS-Discovery UDP 3702, same L2"| NVR
    EDGE --> RT["Router NAT 192.168.1.1, DHCP, DNS"]
    EDGE -.->|"optional, P8"| PX["HTTP CONNECT proxy"]
    PX -.-> RT
  end
  RT ==>|"outbound TCP 443 only"| NET(("Internet"))
  NET -->|"control HTTPS + WSS"| API["api.d /edge/v1"]
  NET -->|"media RTSP in TLS"| ING["node-region.ingest.d"]
  NET -->|"updates"| DL["dl.d"]
  ING --> MED["node-region.media.d WHEP, LL-HLS"]
  BR["Remote browser"] -->|"443 + UDP/TCP 8189"| MED
  BR -->|"443"| APP["app.d"]
```

**Network rules**

| Topic | Design |
|---|---|
| Wi-Fi | allowed; NET-WIFI warning at loss > 1 % or RTT p95 > 50 ms for 5 min; no ARP reply on the same subnet = LAN-ISOLATED |
| VLAN (D-109) | PA: edge in the camera VLAN, internet egress only. PB: edge in office VLAN + ACL to recorder RTSP/HTTP ports, manual IP. PC: dual NIC, recorder NIC without gateway or DNS, no routing, ICS or bridge |
| Overlap | same prefix + same gateway MAC on two adapters = one network: NET-DUP-PATH, prefer wired, pin iface_guid; refuse only if identities differ or cannot be proven; Hyper-V, WSL, VPN adapters ignored unless they route to the recorder |
| NAT, CGNAT | outbound only; WS ping 20 s keeps the mapping |
| DNS | OS resolver, A + AAAA, happy eyeballs 250 ms; private answer for our host = NET-DNS-HIJACK; no DoH |
| DHCP | interface-change event + 10 s poll rebinds discovery; recorder address change = evidence-based relocation (D-121, P5) |
| Multicast | WS-Discovery per NIC to 239.255.255.250:3702, TTL 1, probes at 0 and 1 s, 3 s window; does not cross VLANs, so manual IP is always offered |
| Proxy (P8) | direct, system (WinHTTP, then PAC), manual; env and HKCU ignored; Basic only; NTLM, Negotiate, SOCKS DEFERRED(P9) |
| TLS inspection (D-113) | tls_mode verified, inspected or unknown_root per host; non-verified = update_only; a local audited Accept switch allows control, then media needs the WSS tunnel |
| Firewall | read-only firewall diagnostics; socket errors mapped to codes (NET-FW-LOCAL, LAN-ROUTE, LAN-PORT) |

**Required outbound endpoints** (nothing inbound to the site)

| From | To | Port | Plane | Via proxy |
|---|---|---|---|---|
| edge | api.<d> /edge/v1, HTTPS + WSS | TCP 443 | control | CONNECT (P8) |
| edge | <node>-<region>.ingest.<d> | TCP 443 (dev 8322) | media | MediaRelay CONNECT (P8) or WSS (P9) |
| edge | dl.<d> | TCP 443 | updates | CONNECT |
| edge | site DNS, NTP, CRL/OCSP | 53, UDP 123, 80/443 | OS | - |
| edge | recorder | TCP 554, 80/443 | LAN | never |
| edge | 239.255.255.250 | UDP 3702 | LAN discovery | never |
| browser | app.<d>; <node>-<region>.media.<d> | 443; 443 + UDP/TCP 8189 | app, playback | - |

Cloud inbound: 443 (HAProxy SNI passthrough), 80 ACME, 8189 ICE, 22 from admin IPs; SRT 8890 closed. Ingest admission: 300 connections per 10 s and 1,000 concurrent per IP (D-231).

**Planes (D-136).** Control: api host, device token 600 s. Media: ingest host, publish ticket 24 h. Live playback: media host, view ticket 12 min. Recorded playback (P10): app host + 60 s signed object URL. Separate hosts, credentials and failure domains; control loss never stops running video.

**Long haul and reconnect.** Estimated single-TCP goodput at 250 ms RTT is about 1.37 Mbps at 0.1 % loss and 0.43 Mbps at 1 %; the default sub-stream needs 553 kbps per connection, so it fails at 1 % loss. P5-full runs a 10 s single-flow test to the assigned ingest host; enabling returns 409 uplink_insufficient (overridable, audited) when p10 < 1.5 x stream kbps, with advice to lower the sub-stream bitrate (D-235). SRT stays DEFERRED (D-138). Redial: full jitter 1-8 s plus an immediate staggered retry on network change; admission denials back off up to 60 s (D-230).

**Development ports (all configurable).** Dev, loopback unless noted, all env configurable. PostgreSQL AIV_PG_PORT 15432; API+gateway AIV_API_PORT 8000; internal AIV_INTERNAL_PORT 8001 (never routed by Caddy); platform AIV_PLATFORM_PORT 8010; media agent AIV_MEDIA_AGENT_PORT 8020; AI health AIV_AI_PORT 8030; web AIV_WEB_PORT 3100; admin AIV_ADMIN_PORT 3101; Caddy AIV_HTTPS_PORT 8443 (app, admin, media, api .localhost; binds 127.0.0.1 and ::1; h1 h2). Cloud MediaMTX AIV_MTX_*: RTSP private 8554, RTSPS 8322, HLS 8887, WHEP 8889, ICE udp+tcp 8189, API 9997, metrics 9998, playback 9996. Edge MediaMTX AIV_EDGE_MTX_*: API 19997, RTSP 18554, metrics 19998. Edge Setup UI AIV_EDGE_UI_PORT 18180 (0 = auto in service mode); MediaRelay one ephemeral 127.0.0.1 port per stream. Mock NVR AIV_MOCK_*: facade 127.0.0.77:10554, inner MediaMTX 10555, API 29997, ISAPI 18080, Dahua 18081, WSD udp 13702 (3702 optional). Fault proxy AIV_FAULT_*: control 18900, media 18322, API 18443. Production inbound: 443/tcp (HAProxy SNI passthrough with PROXY protocol: app, api, admin, media, ingest, dl), 80/tcp ACME, 8189 udp+tcp ICE, 22 from admin IPs; SRT 8890 closed. Edge outbound: TCP 443 only (plus site DNS/NTP and LAN recorder ports).

## 6. Edge Connector architecture

**Status.** Design only. P3 core: developer build run from the workspace (installer PLANNED P8), pairing, WS control, DPAPI store, manual add and WS-Discovery, adapters onvif, generic_rtsp and hikvision, Setup UI. P3 completion: dahua, diagnosis codes, watchdog. P8: installer, signed update and rollback, proxy, bandwidth test, key rotation, edge replacement. Windows service, DPAPI under a virtual account and code signing are HARDWARE/PROVIDER-DEPENDENT(P9). Every vendor is SIMULATED-ONLY until L2.

**Processes**

| Process | Account | Does |
|---|---|---|
| edge-host.exe, service AIVisionEdge, delayed auto-start | NT SERVICE\AIVisionEdge | supervises core, A/B version pointer; no network |
| edge.exe: core, Setup UI, MediaRelay | same | control, recorders, secrets, diagnostics |
| mediamtx.exe, ffmpeg.exe | same, in a Job Object | loopback pump; ffmpeg strips audio or is the fallback pump |
| edge-updater.exe (P8) | LocalSystem, demand start; service may only START it | verifies and installs packages; no network |
| edge-setup.exe | user, asInvoker | tray launcher; holds no secret |

**Setup app vs service (D-114).** There is no privileged UI process. The service serves the Setup UI on 127.0.0.1. The launcher reads a 60 s code from a named pipe (Administrators + operators.json SIDs); the operator types it and gets a 30 min bearer. Pages: service, pair, network/proxy, recorders, credentials, channels/profile, permissions, stream test, bandwidth, diagnostics, logs, update.

```mermaid
flowchart TB
  subgraph SVC["Service AIVisionEdge, virtual account, Job Object"]
    H["edge-host.exe, A/B pointer"]
    subgraph CORE["edge.exe core"]
      UI["Setup UI 127.0.0.1"]
      CT["Control client"]
      RM["Recorder managers, canary, auth circuit"]
      SS["Stream supervisors, redial guard"]
      RL["MediaRelay, P8"]
      SEC["Secret store DPAPI + AES-GCM"]
    end
    M["mediamtx.exe"]
    F["ffmpeg.exe"]
  end
  H -->|"start, heartbeat 5 s"| CORE
  L["edge-setup.exe, user"] -->|"named pipe, 60 s code"| UI
  UP["edge-updater.exe, LocalSystem, no network"]
  CORE -->|"start only"| UP
  UP -->|"verify, install, pointer"| H
  RM -->|"RTSP, HTTP on LAN"| REC[("Recorders")]
  SS --> M
  M -->|"native forward, pinned fingerprint"| ING["Cloud ingest 443"]
  F --> RL
  RL -->|"direct TLS, CONNECT or WSS"| ING
  CT -->|"HTTPS + WSS 443"| API["Cloud api"]
```

**Identity and pairing (D-134, D-225).** 15 min single-use code, burnt after 5 failures; two P-256 keys (proof of possession); 6-digit match typed in the dashboard, 3 wrong = rejected. Device token by private_key_jwt: typ dt+jwt, aud edge, 600 s; assertion max 60 s, jti used once. Until WP 5.6 only policy_mode=delegated (D-123); then local mode holds allow_forwarding and allow_ai per channel at the edge, enforced on both sides (409 edge_policy_denied). Key rotation every 180 d, proof by old and new key (P8, D-119).

**Secrets.** DPAPI-wrapped AES-GCM data key in ProgramData (ACL SYSTEM, Administrators, service SID). M1 recorder passwords are typed in the Setup UI; sealed dashboard entry (ECIES P-256) is P5 completion; the cloud keeps only version and masked hint (D-132). A new credential stays candidate until one canary passes (D-120). Issuer, hosts and update keys live in a signed build_profile.json; env overrides work only in dev builds.

**Revocation (D-118).** Crypto-erase only on a signed RevocationNotice (rev+jws, bound to device_id and key thumbprint; its key certificate is signed by an offline update key) or on local unpair or uninstall. A bare 401 or close 4403 only stops streams. Edge replacement is P8 only (D-229).

**Recorder safety.** Unauthenticated identity check before any credential; one canary per recorder with a recorder-wide auth circuit (at most one credentialed failure); session budget 4 until measured, +1 per clean 10 min run, cap 8 (D-129); in LIVE the supervisor polls MediaMTX every 1 s and deletes non-running paths before the 5 s source retry (D-233); adapters are read-only (D-045).

**Updates and rollback (P8, D-116, D-127).** Manifest signed with Ed25519 (two pinned offline keys) plus Authenticode; re-hash after copy, seq floor, pointer {current, previous, trial, attempts}. Promote after 10 min healthy and >= 90 % of desired-enabled streams (recorder answers unauthenticated OPTIONS) back within 5 min. A seq is marked bad only on a crash loop or failed hello; otherwise retried next window, max 3. Cloud down at start: trial up to 24 h. Keep 2 versions. Key rotation and credential promotion are refused during a trial. state.db changes stay additive within N and N-1; rollback never restores a backup automatically. Cloud accepts protocol N and N-1 with 180 d notice; pairing, token, update, key and deregister endpoints are frozen; older edges get update-only mode (close 4426).

**Diagnostics and limits.** The first failing check gives one code: NET-* (DNS, TCP, proxy, captive portal, TLS inspection, clock, WebSocket, ingest, uplink), LAN-* (policy, route, off, isolated, port), REC-* (moved, different device, auth, lockout, Basic-only, ONVIF off, 404, video loss, stall, session limit, codec, B-frames, audio). JSON logs 10 MB x 10, 14 d, redacted, uploaded only by command or click; unsupported-model report without host, user or secret (D-126). Bandwidth test P8: 10 s or 25 MB, once per 10 min (D-130). Limits: 8 recorders; 8/16/32 streams by host tier, default 16. Pilot builds expire in 30 d and show their hash; production builds come only signed from dl.<d> (D-128). Uninstall wipes the data key first; the recorder is untouched. Linux: same core, systemd units tested P8, install P9.

## 7. Media streaming and recording architecture

**Status.** Design only. P4 core (G4-core): RTSPS ingest, tickets, WHEP on 2 channels, kill-link recovery, revoke kick, wrong-tenant ticket denied. G4-full: LL-HLS, 1/4/9/16 grid, quality stats, placement budgets. P7: event clips. P10: continuous recording, with no stub routes or controls before. Historical NVR playback: SPI designed, no route until per-model L2 evidence. Latency figures are unmeasured targets.

**Path and targets.** Recorder -> edge (RTSP on LAN) -> edge pump -> RTSPS over TCP 443 -> MediaMTX 1.21.4 node -> WHEP, then LL-HLS, to the browser; the AI worker reads the same path over private RTSP. Enable to live <= 15 s; first frame p95 <= 4 s loopback, <= 6 s remote; WHEP p95 <= 1.5 s at GOP <= 2 s; live again <= 30 s after link restore (gate); revoke to kick <= 5 s with a synced agent.

**Protocol matrix**

| Case | Transport | Phase |
|---|---|---|
| N1 outbound 443 open, NAT, CGNAT, 4G | RTSPS/TCP direct: native forward with fingerprint from signed desired state, or FFmpeg pump | P4 core |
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

## 8. AI processing architecture

**Status.** Design only. P6 core: person_detection 1.0.0 (presence) and restricted_zone_intrusion 1.0.0 (intrusion), released through WP 6.5b with accuracy and latency evaluation rows (`aiv ai release`). Inference is real; the video source is SIMULATED (mock NVR + licensed clips). CPU only, 1-2 cameras, N < 20 = INDICATIVE, no accuracy wording in the UI before P9.

**Module registry, all 12.** Benchmark cells read "not measured yet" until an ai_evaluations row exists (D-188).

| # | Module | Planned model | Input, fps min/rec | Compute | Status now -> target |
|---|---|---|---|---|---|
| 1 | Person Detection | YOLOX-Tiny 416, f32 | 416, 2/3 | CPU | PLANNED -> available P6 core |
| 2 | Helmet | own fine-tune, no weights yet | 640, 1/2 | GPU preferred | PLANNED(P10) |
| 3 | Safety Vest | own fine-tune | 640, 1/2 | GPU | PLANNED(P10) |
| 4 | Fire | own fine-tune YOLOX-S | 640, 1/2 | GPU | UNAVAILABLE: life-safety, no validated model |
| 5 | Smoke | same | 640, 1/2 | GPU | UNAVAILABLE |
| 6 | Restricted Zone Intrusion | Tiny + zone | 416, 2/3 (entry/exit 3/5) | CPU | intrusion P6 core; entry/exit 1.1.0 P6 completion |
| 7 | Vehicle | Tiny, vehicle classes | 416, 5/8 | CPU, about 2x person | PLANNED(P10) |
| 8 | Crowd | YOLOX-S 640, download needs approval | 640, 1/2 | GPU preferred | PLANNED(P10) |
| 9 | Loitering | Tiny + long tracking | 416, 1/2 | CPU | PLANNED(P10) |
| 10 | Fall | YOLOX-Pose tiny candidate | 416, 5/8 | CPU or GPU | UNAVAILABLE |
| 11 | PPE Compliance | helmet + vest | 640, 1/2 | GPU | PLANNED(P10) |
| 12 | Line Crossing | Tiny + tracking | 416, 3/5, source >= 5 fps | CPU | P6 completion only if its L1 gate passes (>= 8 ground-truth crossings), else PLANNED |

YOLOX code and weights are Apache-2.0; COCO image lineage awaits counsel; the first-party weight hash must equal the pinned value (D-173). `available` needs a released version; released needs an accuracy row, a latency row and a worker evaluator (CHECK + test). Planned and unavailable cards have no controls; API 409 module_not_available. Activation needs ai.manage, scope all and an ai_use consent row (D-185). Non-biometric by design: detect and keypoint tasks only, no embeddings, per-camera unlinkable track ids (D-184).

**Zone and rule data path**
1. Editor at /cameras/[id]/ai over live video or a zone_reference snapshot (<= 15 min old, same stream signature).
2. SVG viewBox 1000 x 1000/DAR; points saved as 0..1 of the coded frame, 5 decimals, origin top-left (D-174, D-175).
3. PUT /cameras/{id}/ai-layout with If-Match validates (3-32 points, area >= .0005, line >= .05, <= 10 zones, <= 20 rules), replaces configurations, zones and rules in one transaction, bumps ai_config_version and writes an immutable ai_config_revisions row (D-168, D-176).
4. The worker sends config_version on each 10 s renew and gets AiCameraBundleV1 only when newer; applied at a frame boundary, target <= 12 s; UI shows "saved vN, applied vM".
5. Events carry config_version and are accepted if triggered_at <= superseded_at + 30 s (D-186).
6. Stream change: size change within 2 % DAR = rescaled; DAR > 2 % = review, keeps running, events flagged; channel or rotation change = invalid, rules paused (D-179). Line side test uses shared TS/Python vectors (D-177).

```mermaid
flowchart LR
  MTX["MediaMTX private RTSP, ai ticket"] --> DEC["Decode, 1 thread per camera"]
  DEC --> SMP["Sampler 1-10 fps, default 3"]
  SMP --> MB["Mailbox size 1, drop older than 2 s"]
  MB --> DRR["Fair queue: tenant, then camera"]
  DRR --> INF["YOLOX-Tiny 416 f32, OpenVINO or ORT"]
  INF --> TRK["Tracker, per-camera ids"]
  TRK --> RUL["Zone FSM, line crossing"]
  RUL --> EP["Episode FSM, cooldown, dedupe"]
  EP --> SP["Spool 500 MB or 24 h"]
  SP -->|"lease token + fence"| API["Internal API"]
  API --> EVT[("events + outbox")]
  API --> SNP["Snapshot via evidence slot"]
  EVT --> NOT["Notifications, SSE"]
  INF -.->|"hash or golden test fails"| MI["model_invalid, no leases"]
  DRR -.->|"overload 10 s"| BP["lower fps, then release lease: waiting_capacity"]
  SP -.->|"5xx or transport error"| OG["continue up to 15 min"]
  SP -.->|"409 fence lost"| ST["stop, new owner adopts within 85 s"]
```

**Failure handling and capacity.** Model load = sha256 + 20 warm-ups + golden IoU > .9, else model_invalid and no leases. Dedupe: source_key unique, same rule +-5 s, cooldown, storm guard 60 events/h. A config change closes open episodes (config_changed). A 4 vCPU host runs 2 processes x 2 threads; admission units = floor(min(0.6 / p95_infer, (vCPU x 0.6 - decode_cpu_sum) / cpu_per_inference)); at 34.2 ms f32 that is about 17 inferences/s, about 5 cameras at 3 fps per process (estimate). Overload for 10 s: fps x 0.8 down to the module minimum; still over after 60 s: release the newest lease, waiting_capacity, platform alert.

**Leases (D-180).** TTL 30 s, renew + keep-alive every 10 s; on transport error or 5xx continue up to 15 min; on 409 stop. After recovery: 45 s exclusive renewal, orphan close suspended until 90 s after recovery; adopt window 85 s; orphans close at 90 s (worker_lost). Same az first, another az after 30 s. Disabling a worker denylists its ai ticket and kicks (D-028).

**Model updates (D-182).** P6: one seeded full rollout plus rollback to the previous model at next renew. Shadow and canary DEFERRED(P10); bf16 and int8 are separately evaluated variants. Metrics carry no tenant label; per-tenant meters come from /ai/runtime counters.

**Real-inference gate (D-193).** RTSP -> edge -> cloud -> worker; checks inference counters, model sha256 and provenance; empty scene gives 0 events; zeroed weights make the worker refuse. Fake detectors live only in tests/support.

## 9. Events, notifications and evidence

**Status.** Design only. P6 core: events table, ingest and snapshot (an SSE toast may appear). P7 core, first package: event list + in-app alert. P7 completion: ack, resolve and false positive with history, clips, email, rules, escalation, delivery log, exports, reports. Channels: in_app P7 core; email P7 with a file sink (real delivery PROVIDER-DEPENDENT); web push PROVIDER-DEPENDENT(P9), with no table or endpoint before; SMS and WhatsApp PROVIDER-DEPENDENT(P10); webhook DEFERRED(P10).

**Event record (D-198).** tenant, site, camera, recorder, edge, module_version, model_version_id, rule_id, ai_configuration_id, config_version, type, severity (info only for system events), occurred_at, peak confidence, track ref, snapshot and clip through event_evidence, status, ack and resolve fields, resolution_code, ref (E- + 10 base32), occurrence_count, suppressed_count, parent_event_id, end_reason. event_actions is the append-only history; audit covers security actions only (D-087).

**Creation and dedupe.** AI events need a valid lease fence and config revision (D-186). Layers: source_key UNIQUE; same rule +-5 s; engine merge gap and cooldown; storm guard 60 events/h per camera and rule, then suppressed_count grows and one event_storm notice is sent (D-200). System events (camera.offline, edge.offline, recorder.unreachable, recorder.auth_failed, ai.error, clip.failed, storage quota, notify.delivery_failed) are raised after 120 s and auto-resolved after 60 s stable; an edge outage is one parent event whose cameras are silent children; a platform-side unknown never alarms a customer (D-199). Alerts leave at event creation without waiting for evidence; events older than 900 s at receipt are in-app only and flagged Delayed (D-208).

```mermaid
stateDiagram-v2
  [*] --> open : AI ingest, system sweeper or manual
  open --> acknowledged : ack
  open --> resolved : resolve or system recovery
  open --> false_positive : reason_code required
  acknowledged --> resolved : resolve
  acknowledged --> false_positive : reason_code required
  acknowledged --> open : reopen
  resolved --> open : reopen
  false_positive --> open : reopen
  resolved --> [*] : retention expiry
  false_positive --> [*] : retention expiry
```

Every transition needs If-Match; a same-state repeat returns 200 without a history row. False-positive counts drive suggestions that are never auto-applied (D-183).

**Notification pipeline**
1. The event transaction writes jobs.outbox with an audience: scope (channel rule; NULL channel uses the site rule; NULL site needs scope all), member, or tenant with no ids in the payload (D-026).
2. notify.evaluate matches rules (types, modules, minimum severity, targets, schedule). No rule = default: in-app to everyone in scope, email for high and above to company and site managers.
3. Cooldown keyed by (rule, camera, event_type). Escalation row UNIQUE(event, rule), up to 5 steps snapshotted at start (D-207).
4. Recipients = roles and memberships only, intersected with active membership, event.read and scope, at fan-out and again at delivery. Preferences: the most specific of camera, site, member and tenant default wins; quiet hours defer, go in-app only or drop; per-channel caps.
5. dedupe_key = sha256(event, step, repeat, member, channel, destination), so overlapping rules send once.
6. Ack, resolve or false positive stops later steps in the same transaction; the sender rechecks state before each step.

**Channels**

| Channel | Status | Tries, backoff | Expiry | Delivered proof |
|---|---|---|---|---|
| in_app | P7 core | committed with the event | - | row; read_at |
| email | P7; real SMTP PROVIDER-DEPENDENT | 6, 30 s x 2^n, cap 1 h | 6 h | none: SMTP 250 = accepted only |
| web_push | PROVIDER-DEPENDENT(P9) | 4 | 1 h, critical 4 h | service-worker receipt |
| sms, whatsapp | PROVIDER-DEPENDENT(P10) | 3 | 15 or 30 min | signed provider callback |
| webhook | DEFERRED(P10) | - | - | - |

```mermaid
stateDiagram-v2
  [*] --> queued
  [*] --> deferred : quiet hours
  [*] --> suppressed : cap, mute, scope, cooldown
  [*] --> not_configured : provider pending
  deferred --> queued : not_before reached
  deferred --> suppressed : event closed
  queued --> sending : claim, lease 60 s
  queued --> suppressed : event acknowledged
  queued --> expired : expires_at
  sending --> accepted : provider accepted
  sending --> retry_wait : retryable or rate limited
  sending --> failed : permanent, or unknown on a paid channel
  retry_wait --> sending : next attempt
  retry_wait --> dead : attempts exhausted
  retry_wait --> expired : expires_at
  accepted --> delivered : receipt or callback
  accepted --> failed : bounce
  delivered --> read : read receipt
  dead --> queued : manual retry
  failed --> queued : manual retry
```

**Provider rules.** One SPI per channel with config_status ready, not_configured, disabled or not_implemented. Secrets come only from files named by secret_ref; the DB and admin API never accept a secret (D-201). No stub ever returns success: a missing provider shows "Pending: provider not configured", no toggle, and the API returns 409 channel_unavailable (D-206). The send runs outside the claiming transaction. "Accepted" is not "delivered"; an unknown outcome is retried only on free or idempotent channels (D-205). Circuit per provider: 10 consecutive failures or 50 % of 20 in 60 s opens it for 60 s. Dead rows stay visible with retry and a fallback channel; if every recipient of a high or critical event fails, company admins get notify.delivery_failed. Alert mail carries a login link and no image by default (D-092).

## 10. Frontend: customer app and Super Admin

**Status.** Design only. Two Next 16.4.6 apps, web (app.<d>) and admin (admin.<d>), plus packages ui, api-client (generated), player and zone-editor. HTML is a thin no-store shell with a nonce CSP; all data comes from FastAPI on the same origin (D-090). Each page has page.meta.ts {route, permission, scope, operationIds, phase, core, nav}; nav, gates and sitemap are generated from it, and a route whose API is not built is absent from the build (D-210). Known but unavailable features show a CapabilityNotice with no control. Phase "c" = M1 core.

**Customer app**

| Area | Routes | Permission | Phase |
|---|---|---|---|
| Auth | /login, /register, /register/complete, /verify-email, /forgot-password, /reset-password, /accept-invite, /select-tenant, /blocked | public, session | P2 c; reset, invite P2 |
| Onboarding | /onboarding, 12 steps computed by the server | edge.pair | P3 c |
| Monitor | /overview, /live (grid 1/4/9/16), /live/[id] | site.read, live.view | /live/[id] P4 c; grid G4-full |
| Cameras | /cameras, /cameras/[id] (overview, stream, health, schedule, events), /cameras/[id]/ai zone editor, /camera-groups | camera.*, ai.manage, group.manage | P5 c, P6 c |
| Setup | /sites, /edge, /edge/[id], /edge/pair, /recorders, /recorders/[id], /compatibility | site.*, edge.*, recorder.* | P2 c, P3 c, P5 |
| AI | /ai module catalog; planned cards without controls | ai.read | P6 c |
| Events | /events, /events/[id], /evidence, /exports | event.*, evidence.* | list P7 c; ack, clips, exports P7 |
| Alerts | /notifications, /n/[id], /settings/notifications, /settings/alert-rules | notification.* | inbox P7 c; push card Planned (P9) |
| Insight | /reports/[key], /usage | report.read, usage.read | P7, P5 |
| Admin | /users, /roles, /billing, /audit, /support-tickets, /settings/company, /settings/retention, /settings/support-access, /settings/data | company_admin keys | P2-P8; custom roles, grants, closure P8 |
| Recording | /recordings, /settings/recording | recording.* | P10; absent before |

Navigation follows server effective_permissions: company admin sees Monitor, Setup, Insight and Admin; site manager the same without users, billing, audit and company settings; operator in cameras mode sees Overview, Live, Events, Evidence, Cameras; viewer in cameras mode sees Live and Events. Mobile bottom bar: Live, Events, Alerts, More.

**Super-admin app** (own host, cookie and session; TOTP; polls every 15 s, no SSE)

| Routes | Purpose | Phase |
|---|---|---|
| /activate, /login, /totp/enroll | single-use activation token, then TOTP | P2 c (API) |
| /tenants, /tenants/[id] | summary, subscription, overrides, usage, edges, tickets, audit; suspend dialog (owner, re-auth) | API P2 c; screens G2-full |
| /overview, /usage, /costs, /storage | counts, top consumers, cost attribution without names | P5, P8 |
| /plans, /subscriptions, /invoices | plan versions, entitlements, change queue | P2, P5, P7 |
| /edge-health, /media-nodes, /ai-workers, /ai | fleet health, module availability, release, rollback | P4-P6 |
| /compatibility | registry editor; "supported" needs L2 evidence | P5 |
| /system, /capacity | health, errors, dead-letter jobs, deliveries; budget fill | P8 |
| /support-tickets, /grants/[id]/view | tickets; watermarked player only with an active grant + re-auth | P7, P8 |
| /data-requests, /edge-releases, /notification-providers, /service-accounts, /admins, /audit, /config | owner and ops tools | P2-P8 |

**State kit (every data route)**

| State | Rule |
|---|---|
| Loading | skeleton after 150 ms |
| Empty | reason + next action, only if permitted |
| Error | code, message, request_id, Retry; cached data stays visible |
| Stale | a status older than 60 s by server clock without a live SSE shows "Unknown (last value, time)" (D-211) |
| Forbidden | no API call; out-of-scope and foreign ids render the same NotFound |
| Service profile | one banner per profile; each says "Your recorder keeps recording locally" |

Errors: 401 destroys players, clears cache and goes to /login?next; 403 reauth_required opens ReauthDialog and retries once; 409 entitlement_exceeded opens LimitDialog; 412 opens a merge dialog; 429 shows a Retry-After countdown; media 401/403 renews once, then opens a new session.

**Realtime (D-215).** One SSE stream per browser: Web Lock leader + BroadcastChannel; a follower takes over after 25 s. Hints only; the client refetches (coalesced 500 ms, max 1 per key per 2 s). Keep-alive 15 s re-resolves the session and never extends idle time (D-080); max age 30 min; 5 streams per user; 2 missed keep-alives = stale + 15 s polling. Topics carry an outbox audience (D-026).

**Live and editor.** Grid max 16 tiles; 9 at deviceMemory <= 8, 4 at <= 4; one step down after 20 % dropped frames for 10 s; stop after 2 s off-screen or 30 s hidden; session kept 20 s after a tile leaves (D-213). Player: WHEP first, join and renew timeout max(8 s, gop_ms + 3 s), make-before-break renewal, no HLS fallback while ICE is up and bytes flow, frozen frames always show their time (D-236). Zone editor: polygon and line tools from module ui_capabilities, undo 100 steps, keyboard and non-drag paths, coordinate table on small screens (D-178).

**Responsive, time, language, budgets.** Tables become cards below 768 px; master/detail becomes tabs below 1024 px; grid 4/2/1. UTC on the wire; rows show site time with offset; 23 h and 25 h days tested (D-216). English plus pseudo and RTL test locales; WCAG 2.2 AA target. Targets: shell JS <= 240 kB gzip, live page <= 270 kB, LCP <= 2.5 s, heap <= 120 MB after 30 min of 4 tiles.

## 11. Subscription, billing, usage and customer lifecycle

**Status.** Design only. P2 core: registration, trial from setting signup.plan_version_id, entitlements, service_profile, suspend API. P5: metering and plan change. P7: invoices with a manual billing provider. P8: closure, tenant export, purge, account recovery. P10: payment provider (PROVIDER-DEPENDENT), sandbox-tested after G9-core; live keys only after G11a-core (D-237). No prices or limits in code; Starter, Business and Enterprise are illustrative seed rows; production signup returns 503 until a plan is published (D-039).

**Customer lifecycle**

| Step | Mechanism | Phase |
|---|---|---|
| 1-4 register, verify, company, admin | POST /auth/register (no password; home_region, documents) then /register/complete sets password and creates tenant, default company, company admin and trial in one transaction (D-223) | P2 core |
| 5 trial or subscription | trialing; activation by admin, payment in P10 | P2, P5 |
| 6-11 site, edge, recorder, channels, AI, live | server-computed GET /onboarding/state | P2-P6 core |
| 12-13 alerts, usage | events and in-app alert; 5 min metering | P5-P7 |
| 14-15 renewal, upgrade, downgrade | preview (15 min quote), then confirm through definers (D-046) | P5 |
| 16 suspend, reactivate | platform_owner only (D-044) | P2 |
| 17 export, deletion | export job tenant_data; /company/closure; purge as app_eraser (D-059) | P8 |
| reset, invitations, support | single-use mail tokens; invite carries role and scope; tickets P7, video grants P8 | P2-P8 |
| recovery | uniform 202, ticket, out-of-band check, 2 admins, 72 h cooling, then an invitation, never a session (D-061) | P8 |

```mermaid
stateDiagram-v2
  [*] --> active : registration_complete
  active --> suspended : platform_owner, re-auth, reason, read_only or blocked
  suspended --> active : reactivate, owner only, epoch+1
  active --> closing : tenant or platform closure, typed ref, re-auth
  suspended --> closing : platform closure
  closing --> active : cancel in cooling-off
  closing --> suspended : legal_order applied, closure cancelled
  closing --> purging : purge_after reached, no legal_order
  purging --> closed : certificate only if deleted = pre and post = 0
  closed --> [*]
```

Cooling-off 30 d (min 7). Cancel returns to status_before_closing; a tenant may cancel only its own closure. suspend_mode is orthogonal and survives closing and purging; a tenant cannot start closure while suspended for security_abuse or legal_order. A nonpayment suspension needs restricted or expired plus notice (409 notice_not_met).

```mermaid
stateDiagram-v2
  [*] --> trialing : signup plan setting
  trialing --> active : activation
  trialing --> grace : trial ended
  grace --> expired : trial grace 7 d over
  active --> active : renewal
  active --> past_due : invoice overdue D0
  past_due --> grace : D+7
  grace --> restricted : D+21, automatic ceiling
  restricted --> expired : human-scheduled stop, at least 14 d notice
  active --> expired : cancel at period end
  past_due --> active : paid
  grace --> active : paid or activated
  restricted --> active : paid
  expired --> active : paid or reactivated
  expired --> cancelled : replaced or closed
```

Non-payment reaches at most restricted automatically; billing jobs halt if one run would worsen more than max(3, 5 %) of paying tenants (D-042, D-051).

**What keeps working** (one derived service_profile column, written only by billing.recompute_profile, D-040)

| Capability | full | limited | paused | read_only | blocked | closing | closed |
|---|---|---|---|---|---|---|---|
| Customer DVR/NVR local recording | yes | yes | yes | yes | yes | yes | yes |
| Edge service, LAN checks, control | on | on | on | on | on | on | revoked, wiped |
| Forwarding, live, AI, events, clips | on | on | stopped | on | stopped | stopped | off |
| Evidence read and download | yes | yes | yes | yes | CA | CA | no |
| Login | all | all | all | all | CA | CA | none |
| Create resources | yes | no | no | no | no | no | no |
| Protect actions: disable user, revoke, forwarding or AI off, password, MFA | yes | yes | yes | yes | CA | CA | no |
| Billing pages, tickets, export | yes | yes | yes | yes | CA | CA | no |
| Cloud recording (P10) | on | stops after 72 h + 2 notices | stopped, kept | on | stopped | stopped | deleted |

Mapping: trialing, active, past_due, grace = full; restricted = limited; expired = paused; suspension = read_only or blocked. Missing billing data: media continues, creates fail closed. CA = company admins.

**Billing and usage rules**
- Plan change (D-046): upgrade now, downgrade at period end with a keep selection; excess is disabled, never deleted; writes only through billing.quote_change, confirm_change, cancel_change and apply_change; only public, published, non-retired targets.
- Proration by UTC day, integer minor units, half-up per line, currency fixed per subscription (D-047). Invoices: draft, issued, paid, void, uncollectible; gapless number at issue; tax lines typed by admin; no tax-compliance claim (D-050).
- Our DB owns billing data; the provider is only a hosted-checkout rail; never card data (D-048). P10 webhooks: signature over raw body, event-id inbox, re-fetch before applying (D-049).
- Entitlements are checked only on create, enable, invite, accept, confirm and export, never on reconnect, heartbeat, ticket renewal, event ingest or clip upload. Over limit: keep running, block new, 409 entitlement_exceeded (D-058). Monthly meters follow overage_policy block_new, bill or notify_only.
- Every 5 min one transaction turns agent and AI counters into usage_metrics: counts (sites, edges, recorders, users, cameras), streams_active, ingest and egress bytes, viewer and AI seconds, AI frames and compute ms, storage bytes, events, clips (D-053, D-054). A meter without a source shows n/a, never 0 (D-055). Alerts at 70, 90 and 100 %. Cost per tenant uses dated cost_rates in P8, shared pools in P11b; a missing rate shows "no rate configured" (D-056).

## 12. Security, cloud deployment, DR, residency and compliance

**Status.** Design only. Every control is a design until its named test passes. RPO and RTO are proposals, measured only in DR drills. No legal compliance or certification is claimed.

**Security controls**

| Area | Design |
|---|---|
| DB isolation | RLS ENABLE+FORCE, composite keys; runtime roles app_api, app_worker, app_platform, app_eraser never superuser or BYPASSRLS (app_backup per D-095); definer policies generated from one access matrix; meta-test fails on any unlisted table, policy, grant or route (D-034, D-221) |
| Erasure | only `worker --queue erasure` as app_eraser with its own S3 delete key; the runtime key cannot delete; every table classed delete, anonymise or retain (D-222) |
| Browser sessions | opaque, __Host- cookies, HTTPS also in dev, X-AIV-Request header + exact Origin; idle 12 h, absolute 14 d; admin 15 min and 12 h (D-077) |
| Signup, admins | no password before mailbox proof (D-223); admins activate only by single-use 24 h token, TOTP enrolment only from it (D-224) |
| Step-up, MFA | re-auth within 10 min for credentials, member, role and scope changes, exports, deletes, revokes, grants, billing confirm, closure (D-078); admin TOTP P2, tenant TOTP P8, WebAuthn P10 |
| Tokens, keys | every JWT/JWS typed (dt+jwt, lease+jwt, mt+jwt, rev+jws) with aud and purpose; each process loads only keys it signs (D-225); keyring pending, active, retiring; rotation 90-180 d (D-085, D-086) |
| Secret responses | pairing codes, service secrets, TOTP secrets and recovery codes are never stored for replay; replay = 409 already_used (D-226) |
| Media, evidence | node-bound tickets, MediaRevocation in the same transaction, fail-closed agent (D-028, D-136); checksum-bound single-use upload slots (D-155) |
| Audit | per-tenant hash chain with category and correlation id; display labels outside the hash for pseudonymisation; 400 d (D-087, D-088) |
| Human access | DB login enabled by two people for max 60 min; no break-glass to video (D-091) |
| Leak tests | auto-enumerated routes of 4 apps x 5 principals; MEDIA_SURFACES diffed against MediaMTX protocols; a red isolation row blocks commits |

**Cloud deployment**

| Environment | Content | Phase |
|---|---|---|
| Dev | this PC, profiles A-D and M, *.localhost:8443, no Docker | P0-P8 |
| PoC VM | one VM: HAProxy SNI, Caddy ACME, self-hosted PG 18.7, MediaMTX + agent, CPU AI, regional bucket | P9, CLOUD-DEPENDENT |
| P11a | staging + one-region production in separate accounts; approvals, image rollback, managed secrets, PITR, alerting, pen test; after G9-core | P11a |
| P11b | fleet scale, partitions, Valkey, PgBouncer, cells, L4-D/E | P11b |

Provider: recommendation only, the owner decides per region (D-097). PostgreSQL stays self-hosted 18.7 until a managed service offers >= 18.7 (D-094). Hosts: app, api, admin, dl, <node>-<region>.ingest and .media (D-107). ACME renewal at 1/3 life left, alert below 25 % (D-093). CI/CD: build once, SBOM, scan, sign, staging, expand migration, smoke + isolation, approval, production, rolling with WS drain; contract migrations at least 1 release and 7 d later; no down-migration, roll back to image N-1 (D-014). Structured logs and /metrics from P1; collector stack P11a; no per-tenant metric labels (D-103).

**Backup and DR.** P8: pg_dump + age, weekly restore test with catalog test, audit verify and ledger replay. P9+: pgBackRest >= 2.60.1, encrypted, two repos (D-096). Restore gate before readiness (D-060): replay replay_ledger objects newer than the backup; revoke all sessions and open grants; delete auth and admin tokens; mark service accounts rotate_required; add 1,000,000 to stream epochs, edge desired_version and command seq; audit system.restored. Backups expire within 35 d.

| Data class | PoC PC | VM (P9) | Production (P11a, proposal) |
|---|---|---|---|
| Control DB + audit | 24 h / 4 h | 5 min / 4 h | 1 min / 15 min zone; 15 min / 24 h region |
| Evidence | none | 24 h / 24 h | 0 in zone; 24 h / 24 h region, opt-in |
| Media buffer, 60 min | lost | lost / 10 min | lost / 5 min |
| Edge state | re-pair, 30 min | same | same |
| Keys | offline escrow, 0 / 1 h | same | same |
| Logs | best effort | 24 h | 1 h |

**Residency.** home_region is chosen at signup and immutable in v1; media, AI, evidence and backups are bound to it by composite FKs; moving = export, new tenant, erase (D-036). One cell in v1; multi-region is not claimed (D-037). Cross-border support viewing needs a cross_border consent derived from admin country vs region country (D-065). Countries are allowed, review or blocked in jurisdictions.yaml; unresearched = blocked; UAE blocked (D-038, D-098).

**Compliance review checklist (for counsel; no claims)**

| Item | Design hook | Open question |
|---|---|---|
| GDPR | processor role, DPA, DPIA reference, retention, transfers | texts, transfer basis |
| India DPDP, CERT-In | breach clocks (72 h, 6 h), log retention, NTP | whether 180 d logs must stay in India |
| US state laws, BIPA | service-provider terms; no face or biometric features | biometric modules blocked in IL, TX, WA |
| EU AI Act | module regulatory_class, non-biometric design | classification per module |
| UK, UAE, Uganda | jurisdiction rows | UAE blocked until review |
| Consent | consent_records: tos, dpa, privacy, event_evidence, continuous_recording, cross_border, ai_use | all texts are drafts |
| Retention, deletion | min(configured, plan, country cap); purge certificate | country caps ship empty |
| Models, codecs | COCO lineage, FFmpeg, H.264/H.265 patents, audio ban | IP opinion |

## 13. Capacity model (estimates, f32-corrected)

**Status.** Estimates only. Tags: [L] list price or published figure (fetched 2026-11-25), [E] estimate, [M] measured (none yet). The source of truth will be docs/capacity/model.json with every number tagged; tables are generated, never hand-edited (D-105). No capacity or price claim before L4-A/B/C (P9, rented hosts). PC runs B1-B7 give slopes and regressions only; tenant-count tests never support a capacity claim.

**Assumptions**

| Input | Value | Tag |
|---|---|---|
| Per tenant at S10 / S100 / S1000 | 1.2 / 2.0 / 2.5 sites; 16 / 24 / 32 channels; per site 1.0 / 1.0 / 1.1 edges and 1.0 / 1.2 / 1.3 recorders | E |
| Forwarded, AI share | 60 % of connected; AI on 50 % of forwarded | E |
| Stream | sub-stream 512 kbps, 640x360, 10 fps; wire x1.08 | E |
| Viewers | 2 concurrent per tenant x 0.6 coincidence x 6 tiles; 10 viewer-hours/day | E |
| CPU detector | YOLOX-Tiny 416, OpenVINO, 2 threads: 34.2 ms f32 (pinned, default). 12.9 ms bf16 is a sensitivity row needing its own ai_evaluations variant | L, third-party host |
| AI host | 4 vCPU = 2 processes x 2 threads; 3 fps; decode + track 0.04 vCPU per camera; 60 % target load | E |
| GPU | T4 TensorRT FP16: 717 FPS batch 1, 1,143 batch 32; derate x0.40; FP16 is a separate, unevaluated variant | L / E |
| Media node, 8 vCPU | 300 publishers + 300 readers; placement fill 70 % (D-146); 50k packets/s | E until L4-A |
| Events | 8 per AI camera per day; images 275 KB; 15 s clip 0.98 MB; evidence 30 d; events 180 d | E |
| Spare, overhead | N+1, or +10 % above 10 nodes; 730 h/month; +15 % overhead | E |

Formulas: ingest = forwarded x kbps x 1.08. AI cameras per 4 vCPU node = 4 x 0.6 / (fps x latency x 2 + 0.04) = 9.79 at f32 (20.44 at bf16). Media nodes = ceil(max(forwarded / 210, (tiles + AI readers) / 210, pps / 50k)) plus spare.

**Results, recomputed with f32** [E]

| | S10 | S100 | S1000 |
|---|---|---|---|
| Sites / edges / recorders | 12 / 12 / 12 | 200 / 200 / 240 | 2,500 / 2,750 / 3,250 |
| Connected / forwarded / AI cameras | 160 / 96 / 48 | 2,400 / 1,440 / 720 | 32,000 / 19,200 / 9,600 |
| Ingest Mbps (TB/month) | 53 (17) | 796 (262) | 10,617 (3,488) |
| Peak tiles; egress Mbps (TB/month) | 72; 40 (4.5) | 720; 398 (45) | 7,200; 3,981 (454) |
| Media nodes at 70 % fill incl. AI readers (provisioned) | 1 (2) | 7 (8) | 92 (102) |
| Inferences per second | 144 | 2,160 | 28,800 |
| AI CPU nodes, f32 (provisioned) | 5 (6) | 74 (82) | 981 (1,080) |
| Superseded bf16 AI nodes | 4 | 40 | 517 |
| T4 GPUs: CPU decode / NVDEC / NVDEC + batch | 2 / 2 / 2 | 14 / 9 / 5 | 176 / 112 / 57 |
| Rolling buffer 60 min, all (AI only), GB | 22 (11) | 332 (166) | 4,424 (2,212) |
| Snapshots / clips at 30 d, GB | 3 / 11 | 48 / 169 | 634 / 2,256 |
| Events per day; DB rows per day | 384; 4.6k | 5,760; 69k | 76,800; 922k |
| Status writes/s, naive vs coalesced | 28 vs 4 | 421 vs 55 | 5,623 vs 736 |
| DB client connections | 29 direct | 71 direct | 200, PgBouncer 64 + 16 direct |

**Monthly cost, USD, hyperscaler US list class** (+15 % overhead; excludes tax, staff, discounts, SMS, email, TURN) [E]

| | S10 | S100 | S1000 |
|---|---|---|---|
| Earlier table, bf16 (superseded) | 1,839 | 13,760 | 133,651 |
| f32 AI correction only | 2,139 (22.28 per forwarded camera) | 20,053 (13.93) | 218,014 (11.35) |
| f32 + 70 % media fill | 2,139 (22.28) | 20,653 (14.34) | 227,307 (11.84) |
| Same, AI on T4 + NVDEC (unevaluated FP16) | 2,123 (22.11) | 12,340 (8.57) | 114,933 (5.99) |

S100 before overhead (f32 + fill): AI 10,685; egress 3,901; media 2,085; DB 625; control 589; SSD 67; objects 8. Per AI camera: CPU f32 13.31 vs T4 with CPU decode 6.40 and T4 + NVDEC 4.02, so under f32 the estimate favours GPU even with CPU decode (D-191). There is no CPU-vs-GPU order and no GPU purchase before L4-B. Unit costs [E]: continuous recording 30 d at 512 kbps = 166 GB = 4.15 USD (S3 Mumbai) or 2.49 (R2) plus PUTs; one 6-tile viewer-hour = 1.49 GB = 0.134 USD at US egress, 0.014 at a flat-rate VPS.

**Levers.** AI compute (motion gate, NVDEC + batching, per-module fps), viewer egress (provider class, stop hidden tiles, 2 sessions per viewer), bitrate and forwarding mode (sub-stream default, on-demand forwarding P10). Earlier sensitivity percentages are superseded until model.py regenerates them.

**Binding scale rules.** No load balancer or NAT in the media path; AI worker and media node share a zone; 60 s recording segments; status writes coalesced to changed rows; record paths only for buffer or continuous cameras; PgBouncer above 100 client connections; Valkey when outbox lag p95 > 2 s or > 8 API replicas; partitions at 30M rows; per-worker lease renewal above 200 updates/s (D-100, D-101).

## 14. Validation levels L1–L4 and what runs on this PC

**Status.** Nothing has been run. Evidence goes to docs/evidence/<row>/result.json {id, status, level, commit, env, simulated[], artefacts[], inference: real, fake or none}. max_status.py caps every result: any simulated component = at most PASS-SIMULATED; PASS-LOCAL only when every component is real local software; PASS-REAL only with an operator run.json (device, firmware, network, date); no local script may write an L4 PASS (D-238, D-007). A test result never raises a capability above its level cap (D-003).

**Four levels**

| Level | What | Where, phase |
|---|---|---|
| L1 simulated | mock NVR (RTSP facade, ISAPI, Dahua, ONVIF, WS-Discovery, 401, 453, lockout), fault proxy and shaper, licensed clips, simulated CONNECT and MITM proxy, two local nodes, fs + moto, file mail sink, fake clock | this PC, P0-P8 |
| L2 real hardware | DVR with coax camera; NVRs (Hikvision family, Dahua family, generic ONVIF) with PoE; low-privilege users; at least 3 recorder families before G9 | owner lab, P9 |
| L3 remote network | cloud VM; edge behind NAT or CGNAT with no inbound rule; allow-only firewall; 5 ISP cuts; browser on a second ISP; proxy and TLS-inspection lab; netem loss; ACME renewal; PITR drill; real mail | VM + second network, P9 |
| L4 production scale | L4-A media node to stop rule, L4-B AI per host type, L4-C DB write mix and failover (P9, rented); L4-D two-region viewers, L4-E 72 h with 100 tenants, 1,000 streams, 500 AI cameras (P11b) | rented hosts |

L2 procedure per recorder: record model and firmware; discovery, then manual add; one wrong password must not lock; enumerate and compare with the front panel; main/sub codec, GOP, B-frames, audio; unplug coax or PoE 60 s, code within 30 s; raise sessions to 453; local viewer and recording unaffected; reboot, IP change, password change; 24 h run; service install, DPAPI, update, uninstall; publish a recorder_test_runs row (a newer failed run downgrades).

**Gates.** Every phase has Gn-core and Gn-full, generated from api_catalogue.yaml (x-core) and gates.yaml (D-004). M1-SIM = G0-core..G7-core + row M1-SIM: one Playwright + pytest run from signup to in-app alert, no seeded rows beyond the allowed platform seed, real WHEP decode and real inference on a simulated source. M1-REAL = G9-core and is the only brief milestone claim. Isolation, revocation, TLS, secret handling, step-up and truthful status are always core.

**This PC** (Windows 11, 7.8 GB RAM, no GPU, no Docker or CI). One heavy job at a time; the guard warns below 700 MB free and refuses below 200 MB or above 90 % commit; lock wait max 480 s, then exit 75; suites under 8 min; browser closed for G4, G6 and Profiles C/D. P0-8 runs Profile M (PG, api, Caddy, 2 MediaMTX, agent, edge, mock, next start, AI at 3 fps, one msedge WHEP tile, pytest + Playwright) for 10 min: pass = frame-age p95 <= 1.0 s and >= 300 MB available; below 200 MB for > 10 s marks a run PARTIAL. If P0-8 fails, M1-SIM runs as 3 stages on one DB and one run id (D-012).

**What runs where**

| Area | L1 on this PC | Needs outside |
|---|---|---|
| Isolation, RBAC, scope, audit | yes: every route, SSE topic, media surface | cloud stack (L3), load (L4) |
| Signup, lifecycle, billing states | yes, file mail | real mail (L3), payment provider (P10) |
| Pairing, WS, commands, Setup UI | yes | NAT and proxy (L3) |
| Edge service, installer, update | partial: unit tests, PyInstaller smoke | admin PC, signing certificate (P9) |
| Discovery, auth, channels, lockout | simulated | each recorder model (L2) |
| RTSPS ingest, tickets, kick | yes, 2-4 loopback streams | 443 with loss (L3), L4-A |
| WHEP, HLS, renewal | yes, loopback, 1-16 readers | second network, Safari, iOS |
| AI pipeline, zones | yes: real inference, 1-2 cameras, approved clips | site footage (L2), L4-B, GPU |
| Events, evidence, in-app alert | yes, fs + moto | managed S3 |
| Email, push, SMS, WhatsApp | fakes only | providers (P7-P10) |
| Continuous recording (P10) | partial: 2 cameras x 1 h | 16 cameras x 24 h, managed S3 |
| Backup, DR, observability | local restore, alert-rule lint | VM, PITR, RPO/RTO drill |
| Capacity | slopes B1-B7 only | L4-A to L4-E |

Spikes: P0-1 to P0-8 in P0; F0-F16 before G4-core (F7 with 8 channels); F17 record hot-add at the start of WP 7.5; F18/F19 (relay direct, shaped) before G4-core only if P0-6 shows both pumps fail, otherwise in P8 with F20 (CONNECT) and F21 (RTSP in WSS). G8-full may close with AWAITING-CI, AWAITING-HARDWARE or AWAITING-CLOUD rows after owner review. External needs (recorders, admin PC, VM, domain, second network, certificates, update keys, providers, counsel) are listed in the external-needs sheet.

Key files these gates depend on (planned, not yet created): D:\AI Vision\tests\acceptance\max_status.py, D:\AI Vision\backend\tests\isolation\expected_catalog.py, D:\AI Vision\docs\delivery\gates.yaml, D:\AI Vision\contracts\api_catalogue.yaml, D:\AI Vision\docs\capacity\model.json.

## 15. API plan

**Apps and auth.** Four FastAPI apps share one contract package.

| Prefix | Serves | Host | Auth |
|---|---|---|---|
| `/api/v1` | Tenant API | `app.<d>` | Browser session cookie `__Host-aiv_sid`: opaque, stored as SHA-256; idle timeout 12 h, absolute 14 d |
| `/edge/v1` | Edge gateway | `api.<d>`, no cookies or CORS | ES256 device token, 600 s, issued via private_key_jwt |
| `/internal/v1` | Media agents and AI workers | Private bind; Caddy never routes it | `Service <id>.<secret>`, plus a lease token where stated |
| `/admin/v1` | Super Admin (separate process and DB role) | `admin.<d>` | Cookie `__Host-aiv_adm`; full stage only after TOTP; idle 15 min, absolute 12 h |

JWTs are used only for devices, leases and media tickets, with type and audience kept separate (D-225).

**Request flags:** **[I]** Idempotency-Key required · **[M]** If-Match required (row_version) · **[R]** step-up re-auth within the last 10 min.

**Conventions:**
- **CSRF:** Sec-Fetch-Site/Origin plus the header `X-AIV-Request: 1`. Only two routes are exempt, each with its own protection (D-049).
- **Errors and lists:** problem+json with a stable `code`; keyset pagination on `(occurred_at DESC, id DESC)`.
- **Rate limits:** a rate-limit class per route, plus HAProxy per-IP limits for ingest (D-231).
- **Secret responses:** `x-secret-response` marks one-shot secret replies, which are never replayed from the idempotency cache (D-226).
- **Service profiles:** `x-profile` operation classes (read, write, protect) decide what a restricted service profile still allows (D-227).
- **Tenant id:** never taken from a request body. It comes from the session membership, the device token, the assignment row or the lease token.
- **Coverage:** every route is in the tenant matrix (T-SEC-05), the camera-scope matrix (T-SEC-06) and the audit map (T-SEC-17).
- **SSE:** filtered by outbox audience and scope (D-026).
- **Edge WSS:** backoff by failure cause, capped at 8 s for transport errors (D-230), with an `update_only` mode for old protocol versions.
- **Drift test:** `contracts/api_catalogue.yaml` is the single source. The test fails if an operation exists before its phase, or if a core flag disagrees with `gates.yaml`.

**Operation catalogue by area.** ● marks a core operation. The full catalogue holds bodies, error codes, rate-limit classes, audit actions and test ids.

- **admin-ai** (12 ops, 6 core): `GET,POST /admin/v1/ai-evaluations` P6●; `GET /admin/v1/ai-model-versions` P6●; `POST /admin/v1/ai-model-versions/{model_version_id}/{approve|block}` P6●; `POST /admin/v1/ai-module-versions/{module_version_id}/release` P6●; `GET /admin/v1/ai-modules` P6●; `PATCH /admin/v1/ai-modules/{module_key}` P6●; `GET /admin/v1/ai-rollouts` P6; `POST /admin/v1/ai-rollouts` P10; `POST /admin/v1/ai-rollouts/{rollout_id}/advance` P10; `POST /admin/v1/ai-rollouts/{rollout_id}/rollback` P6; `GET /admin/v1/ai-workers` P6; `PATCH /admin/v1/ai-workers/{worker_id}` P6
- **admin-auth** (10 ops, 7 core): `POST /admin/v1/auth/activate` P2●; `POST /admin/v1/auth/login` P2●; `POST /admin/v1/auth/password/change` P2; `GET /admin/v1/auth/session` P2●; `GET /admin/v1/auth/sessions` P2; `DELETE /admin/v1/auth/sessions/{session_id}` P2; `POST /admin/v1/auth/totp` P2●; `POST /admin/v1/auth/totp/recovery-codes` P2●; `POST /admin/v1/auth/totp/{enroll|confirm}` P2●; `POST /admin/v1/auth/{reauth|logout}` P2●
- **admin-billing** (17 ops, 0 core): `POST /admin/v1/dunning/breaker/release` P7; `GET /admin/v1/dunning/worklist` P7; `GET,POST /admin/v1/invoices` P7; `GET /admin/v1/invoices/{invoice_id}` P7; `POST /admin/v1/invoices/{invoice_id}/payments` P7; `POST /admin/v1/invoices/{invoice_id}/{issue|void|credit-note}` P7; `GET,POST /admin/v1/plans` P2; `PATCH /admin/v1/plans/{plan_key}` P2; `GET,POST /admin/v1/plans/{plan_key}/versions` P2; `PATCH /admin/v1/plans/{plan_key}/versions/{version_id}` P2; `POST /admin/v1/plans/{plan_key}/versions/{version_id}/{publish|retire}` P2; `GET /admin/v1/subscription-changes` P5; `POST /admin/v1/subscription-changes/{change_id}/decide` P5; `GET,POST /admin/v1/tenants/{tenant_id}/entitlement-overrides` P2; `DELETE /admin/v1/tenants/{tenant_id}/entitlement-overrides/{feature_key}` P2; `GET,PATCH /admin/v1/tenants/{tenant_id}/subscription` P2; `POST,DELETE /admin/v1/tenants/{tenant_id}/subscription/service-stop` P7
- **admin-compat** (3 ops, 0 core): `GET,POST /admin/v1/compatibility` P5; `GET,PATCH /admin/v1/compatibility/{compat_id}` P5; `GET,POST /admin/v1/compatibility/{compat_id}/test-runs` P5
- **admin-fleet** (6 ops, 0 core): `GET /admin/v1/capacity` P8; `GET /admin/v1/edge-health` P3; `GET,POST /admin/v1/edge-releases` P8; `POST /admin/v1/edge-releases/{release_id}/{publish|pause|withdraw}` P8; `GET /admin/v1/media-nodes` P4; `PATCH /admin/v1/media-nodes/{node_id}` P8
- **admin-support** (15 ops, 0 core): `GET /admin/v1/data-requests` P8; `GET,POST /admin/v1/recoveries` P8; `POST /admin/v1/recoveries/{recovery_id}/{verify|approve|reject|issue}` P8; `GET,POST /admin/v1/support-grants` P8; `GET /admin/v1/support-grants/{grant_id}` P8; `GET /admin/v1/support-grants/{grant_id}/evidence` P8; `POST /admin/v1/support-grants/{grant_id}/evidence/{evidence_kind}/{evidence_id}/open` P8; `POST /admin/v1/support-grants/{grant_id}/streams` P8; `DELETE /admin/v1/support-grants/{grant_id}/streams/{viewer_session_id}` P8; `POST /admin/v1/support-grants/{grant_id}/streams/{viewer_session_id}/renew` P8; `POST /admin/v1/support-grants/{grant_id}/withdraw` P8; `GET /admin/v1/support-tickets` P7; `GET,PATCH /admin/v1/support-tickets/{ticket_id}` P7; `POST /admin/v1/support-tickets/{ticket_id}/messages` P7; `POST /admin/v1/support-tickets/{ticket_id}/refs/{ref_id}/open` P8
- **admin-system** (27 ops, 3 core): `GET,POST /admin/v1/admins` P2●; `PATCH,DELETE /admin/v1/admins/{admin_id}` P2●; `POST /admin/v1/admins/{admin_id}/reset-approve` P2●; `GET /admin/v1/audit-logs` P2; `GET /admin/v1/audit-logs/verify` P2; `GET /admin/v1/backups` P8; `GET /admin/v1/compliance/jurisdictions` P8; `GET /admin/v1/diagnostics/correlation/{request_id}` P8; `GET /admin/v1/keys` P8; `GET,POST /admin/v1/legal-documents` P8; `POST /admin/v1/legal-documents/{document_id}/publish` P8; `GET /admin/v1/notification-providers` P7; `GET,PATCH /admin/v1/notification-providers/{provider_key}` P7; `POST /admin/v1/notification-providers/{provider_key}/probe` P7; `GET,PUT /admin/v1/retention-caps` P7; `GET /admin/v1/service-accounts` P4; `POST /admin/v1/service-accounts` P8; `PATCH /admin/v1/service-accounts/{service_account_id}` P4; `POST /admin/v1/service-accounts/{service_account_id}/rotate` P8; `GET /admin/v1/settings` P2; `PUT /admin/v1/settings/{setting_key}` P2; `GET /admin/v1/system/errors` P8; `GET /admin/v1/system/health` P8; `GET /admin/v1/system/jobs` P8; `POST /admin/v1/system/jobs/{job_id}/{retry|discard}` P8; `POST /admin/v1/uploads` P5; `PUT /admin/v1/uploads/{token}` P5
- **admin-tenants** (7 ops, 4 core): `GET /admin/v1/overview` P5; `GET /admin/v1/tenants` P2●; `GET /admin/v1/tenants/{tenant_id}` P2●; `POST /admin/v1/tenants/{tenant_id}/closure` P8; `POST /admin/v1/tenants/{tenant_id}/reactivate` P2●; `PUT /admin/v1/tenants/{tenant_id}/residency` P2; `POST /admin/v1/tenants/{tenant_id}/suspend` P2●
- **admin-usage** (3 ops, 0 core): `GET,POST /admin/v1/cost-rates` P8; `GET /admin/v1/costs` P8; `GET /admin/v1/usage` P5
- **ai** (16 ops, 8 core): `PATCH /api/v1/ai-rules/{rule_id}` P6; `POST /api/v1/ai/configurations/{ai_config_id}/{activate|pause}` P6●; `GET,PUT /api/v1/ai/module-defaults/{module_key}` P6; `GET /api/v1/ai/modules` P6●; `GET /api/v1/ai/modules/{module_key}` P6●; `POST /api/v1/ai/modules/{module_key}/{activate|deactivate}` P6●; `GET /api/v1/ai/quality` P7; `GET /api/v1/ai/status` P6●; `GET /api/v1/cameras/{camera_id}/ai` P6●; `GET /api/v1/cameras/{camera_id}/ai-effective/{module_key}` P6; `DELETE /api/v1/cameras/{camera_id}/ai-effective/{module_key}/overrides/{param_key}` P6; `PUT /api/v1/cameras/{camera_id}/ai-layout` P6●; `POST /api/v1/cameras/{camera_id}/ai/geometry-confirm` P6; `GET /api/v1/cameras/{camera_id}/ai/revisions` P6; `GET /api/v1/cameras/{camera_id}/ai/revisions/{version}` P6●; `POST /api/v1/cameras/{camera_id}/ai/revisions/{version}/restore` P6
- **audit** (3 ops, 0 core): `GET /api/v1/access-logs` P8; `GET /api/v1/audit-logs` P2; `GET /api/v1/audit-logs/verify` P2
- **auth** (20 ops, 8 core): `POST /api/v1/auth/account-recovery` P8; `POST /api/v1/auth/account-recovery/cancel` P8; `POST /api/v1/auth/invitations/{lookup|accept}` P2; `POST /api/v1/auth/login` P2●; `POST /api/v1/auth/logout` P2●; `POST /api/v1/auth/mfa/recovery-codes` P8; `DELETE /api/v1/auth/mfa/totp` P8; `POST /api/v1/auth/mfa/totp/{enroll|confirm}` P8; `POST /api/v1/auth/mfa/verify` P8; `POST /api/v1/auth/password/change` P2; `POST /api/v1/auth/password/{forgot|reset}` P2; `POST /api/v1/auth/reauth` P2●; `POST /api/v1/auth/register` P2●; `POST /api/v1/auth/register/complete` P2●; `POST /api/v1/auth/register/resend` P2; `GET /api/v1/auth/session` P2●; `GET /api/v1/auth/sessions` P2; `POST /api/v1/auth/sessions/revoke-others` P2; `DELETE /api/v1/auth/sessions/{session_id}` P2●; `POST /api/v1/auth/switch-tenant` P2●
- **billing** (12 ops, 0 core): `GET,PUT /api/v1/billing-account` P5; `POST /api/v1/billing-account/verify` P7; `GET /api/v1/entitlements` P2; `GET /api/v1/invoices` P7; `GET /api/v1/invoices/{invoice_id}` P7; `POST /api/v1/invoices/{invoice_id}/checkout` P10; `GET /api/v1/payments` P7; `GET /api/v1/plans` P2; `GET /api/v1/subscription` P2; `GET,POST /api/v1/subscription/changes` P5; `POST /api/v1/subscription/changes/preview` P5; `GET,DELETE /api/v1/subscription/changes/{change_id}` P5
- **cameras** (12 ops, 6 core): `GET /api/v1/cameras` P4●; `POST /api/v1/cameras/bulk` P5; `GET /api/v1/cameras/facets` P5; `DELETE /api/v1/cameras/{camera_id}` P5●; `GET /api/v1/cameras/{camera_id}` P4●; `PATCH /api/v1/cameras/{camera_id}` P4●; `GET /api/v1/cameras/{camera_id}/commands/{command_id}` P4●; `POST /api/v1/cameras/{camera_id}/forwarding-override` P5; `PUT /api/v1/cameras/{camera_id}/schedules` P5; `GET /api/v1/cameras/{camera_id}/status-history` P5; `GET /api/v1/cameras/{camera_id}/stream-quality` P5; `POST /api/v1/cameras/{camera_id}/{stream-test|reconnect}` P4●
- **company** (8 ops, 2 core): `GET /api/v1/companies` P2; `POST /api/v1/companies` P10; `GET,PATCH /api/v1/company` P2; `GET,POST,DELETE /api/v1/company/closure` P8; `GET /api/v1/compliance/summary` P8; `GET,POST /api/v1/consents` P6●; `POST /api/v1/consents/{consent_id}/withdraw` P6●; `GET,PUT /api/v1/security/policy` P8
- **edge-api** (17 ops, 9 core): `POST /edge/v1/bandwidth-sink` P8; `GET /edge/v1/desired` P3●; `POST /edge/v1/device/deregister` P8; `GET /edge/v1/jwks` P8; `POST /edge/v1/keys/rotate` P8; `PUT /edge/v1/log-bundles/{command_id}` P3; `GET /edge/v1/net/probe` P3; `POST /edge/v1/oauth/token` P3●; `POST /edge/v1/pairing/poll` P3●; `POST /edge/v1/pairing/prove` P3●; `POST /edge/v1/pairing/start` P3●; `POST /edge/v1/recorders` P3●; `POST /edge/v1/recorders/{recorder_id}/address` P5; `POST /edge/v1/recorders/{recorder_id}/channels` P3●; `POST /edge/v1/recorders/{recorder_id}/register` P3●; `GET /edge/v1/updates/manifest` P8; `GET /edge/v1/ws` P3●
- **edges** (16 ops, 10 core): `GET /api/v1/edge-installer` P8; `GET /api/v1/edge-pairings` P3●; `GET /api/v1/edge-pairings/{pairing_id}` P3●; `POST /api/v1/edge-pairings/{pairing_id}/confirm` P3●; `POST /api/v1/edge-pairings/{pairing_id}/{reject|cancel}` P3●; `GET /api/v1/edges` P3●; `GET,PATCH /api/v1/edges/{edge_id}` P3●; `GET,POST /api/v1/edges/{edge_id}/commands` P3●; `GET /api/v1/edges/{edge_id}/commands/{command_id}` P3●; `GET /api/v1/edges/{edge_id}/diagnostics` P3; `GET /api/v1/edges/{edge_id}/diagnostics/{diagnostic_id}` P3; `GET /api/v1/edges/{edge_id}/logs` P3; `POST /api/v1/edges/{edge_id}/logs/{bundle_id}/access` P3; `POST /api/v1/edges/{edge_id}/revoke` P3●; `GET /api/v1/edges/{edge_id}/sealing-key` P5; `POST /api/v1/sites/{site_id}/edge-pairing-codes` P3●
- **events** (9 ops, 2 core): `GET /api/v1/events` P7●; `POST /api/v1/events/bulk-acknowledge` P7; `GET /api/v1/events/summary` P7; `GET /api/v1/events/{event_id}` P6●; `GET /api/v1/events/{event_id}/escalations` P7; `POST /api/v1/events/{event_id}/false-positive` P7; `GET /api/v1/events/{event_id}/history` P7; `POST /api/v1/events/{event_id}/{acknowledge|resolve}` P7; `POST /api/v1/events/{event_id}/{reopen|severity|comments}` P7
- **evidence** (9 ops, 4 core): `POST /api/v1/cameras/{camera_id}/snapshots` P6●; `GET /api/v1/evidence` P7; `POST /api/v1/evidence/access-batch` P7; `GET /api/v1/evidence/content/{token}` P6●; `DELETE /api/v1/evidence/{evidence_kind}/{evidence_id}` P7; `GET /api/v1/evidence/{evidence_kind}/{evidence_id}` P6●; `POST /api/v1/evidence/{evidence_kind}/{evidence_id}/access` P6●; `POST /api/v1/evidence/{evidence_kind}/{evidence_id}/verify` P8; `GET,PUT /api/v1/retention-policies` P7
- **exports** (3 ops, 0 core): `GET,POST /api/v1/exports` P7; `GET,DELETE /api/v1/exports/{export_id}` P7; `POST /api/v1/exports/{export_id}/access` P7
- **groups** (3 ops, 0 core): `GET,POST /api/v1/camera-groups` P5; `PATCH,DELETE /api/v1/camera-groups/{group_id}` P5; `PUT /api/v1/camera-groups/{group_id}/members` P5
- **internal-ai** (12 ops, 11 core): `POST /internal/v1/ai/events` P6●; `PATCH /internal/v1/ai/events/{event_id}` P6●; `POST /internal/v1/ai/frames/claim` P6●; `POST /internal/v1/ai/frames/{snapshot_id}/{complete|fail}` P6●; `POST /internal/v1/ai/leases/claim` P6●; `POST /internal/v1/ai/leases/release` P6●; `POST /internal/v1/ai/leases/renew` P6●; `GET /internal/v1/ai/models/manifest` P6●; `GET /internal/v1/ai/models/{model_version_id}/artifact` P6●; `POST /internal/v1/ai/runtime` P6●; `POST /internal/v1/ai/shadow-reports` P10; `POST /internal/v1/ai/workers/register` P6●
- **internal-evidence** (1 ops, 1 core): `POST /internal/v1/evidence/slots` P6●
- **internal-media** (8 ops, 4 core): `PUT /internal/v1/evidence/uploads/{token}` P6●; `POST /internal/v1/media/clips/claim` P7; `POST /internal/v1/media/clips/{clip_id}/{complete|fail}` P7; `POST /internal/v1/media/nodes/register` P4●; `POST /internal/v1/media/nodes/{node_id}/status` P4●; `GET /internal/v1/media/nodes/{node_id}/sync` P4●; `POST /internal/v1/media/recordings/complete` P10; `POST /internal/v1/media/recordings/upload-slots` P10
- **internal-ops** (1 ops, 0 core): `POST /internal/v1/ops/backup-runs` P8
- **live** (4 ops, 3 core): `POST /api/v1/cameras/{camera_id}/viewer-sessions` P4●; `DELETE /api/v1/viewer-sessions/{viewer_session_id}` P4●; `POST /api/v1/viewer-sessions/{viewer_session_id}/renew` P4●; `POST /api/v1/viewer-sessions/{viewer_session_id}/stats` P4
- **me** (4 ops, 0 core): `PATCH /api/v1/me` P2; `POST /api/v1/me/email-change` P8; `POST /api/v1/me/email-change/{confirm|revert}` P8; `DELETE /api/v1/me/memberships/{membership_id}` P2
- **notifications** (19 ops, 2 core): `GET,POST /api/v1/me/contact-points` P10; `DELETE /api/v1/me/contact-points/{contact_point_id}` P10; `POST /api/v1/me/contact-points/{contact_point_id}/verify` P10; `GET,PUT,DELETE /api/v1/me/notification-preferences` P7; `GET /api/v1/notification-channels` P7; `POST /api/v1/notification-channels/{channel}/test` P7; `GET /api/v1/notification-deliveries` P7; `POST /api/v1/notification-deliveries/{delivery_id}/retry` P7; `GET,POST /api/v1/notification-rules` P7; `POST /api/v1/notification-rules/preview` P7; `GET,PUT,DELETE /api/v1/notification-rules/{rule_id}` P7; `GET,PUT /api/v1/notification-settings` P7; `GET /api/v1/notifications` P7●; `POST /api/v1/notifications/read` P7●; `GET /api/v1/notifications/{notification_id}` P7; `GET /api/v1/push/config` P9; `POST /api/v1/push/receipts` P9; `GET,POST /api/v1/push/subscriptions` P9; `DELETE /api/v1/push/subscriptions/{subscription_id}` P9
- **onboarding** (3 ops, 2 core): `PATCH /api/v1/onboarding` P3●; `GET /api/v1/onboarding/state` P2●; `GET /api/v1/overview` P5
- **public** (4 ops, 3 core): `POST /api/v1/client-reports` P8; `GET /api/v1/legal/documents` P2●; `GET /api/v1/public/config` P2●; `GET /api/v1/regions` P2●
- **realtime** (1 ops, 1 core): `GET /api/v1/realtime/stream` P2●
- **recorders** (13 ops, 5 core): `GET /api/v1/compatibility` P5; `GET /api/v1/recorders` P3●; `POST /api/v1/recorders` P5; `GET /api/v1/recorders/{recorder_id}` P3●; `PATCH,DELETE /api/v1/recorders/{recorder_id}` P5; `POST /api/v1/recorders/{recorder_id}/address/confirm` P5; `GET /api/v1/recorders/{recorder_id}/channels` P3●; `POST /api/v1/recorders/{recorder_id}/channels/register` P3●; `POST /api/v1/recorders/{recorder_id}/compat-report` P5; `PUT /api/v1/recorders/{recorder_id}/credentials` P5; `POST /api/v1/recorders/{recorder_id}/reassign` P5; `POST /api/v1/recorders/{recorder_id}/relocate` P5; `POST /api/v1/recorders/{recorder_id}/{test|enumerate|retry-auth}` P3●
- **recording** (12 ops, 0 core): `POST /api/v1/cameras/{camera_id}/playback-sessions` P10; `GET,PUT /api/v1/cameras/{camera_id}/recording` P10; `DELETE /api/v1/cameras/{camera_id}/recordings` P10; `POST /api/v1/cameras/{camera_id}/recordings/clips` P10; `GET /api/v1/cameras/{camera_id}/recordings/days` P10; `GET /api/v1/cameras/{camera_id}/recordings/timeline` P10; `DELETE /api/v1/playback-sessions/{playback_id}` P10; `GET /api/v1/playback-sessions/{playback_id}/index.m3u8` P10; `GET /api/v1/playback-sessions/{playback_id}/seg/{segment_id}.mp4` P10; `POST /api/v1/recording/estimate` P10; `GET /api/v1/recording/status` P10; `GET /api/v1/recordings/search` P10
- **reports** (1 ops, 0 core): `GET /api/v1/reports/{report_key}` P7
- **schedules** (2 ops, 0 core): `GET,POST /api/v1/schedules` P5; `GET,PUT,DELETE /api/v1/schedules/{schedule_id}` P5
- **sites** (3 ops, 2 core): `GET,POST /api/v1/sites` P2●; `GET,PATCH,DELETE /api/v1/sites/{site_id}` P2●; `GET,PUT /api/v1/sites/{site_id}/privacy-profile` P8
- **support** (9 ops, 0 core): `GET,POST /api/v1/support-grants` P8; `GET /api/v1/support-grants/{grant_id}` P8; `GET /api/v1/support-grants/{grant_id}/access-log` P8; `POST /api/v1/support-grants/{grant_id}/approve` P8; `POST /api/v1/support-grants/{grant_id}/{deny|revoke}` P8; `GET,POST /api/v1/support-tickets` P7; `GET /api/v1/support-tickets/{ticket_id}` P7; `POST /api/v1/support-tickets/{ticket_id}/messages` P7; `POST /api/v1/support-tickets/{ticket_id}/status` P7
- **system** (1 ops, 1 core): `GET /{healthz|readyz|metrics}` P1●
- **usage** (3 ops, 0 core): `GET,PUT /api/v1/usage/alert-settings` P5; `GET /api/v1/usage/metrics` P5; `GET /api/v1/usage/summary` P5
- **users** (10 ops, 2 core): `GET,POST /api/v1/invitations` P2; `DELETE /api/v1/invitations/{invitation_id}` P2; `POST /api/v1/invitations/{invitation_id}/resend` P2; `GET /api/v1/roles` P2; `POST /api/v1/roles` P8; `PATCH,DELETE /api/v1/roles/{role_id}` P8; `GET /api/v1/users` P2; `GET,PATCH,DELETE /api/v1/users/{membership_id}` P2●; `GET /api/v1/users/{membership_id}/effective-access` P5; `GET,PUT /api/v1/users/{membership_id}/scope` P2●
- **webhooks** (2 ops, 0 core): `POST /api/v1/webhooks/billing/{provider}` P10; `GET,POST /hooks/v1/notify/{provider_key}` P10

## 16. Development phases

### 16.1 Critical path to M1-SIM

**M1-SIM = G0-core…G7-core, plus matrix row M1-SIM.** The brief milestone is claimed only by **M1-REAL** (G9-core). G8-core is a safety regression before close-out.

**Work package order:**

1. 0.0 repo, aiv CLI and heavy lock.
2. 0.1 owner approval and bootstrap.
3. 0.3 spikes, one at a time: P0-1 (with definer-without-policy and NULL-CHECK proofs), P0-2, P0-3, P0-6 (with an rtt250 case), P0-4 (synthetic frames), and P0-8 M1 footprint on Profile M. 0.4 (P0-5) runs alongside.
4. 1.0 contract freeze.
5. 1.1 migrations 0001–0004 and backend core; 1.2 app shells and 1.3 tooling in parallel.
6. 2.1–2.3, including step-up re-auth; migrations 0005–0006.
7. 2.4 isolation harness = **G2-core**.
8. 3.1 gateway with migrations 0007–0008; 3.2 edge core and 3.3 simulators in parallel.
9. 3.4 adapters; 3.5 Setup UI and pairing UI.
10. 3.6 = **G3-core**.
11. 4.0 F0–F16 (F18/F19 only if P0-6 shows both pumps fail).
12. 4.1 agent, 4.2 streams with migration 0009, 4.3 player.
13. 4.4 edge pump.
14. 4.5 = **G4-core**. Hard gate: no P6 or P7 package starts before it.
15. 5.1–5.3 (P5-core) in parallel with 6.0 AI contracts, then 6.1 (migration 0010) and 6.2.
16. 6.3 (migrations 0011–0012), 6.4 rules and leases, 6.5 zone editor.
17. **6.5b module release evidence:** clips, labels committed before inference, evaluation rows, `aiv ai release`.
18. 6.6 = **G6-core**; G5-core closes alongside.
19. 7.1 (migration 0013) and 7.2.
20. 7.3 T-SCL-21 = **M1-SIM**.

**M1-SIM chain of evidence:** signup → verify → site → pair edge → discover or manually add recorder → sign in → enumerate → select channel → enable forwarding → live WHEP decode → draw zone → real inference on RTSP frames → event → snapshot → in-app alert.
- It runs as one Playwright + pytest run, with no seeded rows.
- The only allowed platform seed is: a published plan, published draft legal texts, imported evaluation rows and the module release.
- If the P0-8 footprint check fails, M1-SIM runs in 3 stages on one persisted DB with one run id (D-012).

**Longest-lead items:** owner download approval (0.1), P0-3/P0-6 media findings, F7 and P0-8, the G4-core fault matrix, and the detector benchmark plus WP 6.5b evaluation labels.

**Not needed for M1-SIM:** HLS, grid, clips, email, exports, sealed credentials, a second vendor adapter, invitations, MFA, support grants, recording, and billing beyond entitlements.

**Rules on the path:**
- Ready core packages are always assigned first.
- If G4-core is still red after two fix rounds, all P6 and P7 work stops.
- Any red isolation test blocks every commit.
- The browser is closed for G4, G6 and Profiles B, C and D.
- Every heavy run takes the lock.

### 16.2 Order after M1-SIM (gates close in number order)

1. **G1-full and G2-full** (no new migration): keyring, lint, i18n/RTL and a11y kit, CI files; invitations, password reset, suspend/reactivate UI, admin screens, settings registry, legal acceptance, banners, ScopePicker UI.
2. **G4-full**, the first value added after M1-SIM: LL-HLS ladder, 1/4/9/16 grid, stats, placement and no_capacity, residency check, suspend end to end, B1–B3.
3. **G3-full**: Dahua adapter, diagnosis codes, watchdog, build_profile, DVR input_kind, log bundles.
4. **G5-full**: migration 0014 first (usage, changes, registry evidence). Then groups, schedules, bulk actions, search, sealed credentials, relocation, reassign, local policy, compatibility, quotas, plan change and admin fleet pages. Edge replacement is in P8 (D-229).
5. **G6-full**: entry/exit and line tool, revision restore, four-level settings, AI schedules, meters, licence and jurisdiction gates, profiles. Line crossing stays planned unless its L1 gate passes.
6. **G7-full**, in this order:
   1. F17 record hot-add spike (opens WP 7.5).
   2. Ack/resolve and history.
   3. Clips and rec_mode.
   4. Migration 0015: exports, retention, reports.
   5. Migration 0016: email, preferences, rules, escalation, deliveries.
   6. Migration 0017: invoices and dunning.
   7. Migration 0018: tickets.

   Web push is P9 and PROVIDER-DEPENDENT.
7. **G8-core** as a full regression, then **G8-full**:
   - migration 0019: support grants;
   - migration 0020: roles and MFA;
   - migration 0021: purge as app_eraser with replay_ledger and restore fence; recovery, errors, costs;
   - migration 0022: edge update, key rotation, edge replacement, trust_bundle;
   - proxy support and MediaRelay CONNECT; backups; observability; deployment and CI files;
   - an acceptance run of all 20 PoC items.
8. **Stop for owner review.**
   - P9 starts when the hardware, admin PC, VM, DNS, second network and certificate exist.
   - P10 starts when provider and legal decisions exist.
   - P11a comes after G9-core and before any live revenue.
   - P11b comes last.

**Cut order if time runs out:**
1. Grafana dashboards, and load testing beyond 10 tenants.
2. Linux systemd proof.
3. Reports beyond events and uptime CSV.
4. Light-theme polish.
5. Custom roles.
6. Admin usage screens (the API stays).

A cut feature is removed from navigation, recorded by ADR and marked DESCOPED in PROJECT_STATUS.

**Never cut:** RLS and isolation tests, pairing and revocation, TLS ingest, secret handling, offline truth, audit, the live path, step-up, the real AI event and snapshot, and status honesty.

### 16.3 Phases

`PHASES.md` holds all 15 fields for every phase: objective, core and completion features, backend, frontend, database, edge, media, AI, security, dependencies, tests, core and full acceptance, limitations, deliverables and complexity. The table below gives the objective and the gate acceptance criteria, shortened.

| Phase | Objective | Core gate (Gn-core) | Full gate (Gn-full) | Complexity |
|---|---|---|---|---|
| **P0** Audit, plan, spikes | Remove technical unknowns before product code: pinned toolchain on D:, spikes with recorded numbers or fallback ADRs, document set v0, decision log and work-package ledger. Nothing is implemented at the end of P0. Gap-ref legend… | P0-1..P0-6 and P0-8 each pass or have a fallback ADR (P0-8 pass = frame-age p95 <= 1.0 s and >= 300 MB available over 10 min; fail = M1-SIM runs as 3 stages on one DB and one run id); aiv doctor -Strict exit 0; every pinned hash verified; 8 core documents, gates.yaml, GAP_MATRIX, REVIEW_LOG and… | P0-7 recorded as a fact; T-SCL-55 (full set) and T-SCL-56 green; 30 documents present with Status header 'designed, not implemented'; external needs list names item, phase and what it unblocks; extra-download request… | M. Risk is in P0-3 and P0-6 (media behaviour) and RAM… |
| **P1** Foundation | One safe skeleton that every later phase extends: frozen shared contracts, isolated database base, four ASGI apps, jobs/outbox, audit chain, two Next shells, HTTPS-only dev profile, and tooling that makes status claims honest. | Upgrade from empty, alembic check and catalog meta-test green; zero rows without tenant context; ISO-16: every definer affects > 0 rows for the right tenant and 0 for the other; internal API unreachable through Caddy; both apps build; T-FE-01 and T-FE-44 green; aiv up A serves both shells on… | Migration lint, keyring reload <= 30 s, header snapshot, audit map skeleton, pseudo/RTL and axe kit, CI and Compose files schema-valid (AWAITING-CI), doc test rejects an IMPLEMENTED line without a passing test id. | L. Highest care: RLS/definer pattern, middleware and SSE on… |
| **P2** Tenant, company, site, user, lifecycle | Isolated customer companies that can register themselves, plus the permission and service-state model every later phase enforces: tenant, default company, sites, users, AccessScope, entitlements, service_profile and a separate… | Every existing route, path id, body ref and SSE topic denied cross-tenant and out-of-scope (404/absent); scope all and sites enforced, cameras denies; signup to first site works in the browser; a password set before verification never authenticates; every x-reauth operation returns 403… | Invite, reset, suspend and reactivate UI, trial end, region block and settings registry proven; admin screens; T-FE-27 app separation; both suspend modes applied to API and session (media effect proven in P4 by… | XL. Widest rule surface (scope x role x profile); mistakes… |
| **P3** Edge Connector MVP | A trusted device on the customer LAN that pairs with the right tenant and site, finds a recorder, signs in safely, enumerates channels and tests a stream, using outbound connections only and never writing to the recorder. | pair, discover or manual, authenticate, enumerate, stream test = streaming against the mock NVR; at most one credentialed failure per recorder; wrong tenant/site and replayed codes refused; revoke closes WS and stops; silent loss shown offline <= 65 s; no non-loopback listener; PyInstaller… | dahua passes adapter_contract_suite; diagnosis returns one primary code with owner (you, IT, us); watchdog restarts core on console host; logs rotate and redact; misconfigured placement refused; protocol transcripts… | XL. Protocol, lockout safety and secret handling; three… |
| **P4** Live video (top technical priority) | Live cloud viewing from a recorder stream: outbound RTSPS ingest, node-local ticket checks, browser WHEP playback, recovery without manual action, and truthful status. Gate G4-core blocks P6 and P7. | 2 mock channels decode via WHEP in msedge (framesDecoded rising); kill-link recovery <= 30 s after restore (target 20 s, p99 over 50 cuts); revoke kicks publisher and viewers <= 5 s with media_ack confirmed; wrong-tenant, wrong-node, wrong-region and out-of-scope tickets denied; silent loss shown… | LL-HLS proven with ICE blocked; grid caps and off-screen stop; stats post bounded at 4/min; no_capacity state with 5 budgets; suspend stops and reactivate resumes <= 30 s; B1-B3 slopes stored (B3 through-MediaMTX… | XL and the main schedule risk. Two failed fix rounds on… |
| **P5** Recorder and camera management | Operate cameras: choose channels, enable forwarding, see honest status and provenance, then complete fleet operations, camera-level access, sealed credentials, compatibility registry, usage metering and plan changes. | Owner enables a channel and sees it live; every brief B section 10 field is present as value with source and as_of, or Unknown; remove and disable kick viewers and release work, remove clears scope rows and re-enumeration yields a new id with no access; cameras-scope matrix green on every route… | Search gate 10k-camera tenant p95 <= 150 ms; bulk partial failure; forwarding schedule stops with edge control down; a site manager editing a tenant-wide schedule or rule gets 403; sealed credential rotation rolls back… | XL. Camera scope and metering are cross-cutting; many small… |
| **P6** AI engine, zones and event ingest | Real detections from the cloud media pipeline: real inference on RTSP frames, zone intrusion and presence, event with provenance and snapshot, zone editor, honest module registry. No fake module can be enabled. | RTSP, edge, cloud, worker: labelled clip gives the labelled intrusion events with model sha equal to manifest, counters rising, snapshot hash match; person_detection 1.0.0 and restricted_zone_intrusion 1.0.0 released from WP 6.5b evaluation rows (INDICATIVE when N < 20); empty scene 0 and… | Line crossing released only with >= 8 GT crossings else stays planned; entry/exit vectors pass; takeover <= 35 s in the same az (cross-az claim after 30 s unclaimed), adopt window 85 s, orphan close 90 s; 20 s and 5 min… | XL. Real inference, fencing and geometry parity (TS and… |
| **P7** Events, evidence, notifications, reports | Act on detections. First package closes the M1-SIM chain (event list + in-app alert). Completion adds clips, lifecycle, exports, notification channels, retention, reports, invoices and customer support. | T-SCL-21 (M1-SIM): signup to in-app alert in one run with no seeded tenant rows (allowed platform seed only); alert visible <= 5 s after event commit (L1); list filters and scope modes green (no existence oracle); notification and SSE isolation by camera and audience; snapshot preview audited. | Clip duration within 1 s or flagged partial, claim_deadline per row; dedupe, cooldown, ack-stops-escalation; delivery accepted vs delivered wording; SMS/WhatsApp never show delivered; export rescoped, re-hashed and… | XL by volume; core slice is S/M, completion is long. |
| **P8** Security, reliability, observability and edge lifecycle | Harden and measure what exists: support grants, MFA, custom roles, export/closure, edge update and proxy, backups, fault matrix, load at PC scale, deployment files; final acceptance of the 20 PoC items with capped statuses. | T-SEC-05, 06, 15, 16, 26, 27 and T-SEC-48 green on one commit; every open door is closed or labelled; isolation red blocks; AC1-AC20 emit only capped statuses (simulated[] caps PASS-SIMULATED); no hardcoded secret; D-003 statuses verified by max_status.py. | Support grant full cycle and 5 s kick, 403 grant_inactive without an active grant; export and purge leave no residue ({pre, deleted, post} per table, zero versions and markers in primary and replica) and restore replays… | XL. Largest completion phase; split into six independent… |
| **P9** Real hardware and remote network | Replace simulation with dated evidence: real recorders (L2), real network between site and cloud (L3), single-node L4-A/B/C measurements. Nothing here can be proven on the development PC. | M1-REAL passes in one dated run (L2+L3); one real recorder passes T-SCL-01, 02, 05..08 with a dated run.json; remote browser on a second network plays live (T-SCL-11) with outbound-only edge; ISP cut recovers without manual action; service starts on boot; statuses written as PASS-REAL only with… | >= 3 recorder families dated; 72 h soak; session-limit and restart per model; L4-A/B/C results stored and caps replace estimates; T-SEC-34 single-VM deploy; certificates, PITR and proxy labs recorded; registry rows… | L in code, long in lead time; depends on owner-supplied… |
| **P10** Commercial features | Sellable extras on designed integration points, each off by default: continuous cloud recording, payment provider, SMS/WhatsApp, API email, further AI modules, GPU decode path and on-demand forwarding. | Recording on for one camera by explicit, consented, paid choice (paid only after G11a-core); quota never exceeded by more than 1 segment; 80/95/110 % behaviour and delete_oldest never below 24 h; timeline and playback authorised per segment; billing failure never stops local CCTV; segment index… | Payment sandbox pass with duplicate/unordered webhooks; SMS/WhatsApp in sandbox with callback replay and bad-signature refused; each extra AI module has own gate; NVDEC measured on rented GPU; on-demand forwarding saves… | XL, mostly in recording and provider work; each adapter… |
| **P11a** Staging and one-region production baseline | Before any live revenue: staging and one-region production with separate accounts, deploy with approvals and image rollback, managed secrets, PITR, alerting and an independent pen test. Depends on G9-core. | Staging deploy and rollback rehearsal; PITR restore within the proposed RPO/RTO; secrets from managed store; audit anchor verified off-DB; deploy rolls forward expand/contract; no cross-tenant finding in pen test. Live payment keys, real SMS/WhatsApp sends and paid recording are enabled only after… | HA failover inside the proposed RTO; credential rotation drills recorded; RPO/RTO measured and documented. | L-XL. Cloud operations and 24/7 readiness; needs people… |
| **P11b** Fleet scale, partitions and cells | Prove scale on the production baseline and prepare cells for more regions without claiming multi-region readiness. | Node loss rehomed p95 <= 120 s from node kill and <= 30 s from the down decision; drain moves all streams with gap <= 15 s; PgBouncer, Valkey and partitions only when their triggers fire, each with its own test. | S100 profile (100 tenants, 1,000 streams, 500 AI cameras) runs 72 h at 30 % headroom; second region stays labelled not-ready unless its own run passes; S1000 not claimed. | XL. Real infrastructure budget; needs people beyond agents. |

### 16.4 Work packages per phase

Each package has non-overlapping owned paths, dependencies, a parallel flag and a gate command (full table in `WORKPACKAGES.md`).

- **P0:** **0.0** Repo skeleton, git init, branch, aiv CLI, heavy lock, uv/pnpm…; **0.1** Owner download approval, bootstrap with sha256, toolchain lock and…; **0.2** Documents v0: 8 core in G0-core (README, PROJECT_STATUS, CHANGELOG…; **0.3** Spikes P0-1 (+ definer-without-policy and NULL-CHECK proofs), P0-2…; **0.4** P0-5 Next build RAM (core); P0-7 service worker under dev CA…; **0.5** Capacity model (f32 AI default, bf16 sensitivity row, 5 node budgets…
- **P1:** **1.0** Contract freeze: ids, enums, errors, permissions, entitlements…; **1.1** Migrations 0001-0004, backend core and infra, RLS base…; **1.2** Two Next shells, tokens, ui kit, api-client codegen, page registry…; **1.3** Profiles and certs, Caddy dev, repo tests, package skeletons for…; **1.4** Keyring, migration_lint, request ids, header set, audit coverage map…; **1.5** i18n pseudo/RTL, responsive codes, axe harness, CI and Docker/Compose…
- **P2:** **2.1** Migrations 0005-0006, identity, users, sessions, registration without…; **2.2** Tenancy, companies, sites (country, subdivision), entitlements…; **2.3** Web auth (register, complete, verify, login), sites, company…; **2.4** Isolation matrix harness over all ASGI routes and AccessScope modes…; **2.5** Invitations, reset, suspend/reactivate UI, settings registry, plan…
- **P3:** **3.1** Migrations 0007-0008, edge gateway WS (modules/gateway), pairing…; **3.2** Edge core, identity, control client, DPAPI store, target policy, diag…; **3.3** Simulators: mock NVR facade, ISAPI, ONVIF, WSD, 401, fault proxy…; **3.4** Adapters SPI, onvif, hikvision, generic_rtsp, WS-Discovery, canary…; **3.5** Setup UI (policy_mode delegated only until 5.6), pairing dialog…; **3.6** Integration test_pair_discover_enumerate and offline truth; ORC; **3.7** dahua adapter; Dahua, 453 and video-loss simulators (moved from 3.3…
- **P4:** **4.0** Entry spikes F0-F16 with ADRs (pump; F7 with 8 channels per…; **4.1** Media agent: async hook (p99 <= 10 ms, PC 25 ms), typed tickets, deny…; **4.2** Migration 0009, streams, live, cameras(min), assignments with region…; **4.3** Player package (WHEP, GOP-aware join/renew timeout max(8 s, gop_ms +…; **4.4** Edge MediaMTX supervisor, native forward with dev-CA destFingerprint…; **4.5** G4-core end-to-end: AC-02, AC-09, AC-10, AC-17 (incl. rtt250 recorded…; **4.6** HLS ladder, grid, stats panel, budgets; B; **4.7** Placement with 5 budgets at 70 % (failover fill to 90 %), stats…; **4.8** Codec fixtures, session budget (D-129), multi-recorder isolation…
- **P5:** **5.1** Camera read model with provenance, PATCH, DELETE side effects (scope…; **5.2** Cameras list/detail, forwarding UI, live links; B; **5.3** Edge desired apply, inventory push, secret-at-rest and WAL canary; C; **5.4** 0014, usage metering and checkpoints, alerts, quotas, subscription…; **5.5** Groups (access groups with re-auth), schedules and rules with the…; **5.6** Edge sealing, rotation, relocation, local policy (enables policy_mode…; **5.7** Screens: groups, schedules, bulk, cameras scope, sealed form, compat…
- **P6:** **6.0** AI contracts: geometry vectors, rule schemas, lease+jwt (aud…; **6.1** 0010 object store (conditional PUT + checksum contract suite)…; **6.2** Detector backends, model registry pull, decode, benchmark harness; C; **6.3** 0011-0012 AI module catalog, configs, rules, leases (keep-alive…; **6.4** Tracker, rule FSM, sampler, pipeline, lease client, spool, event and…; **6.5** zone-editor package, AI config, module catalog, consent dialogs; B; **6.5b** Module release evidence: dev/sealed/negative manifest, labels by…; **6.6** Real-inference acceptance T-AI-25/26, AIM-09a and G6-core; ORC; **6.7** Entry/exit/line evaluators and AIM-09b, GPU selection, profiles…; **6.8** Defaults/effective settings, revisions, AI meters, admin modules…; **6.9** Line tool, revisions UI, defaults UI, admin AI pages incl. module…
- **P7:** **7.1** 0013, event list/detail API, in-app notifications, SSE fan-out with…; **7.2** Events list/detail UI, bell, inbox; B; **7.3** M1-SIM run T-SCL-21 (staged per D-012 if P0-8 failed), evidence…; **7.4** Event lifecycle, history, storm, 0015 exports (sole owner: backend…; **7.5** F17 first (300 adds, MediaMTX kill with 300 paths), then clips…; **7.6** 0016 notification SPI, email, rules, escalation, deliveries; web push…; **7.7** 0017-0018 invoices (manual payments tenant-keyed)…; **7.8** Screens: gallery, exports, preferences (web push shown Planned)…
- **P8:** **8.0** Safety regression on release candidate, AC1-20 capped by…; **8.1** 0019-0020 grants (support_grant_cameras, withdraw, cross_border…; **8.2** 0021 tenant_data export, tenant purge on the erasure queue with…; **8.3** 0022 edge releases (binary, trust_bundle), key rotation, update A/B…; **8.4** Fault/chaos, two local nodes, F18/F19 (8 and 16 streams) if not run…; **8.5** Screens: grants, MFA, roles, export/closure, access log, admin…; **8.6** Backup with restore drill incl. T-SEC-55 restore fence, key rotation…; **8.7** Final docs, PROJECT_STATUS, risk register, GAP_MATRIX and REVIEW_LOG…
- **P9:** **9.0** Opportunistic smoke whenever hardware or a VM exists: AC-01…; **9.1** Recorder lab runs TP-DVR, TP-NVR, session and restart evidence…; **9.2** Pilot VM, DNS, TLS, HAProxy, remote playback, netem, service install…
- **P10:** **10.1** Continuous recording backend, agent segmenter, timeline, quota…; **10.2** Payment provider, SMS, WhatsApp, API email, webhooks (0025); **10.3** Extra AI modules, NVDEC path, motion gate, on-demand forwarding, AI…
- **P11a:** **11.1a** Staging and one-region production baseline: separate accounts, IaC…
- **P11b:** **11.1b** Fleet scale: two-node media and AI pools, drains and rehome…

### 16.5 Documentation map (the brief-B document list is canonical)

| File | Phase | Content |
|---|---|---|
| `README.md` | P0 (core doc), each phase | What the project is, honest status line, quick start (aiv doctor, up A/B/C), links to PROJECT_STATUS and docs… |
| `PROJECT_STATUS.md` | P0 (core doc), updated every… | Snapshot, generated acceptance table (AC1-20, M1-SIM, M1-REAL, GOV-04; status capped by max_status.py, level… |
| `CHANGELOG.md` | P0 (core doc), every WP | One entry per package: added, changed, tests run and result, label |
| `docs/MASTER_ARCHITECTURE.md` | P0 design (core doc)… | System map: three planes, components, data flow, trust boundaries, isolation layers, links to area documents |
| `docs/PROJECT_OVERVIEW.md` | P0 | Business goal, customers, scope per phase, vocabulary, what is not claimed |
| `docs/DEVELOPMENT_ROADMAP.md` | P0 (core doc), updated per… | P0-P11b (P11a production baseline before live revenue, P11b fleet scale) with 15 fields, M1-SIM path and… |
| `docs/RISK_AND_COMPATIBILITY_REGISTER.md` | P0 (core doc), P9 | Risks with trigger and mitigation; recorder compatibility table generated from catalog with validation level… |
| `docs/DECISIONS_LOG.md` | P0 (core doc), every change | D-001..D-239 canonical decisions (D-221..D-239 from review findings), supersedes list, alias table, open… |
| `docs/DATABASE_SCHEMA.md` | P1, then per migration | Schemas, ER diagrams, RLS classes, grants, definer functions with the DEFINER_ACCESS matrix (D-221), eraser… |
| `docs/API_SPECIFICATION.md` | P1, per phase | Endpoint catalogue per area with auth, permission, request, response, errors, rate limit, audit and tests… |
| `docs/TESTING_STRATEGY.md` | P1, P8 | Suites, markers, L1-L4, status vocabulary and caps (simulated[] caps at PASS-SIMULATED, result.json inference… |
| `docs/FRONTEND_ARCHITECTURE.md` | P1, P2, P8 | Two apps, page registry, components, states, data layer, realtime, tokens, a11y, i18n, zone editor and player… |
| `docs/MULTI_TENANT_ARCHITECTURE.md` | P2 | Tenant hierarchy, cardinalities, service_profile matrix, scope model, platform visibility boundary |
| `docs/TENANT_ISOLATION_DESIGN.md` | P2, every phase | RLS classes and policies, definer access matrix (DEFINER_ACCESS), eraser policies, composite keys incl… |
| `docs/CUSTOMER_LIFECYCLE.md` | P2, P5, P7, P8 | Register (mailbox proof before password) to closure journey, state machines, suspension orthogonal to… |
| `docs/SUBSCRIPTION_AND_USAGE_DESIGN.md` | P2, P5, P7, P10 | Features, plans, quotes, proration, subscription changes via definers, invoices, dunning, meters, cost… |
| `docs/SUPER_ADMIN_DESIGN.md` | P2, P5, P8 | Admin app, roles and keys admin.*, activation and TOTP reset by single-use tokens, screens, column allowlist… |
| `docs/EDGE_CONNECTOR_DESIGN.md` | P3, P5, P8, P9 | Process model, pairing (delegated until local policy ships), control protocol, adapters SPI, store and… |
| `docs/NETWORKING_ARCHITECTURE.md` | P3, P8, P9 | LAN, NAT, VLAN placements PA/PB/PC, DNS, DHCP, proxy, TLS inspection, firewall table, diagnosis codes… |
| `docs/RECORDER_COMPATIBILITY.md` | P5, P9 | Registry model, evidence rules, DVR/NVR procedures, per-model test records, known limits, unsupported-model… |
| `docs/MEDIA_STREAMING_DESIGN.md` | P4, P8, P9 | Ingest, tickets, hook budget, agent sync, MediaRevocation, redial and bitrate guards, codec probe, WHEP/HLS… |
| `docs/RECORDING_ARCHITECTURE.md` | P10 (design P0) | Local NVR vs event clips vs continuous recording, buffer, segments, schedules, quotas, timeline, export… |
| `docs/AI_PROCESSING_DESIGN.md` | P6, P8 | Pipeline, leases and fencing (keep-alive, 15 min offline grace, adopt window, cross-az fallback), queues… |
| `docs/AI_MODULE_REGISTRY.md` | P6, P10 | 12 modules with model, version, licence, requirements, availability, evidence, benchmark 'not measured yet'… |
| `docs/ZONE_EDITOR_DESIGN.md` | P6 | Geometry, normalisation, line semantics, limits, layout save path, revisions, vectors, keyboard and a11y… |
| `docs/EVENT_AND_NOTIFICATION_DESIGN.md` | P7, P9 (web push) | Event record, lifecycle, dedupe, storm and root cause, rules (shared-object scope), escalation, channels SPI… |
| `docs/EVIDENCE_STORAGE_DESIGN.md` | P7 | Object layout, snapshots, clips, upload slots with checksum and conditional PUT, integrity re-hash, signed… |
| `docs/SECURITY_DESIGN.md` | P8 (sections from P1… | Threat model, authn/z, sessions and step-up, keyring purposes and rotation, token typing (D-225), rate… |
| `docs/CLOUD_DEPLOYMENT_DESIGN.md` | P8, P9, P11a, P11b | Environments, provider matrix (object store must support conditional PUT + checksum), regions and cells… |
| `docs/OBSERVABILITY_AND_DISASTER_RECOVERY.md` | P8, P11a | Logs, metrics, traces, SLIs, alerts, health, dead letters, backups, restore tests with replay_ledger and… |
| `docs/SCALABILITY_PLAN.md` | P8, P9, P11b | Generated from docs/capacity/model.json (regenerated after the MED-01/13/14/22 fixes: f32 AI default, bf16… |
| `docs/DEPLOYMENT_GUIDE.md` | P8, P9 | Operator steps for dev profiles, pilot VM and production rollouts; labelled not proven until run |
| `docs/TROUBLESHOOTING.md` | P3 onward | Diagnosis codes, common failures, owner of fix, safe checks |
| `docs/SYSTEM_ARCHITECTURE.md, API_DOCUMENTATION.md, MULTI_TENANT_TEST_PLAN.md` | P0 | One-line pointers to MASTER_ARCHITECTURE, API_SPECIFICATION, TESTING_STRATEGY + TENANT_ISOLATION_DESIGN |
| `docs/adr/0001..` | P0 stubs, finalised when… | uv workspace, RLS, sessions, media server, edge pump, no Redis, AI runtime, evidence store, sealed… |
| `docs/delivery/WORKPACKAGES.md and docs/delivery/design/**` | P0 (core doc), every WP | WP state (todo, doing, review, done, commit, core flag from gates.yaml), size (S/M/L hours), heavy_minutes… |
| `docs/capacity/{model.py,model.json}` | P0, P8, P9 | Assumptions with source and kind (L/E/M); f32 AI latency default (34.2 ms), bf16 only as sensitivity row; 5… |
| `docs/evidence/**` | each gate | result.json per AC (status capped, inference field), spike JSON incl. P0-8, bench JSON, hardware run.json… |
| `docs/phases/phase-0.md .. phase-11b.md` | end of each phase (P11a and… | Report with 15 headings: implemented, files, DB, APIs, tests, results, gates, known issues, hardware and… |
| `docs/delivery/gates.yaml` | P0, every gate | Only source (with api_catalogue.yaml x-core) of core/full membership of operations, pages, migrations, test… |
| `docs/delivery/GAP_MATRIX.md` | P0 (generated), every gate | Consolidated gap rows with unique <area>-<ref> ids incl. B23, B24, B30, B31, B32; aliases applied; phase/core… |
| `docs/delivery/REVIEW_LOG.md` | P0, then every gate | Finding, verdict and resolution per review; seeded with this review (SEC-R01..R22, MED-01..22, CF-01..20) |
| `docs/external-needs.md` | P0 | Owner, provider, hardware and counsel items with phase, what each unblocks and whether it blocks a phase start |
| `docs/runbooks/**` | P8, P11a, P11b | Backup and restore with replay_ledger and restore fence, key rotation, incident, DR-1..7, tenant region move… |

## 17. Acceptance test matrix

Evidence for each row goes to `docs/evidence/<row id>/result.json`. `max_status.py` caps what a run can claim:
- L1 with a simulator: at most PASS-SIMULATED.
- L1 with real local software: at most PASS-LOCAL.
- PASS-REAL: needs an operator `run.json`.
- L4 rows: can never be written locally.

Any red ISO row blocks commits. The full pass criteria, stand-ins, artefacts and covered test ids are in `ACCEPTANCE_MATRIX.md`.

**Best status reachable on this PC:** PASS-LOCAL 76, PASS-SIMULATED 47, PARTIAL 12, NOT-STARTED 9, AWAITING-CLOUD 6, AWAITING-HARDWARE 4, AWAITING-NETWORK 2, AWAITING-OWNER 1.

| Area | Id | Title | Phase | Level | Best status here |
|---|---|---|---|---|---|
| AI | AIM-01 | 12-module registry, evidence gate, no fake controls | P6 core | L1… | PASS-LOCAL |
| AI | AIM-02 | Model integrity, parity, device selection | P6 core | L1 ai | PASS-LOCAL; GPU AWAITING-HARDWARE |
| AI | AIM-03 | Licence, non-biometric, activation, jurisdiction gates | P6 | L1 repo… | PASS-LOCAL (counsel AWAITING-OWNER) |
| AI config | AIM-07 | Config apply, revisions, four-level settings | P6 | L1… | PASS-LOCAL |
| AI pipeline | AIM-10 | Sampling, mailbox, back-pressure, fairness | P6 core | L1 | PASS-LOCAL |
| AI pipeline | AIM-11 | Lease fencing, takeover, orphan close, spool replay | P6 core | L1 fault | PASS-LOCAL |
| AI quality | AIM-09a | Labelled accuracy run: presence and intrusion (release evidence) | P6 core (WP 6.5b) | L1 ai | PASS-SIMULATED (INDICATIVE) |
| AI quality | AIM-09b | Labelled accuracy run: entry/exit and line clips | P6 completion | L1 ai | PARTIAL (INDICATIVE) |
| AI quality | AIM-13 | Field evaluation on real recorders | P9 | L2 | AWAITING-HARDWARE |
| AI rollout | AIM-12 | Shadow, canary, rollback | DEFERRED(P10) | L1… | NOT-STARTED (DEFERRED P10) |
| AI rules | AIM-08 | Rule engine vectors | P6 core… | L1 unit | PASS-LOCAL |
| AI zones | AIM-04 | Layout validation, atomic save, editor operations | P6 core polygon; rest… | L1 | PASS-LOCAL |
| AI zones | AIM-05 | Geometry parity and overlay alignment | P6 core | L1… | PASS-SIMULATED |
| AI zones | AIM-06 | Stream change handling | P6 | L1… | PASS-SIMULATED |
| Billing | BIL-01 | Entitlements, over-limit and downgrade | P2 core; downgrade P5 | L1… | PASS-LOCAL |
| Billing | BIL-02 | Plans immutable, proration, upgrade | P5 completion | L1 unit, e2e | PASS-LOCAL |
| Billing | BIL-03 | Trial, renewal, dunning clock and ceiling | P2 trial; P5; P7 dunning | L1 | PASS-LOCAL |
| Billing | BIL-04 | Invoices, payments and provider SPI | P7 completion | L1 db… | PASS-LOCAL |
| Billing | BIL-05 | Payment webhooks with a real provider | P10 (sandbox after… | L1… | NOT-STARTED (P10); later PARTIAL… |
| Cameras | CAM-01 | Stable identity and field provenance | P5 core | L1 | PASS-SIMULATED |
| Cameras | CAM-02 | List, search, filter, groups, bulk | P5 | L1 db… | PASS-LOCAL |
| Cameras | CAM-03 | Forwarding and AI switches, cloud and edge-local | P5 core toggle; local… | L1 media | PASS-SIMULATED |
| Cameras | CAM-04 | Schedules with DST and control-plane loss | P5 | L1 | PASS-SIMULATED |
| Cameras | CAM-05 | Camera detail and single view UI | P5; overlay P6 | L1 e2e-live | PASS-SIMULATED |
| Capacity | CAP-01 | PC benchmarks B1-B4, B7 (slopes, never capacity) | P0, P4, P6, P7, P8 | L1 bench | PARTIAL (slopes only) |
| Capacity | CAP-02 | 1000-tenant data volume (B5) and connection storm (B6) | P8 completion | L1 scale | PARTIAL |
| Capacity | CAP-03 | L4-A media node | P9 | L4 | AWAITING-CLOUD |
| Capacity | CAP-04 | L4-B AI throughput | P9; P11b | L4 | AWAITING-CLOUD |
| Capacity | CAP-05 | L4-C database | P9 | L4 | AWAITING-CLOUD |
| Capacity | CAP-06 | L4-D remote viewers | P11b | L4 | AWAITING-CLOUD |
| Capacity | CAP-07 | L4-E 72 h fleet with isolation under load | P11b | L4 | AWAITING-CLOUD |
| Deployment | OPS-05 | Single-VM deploy, real client IP, certificates, provider review | P9 | L3 | PARTIAL; AWAITING-CLOUD… |
| Deployment | OPS-06 | PITR, failover, drain and rollback drills | P9 PITR; P11a failover… | L3, L4 | AWAITING-CLOUD |
| Edge | EDG-01 | Local secrets, Setup UI gate, production profile lock | P3 core; profile lock P8 | L1 security | PASS-LOCAL |
| Edge | EDG-02 | Cloud never holds recorder passwords; sealed entry and rotation | P3 core scan; P5… | L1… | PASS-LOCAL |
| Edge | EDG-03 | Device key rotation with crash points | P8 completion | L1 security | PASS-LOCAL |
| Edge | EDG-04 | Protocol transcripts and update-only mode | P3 core; 4426 P8 | L1 contract | PASS-LOCAL |
| Edge | EDG-05 | Signed update, A/B rollback, distribution rules | P8 completion; P9 | L1… | PASS-SIMULATED |
| Edge | EDG-06 | Replace connector, reassign recorder, second edge | P5 completion (reassign… | L1… | PASS-SIMULATED |
| Edge | EDG-07 | Recorder address change, spoof, IP swap | P5 completion; P9 | L1 security | PASS-SIMULATED |
| Edge | EDG-08 | Many recorders, session budget, 453 | P4 core; scale P9 | L1; L2 | PASS-SIMULATED; larger run… |
| Edge | EDG-09 | Setup launcher, uninstall, logging | P3 logs core; P8 | L1; L2 | PARTIAL; AWAITING-HARDWARE |
| Edge | EDG-10 | Windows service, DPAPI, signed installer, Linux | P8 unit; P9 | L2 | AWAITING-HARDWARE (Linux unit PARTIAL) |
| Events | EVN-01 | Lifecycle, history, evidence refs, false-positive loop | P7 | L1 db | PASS-LOCAL |
| Events | EVN-02 | Search, filters, list UI, plans | P7 core list; filters… | L1… | PASS-LOCAL |
| Events | EVN-03 | Storm guard and outage correlation | P7 | L1 fault | PASS-SIMULATED |
| Evidence | EVD-01 | Buffer only when required and purged (F17 use) | F17 first task of WP 7.5… | L1 media | PASS-SIMULATED |
| Evidence | EVD-02 | Retention and deletion | P7; caps P8 | L1 | PASS-LOCAL |
| Evidence | EVD-03 | Integrity checks and signed evidence bundle | P7 bundle; P8 re-hash | L1 | PASS-LOCAL |
| Evidence | EVD-04 | Consent and legal acceptance records | P2 tos; P6 core… | L1 | PASS-LOCAL (texts AWAITING-OWNER) |
| Evidence | EVD-05 | Upload integrity and versioned erasure | P6 core (upload… | L1 security | PASS-SIMULATED; real S3 AWAITING-CLOUD |
| Frontend | FEX-01 | Navigation per role/scope and no runtime mocks | P2 core | L1 e2e-ui | PASS-LOCAL |
| Frontend | FEX-02 | State kit on every data route, both apps | P1 core kit; P5-P8 | L1 component | PASS-LOCAL |
| Frontend | FEX-03 | Stale UI rule and SSE leader | P2 SSE; P4 core stale | L1 e2e-ui | PASS-LOCAL |
| Frontend | FEX-04 | Responsive, visual regression, performance budgets | P4 budgets; P5 | L1 e2e-ui | PASS-LOCAL (devices AWAITING-HARDWARE) |
| Frontend | FEX-05 | Localisation, RTL, time zones | P2; P5 | L1 e2e | PASS-LOCAL |
| Frontend | FEX-06 | Accessibility checks and keyboard-only M1-SIM path | P2; P6 | L1 e2e-ui | PASS-LOCAL (audit AWAITING-OWNER) |
| Governance | GOV-01 | Spikes close unknowns or select a fallback | P0 core (P0-8 in G0-core… | L1 | PASS-LOCAL |
| Governance | GOV-02 | Documents, status words and capacity model are honest and reproducible | P0 core (8 core docs… | L1 | PASS-LOCAL |
| Governance | GOV-03 | Contract, page registry, import and RAM guards | P1 core | L1 repo | PASS-LOCAL |
| Governance | GOV-04 | M1 footprint (P0-8, Profile M) | P0 core (G0-core) | L1 | PASS-LOCAL or fallback ADR |
| Isolation | ISO-01 | Database isolation, roles and migrations | P1 core, every migration | L1 db | PASS-LOCAL |
| Isolation | ISO-02 | API /api/v1 cross-tenant matrix (all modules) | P2 core, extended each… | L1 isolation | PASS-LOCAL |
| Isolation | ISO-03 | API /admin/v1 separation | P2 core | L1 isolation | PASS-LOCAL |
| Isolation | ISO-04 | API /edge/v1 and WebSocket | P3 core | L1 isolation | PASS-LOCAL |
| Isolation | ISO-05 | API /internal/v1 service boundary | P1 bind core; P4 agent… | L1 isolation | PASS-LOCAL |
| Isolation | ISO-06 | Role x scope x route matrix (tenant, site, camera) | P2 core; cameras mode P5 | L1 isolation | PASS-LOCAL |
| Isolation | ISO-07 | Access groups and role escalation | P5; custom roles P8 | L1 isolation | PASS-LOCAL |
| Isolation | ISO-08 | SSE, inbox, mail and escalation scope | P2 SSE core; P7 | L1 isolation | PASS-LOCAL |
| Isolation | ISO-09 | Access loss ends open video | P4 core (WHEP; HLS… | L1 media | PASS-LOCAL |
| Isolation | ISO-10 | Media surface inventory is closed | P4 core | L1 media | PASS-LOCAL |
| Isolation | ISO-11 | Publish and private-read ticket matrix | P4 core to P8 | L1 media | PASS-LOCAL |
| Isolation | ISO-12 | WHEP and HLS viewer tickets, replay and IP pin | P4 core (HLS G4-full) | L1 media | PASS-LOCAL |
| Isolation | ISO-13 | Evidence URLs, thumbs and downloads | P6 core; P7 | L1 isolation | PASS-LOCAL; managed S3 AWAITING-CLOUD |
| Isolation | ISO-14 | Exports: limits, scope recheck, tenant data | P7; tenant_data P8 | L1 isolation | PASS-LOCAL |
| Isolation | ISO-15 | Upload slots, object prefixes and emailed links | P3 logs core; P6 core; P7 | L1 isolation | PASS-LOCAL; real S3 AWAITING-CLOUD |
| Isolation | ISO-16 | Definer coverage (DEFINER_ACCESS) | P1 core, grows each… | L1 db | PASS-LOCAL |
| Isolation | ISO-17 | Region binding by schema and claim filter | P4 core (assignments); P6… | L1 db | PASS-SIMULATED |
| Isolation | ISO-18 | Two-tenant user canary | P2 core | L1 isolation | PASS-LOCAL |
| Live media | MED-01 | Plane separation | P4 core | L1 fault | PASS-SIMULATED |
| Live media | MED-02 | WHEP, HLS fallback and ticket renewal | P4 core WHEP; HLS G4-full | L1 e2e-live | PASS-SIMULATED |
| Live media | MED-03 | Multiple viewers and live grid limits | G4-full; L4 in P9 | L1; L4 | PARTIAL |
| Live media | MED-04 | Stream quality and player statistics | P4 stats G4-full… | L1 | PASS-SIMULATED |
| Live media | MED-05 | Codec gate, bitrate guard and no audio | P4 core; P9 | L1; L2 | PASS-SIMULATED; vendor AWAITING-HARDWARE |
| Live media | MED-06 | Glass-to-glass latency | P4; WAN P9 | L1; L3 | PARTIAL |
| Live media | MED-07 | Placement, no-capacity, drain and failover logic | P4 placement G4-full; P8… | L1; L4 | PASS-SIMULATED (logic only) |
| Live media | MED-08 | MediaRelay direct (F18) and shaped (F19) | P8 with F20/F21 (before… | L1 spike | PASS-SIMULATED |
| Live media | MED-09 | Residency binding and no silent transfer | P4; P8; P11b | L1 db; L3 | PARTIAL; AWAITING-CLOUD |
| M1 chain | M1-REAL | Brief section 28 milestone on real equipment | P9 core (G9-core) | L2 + L3 | AWAITING-HARDWARE |
| M1 chain | M1-SIM | Signup to alert in one run (simulated recorder, loopback node) | G7-core (M1-SIM =… | L1… | PASS-SIMULATED |
| Network | NET-01 | Outbound only, target policy, cloud never dials recorders | P3 core; P9 | L1, L3 | PASS-SIMULATED; L3 AWAITING-NETWORK |
| Network | NET-02 | Diagnosis tree, adapters, captive, clock, bandwidth test | P3 captive/clock; P8… | L1; L2… | PASS-SIMULATED |
| Network | NET-03 | Control plane through proxy and TLS inspection | P8 completion; P9 | L1… | PASS-SIMULATED; real AWAITING-NETWORK |
| Network | NET-04 | Media through CONNECT (F20) and WSS tunnel (F21) | P8 spikes; WSS build P9 | L1; L3 | PASS-SIMULATED (WSS PARTIAL until ADR) |
| Network | NET-05 | TP-REMOTE: NAT, allow-only firewall, loss table | P9 | L3 | AWAITING-NETWORK |
| Notifications | NOT-01 | Provider SPI and email adapter | P7 completion | L1 | PASS-SIMULATED |
| Notifications | NOT-02 | Unconfigured channels stay pending | P7 completion | L1 | PASS-LOCAL |
| Notifications | NOT-03 | Preferences, rules, quiet hours, escalation | P7 completion | L1 | PASS-LOCAL |
| Notifications | NOT-04 | Cooldown, dedupe, retry, dead letters, caps | P7 completion | L1 fault | PASS-LOCAL |
| Notifications | NOT-05 | Web push, local proof (PROVIDER-DEPENDENT) | P9 (no push table… | L1 | NOT-STARTED (P9) |
| Notifications | NOT-06 | Real email and browser push delivery | P7 email account; P9 push | L3 | AWAITING-OWNER, AWAITING-NETWORK |
| Notifications | NOT-07 | SMS and WhatsApp adapters | P10 (sandbox; real sends… | L1… | NOT-STARTED (P10); provider… |
| PoC 20 | AC-01 | One real supported DVR/NVR | P3 sim; WP 9.0 smoke when… | L2 (L1… | PASS-SIMULATED sub-result; real… |
| PoC 20 | AC-02 | Two connected channels live in the browser | P4 core; P9 | L1, then L2 | PASS-SIMULATED; L2 AWAITING-HARDWARE |
| PoC 20 | AC-03 | Always-on edge PC | P3 core; P9 | L1, L2 | PARTIAL; AWAITING-HARDWARE |
| PoC 20 | AC-04 | Pairing binds the correct tenant and site | P3 core | L1 security | PASS-LOCAL |
| PoC 20 | AC-05 | Discovery or manual setup | P3 core (manual and… | L1, L2 | PASS-SIMULATED |
| PoC 20 | AC-06 | Recorder authentication without lockout | P3 core; WP 9.0 smoke; P9 | L1, L2 | PASS-SIMULATED |
| PoC 20 | AC-07 | Channel enumeration | P3 core; WP 9.0 smoke; P9 | L1, L2 | PASS-SIMULATED |
| PoC 20 | AC-08 | RTSP acquisition and edge M1-SIM path | P3 core; WP 9.0 smoke; P9 | L1, L2 | PASS-SIMULATED |
| PoC 20 | AC-09 | Secure forwarding | P4 core | L1 media | PASS-SIMULATED (simulated: dev CA, mock… |
| PoC 20 | AC-10 | Cloud ingest | P4 core; P9 | L1, L3 | PARTIAL (loopback); AWAITING-CLOUD |
| PoC 20 | AC-11 | Playback from another network | P9 (WP 9.0 smoke once a… | L3 | AWAITING-NETWORK (loopback sub-result… |
| PoC 20 | AC-12 | One AI module with real inference | P6 core | L1… | PASS-SIMULATED (simulated: clip source… |
| PoC 20 | AC-13 | Event generation with every required field | P6 core | L1 ai | PASS-SIMULATED |
| PoC 20 | AC-14 | Snapshot | P6 core | L1 | PASS-SIMULATED |
| PoC 20 | AC-15 | Event clip and its failure states | P7 completion | L1 media | PASS-SIMULATED |
| PoC 20 | AC-16 | Dashboard notification | P7 core | L1… | PASS-SIMULATED |
| PoC 20 | AC-17 | Interruption and recovery | P4 core; P9 | L1, L3 | PASS-SIMULATED |
| PoC 20 | AC-18 | Tenant isolation roll-up | P1+ core, every gate | L1; L4 | PASS-LOCAL; L4 AWAITING-CLOUD |
| PoC 20 | AC-19 | Credential and device revocation | P4 core (notice P3 core) | L1 security | PASS-SIMULATED |
| PoC 20 | AC-20 | Clear offline and AI status truth | P4 core; AI part P6 | L1 | PASS-SIMULATED |
| Recorders | REC-01 | Adapter contract suite | P3 core (onvif + one… | L1 contract | PASS-SIMULATED |
| Recorders | REC-02 | Read-only recorder access and honest local-recording text | P3 core; P5; P9 | L1 repo; L2 | PASS-SIMULATED; L2 AWAITING-HARDWARE |
| Recorders | REC-03 | Compatibility registry and unsupported-model diagnostics | P5 completion | L1 db… | PASS-LOCAL (rows SIMULATED-ONLY) |
| Recorders | REC-04 | TP-DVR (coax) and TP-NVR (PoE) and vendor codec runs | P9 | L2 | AWAITING-HARDWARE |
| Recording | RCD-01 | Recorder historical playback absent and honest | P5; P9+ | L1; L2 | PASS-LOCAL (capability DEFERRED) |
| Recording | RCD-02 | Continuous recording off by default, consent and preconditions | P10 | L1 | NOT-STARTED (P10); later PASS-LOCAL |
| Recording | RCD-03 | Segment pipeline, schedules, gaps and outage spool | P10 | L1 | NOT-STARTED (P10); later PASS-LOCAL |
| Recording | RCD-04 | Estimate, quota, deletion and usage | P10 | L1 | NOT-STARTED (P10); later PASS-LOCAL |
| Recording | RCD-05 | Timeline, recorded playback authorisation, search | P10 | L1 e2e | NOT-STARTED (P10); later PASS-LOCAL |
| Recording | RCD-06 | Range export, clip rebuild and 24 h soak | P10; soak P10-P11b | L1; L2/L4 | NOT-STARTED (P10); soak… |
| Reliability | OPS-01 | Encrypted backup, restore rehearsal, erasure replay | P8 completion | L1 db | PASS-LOCAL; offsite AWAITING-CLOUD |
| Reliability | OPS-02 | Health truth, alerts, provider outage view | P8 completion | L1 fault | PARTIAL; AWAITING-CI |
| Reliability | OPS-03 | Breakers, dead letters, fault matrix, 15-min soak | P8 completion | L1 fault | PASS-SIMULATED |
| Reliability | OPS-04 | Logs, metrics, correlation, client reports | P1 core logs; P8 | L1 | PASS-LOCAL |
| Reports | RPT-01 | Uptime, events, AI and usage reports | P7 completion | L1 | PASS-LOCAL |
| Security | SCY-01 | Step-up re-auth and MFA | P2 core (G2-core) reauth… | L1… | PASS-LOCAL |
| Security | SCY-02 | CSRF, headers, CSP, rate limits | P2 CSRF core; P8 | L1… | PASS-LOCAL |
| Security | SCY-03 | Audit coverage and access log | P2 core chain; full P8 | L1… | PASS-LOCAL |
| Security | SCY-04 | Key, data-key and service-secret rotation | P8 completion | L1 media, db | PASS-LOCAL |
| Security | SCY-05 | Supply chain, environment guard, deployment files | P1 scan core; P8; staging… | L1 static… | PARTIAL; AWAITING-CI |
| Security | SCY-06 | Registration pre-hijack and admin activation | P2 core | L1… | PASS-LOCAL |
| Security | SCY-07 | Token typing and secret-response store | P2-P6 core | L1 security | PASS-LOCAL |
| Super admin | ADM-01 | Super Admin data boundary | P2 core, extended P5 | L1 db | PASS-LOCAL |
| Super admin | ADM-02 | Admin pages, settings, errors, jobs | P2 settings; P5; P8 | L1 | PASS-LOCAL |
| Super admin | ADM-03 | Support tickets | P7 completion; ref open P8 | L1 e2e | PASS-LOCAL |
| Super admin | ADM-04 | Support video grants | P8 completion | L1 media… | PASS-LOCAL |
| Tenancy | TEN-01 | Hierarchy cardinality and constraints | P2 core; P5 | L1 db | PASS-LOCAL |
| Tenancy | TEN-02 | Registration, verification, login, reset, region choice | P2 core | L1 | PASS-LOCAL; real mail AWAITING-OWNER |
| Tenancy | TEN-03 | Onboarding derived from data and resumable | P2 API; P3 core page; P5 | L1 e2e | PASS-SIMULATED |
| Tenancy | TEN-04 | Suspend, reactivate and service-profile matrix | P2 core (API; suspend UI… | L1 e2e | PASS-SIMULATED |
| Tenancy | TEN-05 | Company, site, user and lifecycle screens | P2 sites core; P5 scope… | L1 e2e-ui | PASS-LOCAL |
| Tenancy | TEN-06 | Closure, cooling-off and purge | P8 completion | L1… | PASS-LOCAL |
| Tenancy | TEN-07 | Account recovery and email change | P8 completion | L1… | PASS-LOCAL |
| Usage | BIL-06 | Metering accuracy, exactly-once and cost attribution | P5; AI P6; cost P8 | L1 | PASS-LOCAL (GPU AWAITING-HARDWARE) |
| Usage | BIL-07 | Usage alerts, billing screens and banners | P5; P7; P8 | L1 e2e-ui | PASS-LOCAL |

## 18. External hardware, infrastructure and downloads

| Item | Unblocks | Phase | Blocks start? |
|---|---|---|---|
| Owner approval of the revised plan and the pinned download list (about 1.1 GB: toolchain, wheels, pnpm store, MediaMTX… | GOV-01, every build package | P0 | YES - the only item that… |
| Browser and heavy apps closed during G4, G6, Profiles C/D, CAP-01; 16 GB RAM upgrade optional | AC-02, AC-12, MED-03, M1-SIM, GOV-04 (P0-8), CAP-01 | P0-P8 | no (blocks those gate runs) |
| Approve extra AI assets: 4 CC BY 4.0 clips (about 31 MB), yolox_nano.onnx 3.7 MB, yolox_s.onnx 35.9 MB; first-party… | AIM-09b (line crossing, entry/exit), CAP-01 matrix; AIM-12 (DEFERRED P10) | P6, P10 | no (line_crossing stays… |
| VAPID subject, consent for test browsers to contact push services, trusted public origin, PWA icons, licensed alert… | NOT-05, NOT-06 push part (P9) | P9 | no |
| Private Git repository with CI minutes (Linux, Windows, Docker); Enterprise only if required-reviewer gates wanted; CI… | SCY-05, OPS-02, FEX-04 in CI | P8 | no |
| Real DVR with an analog coax camera and a low-privilege user | AC-01, REC-04 TP-DVR, M1-REAL, WP 9.0 smoke | P9 (WP 9.0 smoke as… | no |
| Real NVRs: Hikvision family, Dahua family, one generic ONVIF Profile G, PoE ports and PoE camera, H.264 sub-stream… | AC-01, AC-02, AC-05..AC-08 at L2, M1-REAL, WP 9.0 smoke, REC-02, REC-04… | P9 (WP 9.0 smoke as… | no |
| Always-on Windows 10/11 PC or VM with admin rights, plus a clean Windows image | AC-03, EDG-09, EDG-10, WP 9.0 smoke | P8-P9 | no |
| Linux mini PC or CI runner | EDG-10 systemd part | P9 | no |
| Managed switch or router with VLAN support | NET-01 placements PA/PB/PC, NET-05 | P9 | no |
| Lab proxy with Basic auth and an inspecting proxy | NET-03, NET-04 at L3 | P9 | no |
| Second network: other ISP, LTE, CGNAT if possible | AC-11, AC-17 real, NET-05, OPS-05, M1-REAL | P9 | no |
| Cloud provider and region decision, account, VM 8 vCPU/16 GB with public IPv4 and UDP 8189; written egress, Object… | AC-10 cloud, AC-11, M1-REAL, OPS-05, OPS-06, MED-09 | P9 | no |
| Domain with DNS control (CAA, DNSSEC) and ACME for app, api, admin, dl, *.ingest, *.media | OPS-05, published network sheet | P9 | no |
| Linux VM with netem | NET-05 loss table, per-region RTT/loss envelope and SRT decision at G9-core… | P9 | no |
| S3-compatible buckets per region (CORS, versioning, KMS), second provider, one with Object Lock | ISO-13 and ISO-15 real store (conditional PUT + checksum contract suite)… | P9-P11a | no |
| PostgreSQL hosting decision (managed only at minor >=18.7 or written risk acceptance; BYPASSRLS check) | OPS-06, CAP-05 | P9-P11a | no |
| OV code-signing certificate with cloud HSM | EDG-10 installer, stable channel | P9 | no |
| Custody of two offline Ed25519 update keys, default update policy (notify proposed), pilot tenant list | EDG-05 release use, revocation-key certificate (D-225), trust_bundle releases | P8 (custody before P9… | no (test key until then) |
| Two named backup-key custodians and offline storage | OPS-01 go-live | P8-P9 | no |
| SMTP account and sender domain with SPF, DKIM, DMARC | TEN-02 real mail, NOT-06 | P7 | no (file sink) |
| Email API provider with bounce callbacks; SMS (India DLT, US 10DLC) and WhatsApp accounts, templates, caps | NOT-07, delivered/bounced states; real sends only after G11a-core (D-237) | P10 (sandbox; real… | no |
| Payment provider choice, sandbox then live keys, webhook URL | BIL-05 sandbox; live keys only after G11a-core (D-237) | P10 sandbox after… | no |
| Plan names, limits, trial days, currencies, prices; recording price and quota tiers; model inputs (viewer-hours, AI… | BIL-02 publishing, production signup (503 until then), RCD-04, GOV-02 business… | P5 (shapes before… | no (illustrative dev seed) |
| Billing policy (grace, notice, stop, refund), seller entity, invoice series, tax adviser | BIL-03 production values, BIL-04 real invoices | P7 | no |
| Legal texts: ToS, DPA, privacy, cookie, consent, signage, subprocessors | EVD-04 published documents, TEN-02 production consent | P2 drafts, P8; final… | no |
| Counsel review: DPDP, CERT-In, GDPR, EU AI Act, UK, US states, UAE, Uganda; retention caps, audit and invoice retention | Country review/blocked to allowed, EVD-02 caps, TEN-06 erasure classes (audit… | P8-P11b | no |
| IP and licence opinions: COCO weights and dataset lineage, FFmpeg, H.264/H.265, AGPL tools, audio ban | AIM-03 commercial_review, commercial launch | P9-P11a | no |
| Support staffing, SLA, who may view video from where and how long, recovery identity procedure with two admins | ADM-03, ADM-04, TEN-07 in production | P8 | no |
| Defaults: retention days, alert text, escalation roles, caps; Viewer evidence.read choice (D-029) | EVD-02, NOT-03 production defaults | P2 (Viewer… | no |
| Consented site footage >=24 camera-hours, >=3 scenes, day and night; optional CC BY fixed-camera corpus (about 2.4 GB) | AIM-13, calibrated presets, larger N in AIM-09a and AIM-09b | P8-P9 | no |
| Consented PPE/vehicle footage and labelling budget; independent validation body for fire, smoke, fall | Any module beyond person, intrusion, entry/exit, line | P10+ | no |
| Rented benchmark hosts: 3 x 8 vCPU (8 h), AMX 4 vCPU, T4 and L4 (6 h each), about 25 USD list | CAP-03, CAP-04, CAP-05, real unit costs | P9 | no |
| GPU host and Linux image for NVDEC and batching | AIM-02 GPU part, BIL-06 ai_gpu_ms, CAP-04 rerun | P10-P11b | no |
| 72 h fleet budget about 250 USD list, two-region viewers, second VM; 16-camera site for 24 h recording soak | CAP-06, CAP-07, OPS-06 drain, RCD-06 soak | P10-P11b | no |
| Test devices: iPhone, Android phone, tablet, second Windows PC 16 GB, Safari and Firefox | FEX-04 devices, MED-03 16 tiles, AC-11 browsers, NOT-06 iOS | P9 | no |
| Independent pen test, accessibility audit (NVDA review), professional translations | Production sign-off, FEX-06 statement, non-English locales | P8-P11a | no |
| Separate staging and production accounts, secret store or KMS, on-call owner, alert destination, incident contact (6 h… | SCY-05 staging, OPS-02 paging, OPS-06; G11a-core gate before any live revenue… | P9-P11a | no |
| Provider invoices or price list for cost_rates and shared pools | BIL-06 cost figures beyond 'no rate configured' | P8-P11b | no |
| Approve extra tool downloads: age, promtool, HAProxy, hadolint, Inno Setup | OPS-01 (age), OPS-02 (promtool), SCY-05 (HAProxy, hadolint), EDG-10 installer… | P8 (before WP 8.6) | no |
| Ground-truth labeller choice (default agent B with no inference access; label hash committed before inference; owner… | WP 6.5b, AIM-09a, AIM-09b | P6 (start of WP 6.5b) | no (default agent B) |
| Effect of jurisdiction status 'review' after signup (proposed default: flag only, shown in compliance summary; no… | WP 2.1 contract, TEN-02 region choice, AIM-03 jurisdiction gate | P2 (before OpenAPI… | no (default flag only) |
| Core scope time box: owner's available time vs summed WP sizes for G0-core..G7-core | P1 start; cut order if exceeded (never the safety list) | P0 (after WP 0.2 sizes… | no (decide before P1) |
| Owner acceptance that G8-full closes with AWAITING-CI/HARDWARE/CLOUD rows that cannot run on this PC | G8-full close (SCY-05, OPS-02, EDG-10, FEX-04 CI parts) | P8 (G8 owner review) | no |

### Table A: downloads (approved with this plan, started only after you confirm the annexes)

- All files go to `D:\AI Vision\.tools` or `.local`; nothing is installed system-wide.
- Each URL was HEAD-checked: HTTP 200, exact size.
- Each file's SHA-256 is pinned and verified before use.
- Archives are treated as untrusted and extracted into their own empty folders.

| File | Source | Bytes | Licence / note |
|---|---|---|---|
| uv 0.13.10 | github.com/astral-sh/uv | 15,641,577 | MIT / Apache-2.0 |
| PostgreSQL 18.7.0 portable | github.com/theseus-rs/postgresql-binaries | 49,797,717 | PostgreSQL; community build, dev only |
| MediaMTX v1.21.4 windows_amd64 | github.com/bluenviron/mediamtx | 28,846,750 | MIT; minimum allowed version |
| FFmpeg n9.0.2-39 LGPL shared | github.com/BtbN/FFmpeg-Builds | 76,576,818 | LGPL; loopback pump fallback |
| Caddy 2.11.9 | github.com/caddyserver/caddy | 18,384,117 | Apache-2.0; dev HTTPS |
| yolox_tiny.onnx | github.com/Megvii-BaseDetection/YOLOX | 20,219,662 | Apache-2.0; sha256 427cc366… |
| Airport_moving_walkway.webm | upload.wikimedia.org | 11,266,115 | CC0 test clip |
| people-detection.mp4 | github.com/intel-iot-devkit/sample-videos | 5,482,579 | CC BY 4.0 test clip |
| Python 3.13 (via uv) | github.com/astral-sh/python-build-standalone | ~25 MB | |
| Python wheels (hashed lockfile) | pypi.org | ~300 MB | |
| npm packages (lockfile) | registry.npmjs.org | ~600 MB store | |

Total: about 1.1 GB to download and about 3 GB on D: (144 GB free).

### Table B: extra downloads, asked separately later

Related test rows stay AWAITING-OWNER until these are approved.

| Item | Purpose | Needed before |
|---|---|---|
| 4 CC BY 4.0 evaluation clips (about 31 MB) | AI evaluation | End of WP 6.5b |
| yolox_nano, yolox_s | Line-crossing availability | |
| age | Backup encryption | WP 8.6 |
| promtool, HAProxy, hadolint, Inno Setup | P8 tooling | WP 8.6 |
| First-party yolox_tiny | Hash-equality check | |

## 19. Technical risk register

L = likelihood, I = impact. Full triggers and mitigations are in `RISK_REGISTER.md`.

| Id | Risk | L | I | Mitigation | Phase |
|---|---|---|---|---|---|
| RK-01 | Simulator passes hide real Hikvision/Dahua behaviour or support is claimed early [R-EDGE-07, delivery… | 4 | 5 (score 20) | Different authors for simulator and adapters; DB trigger needs passing L2 run on same firmware… | P3-P9 |
| RK-02 | 7.8 GB PC cannot hold media, browser, Next and AI together [R-FE-03, R-AI-13] | 5 | 4 (score 20) | Heavy lock, profiles, next start, 4-tile gate, P0-8 Profile M footprint with staged M1-SIM… | P0-P8 |
| RK-03 | Scope (13 phases incl. P11a and P11b, 3 agents) delays M1-SIM or merges core without security… | 5 | 4 (score 20) | Gn-core first from gates.yaml, no completion package while a core one is ready, never-deferred set… | P0-P8 |
| RK-04 | Tenant or camera scope missing in one query, SSE topic, report, export or group edit [R-SAAS-01… | 3 | 5 (score 15) | AccessScope required argument, outbox channel_id and audience, auto-enumerated matrix with… | P1-P10 |
| RK-05 | RLS bypass through definer function, role membership, backfill or PG minor <18.7 on managed hosting… | 2 | 5 (score 10) | Catalog allowlist, create_definer_function, permissive policies only, no DDL for app roles… | P1, P9-P11a |
| RK-06 | MediaMTX forward tears down under congestion (256-packet queue); site uplink too small [R-MEDIA-01… | 4 | 5 (score 20) | Sub-stream default, FFmpeg pump fallback, relay buffer only if F19 chosen, bandwidth test and… | P0-P4, P9 |
| RK-07 | Python MediaRelay adds CPU, latency or a shared failure point [R-EDGE-01] | 3 | 4 (score 12) | F18/F19 at 8 and 16 streams (P8 unless P0-6 shows both pumps fail), per-stream tasks… | P4, P8 |
| RK-08 | Auth hook stalls or fails open; tunnelled RTSP adds an unexpected surface [R-MEDIA-02, R-EDGE-04… | 3 | 5 (score 15) | Node-local agent without I/O, hook budget p50 <= 3 ms and p99 <= 10 ms (D-232), byte-exact response… | P4 |
| RK-09 | Node and fleet capacity unknown; PC numbers quoted as capacity; generator shares server stack… | 4 | 4 (score 16) | Admission budgets (5 per node at 70 %), slope-only reports, capacity_source CHECK, L4-A before… | P4, P9, P11b |
| RK-10 | Proxy, DPI or TLS inspection blocks RTSPS or rewrites the WS upgrade; accepted inspection exposes… | 3 | 4 (score 12) | CONNECT relay P8, WSS P9, exact codes, IT allow sheet, inspection blocked by default with audited… | P8-P9 |
| RK-11 | Our tests or sessions lock out the recorder or harm local recording and viewing [R-EDGE-08, R-EDGE-12] | 3 | 4 (score 12) | One canary, recorder-wide circuit, caps, sub-streams, session_budget 4 while unmeasured (+1 per… | P3, P9 |
| RK-12 | Recorder sub-stream locked to H.265, B-frames or smart codec [R-MEDIA-06] | 3 | 4 (score 12) | Canary before enable, clear fix text, record_ai_only P9, GPU transcode P11b | P4, P9 |
| RK-13 | LAN attacker attracts relocation or forces Basic and captures credentials [R-EDGE-05, delivery 7] | 2 | 4 (score 8) | Confirm mode default, EPR+MAC+serial, Digest only, target_policy on every dial, low-privilege user… | P3-P5, P9 |
| RK-14 | Edge PC sleeps, is reimaged, replaced or reassigned, or DPAPI key is lost; cameras go dark [R-EDGE-06… | 4 | 3 (score 12) | EDG-10 gate, machine-scope fallback, reassign wizard (P5) and verified replacement (P8, D-229)… | P5, P8-P9 |
| RK-15 | No signing certificate blocks installs; updater becomes privilege escalation; rollback blocked by state… | 3 | 5 (score 15) | Pilot policy only until OV cert; updater without network, start-only SDDL, seq floor; attack… | P8-P9 |
| RK-16 | Record hot-add drops publishers or is slow at 300 paths [R-MEDIA-04, R-SCL-13] | 3 | 3 (score 9) | F17 first task of WP 7.5 (300 adds, MediaMTX kill with 300 paths); record paths re-added <= 10 s… | P7 |
| RK-17 | Viewer networks, iOS, changing client IPs or paging limits break playback [R-MEDIA-07, R-FE-05, R-FE-04… | 3 | 4 (score 12) | ICE-TCP then LL-HLS, transport recorded, 120/min burst 32, 20 s keep, new audited session on IP… | P4, P9, P11b |
| RK-18 | UI shows online after network, sweeper or source died [R-FE-01] | 3 | 5 (score 15) | as_of everywhere, 60 s Unknown rule, live only with fresh cloud bytes, sweeper liveness | P4 |
| RK-19 | Node disk loss, clock error or DB/object divergence loses or misdates evidence [R-MEDIA-09, R-MEDIA-13… | 2 | 4 (score 8) | Persistent volume, snapshot independent of node, NTP readiness <=250 ms, daily reconcile, restore… | P7-P11b |
| RK-20 | Users believe we control NVR recording or hold outage footage [R-MEDIA-08] | 3 | 4 (score 12) | Wording rule, read-only adapters test, gap reasons, outage notice | P5-P10 |
| RK-21 | Continuous recording costs more than price or browser playback of segments fails [R-MEDIA-10, R-MEDIA-11] | 3 | 3 (score 9) | Estimate acknowledgement, quotas, GB-day meter, RCD-05 gate, tfdt rebase and proxy fallback | P10 |
| RK-22 | Wrong retention, mass deletion or purge touches another tenant [R-MEDIA-12, R-SAAS-12] | 2 | 5 (score 10) | 24 h delay, preview, 7 d clamp notice, prefix assert, tenant_tx, dry-run counts vs usage, checksum… | P7-P8 |
| RK-23 | Presigned S3 URL shared outside the session [R-MEDIA-14] | 3 | 3 (score 9) | 60 s segment and 5 min evidence TTL, random keys, no listing, audit, CSP sandbox; residual… | P9-P10 |
| RK-24 | Detector misses small, occluded, night or 360p people; line rules weak at low FPS; sample too small… | 4 | 4 (score 16) | ROI crop, suitability warning, min fps enforcement, INDICATIVE label, no accuracy wording before… | P6, P9 |
| RK-25 | CPU too slow or throttled, precision differs per host, worker crash leaves a detection gap [R-AI-03… | 3 | 4 (score 12) | Sustained benchmark, 1-2 cameras, f32 pin, parity test, TTL 30 s, resume, waiting_capacity alert | P0, P6 |
| RK-26 | Zones silently wrong after stream or physical camera change; editor and worker disagree on direction… | 3 | 4 (score 12) | stream_signature compare, review state, shared vectors, revision overlay on event, 90 d reminder… | P6 |
| RK-27 | Model weights, dataset or runtime licence or source withdrawn [R-AI-07, R-AI-09] | 3 | 4 (score 12) | First-party hash, lineage gate, counsel review, OpenVINO first, hash-pinned wheels, block switch | P0, P6, P9 |
| RK-28 | Model rollout raises false alarms or feedback hides true events [R-AI-08, R-AI-12] | 3 | 4 (score 12) | Rollback-to-previous model in P6, N-1 cached, suggestions never auto-applied and show lost true… | P6-P10 |
| RK-29 | Customer uses AI for worker evaluation, critical infrastructure or biometric-like purpose [R-AI-10… | 3 | 4 (score 12) | No identity features, ai_use consent, regulatory_class block, site flags, contract clause, counsel | P6, P9 |
| RK-30 | Alert fatigue, or rule silently widens after its last target is deleted [R-EVT-01, R-EVT-14] | 4 | 4 (score 16) | Cooldown, storm guard, outage parent events, FP rate in report, explicit all_targets, zero targets… | P7 |
| RK-31 | Critical alert accepted but not delivered, stale replay pages people, duplicate after crash [R-EVT-02… | 3 | 4 (score 12) | accepted is never delivered, ack-based escalation, fallback channel, 900 s late rule, stable ids… | P7 |
| RK-32 | Web push SSRF, host change, untestable dev CA, lock-screen leak; SMS/WhatsApp cost or registration delay… | 4 | 3 (score 12) | Web push PROVIDER-DEPENDENT(P9): host allowlist, global IP pin, generic payload, unsubscribe on… | P9-P10 |
| RK-33 | Schedule wrong through time zone or DST; declared fps or bitrate wrong [R-EVT-10, R-EVT-09] | 3 | 4 (score 12) | IANA zone per site, shared vectors, next three changes shown, source badges, null when unknown | P5 |
| RK-34 | Billing job wrongly restricts many tenants or service_profile drifts [R-SAAS-02, R-SAAS-03] | 2 | 5 (score 10) | Pure next_state, one writer, breaker max(3, 5 %), lag pause, nightly recompute, restricted ceiling | P5-P8 |
| RK-35 | Invoice or tax format wrong, allocations read as exact cost, trial abuse, second company untested… | 4 | 3 (score 12) | Production invoices off until adviser sign-off, basis labels, low trial entitlements and limits… | P5-P10 |
| RK-36 | Account takeover by recovery or hijacked admin; sole admin MFA lockout; wall display logged in for days… | 3 | 4 (score 12) | Two admins + 72 h + cancel links, reauth (TOTP when enrolled), notices, 30 d cooling-off, recovery… | P2, P8 |
| RK-37 | Support staff misuse an approved grant [R-SAAS-06] | 2 | 4 (score 8) | Customer approval, 4 h, 2 streams, dual audit, access log, banner; screen capture residual accepted | P8 |
| RK-38 | Legal facts incomplete (DPDP, CERT-In, AI Act, BIPA, UAE, Uganda); audit chain versus erasure; chain… | 4 | 4 (score 16) | Countries default review or blocked, UAE blocked, no compliance claim, display labels in… | P2, P8-P11a |
| RK-39 | Key, backup-key or certificate failure; restore resurrects erased data; weak backup repo [R-SEC-04..07… | 3 | 5 (score 15) | Keyring states, jittered republish, two custodians, quarterly decrypt drill, replay_ledger restore… | P8-P11a |
| RK-40 | Single VM outage stops all PoC tenants; wrong proxy trust spoofs or collapses client IP [R-SEC-12… | 3 | 4 (score 12) | PITR, DR-2 rehearsal, local recording continues, 99.5 % target only, trust 127.0.0.1 only, OPS-05… | P9, P11a |
| RK-41 | Cloud cost: egress, AI share, 24 h walls, idle GPU, cross-zone, price changes [R-SEC-01, R-SCL-02… | 4 | 4 (score 16) | Flat-egress evaluation, sub-stream, hidden-tile stop, per-camera AI price, no CPU/GPU order before… | P8-P11b |
| RK-42 | State write storm or table growth slows the database [R-SCL-05, R-EVT-11, R-SAAS-11] | 3 | 4 (score 12) | R4 coalescing from P4, keyset, partial indexes, prune 100 d, triggers for Valkey, PgBouncer… | P4, P8, P11b |
| RK-43 | Next or package advisory, supply-chain tamper, CI approval gate or AGPL misread [R-FE-09, R-SEC-14… | 4 | 4 (score 16) | Exact pins, sha256 and attestation, frozen locks, 48 h patch runbook, signed tag + second person… | P0-P11b |
| RK-44 | UI paths drift from API, late i18n, axe read as conformance [R-FE-02, R-FE-10, R-FE-11] | 3 | 3 (score 9) | page.meta contract test, alias list, pseudo-locale test from P1, 'target only' wording, external… | P1-P8 |
| RK-45 | Definer function silently reads or writes zero rows because app_definer has no policy | 3 | 5 (score 15) | DEFINER_ACCESS matrix generates definer policies and grants (D-221); ISO-16 runs every definer… | P1-P8 |
| RK-46 | Purge certificate issued for an erasure that did not happen | 2 | 5 (score 10) | Eraser principal app_eraser and S3 eraser key (D-222), erasure class per table, {pre, deleted… | P7-P8 |
| RK-47 | Restore resurrects revoked access, erased data or rewinds counters | 2 | 5 (score 10) | replay_ledger replayed before readiness, sessions, grants and tokens revoked, service accounts… | P8-P11a |
| RK-48 | Chosen object provider lacks conditional PUT or checksum enforcement | 3 | 4 (score 12) | ObjectStore contract suite blocks providers without conditional PUT + checksum; fs provider… | P9 |
| RK-49 | Production media TLS trusts the OS store, so TLS inspection on the ingest path goes undetected | 3 | 5 (score 15) | D-111: MediaRelay (bundled roots + host check) or native forward with destFingerprint from signed… | P4, P8-P9 |
| RK-50 | Public CA root change strands the edge fleet | 2 | 5 (score 10) | update_only mode with scope=update token, trust_bundle releases, P9 deploy gate checks every chain… | P8-P9 |
| RK-51 | MediaMTX source auto-retry locks out a recorder | 3 | 5 (score 15) | Redial guard D-233 (1 s poll, non-running paths deleted p99 <= 3 s, batch drop, 1 identity check… | P4, P9 |
| RK-52 | AI cost about 2x the earlier estimate under the pinned f32 precision | 4 | 3 (score 12) | model.py regenerated with f32 (34.2 ms), bf16 only as sensitivity row needing its own evaluation… | P0, P9-P10 |
| RK-53 | M1 process set does not fit the 7.8 GB PC | 4 | 4 (score 16) | P0-8 Profile M in G0-core; guard samples every 2 s and marks PARTIAL; staged M1-SIM fallback (3… | P0-P7 |
| RK-54 | Long-haul TCP goodput (site far from the region) breaks forwarding before P11b | 3 | 4 (score 12) | D-235 single-flow check with 409 uplink_insufficient and fix text; rtt250 cases (P0-6, AC-17)… | P0, P5, P9 |
| RK-55 | Publisher, viewer and AI revocation takes up to 900 s while the media agent cannot sync with the… | 2 | 4 (score 8) | D-136 fail closed (new view/ai >120 s, new publish >900 s, all existing sessions kicked >900 s)… | P4-P11 |

### Residual risk after review

- Nothing is implemented. Every control above is a design until its named test passes, and until P9 all evidence is L1 on one 7.8 GB PC, much of it PASS-SIMULATED.
- Recorder vendor behaviour (lockout counters, session limits, B-frames, firmware quirks) is only simulated until M1-REAL. The redial guard (D-233) and canary rules may still fail on real devices, and if F7 fails the SourceGate becomes mandatory.
- Capacity, AI node counts and unit costs are estimates. Under f32 the AI cost is about double the earlier figure. No price or capacity claim is allowed before L4-A/B in P9.
- Production media TLS depends on fingerprint pinning or MediaRelay. Inspecting proxies and public-root changes stay an operational risk, reduced but not removed by update_only mode and the P9 certificate issuance gate.
- Revocation is 5 s or less only while the media agent is synced. If the agent is cut off from the internal API, revoked viewers, AI readers and publishers can continue for up to 900 s, and the UI says so.
- Erasure and restore correctness rely on generated policy matrices, the replay ledger and CI meta-tests. Provider replicas and backups can still hold deleted data for up to 35 d, as the certificate states.
- S3 presigned GET URLs are not session-bound (5 min window). Conditional PUT and checksum support is a hard provider prerequisite that is not yet verified for any chosen provider.
- Long-haul TCP ingest (customer in the USA, cloud in another region) fails for the default stream at 1 % or more loss. v1 can only warn and recommend a lower bitrate until P9 data decides on SRT or regional cells.
- Legal and compliance: all consent, retention, audit, cross-border and AI-use texts are drafts. No compliance claim is made, and unresearched countries stay blocked until counsel reviews.
- Delivery: M1-SIM may have to run in stages on this PC, and the core scope may exceed the owner's time box. Any cut must follow the stated order and never touch isolation, revocation, TLS, secrets, step-up, truthful status or the real AI event chain.

## 20. Architecture decision log

**Order of precedence (D-001):**
1. Owner brief B.
2. Lead rulings L1–L17.
3. This log.
4. Area annexes.
5. Earlier critic decisions.
6. Earlier designs.
7. Research.
8. The original plan.

Where any table, endpoint or test text disagrees with this log, the log wins. `DECISIONS_LOG.md` holds the full decision text, rationale, what each decision replaces, the canonical vocabularies, the timings and the retired names.

**Lead rulings:**

| Ruling | Decision |
|---|---|
| L1 | Recording off by default, with explicit record-path hot-add |
| L2 | The `ai_rules` table exists |
| L3 | Camera scope through scope_mode plus access groups (requires `user.manage`); `outbox.channel_id` |
| L4 | Events, ingest and snapshot are P6 core; in-app alert is the first P7 package |
| L5 | Gn-core / Gn-full gates |
| L6 | Single shared tables (export_jobs, consent_records, status_transitions, time_schedules, ai_module_defaults); legal_hold dropped |
| L7 | Channels: in-app P7 core; email P7; SMS and WhatsApp PROVIDER-DEPENDENT in P10, with no fake delivered status; webhook P10 |
| L8 | The Viewer role has no `evidence.read` |
| L9 | Viewer IP is pinned on first sight |
| L10 | `tenants.home_region` is immutable |
| L11 | Canonical vocabularies |
| L12 | Self-hosted PostgreSQL 18.7 |
| L13 | Edge updates and MediaRelay complete in P8 |
| L14 | Payments: SPI plus manual ledger in P5–P8, real provider in P10; non-payment goes no further than "restricted" |
| L15 | The brief-B document list is canonical |
| L16 | Area resolutions accepted by default |
| L17 | No unsupported claims |

### 20.1 Decisions (decision text shortened)

| Id | Topic | Phase | Decision |
|---|---|---|---|
| D-001 | Precedence | P0 | Order: owner brief B, lead rulings L1-L17, this log, area annexes, critic section 6, earlier… |
| D-002 | Critic carry-over | P0 | Critic B1-B4, H1-H16, M1-M29, Low table and section 6 stay binding; any D-entry that cites a… |
| D-003 | Status words | P0 | Nothing is implemented. Capability status and test result are two vocabularies (see vocab). A… |
| D-004 | Gates | P0 | Every phase has Gn-core and Gn-full. Core/full membership of operations, pages, migrations… |
| D-005 | Gate 4 split | P4 | G4-core = WHEP on 2 channels, kill-link recovery, revoke kick, wrong-tenant ticket denied. It… |
| D-006 | M1 chain | P6-P7 | Signup, site, edge, recorder, live, playback, AI, event, snapshot, alert. Events table, ingest… |
| D-007 | Scale phases | P9, P11b | L4-A/B/C single-node benchmarks run in P9 on rented hosts; L4-D/E fleet tests run in P11b… |
| D-008 | Documents | P0 | Brief B's 30 files are canonical. Keep README, DEPLOYMENT_GUIDE, TROUBLESHOOTING, phase… |
| D-009 | Contracts package | P1 | aivision_contracts is the only home of ids, enums, errors, permissions, entitlement keys… |
| D-010 | Layout and apps | P0 | Packages contracts, backend, edge-connector, ai-engine, media/agent, simulators; imports… |
| D-011 | Toolchain pins | P0 | Python 3.13, PostgreSQL 18.7, MediaMTX 1.21.4 exact, FFmpeg LGPL n9.0.2-39, PyAV 18.1.1 in AI… |
| D-012 | Local RAM guard | P0 | One heavy job at a time. Guard warns below 700 MB free, refuses below 200 MB or above 90 %… |
| D-013 | Migration numbering | P0 | One linear chain 0001-0026 (see map). 0001-0013 are the M1-SIM chain. Support moves from 0014… |
| D-014 | Migration policy | P1 | Headers expand, contract or data with lint. Contract runs at least 1 release and 7 d later. No… |
| D-015 | Spike ids | P0-P8 | P0-1..P0-6 as critic (P0-1 adds the definer-without-policy and NULL-CHECK proofs); P0-7 =… |
| D-016 | Environment names | P1 | All variables start with AIV_. Delivery names win (AIV_PUBLIC_APP_ORIGIN, AIV_PLATFORM_PORT… |
| D-017 | Cross-area ownership | P4-P8 | ops.error_groups is created once in P8. Media node state, drain and AI runtime counters belong… |
| D-018 | Company level | P2 | Tenant has 1..n companies; partial unique default; sites.company_id NOT NULL composite FK… |
| D-019 | Recorder to edge | P3 | recorders.edge_device_id is nullable; at most one active edge, same site only. Reassign stops… |
| D-020 | Scope mode | P2 | memberships.scope_mode all\|sites\|cameras replaces all_sites. company_admin = all; site_manager… |
| D-021 | Scope build order | P2-P5 | scope_mode, AccessScope and matrix tests in P2. membership_cameras, membership_camera_groups… |
| D-022 | AccessScope | P2 | AccessScope{mode,site_ids,channel_ids}, resolved live per request, is a required argument of… |
| D-023 | Scope size | P5 | A membership in cameras mode resolves to at most 500 cameras; more gives 422 scope_too_large… |
| D-024 | Access groups | P5 | Only camera_groups with is_access_group=true can grant scope, enforced by FK including the… |
| D-025 | Camera groups | P5 | Groups are shared and may span sites; private groups and owner_membership_id are dropped… |
| D-026 | Outbox audience and SSE filter | P1 | jobs.outbox has audience (scope\|member\|tenant), membership_id (required iff member), site_id… |
| D-027 | Cameras-mode visibility | P5 | Cameras mode hides sites, edge, recorder, AI config and report pages; only id, name and… |
| D-028 | MediaRevocation | P4, P6 | One service called in the same transaction by logout, session revoke, role, scope or group… |
| D-029 | Viewer role | P2 | Viewer has no evidence.read. Event detail shows a 'No evidence access' placeholder. A custom… |
| D-030 | Custom roles | P2 (scope rule)… | P8. Built from delegable permissions only, enforced by FK to (key, delegable). In cameras mode… |
| D-031 | Tenant permission keys | P2 | Keys are noun.verb with underscore inside a noun. Final additions… |
| D-032 | Platform permission keys | P2 | All platform keys use prefix admin. because catalog.permissions.key is the primary key and… |
| D-033 | Permissions in browser | P2 | GET /auth/session returns effective_permissions already reduced by role and scope mode. The… |
| D-034 | DB isolation base | P1 | Shared schema, RLS ENABLE+FORCE, composite (tenant_id,id) keys, roles app_api, app_worker… |
| D-035 | Super-admin data view | P2 | app_platform sees only the column allowlist of SAAS annex 11 (adds companies, billing… |
| D-036 | Home region | P2, P4 | tenants.home_region (FK catalog.regions) is chosen at registration from GET /regions, binds… |
| D-037 | Cells | P2, P11b | A cell = DB, API, workers, media, AI, buckets and keys in one region. v1 has one cell; no… |
| D-038 | Jurisdictions | P2 | contracts/jurisdictions.yaml (versioned file, not a table): allowed, review or blocked per… |
| D-039 | Signup plan | P2 | Signup uses setting signup.plan_version_id. No published plan = 503 signup_unavailable… |
| D-040 | Service profile | P2 | tenants.service_profile (full, limited, paused, read_only, blocked, closing, closed) is the… |
| D-041 | Profile effects | P2-P6 | Forwarding, AI, events, clips and live run in full, limited and read_only; they stop in… |
| D-042 | Non-payment ceiling | P5-P8 | Non-payment can reach at most restricted automatically (overdue D0, D+7, D+21, configurable)… |
| D-043 | Automatic expiry | P5 | Only trial end (after 7 d grace) and customer cancellation at period end move to expired… |
| D-044 | Tenant suspension | P2 | Only platform_owner, with re-auth, typed tenant ref and reason code. nonpayment needs… |
| D-045 | Local recording safety | P3 | Recorder adapters are read-only; a repo test fails on any recorder write or record-control… |
| D-046 | Plan change | P5 | Preview (quote 15 min) then confirm. Upgrade now, downgrade at period end with a keep… |
| D-047 | Proration | P5 | UTC-day proration, integer minor units, half-up per line, currency fixed per subscription… |
| D-048 | Billing source | P5-P10 | Own DB owns plans, subscriptions, invoices and usage. BillingProvider SPI with… |
| D-049 | CSRF exemptions | P8, P10 | Two exemptions only: billing webhooks (P10, full: /api/v1/webhooks/billing/*, signature over… |
| D-050 | Invoices | P7 | draft, issued, paid, void, uncollectible; kind invoice or credit_note. Number assigned at… |
| D-051 | Billing job guards | P7 | next_state() is pure. Dunning can be paused; provider lag > 6 h stops the clock; a run that… |
| D-052 | Billing contact mail | P7 | Mail to non-members is allowed only to a verified billing_email and only for billing documents. |
| D-053 | Metering | P5 | Every 5 min one transaction reads agent counters, advances usage_checkpoints and writes… |
| D-054 | AI metering | P6 | ai_camera_seconds (service time) and ai_frames, ai_infer_ms, ai_cpu_ms, ai_gpu_ms (compute)… |
| D-055 | Absent meters | P5 | Meters without a source (GPU, recording before P10) have no row and show n/a, never 0. |
| D-056 | Cost attribution | P8, P11b | Direct cost by dated cost_rates in P8; shared pools and unallocated idle in P11b. Missing rate… |
| D-057 | Entitlement keys | P2 | catalog.features is the typed list (see entitlements). live.main_stream and live.view_main are… |
| D-058 | Entitlement enforcement | P2 | Checked on create, enable, invite, accept, confirm and export only; never on reconnect… |
| D-059 | Export and closure | P8 | /company/closure with typed ref and re-auth, immediate or at period end, 30 d cooling-off (min… |
| D-060 | Replay ledger and restore gate | P8 | platform.replay_ledger (kinds erasure, device_revoke, user_disable, session_revoke_all… |
| D-061 | Account recovery | P8 | Uniform 202, ticket, out-of-band check, two different admins, 72 h cooling with cancel link to… |
| D-062 | Platform settings | P2 | Typed registry; each key names its consumer; unknown key = 422. |
| D-063 | Support tickets | P7 | One app.support_tickets with messages, P7. Text plus references the customer explicitly shares… |
| D-064 | Support grants | P8 | P8. Grant needs ticket, company-admin re-auth, cameras in app.support_grant_cameras (fk3, 1-16… |
| D-065 | Cross-border access | P8, P10 | Tenant users viewing from abroad are allowed and logged. cross_border is derived by the grant… |
| D-066 | Export table | P7 | One app.export_jobs for events, report, audit, access_log, evidence_index, evidence_bundle… |
| D-067 | Export limits | P7 | 2 running per tenant, 5 per hour per member; rows <= 100k, 100 MB, 366 d; tenant_data 1… |
| D-068 | Export execution | P7… | All export kinds (csv, jsonl, evidence_bundle, tenant_data; recording_range in P10) run in the… |
| D-069 | Consent records | P2 | One app.consent_records (0005): kind, site_id, document_id, version, sha256, accepted and… |
| D-070 | Consent gates | P6 | event_evidence consent gates snapshots and clips; without it evidence_mode = none… |
| D-071 | Status history | P4 | Only app.status_transitions (dimension, effective_at, event_id). effective_at is the time of… |
| D-072 | Schedules table | P5 | app.time_schedules with ScheduleV1; API path /schedules. jobs.schedules stays the internal… |
| D-073 | AI defaults table | P6 | One app.ai_module_defaults (tenant and site rows) owned by AI; created in 0011. |
| D-074 | Legal hold | P6 | legal_hold columns, indexes, evidence.hold permission and hold endpoints are dropped… |
| D-075 | Removed tables | P1 | Not created: health_samples, usage_events, billing_customers, billing_events, report_runs… |
| D-076 | Component heartbeats | P1 | ops.component_heartbeats is the single process-health source. AI worker lease state lives on… |
| D-077 | Browser sessions | P2 | Opaque server session, cookies __Host-aiv_sid and __Host-aiv_adm, HTTPS only also in dev… |
| D-078 | Step-up | P2 | sessions.reauth_at plus POST /auth/reauth (and admin /auth/reauth); window 10 min; 403… |
| D-079 | MFA | P2, P8 | Admin TOTP in P2. Tenant-user TOTP with recovery codes and require_mfa policy in P8. WebAuthn… |
| D-080 | Session activity | P2 | SSE, keep-alive and stats posts never extend idle time; API calls and viewer renew do. Warning… |
| D-081 | Rate-limit storage | P2 | DB counters (ops.rate_limits) only for security-sensitive kinds; in-process token bucket for… |
| D-082 | Viewer rate limit | P4 | Viewer-session create 120/min per member with burst 32; renew 120/min. Client keeps a session… |
| D-083 | Viewer ticket IP | P4 | The agent pins the first-seen client IP per viewer session for its whole life; never compared… |
| D-084 | Client IP behind HAProxy | P9 | HAProxy sends PROXY protocol to both MediaMTX (rtspTrustedProxies) and Caddy (listener wrapper… |
| D-085 | Keyring | P1 | AIV_KEYS_DIR/<purpose>/<kid> with keyring.json states pending, active, retiring; reload <= 30… |
| D-086 | Rotation ages | P8 | Media, device, lease tickets, evidence HMAC, PG, service, S3 keys 90 d; data key, pepper… |
| D-087 | Audit vs history | P1 | Audit = security trail for config, export, evidence access and support. event_actions =… |
| D-088 | Audit retention | P8 | Security and audit logs 400 d. Display labels live in audit.actor_labels outside the hash; the… |
| D-089 | Audit anchors | P11a | audit.anchors with Object Lock restored at P11a only. P0-P10 keep chain plus verifier job. |
| D-090 | CSP and shell | P1 | Nonce CSP; HTML shell is dynamic and no-store; all data via FastAPI same origin. Static export… |
| D-091 | Human DB access | P9 | Only through a disabled login enabled by two people for <= 60 min, alerting and logged. There… |
| D-092 | Mail content | P7 | Alert mail carries a login link and no image by default. Recipients are roles and memberships… |
| D-093 | Certificates | P9 | ACME with renewal at 1/3 remaining life and alert below 25 % life. MediaMTX reload by file… |
| D-094 | PostgreSQL hosting | P9 | Self-hosted 18.7 for PoC and staging. Managed service only when its minor is >= 18.7 or a… |
| D-095 | Backup role | P9 | Where BYPASSRLS is unavailable, add backup_read SELECT policies TO app_backup and dump with… |
| D-096 | Backups | P8-P9 | P8: pg_dump plus age, weekly restore test into scratch with catalog test, audit verify and… |
| D-097 | Cloud provider | P9 | Recommendation only, owner decides: single VM at a flat-egress Indian region for PoC… |
| D-098 | UAE | P11b | Signup blocked for UAE until counsel and provider review. No single region is used as the sole… |
| D-099 | Media path network | P4-P11b | Media nodes are addressed by own hostname and public IP, never behind an L7/L4 cloud load… |
| D-100 | Scale triggers | P11b | Valkey when outbox lag p95 > 2 s or API replicas > 8. events partition at 30M rows. Segment… |
| D-101 | DB pooling | P11b | Direct pools up to 100 client connections; then PgBouncer transaction mode with LISTEN… |
| D-102 | DB password rotation | P8, P11a | P8: ALTER ROLE plus restart window. P11a: login pairs app_api_a/b inheriting NOLOGIN app_api. |
| D-103 | Observability stack | P8, P11a | Code emits structured logs, /metrics and optional OTel from P1; no collectors on this PC… |
| D-104 | RPO and RTO | P8-P11a | Proposals only. Control DB: PC 24 h / 4 h; VM 5 min / 4 h; production 1 min / 15 min AZ, 15… |
| D-105 | Capacity model | P0, P9 | Every number in docs/capacity/model.json is tagged L (list), E (estimate) or M (measured)… |
| D-106 | Load generators | P4-P9 | Use MediaMTX as RTSPS publisher and WHEP client (whepBearerToken) plus real browser tiles; no… |
| D-107 | Public host names | P9 | app., api., admin., dl. plus <node>-<region>.ingest.<d> and <node>-<region>.media.<d>. api… |
| D-108 | Edge network stance | P3 | Edge opens only outbound TCP 443 to api, ingest and dl hosts; zero non-loopback listeners; no… |
| D-109 | Placements | P3, P9 | PA camera VLAN, PB routed VLAN with ACL and manual IP, PC dual NIC without routing. Same… |
| D-110 | MediaRelay | P4 interface… | Loopback RTSP relay in edge.exe behind the pump interface: upstream direct TLS, HTTP CONNECT… |
| D-111 | Relay phases | P4-P9 | Default pump follows spike evidence (pump ADR). Production rule: media TLS is verified… |
| D-112 | Proxy resolution | P8 | Modes direct, system, manual; system = machine WinHTTP then PAC; env and HKCU ignored; every… |
| D-113 | TLS inspection | P8 | Chain valid only in the OS store = inspected: blocked by default. A local-only, audited Accept… |
| D-114 | Edge Setup App | P3, P8 | edge-setup.exe is an unprivileged launcher without secrets; the Setup UI is served by the… |
| D-115 | Edge privileges | P8-P9 | Core runs as NT SERVICE\AIVisionEdge; a demand-start LocalSystem updater has start-only SDDL… |
| D-116 | Edge updates | P8 | Signed manifest verify, A/B pointer, health gate and rollback are P8 completion, unit and… |
| D-117 | Edge commands | P3-P8 | Critic list plus recorder.relocate (P5), identity.rotate_key, edge.update, edge.bandwidth_test… |
| D-118 | Revoke and wipe | P3 | Crypto-erase only on a signed RevocationNotice bound to device_id and jkt, or on local unpair… |
| D-119 | Device key rotation | P8 | Every 180 d or on demand; edge-initiated with proof by old and new key; old key retiring 24 h… |
| D-120 | Recorder credential rotation | P5 | New version is candidate; one canary verifies it before the old one is erased; a failure keeps… |
| D-121 | Recorder relocation | P5 | Evidence-based: EPR+MAC match with follow_uid adopts after one canary and serial check; weaker… |
| D-122 | Recorder uniqueness | P3, P5 | device_uid unique per site among non-deleted recorders; host uniqueness applies only to manual… |
| D-123 | Local edge permissions | P3-P6 | Per-channel allow_forwarding and allow_ai are held at the edge, mirrored to cloud and enforced… |
| D-124 | Adapters | P3 | Keys onvif, hikvision, dahua, generic_rtsp. Versioned SPI v1 with caps, identity, clock… |
| D-125 | Compatibility registry | P5 | Keep five tested_status values plus validation_level and append-only recorder_test_runs… |
| D-126 | Unsupported model reports | P5 | edge_diagnostics kind=compat, downloadable or attached to a support ticket on explicit click… |
| D-127 | Edge protocol versions | P3, P8 | Cloud accepts N and N-1 with 180 d notice; bootstrap endpoints (pairing, token, updates, keys… |
| D-128 | Distribution | P8-P9 | Pilot builds expire in 30 d and are tenant-limited; chat apps may carry the link or file and… |
| D-129 | Edge limits | P3 | 8 recorders; 8/16/32 streams by host tier, default max_streams 16; per recorder session_budget… |
| D-130 | Bandwidth test | P8, P11b | POST /edge/v1/bandwidth-sink, P8, <= 25 MB, one test per 10 min. Result states it measures the… |
| D-131 | RTSP tunnels | P4 | The RTSPS listener accepts HTTP and WebSocket tunnels. T-EDGE-57 records the hook protocol… |
| D-132 | M1-SIM credentials | P3, P5 | M1-SIM and M1-REAL enter recorder passwords in the edge Setup UI. Dashboard entry sealed in… |
| D-133 | Target policy | P3 | target_policy runs on every dial: IP literal, private, in a connected subnet or a CIDR added… |
| D-134 | Pairing and device token | P3 | /edge/v1/pairing/{start,prove,poll}; 15 min code, single use, burn at 5; two P-256 keys… |
| D-135 | Edge control channel | P3 | GET /edge/v1/ws, edge.v1.json, 256 KiB, Bearer header, epoch per connection, desired and… |
| D-136 | Planes | P4 | Control, media, live playback and recorded playback use separate hosts, credentials and… |
| D-137 | Primary ingest | P4 | RTSPS over TCP 443 (dev 8322), MediaMTX 1.21.4, rtspTransports [tcp] asserted by the agent… |
| D-138 | SRT and WHIP | P9-P11b | SRT stays denied until a stream has srt_enabled after P9 data (P11b build). WHIP ingest is… |
| D-139 | Record flag | P7 (F17 at WP 7.5… | pathDefaults.record=false. Agent hot-adds an explicit path {record:true} only for cameras with… |
| D-140 | Media sync contract | P4 | Sync assignment =… |
| D-141 | Codec rules | P4 | H.264 without B-frames. GOP <= 2 s ok, 2-4 warn, 4-10 degraded(long_gop), > 10 unsupported… |
| D-142 | Audio | P4 | Never forwarded or stored in v1. FFmpeg pump strips it (`ffmpeg -an -c copy` from edge… |
| D-143 | One forwarded profile | P4 | Exactly one profile per camera (live_profile, default sub), used for live, AI and recording… |
| D-144 | Stream status writes | P4, P6 | Agent posts every 5 s; DB writes one node row plus only streams whose state changed or row is… |
| D-145 | Media node states | P4 | registering, active, draining, down, retired. Node is down only when report age > 60 s and… |
| D-146 | Placement and reader limits | P4 | Same region, active, report < 20 s, least loaded, sticky. Placement checks max_publishers… |
| D-147 | Media stats table | P5 | media.stream_stats_5m (class T, 14 d) is the only media statistics table; it holds quality and… |
| D-148 | Viewer stats endpoint | P4 | One POST /viewer-sessions/{id}/stats, P4 completion, every 30 s, 4/min; FE field list plus… |
| D-149 | Media tickets | P4 | ES256 mt+jwt, aud media, node-bound. publish 24 h for every pump; tickets never appear in… |
| D-150 | Internal API | P1 | apps/internal.py on AIV_INTERNAL_PORT, loopback or private bind, role app_worker, never in… |
| D-151 | Event clips | P7 | Window [max(start-pre, trigger-30 s), trigger+post], <= 60 s, pre 5, post 15; claimable at… |
| D-152 | Object layout | P6 | Buckets per class and region in catalog.regions.buckets {evidence, recordings, exports, logs… |
| D-153 | Signed URL lifetime | P6 | 5 min for snapshots, clips and exports; 60 s for recording segments. fs tokens are… |
| D-154 | Retention | P7 | min(configured, plan cap, country cap). User shortening takes effect after 24 h with preview… |
| D-155 | Evidence integrity | P6-P8 | Evidence slots are issued after capture: POST /internal/v1/evidence/slots… |
| D-156 | Continuous recording | P10 | Design and integration points now, build P10, off by default per camera. No stub routes… |
| D-157 | Segmenter | P10 | MediaMTX fMP4 60 s files uploaded by the media agent via per-object signed URLs; agent has no… |
| D-158 | Segment storage and index | P10 | Files byte-identical, one row per file UNIQUE(stream,run,seq); VOD playlist uses EXT-X-MAP and… |
| D-159 | Recorded playback | P10 | viewer_sessions.mode=playback; relative playlist URIs; each segment rechecks session, scope… |
| D-160 | viewer_sessions nullability | P4 schema, P10 use | stream_id and node_id may be NULL only when mode=playback, enforced by CHECK. |
| D-161 | Recording status | P10 | One vocabulary with status and reason: off, blocked(billing, plan, consent, quota)… |
| D-162 | Recording and billing | P10 | In limited profile, continuous cloud recording stops after 72 h and two notices; clips… |
| D-163 | Local NVR facts | P9-P10 | Read-only values labelled 'Reported by recorder' (P9). HistoricalPlayback SPI designed; no… |
| D-164 | Media node admin | P4-P11b | GET /admin/v1/media-nodes P4; drain, activate and budget PATCH P8 with re-auth under… |
| D-165 | AI availability words | P6 | Global planned \| unavailable \| available. Tenant view adds not_in_plan, active, paused… |
| D-166 | Evidence-gated modules | P6 | available needs a released version; released needs an accuracy row, a latency row and a worker… |
| D-167 | AI rules | P6 | app.ai_rules exists. events.rule_id references ai_rules.id; events.ai_configuration_id stays… |
| D-168 | Layout save | P6 | PUT /cameras/{id}/ai-layout with If-Match replaces configurations, zones and rules atomically… |
| D-169 | Field placement | P6 | ai_configurations: status, sensitivity, confidence, sampling_fps, roi_mode, evidence_mode… |
| D-170 | Four-level settings | P6 | Effective value: module default, tenant, site (ai_module_defaults), camera (NULL column =… |
| D-171 | P6 AI scope | P6 | Core: person_detection (presence) and restricted_zone_intrusion. Completion: zone entry and… |
| D-172 | Later modules | P10 | Planned P10: loitering, crowd, vehicle, helmet, vest, PPE. Unavailable: fire, smoke, fall… |
| D-173 | Detector | P0, P6 | YOLOX-Tiny 416, OpenVINO or ORT by benchmark, precision pinned f32. Approve is blocked while… |
| D-174 | Coordinates | P6 | Stored 0..1 of the coded frame, 5 decimals, origin top-left. Distances, hysteresis and band… |
| D-175 | Zone canvas | P6 | SVG viewBox 1000 x 1000/DAR with preserveAspectRatio meet and container aspect = DAR… |
| D-176 | Zone data | P6 | kind polygon\|line; color_token zone-1..zone-8 with dash pattern; no exclude kind; rules and… |
| D-177 | Line semantics | P6 | Exactly P1,P2. s=(x2-x1)(qy-y1)-(y2-y1)(qx-x1); A is s<0, B is s>0; direction a_to_b, b_to_a… |
| D-178 | Editor tools | P6 | Tools, rule toggles and param forms come from GET /ai/modules ui_capabilities and JSON Schema… |
| D-179 | Stream change | P6 | stream_signature compare: identical ok; size change within 2 % DAR rescaled; DAR > 2 % review… |
| D-180 | Takeover | P6 | Lease TTL 30 s, renew 10 s with keep-alive; on renew transport error or 5xx the worker… |
| D-181 | Thresholds | P6 | Sensitivity presets high, balanced, strict map per model version and are 'uncalibrated' until… |
| D-182 | Model rollout | P6, P10 | platform.ai_rollouts: draft, shadow, canary, full, superseded, rolled_back, resolved in… |
| D-183 | False positives | P7 | status false_positive requires reason_code on event_actions (422 reason_required). Counts… |
| D-184 | Non-biometric | P6 | Model task CHECK (detect, keypoint), no embedding fields, dependency denylist, track ids… |
| D-185 | Module activation | P6 | Activate and deactivate need ai.manage and scope all. Attestation is a consent_records row of… |
| D-186 | Events from old config | P6 | Accepted if the config revision exists and triggered_at <= superseded_at + 30 s, else 422… |
| D-187 | Snapshots | P6 | snapshots gain purpose (event, manual, zone_reference), stream_signature, variant, group_id… |
| D-188 | Benchmarks | P6-P9 | Every registry benchmark cell stays 'not measured yet' until an ai_evaluations row exists. GPU… |
| D-189 | Canary quality data | P10 | DEFERRED(P10). Per-tenant worker job writes counts-only platform.ai_quality_daily (P10… |
| D-190 | AI camera status | P6 | not_enabled, blocked, scheduled_off, waiting_stream, waiting_capacity, starting, running… |
| D-191 | AI hosting order | P10 | No CPU-before-GPU order until L4-B; under f32 the estimate favours GPU even with CPU decode… |
| D-192 | Lease scaling | P6, P11b | Keep per-camera lease rows in P6; renew batch per worker on the wire. At > 200 updates/s… |
| D-193 | Real inference | P6 | Acceptance runs RTSP to edge to cloud to worker and checks inference counters, model sha and… |
| D-194 | Field provenance | P5 | Every technical camera value is {value,source,as_of,stale}; ranking cloud, AI, edge probe. fps… |
| D-195 | Status dimensions | P4-P6 | online, stream (CameraStatus), ai and recording are independent. Offline text is 'Not… |
| D-196 | Location and search | P5 | location_label and floor_label text with facets, no location table. Search is bounded LIKE… |
| D-197 | Forwarding schedules | P5 | Cloud enforces stop by assignment, epoch and kick even if control is down. Override <= 24 h… |
| D-198 | Event record | P6 | events carry ref, recorder_id, edge_device_id, rule_id, module_version, model_version_id… |
| D-199 | System events | P7 | Edge or recorder root cause is one parent event; cameras are children without own alerts… |
| D-200 | Event dedupe | P6-P7 | source_key unique, same rule +-5 s, engine merge gap and cooldown, storm guard 60 events/h per… |
| D-201 | Notification providers | P7 | platform.notification_providers with secret_ref names only; secrets only from env or secret… |
| D-202 | Webhook channel | P10 | Generic outgoing webhook is DEFERRED(P10) as another SPI adapter. |
| D-203 | Web push | P9 | Web push is PROVIDER-DEPENDENT(P9): delivery needs a browser vendor push service and a trusted… |
| D-204 | Email | P7 | Provider file sink (dev) and SMTP by stdlib smtplib in a 4-thread pool, TLS verified; aiosmtpd… |
| D-205 | Delivery semantics | P7 | accepted is not delivered. Unknown outcome is retried only on free or idempotent channels… |
| D-206 | SMS and WhatsApp | P10 | PROVIDER-DEPENDENT(P10). SPI plus a sandbox adapter that records not_configured and never a… |
| D-207 | Escalation and cooldown | P7 | Escalation row is its own queue with steps snapshotted at start; ack, resolve or… |
| D-208 | Alert timing | P7 | Alerts go out at event creation without waiting for evidence; UI updates when the snapshot is… |
| D-209 | Reports and uptime | P7 | events_summary, camera_uptime, ai_activity, usage from camera_daily_stats; export via… |
| D-210 | Page registry | P1 | page.meta.ts per route (permission, scope, operationIds, phase, core, nav) generates nav… |
| D-211 | Status freshness in UI | P4 | Any status older than 60 s by server clock without a continuous SSE connection renders Unknown… |
| D-212 | Onboarding | P2-P3 | GET /onboarding/state (site.read, P2) is computed from data with FE step list and block codes… |
| D-213 | Live grid | P4 | 16 tiles max; 9 at deviceMemory <= 8, 4 at <= 4; auto-reduce after 20 % dropped frames for 10… |
| D-214 | UI preferences and language | P1 | Theme, density, time display and last layout in localStorage; locale on identity.users. Locale… |
| D-215 | Realtime | P2 | SSE GET /realtime/stream with hints only. One tab (Web Lock leader) holds it, BroadcastChannel… |
| D-216 | Time display | P2 | UTC on the wire; rows show their site's time with offset; filters send half-open UTC ranges… |
| D-217 | API path map | P2 | Canonical: /me/notification-preferences, /push/subscriptions (P9), /exports, /company/closure… |
| D-218 | Admin path map | P2-P8 | /admin/v1/{subscription-changes,invoices,ai-workers,media-nodes,system/{health,errors,jobs},sup… |
| D-219 | Recording UI | P10 | /recordings is not shipped before P10 and needs the entitlement. Camera page always separates… |
| D-220 | HTTP conventions | P1 | RFC 9457 errors; 404 for foreign or out-of-scope ids; 422 invalid_reference for body refs; 409… |
| D-221 | Definer access matrix | P1 | backend/tests/isolation/expected_catalog.py DEFINER_ACCESS {function: [(table, command… |
| D-222 | Eraser principal | P1 helper, P7… | Erasure (evidence expiry, customer evidence delete, tenant purge) runs only in `worker --queue… |
| D-223 | Registration | P2 | POST /auth/register takes no password or display name. Password and display name are set at… |
| D-224 | Platform admin activation | P2 | Platform admins activate only through platform.admin_tokens (activate, totp_reset… |
| D-225 | Token typing and key purposes | P3-P8 | Every JWT/JWS has typ and aud: device dt+jwt aud edge; lease lease+jwt aud internal with… |
| D-226 | Secret responses and idempotency | P2 | Operations marked x-secret-response (pairing code, service-account secret, TOTP secret… |
| D-227 | Profile classes | P2 | Every operation carries x-profile create\|edit\|operate\|protect\|read. protect (disable or remove… |
| D-228 | Shared tenant objects | P5 | Writing or deleting a schedule or notification rule requires every current reference and… |
| D-229 | Edge replacement | P8 | P8 only. Code creation and confirm with replaces_edge_id need edge.pair + edge.revoke +… |
| D-230 | Reconnect backoff by cause | P4 | Destination transport failure: full jitter, base 1 s, cap 8 s, plus an immediate staggered 0-3… |
| D-231 | Ingest admission limits | P4, P9 | HAProxy per-IP 300 connections/10 s and 1,000 concurrent (config, sized max edges per site x… |
| D-232 | Hook service time | P4, P9 | Hook p50 <= 3 ms, p99 <= 10 ms (PC L1 <= 25 ms); alert > 25 ms; L4-A stop rule 10 ms… |
| D-233 | Recorder source redial guard | P4 | In LIVE the supervisor polls MediaMTX every 1 s and deletes any path not running (p99 <= 3 s… |
| D-234 | Bitrate guard | P4 | 60 s average kbps per stream. > 1.5x est_kbps for 5 min: update est_kbps… |
| D-235 | Uplink suitability | P5, P9 | P5-full onboarding runs a 10 s single TLS flow to the assigned ingest host; enabling… |
| D-236 | GOP-aware player | P4 | viewer-session create and renew return gop_ms. Join and renewal timeouts = max(8 s, gop_ms + 3… |
| D-237 | Production baseline before revenue | P10, P11a, P11b | P11a = staging + one-region production baseline (separate accounts, deploy with approvals and… |
| D-238 | Test status cap | P0 | max_status.py: simulated[] non-empty caps the result at PASS-SIMULATED; no per-row exception… |
| D-239 | Module release path | P6 | WP 6.5b (P6 core) produces the dev/sealed/negative manifest, labels (by agent B, who runs no… |

## 21. Execution method after approval

1. **Repository.**
   - `git init` in `D:\AI Vision`, with an initial empty commit on `main`, then branch `build/poc-phases-0-8`.
   - One commit plus a local tag per gate.
   - Commit messages end with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
   - Nothing is pushed.
2. **Full design annexes (WP 0.2, before anything else).** Generated verbatim from the design outputs and committed:
   - `docs/delivery/GAP_MATRIX.md`: every field of all 273 rows.
   - `DECISIONS_LOG.md`: 239 decisions with rationale, vocabularies, timings and aliases.
   - `DB_SCHEMA.md`: 144 tables with columns, keys, RLS and erasure, retention and rules.
   - `contracts/api_catalogue.yaml` and `API_SPECIFICATION.md`: 341 operations.
   - `PHASES.md`: all 15+ fields per phase.
   - `WORKPACKAGES.md`, `gates.yaml`, `ACCEPTANCE_MATRIX.md`, `RISK_REGISTER.md`, `EXTERNAL_NEEDS.md`.
   - `REVIEW_LOG.md`: 64 findings, 69 resolutions, 128 corrections, 18 open items.
   - The area narratives as the first drafts of the brief-B documents.

   **Then I pause and send you the files to review.** Downloads and coding start only after you confirm.
3. **Toolchain.** Download Table A into `.tools`, verifying each SHA-256, then run `scripts\aiv.ps1 doctor`.
4. **Spikes.** P0-1…P0-8, one at a time under the heavy lock. Each spike produces a JSON result and an ADR. A failed spike records its fallback by ADR, never by a silent change.
5. **Phases, core-first** (section 16). For each phase:
   1. Contract commit.
   2. Work packages with non-overlapping owned paths, at most 3 agents at once because of RAM.
   3. Adversarial review workflow, then fixes.
   4. Gate tests, run by me.
   5. Phase report `docs/phases/phase-N.md`, plus PROJECT_STATUS and CHANGELOG updates.
   6. Commit and tag.
6. **Guards.**
   - Every heavy command goes through `aiv heavy`: lock plus RAM guard.
   - A red isolation test blocks every commit.
   - G4-core still red after two fix rounds stops all later phases.
   - `WORKPACKAGES.md` records progress so any new session can resume. This build will span several sessions.
7. **Owner pauses.** I will ask you to:
   - close the browser before G4, G6 and Profiles B/C/D runs;
   - approve any destructive action;
   - approve any Table B download;
   - review at the G8 stop.

**Repository layout.** Each Python package has a unique import name (`aivision_*`).

```
contracts/ backend/ edge-connector/ ai-engine/ media/{agent,config}/ simulators/   (uv workspace, Python 3.13)
frontend/{apps/web, apps/admin, packages/{ui,api-client,player,zone-editor}}       (pnpm, Next 16.4.6, React 19.3, TS 7, Biome, Tailwind 4)
tests/{integration,acceptance,e2e_live,repo,load,fault}  scripts/aiv.ps1  infrastructure/{db,docker,compose,caddy,haproxy,monitoring}
docs/ (brief-B documents + adr/ phases/ evidence/ delivery/ capacity/ runbooks/)  .github/workflows/  .tools/ .local/ (git-ignored)
```

**Brand assets** are reused read-only from `D:\Technobren`:
- the logo, unmodified, on a light plate;
- the Inter, Manrope and JetBrains Mono woff2 fonts;
- the brand and ink tokens: `#ae3135` and `#3a3937`.

## 22. Verification (how you can check it)

1. `scripts\aiv.ps1 doctor`: toolchain versions and SHA-256 hashes.
2. `scripts\aiv.ps1 up A`, then open `https://app.localhost:8443`.
   - Register a company; the mailbox proof goes to the dev file sink.
   - Create sites and invite users.
   - `https://admin.localhost:8443` is the separate Super Admin, with TOTP.
3. `scripts\aiv.ps1 up B`: pair the Edge Connector, discover the mock NVR, select channels and watch live over WHEP. Revoke a user and the stream stops within 5 s.
4. `scripts\aiv.ps1 up C`: draw a zone and watch a real detection on a licensed clip become an event, a snapshot and an in-app alert.
5. `scripts\aiv.ps1 accept m1-sim`: runs the whole M1-SIM chain once and writes `docs/evidence/M1-SIM/result.json`, capped at PASS-SIMULATED.
6. `scripts\aiv.ps1 test isolation|media|e2e` and `scripts\aiv.ps1 accept`: write `docs/evidence/<row>/result.json` and regenerate the PROJECT_STATUS acceptance table.
7. Manual outage: stop the fault proxy. The dashboard must show offline within 65 s and then recover on its own.

## 23. Open items (owner, counsel or spike)

| Item | Why it matters | Owner | Decide by |
|---|---|---|---|
| Effect of jurisdiction status 'review' after signup (proposed default: flag only, visible in compliance summary; no manual approval gate) | Determines whether review countries can self-sign up and enable forwarding; no counsel input yet | Owner with counsel | Before P2 OpenAPI freeze (WP 2.1 contract) |
| Counsel: audit ip/ua kept inside the hash chain for 400 d after erasure; consent rows deleted at purge with acceptance only in audit; whether a legal_order suspension should restrict company-admin export | D-088 and D-222 erasure behaviour and D-227 export rule depend on log-law minimums (DPDP, CERT-In, GDPR) | Counsel via owner | Before G8-full (WP 8.2 merge) |
| Default pump and production media TLS mode (native forward with fingerprint vs MediaRelay) | Spike-decided per D-015/D-111; P0-6 and F-spikes not run yet | Lead architect (pump ADR) from agent C spike evidence | Loopback default at G4-core entry (WP 4.0); production mode at P8 (F18 with 8/16 streams) |
| Whether the loopback SourceGate becomes mandatory | Depends on F7 meeting non-running-path delete p99 <= 3 s with 8 channels on the minimum host | Lead architect from agent C F7 result | P4 entry gate (WP 4.0) |
| Object storage provider must support conditional PUT (If-None-Match:*) and x-amz-checksum-sha256, plus version deletion for replicas | D-155 and D-222 make these a hard prerequisite; failure blocks that provider | Owner (provider choice) with lead | Start of P9 before buckets are created |
| Cloud provider, region, accounts, domain/DNS, VM with public IPv4, second network | Needed for L3, M1-REAL, P11a | Owner | Start of P9 |
| Real recorders (DVR with coax, NVR with PoE, Hikvision-family, Dahua-family, generic ONVIF) and always-on Windows admin PC | M1-REAL, L2 rows, compatibility claims | Owner | Start of P9 (WP 9.0 smoke as soon as available after G4-core) |
| Extra downloads: 4 CC BY 4.0 clips (about 31 MB), yolox_nano/yolox_s, age, promtool, HAProxy, hadolint, Inno Setup; first-party yolox_tiny hash equality | AIM-09b, line_crossing availability, P8 tooling; until approved the related rows stay AWAITING-OWNER | Owner | Clips before WP 6.5b ends; tools before WP 8.6 |
| Ground-truth labeller (default: agent B, no inference access; label hash committed before inference; owner spot-check) | T-AI-38 requires labels before model output; owner may prefer to label personally | Owner | Start of WP 6.5b |
| Core scope time box: summed WP sizes for G0-core..G7-core vs owner's available time | CF-17: 86 tables, about 130 core operations and about 40 core packages may exceed the box; cuts follow the stated order, never from the safety list | Owner with ORC | Before P1 starts (after WP size columns are filled in WP 0.2) |
| Plans, limits, trial days, currencies, prices, refund and dunning policy; seller legal entity, invoice series, tax adviser | Production signup returns 503 until a plan is published; prices need L4-A/B unit costs | Owner | Plan shapes before P5-full; prices after L4-A/B in P9 |
| Supported RTT/loss envelope per region, and whether SRT or regional cells are pulled earlier | MED-21: TCP fails at >= 1 % loss at 250 ms for the default stream; only P9 data can decide | Lead architect | G9-core review (after T-MEDIA-19) |
| Viewer default evidence.read (D-029 stays 'no' unless reopened) | Changes role seed and event detail UI | Owner | Before P2 role seed freeze |
| Owner accepts that G8-full closes with AWAITING-CI/HARDWARE/CLOUD for rows that cannot run on this PC (Docker, CI, Windows service, DPAPI virtual account, real proxies) | Otherwise G8-full cannot close in this run | Owner | G8 owner review |
| Code-signing certificate (OV, cloud HSM), custody of 2 offline Ed25519 update keys (also roots for the revocation-key certificate per D-225), 2 backup-key custodians | P8 uses test keys only; production edge updates, revocation notices and backups need real custody | Owner | Before P9 pilot distribution |
| Default edge update policy (notify proposed), pilot tenant list, support policy (who, which countries, maximum minutes), escalation defaults | Seeds for P8 features | Owner | Before WP 8.1/8.3 |
| All legal texts (ToS, DPA, privacy, consent, signage, cross-border notice), retention caps, EU AI Act, BIPA, US state laws, UAE, Uganda; model weight and dataset lineage; codec patents | Drafts allow tests only; production enablement of evidence, AI and cross-border processing stays blocked | Counsel via owner | Before P11a production enablement |
| 500-camera cap per cameras-mode membership (D-023) and managed PostgreSQL minor/BYPASSRLS availability | Large-customer fit and managed DB choice | Owner (cap) / lead (DB) | Before P11a |
