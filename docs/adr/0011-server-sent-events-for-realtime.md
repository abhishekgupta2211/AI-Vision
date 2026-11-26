# ADR 0011: Server-sent events for realtime

- **Status:** Accepted
- **Date:** 2026-11-26
- **Source:** decision log entries below (the log is authoritative; this ADR records them for the repository history).

## Context and decision

- **D-026 Outbox audience and SSE filter** (P1): jobs.outbox has audience (scope|member|tenant), membership_id (required iff member), site_id, channel_id, required_permission and correlation_id from 0004. member = that membership, or holders of the topic's named read_all permission. tenant = any active member, with a payload carrying no ids. scope = channel rule; NULL channel uses the site rule; NULL site needs scope all. Each topic declares its audience in contracts. *Why:* Prevents hints for other cameras of a site; recipients are expressible. *Replaces:* Closes ops-C7; from L3.
- **D-215 Realtime** (P2): SSE GET /realtime/stream with hints only. One tab (Web Lock leader) holds it, BroadcastChannel fan-out, follower takes over after 25 s. Admin app polls 15 s. *Why:* HTTP limits and 5-stream cap. *Replaces:* from frontend-D15.
- **D-227 Profile classes** (P2): Every operation carries x-profile create|edit|operate|protect|read. protect (disable or remove user, narrow scope, revoke session, edge or grant, deny grant, withdraw consent, forwarding or AI off, password, MFA, logout) is allowed in every profile except closed, and only for company admins in blocked and closing. limited denies create. Company admins may export in blocked and closing. TEN-04 is generated from x-profile. *Why:* Protective actions must work in restricted profiles. *Replaces:* Closes SEC-R16; owner export-release endpoint rejected.

## Consequences

Enforced by the tests named in the decisions and the acceptance matrix. A change needs a superseding decision and a new ADR revision.
