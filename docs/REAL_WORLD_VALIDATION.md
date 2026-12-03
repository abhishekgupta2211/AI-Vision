# Real-world CCTV validation procedure (L2 + L3)

> **Status: PROCEDURE ONLY — NOT YET EXECUTED.** Everything to date is L1 (this development PC): mock recorder, synthetic `testsrc2` video, loopback MediaMTX, no real NVR, no WAN. This document is the step-by-step plan to validate on real hardware and a real remote network. **No result here may be recorded as PASS until the step is actually run on the stated hardware/network.** Do not claim remote-country connectivity works until it is tested on a separate network (owner rule).

## 0. What the audit says you must account for before you start

These are real gaps found by source inspection; the procedure works around them honestly:

| Gap (from code audit) | Effect on this procedure |
|---|---|
| **No real-vendor NVR adapters** — only `mock` and `generic_rtsp` exist (ONVIF/Hikvision-ISAPI/Dahua are not implemented). | You must use `--adapter generic_rtsp` and **hand-enter the exact RTSP channel paths** for the Hikvision/Dahua NVR. There is no ONVIF auto-discovery. |
| **No Windows service / installer / packaging.** Only a console `python -m aivision_edge run`. | Keep it alive with a console window or a **Task Scheduler** entry (at logon, restart on failure). Not a true service yet. |
| **No host CPU/RAM telemetry on the edge.** | Measure edge PC CPU/RAM **manually** (Task Manager / `Get-Counter`) during the run; it is not reported to the cloud. |
| **AI accuracy unproven** — detection has only ever run on synthetic frames; no footage-based evaluation. | Person/intrusion results on real footage are **new evidence**. Record detections vs. a human count; do not assume the published latency implies accuracy. |
| **Publish ticket still on the FFmpeg command line** on the edge. | On a shared client PC, other local users could read it from the process list. Note it; it is an accepted limitation pending a relay. |
| **Object store is a filesystem stand-in** (no S3 yet). | Snapshots/clips persist on the cloud VM's local disk only. Fine for validation; not production durability. |

## 1. Hardware and network required

1. **One real NVR**: Hikvision (ISAPI/RTSP) **or** Dahua, firmware noted; a **low-privilege viewing account** created on it (never the admin account).
2. **Two or more real IP cameras** connected to the NVR (PoE or LAN), producing H.264 (ideally a sub-stream at ~512 kbps, 640×360–720p; **H.265 is not supported** by the forward path — set the sub-stream to H.264, no B-frames, GOP ≤ 2 s).
3. **A client PC** on the same LAN as the NVR, Windows 10/11, that will run the Edge Connector (Python 3.13 + the bundled FFmpeg under `.tools`).
4. **A separate internet connection** for the cloud server, in a different location/network from the client (ideally a different country, to meet the brief) — a cloud VM with a public IPv4 and UDP 8189 open for ICE.
5. **A browser PC on yet another network** (a third ISP / mobile hotspot) to prove remote viewing across networks.
6. Owner items still open: real recorders, cloud VM + domain + TLS, the second/third networks (C-4…C-8, see OWNER_DECISIONS.md).

## 2. The full chain to validate

```
Real IP camera → DVR/NVR → Edge Connector (client LAN) → secure outbound TLS →
cloud MediaMTX (ingest) → AI worker (inference) → event + snapshot → client browser (WHEP, remote network)
```

## 3. Cloud side — one-time setup (L3)

> This needs the cloud VM, domain and TLS (owner approval; **not yet done**). Until then, steps 5–8 can be rehearsed against the current loopback stack on one PC, but that is still L1, not L3.

1. Provision one VM (≈8 vCPU / 16 GB, public IPv4, UDP+TCP 8189 open, 443 open).
2. Deploy: PostgreSQL 18.7, the API (`/api/v1` + `/edge/v1`) on 443 behind a reverse proxy that sets the real client IP (Caddy template in `infrastructure/caddy/`; list it in `AIV_TRUSTED_PROXIES`), the internal API (private bind), MediaMTX 1.21.4 + the media agent, the AI worker, and the web app.
3. DNS: `app.`, `api.`, `<node>-<region>.ingest.`, `<node>-<region>.media.` with valid TLS certs.
4. Register a real tenant through `app.<domain>/register` (real mailbox).

## 4. Client side — install and pair the Edge Connector (L2)

On the client PC (same LAN as the NVR):

