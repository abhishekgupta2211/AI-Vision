"""Spike P0-4: YOLOX-Tiny 416 detector benchmark on synthetic frames (docs/phases/PHASE0_SPIKES.md section 3).

Checks the model file hash against the pin (first-party bytes vs the mirror-agreed hash, D-173), then runs
tests/spikes/detector_bench_worker.py once per backend and thread count, sequentially, one backend per process:
OpenVINO 2026.4.1 (CPU, f32, PERFORMANCE_HINT=LATENCY, INFERENCE_NUM_THREADS) and ONNX Runtime 1.32.0
(CPUExecutionProvider, intra_op_num_threads) at 1, 2 and 4 threads. Each process warms up 20 inferences, times 200,
and reports p50/p95/mean latency, CPU time and its own peak private bytes (PeakPagefileUsage). Four passes in alternating
orders (A and C: OV then ORT, threads ascending; B and D: ORT then OV, threads descending) counterbalance drift on this
laptop; a backend counts as faster at a thread count only if it wins every pass by p50 and the pooled p50 by >= 5 %.
Synthetic frames only: seeded noise plus rectangles, YOLOX letterbox (pad 114, BGR, float32 0..255, no mean/std, NCHW).
No accuracy claim can come from these frames.

Run: scripts\\aiv.ps1 heavy -Label P0-4 -- .local\\.venv\\Scripts\\python.exe -m pytest tests\\spikes\\test_p0_4_detector_benchmark.py -q -s
Writes docs\\evidence\\spikes\\P0-4.json.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import psutil
import pytest

import detector_bench_worker as w
from evidence import ROOT, Evidence

MODEL = ROOT / ".tools" / "models" / "yolox_tiny-0.1.1rc0" / "yolox_tiny.onnx"
PIN_SHA256 = "427cc366d34e27ff7a03e2899b5e3671425c262ea2291f88bb942bc1cc70b0f7"
PIN_BYTES = 20219662
LOCK = ROOT / "scripts" / "toolchain.lock.json"
WORKER = Path(w.__file__).resolve()
RUN = ROOT / ".local" / "spikes" / "P0-4" / "run"
THREADS = (1, 2, 4)
WARMUP, ITERS = 20, 200
PINNED_DEFAULT_MS = 34.2  # docs/capacity/model.py detector_latency_ms_f32, tag L: OpenVINO 2 threads on a third-party host
PASSES = ("A", "B", "C", "D")
BACKENDS = ("openvino", "onnxruntime")
ORDER = [(p, b, t) for p in PASSES
         for t in (THREADS if p in ("A", "C") else tuple(reversed(THREADS)))
         for b in (BACKENDS if p in ("A", "C") else tuple(reversed(BACKENDS)))]
MARGIN = 0.05  # pooled p50 difference needed (with a win in every pass) before one backend counts as faster
EXPECT_IN = {"name": "images", "shape": [1, 3, 416, 416], "dtype": "f32"}
EXPECT_OUT = {"name": "output", "shape": [1, 3549, 85], "dtype": "f32"}
RESULTS: dict[str, dict] = {}
STATE: dict = {}
EV = Evidence("P0-4", "Do OpenVINO 2026.4.1 and ONNX Runtime 1.32.0 load the pinned YOLOX-Tiny 416 ONNX with the expected tensors, "
                      "and what f32 CPU latency (p50/p95 at 1, 2, 4 threads) and peak private memory does each backend need on this PC?",
              simulated=["synthetic frames: seeded random noise plus drawn rectangles letterboxed to 416x416 (no video clip, no camera footage); "
                         "latency of this fixed-shape CNN does not depend on content, but no accuracy or detection-quality claim can be made"])


def key(p: str, b: str, t: int) -> str:
    return f"{p}/{b}/t{t}"


def run_worker(p: str, backend: str, threads: int) -> dict:
    tag = f"{p}-{backend}-t{threads}"
    out, npy = RUN / f"{tag}.json", RUN / f"{tag}.npy"
    env = dict(os.environ)
    env["OPENBLAS_NUM_THREADS"] = "1"  # numpy's own BLAS pool: idle during inference, kept to one thread so it neither competes nor inflates memory
    args = [sys.executable, str(WORKER), "--backend", backend, "--threads", str(threads), "--model", str(MODEL),
            "--out", str(out), "--npy", str(npy), "--warmup", str(WARMUP), "--iters", str(ITERS)]
    avail_before = round(psutil.virtual_memory().available / 1048576)
    t0 = time.time()
    with open(RUN / f"{tag}.out.log", "w", encoding="utf-8") as so, open(RUN / f"{tag}.err.log", "w", encoding="utf-8") as se:
        proc = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=so, stderr=se, env=env, cwd=str(ROOT))
        STATE.setdefault("pids", []).append(proc.pid)
        try:
            code = proc.wait(timeout=600)
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(10)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(10)
    r = json.loads(out.read_text(encoding="utf-8")) if out.is_file() else {}
    r.update({"tag": tag, "pass": p, "exit_code": code, "wall_s": round(time.time() - t0, 1), "available_mb_before": avail_before,
              "stderr_tail": (RUN / f"{tag}.err.log").read_text(encoding="utf-8", errors="replace")[-400:]})
    return r


def pooled(b: str, t: int) -> np.ndarray:
    return np.array([float(x) for p in PASSES for x in RESULTS[key(p, b, t)].get("latency_raw_ms", "").split()])


def summarise() -> dict:
    table: dict = {}
    for b in BACKENDS:
        for t in THREADS:
            runs = [RESULTS.get(key(p, b, t), {}) for p in PASSES]
            if not all(r.get("latency_ms") for r in runs):
                continue
            a = pooled(b, t)
            cpu = [r["cpu_ms_per_inference"] for r in runs]
            table[f"{b}/t{t}"] = {
                "pooled": {"n": int(a.size), "p50": round(float(np.percentile(a, 50)), 2), "p95": round(float(np.percentile(a, 95)), 2),
                           "mean": round(float(a.mean()), 2)},
                "by_pass": {p: {k: r["latency_ms"][k] for k in ("p50", "p95", "mean")} for p, r in zip(PASSES, runs)},
                "pass_p50_range": [min(r["latency_ms"]["p50"] for r in runs), max(r["latency_ms"]["p50"] for r in runs)],
                "cpu_ms_per_inference_mean": round(sum(cpu) / len(cpu), 1), "cpu_ms_per_inference_by_pass": cpu,
                "peak_private_mb": max(r["peak_private_mb"] for r in runs), "peak_private_mb_by_pass": [r["peak_private_mb"] for r in runs],
                "peak_working_set_mb": max(r["peak_working_set_mb"] for r in runs),
                "load_ms_by_pass": [r["runtime"]["load_total_ms"] for r in runs]}
    return table


def propose(table: dict) -> dict:
    rows = {}
    wins = {b: 0 for b in BACKENDS}
    for t in THREADS:
        ov, ort = table.get(f"openvino/t{t}"), table.get(f"onnxruntime/t{t}")
        if not (ov and ort):
            continue
        p50 = {"openvino": ov["pooled"]["p50"], "onnxruntime": ort["pooled"]["p50"]}
        ov_pass_wins = sum(ov["by_pass"][p]["p50"] < ort["by_pass"][p]["p50"] for p in PASSES)
        faster = min(p50, key=p50.get)
        slower = max(p50, key=p50.get)
        margin = (p50[slower] - p50[faster]) / p50[slower]
        every_pass = ov_pass_wins == len(PASSES) if faster == "openvino" else ov_pass_wins == 0
        verdict = faster if (every_pass and margin >= MARGIN) else "no consistent difference"
        if verdict in wins:
            wins[verdict] += 1
        rows[f"t{t}"] = {"pooled_p50": p50, "pooled_p95": {"openvino": ov["pooled"]["p95"], "onnxruntime": ort["pooled"]["p95"]},
                         "openvino_faster_in_passes": f"{ov_pass_wins}/{len(PASSES)}", "pooled_margin": round(margin, 3),
                         "p50_ratio_ov_over_ort": round(p50["openvino"] / p50["onnxruntime"], 3),
                         "cpu_ms_per_inference": {"openvino": ov["cpu_ms_per_inference_mean"], "onnxruntime": ort["cpu_ms_per_inference_mean"]},
                         "faster": verdict}
    mem = {b: max(table[f"{b}/t{t}"]["peak_private_mb"] for t in THREADS if f"{b}/t{t}" in table) for b in BACKENDS}
    if wins["openvino"] != wins["onnxruntime"]:
        pick = max(wins, key=wins.get)
    else:
        pick = "no default from latency alone"
    return {"by_threads": rows, "consistent_wins": wins, "peak_private_mb_max": mem, "proposed_default": pick,
            "rule": f"a backend is faster at a thread count only if its p50 is lower in every one of the {len(PASSES)} passes and the pooled p50 "
                    f"margin is >= {MARGIN:.0%}; the proposed default has more such thread counts; provisional, P6 evaluation rows decide"}


@pytest.fixture(scope="session", autouse=True)
def bench():
    if RUN.exists():
        shutil.rmtree(RUN)
    RUN.mkdir(parents=True)
    vm = psutil.virtual_memory()
    bat = psutil.sensors_battery()
    scheme = subprocess.run(["powercfg", "/getactivescheme"], capture_output=True, text=True, stdin=subprocess.DEVNULL)
    EV.doc["env"].update({"ram_total_mb": round(vm.total / 1048576), "cpu_logical": psutil.cpu_count(), "cpu_physical": psutil.cpu_count(logical=False),
                          "power": {"battery_percent": getattr(bat, "percent", None), "plugged_in": getattr(bat, "power_plugged", None),
                                    "active_scheme": scheme.stdout.strip()[:160]},
                          "tools": {"numpy": np.__version__, "psutil": psutil.__version__}})
    try:
        yield
    finally:
        time.sleep(0.5)
        left = []
        for pr in psutil.process_iter(["pid", "name", "cmdline"]):
            try:
                if "detector_bench_worker" in " ".join(pr.info["cmdline"] or []):  # by command line: Windows reuses PIDs
                    left.append(pr.info["pid"])
            except psutil.Error:
                pass
        m = EV.doc["measurements"]
        EV.doc["adr"] = "docs/adr/0007-ai-runtime.md"
        m["cleanup"] = {"worker_processes_left": left, "workers_started": len(STATE.get("pids", [])),
                        "parent_loaded_runtimes": sorted(x for x in ("openvino", "onnxruntime") if x in sys.modules)}
        table = summarise()
        m["summary_ms"] = table
        if table:
            m["proposal"] = propose(table)
            ov2 = table.get("openvino/t2")
            m["comparison_to_pinned_default"] = {"pinned_ms": PINNED_DEFAULT_MS, "pinned_source": "docs/capacity/model.py (tag L, third-party host, OpenVINO 2 threads)",
                                                 "this_pc_openvino_t2_p50": ov2["pooled"]["p50"] if ov2 else None,
                                                 "note": "PC-only measurement (tag M); never a capacity figure"}
        m["runs"] = [{k: v for k, v in RESULTS[key(*o)].items() if k not in ("latency_raw_ms", "decode_frame0", "stderr_tail")} | {"order": i + 1}
                     for i, o in enumerate(ORDER) if key(*o) in RESULTS]
        m["raw_latency_ms"] = {key(*o): RESULTS[key(*o)].get("latency_raw_ms", "") for o in ORDER if key(*o) in RESULTS}
        EV.doc["notes"] = (
            f"One worker process per backend and thread count and pass ({len(ORDER)} processes: {len(PASSES)} passes x 2 backends x 3 thread counts, "
            "pass order alternating OV-first/threads-ascending and ORT-first/threads-descending), started one after another with a 3 s pause; "
            "each imports only its own runtime. Process identity is checked as (PID, creation time) because Windows reuses PIDs of exited processes "
            "(an earlier run of this test failed its first 'distinct PIDs' check for exactly that reason; nothing overlapped). Timing covers the runtime call only (input binding, inference, output copy "
            "into numpy): OpenVINO InferRequest.infer on one reused request, ONNX Runtime InferenceSession.run; preprocessing happens before timing. "
            "Peak private memory is the worker's own PeakPagefileUsage (psutil memory_info().peak_pagefile) read just before it exits, so it covers "
            "import, model load/compile, warm-up and timing; the heavy-lock run record adds the process-tree view (pytest parent + current worker). "
            "Worker env OPENBLAS_NUM_THREADS=1 (numpy is idle during inference). The pytest parent keeps numpy's default OpenBLAS pool, which "
            "commits a buffer per thread at import (measurements.numpy_import_commit), so the heavy-lock tree peak (parent + launcher + worker) "
            "is well above any single worker's peak. ONNX Runtime telemetry events were disabled in-process. "
            "OpenVINO lists a GPU device (Iris Xe) on this PC; it was not used (the decision pins f32 CPU). The CPU reports no BF16 capability, so "
            "f32 is also the native precision here. The heavy lock samples the process tree with WMI every 2 s, a small background CPU load during timing. "
            "Synthetic frames say nothing about detection quality: the decoded scores are reported only to show the layout decodes sensibly.")
        verdict = STATE.get("verdict", "Benchmark did not complete; see proofs.")
        failed = [p["name"] for p in EV.doc["proofs"] if not p["pass"]]
        if failed:
            verdict = f"NOT ALL PROOFS PASSED ({len(failed)} failed: {'; '.join(failed)}). " + verdict
        path = EV.write("PASS-SIMULATED", verdict)
        print(f"evidence -> {path}")


def test_model_hash_equals_pin():
    lock = next(t for t in json.loads(LOCK.read_text(encoding="utf-8"))["tools"] if t.get("id") == "T7") if LOCK.is_file() else {}
    t0 = time.perf_counter()
    digest = w.sha256_file(MODEL)
    size = MODEL.stat().st_size
    EV.doc["measurements"]["model"] = {"path": str(MODEL.relative_to(ROOT)), "bytes": size, "sha256": digest, "pin_sha256": PIN_SHA256,
                                       "lock_entry": {k: lock.get(k) for k in ("version", "url", "size", "sha256", "sha256_sources")},
                                       "hash_ms": round((time.perf_counter() - t0) * 1e3, 1),
                                       "hash_origin": "first-party file from the GitHub 0.1.1rc0 release, hashed here; pin = hash agreed by three mirrors"}
    assert EV.proof("model file SHA-256 equals the pin and the lock entry (first-party bytes == mirror-agreed hash), size 20,219,662 bytes",
                    digest == PIN_SHA256 == lock.get("sha256") and size == PIN_BYTES == lock.get("size"),
                    f"sha256 {digest}, {size} bytes; lock {lock.get('sha256')} / {lock.get('size')}")


def test_synthetic_preprocessing_is_yolox_letterbox():
    img = w.synthetic_frame(w.FRAME_SEED)
    x, r = w.letterbox(img)
    nh, nw = int(w.SOURCE_H * r), int(w.SOURCE_W * r)
    pad = x[0, :, nh:, :]
    # marker interiors in the resized image, 2 px inside the scaled edges so bilinear blending at the borders is excluded
    bx0, by0 = (int(np.ceil(v * r)) + 2 for v in w.BLUE_MARK[:2])
    bx1, by1 = (int(np.floor(v * r)) - 2 for v in w.BLUE_MARK[2:])
    rx0, ry0 = (int(np.ceil(v * r)) + 2 for v in w.RED_MARK[:2])
    rx1, ry1 = (int(np.floor(v * r)) - 2 for v in w.RED_MARK[2:])
    blue = x[0, :, by0:by1, bx0:bx1].reshape(3, -1)
    red = x[0, :, ry0:ry1, rx0:rx1].reshape(3, -1)
    same = w.letterbox(np.ascontiguousarray(img[:, :, :]))[0]
    square = w.letterbox(w.synthetic_frame(1, 416, 416))
    frames = w.synthetic_batch()
    checks = {"tensor_shape": list(x.shape), "dtype": str(x.dtype), "c_contiguous": bool(x.flags["C_CONTIGUOUS"]), "ratio": r,
              "resized_hw": [nh, nw], "pad_rows": [nh, 416], "pad_all_114": bool((pad == 114.0).all()),
              "value_range": [float(x.min()), float(x.max())], "integer_valued": bool((x == np.rint(x)).all()),
              "blue_mark_bgr_means": [round(float(v), 2) for v in blue.mean(1)], "red_mark_bgr_means": [round(float(v), 2) for v in red.mean(1)],
              "deterministic": bool(np.array_equal(x, same)), "square_416_source_ratio": square[1],
              "frames": len(frames), "frames_distinct": len({f.tobytes() for f in frames}) == len(frames), "tensors_sha256": w.tensors_sha256(frames)}
    STATE["tensors_sha256"] = checks["tensors_sha256"]
    EV.doc["measurements"]["preprocessing"] = {"source": f"{w.SOURCE_W}x{w.SOURCE_H} BGR uint8: uniform noise + 6-12 random filled rectangles + a blue and a red marker",
                                               "steps": "r = min(416/h, 416/w); bilinear resize (half-pixel centres) to (int(w*r), int(h*r)), rounded to uint8; "
                                                        "top-left on a 416x416 canvas filled with 114; BGR kept; float32 0..255; no mean/std; HWC -> NCHW",
                                               "checks": checks}
    ok = (checks["tensor_shape"] == [1, 3, 416, 416] and checks["dtype"] == "float32" and checks["c_contiguous"] and [nh, nw] == [234, 416]
          and checks["pad_all_114"] and checks["value_range"][0] >= 0 and checks["value_range"][1] <= 255 and checks["value_range"][1] > 1
          and checks["integer_valued"] and checks["blue_mark_bgr_means"] == [255.0, 0.0, 0.0] and checks["red_mark_bgr_means"] == [0.0, 0.0, 255.0]
          and checks["deterministic"] and square[1] == 1.0 and checks["frames_distinct"])
    assert EV.proof("synthetic frames follow YOLOX preprocessing: 640x360 -> 416x234 top-left, rows 234-415 all 114, BGR kept (blue mark in channel 0, "
                    "red in channel 2), float32 0..255 integers (no /255, no mean/std), NCHW contiguous, 8 distinct seeded frames", ok, json.dumps(checks))


def test_run_benchmarks_one_backend_per_process():
    assert MODEL.is_file(), "model missing"
    for i, (p, b, t) in enumerate(ORDER):
        if i:
            time.sleep(3)
        RESULTS[key(p, b, t)] = run_worker(p, b, t)
    ok_runs = [k for k, r in RESULTS.items() if r["exit_code"] == 0 and r.get("latency_ms", {}).get("n") == ITERS and r.get("warmup_iterations", 0) >= WARMUP]
    detail = {k: {"exit": r["exit_code"], "n": r.get("latency_ms", {}).get("n"), "warmup": r.get("warmup_iterations"), "wall_s": r["wall_s"],
                  "err": r["stderr_tail"][-160:] if r["exit_code"] else ""} for k, r in RESULTS.items()}
    assert EV.proof(f"all {len(ORDER)} worker runs completed: {WARMUP} warm-up (+1 layout call) then {ITERS} timed inferences each, exit 0",
                    len(ok_runs) == len(ORDER), json.dumps(detail))
    mods = {k: r.get("modules_loaded") for k, r in RESULTS.items()}
    ident = [(r.get("pid"), r.get("create_time")) for r in RESULTS.values()]
    pids = [i[0] for i in ident]
    spans = sorted((r["started_epoch"], r["ended_epoch"], k) for k, r in RESULTS.items() if "ended_epoch" in r)
    overlap = [(a[2], b[2]) for a, b in zip(spans, spans[1:]) if b[0] < a[1]]
    sockets = {k: r.get("inet_sockets") for k, r in RESULTS.items()}
    parent = sorted(x for x in ("openvino", "onnxruntime") if x in sys.modules)
    assert EV.proof(f"one backend per process, run sequentially: each worker loaded only its own runtime, {len(ORDER)} distinct process instances "
                    "(PID + creation time), no overlapping lifetimes, no inet sockets in any worker, and the pytest parent never imported a runtime",
                    all(mods[k] == [k.split("/")[1]] for k in mods) and len(set(ident)) == len(ORDER) and all(c for _, c in ident) and not overlap
                    and len(spans) == len(ORDER) and all(v == 0 for v in sockets.values()) and not parent,
                    json.dumps({"modules": mods, "distinct_instances": len(set(ident)), "distinct_pids": len(set(pids)), "pids": pids,
                                "overlaps": overlap, "inet_sockets": sockets, "parent_runtimes": parent}))
    hashes = {k: r.get("model_sha256") for k, r in RESULTS.items()}
    tens = {k: r.get("frames", {}).get("tensors_sha256") for k, r in RESULTS.items()}
    assert EV.proof("every worker hashed the model file it loaded (== pin) and built byte-identical synthetic input tensors",
                    all(v == PIN_SHA256 for v in hashes.values()) and set(tens.values()) == {STATE.get("tensors_sha256")},
                    json.dumps({"model_sha256": sorted(set(hashes.values())), "tensors_sha256": sorted(set(tens.values())), "parent_tensors_sha256": STATE.get("tensors_sha256")}))


def _io(backend: str) -> dict:
    return RESULTS[key("A", backend, 1)]["runtime"]["io"]


def test_tensor_io_recorded_and_as_expected():
    if not RESULTS:
        pytest.skip("benchmark did not run")
    ov, ort = _io("openvino"), _io("onnxruntime")
    EV.doc["measurements"]["tensor_io"] = {"openvino": ov, "onnxruntime": ort}

    def same(d: dict, e: dict) -> bool:
        return d["name"] == e["name"] and d["shape"] == e["shape"] and d["dtype"] == e["dtype"]

    stable = all(RESULTS[k]["runtime"]["io"] == (ov if "openvino" in k else ort) for k in RESULTS)
    assert EV.proof("OpenVINO 2026.4.1 reads input 'images' [1,3,416,416] f32 and output 'output' [1,3549,85] f32 (model and compiled ports)",
                    len(ov["inputs"]) == 1 and len(ov["outputs"]) == 1 and same(ov["inputs"][0], EXPECT_IN) and same(ov["outputs"][0], EXPECT_OUT)
                    and same(ov["compiled_inputs"][0], EXPECT_IN) and same(ov["compiled_outputs"][0], EXPECT_OUT), json.dumps(ov))
    assert EV.proof("ONNX Runtime 1.32.0 reads input 'images' [1,3,416,416] f32 and output 'output' [1,3549,85] f32",
                    len(ort["inputs"]) == 1 and len(ort["outputs"]) == 1 and same(ort["inputs"][0], EXPECT_IN) and same(ort["outputs"][0], EXPECT_OUT), json.dumps(ort))
    assert EV.proof(f"both backends agree on tensor names, shapes and dtypes, identically in all {len(RESULTS)} runs",
                    stable and same(ov["inputs"][0], ort["inputs"][0]) and same(ov["outputs"][0], ort["outputs"][0]), f"stable across runs: {stable}")


def test_effective_thread_config():
    if not RESULTS:
        pytest.skip("benchmark did not run")
    eff = {k: r["runtime"]["effective_config"] for k, r in RESULTS.items()}
    ov_ok = all(eff[key(p, "openvino", t)]["INFERENCE_NUM_THREADS"] == str(t) and eff[key(p, "openvino", t)]["PERFORMANCE_HINT"] == "LATENCY"
                and "float32" in eff[key(p, "openvino", t)]["INFERENCE_PRECISION_HINT"] and eff[key(p, "openvino", t)]["NUM_STREAMS"] == "1"
                and eff[key(p, "openvino", t)]["EXECUTION_DEVICES"] == "['CPU']" for p in PASSES for t in THREADS)
    ort_ok = all(eff[key(p, "onnxruntime", t)]["intra_op_num_threads"] == t and RESULTS[key(p, "onnxruntime", t)]["runtime"]["providers_used"] == ["CPUExecutionProvider"]
                 for p in PASSES for t in THREADS)
    EV.doc["measurements"]["effective_config"] = {"openvino_t2": eff[key("A", "openvino", 2)], "onnxruntime_t2": eff[key("A", "onnxruntime", 2)],
                                                  "openvino_device": RESULTS[key("A", "openvino", 1)]["runtime"]["device_info"]}
    assert EV.proof("OpenVINO compiled models report CPU only, PERFORMANCE_HINT=LATENCY, INFERENCE_NUM_THREADS = 1/2/4 as requested, f32 precision, 1 stream",
                    ov_ok, json.dumps({k: v for k, v in eff.items() if "openvino" in k}))
    assert EV.proof("ONNX Runtime sessions use CPUExecutionProvider only with intra_op_num_threads = 1/2/4 as requested",
                    ort_ok, json.dumps({k: v for k, v in eff.items() if "onnxruntime" in k}))


def test_output_layout_decodes_as_yolox():
    if not RESULTS:
        pytest.skip("benchmark did not run")
    out = {}
    for b in ("openvino", "onnxruntime"):
        raw = np.load(RUN / f"A-{b}-t1.npy")
        d = w.decode(raw)
        d["shape"] = list(raw.shape)
        out[b] = d
    EV.doc["measurements"]["decode_frame0"] = out

    def good(d: dict) -> bool:
        return (d["shape"] == [1, 3549, 85] and d["anchors"] == d["expected_anchors"] == 52 * 52 + 26 * 26 + 13 * 13 and d["channels"] == 4 + 1 + w.NUM_CLASSES
                and d["all_finite"] and d["raw_xy_abs_median"] < 4 and 0 <= d["obj_min_max"][0] and d["obj_min_max"][1] <= 1
                and 0 <= d["cls_min_max"][0] and d["cls_min_max"][1] <= 1 and d["decoded_centres_inside_canvas_frac"] >= 0.99 and d["decoded_wh_positive_finite"])
    assert EV.proof("raw output decodes as YOLOX: 3549 anchors = 52x52 (s8) + 26x26 (s16) + 13x13 (s32), 85 = 4 box + 1 obj + 80 classes; box offsets are "
                    "raw grid units (not decoded in the graph), obj/cls already sigmoid in [0,1]; grid decode puts every centre inside the canvas",
                    good(out["openvino"]) and good(out["onnxruntime"]),
                    json.dumps({b: {k: v for k, v in d.items() if k != "top5_by_score"} for b, d in out.items()}))


def test_backends_agree_numerically():
    if not RESULTS:
        pytest.skip("benchmark did not run")
    ref = np.load(RUN / "A-openvino-t1.npy").astype(np.float64)
    diffs = {}
    for o in ORDER:
        a = np.load(RUN / f"{o[0]}-{o[1]}-t{o[2]}.npy").astype(np.float64)
        diffs[key(*o)] = {"box_max_abs": float(np.abs(a[..., :4] - ref[..., :4]).max()), "score_max_abs": float(np.abs(a[..., 4:] - ref[..., 4:]).max()),
                          "top5_same": [x["anchor"] for x in w.decode(a)["top5_by_score"]] == [x["anchor"] for x in w.decode(ref)["top5_by_score"]]}
    repeat = {k: r.get("frame0_repeatable_max_abs_diff") for k, r in RESULTS.items()}
    EV.doc["measurements"]["cross_backend_frame0_vs_A_openvino_t1"] = diffs
    EV.doc["measurements"]["same_process_repeat_max_abs_diff"] = repeat
    assert EV.proof("both backends compute the same function on the same synthetic frame: every run vs OpenVINO t1 within 1e-2 on raw box values and "
                    "1e-3 on scores, same top-5 anchors",
                    all(d["box_max_abs"] <= 1e-2 and d["score_max_abs"] <= 1e-3 and d["top5_same"] for d in diffs.values()),
                    json.dumps({"max_box": max(d["box_max_abs"] for d in diffs.values()), "max_score": max(d["score_max_abs"] for d in diffs.values()),
                                "top5_same_all": all(d["top5_same"] for d in diffs.values())}))


def test_side_measurement_numpy_blas_commit():
    """Not a proof: numpy's bundled OpenBLAS commits a per-thread buffer at import, which shows up as private bytes (commit) in any
    Python AI worker. Measured in short-lived child processes so the workers' OPENBLAS_NUM_THREADS=1 choice is explained by data."""
    code = ("import os, psutil, numpy; mi = psutil.Process().memory_info(); "
            "print(round(mi.private / 1048576, 1), round(mi.wset / 1048576, 1), psutil.Process().num_threads())")
    out = {}
    for v in (None, "1", "2", "4"):
        env = {k: x for k, x in os.environ.items() if k != "OPENBLAS_NUM_THREADS"}
        if v:
            env["OPENBLAS_NUM_THREADS"] = v
        r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env, stdin=subprocess.DEVNULL, timeout=120)
        f = r.stdout.split()
        out[f"OPENBLAS_NUM_THREADS={v or 'unset'}"] = {"private_mb": float(f[0]), "working_set_mb": float(f[1]), "threads": int(f[2])} if len(f) == 3 else {"error": r.stderr[-200:]}
    EV.doc["measurements"]["numpy_import_commit"] = {"by_setting": out, "logical_cpus": psutil.cpu_count(),
                                                     "meaning": "private bytes right after 'import numpy' (python + psutil + numpy); the pytest parent ran with the default"}


