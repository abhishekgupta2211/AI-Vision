# Networking architecture

> **Status: DESIGN.** Generated on 2026-11-26 from the reviewed blueprint v2. Nothing described here is implemented or tested yet; every capability is PLANNED, SIMULATED-ONLY, HARDWARE-DEPENDENT, PROVIDER-DEPENDENT, CLOUD-DEPENDENT, DEFERRED or UNAVAILABLE until its named test passes.
> Phase(s): P3, P8, P9. Where this document and [DECISIONS_LOG.md](DECISIONS_LOG.md) differ, the decision log wins (D-001).

## Contents

1. Design
2. Gap rows closed by this design
3. API operations
4. Data model
5. Acceptance rows
6. Decisions referenced

## 1. Design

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

### Development ports (all configurable)

Dev, loopback unless noted, all env configurable. PostgreSQL AIV_PG_PORT 15432; API+gateway AIV_API_PORT 8000; internal AIV_INTERNAL_PORT 8001 (never routed by Caddy); platform AIV_PLATFORM_PORT 8010; media agent AIV_MEDIA_AGENT_PORT 8020; AI health AIV_AI_PORT 8030; web AIV_WEB_PORT 3100; admin AIV_ADMIN_PORT 3101; Caddy AIV_HTTPS_PORT 8443 (app, admin, media, api .localhost; binds 127.0.0.1 and ::1; h1 h2). Cloud MediaMTX AIV_MTX_*: RTSP private 8554, RTSPS 8322, HLS 8887, WHEP 8889, ICE udp+tcp 8189, API 9997, metrics 9998, playback 9996. Edge MediaMTX AIV_EDGE_MTX_*: API 19997, RTSP 18554, metrics 19998. Edge Setup UI AIV_EDGE_UI_PORT 18180 (0 = auto in service mode); MediaRelay one ephemeral 127.0.0.1 port per stream. Mock NVR AIV_MOCK_*: facade 127.0.0.77:10554, inner MediaMTX 10555, API 29997, ISAPI 18080, Dahua 18081, WSD udp 13702 (3702 optional). Fault proxy AIV_FAULT_*: control 18900, media 18322, API 18443. Production inbound: 443/tcp (HAProxy SNI passthrough with PROXY protocol: app, api, admin, media, ingest, dl), 80/tcp ACME, 8189 udp+tcp ICE, 22 from admin IPs; SRT 8890 closed. Edge outbound: TCP 443 only (plus site DNS/NTP and LAN recorder ports).

## 2. Gap rows closed by this design (11)

Brief-B sections: 5. Full matrix: [GAP_MATRIX.md](delivery/GAP_MATRIX.md).

#### EDGE-B5-1+B5-4: Private LAN addressing, NAT, outbound-only edge; no port forwarding; cloud never dials NVR

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P3 core; P9 (NAT at L3) (● core gate of this phase)
- **Capability status:** PLANNED(P3); CLOUD-DEPENDENT(P9)
- **Gap:** Private-IP guard existed for probes only; no routed-subnet rule, endpoint list or NAT idle-timeout handling
- **Solution:** Edge opens only outbound TCP 443 to api, ingest and dl hosts; zero non-loopback listeners, no UPnP; target_policy on every dial (IP literal, connected subnet or local CIDR); WS ping 20 s; cloud has no recorder dialer
- **Where (components, DB, API, UI):** edge net/ifaces, target_policy, control; recorders.host as data only; GET /edge/v1/net/probe; Setup App Network page and printable network sheet
- **Acceptance tests:** NET-01, NET-05 (T-EDGE-01, T-EDGE-02, T-EDGE-58, T-EDGE-52)
- **External dependencies and risk:** Second network and cloud VM for L3; NATs with < 20 s idle timeout reconnect often

#### EDGE-B5-2: Ethernet and Wi-Fi handling on the edge PC

- **Status in first plan:** MISSING
- **Phase:** P8 completion
- **Capability status:** PLANNED(P8); HARDWARE-DEPENDENT(P9)
- **Gap:** No interface type, link-quality rule or Wi-Fi client-isolation diagnosis
- **Solution:** IfType detection, recorder RTT/loss sampling, NET-WIFI and LAN-ISOLATED codes, Ethernet recommended in the wizard; same LAN on wired plus Wi-Fi warns NET-DUP-PATH and prefers wired
- **Where (components, DB, API, UI):** edge net/ifaces, diagnostics/tree; app.edge_state reported.net; Edge detail Network card, Setup App
- **Acceptance tests:** NET-02 (T-EDGE-18, T-EDGE-09)
- **External dependencies and risk:** Wi-Fi site for L2; virtual adapters misreport type and are ignored unless they route

