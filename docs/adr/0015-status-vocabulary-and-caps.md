# ADR 0015: Status vocabulary and caps

- **Status:** Accepted
- **Date:** 2026-11-26
- **Source:** decision log entries below (the log is authoritative; this ADR records them for the repository history).

## Context and decision

- **D-238 Test status cap** (P0): max_status.py: simulated[] non-empty caps the result at PASS-SIMULATED; no per-row exception. PASS-LOCAL only when every component in the chain is real local software. result.json carries inference: real|fake|none separately from status. *Why:* Simulator chains must not report PASS-LOCAL. *Replaces:* Closes CF-15; per-row PASS-LOCAL exceptions (AC-12..16).

## Consequences

Enforced by the tests named in the decisions and the acceptance matrix. A change needs a superseding decision and a new ADR revision.
