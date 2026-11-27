# Test evidence

> **Status: IN USE (Phase 0 evidence present, 2026-11-27).**
> Phase(s): Every gate. Where this document and [DECISIONS_LOG.md](../DECISIONS_LOG.md) differ, the decision log wins (D-001).

Phase 0 evidence: `spikes/P0-*.json` (one per spike), `ram.json` (GOV-04), `GOV-01/`, `GOV-02/`, `GOV-04/` row results, `guard/`, `doctor/`, `preflight/`, `bootstrap/`. Post-run edits are listed in each file's `amendments` field (`scripts/py/amend_p0_evidence.py`). Raw samples and heavy-lock run records stay in git-ignored `.local/` on this PC.

Each acceptance row writes `docs/evidence/<id>/result.json`:

`{id, status, level, commit, started, ended, env, simulated[], artefacts[], covers_run[], notes}`

Optional fields used since the Phase 0 close-out: `amendments[]` (post-run edits: id, date, by, reason, fields, status before and after), `fallback_adr` and `fallback_decision` (a FALLBACK-ADR spike names its ADR and the owner decision that accepted it), `previous` (status and commit of the record this one replaced, as committed), and `gate_status` with `gate_status_by` (a row that spans two gates states each part; every value is capped by max_status and says who assessed it).

Status values are capped by `tests/acceptance/max_status.py`; L4 rows cannot be written by a local script; PASS-REAL needs an operator `run.json` (device, firmware, network, date).
