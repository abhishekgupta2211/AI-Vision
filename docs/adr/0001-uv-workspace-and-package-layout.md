# ADR 0001: uv workspace and package layout

- **Status:** Accepted
- **Date:** 2026-11-26
- **Source:** decision log entries below (the log is authoritative; this ADR records them for the repository history).

## Context and decision

- **D-009 Contracts package** (P1): aivision_contracts is the only home of ids, enums, errors, permissions, entitlement keys, timings, envelopes, tickets, schedule and geometry with shared vectors. Freeze at P1; DDL and OpenAPI freeze per phase. *Why:* Two incompatible wire protocols existed (critic B3, M23). *Replaces:* Any wire model in other packages.

## Consequences

Enforced by the tests named in the decisions and the acceptance matrix. A change needs a superseding decision and a new ADR revision.
