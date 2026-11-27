# ADR 0004: Media server

- **Status:** Accepted
- **Date:** 2026-11-26
- **Source:** decision log entries below (the log is authoritative; this ADR records them for the repository history).

## Context and decision

- **D-145 Media node states** (P4): registering, active, draining, down, retired. Node is down only when report age > 60 s and edge forwards to it fail; otherwise status unknown. A move bumps epoch and the old node denies it. Rehome p95 <= 120 s from node kill and <= 30 s from the down decision (same figure in T-MEDIA-20, T-SCL-74, T-SEC-36, DR-5). *Why:* Avoids split-brain on agent-only failure. *Replaces:* from media-D9; replaces lease_until-only rule.
- **D-164 Media node admin** (P4-P11b): GET /admin/v1/media-nodes P4; drain, activate and budget PATCH P8 with re-auth under admin.media.manage; multi-node drain proof P11b. *Why:* SEC said P11, MEDIA P8, SCL /media/nodes. *Replaces:* /admin/v1/media/nodes; media.drain; platform.media.manage.

## Consequences

Enforced by the tests named in the decisions and the acceptance matrix. A change needs a superseding decision and a new ADR revision.

## Spike P0-3a findings (2026-11-27, FAIL against the spec, fallback below; docs/evidence/spikes/P0-3a.json)

**Setup.** MediaMTX 1.21.4, all on loopback; configs are in `tests/spikes/cloud_edge_helpers.py`.

- **Cloud.**
  - Plain RTSP on 127.0.0.1:8554 (private) and RTSPS on 127.0.0.1:8322, together through `rtspEncryption: optional`, with a self-signed certificate made by Git's OpenSSL.
  - `rtspTransports: [tcp]` and `rtspAuthMethods: [basic]`.
  - `authMethod: http`, pointing at a hook stub on 127.0.0.1:8020; `authHTTPExclude` lists api and metrics.
- **Edge.** Ports 18554, 19997 and 19998. It pulls the P0-2 mock recorder over TCP.

12 of 13 proofs pass. The one that fails is "native forward uses TCP only".

**Native forward**

- **Configuration.** MediaMTX 1.21.4 has a native forward, set per path:
  - `forward: [{dest: rtsps://user:pass@host:8322/<path>, destFingerprint: <sha256>}]`.
  - The fingerprint is the lower-case hex SHA-256 of the certificate's DER bytes.
  - The reference config has no `runOnReady`. The pump hook is `runOnAvailable`.
- **Pinning works.**
  - *Correct fingerprint:* the cloud path was ready 0.05 s after the edge started and received about 501 kb/s. ffprobe on 8554 read H.264 640x360 with no B-frames.
  - *Wrong fingerprint:* refused during the TLS handshake. The edge logs "source fingerprint does not match: expected …, got …", the cloud logs "tls: bad certificate", and the hook is never called. The edge retries every 5 s.
  - *No fingerprint:* "x509: certificate signed by unknown authority".
- **Bug: "short buffer".**
  - The forward sends SRTP inside TLS (`RTP/SAVP/TCP`, profile SAVP), so the media is encrypted twice.
  - With the default `udpMaxPayloadSize` of 1452 and the mock's 1452-byte RTP packets, every connection died about 1 s after RECORD. The cloud path was ready in only 3 of 24 samples.
  - The rule: the edge's `udpMaxPayloadSize` must be at least the largest source RTP packet plus 10 bytes (the SRTP tag). 1461 failed and 1462 worked; the spike uses 1472.
  - Real camera packet sizes still have to be checked.
- **Bug: always tries UDP first.**
  - Every connection starts with `SETUP … RTP/SAVP;unicast;client_port=…` and binds four UDP sockets on 0.0.0.0 and `::`. A stalling RTSPS stub captured them. Only after the 461 response does it switch to TCP.
  - `pathDefaults.rtspTransport: tcp` applies only to sources, and `forward[].rtspTransport` is rejected as an unknown field.
  - **What happened on this PC.** Windows Firewall now holds two "Query User" inbound Block rules (TCP and UDP, Public profile) for `.tools\mediamtx-1.21.4\mediamtx.exe`. The 2026-11-27 04:16Z audit snapshot showed no rules for the project, and these UDP binds were the only non-loopback binds after it. Removing the rules needs an administrator.
- **Credentials leak into debug logs.** The forward's SETUP carries a MIKEY `KeyMgmt` header whose URI includes `user:password`. MediaMTX redacts `Authorization` but prints `KeyMgmt` in full at `logLevel: debug`.

**FFmpeg pump**

