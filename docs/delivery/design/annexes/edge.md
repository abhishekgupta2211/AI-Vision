# Archived gap-closure annex: edge

> Superseded where docs/DECISIONS_LOG.md differs.

## EDGE annex. Networking, Edge Connector, recorders (brief B 4-7)

Nothing is implemented. `[src]` = read in upstream source, not executed. `[est]` = estimate to be measured. `<d>` = cloud domain. New code: `edge-connector/src/aivision_edge/net/{ifaces,proxy,connect,tlsmode,relay,relocate,probe}.py`, `diagnostics/{tree,codes,firewall,bandwidth}.py`.

### E1. Customer network rules
| Topic | Design |
|---|---|
| LAN, private IP | Cloud keeps `recorders.host` only as data; no cloud code dials it. Edge target = IPv4 literal, private, inside a connected subnet or a CIDR added in the Setup App only. `target_policy` runs on every dial. Example: edge .50 reads NVR .100; the router sees only edge -> cloud TCP 443 |
| Ethernet, Wi-Fi | IfType 6/71 from GetAdaptersAddresses. Wi-Fi allowed with NET-WIFI; loss >1 % or p95 RTT >50 ms to the recorder for 5 min raises a warning. Same subnet but no ARP/TCP reply on Wi-Fi = LAN-ISOLATED (AP client isolation) |
| Subnet, VLAN | Three supported placements. **PA** edge inside camera VLAN, internet egress only. **PB** edge in office VLAN plus ACL edge -> recorder TCP RTSP/HTTP ports; multicast does not cross, so manual IP and an extra CIDR. **PC** dual NIC |
| Dual NIC | NIC-R on recorder LAN: no gateway, no DNS. Checks: IPEnableRouter=0, ICS and bridge off, no overlapping subnets (NET-OVERLAP refuses). Discovery binds per NIC; recorder stores `iface_guid`; GetBestRoute2 must return it before a start (MediaMTX cannot bind a source address) |
| NAT, CGNAT | Outbound TCP only. WS ping 20 s keeps the mapping. Public IP change = redial. No UPnP or port-forward code exists |
| DNS | OS resolver, A+AAAA, happy-eyeballs 250 ms. Private answer for our hosts = NET-DNS-HIJACK. No DoH |
| DHCP, edge | NotifyIpInterfaceChange + 10 s poll: rebind discovery, redial WS if local address vanished, re-run policy. Adapters keyed by GUID+MAC |
| DHCP, recorder | E8 relocation. UI always recommends a reservation |
| Multicast | Ephemeral UDP socket per NIC to 239.255.255.250:3702, TTL 1. Microsoft documents a 3 s (firewall API) or 4 s (WFP) unicast-reply window, so probes go at 0 s and 1 s, window 3 s. Unicast probe, manual IP and opt-in port sweep (same /24, 20 hosts/s) are fallbacks |
| PoE-isolated NVR | Read channels only from the NVR LAN port. Never route or bridge to PoE. One vendor documents that a LAN PC cannot reach isolated PoE cameras (tp-link FAQ 4672); Hikvision/Dahua behaviour must be tested (E12) |
| Isolation | Sample default-deny ACL shipped in docs: E2 flows only. Edge opens no non-loopback listener (T-EDGE-01) |

### E2. Required endpoints (inbound from internet: none)
| Flow | Port | Plane | Proxy |
|---|---|---|---|
| edge -> `api.<d>` HTTPS+WSS `/edge/v1` | TCP 443 | control | CONNECT |
| edge -> `*.ingest.<d>` (host from desired) RTSP in TLS | TCP 443 (dev 8322) | media | CONNECT via relay, or WSS tunnel |
| edge -> `dl.<d>` installer, updates | TCP 443 | update | CONNECT |
| edge -> site DNS / NTP / CA CRL-OCSP | 53 / udp 123 / 80,443 | OS | optional except DNS |
| edge -> recorder RTSP, HTTP(S)/ONVIF | TCP 554*, 80/443* | LAN | never |
| edge -> 239.255.255.250 and recorder | UDP 3702 | LAN | never |
| loopback: Setup UI, MediaMTX API, relay | 127.0.0.1 ephemeral | local | - |
*actual port read from device. Control and media differ in host, connection and credential (600 s token vs 24 h ticket). Control loss does not stop running media; media loss is reported on control.