1. **"Install"** (no installer yet): copy the `edge-connector` tree + Python 3.13 + the `.tools/ffmpeg…` build onto the PC. For always-on, add a Task Scheduler job: *At log on → Start a program → `python -m aivision_edge run` → Restart on failure*.
2. **Pair** (bind to the correct tenant/site):
   ```
   python -m aivision_edge pair --api https://api.<domain> --code XXXX-XXXX --name "Store PC"
   ```
   In the dashboard, create the pairing code first; then type the **6-digit MATCH CODE** the CLI prints, to confirm. ✔ Verify: the edge shows **Online** on `/edges`, bound to the right site.
3. **Add the recorder** (generic RTSP; you supply the paths — there is no auto-discovery):
   ```
   python -m aivision_edge recorder add --host 192.168.1.100 --port 554 \
     --user <low-priv-user> --password-stdin --adapter generic_rtsp \
     --paths "Streaming/Channels/101,Streaming/Channels/102"   # Hikvision example; Dahua uses cam/realmonitor paths
   ```
   ✔ Verify: exactly **one** credentialed DESCRIBE hits the NVR (the canary rule — a wrong password must **not** lock the NVR account); the recorder + channels register in the cloud with the detected codec/size/fps.
4. **Enable forwarding** per camera in the dashboard, then run the agent with the real pump:
   ```
   python -m aivision_edge run --pump ffmpeg
   ```

## 5. Validate each hop (record PASS/FAIL per row, with the measured value)

| # | Check | How to verify | Evidence to record |
|---|---|---|---|
| 1 | NVR RTSP reachable | edge `recorder add` succeeds; OPTIONS unauthenticated, one Digest DESCRIBE | NVR model + firmware; the exact RTSP paths |
| 2 | Credentials safe | wrong password tried once does **not** lock the NVR account | NVR account still usable afterward |
| 3 | Secure forwarding | pump runs; cloud path becomes `ready`; **outbound 443 only** (no inbound opened on the client) | `netstat` shows only outbound; MediaMTX path ready |
| 4 | 2+ cameras at once | enable both channels; both play | both tiles decode; per-camera CPU on the edge |
| 5 | Live in remote browser | open the camera on the **third-network** PC; video plays over WHEP | glass-to-glass latency (stopwatch on a visible clock) |
| 6 | AI inference | with a real person in the zone, an event appears | detection count vs. a human tally; false positives |
| 7 | Event + snapshot | event row + snapshot in the browser; SHA-256 verified | snapshot opens; integrity check passes |
| 8 | Notification + lifecycle | bell alert; Acknowledge → Resolve | states change; audit recorded |
| 9 | Network interruption | pull the client's internet for 30–60 s, restore | edge reconnects automatically; browser player reconnects without a click; time-to-recover |
| 10 | Edge restart | reboot the client PC (or kill/restart the agent) | forwarding resumes; no re-pair needed |
| 11 | Revocation | revoke the edge in the dashboard | publisher + viewers kicked ≤ 5 s; the edge wipes its device secret and exits |
| 12 | Resource use | watch edge CPU/RAM (Task Manager) and cloud CPU during 6–10 | peak CPU/RAM per camera; AI inference ms/frame, fps achieved |

## 6. Performance measurements to capture

- **Latency**: point a camera at a running millisecond clock; compare on-screen vs. browser; record p50/p95 over ≥ 50 samples, per network.
- **AI inference**: frames/s actually analysed per camera, inference ms (p50/p95), CPU per camera; how many cameras one edge/one cloud AI host sustains before frames are dropped.
- **Uplink**: measured kbps per forwarded sub-stream; behaviour at the real site's upload speed and loss (the model warns the default sub-stream fails above ~1% loss at 250 ms RTT).
- **CPU/RAM**: edge and cloud, idle vs. N cameras — recorded manually (no telemetry yet).

## 7. What a clean result does and does not prove

- A green run proves **this specific NVR model + firmware + these cameras + these two networks**. It does **not** generalise to other vendors/firmware until each is run (per-model compatibility).
- Record every result in `docs/evidence/` as `PASS-REAL` **only** with an operator `run.json` (device, firmware, network, date). Simulated or loopback runs stay `PASS-SIMULATED` — never relabel them as hardware tests.

## 8. Known blockers to running this today

- No cloud VM / domain / TLS yet (owner: C-4…C-7).
- No real NVR or cameras on hand (owner: C-8 also covers evaluation footage for AI accuracy).
- No second/third network yet.
- Edge has no installer/service and no host CPU/RAM telemetry (implement before a real pilot, or operate manually as above).
