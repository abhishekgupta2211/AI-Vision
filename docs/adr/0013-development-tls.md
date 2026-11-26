# ADR 0013: Development TLS

- **Status:** Accepted
- **Date:** 2026-11-26
- **Source:** decision log entries below (the log is authoritative; this ADR records them for the repository history).

## Context and decision

- **D-093 Certificates** (P9): ACME with renewal at 1/3 remaining life and alert below 25 % life. MediaMTX reload by file watch (key, then cert, atomic rename). VM proof pending. *Why:* Certificate lifetimes shrink to 45 d. *Replaces:* Closes secops-C6; from secops-D17; replaces < 14 d alert.

## Consequences

Enforced by the tests named in the decisions and the acceptance matrix. A change needs a superseding decision and a new ADR revision.