### E3. Proxy, TLS inspection, MediaRelay
Facts [src]: MediaMTX 1.21.4 forward builds the RTSP client with no dialer or proxy option and a 256-packet queue, so it cannot use CONNECT. gortsplib 5.7.0 server accepts AVP-over-TCP on its TLS listener and detects RTSP-over-WebSocket (`rtsp.onvif.org`, exact-case `Connection: Upgrade`). websockets auto-uses OS proxies unless `proxy` is passed, Basic auth only. Squid by default allows CONNECT to 443 only.

**MediaRelay** (asyncio, in edge.exe): one 127.0.0.1 port per stream, one connection, peer PID must be our mediamtx/ffmpeg child, fixed upstream. Pump dest = `rtsp://pub:ticket@127.0.0.1:p/t/..`. Upstream mode: `direct` (TCP+TLS, SNI = ingest host) | `connect` (CONNECT host:443 then TLS) | `wss`. It also gives an elastic buffer cap = clamp(4 s x kbps, 1..4 MiB), 32 MiB total; oldest byte >8 s -> close and restart fresh; backlog >2 s for 30 s -> `uplink_congested`; SIO_TCP_INFO RTT/retransmits; verified TLS for FFmpeg. `AIV_EDGE_MEDIA_RELAY=auto|on|off`; `auto` = on if proxy or ffmpeg or native F3/F4 fails. Spikes F17 direct, F18 shaper S3/S4, F19 CONNECT, F20 WSS.

Proxy mode `direct|system|manual` (Setup App). `system` = machine WinHTTP config, then PAC/WPAD via WinHttpGetProxyForUrl. Env vars and HKCU are ignored; every client gets an explicit proxy. Basic auth stored with the DEK. NTLM/Negotiate/SOCKS DEFERRED(P9). CONNECT limits: one tunnel per stream; proxy lifetime caps (NET-TUNNEL-CUT when >=3 cuts with age within 10 %); DPI may drop non-HTTP. First advice: bypass rule for E2 hosts.

TLS mode: chain valid in bundled public roots = `public`; only in OS store = `inspected`; neither = `invalid` (block). `inspected` blocks pairing, control and media unless a local operator enables *Accept TLS inspection* (local only, edge_event + audit). Then control works (recorder secrets stay ECIES sealed; token, ticket and video are visible to the inspector) and media uses `wss`. Update trust is independent (Ed25519 + Authenticode).

### E4. Diagnosis codes (tree in diagrams; first failing check = primary code)
| Code | Customer message -> fix |
|---|---|
| NET-IF / NET-GW | No network / router not answering -> check cable, Wi-Fi |
| NET-DNS / -HIJACK | Cannot find our service name / wrong address returned -> check DNS, filter |
| NET-TCP | Outbound 443 to api blocked -> send firewall sheet to IT |
| NET-FW-LOCAL | This PC's firewall blocked us (WSAEACCES) -> allow edge.exe |
| NET-PROXY-NEED/407/403/DOWN | Proxy required / sign-in refused / host or port forbidden / unreachable |
| NET-CAPTIVE | A login page answered instead of our service |
| NET-TLS-INSPECT / -BAD | Security device is opening our traffic -> bypass / certificate invalid |
| NET-CLOCK | PC clock wrong by N min -> set time |
| NET-WS | HTTPS works, WebSocket blocked -> allow upgrade |
| ID-REVOKED / ID-KEY | Connector revoked / identity damaged -> pair again |
| NET-ING / NET-ING-DPI | Control works, video port blocked / video protocol filtered |
| NET-UP-LOW / NET-TUNNEL-CUT | Upload too small for N channels / proxy closes connections every N min |
| NET-OVERLAP, NET-WIFI | Same subnet on two adapters / Wi-Fi unstable |
| LAN-POLICY / LAN-ROUTE | Address not in an allowed site network / no route to that VLAN |
| LAN-OFF / LAN-ISOLATED / LAN-PORT | Recorder not answering / isolated / port closed -> check RTSP port |
| REC-MOVED / REC-DIFFERENT | Recorder address changed to X / a different device answers; password not sent |
| REC-AUTH / REC-LOCK | Wrong password; will not retry until T / recorder locked us out |
| REC-BASIC / REC-ONVIF-OFF | Recorder offers only unsafe sign-in / enable ONVIF and create ONVIF user |
| REC-404 / REC-VLOSS / REC-STALL | Channel missing / camera signal lost / stream opens, no video |
| REC-SESS | Recorder session limit -> close other viewers, use fewer channels |
| REC-CODEC / REC-BF / REC-AUDIO | Set sub-stream H.264 / B-frames off / audio off |
| HOST-SLEEP / HOST-LOAD | PC may sleep / overloaded |

