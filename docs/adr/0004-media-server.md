# ADR 0004: Media server

- **Status:** Accepted
- **Date:** 2026-11-26
- **Source:** decision log entries below (the log is authoritative; this ADR records them for the repository history).

## Context and decision

- **D-145 Media node states** (P4): registering, active, draining, down, retired. Node is down only when report age > 60 s and edge forwards to it fail; otherwise status unknown. A move bumps epoch and the old node denies it. Rehome p95 <= 120 s from node kill and <= 30 s from the down decision (same figure in T-MEDIA-20, T-SCL-74, T-SEC-36, DR-5). *Why:* Avoids split-brain on agent-only failure. *Replaces:* from media-D9; replaces lease_until-only rule.
- **D-164 Media node admin** (P4-P11b): GET /admin/v1/media-nodes P4; drain, activate and budget PATCH P8 with re-auth under admin.media.manage; multi-node drain proof P11b. *Why:* SEC said P11, MEDIA P8, SCL /media/nodes. *Replaces:* /admin/v1/media/nodes; media.drain; platform.media.manage.

## Consequences

Enforced by the tests named in the decisions and the acceptance matrix. A change needs a superseding decision and a new ADR revision.
