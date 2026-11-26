"""Status cap for acceptance and spike evidence (D-238, docs/TESTING_STRATEGY.md).

A run can never claim more than its environment proves:
- any simulated component        -> at most PASS-SIMULATED
- L1 with real local software only -> at most PASS-LOCAL
- PASS-REAL                       -> only with an operator run.json (device, firmware, network, date)
- level L4                        -> never writable by a local script
"""
from __future__ import annotations

ORDER = ["FAIL", "PARTIAL", "NOT-STARTED", "PASS-SIMULATED", "PASS-LOCAL", "PASS-REAL"]
ALLOWED = set(ORDER) | {"AWAITING-HARDWARE", "AWAITING-CLOUD", "AWAITING-NETWORK", "AWAITING-OWNER", "AWAITING-CI", "FALLBACK-ADR"}


def cap(requested: str, *, level: str = "L1", simulated: list[str] | None = None, operator_run_json: dict | None = None) -> str:
    """Return the highest status the evidence allows (never higher than requested)."""
    if requested not in ALLOWED:
        raise ValueError(f"unknown status {requested!r}")
    if level.upper().startswith("L4"):
        raise PermissionError("L4 results cannot be written by a local script")
    if requested not in ORDER:
        return requested
    ceiling = "PASS-REAL"
    if not operator_run_json or not all(operator_run_json.get(k) for k in ("device", "firmware", "network", "date")):
        ceiling = "PASS-LOCAL"
    if simulated:
        ceiling = "PASS-SIMULATED"
    return requested if ORDER.index(requested) <= ORDER.index(ceiling) else ceiling
