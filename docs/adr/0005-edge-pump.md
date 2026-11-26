# ADR 0005: Edge pump

- **Status:** Proposed: default chosen by spikes P0-6 and F-spikes
- **Date:** 2026-11-26
- **Source:** decision log entries below (the log is authoritative; this ADR records them for the repository history).

## Context and decision

- **D-143 One forwarded profile** (P4): Exactly one profile per camera (live_profile, default sub), used for live, AI and recording, stated in UI. A second forward is DEFERRED(P11b). Main-stream forwarding for AI is a priced option decided after P9 footage. *Why:* Bandwidth and recorder sessions (H13). *Replaces:* Closes media-C6, scale-C8; from media-D15.
- **D-197 Forwarding schedules** (P5): Cloud enforces stop by assignment, epoch and kick even if control is down. Override <= 24 h never beats the master switch. No early start; video may appear up to 15 s late. Status disabled(schedule), excluded from uptime. *Why:* Schedules can be privacy rules. *Replaces:* from ops-D5, ops-D6.

## Consequences

Enforced by the tests named in the decisions and the acceptance matrix. A change needs a superseding decision and a new ADR revision.
