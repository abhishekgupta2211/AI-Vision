# ADR 0007: AI runtime

- **Status:** Proposed: backend chosen by benchmark P0-4
- **Date:** 2026-11-26
- **Source:** decision log entries below (the log is authoritative; this ADR records them for the repository history).

## Context and decision

- **D-105 Capacity model** (P0, P9): Every number in docs/capacity/model.json is tagged L (list), E (estimate) or M (measured); SCALABILITY_PLAN tables are generated. Node cap 300 publishers + 300 readers (WHEP+HLS+AI) per 8 vCPU is an estimate until L4-A; max_publishers is also bounded by 10 s / (2 x p99_hook). AI inputs default to the pinned f32 latency (34.2 ms); bf16 is a sensitivity row needing its own ai_evaluations variant; processes per host are stated. *Why:* Brief B 27; no MediaMTX benchmark exists. *Replaces:* from scale-D1, scale-D2.
- **D-126 Unsupported model reports** (P5): edge_diagnostics kind=compat, downloadable or attached to a support ticket on explicit click; no host, user or secret; serial hashed. No new table. *Why:* Reuse existing entities. *Replaces:* from edge-D18.
- **D-173 Detector** (P0, P6): YOLOX-Tiny 416, OpenVINO or ORT by benchmark, precision pinned f32. Approve is blocked while hash_origin=mirror; hash the first-party file and require equality. *Why:* Clean lineage; verified bytes. *Replaces:* Closes ai-C11; from ai-D8.
- **D-182 Model rollout** (P6, P10): platform.ai_rollouts: draft, shadow, canary, full, superseded, rolled_back, resolved in ai_claim. P6 has one seeded full rollout row plus rollback-to-previous-model; shadow and canary DEFERRED(P10) until >= 20 real cameras. *Why:* Brief B 13. *Replaces:* from ai-D13.

## Consequences

Enforced by the tests named in the decisions and the acceptance matrix. A change needs a superseding decision and a new ADR revision.
