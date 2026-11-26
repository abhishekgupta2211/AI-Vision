# ADR 0009: Sealed recorder credentials

- **Status:** Accepted
- **Date:** 2026-11-26
- **Source:** decision log entries below (the log is authoritative; this ADR records them for the repository history).

## Context and decision

- **D-120 Recorder credential rotation** (P5): New version is candidate; one canary verifies it before the old one is erased; a failure keeps the old one and counts in the lockout budget. *Why:* Avoids outage and lockout on typos. *Replaces:* from edge-D12.
- **D-132 M1-SIM credentials** (P3, P5): M1-SIM and M1-REAL enter recorder passwords in the edge Setup UI. Dashboard entry sealed in the browser (ECIES P-256) is P5 completion. Cloud stores version and masked hint only, never plaintext or sealed blob after ack. *Why:* Same security, shorter path. *Replaces:* from scale-D10; keeps H11, M17.

## Consequences

Enforced by the tests named in the decisions and the acceptance matrix. A change needs a superseding decision and a new ADR revision.
