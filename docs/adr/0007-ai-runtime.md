# ADR 0007: AI runtime

- **Status:** Proposed: P0-4 benchmark recorded 2026-11-27 (OpenVINO preferred on this PC); final choice by the P6 evaluation rows (WP 6.2, WP 6.5b)
- **Date:** 2026-11-26
- **Source:** decision log entries below (the log is authoritative; this ADR records them for the repository history).

## Context and decision

- **D-105 Capacity model** (P0, P9): Every number in docs/capacity/model.json is tagged L (list), E (estimate) or M (measured); SCALABILITY_PLAN tables are generated. Node cap 300 publishers + 300 readers (WHEP+HLS+AI) per 8 vCPU is an estimate until L4-A; max_publishers is also bounded by 10 s / (2 x p99_hook). AI inputs default to the pinned f32 latency (34.2 ms); bf16 is a sensitivity row needing its own ai_evaluations variant; processes per host are stated. *Why:* Brief B 27; no MediaMTX benchmark exists. *Replaces:* from scale-D1, scale-D2.
- **D-126 Unsupported model reports** (P5): edge_diagnostics kind=compat, downloadable or attached to a support ticket on explicit click; no host, user or secret; serial hashed. No new table. *Why:* Reuse existing entities. *Replaces:* from edge-D18.
- **D-173 Detector** (P0, P6): YOLOX-Tiny 416, OpenVINO or ORT by benchmark, precision pinned f32. Approve is blocked while hash_origin=mirror; hash the first-party file and require equality. *Why:* Clean lineage; verified bytes. *Replaces:* Closes ai-C11; from ai-D8.
- **D-182 Model rollout** (P6, P10): platform.ai_rollouts: draft, shadow, canary, full, superseded, rolled_back, resolved in ai_claim. P6 has one seeded full rollout row plus rollback-to-previous-model; shadow and canary DEFERRED(P10) until >= 20 real cameras. *Why:* Brief B 13. *Replaces:* from ai-D13.

## Consequences

Enforced by the tests named in the decisions and the acceptance matrix. A change needs a superseding decision and a new ADR revision.

## Spike P0-4 findings (2026-11-27, PASS-SIMULATED, 13 of 13 proofs; docs/evidence/spikes/P0-4.json)

**Setup.** The input is synthetic frames only, so the status is capped at PASS-SIMULATED. This run supports no accuracy claim, and every latency number is tag M for this PC only, never a capacity figure.

- **Model.** `yolox_tiny.onnx` from YOLOX 0.1.1rc0, 20,219,662 bytes.
  - Its SHA-256 `427cc366…b0f7` equals both the pin and lock entry T7. That is the first-party file from the GitHub release matching the hash that three mirrors agree on, so the equality D-173 requires holds for this file.
  - Every one of the 24 worker processes hashed the file again just before loading it.
- **Runtimes.**
  - *OpenVINO 2026.4.1:* CPU, `INFERENCE_PRECISION_HINT=f32`, `PERFORMANCE_HINT=LATENCY`, `INFERENCE_NUM_THREADS` = 1, 2 or 4. The compiled model reports exactly that, with 1 stream.
  - *ONNX Runtime 1.32.0:* `CPUExecutionProvider` only, `intra_op_num_threads` = 1, 2 or 4, `inter_op_num_threads=1`, sequential, `ORT_ENABLE_ALL`. Telemetry events disabled.
