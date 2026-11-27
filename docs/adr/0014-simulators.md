# ADR 0014: Simulators

- **Status:** Accepted
- **Date:** 2026-11-26
- **Source:** decision log entries below (the log is authoritative; this ADR records them for the repository history).

## Context and decision

No decision topic matched; see the decision log.

## Consequences

Enforced by the tests named in the decisions and the acceptance matrix. A change needs a superseding decision and a new ADR revision.

## Spike P0-2 findings (2026-11-27, PASS-SIMULATED, docs/evidence/spikes/P0-2.json)

The mock recorder is one MediaMTX 1.21.4 instance, with no FFmpeg process. MediaMTX's documented `alwaysAvailable: true` + `alwaysAvailableFile: <mp4>` (path settings) plays the clip on an endless real-time loop while no publisher is connected. Config: `tests/spikes/media_helpers.py` `mock_recorder_config()`.

- **Listeners.** RTSP on 127.0.0.77:10554 only; the API on 127.0.0.1:29997. TCP only (`rtspTransports: [tcp]`), and a UDP SETUP gets 461.
- **Auth.** `rtspAuthMethods: [digest]`, with one read-only user whose password is random per run and kept in `.local`. MediaMTX offers only MD5, with realm `ipcam`. A wrong password gets 401, and so does the right password sent as Basic.
- **Paths.** Hikvision-style `Streaming/Channels/101` (main) and `Streaming/Channels/102` (sub).
- **Clips.** Shared synthetic clips in `.local\media`: testsrc2 encoded with libopenh264, Constrained Baseline, 10 fps, GOP 20, no B-frames, 30 s. Main is 640x360 at about 500 kb/s; sub is 320x180 at about 150 kb/s. Re-encoding gives byte-identical output.
- **120 s read of both paths.** RTP timestamps advanced exactly 0.1 s per frame across every loop point, with no sequence loss. Decoded pictures repeated exactly every 300 frames. The largest frame-arrival gaps in the evidence run were 0.22-0.32 s (docs/evidence/spikes/P0-2.json). An earlier 0.109 s idle-PC figure came from an exploration run whose record was not kept, so it is withdrawn (close-out review, 2026-11-27). In the evidence run, other programs pulled system RAM down to 57 MB available and the largest gap rose to 0.32 s, still far under the 2 s limit.
- **Resources.** MediaMTX used at most 70 MB private memory and 0.5-3.5 % CPU.

The FFmpeg variant also works: an `-re -stream_loop -1 -c copy` publisher sends to an inner MediaMTX on 127.0.0.1:10555, and a facade on 127.0.0.77:10554 re-serves it. This was a 12 s smoke test, not a proof. Use it only where a live publisher is needed, for example to simulate the source dropping. Mock-recorder results stay capped at PASS-SIMULATED.