- **Command.** `runOnAvailable: ffmpeg -rtsp_transport tcp -i rtsp://127.0.0.1:18554/<path> -an -c copy -f rtsp -rtsp_transport tcp rtsps://…`.
  - MediaMTX splits the command itself and treats backslashes as escapes, so the executable must be a forward-slash path relative to the edge's working directory.
- **Result.** Every SETUP is `RTP/AVP/TCP`, profile AVP. The cloud path was ready 4.8 s after the edge started (FFmpeg spends that time probing its input), at about 507 kb/s.
- **TLS limit.** This FFmpeg build uses schannel:
  - It verifies only against the Windows store, so the self-signed certificate fails with SEC_E_UNTRUSTED_ROOT (0x80090325).
  - It ignores `-ca_file` and has no fingerprint option.
  - It connects only with `-tls_verify 0`, which means no server authentication at all.

**Auth hook**

- **Request.** A POST with `application/json` from Go-http-client. The fields are `user`, `password`, `token`, `ip`, `action`, `path`, `protocol`, `id`, `query` and `userAgent`.
  - `token` equals the password for RTSP Basic (19 of 19 requests).
  - `protocol` was `rtsp` for RTSPS publishes, RTSPS reads and plain reads; never `rtsps`. The hook therefore cannot tell RTSPS from RTSP.
  - `id` is a UUID: the connection id at DESCRIBE, and the session id at ANNOUNCE/SETUP. Both were matched against the API lists `/v3/rtsp(s)conns` and `/v3/rtsp(s)sessions`.
  - gortsplib and FFmpeg first call with empty credentials (10 such requests). Only a non-2xx answer makes MediaMTX send the Basic challenge.
- **Answers.** MediaMTX looks only at the HTTP status:
  - Any 2xx allows the request, whatever the body says. This held for 200 with an empty body, 200 with a non-JSON body, 200 with `{"allow": false}`, and 204, each tested with valid, wrong and no credentials.
  - Everything else denies, even valid credentials (RTSP 401): 401, 403, 500, a dropped connection and an unreachable hook. Denied requests that carried credentials were answered after 0.3-3.7 s; anonymous ones were challenged at once.
  - A 3 s hook was waited for (200 after 3.0 s).
- **Auth is checked only at session start.** A running publish kept the same session, and its byte count kept rising, while the hook denied everything.
- **Revocation** takes `POST /v3/rtspssessions/kick/{id}` together with a denying hook. The path went not-ready at once, and the edge's retries (every 5 s) were denied. Once the hook allowed again, the path came back on the next retry.

**Everything else is TCP only.** That covers the edge's sources pulling from the mock, the FFmpeg pump, ffprobe and the Python readers: every SETUP was `RTP/AVP/TCP`. In 1,199 psutil samples over 133 s, no process opened a UDP socket except the native-forward edge.

### Fallback (Accepted by the owner on 2026-11-27, decision C-1 in docs/delivery/OWNER_DECISIONS.md section 0; consistent with D-111. The loopback default pump is still decision C-4, due before WP 4.0)

P0-3a showed that neither pump meets every rule on a Windows edge as tested:

- the 1.21.4 native forward pins the cloud certificate (D-111 production rule) but is not TCP-only: it offers UDP first and binds UDP sockets on all interfaces;
- the FFmpeg pump is TCP-only but cannot pin: its schannel TLS ignores `-ca_file`, has no fingerprint option and only trusts the Windows store. D-111 forbids trusting the OS store for production media TLS (RK-49: TLS inspection would go undetected), so the FFmpeg pump with default verification is **not** a production option.

The fallback that lets P0-3a count toward G0-core is therefore split by environment:

- **Loopback G4-core on this PC (WP 4.0).** D-111 stands: native forward with the dev-CA `destFingerprint`, with the P0-3a conditions below. Its UDP binds on 0.0.0.0 and `::` need an explicit owner decision before WP 4.0: accept them (the two firewall rules Windows created are an accident, not a control, and should be removed by an administrator), or use the **FFmpeg pump with `-tls_verify 0`, loopback only**, as the loopback fallback. P0-6 measured that fallback inside the G4 recovery criterion (8.7 s after a 30 s cut).
- **Production edges (P8, F18).** MediaRelay (bundled roots + host check) or the native forward with a fingerprint from signed desired state, as D-111 says. P0-3a adds one requirement for the native-forward option: the UDP binds must be acceptable on the customer LAN, or a MediaMTX version with a TCP-only forward destination must be approved. The FFmpeg pump stays a loopback-only tool.
- **Where the native forward is still used** (the P0-6 comparison, or a non-Windows edge):
  - set the edge's `udpMaxPayloadSize` to at least the largest camera RTP packet plus 10;
  - run it only where binding UDP on all interfaces is harmless.