def test_latency_and_memory_recorded():
    if not RESULTS:
        pytest.skip("benchmark did not run")
    table = summarise()
    lines = {k: f"p50 {v['pooled']['p50']} / p95 {v['pooled']['p95']} / mean {v['pooled']['mean']} ms (pass p50 {v['pass_p50_range'][0]}-{v['pass_p50_range'][1]}), "
                f"{v['cpu_ms_per_inference_mean']} CPU-ms/inference, peak private {v['peak_private_mb']} MB" for k, v in table.items()}
    complete = len(table) == 6 and all(v["peak_private_mb"] > 0 and v["pooled"]["p50"] > 0 and v["pooled"]["n"] == len(PASSES) * ITERS for v in table.values())
    assert EV.proof(f"p50/p95/mean latency (f32) and peak private memory recorded for OpenVINO and ONNX Runtime at 1, 2 and 4 threads "
                    f"({len(PASSES)} passes x {ITERS} samples each)", complete, json.dumps(lines))
    prop = propose(table)
    faster = "; ".join(f"{t}: {r['faster']} (OV faster in {r['openvino_faster_in_passes']} passes, pooled margin {r['pooled_margin']:.0%})"
                       for t, r in prop["by_threads"].items())
    STATE["verdict"] = (
        "Both runtimes load the pinned YOLOX-Tiny 416 ONNX (hash equal to the pin) with input 'images' [1,3,416,416] f32 and output 'output' [1,3549,85] f32, "
        "agree numerically, and decode as YOLOX. Pooled p50/p95 on this i5-1135G7 laptop (synthetic frames): "
        + "; ".join(f"{k} {v['pooled']['p50']}/{v['pooled']['p95']} ms ({v['peak_private_mb']} MB peak private)" for k, v in table.items())
        + f". Consistency by thread count: {faster}. Provisional default for P6 from latency: {prop['proposed_default']}; "
          "P6 evaluation rows decide; no accuracy claim.")