#### EDGE-B5-3: Subnets, VLANs, network isolation and dual-NIC edge placements

- **Status in first plan:** MISSING
- **Phase:** P3 completion (policy); P8 completion (checks); P9 (site)
- **Capability status:** PLANNED(P8); HARDWARE-DEPENDENT(P9)
- **Gap:** No supported placements, route checks or overlap handling
- **Solution:** Placements PA camera VLAN, PB routed VLAN with ACL and manual IP, PC dual NIC without routing; GetBestRoute2 pins iface_guid; refuse only unprovable overlaps holding the recorder IP; IP forwarding, ICS, bridge off
- **Where (components, DB, API, UI):** edge net/ifaces, target_policy; edge-local recorder.iface_guid; Setup App placement helper; docs/NETWORKING_ARCHITECTURE.md
- **Acceptance tests:** NET-02 (T-EDGE-04, T-EDGE-09)
- **External dependencies and risk:** Managed switch or VLAN lab; MediaMTX cannot bind a source address, so OS routing decides

#### EDGE-B5-5+B5-14: Firewall requirements and network failure diagnosis with customer-readable messages

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P3 completion (map, core codes); P8 completion (reader, full tree)
- **Capability status:** PLANNED(P3); PLANNED(P8)
- **Gap:** Ports known per service, but no customer table, firewall reader, error map or ordered decision tree
- **Solution:** Customer endpoint table; read-only INetFwPolicy2 reader and Winsock error map; ordered tree yields one primary code with message, fix and owner (you/IT/us); same JSON in Setup App and dashboard
- **Where (components, DB, API, UI):** edge diagnostics/{tree,codes,firewall}; app.edge_diagnostics primary_code, codes; POST /api/v1/edges/{id}/commands (edge.diagnostics); DiagnosticsReport
- **Acceptance tests:** NET-02, NET-05 (T-EDGE-16, T-EDGE-17, T-EDGE-18, T-EDGE-55)
- **External dependencies and risk:** Firewall lab for L3; third-party firewalls are only inferable from errors

#### EDGE-B5-6: DNS design for edge connectivity

- **Status in first plan:** MISSING
- **Phase:** P3 completion
- **Capability status:** PLANNED(P3)
- **Gap:** No resolver behaviour, private-answer or hijack handling
- **Solution:** OS resolver, A/AAAA happy-eyeballs, private-answer and captive-portal detection, NET-DNS codes, no DoH; failures feed the diagnosis tree
- **Where (components, DB, API, UI):** edge net/probe, diagnostics; GET /edge/v1/net/probe; Diagnostics rows
- **Acceptance tests:** NET-02 (T-EDGE-18)
- **External dependencies and risk:** None; split-horizon DNS needs customer IT action

#### EDGE-B5-7+B5-8: DHCP: edge PC lease change and recorder address change

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P5 completion (recorder); P8 completion (edge PC)
- **Capability status:** SIMULATED-ONLY(P5); HARDWARE-DEPENDENT(P9)
- **Gap:** No interface-change handling; device_uid existed, but no relocation algorithm and host uniqueness broke on IP swap
- **Solution:** NotifyIpInterfaceChange plus 10 s poll rebinds discovery and redials; recorder relocation by EPR+MAC evidence, address_mode follow_uid|confirm|fixed, canary and serial check; host unique only for manual uid
- **Where (components, DB, API, UI):** edge net/relocate, recorders/manager; app.recorders address_mode, pending_host; POST /edge/v1/recorders/{id}/address, /api/v1/recorders/{id}/address/confirm
- **Acceptance tests:** NET-02, EDG-07 (T-EDGE-08, T-EDGE-05, T-EDGE-06, T-EDGE-07)
- **External dependencies and risk:** Real recorder for L2; LAN spoofing of EPR/MAC limited by digest-only auth plus serial check

#### EDGE-B5-9+B5-10: Proxy support for control and media paths