Socket map: 10013 -> FW-LOCAL, 10051/10065 -> ROUTE, 10060 -> OFF/TCP, 10061 -> PORT. Firewall reader (INetFwPolicy2, read only): active profile, default outbound action, our rules, unicast-response setting.

### E5. Edge product: processes
| Process | Account | May |
|---|---|---|
| edge-host.exe (service `AIVisionEdge`, delayed-auto, recovery 5/30/60 s) | NT SERVICE\AIVisionEdge | SCM, Job Object, run `versions\<v>\edge.exe`, A/B pointer; no network |
| edge.exe run (core + Setup UI + relay) | same | control, recorders, secrets |
| mediamtx / ffmpeg | same, in Job | media; 127.0.0.1 and egress |
| edge-updater.exe (demand service; SDDL: service SID may only START) | LocalSystem | re-verify and install packages; no network |
| edge-setup.exe (tray/launcher) | user, asInvoker | status, open UI; holds no secret |

IPC: `\\.\pipe\aivision-edge-setup` (DACL Administrators + SIDs in admin-writable `operators.json`; installer adds its user; server checks client SID) returns a 60 s code shown by the launcher and typed at `http://127.0.0.1:port` -> 30 min bearer. `\\.\pipe\aivision-edge-host`: core heartbeat 5 s; 30 s silence -> kill tree, restart 1..60 s backoff, 5 in 10 min -> nonzero exit so SCM recovers. Setup pages: Welcome/Service, Pair, Network+Proxy, Recorders, Credentials, Channels+Profile, Permissions, Stream test, Bandwidth, Diagnostics, Logs, About/Update. *Permissions*: per channel `allow_forwarding`, `allow_ai`; pairing asks "local approval" or "delegated to dashboard" with no preselection. Edge refuses disallowed forwarding; cloud refuses enable and AI leases (`edge_policy_denied`).

Secure config: issuer, hosts and update keys live in the signed package (`build_profile.json`); env overrides work only in dev builds. ProgramData ACL: SYSTEM, Administrators, service SID. ES_SYSTEM_REQUIRED while streams are live.

### E6. Identity, secrets, revocation
- Pairing as canonical (15 min, single use, burn at 5, PoP, 6-digit confirm). `replaces_device_id`: confirm revokes the old device, moves its recorders, keeps camera ids; credentials become `lost` unless the same data dir proves the same tenant and device_uid.
- Key rotation: 180 d, on demand, or suspected leak. Persist new keys -> `POST /edge/v1/keys/rotate` (proof by old and new) -> old `retiring` 24 h -> first token with the new key retires it. A crash at any step leaves one working key. DEK rewrap runs in the same job, one SQLite transaction.
- Recorder credential rotation: new version is `candidate`; one canary; ok -> promote, erase old; fail -> keep the old if it was OK, report, count in the lockout budget.
- Revocation: edge wipes DEK, tickets and desired only on a signed RevocationNotice (ES256, issuer key pinned at pairing, carries device_id and jkt). A bare 401/4403 only stops streams, so a hostile proxy cannot wipe a site.

### E7. Update, rollback, versions
Manifest v1: `{seq,version,channel,expires,min_supported_seq,proto_min,proto_max,state_schema,artifacts[{os,arch,url,size,sha256}],publisher}`, Ed25519, two pinned keys. Core downloads to staging -> updater copies to admin-only `versions\<v>.staging`, hashes after the copy, WinVerifyTrust + publisher pin per PE, seq floor in HKLM -> pointer `{current,previous,trial,attempts}` -> host restarts. Promote after 10 min: welcome received, no crash, >=90 % of previously live streams back within 5 min. Else rollback (2 crashes or gate fail), restore `state.db` backup, mark seq bad. Cloud already down at start: trial up to 24 h. Keep 2 versions. Policy per edge `auto|notify|manual`, window 02:00-05:00 site time, cohort percent. Host/updater change by installer only.

| Cloud \ Edge | proto 1 | 2 | 3 |
|---|---|---|---|
| 1 | ok | ok if proto_min<=1 | 4426 |
| 2 (accepts 1-2) | ok, >=180 d notice | ok | ok if proto_min<=2 |
| 3 (accepts 2-3) | 4426, update-only | ok | ok |

`welcome.proto = max(intersection)`; `features[]` gates optional behaviour. Frozen forever: pairing, token, updates, keys, deregister. Golden transcripts per released edge replay in CI. MediaMTX is pinned per edge release; CI tests edge N-1 -> cloud N.

