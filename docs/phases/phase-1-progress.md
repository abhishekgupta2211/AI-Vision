# Phase 1 progress report (interim)

> **Status: IN PROGRESS (2026-12-02).** Interim report of what Phase 1 has built and tested so far. Everything ran on the development PC against the mock recorder (`simulators/`) and a loopback MediaMTX node, so no result here is better than PASS-SIMULATED (D-238). No acceptance row has been run by the acceptance runner and no P1+ gate is evaluated; PROJECT_STATUS keeps its acceptance table unchanged.

## 1. Implemented

- **Backend and database:** PostgreSQL with RLS ENABLE+FORCE on every tenant table, definer functions with PUBLIC revoked, per-tenant audit hash chain; registration with mailbox proof before the password, login, opaque sessions, re-auth; company and sites; edge pairing (one-time code, 6-digit match code, device secret); recorders and cameras registered by the edge.
- **Live video:** cloud MediaMTX with a DB-less media agent (auth hook, 2 s sync, kicks); compact tickets bound to path, edge device and a per-camera publish epoch; viewer sessions tied to the login session, ended on logout, revoke, access loss and expiry; WHEP playback in the browser through same-origin route handlers.
- **AI:** YOLOX-Tiny 416 (OpenVINO, f32, pinned SHA-256) on the live stream; restricted zone intrusion and person detection (with an optional zone); episodes, cooldown, PNG snapshot, event and in-app notification; short purpose-bound leases re-checked at ingest.
- **Edge Connector:** DPAPI vault, pairing CLI, target policy, agent loop with desired state, recorder checks without lockout, FFmpeg pump (default for `run`) that publishes forwarded cameras to the cloud and renews its ticket before expiry.
- **Web app:** sign-up and sign-in, dashboard, sites, edge pairing, edge devices, cameras with live view (auto-reconnect), events list and detail with snapshot, acknowledge and resolve, notifications bell and page, AI zone editor.
- **Tooling:** `scripts/py/devstack.py up|status|down` (one-command local stack with pids and locks), `scripts/py/demo.py up|down` (demo company, mock NVR, paired edge, live cameras through the public interfaces), `scripts/py/gen_service_token.py`.
- **Security review:** 23 confirmed findings fixed in two verified rounds; residuals are listed under Known issues.

## 2. Files

`backend/` (api, internal, core, db, migrations 0001-0013, tests), `contracts/`, `media/agent/`, `ai-engine/`, `edge-connector/`, `simulators/`, `frontend/apps/web/`, `scripts/py/{devstack,demo,gen_service_token}.py`, `tests/{e2e,media,edge,repo}`, `infrastructure/caddy/`, `docs/deployment/`.

## 3. Database

Migrations 0001-0013 in one linear chain, applied from empty in every test run and to the dev database. 0010-0013 come from the security review: publish epochs and viewer-session ending triggers (0010), authentication hardening (0011), media-eligibility epoch rule, viewer expiry grace and recorder adoption pinning (0012), ACL housekeeping (0013).

## 4. APIs

Tenant API `/api/v1` (auth, company, sites, edge pairings, edges, recorders, cameras, viewer sessions, AI configuration, events, snapshots, notifications), edge gateway `/edge/v1` (pairing, token, heartbeat, desired state, recorder and channel registration, status), internal API `/internal/v1` (media sync, AI assignments and event ingest; per-component service tokens). Every unsafe browser call needs `X-AIV-Request` and the exact Origin.

## 5. Frontend

Next 16.4.6 with only the approved packages; pages under `frontend/apps/web/app/(app)` (dashboard, sites, edges, cameras, events, notifications) and `(auth)`; navigation and controls follow the session's permissions (the API enforces the same rules).

## 6. Edge

Pairing, recorder add with the password on stdin (DPAPI on the edge only), agent loop, FFmpeg pump (recorder URL on stdin; the publish ticket is still an FFmpeg argument, see Known issues), revocation stops the agent.

## 7. Media

MediaMTX 1.21.4 cloud node: RTSP ingest and private reads, WHEP playback, ICE UDP 8189; overridePublisher off; kicks on revoke, logout, access loss, expiry and ticket expiry; at most 2 media sessions per viewer session.

## 8. AI

Real inference on RTSP frames from the cloud node. The mock recorder only sends a synthetic test pattern (no person), so the e2e proves the counters, provenance and the empty-scene rule (0 events); events in the web e2e are posted by a test AI worker through the real internal API. Person-detection accuracy needs the approved evaluation clips (owner decision C-8).

## 9. Tests run

Run separately per package (mixed pytest runs collide on conftest), heavy suites through `scripts/aiv.ps1 heavy`:

- `backend/tests`, `media/agent/tests`, `ai-engine/tests`, `edge-connector/tests_pump`, `tests/repo`
- `tests/edge` with `AIV_EDGE_HEAVY=1` (agent, mock recorder, API)
- `tests/media` (MediaMTX + FFmpeg + Microsoft Edge: live view and revocation kick, AI worker on the live stream, revoked edge ticket refused, real Edge Connector to browser)
- `tests/e2e` (production Next build + API in Microsoft Edge: customer journey, isolation, pairing, live view with reconnect, events, notifications, zone editor, roles)

## 10. Test results

Last full run on 2026-12-02:

| Suite | Result |
|---|---|
| backend/tests | 166 passed |
| media/agent/tests | 111 passed |
| ai-engine/tests | 70 passed |
| edge-connector/tests_pump | 11 passed |
| tests/edge (AIV_EDGE_HEAVY=1) | 118 passed |
| tests/repo | 43 passed |
| tests/media (heavy) | 4 passed |
| tests/e2e (heavy) | 22 passed (production build in Microsoft Edge; includes live reconnect, events, zone editor) |

## 11. Gates

No P1+ gate has been evaluated. G0-core stays closed; G0-full stays partial.

## 12. Known issues

- Deferred security residuals (owner decisions): the edge publish ticket is on FFmpeg's command line; an email-wide login lockout from unknown addresses needs an unlock-mail flow; the 'cameras' scope mode resolves to deny (D-020/D-021); sizing of the global registration ceiling; the daily publish-ticket renewal drops viewers for 1-3 s (the player reconnects by itself).
- The live player reconnects only after it has played once; a failure of the very first connection still shows "Try again".
- The mock recorder prints its generated password in its own "ready" log line under `.local` (test tool only).
- The Edge Connector erases its device secret on `device_revoked`, which deviates from D-118 (crypto-erase only on a signed revocation notice): to review.
- Two inbound Block firewall rules for `mediamtx.exe` remain from Phase 0 (removal needs an administrator, C-5).

## 13. Hardware needs

A real DVR/NVR (and a low-privilege recorder user) for L2; an always-on Windows PC with admin rights for the service install. See docs/external-needs.md.

## 14. Cloud needs

None used. A VM, domain and second network are needed for L3 (P9).

## 15. Next

Commit and push this milestone; then the remaining P1 work from the roadmap (invitations and users, admin app, onboarding state), M1-SIM as one acceptance run, and the owner decisions above.