- **Status in first plan:** MISSING
- **Phase:** P4 (F18/F19 only if P0-6 fails); P8 completion (control, CONNECT, F20/F21); P9 (WSS)
- **Capability status:** SIMULATED-ONLY(P8); PLANNED(P9); DEFERRED(P9)
- **Gap:** No proxy config; library auto-proxy unhandled in a service; MediaMTX forward has no proxy option
- **Solution:** Control: direct, system (WinHTTP machine + PAC) or manual, explicit proxy per client, Basic only. Media: MediaRelay loopback with direct, HTTP CONNECT or RTSP-in-WSS upstream, verified chain and host
- **Where (components, DB, API, UI):** edge net/proxy, net/relay, pump; HAProxy SNI passthrough; local PUT /api/network/proxy; Setup App Network+Proxy page; stream 'via proxy' badge
- **Acceptance tests:** NET-03, NET-04, MED-08 (T-EDGE-10, T-EDGE-11, T-EDGE-13, T-EDGE-15)
- **External dependencies and risk:** Corporate proxy for L3; NTLM, Negotiate and SOCKS DEFERRED(P9); relay CPU unmeasured

#### EDGE-B5-11: TLS-inspection handling

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P8 completion; P9 (issuance gate, L3)
- **Capability status:** SIMULATED-ONLY(P8); HARDWARE-DEPENDENT(P9)
- **Gap:** OS-store trust flagged by research; no detection, blocking policy, update path or message
- **Solution:** Chain valid only in OS store = inspected: blocked; local audited Accept switch allows control, media then needs WSS; inspected or unknown_root = update_only (scope=update token); root bundle ships as signed trust_bundle
- **Where (components, DB, API, UI):** edge net/tlsmode, pairing, relay; edge_state reported.net.tls_mode, catalog.edge_releases kind trust_bundle; GET /edge/v1/updates/manifest; Setup App warning
- **Acceptance tests:** NET-03 (T-EDGE-14, T-EDGE-64)
- **External dependencies and risk:** Inspecting proxy for L3; if accepted, the inspector sees tokens, tickets and video

#### EDGE-B5-12: Multicast discovery behaviour and fallbacks

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P3 core (WSD in G3-core) (● core gate of this phase)
- **Capability status:** SIMULATED-ONLY(P3); HARDWARE-DEPENDENT(P9)
- **Gap:** WS-Discovery designed; firewall reply window, VLAN limits and sweep fallback missing
- **Solution:** Per-NIC ephemeral sockets, probes at 0 and 1 s, unicast probe, manual IP always offered, opt-in same-/24 sweep, installer LocalSubnet rule; 'Not found? Enter IP'
- **Where (components, DB, API, UI):** edge discovery/ws_discovery; command discovery.start via /api/v1/edges/{id}/commands; Setup App Discovery page
- **Acceptance tests:** AC-05 (T-EDGE-03, T-EDGE-04)
- **External dependencies and risk:** None; public-profile firewall may drop replies, so manual IP stays first-class

#### EDGE-B5-13: Separate control and media communication paths

- **Status in first plan:** COVERED
- **Phase:** P4 core (● core gate of this phase)
- **Capability status:** PLANNED(P4)
- **Gap:** Independence rules were implicit
- **Solution:** Different host, socket and credential per plane; control loss keeps media running; independent backoff by cause (D-230); edge shows control and media state separately
- **Where (components, DB, API, UI):** edge control, pump; GET /edge/v1/ws, RTSPS ingest; Edge detail
- **Acceptance tests:** MED-01 (T-EDGE-59, T-MEDIA-02)
- **External dependencies and risk:** None; a shared uplink still couples them

#### EDGE-B5-15: Customer in USA, cloud in another region: long-haul RTT, loss and uplink suitability

- **Status in first plan:** MISSING
- **Phase:** P0 core (rtt250); P5 completion (uplink check); P9 (envelope) (● core gate of this phase)
- **Capability status:** PLANNED(P5); CLOUD-DEPENDENT(P9)
- **Gap:** No area row; no long-RTT evidence before P9 and no remedy for long-haul uplinks (critic MED-21, CF-16)
- **Solution:** Fault-proxy rtt250 (125 ms one-way + 20 ms jitter) in P0-6 and AC-17; 10 s single-TLS-flow check to the ingest host; 409 uplink_insufficient if p10 < 1.5x kbps (audited override); per-region envelope after P9
- **Where (components, DB, API, UI):** edge onboarding, fault proxy; PATCH /api/v1/cameras/{id} (uplink_override); onboarding forwarding step; docs/NETWORKING_ARCHITECTURE.md
- **Acceptance tests:** GOV-01, AC-17, NET-05 (T-SCL-17, T-MEDIA-19)
- **External dependencies and risk:** Remote site and cloud VM; TCP goodput at high RTT unproven until P9 (RK-54)

## 3. API operations (0)

No operation area is owned by this document; see [API_SPECIFICATION.md](API_SPECIFICATION.md).

## 4. Data model (0 tables)

