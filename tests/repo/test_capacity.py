"""T-SCL-56: the capacity model is reproducible and matches the reviewed f32 design figures."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("capacity_model", ROOT / "docs" / "capacity" / "model.py")
model = importlib.util.module_from_spec(spec)
spec.loader.exec_module(model)


def test_model_json_is_reproducible() -> None:
    committed = json.loads((ROOT / "docs" / "capacity" / "model.json").read_text(encoding="utf-8"))
    assert committed["results"] == model.compute(model.INPUTS)


def test_matches_reviewed_f32_figures() -> None:
    r = model.compute(model.INPUTS)
    assert r["ai_cameras_per_4vcpu_node"] == 9.79
    s10, s100, s1000 = (r["scenarios"][k] for k in ("S10", "S100", "S1000"))
    assert (s10["forwarded_cameras"], s10["ai_cameras"], s10["media_nodes_provisioned"], s10["ai_cpu_nodes_f32_provisioned"]) == (96, 48, 2, 6)
    assert (s100["media_nodes"], s100["media_nodes_provisioned"], s100["ai_cpu_nodes_f32"], s100["ai_cpu_nodes_f32_provisioned"]) == (7, 8, 74, 82)
    assert (s1000["media_nodes"], s1000["media_nodes_provisioned"], s1000["ai_cpu_nodes_f32"], s1000["ai_cpu_nodes_f32_provisioned"]) == (92, 102, 981, 1080)
    assert (s10["ingest_mbps"], s100["ingest_mbps"], s1000["ingest_mbps"]) == (53, 796, 10617)


def test_every_input_is_tagged() -> None:
    assert all(x.get("tag") in {"L", "E", "M"} for x in model.INPUTS.values())