- **Host.** Intel i5-1135G7 laptop (4 cores, 8 threads, no BF16 capability, so f32 is also its native precision), 7.97 GB RAM, on mains power, Windows 11. OpenVINO also lists the Iris Xe GPU; it was not used.
- **Frames.** 8 seeded 640x360 BGR images (noise plus filled rectangles), letterboxed the YOLOX way: scaled to 416x234, placed top-left, rows 234-415 filled with 114, BGR kept, float32 0..255, no mean/std, NCHW. A pure blue and a pure red marker prove the channel order.
- **Method** (`tests/spikes/test_p0_4_detector_benchmark.py`, worker `tests/spikes/detector_bench_worker.py`):
  - one process per backend, thread count and pass, started one after another; each process imports only its own runtime;
  - 4 passes in alternating order (OV first with threads ascending, then ORT first with threads descending);
  - 20 warm-up inferences, then 200 timed. Timing covers only the runtime call (input binding, inference, output copy), never the preprocessing;
  - peak private memory is the worker's own PeakPagefileUsage;
  - workers run with `OPENBLAS_NUM_THREADS=1`.

**Tensor contract.** Both runtimes report the same tensors, identically in all 24 runs.

| | OpenVINO 2026.4.1 | ONNX Runtime 1.32.0 |
|---|---|---|
| Input | `images` [1, 3, 416, 416] f32 | `images` [1, 3, 416, 416] f32 |
| Output | `output` [1, 3549, 85] f32 | `output` [1, 3549, 85] f32 |

**Output layout, decoded once.**

- 3549 anchors = 52x52 (stride 8) + 26x26 (stride 16) + 13x13 (stride 32). 85 channels = 4 box + 1 objectness + 80 classes.
- The box channels are **raw grid offsets**: median |xy| is 0.57 and the range is -1.97 to 3.21. Objectness and class scores are already sigmoid, in [0, 1]. The grid/stride decode puts 100 % of the box centres inside the canvas.
- On synthetic frames the top score is 0.022, and no anchor reaches 0.3. That is expected, and it is not an accuracy result.

**Numerical agreement.** All 24 runs were compared with OpenVINO at 1 thread on the same frame:

- maximum absolute difference 5.4e-5 on raw box values and 4.4e-6 on scores;
- the same top-5 anchors;
- each backend is bit-identical across thread counts and passes.

**Latency and memory** (final run, 4 passes x 200 = 800 timed inferences per row):

| Backend, threads | p50 ms | p95 ms | mean ms | p50 range across passes | CPU-ms per inference | Peak private MB |
|---|---|---|---|---|---|---|
| OpenVINO, 1 | 81.08 | 110.04 | 85.53 | 78.9-85.9 | 84.8 | 195.7 |
| OpenVINO, 2 | 46.19 | 75.94 | 51.69 | 44.0-51.3 | 96.7 | 197.3 |
| OpenVINO, 4 | 23.29 | 35.80 | 25.43 | 22.2-25.3 | 94.9 | 197.9 |
| ONNX Runtime, 1 | 75.98 | 101.12 | 79.49 | 74.3-80.2 | 78.8 | 130.5 |
| ONNX Runtime, 2 | 47.81 | 75.39 | 51.82 | 46.0-52.5 | 102.7 | 129.2 |
| ONNX Runtime, 4 | 39.26 | 60.01 | 41.14 | 37.8-41.6 | 157.1 | 128.9 |

- **When one backend counts as faster.** It must win p50 in every pass, and the pooled p50 by at least 5 %.
  - *1 thread:* ONNX Runtime is faster (4 of 4 passes, 6 %).
  - *2 threads:* no consistent difference (OpenVINO won 3 of 4 passes, by 3 %).
  - *4 threads:* OpenVINO is faster (4 of 4 passes, 41 %).
- **Run-to-run variance.** Two earlier runs used the same code with 2 passes each (evidence `earlier_runs_same_code`). Pooled p50 in ms for runs 1 / 2 / final:

  | Threads | OpenVINO | ONNX Runtime |
  |---|---|---|
  | 1 | 89.2 / 97.9 / 81.1 | 86.0 / 79.0 / 76.0 |
  | 2 | 45.9 / 49.6 / 46.2 | 54.0 / 49.2 / 47.8 |
  | 4 | 22.4 / 24.7 / 23.3 | 39.0 / 40.5 / 39.3 |

  Only the 4-thread gap held in every pass of every run: OpenVINO had 0.58-0.61x the ONNX Runtime p50. The 1- and 2-thread results were not stable:
  - *1 thread:* ONNX Runtime led by 19 % in run 2 and 6 % in the final run, but split the passes in run 1.
  - *2 threads:* OpenVINO led by 15 % in both passes of run 1; the two tied in run 2 and in the final run.
