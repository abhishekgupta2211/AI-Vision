# ADR 0005: Edge pump

- **Status:** P0-6 findings recorded 2026-11-27. The rtt250 fallback (required WP 4.5 re-measure) was Accepted by the owner on 2026-11-27 (decision C-2); C-2 covers only that condition. The P4 default pump stays Proposed until decision C-4, due before WP 4.0 (D-111).
- **Date:** 2026-11-26
- **Source:** decision log entries below (the log is authoritative; this ADR records them for the repository history).

## Context and decision

- **D-143 One forwarded profile** (P4): Exactly one profile per camera (live_profile, default sub), used for live, AI and recording, stated in UI. A second forward is DEFERRED(P11b). Main-stream forwarding for AI is a priced option decided after P9 footage. *Why:* Bandwidth and recorder sessions (H13). *Replaces:* Closes media-C6, scale-C8; from media-D15.
- **D-197 Forwarding schedules** (P5): Cloud enforces stop by assignment, epoch and kick even if control is down. Override <= 24 h never beats the master switch. No early start; video may appear up to 15 s late. Status disabled(schedule), excluded from uptime. *Why:* Schedules can be privacy rules. *Replaces:* from ops-D5, ops-D6.

## Consequences

Enforced by the tests named in the decisions and the acceptance matrix. A change needs a superseding decision and a new ADR revision.

## Spike P0-6 findings (2026-11-27, FAIL on one link-fidelity proof, 13 of 14 proofs pass; docs/evidence/spikes/P0-6.json)

**Setup.** This is the P0-3a stack on loopback, with MediaMTX 1.21.4 throughout. Every component is simulated (mock recorder, synthetic 10 fps video, loopback network, shaper), so the result is L1 only and makes no capacity claim.

- **Path.** mock recorder (127.0.0.77:10554) -> edge MediaMTX (18554) -> TCP shaper (127.0.0.1:18322) -> cloud RTSPS (127.0.0.1:8322).
- **Shaper.** `tests/spikes/tcp_shaper.py` is a Python asyncio relay that never decrypts the TLS. It applies:
  - one token bucket for the uplink, which throttles through TCP flow control and never drops packets;
  - a per-direction one-way delay plus jitter, with bytes kept in order;
  - a blackhole for link cuts.
- **The two pumps** (as in P0-3a):
  - *Native forward:* `forward` with `destFingerprint`, edge `udpMaxPayloadSize: 1472`.
  - *FFmpeg pump:* `runOnAvailable` + `runOnAvailableRestart`, `-rtsp_transport tcp -an -c copy`, `-tls_verify 0`.
- **Measurement.** Python RTSP/TCP readers on the edge and the cloud hash every access unit, so each cloud frame is matched with the same frame at the edge. That gives the end-to-end delay, continuity and the intact-frame share.
- **Recovery** means the first moment after a restore from which the next 5 s of cloud frames have no gap over 1 s, and at least 95 % of them are intact and at most 2 s old.

**Bitrate measured first** (unshaped, through the shaper):

- main stream 101: 519.5 kb/s through the native forward, 515.8 kb/s through the FFmpeg pump;
- sub stream 102: 159.4 and 159.2 kb/s.

**Case A: main stream throttled to 0.7 x bitrate for 180 s, then the throttle is lifted, then the link is cut for 30 s.** One pump at a time, one run.

| | Native forward | FFmpeg pump |
|---|---|---|
| Throttle limit | 363.6 kb/s | 361.0 kb/s |
| Teardowns under the throttle | 4 in 180 s = 1.33/min: edge "write queue is full", reconnect about 5 s later. Cloud path never not-ready, longest reader gap 1.5 s | 0 |
| Bytes delivered / offered during the throttle | 70.1 % | 69.8 % |
| Edge frames reaching the cloud intact | 68.7 % | 69.3 %; the edge discarded 1,592 frames ("reader is too slow") for the pump's reader |
| End-to-end delay during the throttle, p50 / p95 / max | 6.7 / 12.9 / 14.7 s: saw-tooth, each teardown drops the backlog | 27.0 / 34.4 / 35.0 s: the backlog only grows |
| Live again after the throttle is lifted | 0.06 s | 0.37 s, after a burst of 210 stale frames up to 34.4 s old |
| Live again after the 30 s cut (the cloud drops the publisher after its 10 s read timeout) | 0.55 s (cloud API ready 0.45 s) | 8.7 s (API ready 8.4 s): FFmpeg exits during the cut, MediaMTX restarts it, and it probes its input again |
| G4 kill-link recovery (<= 30 s; target <= 20 s) | meets both | meets both |

**Case B: rtt250, 600 s per sub-case, sub stream 102.**

