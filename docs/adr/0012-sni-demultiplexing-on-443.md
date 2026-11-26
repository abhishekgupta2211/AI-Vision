# ADR 0012: SNI demultiplexing on 443

- **Status:** Accepted
- **Date:** 2026-11-26
- **Source:** decision log entries below (the log is authoritative; this ADR records them for the repository history).

## Context and decision

- **D-084 Client IP behind HAProxy** (P9): HAProxy sends PROXY protocol to both MediaMTX (rtspTrustedProxies) and Caddy (listener wrapper trusting 127.0.0.1 only). Trusted-proxy IPs are never rate-limited as clients. *Why:* Limits, audit and IP pin need the real address. *Replaces:* Closes secops-C2; from secops-D16; extends H15.
- **D-231 Ingest admission limits** (P4, P9): HAProxy per-IP 300 connections/10 s and 1,000 concurrent (config, sized max edges per site x 32 x 2) plus a global accept rate. Hook failure bucket key (ip,path) counts only malformed, unknown-kid or bad-signature tokens; signature-valid denials return 401 without counting; private reader CIDRs exempt; an LRU-verified ticket is never short-circuited. *Why:* Per-IP limits were smaller than one permitted edge. *Replaces:* Closes review MED-08.

## Consequences

Enforced by the tests named in the decisions and the acceptance matrix. A change needs a superseding decision and a new ADR revision.
