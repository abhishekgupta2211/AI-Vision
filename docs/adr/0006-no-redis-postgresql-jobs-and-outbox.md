# ADR 0006: No Redis; PostgreSQL jobs and outbox

- **Status:** Accepted
- **Date:** 2026-11-26
- **Source:** decision log entries below (the log is authoritative; this ADR records them for the repository history).

## Context and decision

- **D-026 Outbox audience and SSE filter** (P1): jobs.outbox has audience (scope|member|tenant), membership_id (required iff member), site_id, channel_id, required_permission and correlation_id from 0004. member = that membership, or holders of the topic's named read_all permission. tenant = any active member, with a payload carrying no ids. scope = channel rule; NULL channel uses the site rule; NULL site needs scope all. Each topic declares its audience in contracts. *Why:* Prevents hints for other cameras of a site; recipients are expressible. *Replaces:* Closes ops-C7; from L3.

## Consequences

Enforced by the tests named in the decisions and the acceptance matrix. A change needs a superseding decision and a new ADR revision.