- Both pumps ran on the link at once, with 1 and then 4 copies per pump (2 and 8 streams). The uplink was capped at 2 x the total wire bitrate: 637 and 2,549 kb/s.
- **Teardowns:** 0 for both pumps in both sub-cases. Each path kept one RTSPS publisher session for the whole 600 s. The raw counters show a 0.1/min for FFmpeg with 1 stream, and destroy lines at the end of the window; both are artefacts and are explained in the evidence notes.
- **Cloud continuity:** no gap over 2 s anywhere (largest 0.25 s). 100 % of frames intact, 10.0-10.1 fps on every path.

| End-to-end delay (p50 / p95, steady state from 10 s on) | Native forward | FFmpeg pump |
|---|---|---|
| 1 stream per pump | 140 / 155 ms | 241 / 256 ms |
| 4 streams per pump | 141 / 158 ms | 241 / 277 ms |

- **FFmpeg start-up cost.** The cloud path is ready 5.3-5.5 s after the edge starts (native 1.9-2.1 s). Its first 33-46 frames per path are up to 5.0 s stale; it is live 1.1-1.6 s after ready.
- **FFmpeg's extra delay.** The pump adds about 100 ms over the native forward. Case A's unshaped baseline shows the same gap: 101 ms vs 0.7 ms p50.
- **Failed proof: the link was harsher than rtt250.** The shaper's realised one-way delay was p50 137-138 ms (p5 115, p95 154-155 ms), above the 125 +- 10 ms bound, so the RTT was about 270 ms rather than 250 ms. The likely causes are in-order release biasing burst delay upward, plus Windows timer granularity. The proof stays failed, and the uplink cap was respected. Because the link was harsher than specified, the stability result probably holds for rtt250 too, but that is an inference, not a measurement. **Fallback for the failed condition (Accepted by the owner on 2026-11-27, decision C-2):** the exact rtt250 case is re-measured in WP 4.5 (AC-17 includes a recorded rtt250 case) on the pump chosen at WP 4.0, after the shaper's in-order jitter model is corrected; or (not chosen) the owner waives the exact-rtt250 condition for G0-core. The owner chose the WP 4.5 re-measure; the WP 3.3 fault proxy must first realise 125 +- 10 ms one-way under in-order release. P0-6 evidence now records FALLBACK-ADR (proofs unchanged, 13 of 14).

**Which pump recovers better: the native forward.**

- It is live again 0.55 s after a 30 s cut, against 8.7 s for the FFmpeg pump.
- When a throttle is lifted, both catch up within 0.4 s. But under a sustained throttle the native forward's backlog stays bounded (at most 14.7 s stale), because its write-queue overflow forces a reconnect. FFmpeg's backlog grows to 35 s.
- It also adds about 100 ms less delay, starts about 3.4 s sooner, and is the only pump that can pin the cloud certificate.
- Both pumps meet the G4 recovery criterion. So, by D-015, F18/F19 stay in P8 and do not move before G4-core.

**Under a sustained throttle below bitrate, neither pump gives usable live video.** About 30 % of frames are lost and the delay is 7-35 s. This is a product problem, not a pump problem. The edge has to detect and report a degraded uplink: native "write queue is full" errors, edge "reader is too slow" discards, or rising frame age. One sub profile per camera (D-143) keeps the needed uplink low.

### Proposed default for P4 (still Proposed: decision C-4 before WP 4.0; consistent with the accepted ADR 0004 fallback and D-111; the decision log stays authoritative)

- **P4 loopback G4-core (WP 4.0): native forward with the dev-CA `destFingerprint`**, as D-111 states. It recovers best (0.55 s vs 8.7 s after a 30 s cut) and is the only pump that pins. The P0-3a conditions apply:
  - set the edge's `udpMaxPayloadSize` to at least the largest camera RTP packet plus 10;
  - every connection attempt first offers UDP and binds UDP on 0.0.0.0 and `::`. **This needs an owner decision before WP 4.0.** The two inbound Block rules Windows created for `mediamtx.exe` during P0-3a are an accident, not a mitigation, and are not relied on here.
- **Loopback fallback: the FFmpeg pump with `-tls_verify 0`, loopback only.** It is TCP only and meets G4 (8.7 s after a cut, inside the 20 s target). Its costs: about 8-9 s of extra recovery after a cut, about 100 ms of extra delay, about 5 s of stale frames at every (re)start, an unbounded backlog under a sustained throttle, and no server authentication. It is used if the owner does not accept the native forward's UDP binds.
- **Production media TLS stays a P8 decision (F18):** MediaRelay or the native forward with a fingerprint from signed desired state (D-111). The FFmpeg pump is not a production option on Windows, because schannel can only trust the OS store (ADR 0004).
- **Not settled here:**
  - real uplinks that drop packets;
  - the edge `writeQueueSize` tuning that sets how often the native forward resets under a throttle;
  - real camera bitrates and packet sizes;
  - the exact rtt250 case: a **required** re-measure in WP 4.5 (AC-17) on the pump chosen at WP 4.0, after the WP 3.3 fault proxy realises 125 +- 10 ms one-way under in-order release (owner decision C-2; not optional, not waived);
  - production media TLS mode (P8, F18).
