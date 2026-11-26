# Edge Connector design

> **Status: DESIGN.** Generated on 2026-11-26 from the reviewed blueprint v2. Nothing described here is implemented or tested yet; every capability is PLANNED, SIMULATED-ONLY, HARDWARE-DEPENDENT, PROVIDER-DEPENDENT, CLOUD-DEPENDENT, DEFERRED or UNAVAILABLE until its named test passes.
> Phase(s): P3, P5, P8, P9. Where this document and [DECISIONS_LOG.md](DECISIONS_LOG.md) differ, the decision log wins (D-001).

## Contents

1. Design
2. Gap rows closed by this design
3. API operations
4. Data model
5. Acceptance rows
6. Decisions referenced

## 1. Design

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

## 2. Gap rows closed by this design (19)

Brief-B sections: 4, 6. Full matrix: [GAP_MATRIX.md](delivery/GAP_MATRIX.md).

#### EDGE-B4-1: DVR: analog coax cameras read through the network channel streams the DVR exposes

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P3 completion (WP 3.7 sim); P5 completion (UI); P9 (hardware)
- **Capability status:** SIMULATED-ONLY(P3); HARDWARE-DEPENDENT(P9)
- **Gap:** Analog inputs enumerated, but no input type, video-loss state or coax test procedure
- **Solution:** camera_channels.input_kind analog|ip; vendor video-loss status maps to stream_unavailable(video_loss), REC-VLOSS simulator; channel badge Analog/IP; TP-DVR 12-step procedure on a real DVR
- **Where (components, DB, API, UI):** edge recorders/*, status derivation, simulators; app.camera_channels.input_kind; POST /edge/v1/recorders/{id}/channels; /cameras/[id] badge
- **Acceptance tests:** AC-07, REC-04 (T-EDGE-45, T-EDGE-50)
- **External dependencies and risk:** Real DVR plus coax camera; some DVRs send a no-video image with valid bytes

#### EDGE-B4-2: NVR: Ethernet/PoE cameras, possibly isolated PoE network; test each recorder model

- **Status in first plan:** MISSING
- **Phase:** P5 completion (registry); P9 (validation)
- **Capability status:** HARDWARE-DEPENDENT(P9)
- **Gap:** No statement of PoE isolation behaviour, per-model test or rule against direct camera access
- **Solution:** Read only the NVR LAN interface, never route or bridge to PoE ports (target_policy); TP-NVR procedure stored per model in recorder_test_runs; registry poe_isolated flag; wizard help text
- **Where (components, DB, API, UI):** target_policy, compat registry; catalog.recorder_compatibility.poe_isolated, recorder_test_runs; /admin/v1/compatibility/{id}/test-runs
- **Acceptance tests:** REC-04, REC-03 (T-EDGE-51, T-EDGE-47)
- **External dependencies and risk:** Real NVR with PoE ports; some models cap proxied sub-streams or sessions

#### EDGE-B4-3: Standalone Wi-Fi camera integration is not first-release scope

- **Status in first plan:** COVERED
- **Phase:** P3 core (● core gate of this phase)
- **Capability status:** PLANNED(P3)
- **Gap:** Not stated as a product rule; an ONVIF camera could still connect as a 1-channel recorder
- **Solution:** Adapters require a recorder entity; wizard text says recorders only; no camera-direct flow; such a device shows as untested
- **Where (components, DB, API, UI):** edge recorders; recorder wizard copy
- **Acceptance tests:** REC-01 (T-EDGE-43)
- **External dependencies and risk:** None

#### EDGE-B6-1+B6-8: Setup App and Background Service as separate components; IPC, privileges, secure config

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P3 core (console UI, profile); P8 core and completion (launcher, ACL, services) (● core gate of this phase)
- **Capability status:** PLANNED(P3); HARDWARE-DEPENDENT(P9)
- **Gap:** Setup UI lived in the service with no launcher, operator ACL, updater split or protected build profile
- **Solution:** edge-setup.exe unprivileged launcher; Setup UI served by the service on 127.0.0.1 with 60 s code via named pipe (Administrators, operators.json); core as NT SERVICE virtual account; signed build_profile; ProgramData ACL check
- **Where (components, DB, API, UI):** edge host/, setup_ui/, setup_launcher/, updater/, config.py; local POST /api/session; Setup App pages
- **Acceptance tests:** EDG-01, EDG-09 (T-EDGE-28, T-EDGE-29, T-EDGE-62)
- **External dependencies and risk:** Admin PC or VM for service install; local administrators can always tamper

#### EDGE-B6-2+B6-3: Setup App: pair, discover, add, test, enumerate, select; diagnostics and service status

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P3 core (flows); P3 completion (console service page); P8 completion (service) (● core gate of this phase)
- **Capability status:** SIMULATED-ONLY(P3); HARDWARE-DEPENDENT(P9)
- **Gap:** Setup flows designed; no service state (account, start type, last exit, version, pointer) or restart verb
- **Solution:** Local flows kept: pair, discover, manual add, credentials entered locally, test, enumerate, select channels and profile; GET /api/service from host pipe and restart_core verb on the Welcome/Service page
- **Where (components, DB, API, UI):** edge setup_ui, host pipe; local /api/*, GET /api/service, POST /api/service/restart; /edge/v1/recorders*; Setup App
- **Acceptance tests:** AC-05, AC-08, EDG-09 (T-EDGE-29, T-EDGE-60, T-EDGE-28)
- **External dependencies and risk:** Admin PC for real service status

#### EDGE-B6-4: Setup App: configure forwarding and AI permissions

- **Status in first plan:** MISSING
- **Phase:** P5 completion (WP 5.6)
- **Capability status:** PLANNED(P5)
- **Gap:** Only a cloud-side forwarding switch existed; customer could not restrict at the edge
- **Solution:** Per-channel allow_forwarding and allow_ai held at edge, mirrored and enforced both sides (409 edge_policy_denied); policy_mode local or delegated chosen at pairing; until WP 5.6 only delegated is accepted
- **Where (components, DB, API, UI):** edge state, reconciler, cameras service, AI leases; app.camera_channels edge_allow_*, app.edge_devices.policy_mode; POST /edge/v1/recorders/{id}/channels
- **Acceptance tests:** CAM-03 (T-EDGE-40)
- **External dependencies and risk:** None; adds onboarding friction, so delegated mode is offered

#### EDGE-B6-5: Windows service: install, auto-start, continuous run, safe restart, automatic recovery

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P3 completion (console host); P8 completion; P9 (service proof)
- **Capability status:** SIMULATED-ONLY(P8); HARDWARE-DEPENDENT(P9)
- **Gap:** Scripts only; watchdog, sleep prevention, SCM recovery and reboot behaviour unspecified
- **Solution:** Delayed-auto service, SCM recovery 5/30/60 s, host watchdog (30 s silence restarts core), Job Object, ES_SYSTEM_REQUIRED, graceful stop 20 s; console supervisor stand-in before P8
- **Where (components, DB, API, UI):** edge host/, installer; Setup App Service page
- **Acceptance tests:** AC-03, EDG-10 (T-EDGE-61, T-EDGE-30)
- **External dependencies and risk:** Admin Windows VM or PC; failure flag takes effect only after next system start

#### EDGE-B6-6: Service: device auth, recorder connect, RTSP read, forward, heartbeat, commands, reconnect

- **Status in first plan:** COVERED
- **Phase:** P3 core; P4 core (● core gate of this phase)
- **Capability status:** SIMULATED-ONLY(P3); HARDWARE-DEPENDENT(P9)
- **Gap:** None in design; recorder redial lockout and audio handling added by review
- **Solution:** Kept; LIVE supervisor deletes non-running paths before the MediaMTX 5 s retry (D-233); FFmpeg strips audio to loopback ch_x_v; publish ticket 24 h in memory, never in argv; backoff by cause
- **Where (components, DB, API, UI):** edge core, control client, pump, recorders/supervisor; GET /edge/v1/ws, /edge/v1/desired
- **Acceptance tests:** AC-08, MED-01, EDG-08 (T-EDGE-60, T-EDGE-59b, T-EDGE-38)
- **External dependencies and risk:** None; F7 failure on the minimum host makes the loopback SourceGate mandatory

#### EDGE-B6-7+B6-21: Signed installer and official HTTPS distribution; chat apps only for a controlled pilot

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P3 (CapabilityNotice only); P8 completion (build, policy); P9 (signing)
- **Capability status:** PLANNED(P8); PROVIDER-DEPENDENT(P9)
- **Gap:** Scripts only; no unsigned-build policy, pilot expiry or download verification
- **Solution:** PyInstaller onedir + Inno Setup, every PE signed (OV SHA-256 + RFC 3161); unsigned builds refuse the production issuer; pilot builds expire in 30 d, tenant-limited, hash shown; production only from the dl host
- **Where (components, DB, API, UI):** packaging/, CI signing job; catalog.edge_releases channel, publisher; GET /api/v1/edge-installer (P8); Edge > Add connector download card
- **Acceptance tests:** EDG-05, EDG-10 (T-EDGE-56, T-EDGE-33)
- **External dependencies and risk:** OV code-signing certificate and dl host; SmartScreen reputation takes time even when signed

#### EDGE-B6-9+B6-10: Encrypted recorder credentials and credential rotation

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P3 core (store); P5 completion (sealed entry, rotation) (● core gate of this phase)
- **Capability status:** PLANNED(P3); HARDWARE-DEPENDENT(P9)
- **Gap:** DPAPI under virtual account unproven; new password replaced old before verification; DEK never rotated
- **Solution:** DPAPI store (LOCAL_MACHINE+entropy fallback by lab test); cloud keeps version and masked hint only; candidate verified by one canary before old is erased; DEK rewrap every 180 d; browser-sealed entry (P5)
- **Where (components, DB, API, UI):** edge identity/secret_store, recorders/auth_circuit; app.recorder_credentials (no secret); PUT /api/v1/recorders/{id}/credentials, GET /api/v1/edges/{id}/sealing-key
- **Acceptance tests:** EDG-01, EDG-02, EDG-10 (T-EDGE-25, T-EDGE-27, T-SEC-12, T-EDGE-26)
- **External dependencies and risk:** Admin PC for virtual-account DPAPI; DPAPI loss means passwords are re-entered

#### EDGE-B6-11+B6-12: Device identity, pairing expiry and device key rotation

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P3 core (identity, expiry); P8 completion (rotation) (● core gate of this phase)
- **Capability status:** PLANNED(P3); PLANNED(P8)
- **Gap:** Identity and expiry designed; key rotation was cut by the critic
- **Solution:** Two P-256 keys, dt+jwt device token via private_key_jwt; pairing code 15 min, single use, burn at 5, 6-digit match; key rotation every 180 d or on demand with dual proof and 24 h retiring overlap
- **Where (components, DB, API, UI):** edge identity/keys, pairing; app.edge_device_keys, edge_pairing_tokens; /edge/v1/pairing/{start,prove,poll}, /edge/v1/keys/rotate
- **Acceptance tests:** AC-04, EDG-03 (T-EDGE-21, T-SEC-11, T-EDGE-22)
- **External dependencies and risk:** None; a stolen old key inside the overlap is covered by revoke

#### EDGE-B6-13+B1/B6: Re-pair, hardware replacement and recorder reassignment between edges

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P5 completion (reassign); P8 completion (replacement)
- **Capability status:** PLANNED(P5); PLANNED(P8)
- **Gap:** Re-pair wiped state; camera identity, recorder ownership transfer and replacement permissions undefined
- **Solution:** Before P8: revoke + new pairing + reassign (epoch+1, credentials superseded, 409 recorder_owned_by_other_edge). P8: replaces_edge_id needs edge.pair, edge.revoke, recorder.manage, re-auth, typed name; old revoked after verify
- **Where (components, DB, API, UI):** pairing, recorders service; app.recorders.edge_device_id NULL, edge_pairing_tokens; /api/v1/recorders/{id}/reassign, /api/v1/sites/{id}/edge-pairing-codes
- **Acceptance tests:** EDG-06 (T-EDGE-23, T-EDGE-41, T-EDGE-42)
- **External dependencies and risk:** None; credentials must be re-entered; epoch blocks double publish

#### EDGE-B6-14: Device revocation and local wipe

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P3 core (notice); P4 core (media kick) (● core gate of this phase)
- **Capability status:** PLANNED(P3); PLANNED(P4)
- **Gap:** A forged 401 or 4403 (e.g. from an inspecting proxy) could wipe a site
- **Solution:** Crypto-erase only on rev+jws RevocationNotice bound to device_id and jkt (key certified by an offline update key) or local unpair; bare 401/4403 only stops streams; revoke calls MediaRevocation, kick <= 5 s
- **Where (components, DB, API, UI):** edge control client, backend revoke; app.edge_devices revoked_*, media.revocations; POST /api/v1/edges/{id}/revoke; Revoke dialog
- **Acceptance tests:** AC-19, ISO-09 (T-EDGE-24, T-SEC-15, T-SEC-07)
- **External dependencies and risk:** None; an offline edge wipes only at next contact

#### EDGE-B6-15: Upload bandwidth test and network diagnostics

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P5 completion (ingest check); P8 completion (bandwidth test)
- **Capability status:** PLANNED(P8); CLOUD-DEPENDENT(P9)
- **Gap:** Bandwidth command cut; no channel budget, cap handling or region caveat
- **Solution:** edge.bandwidth_test: two POSTs sharing test_id, 10 s or 25 MB, once per 10 min, p50/p10/RTT inflation, channel formula, states it measures the API region; plus the P5 single-flow ingest check (D-235)
- **Where (components, DB, API, UI):** edge diagnostics/bandwidth; app.edge_diagnostics kind=bandwidth; POST /edge/v1/bandwidth-sink; Edge detail 'about N channels'
- **Acceptance tests:** NET-02 (T-EDGE-20)
- **External dependencies and risk:** Real uplink for L3; measures the API region, not the ingest node, until P11b

#### EDGE-B6-16: Multiple recorders and channels per edge with limits

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P3-P4 completion; P9 (scale)
- **Capability status:** PLANNED(P4); HARDWARE-DEPENDENT(P9)
- **Gap:** Per-stream supervisors existed; no host tiers, per-recorder session budget or isolation
- **Solution:** 8 recorders; 8/16/32 streams by host tier (default 16); session_budget 4 while unmeasured, +1 per clean 10 min run, cap 8; per-recorder breaker; admission by priority then age; all estimates until measured
- **Where (components, DB, API, UI):** edge recorders/manager, supervisor, entitlements; app.recorders.session_budget; desired.settings.max_streams; Edge detail capacity bar
- **Acceptance tests:** EDG-08 (T-EDGE-38, T-EDGE-39)
- **External dependencies and risk:** Bigger PC and real recorders; numbers are estimates until measured

#### EDGE-B6-17+B6-18: Edge-cloud version compatibility, signed updates and rollback

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P3 core (negotiate); P8 core (transcripts); P8 completion (updates); P9 (signing) (● core gate of this phase)
- **Capability status:** PLANNED(P3); SIMULATED-ONLY(P8); PROVIDER-DEPENDENT(P9)
- **Gap:** N/N-1 rule only; A/B runtime, promotion, admin release API and privileged updater were cut
- **Solution:** Cloud accepts N and N-1 (180 d notice), frozen bootstrap API, update_only mode, golden transcripts; Ed25519-signed manifest, A/B pointer, health gate, rollback keeps live state.db (additive N/N-1 migrations)
- **Where (components, DB, API, UI):** contracts, gateway, update/, updater/; catalog.edge_releases, edge_devices.proto_version; GET /edge/v1/updates/manifest, /admin/v1/edge-releases
- **Acceptance tests:** EDG-04, EDG-05 (T-EDGE-34, T-EDGE-35, T-EDGE-31, T-EDGE-32)
- **External dependencies and risk:** Offline Ed25519 key custody and signing certificate; a bad updater release needs installer rerun

#### EDGE-B6-19: Structured edge logging

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P3 completion
- **Capability status:** PLANNED(P3)
- **Gap:** Redaction designed; rotation, Event Log ids, field schema and upload consent missing
- **Solution:** JSON-lines schema, 10 MB x 10 files, 14 d, Windows Event Log ids 1000-1099, redaction property test; bundle uploaded only on command or customer click
- **Where (components, DB, API, UI):** edge logs/; app.edge_log_bundles; PUT /edge/v1/log-bundles/{command_id}, GET /api/v1/edges/{id}/logs; Logs page
- **Acceptance tests:** EDG-09 (T-EDGE-37)
- **External dependencies and risk:** None material

#### EDGE-B6-20: Customer-controlled uninstall

- **Status in first plan:** MISSING
- **Phase:** P8 completion; P9 (install proof)
- **Capability status:** PLANNED(P8); HARDWARE-DEPENDENT(P9)
- **Gap:** No uninstall, deregister or keep/wipe choice
- **Solution:** Offline-safe uninstaller with keep/wipe choice, crypto-erase DEK first, deregister, remove firewall rules and services; offline removal shows offline until an admin retires it
- **Where (components, DB, API, UI):** installer.iss, cli unpair; app.edge_devices status retired, retired_reason; POST /edge/v1/device/deregister; Edge list 'Removed locally'
- **Acceptance tests:** EDG-09 (T-EDGE-36)
- **External dependencies and risk:** Admin VM for install and uninstall proof

#### EDGE-B6-22: Linux edge support as a planned capability

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P8 completion (unit tests); P9 (install)
- **Capability status:** PLANNED(P8); HARDWARE-DEPENDENT(P9)
- **Gap:** Unit tests and keyfile only; no service unit, package or credential store
- **Solution:** Hardened systemd unit, .deb, LoadCredentialEncrypted, netlink watcher, same update manifest with os=linux; download card shows Planned
- **Where (components, DB, API, UI):** edge platform/linux, packaging/linux; app.edge_devices.os; same edge APIs; download card
- **Acceptance tests:** EDG-10 (T-EDGE-53)
- **External dependencies and risk:** Linux box or CI; two platforms double the support load

## 3. API operations (33)

Areas: edge-api, edges. ● = core. Full fields are in [API_SPECIFICATION.md](API_SPECIFICATION.md).

| Operation | Permission | Phase | Core | Summary |
|---|---|---|---|---|
| `POST /edge/v1/bandwidth-sink` | @device | P8 |  | Discarding upload sink, <= 25 MB per test |
| `GET /edge/v1/desired` | @device | P3 | ● | Desired state when > 200 KiB |
| `POST /edge/v1/device/deregister` | @device | P8 |  | Local unpair or uninstall (frozen) |
| `GET /edge/v1/jwks` | @device | P8 |  | Issuer keys as JWS by the revocation key; its 120 d cert is signed by a pinned offline update key (added, frozen) |
| `POST /edge/v1/keys/rotate` | @device (old key) | P8 |  | Rotate sign and enc keys (frozen) |
| `PUT /edge/v1/log-bundles/{command_id}` | @device | P3 |  | Upload redacted logs for a command |
| `GET /edge/v1/net/probe` | @public | P3 |  | Reachability, captive portal, clock (frozen) |
| `POST /edge/v1/oauth/token` | private_key_jwt | P3 | ● | Device token (frozen); scope=update claim inside the signed assertion for update_only mode |
| `POST /edge/v1/pairing/poll` | ES256 proof | P3 | ● | Wait for confirmation (frozen) |
| `POST /edge/v1/pairing/prove` | ES256 proof | P3 | ● | Proof of possession (frozen) |
| `POST /edge/v1/pairing/start` | pairing code | P3 | ● | Claim code, register public keys (frozen); only policy_mode=delegated accepted until WP 5.6 |
| `POST /edge/v1/recorders` | @device | P3 | ● | Register or refresh by device_uid, no secrets |
| `POST /edge/v1/recorders/{recorder_id}/address` | @device | P5 |  | Report moved recorder |
| `POST /edge/v1/recorders/{recorder_id}/channels` | @device | P3 | ● | Inventory (policy mirror P5) |
| `POST /edge/v1/recorders/{recorder_id}/register` | @device | P3 | ● | Create cameras, forwarding off |
| `GET /edge/v1/updates/manifest` | @device (scope=update allowed) | P8 |  | Signed manifest; works below min proto and in update_only mode (frozen) |
| `GET /edge/v1/ws` | @device | P3 | ● | Control WebSocket edge.v1.json |
| `GET /api/v1/edge-installer` | edge.pair | P8 |  | Download metadata from catalog.edge_releases; P3 shows CapabilityNotice instead |
| `GET /api/v1/edge-pairings` | edge.pair | P3 | ● | Open and recent pairings |
| `GET /api/v1/edge-pairings/{pairing_id}` | edge.pair | P3 | ● | Claim detail for confirmation |
| `POST /api/v1/edge-pairings/{pairing_id}/confirm` | edge.pair (replacement: + edge.revoke + recorder.manage) | P3 | ● | Confirm with 6-digit code; P8 replacement moves recorders as pending_verification, old edge revoked after >= 1 verified recorder |
| `POST /api/v1/edge-pairings/{pairing_id}/{reject\|cancel}` | edge.pair | P3 | ● | Reject or cancel |
| `GET /api/v1/edges` | edge.read | P3 | ● | List with derived status |
| `GET,PATCH /api/v1/edges/{edge_id}` | edge.read \| edge.manage | P3 | ● | Detail; rename (update policy P8) |
| `GET,POST /api/v1/edges/{edge_id}/commands` | edge.read \| by type: recorder.manage, edge.restart, edge.diagnose, edge.logs, edge.manage | P3 | ● | Only entry for edge-level commands (see command table) |
| `GET /api/v1/edges/{edge_id}/commands/{command_id}` | edge.read | P3 | ● | Command state and result |
| `GET /api/v1/edges/{edge_id}/diagnostics` | edge.read | P3 |  | List reports (full, network, recorder, compat, bandwidth) |
| `GET /api/v1/edges/{edge_id}/diagnostics/{diagnostic_id}` | edge.read | P3 |  | One report; compat report is redacted |
| `GET /api/v1/edges/{edge_id}/logs` | edge.logs | P3 |  | Uploaded log bundles |
| `POST /api/v1/edges/{edge_id}/logs/{bundle_id}/access` | edge.logs | P3 |  | Signed URL for a bundle |
| `POST /api/v1/edges/{edge_id}/revoke` | edge.revoke | P3 | ● | Revoke, kick media, send signed notice [x-profile protect] |
| `GET /api/v1/edges/{edge_id}/sealing-key` | recorder.credentials | P5 |  | Public key to seal credentials |
| `POST /api/v1/sites/{site_id}/edge-pairing-codes` | edge.pair (P8 replacement: + edge.revoke + recorder.manage) | P3 | ● | Create code; replacement only from P8 (D-229) |

## 4. Data model (10 tables)

Full columns, keys and policies are in [DATABASE_SCHEMA.md](DATABASE_SCHEMA.md).

| Table | Migration | Phase | Purpose | RLS / erasure |
|---|---|---|---|---|
| `app.edge_commands` | 0007; 0014; 0022 | P3 core | Sequenced commands to the edge | T+D +E |
| `app.edge_device_keys` | 0007; 0022 | P3 core; rotation P8 | Device sign and encrypt public keys | T+D +E |
| `app.edge_devices` | 0007; 0022 | P3 core; update and retire P8 | Edge connector identity | TP(column list)+D +E |
| `app.edge_diagnostics` | 0007; 0022 | P3 core; coded reports P8 | Diagnostic, bandwidth and unsupported-model reports | T+D(SELECT, platform.support_open_ref 0019) +E |
| `app.edge_log_bundles` | 0007 | P3 core | On-demand redacted log uploads | T+D(SELECT, platform.support_open_ref 0019) +E |
| `app.edge_pairing_tokens` | 0007; 0022 | P3 core; replacement P8 | Pairing code lifecycle | T+D +E |
| `app.edge_sessions` | 0007 | P3 core | Current control connection per device | TP(no remote_ip)+D +E |
| `app.edge_state` | 0007 | P3 core | Desired and reported state (no secrets, no tickets) | T +E |
| `catalog.edge_releases` | 0022 | P8 completion | Signed edge releases and root trust bundles, channels and cohorts | G (platform write) |
| `platform.replay_ledger` | 0021 | P8 completion | Erasures and security-state changes replayed by the restore gate before readiness | P+D (appended by definers in the action transaction; copied to object storage); erasure retain |

## 5. Acceptance rows (10)

| Id | Title | Phase | Level | Here (stand-in) | Best status here | Pass criterion | Evidence artefact | Covers |
|---|---|---|---|---|---|---|---|---|
| EDG-01 | Local secrets, Setup UI gate, production profile lock | P3 core; profile lock P8 | L1 security | yes. Stand-in: current-user DPAPI | PASS-LOCAL | Canary password absent from state bytes, command lines, env, logs; bad Host, Origin, Sec-Fetch-Site, content type or missing bearer refused; secrets write-only; prod build ignores or refuses AIV_EDGE_* redirects, CA and insecure flags; loose ACL refuses start | byte scan report | T-EDGE-25, T-EDGE-29, T-EDGE-62; B6, B19 |
| EDG-02 | Cloud never holds recorder passwords; sealed entry and rotation | P3 core scan; P5 completion | L1 security, e2e | yes. Stand-in: mock NVR | PASS-LOCAL | Canary absent from tables, logs, bundles, pg_dump and WAL; dashboard body has envelope fields only and plaintext never in network, cache, storage, DOM; shared vectors pass; stale version 409; blob scrubbed after ack; good candidate promotes with drop <=5 s, bad one keeps old and counts one failure | scan report, HAR | T-SEC-12, T-FE-12, T-EDGE-27; B6, B19.8 |
| EDG-03 | Device key rotation with crash points | P8 completion | L1 security | yes. No stand-in | PASS-LOCAL | Kill at each of 5 steps: device still authenticates; old key refused after first new token; forged proof rejected; blob sealed to old encryption kid opens for 24 h | crash log | T-EDGE-22; B6, B19 |
| EDG-04 | Protocol transcripts and update-only mode | P3 core; 4426 P8 | L1 contract | yes. No stand-in | PASS-LOCAL | Stored transcripts of N and N-1 replay against the gateway; bootstrap endpoints unchanged; old proto closes 4426, token and updates still work, edge shows 'Update required' | golden transcripts | T-EDGE-34, T-EDGE-35; B6 |
| EDG-05 | Signed update, A/B rollback, distribution rules | P8 completion; P9 | L1 security; L2 | partial. Stand-in: test Ed25519 key, console host | PASS-SIMULATED | Bad signature, unknown key, expired, seq regress, size/hash mismatch, zip-slip, TOCTOU, wrong OS refused; healthy build promotes after 10 min and >=90 % of desired-enabled streams whose recorder answers unauthenticated OPTIONS back in 5 min; crash loop or failed hello reverts <=12 min keeping the live state.db (N-1 opens N's file); otherwise inconclusive, retried next window, max 3; no key rotation or credential promotion during a trial; expired pilot refuses; pilot hidden from others; unsigned build refuses production issuer; trust_bundle releases verified like binaries | attack corpus report | T-EDGE-31, T-EDGE-32, T-EDGE-56, T-SCL-29; B6 |
| EDG-06 | Replace connector, reassign recorder, second edge | P5 completion (reassign, second edge); P8 completion (replacement, D-229) | L1 integration | yes. Stand-in: two connectors, mock NVR | PASS-SIMULATED | Replacement (P8) needs edge.pair + edge.revoke + recorder.manage, re-auth and the typed old edge name; recorders move as pending_verification keeping camera ids and AI config; old device revoked (signed notice) only after the new edge verifies credentials on >= 1 recorder; company admins notified; before P8 replacement = revoke + new pairing + reassign. Reassign: epoch bump blocks old publisher, credentials superseded, cross-site 422, audit from/to; same recorder from another edge 409, no duplicate row, no other-tenant data | audit rows | T-EDGE-23, T-EDGE-41, T-EDGE-42; B1, B6 |
| EDG-07 | Recorder address change, spoof, IP swap | P5 completion; P9 | L1 security | yes. Stand-in: mock 127.0.0.77 to .78, decoy, fake neighbour provider (MAC part unit/simulated) | PASS-SIMULATED | Strong evidence adopted <=90 s with one canary and same ids; confirm mode leaves pending_host; decoy with wrong EPR/MAC sees 0 exchanges, wrong serial 1 Digest, never Basic; two recorders swapping IPs both re-adopted with no credential to the wrong uid; MAC evidence through a fake neighbour provider (unit/simulated), real move in TP-NVR step 10 (P9) | decoy log | T-EDGE-05, T-EDGE-06, T-EDGE-07; B5 DHCP |
| EDG-08 | Many recorders, session budget, 453 | P4 core; scale P9 | L1; L2 | partial. Stand-in: 2 mocks x 2 streams | PASS-SIMULATED; larger run AWAITING-HARDWARE | Auth lock on recorder A leaves B streaming; session_budget 4 while unmeasured, +1 after each clean 10 min run without 453, cap 8, never exceeded; 453 gives REC-SESS, 300 s backoff, other channels live; F7/T-EDGE-38: 8 channels on one mock with password change, reboot and a different device on the same IP give <= 1 credentialed attempt (redial guard D-233); 8 recorders x 16 streams on a larger PC in P9 | timeline JSON | T-EDGE-38, T-EDGE-39, F7; B4, B6 |
| EDG-09 | Setup launcher, uninstall, logging | P3 logs core; P8 | L1; L2 | partial. Stand-in: SID impersonation stub; VM later | PARTIAL; AWAITING-HARDWARE | Non-operator SID denied, code single use 60 s, no token in argv; unpair/deregister erases DEK first, works offline, recorder untouched; VM: no service, rule, file left; log corpus never leaks, size/age caps hold, bundle <=5 MB, upload only by command or click | log property report | T-EDGE-28, T-EDGE-36, T-EDGE-37; B6 |
| EDG-10 | Windows service, DPAPI, signed installer, Linux | P8 unit; P9 | L2 | no. Linux unit tests only | AWAITING-HARDWARE (Linux unit PARTIAL) | Admin PC: silent install, auto-start <=3 min after reboot before login, kill recovers <=15 s, streams resume; DPAPI under virtual account survives reboot, upgrade, machine-password change, domain join or ADR fallback; WinVerifyTrust ok on clean Win10/11, SmartScreen recorded, wrong publisher or stripped signature refused; uninstall wipes by choice; Linux systemd install, reboot, decrypt | operator run.json, event log | T-EDGE-26, T-EDGE-30, T-EDGE-33, T-EDGE-53, T-SCL-28, T-SCL-30; B6 |

## Decisions referenced in this document

Full text from the decision log, which is authoritative.

- **D-001 Precedence** (P0): Order: owner brief B, lead rulings L1-L17, this log, area annexes, critic section 6, earlier designs, research, original plan. Where an annex, table, endpoint list or test text differs from this log, this log wins; use the alias list. *Why:* One source of truth for the merge. *Replaces:* All area decision lists as separate authorities.
- **D-045 Local recording safety** (P3): Recorder adapters are read-only; a repo test fails on any recorder write or record-control call. No billing, suspension or revocation state changes local DVR/NVR recording. Edge text: 'Your recorder keeps recording.' *Why:* Makes brief B 9 and 17 promises structural. *Replaces:* from saas-D10.
- **D-114 Edge Setup App** (P3, P8): edge-setup.exe is an unprivileged launcher without secrets; the Setup UI is served by the service on 127.0.0.1; 60 s code from a named pipe limited to Administrators and operators.json SIDs. No separate privileged UI process. *Why:* Meets two-component brief without duplicate secret handling. *Replaces:* Closes edge-C5; from edge-D6.
- **D-116 Edge updates** (P8): Signed manifest verify, A/B pointer, health gate and rollback are P8 completion, unit and integration tested with a test key. Admin /edge-releases and the version tab button ship in P8. Signing certificate is PROVIDER-DEPENDENT(P9). state.db migrations are additive within N and N-1 (CI opens N's file with N-1); rollback keeps the live file and never restores the backup automatically. identity.rotate_key and credential promotion are refused during a trial. Gate denominator = desired-enabled streams whose recorder answers unauthenticated OPTIONS. A seq is marked bad only on a crash loop or failed hello; otherwise inconclusive, retried next window, max 3. *Why:* Brief B 6; L13. *Replaces:* Closes edge-C1; from edge-D8; reverses critic section 5 update cut and M15 releases cut.
- **D-118 Revoke and wipe** (P3): Crypto-erase only on a signed RevocationNotice bound to device_id and jkt, or on local unpair or uninstall. A bare 401 or 4403 only stops streams. Kick and denylist timings unchanged. *Why:* Wipe on 4403 is a remote-destroy primitive. *Replaces:* Closes edge-C4; from edge-D11.
- **D-119 Device key rotation** (P8): Every 180 d or on demand; edge-initiated with proof by old and new key; old key retiring 24 h. Re-pair is the fallback only. *Why:* Crash-safe; brief B credential rotation. *Replaces:* from edge-D10; replaces 're-pair replaces rotation' and 2 y.
- **D-120 Recorder credential rotation** (P5): New version is candidate; one canary verifies it before the old one is erased; a failure keeps the old one and counts in the lockout budget. *Why:* Avoids outage and lockout on typos. *Replaces:* from edge-D12.
- **D-123 Local edge permissions** (P3-P6): Per-channel allow_forwarding and allow_ai are held at the edge, mirrored to cloud and enforced on both sides; forwarding enable and AI lease claim return 409 edge_policy_denied. Mode local or delegated is chosen at pairing with no default. Until WP 5.6 merges, pairing accepts only policy_mode=delegated, Setup UI does not offer local, and edge_allow_* is ignored in delegated mode. *Why:* Brief B 6 customer control. *Replaces:* Closes edge-C9; from edge-D15; extends H16.
- **D-126 Unsupported model reports** (P5): edge_diagnostics kind=compat, downloadable or attached to a support ticket on explicit click; no host, user or secret; serial hashed. No new table. *Why:* Reuse existing entities. *Replaces:* from edge-D18.
- **D-127 Edge protocol versions** (P3, P8): Cloud accepts N and N-1 with 180 d notice; bootstrap endpoints (pairing, token, updates, keys, deregister) are frozen; older edges get update-only mode (4426). Golden transcripts replay in CI. *Why:* Old edges must always update or leave. *Replaces:* from edge-D19.
- **D-128 Distribution** (P8-P9): Pilot builds expire in 30 d and are tenant-limited; chat apps may carry the link or file and Setup shows its hash. Production only from dl host, signed; unsigned builds refuse the production issuer. *Why:* Brief B distribution rule enforced. *Replaces:* from edge-D20.
- **D-129 Edge limits** (P3): 8 recorders; 8/16/32 streams by host tier, default max_streams 16; per recorder session_budget = 4 while max_sessions_observed is NULL, +1 after each clean 10 min run without 453, cap 8; editable by recorder.manage with a warning. All estimates until measured. *Why:* Protects recorder and uplink. *Replaces:* from edge-D21.
- **D-130 Bandwidth test** (P8, P11b): POST /edge/v1/bandwidth-sink, P8, <= 25 MB, one test per 10 min. Result states it measures the API region and shows '>= value' when capped. Sink moves beside each ingest region in P11b. *Why:* Honest label. *Replaces:* Closes edge-C7.
- **D-132 M1-SIM credentials** (P3, P5): M1-SIM and M1-REAL enter recorder passwords in the edge Setup UI. Dashboard entry sealed in the browser (ECIES P-256) is P5 completion. Cloud stores version and masked hint only, never plaintext or sealed blob after ack. *Why:* Same security, shorter path. *Replaces:* from scale-D10; keeps H11, M17.
- **D-134 Pairing and device token** (P3): /edge/v1/pairing/{start,prove,poll}; 15 min code, single use, burn at 5; two P-256 keys; 6-digit match typed in dashboard, 3 wrong = rejected. Token by private_key_jwt, 600 s. *Why:* Critic section 6 kept. *Replaces:* B /pair/* paths.
- **D-225 Token typing and key purposes** (P3-P8): Every JWT/JWS has typ and aud: device dt+jwt aud edge; lease lease+jwt aud internal with purpose ai|frame|clip, sub=service_account_id, fence or job id; media mt+jwt aud media; manifest; probe; RevocationNotice rev+jws. Verifiers require typ, aud, purpose = route and sub = authenticated account. Keyring purposes device_token, lease, media_ticket, manifest, probe, revocation; each process loads only the purposes it signs. The revocation key certificate (120 d validity, 90 d rotation) is signed by one of the 2 pinned offline Ed25519 update keys; online keys cannot extend the chain. *Why:* Blocks cross-type replay; online keys cannot extend wipe authority. *Replaces:* Closes SEC-R13; folds the RevocationNotice key overlap.
- **D-229 Edge replacement** (P8): P8 only. Code creation and confirm with replaces_edge_id need edge.pair + edge.revoke + recorder.manage, [R] and the typed old edge name. Recorders move as pending_verification; the old device is revoked (signed notice) only after the new edge verifies credentials on >= 1 recorder; company admins notified. Before P8: revoke, new pairing, reassign. *Why:* Replacement must not bypass revoke, recorder.manage and step-up. *Replaces:* Closes SEC-R09; replaces_edge_id in the P5 API.
- **D-233 Recorder source redial guard** (P4): In LIVE the supervisor polls MediaMTX every 1 s and deletes any path not running (p99 <= 3 s, before the 5 s source retry). If one path of a recorder drops, its other non-running paths are dropped in the same batch, then 1 unauthenticated identity check and 1 canary. F7 gate: 8 channels, <= 1 credentialed attempt. If F7 fails on the minimum host, a loopback SourceGate refusing ungranted redials becomes mandatory. *Why:* MediaMTX source auto-retry can lock out a recorder. *Replaces:* Closes review MED-02.
- **D-235 Uplink suitability** (P5, P9): P5-full onboarding runs a 10 s single TLS flow to the assigned ingest host; enabling forwarding returns 409 uplink_insufficient (overridable, audited) when single-flow p10 < 1.5x stream kbps, with fix text to lower the recorder sub-stream bitrate. A supported RTT/loss envelope per region is published after P9. *Why:* Long-haul customers need a remedy before P11b. *Replaces:* Closes review MED-21; SRT move to P10 rejected.