No table is owned by this document; see [DATABASE_SCHEMA.md](DATABASE_SCHEMA.md).

## 5. Acceptance rows (5)

| Id | Title | Phase | Level | Here (stand-in) | Best status here | Pass criterion | Evidence artefact | Covers |
|---|---|---|---|---|---|---|---|---|
| NET-01 | Outbound only, target policy, cloud never dials recorders | P3 core; P9 | L1, L3 | partial. Stand-in: loopback LAN; NAT and VLAN are L3 | PASS-SIMULATED; L3 AWAITING-NETWORK | Only 127.0.0.1 listeners for edge, MediaMTX, FFmpeg in all modes, no UPnP; no backend, media or AI code passes recorders.host to a client and no cloud PID connects to 127.0.0.77; public, metadata, hostname, other-subnet and loopback targets refused on desired, local, probe and pump paths; extra CIDR only from local store; DNS failure has its own code | psutil dump, static report | T-EDGE-01, T-EDGE-02, T-EDGE-58, T-SCL-27, test_cloud_never_dials_recorder; B5 |
| NET-02 | Diagnosis tree, adapters, captive, clock, bandwidth test | P3 captive/clock; P8 completion | L1; L2 adapter toggle | partial. Stand-in: fault injection, shaper, fake interface events | PASS-SIMULATED | >=30 injectable faults each give exactly one primary code with message, fix, owner, no host or secret; captive page NET-CAPTIVE; +-10 min skew learned; address change redials <=15 s; same prefix and gateway MAC on two adapters warns NET-DUP-PATH and prefers wired, Hyper-V/WSL/VPN adapters ignored unless they route to the recorder, overlap with differing or unproven identity refused; IP forwarding and wrong route refuse start; bandwidth p50 within 15 % at 2/5/20 Mbps, >=25 MB shows '>=', live drop >30 % aborts in 3 s, repeat in 10 min 429 | fault table, bandwidth JSON | T-EDGE-08, T-EDGE-09, T-EDGE-16, T-EDGE-17, T-EDGE-18, T-EDGE-20; B5, B6 |
| NET-03 | Control plane through proxy and TLS inspection | P8 completion; P9 | L1 security; L3 | partial. Stand-in: simulated CONNECT proxy, MITM CA in injected store | PASS-SIMULATED; real AWAITING-NETWORK | manual > WinHTTP > PAC > direct, env and HKCU ignored; 200/407/403/502/stall map to codes; pairing, token, WS work with Basic, password not logged; tls_mode checked per host before each start: inspected or unknown_root = update_only (scope=update token, only manifest and dl downloads, Ed25519 + Authenticode trust), local audited accept allows control only; MITM CA on the ingest host only is refused and native forward without fingerprint is refused in the production profile; a new public root recovers after a trust_bundle release | proxy log, code table | T-EDGE-10, T-EDGE-11, T-EDGE-14, T-EDGE-64; B5, B6 |
| NET-04 | Media through CONNECT (F20) and WSS tunnel (F21) | P8 spikes; WSS build P9 | L1; L3 | partial. Stand-in: simulated proxy | PASS-SIMULATED (WSS PARTIAL until ADR) | CONNECT: live with auth, upstream name verified, bad cert refused, tunnel cut every 60 s recovers <=15 s, drop <=20 s, NET-TUNNEL-CUT after 3; WSS: publish reaches ready path, hook protocol/id and source type recorded, agent TLS rule holds, else DEFERRED(P9) by ADR | spike JSON, ADR | T-EDGE-13, T-EDGE-15, T-MEDIA-13, T-MEDIA-15; B5, B8.11 |
| NET-05 | TP-REMOTE: NAT, allow-only firewall, loss table | P9 | L3 | no. Needs VM, second network, Linux netem | AWAITING-NETWORK | No inbound rule, 24 h, 5 outage cuts recover <=30 s (target 20 s), remote browser plays; CGNAT if available; with only the published flows everything works and each blocked flow gives its code; goodput table 0.1/1/3 % x 50/150/250 ms for RTSPS and SRT recorded; supported RTT/loss envelope per region published (D-235) | operator run.json, netem CSV | T-EDGE-52, T-EDGE-55, T-MEDIA-19; B5, B8.14, B26.L3 |

## Decisions referenced in this document

Full text from the decision log, which is authoritative.