### E8. Recorder layer
SPI v1 adds to the existing Protocol: `spi_version, caps() -> {onvif,channels,profiles,snapshot,clock,playback:false}, identity(t) -> Evidence (no credentials), clock(t), classify_rtsp()`. In-tree signed adapters only, each passes `adapter_contract_suite`.

**Relocation** (recorder unreachable 60 s, or evidence differs at stored host): evidence `{epr, macs[], model}` captured at registration. (1) unicast probe old host, (2) WS-Discovery, (3) neighbour table by MAC, (4) opt-in sweep. EPR+MAC match, same subnet, one candidate, `address_mode=follow_uid` -> adopt, one canary, serial must equal stored serial, else REC-DIFFERENT and circuit opens. Weaker match -> `pending_host`, user confirms. No match -> no credential leaves the edge.

Registry lifecycle: untested -> simulated_only -> (L2 run) partial|supported|unsupported. Exact firmware only; other firmware shows "untested firmware, last tested X". `supported` needs an L2 run with every mandatory step passed (DB trigger). Runs are append-only; a newer failed run downgrades automatically.

Unsupported report: fingerprint, ports, auth scheme, SDP summary, codes, "try next" list; no host, user, serial (hashed) or URL secrets; downloadable, or attached to a support ticket on explicit click.

### E9. Limits and bandwidth
Design limits [est]: recorders/edge 8; streams/edge 8 (2c/4 GB), 16 (4c/8 GB), 32 max; per recorder = min(8, tested_sessions - 2). Breaker, semaphore and supervisor are per recorder. `max_streams = min(tier, entitlement, floor(a x U / (1.25 x kbps)))`, a = 0.6 shared, 0.8 dedicated; U = 5000, 512 kbps -> 4.

Test: 2 POSTs share `test_id`, stop at 10 s or 25 MB; 250 ms buckets, drop first 1 s; U = p50, also p10 and RTT inflation; <3 s of data -> report ">= U". Abort if live out_kbps drops >30 % for 2 s. Result says it measures to the API region, not the ingest node.

### E10. Distribution, uninstall, logs, Linux
- Pilot: named tenants, build expires 30 d, banner PILOT, SHA-256 in dashboard; WhatsApp may carry the HTTPS link or the file, and Setup shows its hash to compare. Production: `dl.<d>` only, OV-signed, timestamped, SHA256SUMS + Ed25519 signature. An unsigned build refuses production issuers.
- Uninstall (Apps list, offline-safe): stop -> deregister (5 s best effort; cloud `retired`, "removed locally") -> keep or wipe data (default wipe, DEK first) -> remove services, firewall rules, files. Recorder and cloud evidence untouched. `edge unpair` does the same without removal.
- Logs: JSON lines `ts,lvl,evt,recorder_id,stream_id,code,corr`, 10 MB x 10, 14 d, redacted; lifecycle to Windows Event Log 1000-1099; uploaded only by command or click.
- Linux: same core; systemd (DynamicUser off, ProtectSystem=strict, NoNewPrivileges, LoadCredentialEncrypted), .deb, netlink watcher. Unit tests P8; install P9.

### E12. Level 2 procedures (mandatory steps; evidence = run JSON + redacted captures)
**TP-DVR**: 1 analog camera on BNC, record input type/format; 2 enumerate, number matches front panel; hybrid IP channels offset; 3 main/sub codec, size, fps, GOP, B-frames, audio, Smart codec; 4 unplug coax 60 s, record behaviour (stop, frozen or "no video" image) and time to REC-VLOSS; 5 replug, recovery <=30 s; 6 raise sessions until 453/RST, record; 7 local viewer + recording unaffected; 8 one wrong password, lock not triggered; 9 reboot; 10 IP change; 11 password change; 12 24 h run.
**TP-NVR**: 1 camera on PoE port; record PoE and LAN subnets; 2 from edge, camera IP must be unreachable (or record route); 3 all channels stream via NVR LAN IP; 4 unplug PoE camera, code within 30 s; 5 camera on LAN switch added to NVR; 6 dual-LAN modes (bond, multi-address); 7 ONVIF on/off; then TP-DVR 3, 6-12.

### Critical Files for Implementation
- D:\AI Vision\edge-connector\src\aivision_edge\net\relay.py
- D:\AI Vision\edge-connector\src\aivision_edge\diagnostics\tree.py
- D:\AI Vision\edge-connector\src\aivision_edge\recorders\base.py
- D:\AI Vision\edge-connector\host\ab_pointer.py
- D:\AI Vision\contracts\src\aivision_contracts\edge\messages.py
