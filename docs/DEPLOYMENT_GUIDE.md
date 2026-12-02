# Deployment guide

> **Status: DESIGN.** Generated on 2026-11-26 from the reviewed blueprint v2. Nothing described here is implemented or tested yet; every capability is PLANNED, SIMULATED-ONLY, HARDWARE-DEPENDENT, PROVIDER-DEPENDENT, CLOUD-DEPENDENT, DEFERRED or UNAVAILABLE until its named test passes.
> Phase(s): P8, P9. Where this document and [DECISIONS_LOG.md](DECISIONS_LOG.md) differ, the decision log wins (D-001).
> Not runnable yet: no code exists. Every step is labelled not proven until it has been run.

## Development profiles on this PC (planned)

| Profile | Starts | Notes |
|---|---|---|
| A control | PostgreSQL, API, platform API, Caddy, web, admin | Signup, sites, users |
| B media | A + 2 MediaMTX nodes, media agent, edge, mock recorder | Browser closed for gate runs |
| C AI | B + AI worker at 3 fps | Browser closed |
| D e2e-live | Full chain plus Playwright (msedge channel) | Browser closed except the test browser |
| F admin | Platform API and admin app | |
| M footprint | M1 union measured by spike P0-8 | 10 min run |

All heavy runs go through `scripts\aiv.ps1 heavy` (lock plus RAM guard: warn below 700 MB free, refuse below 200 MB or above 90 % commit; D-012).

## Pilot VM and production

Pilot VM (P9) and production rollouts (P11a) follow [CLOUD_DEPLOYMENT_DESIGN.md](CLOUD_DEPLOYMENT_DESIGN.md). They need the owner items in [external-needs.md](external-needs.md): cloud account, region, DNS, VM with public IPv4, second network and the code-signing certificate.

Requirements already enforced by code (2026-12-02): [deployment/client-address-and-keys.md](deployment/client-address-and-keys.md). It covers the front proxy that overwrites X-Forwarded-For (`infrastructure/caddy/Caddyfile.production.template`), `AIV_TRUSTED_PROXIES` or `AIV_DIRECT_CLIENTS`, which production start requires, and one key directory per component. It also lists the media agent's required `AIV_AI_READER_IPS`, the service-token generator (`scripts/py/gen_service_token.py`) and the edge replacement order (revoke the old edge first, then pair the replacement).

## Decisions referenced in this document

Full text from the decision log, which is authoritative.

- **D-001 Precedence** (P0): Order: owner brief B, lead rulings L1-L17, this log, area annexes, critic section 6, earlier designs, research, original plan. Where an annex, table, endpoint list or test text differs from this log, this log wins; use the alias list. *Why:* One source of truth for the merge. *Replaces:* All area decision lists as separate authorities.
- **D-012 Local RAM guard** (P0): One heavy job at a time. Guard warns below 700 MB free, refuses below 200 MB or above 90 % commit. Lock wait max 480 s then exit 75. Suites under 8 min or run in background. Owner closes the browser for G4, G6 and Profiles C/D. P0-8 measures Profile M (M1 union: PG, api, Caddy, 2 MediaMTX, agent, edge, mock, next start, AI at 3 fps, msedge 1 WHEP tile, pytest+Playwright) for 10 min. Pass = frame-age p95 <= 1.0 s and >= 300 MB available. The guard samples every 2 s during heavy runs; available < 200 MB for > 10 s marks the run PARTIAL. If P0-8 fails, M1-SIM runs as 3 stages on one persisted DB and one run id: (a) signup to live with browser, (b) AI chain with browser closed, (c) alert list with browser. *Why:* PC has 7.8 GB RAM (critic B4). *Replaces:* Delivery RAM floor.
