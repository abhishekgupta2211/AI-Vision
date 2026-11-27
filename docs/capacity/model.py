"""Technobren AI Vision capacity model (WP 0.5, D-105, T-SCL-56).

Every input carries a tag: L = list price or published figure, E = estimate, M = measured. No capacity or price claim is
made from this model before the L4-A/B/C benchmarks in P9; it exists so the numbers in docs/SCALABILITY_PLAN.md are
generated, reproducible and auditable.

Usage:  python docs/capacity/model.py            # writes docs/capacity/model.json and prints the result table
        python docs/capacity/model.py --check    # exit 1 if model.json is not what the inputs produce
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

INPUTS = {
    "tenants": {"S10": 10, "S100": 100, "S1000": 1000, "tag": "E"},
    "sites_per_tenant": {"S10": 1.2, "S100": 2.0, "S1000": 2.5, "tag": "E"},
    "channels_per_tenant": {"S10": 16, "S100": 24, "S1000": 32, "tag": "E"},
    "edges_per_site": {"S10": 1.0, "S100": 1.0, "S1000": 1.1, "tag": "E"},
    "recorders_per_site": {"S10": 1.0, "S100": 1.2, "S1000": 1.3, "tag": "E"},
    "forwarded_share": {"value": 0.60, "tag": "E"},
    "ai_share_of_forwarded": {"value": 0.50, "tag": "E"},
    "stream_kbps": {"value": 512, "tag": "E"},
    "wire_overhead": {"value": 1.08, "tag": "E"},
    "viewers_per_tenant": {"value": 2, "tag": "E"},
    "viewer_coincidence": {"value": 0.6, "tag": "E"},
    "tiles_per_viewer": {"value": 6, "tag": "E"},
    "ai_fps": {"value": 3, "tag": "E"},
    "detector_latency_ms_f32": {"value": 34.2, "tag": "L", "source": "YOLOX-Tiny 416 OpenVINO 2 threads, third-party host (pinned default)"},
    "detector_latency_ms_bf16_sensitivity": {"value": 12.9, "tag": "L", "source": "same host, bf16; sensitivity row only, needs its own ai_evaluations variant (D-173, D-191)"},
    "ai_node_vcpu": {"value": 4, "tag": "E"},
    "ai_target_load": {"value": 0.60, "tag": "E"},
    "ai_processes_x_threads_factor": {"value": 2, "tag": "E"},
    "decode_track_vcpu_per_camera": {"value": 0.04, "tag": "E"},
    "media_streams_per_node_at_fill": {"value": 210, "tag": "E", "source": "300 publishers + 300 readers per 8 vCPU node x 70 % placement fill (D-146), until L4-A"},
    "packets_per_stream_per_s": {"value": 60, "tag": "E"},
    "media_node_pps": {"value": 50000, "tag": "E"},
    "hours_per_month": {"value": 730, "tag": "E"},
    "spare_rule": {"value": "N+1, or +10 % above 10 nodes", "tag": "E"},
}
# Tag M values from Phase 0 evidence. PC only (7.97 GB laptop, synthetic frames): never a capacity or price figure.
MEASURED_ON_THIS_PC: dict = {
    "detector_latency_ms_openvino_t2": {"p50": 46.19, "p95": 75.94, "tag": "M", "evidence": "docs/evidence/spikes/P0-4.json"},
    "detector_latency_ms_openvino_t4": {"p50": 23.29, "tag": "M", "evidence": "docs/evidence/spikes/P0-4.json"},
    "m1_profile_peak_private_mb": {"value": 1194.7, "tag": "M", "evidence": "docs/evidence/ram.json (peak_definition)"},
    "m1_profile_min_available_mb": {"value": 589, "tag": "M", "evidence": "docs/evidence/ram.json"},
}


def spare(n: int) -> int:
    return n + 1 if n <= 10 else math.ceil(n * 1.10)


def compute(inputs: dict) -> dict:
    v = {k: x["value"] for k, x in inputs.items() if "value" in x}
    lat = v["detector_latency_ms_f32"] / 1000.0
    ai_per_node = v["ai_node_vcpu"] * v["ai_target_load"] / (v["ai_fps"] * lat * v["ai_processes_x_threads_factor"] + v["decode_track_vcpu_per_camera"])
    lat16 = v["detector_latency_ms_bf16_sensitivity"] / 1000.0
    ai_per_node_bf16 = v["ai_node_vcpu"] * v["ai_target_load"] / (v["ai_fps"] * lat16 * v["ai_processes_x_threads_factor"] + v["decode_track_vcpu_per_camera"])
    out = {"ai_cameras_per_4vcpu_node": round(ai_per_node, 2), "sensitivity": {"ai_cameras_per_4vcpu_node_bf16": round(ai_per_node_bf16, 2)},
           "scenarios": {}}
    for s in ("S10", "S100", "S1000"):
        n = inputs["tenants"][s]
        sites = n * inputs["sites_per_tenant"][s]
        connected = n * inputs["channels_per_tenant"][s]
        forwarded = connected * v["forwarded_share"]
        ai = forwarded * v["ai_share_of_forwarded"]
        ingest_mbps = forwarded * v["stream_kbps"] / 1000 * v["wire_overhead"]
        tiles = n * v["viewers_per_tenant"] * v["viewer_coincidence"] * v["tiles_per_viewer"]
        egress_mbps = tiles * v["stream_kbps"] / 1000 * v["wire_overhead"]
        pps = (forwarded + tiles + ai) * v["packets_per_stream_per_s"]
        media = math.ceil(max(forwarded / v["media_streams_per_node_at_fill"], (tiles + ai) / v["media_streams_per_node_at_fill"], pps / v["media_node_pps"]))
        ai_nodes = math.ceil(ai / ai_per_node)
        tb_month = lambda mbps: mbps * 1e6 / 8 * 3600 * v["hours_per_month"] / 1e12  # noqa: E731
        out["scenarios"][s] = {
            "sites": round(sites), "edges": round(sites * inputs["edges_per_site"][s]), "recorders": round(sites * inputs["recorders_per_site"][s]),
            "connected_cameras": round(connected), "forwarded_cameras": round(forwarded), "ai_cameras": round(ai),
            "ingest_mbps": round(ingest_mbps), "ingest_tb_month": round(tb_month(ingest_mbps)),
            "peak_tiles": round(tiles), "egress_mbps": round(egress_mbps), "egress_tb_month": round(tb_month(egress_mbps), 1),
            "media_nodes": media, "media_nodes_provisioned": spare(media),
            "inferences_per_s": round(ai * v["ai_fps"]),
            "ai_cpu_nodes_f32": ai_nodes, "ai_cpu_nodes_f32_provisioned": spare(ai_nodes),
            "ai_cpu_nodes_bf16_sensitivity": math.ceil(ai / ai_per_node_bf16),
        }
    return out


def table(model: dict) -> str:
    rows = [("Connected / forwarded / AI cameras", lambda r: f"{r['connected_cameras']:,} / {r['forwarded_cameras']:,} / {r['ai_cameras']:,}"),
            ("Ingest Mbps (TB/month)", lambda r: f"{r['ingest_mbps']:,} ({r['ingest_tb_month']:,})"),
            ("Peak tiles; egress Mbps", lambda r: f"{r['peak_tiles']:,}; {r['egress_mbps']:,}"),
            ("Media nodes (provisioned)", lambda r: f"{r['media_nodes']} ({r['media_nodes_provisioned']})"),
            ("Inferences per second", lambda r: f"{r['inferences_per_s']:,}"),
            ("AI CPU nodes f32 (provisioned)", lambda r: f"{r['ai_cpu_nodes_f32']} ({r['ai_cpu_nodes_f32_provisioned']})")]
    sc = model["scenarios"]
    lines = ["| [E] | S10 | S100 | S1000 |", "|---|---|---|---|"]
    lines += [f"| {name} | {f(sc['S10'])} | {f(sc['S100'])} | {f(sc['S1000'])} |" for name, f in rows]
    return "\n".join(lines)


def main() -> int:
    model = {"generated_by": "docs/capacity/model.py", "status": "ESTIMATE: no capacity or price claim before L4-A/B/C (P9)",
             "inputs": INPUTS, "measured_on_this_pc": MEASURED_ON_THIS_PC, "results": compute(INPUTS)}
    text = json.dumps(model, indent=2, sort_keys=True) + "\n"
    target = HERE / "model.json"
    if "--check" in sys.argv:
        ok = target.exists() and target.read_text(encoding="utf-8") == text
        print("model.json up to date" if ok else "model.json is stale: run python docs/capacity/model.py")
        return 0 if ok else 1
    target.write_text(text, encoding="utf-8")
    print(table(model["results"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
