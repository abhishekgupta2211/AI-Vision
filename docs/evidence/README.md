# Test evidence

> **Status: DESIGN.** Generated on 2026-11-26 from the reviewed blueprint v2. Nothing described here is implemented or tested yet; every capability is PLANNED, SIMULATED-ONLY, HARDWARE-DEPENDENT, PROVIDER-DEPENDENT, CLOUD-DEPENDENT, DEFERRED or UNAVAILABLE until its named test passes.
> Phase(s): Every gate. Where this document and [DECISIONS_LOG.md](../DECISIONS_LOG.md) differ, the decision log wins (D-001).

No evidence exists yet. Each acceptance row and spike writes `docs/evidence/<id>/result.json`:

`{id, status, level, commit, started, ended, env, simulated[], artefacts[], covers_run[], notes}`

Status values are capped by `tests/acceptance/max_status.py`; L4 rows cannot be written by a local script; PASS-REAL needs an operator `run.json` (device, firmware, network, date).
