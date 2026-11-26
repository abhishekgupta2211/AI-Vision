"""Evidence writer shared by the Phase 0 spike tests (docs/phases/PHASE0_SPIKES.md section 2)."""
from __future__ import annotations

import json
import platform
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "acceptance"))
from max_status import cap  # noqa: E402


def utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Evidence:
    def __init__(self, spike_id: str, question: str, simulated: list[str] | None = None) -> None:
        self.doc = {"id": spike_id, "question": question, "status": "FAIL", "level": "L1",
                    "commit": subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip(),
                    "started": utc(), "ended": None,
                    "env": {"os": f"{platform.system()} {platform.release()} ({platform.version()})", "python": platform.python_version()},
                    "simulated": simulated or [], "proofs": [], "measurements": {}, "resource": {}, "verdict": "", "adr": None, "notes": ""}

    def proof(self, name: str, passed: bool, detail: str = "") -> bool:
        self.doc["proofs"].append({"name": name, "pass": bool(passed), "detail": detail})
        return passed

    def write(self, requested_status: str, verdict: str) -> Path:
        all_pass = bool(self.doc["proofs"]) and all(p["pass"] for p in self.doc["proofs"])
        requested = requested_status if all_pass else "FAIL"
        self.doc["status"] = cap(requested, level=self.doc["level"], simulated=self.doc["simulated"])
        self.doc["verdict"] = verdict
        self.doc["ended"] = utc()
        out = ROOT / "docs" / "evidence" / "spikes" / f"{self.doc['id']}.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(self.doc, indent=2) + "\n", encoding="utf-8")
        return out