- **Contract for the media-agent hook:**
  - Deny with 401 or 403. Never answer 2xx to anything not allowed, including the empty-credential first call.
  - Treat `token` as the password.
  - Do not use `protocol` to tell RTSPS from RTSP.
  - Correlate `id` with the API's conns and sessions.
  - Revoke by kick plus deny.
- **Keep MediaMTX at `logLevel: info` or higher** wherever credentials are real.

## Spike P0-3b findings (2026-11-27, PASS-SIMULATED; docs/evidence/spikes/P0-3b.json)

**Setup.** The cloud MediaMTX 1.21.4 pulls the P0-2 mock as an RTSP source over TCP with Digest; there is no edge and no forward. WHEP runs on 127.0.0.1:8889 and ICE on UDP 127.0.0.1:8189 only (`webrtcIPsFromInterfaces: false`, `webrtcAdditionalHosts: [127.0.0.1]`, no ICE servers, no TCP ICE). The viewer is the installed Edge 158, headless, driven by Playwright 1.65.2 (`channel="msedge"`, sandbox kept). Edge runs our own WHEP page (`tests/spikes/whep_client.py`, reusable by P0-8): an `RTCPeerConnection` with no ICE servers, a recvonly video transceiver, and a POST to `/cam1/whep` with Basic auth. All 7 proofs pass.

- **No Edge switch is needed.** In its default mode (no camera permission), Chromium binds its ICE sockets to `0.0.0.0` and `::`. Its connectivity checks still reach MediaMTX's only candidate (host 127.0.0.1:8189/udp), so the pair is local prflx 127.0.0.1 to remote host 127.0.0.1:8189. MediaMTX logs the same pair, and so do its API and its session. `--allow-loopback-in-peer-connection` was never needed.
- **Playback.**
  - The first frame arrived 1.56 s after `start()`. That breaks down as about 0.87 s for the first `createOffer` in a fresh browser, ICE connected at 1.11 s, then waiting for the next IDR (GOP 2 s).
  - The 30 s watch decoded 300 of 300 frames at 640x360 H.264 (42e01f): 0 dropped, 0 lost, 0 freezes, and `currentTime` advanced 30.0 s.
  - WHEP answers 201 with a `Location` header, and DELETE returns 200 and removes the session. A request without credentials or with a wrong password gets 401.
- **Resources.** The Edge tree used about 420-446 MB private and about 7 % of one core. The cloud MediaMTX used about 0.2 % CPU.
- **The page must be same-origin with WHEP.** Playwright loads `http://127.0.0.1:8889/` (a 404) and replaces the document with `set_content`. This keeps the WHEP POST same-origin on loopback, so there is no CORS preflight and no local-network-access prompt.
- **Server side is loopback only.** In 270 psutil samples, the cloud MediaMTX's only UDP socket was 127.0.0.1:8189. No process of the media stack bound a non-loopback address, and no Windows Firewall rule was added (D:\AI Vision rules stayed at 2, and the total stayed at 811).
- **Edge itself is not loopback-only.** This is browser behaviour, not a MediaMTX setting. It binds:
  - ICE UDP on `0.0.0.0` and `::` (ephemeral ports);
  - an mDNS responder on `0.0.0.0:5353` and `:::5353`, which hides host candidates behind `.local` names;
  - QUIC sockets.

  It also opens outbound HTTPS to Microsoft services, despite Playwright's `--disable-background-networking`. Edge's installed mDNS rule covers port 5353, and no prompt or rule appeared.
- **Hardened switches** (`whep_client.HARDENED_SWITCHES` / `HARDENED_FEATURES`):
  - The switches are `--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1`, `--disable-quic`, and `WebRtcHideLocalIpsWithMdns` merged into Playwright's own `--disable-features` list, because Chromium keeps only the last such switch.
  - They remove the mDNS responder, QUIC and the network service's internet traffic. The ICE sockets on `0.0.0.0` and `::` remain, as does one connection made by the browser process itself.
  - Without mDNS, the offer carries the PC's real IPv4 and IPv6 addresses.
  - `--force-webrtc-ip-handling-policy=disable_non_proxied_udp` had no visible effect in Edge 158 (exploration), so Edge cannot be pushed to TCP ICE this way.

**Consequences for P0-8 and later.** Use `whep_client.cloud_whep_config` (`WEBRTC_LOOPBACK`) and the same-origin page. Run the Edge tile with the hardened switches so it stays off the internet during footprint runs, and budget about 450 MB for one headless Edge tile. "Loopback only" can be enforced for MediaMTX and our own processes, not for a browser's ICE sockets. For real viewers, the server must advertise a reachable host or a TURN server, which is a later decision.