- **Tails.** During passes C and D other programs on the PC were taking memory and CPU: available memory before each worker fell from 1,080-1,430 MB (passes A, B and the start of C) to 890-980 MB (pass D), with a 665 MB minimum, and some workers averaged only 1.6 of 2 or 3.5 of 4 busy cores. OpenVINO's 4-thread p95 was 24.5-24.8 ms in passes A and B, but 48.5-49.8 ms in C and D. The pooled p95 values include that contention.
- **CPU cost.** ONNX Runtime's intra-op pool spin-waits, so its CPU time per inference rises with threads: 79, then 103, then 157 ms. OpenVINO stays at 85-97 ms. At 4 threads OpenVINO uses 40 % less CPU per inference than ONNX Runtime.
- **Memory.**
  - Peak private per process: OpenVINO 194.6-197.9 MB, most of it from compiling; ONNX Runtime 127.1-130.5 MB. Peak working set: 222 MB and 146 MB.
  - Both are below the manifest estimate of 250-450 MB per backend.
  - Load time: OpenVINO 43-54 ms to read plus 248-330 ms to compile; ONNX Runtime 57-100 ms to create a session.
- **numpy's OpenBLAS commits a buffer per thread at import.**
  - With the default of 8 threads, `import numpy` commits 245 MB private; with `OPENBLAS_NUM_THREADS=1`, 21 MB. That is about 32 MB per thread, while the working set stays near 31 MB.
  - Commit counts toward the RAM guard's 90 % refusal. It also explains why the heavy-lock tree peak (451.3 MB: the pytest parent at 273 MB plus one worker) is far above any single worker's peak.
- **Against the capacity pin.** OpenVINO at 2 threads on this laptop has a p50 of 46.2 ms, against the pinned 34.2 ms (tag L, measured on a third-party host). The capacity model keeps the pinned default.

### Proposed default for P6 (the decision log stays authoritative; P6 evaluation rows decide)

- **Default: OpenVINO 2026.4.1 on CPU.**
  - Settings: `INFERENCE_PRECISION_HINT=f32` (D-173), `PERFORMANCE_HINT=LATENCY`, an explicit `INFERENCE_NUM_THREADS`, and one compiled model with one reused infer request per worker.
  - Why:
    - The only difference that held in every pass of every run is at 4 threads. There OpenVINO has 0.58-0.61x the latency and uses 40 % less CPU per inference.
    - At 2 threads, the capacity model's pinned configuration, the two backends are equal within run-to-run noise, so choosing OpenVINO costs nothing there.
    - Supply chain: the onnxruntime upstream repository vanished on 2026-11-17. The manifest keeps ONNX Runtime hash-pinned and "never the only option", so it should not become the default.
- **Keep ONNX Runtime 1.32.0 as the tested second backend** behind the same interface. It has the same tensor contract, and its outputs match OpenVINO's within 5.4e-5. It is the better fit:
  - when memory is tight, at about 67 MB less peak private per process;
  - possibly for one thread per worker: it was 6-19 % faster at 1 thread in two of three runs and tied in the third, with about 7 % less CPU. If P6 settles on single-thread workers, rerun this comparison on the target host before fixing the default.
- **Consequences for P6 (WP 6.2):**
  - *Preprocessing contract:* letterbox placed top-left with pad 114, BGR, float32 0..255, no mean/std. The 0.1.1rc0 weights use no normalisation.
  - *Postprocessing:* the host must run the YOLOX grid/stride decode and NMS, because the graph outputs raw box offsets with sigmoid already applied to objectness and class scores.
  - *Worker processes:* set `OPENBLAS_NUM_THREADS=1` (or the equivalent) in AI workers.
  - *Registry:* benchmark cells stay "not measured yet" until an evaluation row exists.