- **D-001 Precedence** (P0): Order: owner brief B, lead rulings L1-L17, this log, area annexes, critic section 6, earlier designs, research, original plan. Where an annex, table, endpoint list or test text differs from this log, this log wins; use the alias list. *Why:* One source of truth for the merge. *Replaces:* All area decision lists as separate authorities.
- **D-108 Edge network stance** (P3): Edge opens only outbound TCP 443 to api, ingest and dl hosts; zero non-loopback listeners; no UPnP or port-forward code. Cloud never dials a private recorder address. *Why:* Works behind NAT; brief B 5. *Replaces:* from edge-D1.
- **D-109 Placements** (P3, P9): PA camera VLAN, PB routed VLAN with ACL and manual IP, PC dual NIC without routing. Same prefix and same gateway MAC on two adapters = same network: warn NET-DUP-PATH, prefer wired, pin iface_guid by route check. Refuse only when identities differ or cannot be proven and the recorder IP lies in the overlap. Hyper-V, WSL and VPN adapters are ignored unless they route to the recorder. PoE-isolated cameras are read only through the NVR LAN port. *Why:* Bounded, testable set. *Replaces:* from edge-D2.
- **D-113 TLS inspection** (P8): Chain valid only in the OS store = inspected: blocked by default. A local-only, audited Accept switch allows control; media then needs the WSS tunnel. Update trust stays independent. tls_mode is checked per host (api, each ingest, dl) before each start. inspected or unknown_root = update_only: device token requested with scope=update inside the signed assertion; only updates/manifest and dl downloads allowed, trust from Ed25519 + Authenticode; no commands, tickets or media. Root bundle ships as separately signed update data (edge_releases kind trust_bundle). *Why:* Inspection would otherwise be silent. *Replaces:* from edge-D5; replaces MEDIA CA import variant.
- **D-121 Recorder relocation** (P5): Evidence-based: EPR+MAC match with follow_uid adopts after one canary and serial check; weaker match sets pending_host and needs confirm. Default address_mode confirm. No credential goes to an unmatched host. *Why:* DHCP resilience without leaking passwords. *Replaces:* from edge-D13; extends H3.
- **D-133 Target policy** (P3): target_policy runs on every dial: IP literal, private, in a connected subnet or a CIDR added in Setup UI. Identity is checked unauthenticated before any credential. One canary per recorder with recorder-wide auth circuit. *Why:* Lockout and credential-leak safety (H3). *Replaces:* none (kept).
- **D-136 Planes** (P4): Control, media, live playback and recorded playback use separate hosts, credentials and failure domains. Agent fails closed: new view and ai sessions are denied after 120 s stale, new publish after 900 s, unsynced = deny all. All existing sessions (publish, view, support, ai) are kicked after 900 s stale. Revocation bound = 5 s synced, 900 s unsynced, stated in UI and timings. *Why:* Brief B 8. *Replaces:* from media-D1; keeps H5.
- **D-138 SRT and WHIP** (P9-P11b): SRT stays denied until a stream has srt_enabled after P9 data (P11b build). WHIP ingest is UNAVAILABLE. TURNS only if > 5 % of sessions fall to HLS (P11b). *Why:* Cleartext token and ICE cost. *Replaces:* from media-D4.
- **D-230 Reconnect backoff by cause** (P4): Destination transport failure: full jitter, base 1 s, cap 8 s, plus an immediate staggered 0-3 s retry on NotifyIpInterfaceChange, WS welcome or a successful 2 s TCP probe to ingest:443. Admission denial (401, ticket_denied): cap 60 s. WS: cap 10 s for the first 10 min of loss, then 60 s; 1012/4429 use the server delay. *Why:* A single 60 s cap cannot meet the 30 s recovery gate. *Replaces:* Closes review MED-10; single 1-60 s backoff.
- **D-231 Ingest admission limits** (P4, P9): HAProxy per-IP 300 connections/10 s and 1,000 concurrent (config, sized max edges per site x 32 x 2) plus a global accept rate. Hook failure bucket key (ip,path) counts only malformed, unknown-kid or bad-signature tokens; signature-valid denials return 401 without counting; private reader CIDRs exempt; an LRU-verified ticket is never short-circuited. *Why:* Per-IP limits were smaller than one permitted edge. *Replaces:* Closes review MED-08.
- **D-235 Uplink suitability** (P5, P9): P5-full onboarding runs a 10 s single TLS flow to the assigned ingest host; enabling forwarding returns 409 uplink_insufficient (overridable, audited) when single-flow p10 < 1.5x stream kbps, with fix text to lower the recorder sub-stream bitrate. A supported RTT/loss envelope per region is published after P9. *Why:* Long-haul customers need a remedy before P11b. *Replaces:* Closes review MED-21; SRT move to P10 rejected.