- **Not settled here:**
  - accuracy (WP 6.5b evaluation rows);
  - real decoded video (P0-8, B4);
  - the production host CPU;
  - several workers or streams per host (`NUM_STREAMS` > 1 or the THROUGHPUT hint);
  - ONNX Runtime with intra-op spinning turned off;
  - the GPU and int8.

## Spike P0-8 findings (2026-11-27, PASS-SIMULATED, 17 of 17 proofs; docs/evidence/spikes/P0-8.json, docs/evidence/ram.json)

**Setup.** P0-8 ran the whole of Profile M on this PC for 10 minutes. The AI stand-in (`tests/spikes/standins/ai_standin.py`) read the cloud MediaMTX path over RTSP/TCP: synthetic 640x360 at 10 fps from the mock recorder, through the edge and the FFmpeg pump. FFmpeg decoded the stream and piped raw BGR 416x234 frames. The stand-in sampled 3 fps and ran OpenVINO 2026.4.1 YOLOX-Tiny (CPU, 2 threads, f32, LATENCY hint, `OPENBLAS_NUM_THREADS=1`).

**How frame age was measured.** Frame age runs from the moment a picture leaves the mock recorder to the end of inference plus head decode for that picture:

- the picture is identified at the recorder by its slice-NAL hash, and in the AI stand-in by the MD5 of its raw frame;
- every timestamp is `time.monotonic()` (QueryPerformanceCounter), which is one clock across all processes;
- a real camera's capture and encode delay is not included.

**Decoder settings decide the frame age** (exploration runs `.local/runs/P0-8-explore*-*.json`; cloud arrival -> raw frame read from the pipe; latency moves in whole frames at 10 fps):

| FFmpeg 9 configuration | Median delay |
|---|---|
| defaults (frame threading) + `fps=3` filter | 1.30 s |
| `-fflags nobuffer -flags low_delay -threads 1` + `fps=3` filter | 0.50 s |
| same + `select` (~3 fps) | 0.40 s |
| same, output `-r 3 -fps_mode cfr` | up to 2.8 s |
| same, every frame piped, 3 fps sampled by the worker | **0.20 s** |

- In the full stack, the `fps=3` filter variant gave a frame-age p95 of 1.18 s. That fails the 1.0 s bound, so the variant was kept only as an option (`--sample-in ffmpeg`).
- **With the worker sampling 3 fps itself, Profile M met GOV-04.** Over 600 s and 1,792 inferred frames (0 unmatched):
  - frame age p50 / p95 / max: 0.38 / 0.63 / 1.19 s;
  - the edge plus FFmpeg pump hop: 0.10 s;
  - cloud to pipe (AI decode): 0.20 s;
  - pipe to inference done: 0.08 s p50, 0.32 s p95.

**Inference inside the full stack.**

- OpenVINO at 2 threads ran at p50 / p95 77.8 / 289.8 ms, against 46.2 / 75.9 ms in isolation (P0-4). The cause is CPU contention: system CPU averaged 41 % and peaked at 99.7 %, with the owner's Chrome and other programs also running.
- 14 of about 1,800 ticks were skipped, and 379 frames were replaced in the mailbox while inference was busy.
- The AI stand-in peaked at 156.7 MB private and its FFmpeg decoder at 25.3 MB.

**Consequences for P6 (WP 6.2):**

- decode with `-flags low_delay -threads 1`. FFmpeg's default frame threading alone adds about 1.1 s;
- pipe every decoded frame and sample to the configured fps in the worker, through a one-slot mailbox. Do not use FFmpeg's `fps` filter or output `-r`;
- report `decode_fps`, `sampled_fps`, mailbox drops and frame age as the AI annex specifies;
- budget for inference p95 to be several times the isolated benchmark when the worker shares a laptop-class CPU.
