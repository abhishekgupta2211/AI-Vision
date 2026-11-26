# Archived design track: delivery

> Superseded where docs/DECISIONS_LOG.md differs.

# DELIVERY PLAN: AI CCTV SaaS, Phases 0-8

Lens: delivery, QA, frontend. All paths are relative to `D:/AI Vision/` unless absolute.

## 0. Contradictions and flags to settle first

| # | Flag | Resolution |
|---|---|---|
| F1 | The `frontend` research item has no `verification` key, so it was never adversarially checked. Its pins (Caddy, FFmpeg, Node), Next 16.4 with TS 7, and Caddy snippets are single-source. PG, uv and MediaMTX hashes are corroborated by other lanes. | Phase 0 spikes S1-S5 gate it. Bootstrap cross-checks each file against the publisher's checksum asset as well as our pin. |
| F2 | T5 (RTSPS ingest on TCP 443) and T10 (Caddy on 443) collide on a single VM with one IP. | Put HAProxy in TCP mode on 443 with SNI passthrough: `ingest.*` to MediaMTX 8322, everything else to Caddy 8443 with PROXY v2. It also supplies the per-source connection-rate limit that verification asks for. Alternative: second IP. Dev uses 8322, so no conflict. ADR-0012. |
| F3 | `rtspEncryption: strict` breaks AI workers reading plain RTSP. | Use `optional`. `rtspAddress` binds loopback/private only, `rtspsAddress` is public. |
| F4 | With `authHTTPExclude: []`, MediaMTX API calls from the media agent re-enter the agent's own hook. | Hook and API client must be fully async. Hook answers `action in {api,playback,metrics,pprof}` by constant-time compare of `AIV_MEDIA_INTERNAL_PASS`. Test `test_hook_reentrancy`. |
| F5 | PyAV pin 18.1.1 was researched for Python 3.11. Its cp311-abi3 wheel covers 3.13, and prft was verified there. | Keep 18.1.1; do not move to 19.x. numpy 2.4.6 (openvino needs <2.6). |
| F6 | `__Host-` over `http://localhost` is unverified. Untrusted-cert `fetch` to a second origin fails silently. | Dev is HTTPS only (`app.localhost:8443`, `media.localhost:8443`) with our own dev CA. `aiv open` starts Edge with a throwaway profile and `--ignore-certificate-errors-spki-list`. Playwright uses `ignoreHTTPSErrors`. No insecure-cookie code path exists. |
| F7 | uuidv7 leaks creation time, but T5 wants unguessable paths. | `tenant.media_key` and `stream.path_key` are 26-char base32 CSPRNG values. Path regex `^t/[0-9a-z]{26}/s/[0-9a-z]{26}$`. |
| F8 | httpx2 uses the OS trust store, so the dev CA is unknown to edge. | `AIV_EDGE_CA_FILE` builds an explicit SSLContext. Forbidden when `AIV_ENV=prod`. |
| F9 | `theseus` contrib contents not inspected. | Use core only (`uuidv7()`, `gen_random_uuid()`, `sha256()`); no extensions. |
| F10 | Port 3000 is used by the sibling marketing site. | Web 3100, admin 3101. Windows excludes TCP 50000-50059; unused here. |
| F11 | File downloads need the owner's explicit yes (file, source, size). | Gate G0: orchestrator shows the section 4 tables once and waits. |
| F12 | Measured now: 971 MB free of 7.9 GB, 17 GB pagefile, D: 133 GB free, PowerShell 5.1 only (no pwsh), system `core.autocrlf=true`, long paths on, VC++ runtime present. | Scripts are ASCII and PS 5.1 compatible. `.gitattributes` forces LF. Heavy-lock with a RAM guard. |
| F13 | T1 lists five Python packages; simulators need a home. | Sixth dev-only uv member `simulators`, never packaged. |

## 1. Repository tree

Python import names: `aivision_contracts`, `aivision_backend`, `aivision_edge`, `aivision_ai`, `aivision_media_agent`, `aivision_sim`.

```
D:/AI Vision/
  README.md  CHANGELOG.md  PROJECT_STATUS.md  THIRD_PARTY_NOTICES.md
  pyproject.toml  uv.lock  .python-version(3.13)  .editorconfig  .gitattributes  .gitignore  .env.example
  contracts/src/aivision_contracts/{common,permissions,edge,media,ai,events,evidence}/   contracts/tests/
  backend/
    alembic.ini  migrations/{env.py,versions/}
    src/aivision_backend/
      core/      settings db errors logging redaction clock ids deps middleware sse crypto
      infra/     jobs outbox eventbus ratelimit locks objectstore/ mailer metrics
      modules/   identity tenancy users edge recorders cameras streams live ai events evidence
                 notifications reports audit billing support compat   (each: router schemas service repo models jobs)
      platform/  auth tenants plans usage edgehealth compat aimodules config audit support
      apps/      api.py platform.py worker.py gateway.py registry.py
      tools/     export_openapi seed create_platform_admin verify_audit
    tests/{unit,db,isolation,api,platform}/
  edge-connector/
    src/aivision_edge/{core,identity,control,store,recorders/{discovery,onvif,hikvision,dahua,generic,canary,breaker},
                       media/{pump,mediamtx,ffmpeg,health},diag,setup_ui/{server,static},service/{windows,linux},update}
    packaging/{pyinstaller,inno,systemd}  tests/{unit,integration}
  ai-engine/ src/aivision_ai/{registry,detect/{openvino_backend,ort_backend},decode,track,rules,sched,pipeline,client,bench}
             models/models.lock.json  tests/
  media/     agent/{src/aivision_media_agent,tests}  config/{cloud.yml.tmpl,edge.yml.tmpl,mock-nvr.yml.tmpl}
  simulators/src/aivision_sim/{mock_nvr/{isapi,dahua,onvif,wsd},faultproxy,loadgen}
  frontend/
    package.json  pnpm-workspace.yaml  pnpm-lock.yaml  .npmrc  biome.json  tsconfig.base.json
    apps/web/{app,features,lib,e2e,proxy.ts,next.config.ts}   apps/admin/{...same}
    packages/{ui,api-client,player,zone-editor,next-config}   tools/openapi/ (typescript 5.9.3 only)
  tests/     integration/ acceptance/ e2e_live/ repo/ load/ support/
  scripts/   aiv.ps1  lib/{Common,Heavy,Download,Proc,Env}.ps1  toolchain.lock.json  py/{devcerts,fixtures,status,secretscan,licence_gate}.py
  infrastructure/ docker/{backend,media-agent,ai-engine,web,admin}.Dockerfile
                  compose/{compose.yml,compose.dev.yml,compose.prod.yml,.env.prod.example}
                  caddy/{Caddyfile.dev,Caddyfile.prod}  haproxy/haproxy.cfg
                  monitoring/{prometheus.yml,alerts.yml,grafana/}  scripts/{backup.sh,restore.sh,deploy.sh}  systemd/
  docs/      (19 docs)  adr/  phases/phase-N.md  evidence/ACxx/  delivery/{WORKPACKAGES.md,DECISIONS_LOG.md}
             openapi/{tenant,platform}.json
  .github/workflows/{ci.yml,nightly.yml}
  .tools/ (ignored: binaries, uv-cache, python, pnpm-store)   .local/ (ignored: pgdata, logs, run, certs, secrets, media, evidence, fixtures, reports)
```

**22 docs.** Root: README, CHANGELOG, PROJECT_STATUS. `docs/`: the other 19. `docs/adr/0001..`: 0001 uv workspace, 0002 RLS, 0003 opaque sessions, 0004 media server, 0005 edge pump, 0006 no Redis, 0007 AI runtime, 0008 evidence store, 0009 sealed credentials, 0010 admin as separate app, 0011 SSE realtime, 0012 SNI demux, 0013 dev TLS, 0014 simulators, 0015 status vocabulary.

**Root `pyproject.toml`**
```toml
[project] name="aivision-root" version="0.1.0" requires-python=">=3.13,<3.14"
[tool.uv] package=false  exclude-newer="2026-11-23T00:00:00Z"
[tool.uv.workspace] members=["contracts","backend","edge-connector","ai-engine","media/agent","simulators"]
[dependency-groups] dev=["pytest","pytest-asyncio","pytest-timeout","ruff","pyright","respx-equivalent or httpx2 MockTransport","moto[server]","check-jsonschema","psutil","pip-audit"]
[tool.pytest.ini_options] asyncio_mode="auto" timeout=60 addopts="-ra --strict-markers"
markers=["unit","db","isolation","api","integration","media","ai","e2e","fault","load","acceptance","windows","hardware"]
[tool.ruff] line-length=110 target-version="py313"; select E,F,I,UP,B,S,ASYNC,RUF,PL(subset),DTZ; C901 max 12; file limit 500 lines via tests/repo
[tool.pyright] typeCheckingMode="strict" for contracts, backend/core, backend/modules/identity, media/agent; "standard" elsewhere
```
Extras: `ai-engine[openvino]`, `ai-engine[ort]`, `ai-engine[decode-av]`, `ai-engine[decode-cv]`. Edge must never resolve `av`, `opencv*` or GPL packages (`tests/repo/test_edge_closure.py` runs `uv export --package aivision-edge`).

**pnpm:** `packageManager: pnpm@11.29.0` (installed 11.11; if auto-switch fails, pin 11.11.0 and record it). `.npmrc`: `save-exact=true`, `strict-peer-dependencies=true`, `store-dir` to `.tools/pnpm-store`. Default `minimumReleaseAge` kept.

**.gitignore:** `.tools/ .local/ .venv/ node_modules/ .next/ __pycache__/ *.pem *.key *.pfx .env .env.* !.env.example !.env.prod.example *.onnx *.mp4 *.webm playwright-report/ test-results/ dist/ build/`.
**.gitattributes:** `* text=auto eol=lf`, `*.ps1 eol=crlf`, `*.woff2 *.png binary`.

## 2. Work packages

### 2.1 Operating rules for agents
| Rule | Detail |
|---|---|
| Roles | ORC (orchestrator) plus at most 3 agents: A backend, B frontend, C edge/media/AI. QA duties rotate: whoever writes a simulator never writes the adapter it tests. |
| Git | Sub-agents never run git write commands. ORC reviews the diff, runs the gate, commits. Single working tree, no worktrees. |
| Shared files | Only ORC writes root configs, lockfiles, `registry.py`, `compose*`, `PROJECT_STATUS.md`, `CHANGELOG.md`, `contracts/` after freeze, migrations (token held by one WP at a time). Agents request changes in their hand-back. |
| Dependencies | All phase 1-8 deps declared in WP1.0, so lockfiles stay stable. |
| Heavy lock | Every pytest-with-DB, pyright, `next build`, tsc, Playwright, media or AI run goes through `aiv heavy -Label x -- <cmd>` (named mutex `Local\aivision-heavy`, abandoned-mutex safe, RAM guard 700 MB, wait 20 min). Light runs (ruff, biome, pure unit) use a 2-slot semaphore, guard 350 MB. |
| Contract first | Each phase starts with an ORC contract commit: Pydantic schemas, route signatures, OpenAPI export, TS types, migration DDL. Then parallel work starts. Unfinished routes return 501 `not_implemented`; `test_no_501_routes` must pass at each phase end. |
| Hand-back | Agent returns files changed, commands run with exit codes, test counts, known gaps, contract change requests. |
| Resume | `docs/delivery/WORKPACKAGES.md` holds state per WP (todo/doing/review/done and commit). Any new session resumes from it. |

Sizes: S under 1 h, M 1-2 h, L 2-4 h agent time. P = can run parallel with siblings.

### 2.2 Phase 0: audit, plan, spikes
| WP | Owned paths | Deliverables | Acceptance | Dep | P |
|---|---|---|---|---|---|
| 0.0 ORC S | root files, `scripts/` skeleton | git init, ignore files, workspaces, `aiv.ps1`, heavy lock | `aiv doctor` exit 0 | - | no |
| 0.1 ORC M | `.tools`, `scripts/toolchain.lock.json` | **G0 owner approval**, downloads, sha256, self-test | `aiv bootstrap; aiv doctor -Strict` | 0.0 | no |
| 0.2 A M | `docs/*`, `docs/adr/*` (v0) | all 22 docs: design content, "Not implemented yet" markers | `tests/repo/test_docs_present.py` | 0.0 | yes |
| 0.3 C M | `.local/spikes`, `docs/adr/00{04,05,07}` | Spikes below, numbers recorded | spike JSON in `docs/evidence/spikes/` | 0.1 | one at a time |

**Spikes:** 
- S1 PG18: initdb builtin C.UTF-8, roles, `uuidv7()`, definer ownership, `pg_dump`/`pg_restore` present in zip.
- S2 mock NVR `alwaysAvailableFile` with digest and slash paths; else the FFmpeg `-stream_loop` fallback.
- S3 edge forward over RTSPS with `destFingerprint`; wrong fingerprint refused; `rtspTransports:[tcp]` proven by no UDP sockets; hook fail-open reproduced.
- S4 YOLOX-Tiny loads in OpenVINO and ORT; tensor names; latency p50/p95 at 1 and 2 threads.
- S5 `next build` plus TS 7 plus Biome on this machine, with peak RAM. Fallback TS 6.0.3.
- S6 fault proxy throttling below bitrate: teardown count per minute (decides default pump, sub-stream only).

**Gate 0:** S1, S2, S3, S5 pass or fallback chosen by ADR.

### 2.3 Phase 1: foundation
| WP | Owned paths | Deliverables | Acceptance command | Dep | P |
|---|---|---|---|---|---|
| 1.0 ORC M | `contracts/`, root deps, `apps/registry.py` with empty module stubs | Contract freeze CF1-CF6 | `aiv test contracts` | G0 | no |
| 1.1 A L | `backend/{migrations,src/../core,src/../infra}`, `backend/tests/{unit,db}` | migrations 0001-0004, tenant session, jobs, outbox, rate limit, audit chain, problem+json, redaction | `aiv test backend-db` | 1.0 | yes |
| 1.2 B L | `frontend/**` except features | workspaces, tokens, ui kit, api-client codegen, both app shells, login placeholder wired in Phase 2 | `aiv test web-unit; aiv build web` | 1.0 | yes |
| 1.3 C M | `scripts/**`, `infrastructure/caddy`, `.github/**`, `tests/{repo,support}` | profiles, certs, env generation, CI files, repo tests | `aiv up A; aiv status; aiv test repo` | 1.0 | yes |

**Contract freeze:** CF1 ids, errors, pagination, status enums. CF2 permission keys and role matrix. CF3 DDL. CF4 edge envelopes. CF5 media ticket, hook, agent API. CF6 AI config, event ingest, evidence.

**Migration allocation** (linear; filename = id):
0001 roles_schemas_functions, 0002 identity_tenancy, 0003 audit_jobs_outbox, 0004 billing_platform, 0005 edge, 0006 recorders_cameras, 0007 streams_live, 0008 compat_usage, 0009 ai_zones, 0010 events, 0011 evidence, 0012 notifications_reports, 0013 support_grants, 0014+ hardening. Each later phase may only add, never edit, a committed migration.

**Gate 1:** RLS allowlist meta-test green; `alembic upgrade head`, `downgrade base`, `upgrade head`; `alembic check`; `next build` ok.

### 2.4 Phase 2: tenants, sites, users, super admin core
| WP | Owned paths | Deliverables | Tests | Dep | P |
|---|---|---|---|---|---|
| 2.1 A L | `modules/{identity,users,audit}` + tests | register, verify email, login, sessions, tenant switch, password reset, invites, RBAC deps, CSRF | `test_auth_*`, `test_csrf_*`, `test_enumeration_uniform`, `test_session_revocation_immediate` | G1 | yes |
| 2.2 C L | `modules/{tenancy,billing}`, `platform/{auth,tenants,plans,audit}` + tests | company, sites, entitlements, TOTP admin, suspend/activate | `test_entitlement_create_only`, `test_past_due_never_disables_cameras`, `test_platform_cannot_read_tenant_tables` | G1 | yes |
| 2.3 B L | `apps/web/features/{auth,sites,users,company}`, `apps/admin/features/{auth,tenants,plans,audit}` | screens | Vitest, then Playwright `auth.spec`, `sites.spec`, `rbac-nav.spec` | 2.1 contract | yes |

**Gate 2:** isolation suite covers every existing route (auto-enumerated, 7.3).

### 2.5 Phase 3: edge MVP
| WP | Owned paths | Deliverables | Tests | Dep | P |
|---|---|---|---|---|---|
| 3.1 A L | `modules/{edge,recorders}`, `apps/gateway.py` | pairing, device token, WS gateway, commands, shadow, revoke, heartbeat/offline sweeper | `test_pairing_*` (burn after 5, expiry, reuse, wrong tenant), `test_epoch_fencing`, `test_command_idempotent` | G2 | yes |
| 3.2 C L | `edge-connector/src/../{core,identity,control,store,diag}` | keypair, DPAPI store, WS client, backoff, reported state, diagnostics, log redaction | `test_secret_at_rest`, `test_full_jitter`, `test_redaction_corpus` | CF4 | yes |
| 3.3a A/B M | `simulators/**` | mock NVR (ISAPI digest with lockout, Dahua 403, ONVIF, WSD), fault proxy. **Not written by 3.3b author.** | `test_mock_nvr_*` | CF4 | yes |
| 3.3b C L | `edge-connector/src/../recorders` | WSD, ONVIF, Hikvision, Dahua, generic, canary, breaker, status mapping | `test_breaker_*`, `test_canary_refuses_basic_only`, `test_canary_refuses_redirect`, `test_xxe_rejected` | 3.2 | after 3.2 |
| 3.4 B M | `edge-connector/src/../setup_ui` | local setup UI plus loopback gate | `test_setup_ui_host_origin_gate`, Playwright `edge-setup.spec` | 3.2 | yes |
| 3.5 B M | `apps/web/features/{edge,onboarding}` | edge list/detail, pairing dialog with fingerprint confirm, wizard steps 1-6 | `pairing.spec`, `onboarding.spec` | 3.1 | yes |

**Gate 3:** `tests/integration/test_pair_discover_enumerate.py` (real PG, API, gateway, connector, mock NVR).

### 2.6 Phase 4: live video (critical; nothing else runs in parallel with its integration step)
| WP | Owned paths | Deliverables | Tests | Dep | P |
|---|---|---|---|---|---|
| 4.1 C L | `media/**` | media agent: hook, tickets, reconcile 60 s, kicks, counters, clip extract; config templates | `test_hook_expireAt_exact_bytes`, `test_hook_401_on_empty`, `test_hook_denylist`, `test_srt_denied`, `test_hook_reentrancy` | CF5 | yes |
| 4.2 C L | `edge-connector/src/../media` | MediaMTX supervisor, wrong-password self-test, byte-delta health, FFmpeg fallback pump, ticket rotation | `test_self_test_wrong_password_401`, `test_percent_encode_and_dollar_g1`, `test_health_from_byte_deltas` | 3.2, S6 | after 4.1 |
| 4.3 A L | `modules/{streams,live,cameras}` | assignment and epoch, publish tickets, `POST /live/sessions`, readiness, stream_sessions | `test_ticket_claims`, `test_epoch_stale_denied`, `test_viewer_site_scope` | CF5 | yes |
| 4.4 B L | `packages/player`, `apps/web/features/live` | WHEP client, HLS fallback, tile state machine, grid | `player.state.test`, `renewal.test`, `live-grid.spec` | CF5 | yes |
| 4.5 ORC L | `tests/{integration,e2e_live}` | end-to-end, fault matrix | `aiv test media; aiv test e2e-live` | all | no |

**Gate 4 (hard):** two mock channels reach an Edge (msedge) browser via WHEP with `framesDecoded` growing; HLS fallback proven with ICE blocked; wrong-tenant ticket rejected; kill-link recovery proven. No Phase 6/7 merge until green.

### 2.7 Phase 5: camera and recorder dashboard
| WP | Owned paths | Deliverables | Tests | P |
|---|---|---|---|---|
| 5.1 A M | `modules/{recorders,cameras,compat}`, `platform/compat`, usage counters | enable/disable forwarding, main/sub, remove, groups, sealed credentials (ECIES P-256 in browser to device key), compat registry | `test_cloud_never_has_plaintext`, `test_compat_supported_requires_evidence` | yes |
| 5.2 B L | `apps/web/features/{cameras,recorders,edge}` (edge handed over from 3.5) | lists, detail tabs, stream test, diagnostics | `cameras.spec`, `recorders.spec` | yes |
| 5.3 C M | `platform/{usage,edgehealth,config}`, `apps/admin/features/*` (handed over from 2.3) | admin screens | `admin.spec` | yes |

### 2.8 Phase 6: AI
| WP | Owned paths | Deliverables | Tests | P |
|---|---|---|---|---|
| 6.1 C L | `ai-engine/{registry,detect,decode,bench}` | two backends, hash-pinned registry, PyAV and OpenCV readers | `test_model_sha256`, `test_preproc_golden`, `test_backend_parity`, `test_eof_backs_off` | yes |
| 6.2 C L | `ai-engine/{track,rules,sched,pipeline,client}` | tracker, FSM, leases, mailbox | table-driven FSM, `test_schedule_24_00_and_dst`, `test_fence_rejects_stale` | after 6.1 |
| 6.3 A L | `modules/{ai,events}`, `platform/aimodules` | module registry (1 available, rest `planned`), config, zones, ingest, dedup, ack/resolve | `test_planned_modules_not_enableable`, `test_event_idempotent`, isolation | yes |
| 6.4 B L | `packages/zone-editor`, `apps/web/features/{ai,events}` | zone editor, config forms, event list/detail | `zone-editor.spec`, `events.spec` | yes |

### 2.9 Phase 7: evidence, notifications, reports
| WP | Owned paths | Deliverables | Tests | P |
|---|---|---|---|---|
| 7.1 C L | `infra/objectstore`, `modules/evidence` | snapshot, clip with /list duration check, retention, legal hold, signed URLs, audited download | `test_clip_partial_flagged`, `test_signed_url_expiry`, `test_cross_tenant_url_denied`, moto S3 | yes |
| 7.2 A M | `modules/{notifications,reports}`, `infra/mailer` | in-app, email via SMTP adapter (file sink in dev), CSV reports | `test_notification_site_scope`, `test_csv_formula_injection_escaped` | yes |
| 7.3 B L | `apps/web/features/{evidence,notifications,reports,overview,audit,billing}` | gallery, inbox, reports, overview, audit, usage | `evidence.spec`, `notifications.spec` | yes |

### 2.10 Phase 8: security, reliability, packaging, close-out
| WP | Owned paths | Deliverables | P |
|---|---|---|---|
| 8.1 A L | `modules/support`, `platform/support`, security tests | support grants in RLS, rate limits, headers, threat tests, SBOM and licence gate | yes |
| 8.2 C L | `tests/{load,fault}`, `infrastructure/scripts` | fault matrix, 10/100-tenant load, backup/restore rehearsal, audit verifier | heavy |
| 8.3 C M | `edge-connector/{packaging,src/../{service,update}}` | PyInstaller onedir build, Inno script, signed manifest (test key), A/B logic | yes |
| 8.4 B M | `infrastructure/{docker,compose,haproxy,monitoring}` | deployment files, schema-validated | yes |
| 8.5 ORC L | `docs/**`, `tests/acceptance` | acceptance run, final docs, PROJECT_STATUS | no |

**Critical path:** 0.1, 0.3, 1.0, 1.1, 2.1, 3.1 with 3.2, 4.1-4.5, 6.1-6.3, 7.1, 8.5.

## 3. Frontend design

### 3.1 App split
Two Next apps, `apps/web` (tenant) and `apps/admin` (super admin), sharing `packages/ui`. Route groups are rejected because:
- admin bundles and routes would ship on the tenant hostname;
- host-only `__Host-` cookies and network allowlisting need a separate host;
- a separate build gives an independent patch and deploy.

Admin costs no RAM unless profile F runs. Both use `output:'standalone'`, nonce CSP from `proxy.ts`, no Server Actions, `use cache`, rewrites or image optimisation (`tests/repo/test_next_banned_features.py`).

### 3.2 Route map (tenant; tenant comes from the session, never the URL)
| Route | Permission | Content |
|---|---|---|
| `/login /register /verify-email /forgot-password /reset-password /accept-invite /select-tenant` | public | auth |
| `/overview` | `overview.read` | online/offline counts, live events, edge health, usage strip |
| `/onboarding` | `edge.manage` | wizard from `GET /api/v1/onboarding/state` (computed from data) |
| `/live`, `/live/[cameraId]` | `live.view` | grid, search, site, group, layout in URL (nuqs) |
| `/cameras`, `/cameras/[id]?tab=stream,ai,zones,events,diagnostics` | `camera.read` | forwarding, AI, reconnect, main/sub, remove |
| `/recorders`, `/recorders/[id]` | `recorder.read` | discover/manual, auth, channels, compat badge |
| `/edge`, `/edge/[id]?tab=status,diagnostics,commands,logs,version` | `edge.read` | pair, revoke, restart, update |
| `/sites`, `/sites/[id]` | `site.read` | sites |
| `/ai`, `/ai/configurations/[id]` | `ai.read` | one available module, others "Planned" with no enable control |
| `/events`, `/events/[id]` | `event.read` | ack, resolve, export |
| `/evidence`, `/reports`, `/notifications`, `/audit` | `evidence.read`, `report.read`, self, `audit.read` | per brief |
| `/users`, `/settings/{company,security,retention,notifications,support-access,profile}`, `/billing` | `user.read`, per page | roles and site scopes, sessions, support grants, plan and usage |

Admin: `/login /totp /overview /tenants /tenants/[id] /plans /subscriptions /usage /edge-health /compatibility /ai-modules /config /support /releases /audit /admins`.

Role matrix: Company Admin all; Site Manager all within assigned sites except billing, users at tenant level, audit; Security Operator live, events, evidence read/download, ack; Viewer live and event read. Nav items declare a permission; `GET /api/v1/me` supplies permissions and site scopes; the API enforces.

### 3.3 Design tokens (`packages/ui/src/tokens.css`, contrast computed against backgrounds)
| Token | Dark | Light |
|---|---|---|
| canvas / surface / raised | `#111013 / #1a191d / #222126` | `#faf9f8 / #ffffff / #ffffff` |
| text / muted | `#f8f8f7` (17.9) / `#a3a09b` (7.3) | `#1a191d` (16.6) / `#57565c` (6.9) |
| hairline / control border | `#3a3937` decorative only / `#6f6d74` (3.7) | `#e4e2df` / `#6f6d74` (4.9) |
| brand fill | `#ae3135` with white text (6.4) | same |
| brand text, link, focus ring | `#e17c81` (6.7); `#ae3135` fails on dark (2.97) | `#ae3135` (6.1) |
| severity critical/high/medium/low | `#ff6b61 #ffa94d #ffd43b #74c0fc` | `#c92a2a #b35900 #8a6100 #1864ab` |
| status online/degraded/offline/error | `#51cf66 #fcc419 #a3a09b #ff6b61` | `#237a3b #8a6100 #57565c #c92a2a` |

- Primary action is neutral (ink on canvas inverse). Crimson is brand accent only, so it never competes with alarm red. Severity always has icon, label and colour.
- Offline is grey with a slashed icon, never red or green.
- Fonts: copy three woff2 from `D:/Technobren/src/fonts` with OFL notices. Logo unmodified on a white plate.
- Density: 13 px base, 32 px rows, 4 px grid, tabular numerals in mono.

### 3.4 Components
`packages/ui`: AppShell, SideNav, TopBar, TenantSwitcher, SiteFilter, Button, IconButton, Field, Select, Combobox, Dialog, ConfirmDialog (typed confirm for destructive), Drawer, Tabs, Toast, DataTable (TanStack v9, cursor paging), StatusBadge, SeverityBadge, HealthTimeline, KeyValue, CodeReveal (pairing), Stepper, EmptyState, ErrorState (problem code and request id), Skeleton, StaleBanner, DateTime (site tz and UTC tooltip), PermissionGate, UsageMeter.
`packages/player`: `WhepClient`, `HlsClient`, `useLiveTile`, `LiveTile`, `LiveGrid`.
`packages/zone-editor`: `ZoneEditor`, geometry and validation (pure).

### 3.5 Data layer
- `aiv openapi` runs `export_openapi`, writing `docs/openapi/{tenant,platform}.json`, then openapi-typescript in `frontend/tools/openapi` (TS 5.9.3) to `packages/api-client/src/{tenant,platform}.d.ts`. Drift test in CI.
- openapi-fetch middleware adds `X-AIV-CSRF: 1`, parses problem+json to `ApiError{status,code,detail,fieldErrors,requestId}`; 401 goes to login with `next`; 402/409 `entitlement_exceeded` opens the plan dialog.
- Query keys `[resource, id|filters]`; mutations invalidate; no optimistic update on security-relevant actions.
- Tenant switch: rotate session, `queryClient.clear()`, BroadcastChannel reload of other tabs.

### 3.6 Realtime
`GET /api/v1/stream` (SSE, cookie auth, Caddy `flush_interval -1`). Frames carry hints only: `{seq,type,ids,site_id}` with types `event.created|event.updated|camera.status|edge.status|notification.created|session.revoked`. Server filters by tenant and site scope; client invalidates queries. `Last-Event-ID` resume; on gap the server sends `resync`. Heartbeat 15 s; two misses show StaleBanner and poll every 15 s. On `session.revoked` the player is destroyed first.

### 3.7 Live tile and grid
States: `idle -> authorising -> connecting(whep) -> playing -> renewing(make-before-break) -> playing`; failures: `stalled(5 s no framesDecoded) -> reconnect -> fallback(hls) -> error{offline|unsupported_codec|no_permission|capacity}`. Show camera truth from backend status; never show a frozen last frame without a "Last frame hh:mm:ss" overlay. Grid 1, 4, 9, 16 (cap 16 sub-streams, staggered start 150 ms), main stream only in single view, stop on IntersectionObserver exit or hidden over 30 s, WHEP DELETE on close, full jitter 1-30 s. Media token only in memory.

### 3.8 Zone editor
SVG `viewBox="0 0 1 1"` over a snapshot with matched aspect ratio. Reducer: `add|move|insert|delete|undo|redo|reset`. 3-32 vertices, values 0..1, no self-intersection, area > 0.0005. Vertices are focusable buttons: arrows nudge 0.005 (Shift 0.02), Delete removes; a coordinate table is the non-pointer alternative. Stores `snapshot_id`, width/height, `stream_config_hash`; a mismatch shows "Zone may be stale".

### 3.9 Onboarding wizard
1 Company, 2 Site, 3 Generate pairing code, 4 Wait for connector and confirm fingerprint, 5 Discover or manual recorder (result arrives via edge command), 6 Authenticate, 7 Channels and select (none preselected), 8 Stream test with the six brief statuses verbatim, 9 Start forwarding and first live frame, 10 AI config, 11 Done. Resumable; each step shows edge-reported truth and last check time.

### 3.10 States, forms, accessibility
- Every data view implements loading (skeleton), empty (reason plus next action), error (code, retry, request id), stale, forbidden.
- RHF plus zod mirrored from OpenAPI constraints; server field errors mapped; passwords never in query cache; `autocomplete` set.
- WCAG 2.2 AA: axe on every route in both themes, focus order, skip link, live region for new alerts (polite, coalesced), reduced motion, 24 px targets, no colour-only meaning, keyboard grid navigation.

### 3.11 Frontend tests
| Layer | Tool | Scope |
|---|---|---|
| unit | Vitest, happy-dom, `maxWorkers=1` | reducers, player FSM with fake RTCPeerConnection, permission gates, formatters |
| component | Testing Library, MSW 3 | forms, tables, error/empty states |
| e2e-ui | Playwright `channel:'msedge'`, workers 1, against `next start` and real API+PG | auth, RBAC nav, sites, users, edge, events, admin, axe |
| e2e-live | Playwright msedge, autoplay flag | live grid, renewal, fallback, offline |

Never run `playwright install`. Bundled Chromium is not used for H.264 tests.

## 4. Toolchain bootstrap

Target `.tools/<name>/<version>/`. Lock: `scripts/toolchain.lock.json` `{name,version,url,bytes,sha256,upstream_checksum_url,dest,required}`.

| Tool | Version | URL | Bytes | sha256 | Needed |
|---|---|---|---|---|---|
| uv | 0.13.10 | `https://github.com/astral-sh/uv/releases/download/0.13.10/uv-x86_64-pc-windows-msvc.zip` | 15,641,577 | `297b3881fe1adfb922becc2c1613202abb41dc83ea5ff43d472aa087ca1f8683` | yes |
| PostgreSQL | 18.7.0 | `https://github.com/theseus-rs/postgresql-binaries/releases/download/18.7.0/postgresql-18.7.0-x86_64-pc-windows-msvc.zip` | 49,797,717 | `64948bd862b2f9c253067d3476e971b8b31291376fb004c5c7d5d016509401f7` | yes |
| MediaMTX | 1.21.4 | `https://github.com/bluenviron/mediamtx/releases/download/v1.21.4/mediamtx_v1.21.4_windows_amd64.zip` | 28,846,750 | `835645b2700ffce4d2b6cb04bfa0aadce95335da6dfc0d7c2114e6da585734f8` | yes |
| FFmpeg LGPL shared | n9.0.2-39 | `https://github.com/BtbN/FFmpeg-Builds/releases/download/autobuild-2026-10-31-12-59/ffmpeg-n9.0.2-39-g7adfbe40dc-win64-lgpl-shared-9.0.zip` | 76,576,818 | `e907b01fa4783913151237e37df2a10fa97d99a1598a021bf59d4ae62ffed4c0` | yes (fixtures, fallback pump) |
| Caddy | 2.11.9 | `https://github.com/caddyserver/caddy/releases/download/v2.11.9/caddy_2.11.9_windows_amd64.zip` | 18,384,117 | `ad93112d335ee687100c4c9f11bced16ca590377976b7fe7883882b9e797e472` | yes |
| Node | 24.22.3 | `https://nodejs.org/dist/v24.22.3/node-v24.22.3-win-x64.zip` | 37,762,649 | `e612af99f626ab415ea225af6bce5c971feb448cb5cae250bb1c3fa50c5f7d9f` | optional (security patch level; 24.13 works) |
| YOLOX-Tiny | 0.1.1rc0 | `https://github.com/Megvii-BaseDetection/YOLOX/releases/download/0.1.1rc0/yolox_tiny.onnx` | 20,219,662 | `427cc366d34e27ff7a03e2899b5e3671425c262ea2291f88bb942bc1cc70b0f7` | yes |
| Clip A (CC0) | Commons | `https://upload.wikimedia.org/wikipedia/commons/8/8b/Airport_moving_walkway.webm` | ~10.7 MB | record on first download | yes |
| Clip B (CC BY 4.0) | Intel sample | `https://github.com/intel-iot-devkit/sample-videos/raw/master/people-detection.mp4` | 5,482,579 | record on first download | yes |

Totals: about 228 MB required + 36 MB Node. Python 3.13 via uv (about 25 MB), wheels (about 260 MB, incl. openvino 85) and pnpm store (about 600 MB, estimate). Disk about 3 GB on D:. Not needed locally: Redis, SeaweedFS, Docker, EDB PG, TURN.

Fixtures (`scripts/py/fixtures.py`): H.264 sub 640x360@10 fps `-bf 0 -g 20` via libopenh264, main 1080p@15, one H.265 negative fixture only if an encoder exists (else that test is AWAITING VALIDATION), plus testsrc2 with burned-in frame counter for latency and gap checks. Output to `.local/fixtures`; `SOURCES.md` committed.

**Bootstrap flow:** show table; `-Accept` required; `C:\Windows\System32\curl.exe -fL --retry 3 -o "<tmp>"`; check bytes and sha256; compare upstream checksum; extract with `C:\Windows\System32\tar.exe -xf` into a fresh dir; smoke `--version`; write `.tools/manifest.json`. Mismatch deletes the file and aborts.

**Space-in-path rules:** always `& "$Root\..."`; `Start-Process -ArgumentList` builds one string via `Join-QuotedArgs` (PS 5.1 does not quote arrays); settings in `postgresql.conf` includes, never `pg_ctl -o`; MediaMTX config as single quoted argv with cwd `.local\media\<role>`; Caddy via `{$AIV_ROOT}` quoted; Python `subprocess` list args only; env `UV_CACHE_DIR`, `UV_PYTHON_INSTALL_DIR`, `UV_PYTHON_PREFERENCE=only-managed`, `UV_LINK_MODE=hardlink`. Repo test greps for unquoted `$Root`. Scripts ASCII only.

**`aiv.ps1` verbs:** `bootstrap doctor env certs db-init migrate seed up <A|B|C|D|F> down status mem logs heavy test <suite> lint types openapi build <web|admin> accept open backup restore-test`.

## 5. Local run profiles

### 5.1 Profiles and RAM (estimates; `aiv mem` records measured WorkingSet to `docs/evidence/ram.json`)
| Profile | Processes | Est. MB |
|---|---|---|
| A | PG 120, api+gateway (embedded worker) 180, Caddy 35, `next dev` 600-1200 or `next start` 160 | 500-1500 |
| B | PG, api, Caddy, cloud MediaMTX 60, media agent 80, edge connector 100, edge MediaMTX 60, mock NVR MediaMTX 60 + python 70, `next start` 160 | 925 |
| C | B without Next, plus AI 350 | 1,115 |
| D | PG, api, Caddy, `next start`, headless msedge 450 | 945; e2e-live adds the B media set (1,375, close other apps first) |
| F | PG, platform API 120, Caddy, admin `next start` | 435 |

`AIV_EMBED_WORKER=true` (dev only, separate engine with role `app_worker`) saves a process. One uvicorn worker, no `--reload`. `NODE_OPTIONS=--max-old-space-size=1024`. `aiv up` refuses below the profile's free-RAM floor and prints the top memory users; it never kills user processes. PG: `shared_buffers=64MB, max_connections=40, max_parallel_workers=0, jit=off, synchronous_commit=off`. One cluster: DBs `aiv_dev` and `aiv_test_*` cloned from template `aiv_tmpl`.

### 5.2 Ports (all env configurable; loopback unless noted)
| Service | Env | Dev default |
|---|---|---|
| PostgreSQL | `AIV_PG_PORT` | 55432 |
| API + gateway / platform API | `AIV_API_PORT` / `AIV_PLATFORM_PORT` | 8000 / 8010 |
| Media agent / AI health | `AIV_MEDIA_AGENT_PORT` / `AIV_AI_PORT` | 8020 / 8030 |
| Web / admin Next | `AIV_WEB_PORT` / `AIV_ADMIN_PORT` | 3100 / 3101 |
| Caddy HTTPS | `AIV_HTTPS_PORT` | 8443 (app, admin, media, api `.localhost`) |
| Cloud MTX RTSP, RTSPS, HLS, WHEP, ICE udp+tcp, API, metrics, playback | `AIV_MTX_*` | 8554, 8322, 8887, 8889, 8189, 9997, 9998, 9996 |
| Edge MTX API, RTSP, metrics | `AIV_EDGE_MTX_*` | 19997, 18554, 19998 |
| Edge setup UI | `AIV_EDGE_UI_PORT` | 18180 |
| Mock NVR RTSP, API, ISAPI, Dahua, WSD | `AIV_MOCK_*` | 127.0.0.77:10554, 29997, 18080, 18081, udp 13702 (3702 optional) |
| Fault proxy control, media, API | `AIV_FAULT_*` | 18900, 18322, 18443 |

### 5.3 Env files and secrets
- `.env.example` committed with names only. `aiv env` generates `.env` plus `.local/secrets/*` (ACL current user): PG role passwords, `AIV_PAIRING_PEPPER`, `AIV_MEDIA_INTERNAL_PASS`, ES256 key pairs (`media-ticket`, `device-token`), `AIV_EVIDENCE_URL_KEY`, TOTP encryption key, update-manifest test key.
- Core names: `AIV_ENV, AIV_PUBLIC_APP_ORIGIN, AIV_PUBLIC_ADMIN_ORIGIN, AIV_PUBLIC_API_ORIGIN, AIV_PUBLIC_MEDIA_ORIGIN, AIV_PUBLIC_INGEST_URL, AIV_DB_{API,WORKER,PLATFORM,MIGRATOR,BACKUP}_DSN, AIV_OBJECTSTORE=fs|s3, AIV_OBJECTSTORE_DIR, AIV_S3_{ENDPOINT,REGION,BUCKET}, AIV_SMTP_*, AIV_MAIL_SINK_DIR, AIV_EDGE_STATE_DIR, AIV_EDGE_CA_FILE, AIV_EDGE_ALLOW_LOOPBACK_RECORDER (dev only), AIV_INGEST_TLS_FINGERPRINT (dev only)`. Settings fail fast on dev-only flags in prod.

### 5.4 Dev certificates
`scripts/py/devcerts.py`: dev CA (P-256, 90 days), one leaf with SANs `app|admin|media|api|ingest.localhost, localhost, 127.0.0.1`; outputs pem, key, SPKI hash (browser flag) and leaf SHA-256 (RTSPS `destFingerprint`). Nothing is installed in any trust store.

### 5.5 Seed
`python -m aivision_backend.tools.seed --profile demo`: goes through services, not SQL; two active tenants, one suspended; 2 sites each; 4 roles; 3 plans. Random passwords written to `.local/secrets/demo-accounts.json`. No fake cameras, events or evidence: those appear only from running the pipeline. `--profile volume --tenants 1000` is for EXPLAIN tests only, DB name must end `_load`.

## 6. Deployment files (written, AWAITING VALIDATION in CI or on a server)

| File | Content |
|---|---|
| Dockerfiles | multi-stage, uv `--frozen`, non-root, read-only rootfs, healthcheck; web/admin from Next standalone; ai-engine with both backends; MediaMTX uses `bluenviron/mediamtx:1.21.4` |
| `compose.yml` | postgres 18.7, migrate (one-shot), api, worker, platform, mediamtx, media-agent (`network_mode: service:mediamtx` so the hook is loopback), ai, web, admin, caddy, haproxy; networks `edge`, `app`, `db` |
| `compose.dev.yml` | seaweedfs loopback only, mock NVR |
| `compose.prod.yml` | resource limits, restart policies, S3 env, log rotation; image digests pinned by CI |

**Local static validation:** `check-jsonschema` vendored schemas for compose and GitHub workflows, YAML parse, Caddy `caddy validate`, ruff on scripts. **CI:** hadolint, `docker compose config -q`, buildx, `up -d --wait`, smoke, haproxy `-c`, promtool, trivy.

**CI jobs (`ci.yml`, not run):** repo-checks; backend (ubuntu-24.04, postgres:18.7 service, lint, pyright, alembic up/down/check, pytest db+isolation); contracts-drift; web (biome, tsc, vitest, build, banned features); ai; media (MediaMTX linux sha `be0c05d9c8af8338116977e7f1c3fcb409fbf882075e5ab075cf8baad76a59d2`); edge-windows (windows-2025, service install smoke, PyInstaller); compose-smoke; e2e; supply-chain (pip-audit, pnpm audit, licence gate, secret scan). Actions pinned by SHA at first push; `permissions: contents: read`; concurrency cancel.

**Single-VM topology (4 vCPU, 8-16 GB, Linux, public IPv4):**
| DNS | Goes to |
|---|---|
| `app.` | Caddy: `/` Next, `/api` API |
| `api.` | Caddy: `/edge/*`, `/oauth/token` only |
| `admin.` | Caddy: IP allowlist, admin Next, `/api` platform |
| `media.` | Caddy: WHEP and HLS on the media origin |
| `ingest.` | HAProxy SNI passthrough to MediaMTX RTSPS |

Firewall in: 443/tcp, 80/tcp (ACME), 8189/udp+tcp, 22/tcp from admin IPs. Everything else closed. `ingest.` certificate: obtain via Caddy-managed ACME, mount read-only; MediaMTX reload behaviour is AWAITING VALIDATION. Production never sets `destFingerprint`.

**Backup/restore:** nightly `pg_dump -Fc` as backup role, encrypted (age), to S3, 14 daily + 8 weekly; weekly restore test; object store versioning; secrets escrow. Local rehearsal `aiv restore-test`: dump, restore to `aiv_restore_test`, compare counts, rerun RLS meta-test, verify audit chain.

**Monitoring:** Prometheus scrapes api, worker, media agent, MediaMTX, node exporter. Alerts: API 5xx, hook p99 > 250 ms, publish flap rate, edges offline spike, job dead letters, outbox lag, disk > 80 %, cert expiry < 14 d, backup age > 26 h, audit verify failure. Two Grafana dashboards (platform, media).

## 7. Test strategy

### 7.1 Status vocabulary (ADR-0015)
`PASS-LOCAL` (real software, one machine), `PASS-SIMULATED` (a simulator stands in for hardware or network), `PASS-REAL` (real hardware/network, dated, device named), `PARTIAL`, `FAIL`, `AWAITING-HARDWARE`, `AWAITING-NETWORK`, `AWAITING-CLOUD`, `AWAITING-CI`, `AWAITING-OWNER`, `NOT-STARTED`, `DESCOPED(ADR)`.
`tests/acceptance/max_status.py` caps what code may emit (AC01, 03, 11 can never emit PASS-REAL without `--hardware-run` and an operator-filled `run.json`).

### 7.2 Layers
| Suite | Marker | Runs | Budget |
|---|---|---|---|
| unit | `unit` | no IO | < 60 s per package |
| db | `db` | PG as `app_api`; asserts non-superuser | < 3 min |
| isolation | `isolation` | 7.3 | < 4 min |
| contract | `unit` | OpenAPI drift, envelope golden JSON, hook byte-exact | < 30 s |
| integration-control | `integration` | API + gateway + connector + mock NVR | < 3 min |
| integration-media | `media` | 3 MediaMTX + agent | < 6 min |
| ai | `ai` | model + clip | < 4 min |
| e2e-ui / e2e-live | `e2e` | msedge | < 10 min each |
| fault | `fault` | fault proxy | < 10 min |
| load | `load` | 10 and 100 tenants; 1000 is data volume + EXPLAIN only | manual |
| acceptance | `acceptance` | all 20 | manual |

### 7.3 Isolation suite (`backend/tests/isolation`)
- `test_catalog_allowlist`: every relation in every app schema is global-listed or has tenant_id, RLS, FORCE and exact policy text.
- `test_definer_functions`: fixed search_path, no PUBLIC EXECUTE, owner `app_definer`; `test_role_membership`: no app role in `app_definer`.
- `test_no_context_zero_rows`, `test_pool_reuse_after_commit`, `test_platform_role_denied`, `test_grant_expiry_enforced_in_policy`.
- `test_every_route_cross_tenant`: enumerates OpenAPI; every path with an id is called by tenant B with tenant A ids and must return 404; unmapped routes fail the test.
- `test_body_tenant_id_ignored`, `test_edge_cannot_claim_tenant`, `test_media_publish_read_cross_tenant`, `test_sse_cross_tenant`, `test_evidence_url_cross_tenant`, `test_notification_cross_tenant`, `test_ai_lease_cross_tenant`.
- `test_explain_list_endpoints` as `app_api`.

### 7.4 Fault matrix (`tests/integration/test_fault_*.py`)
Uplink throttle, blackhole 60 s, RST, half-open, API restart, cloud MTX restart, media agent down (fail closed), edge MTX kill, connector kill, recorder off, wrong password (max 1 credentialed attempt), recorder session limit 453, clock skew 5 min, ticket expiry, PG restart, duplicate connector (epoch ping-pong), malformed hook body.
`test_cloud_never_dials_recorder`: mock NVR binds 127.0.0.77; psutil asserts no cloud PID has that remote address.

### 7.5 Acceptance map
Evidence under `docs/evidence/ACxx/result.json` `{ac,status,commit,started,ended,env,simulated[],artefacts[],notes}`.

| AC | Test id | Artefacts | Best status here |
|---|---|---|---|
| 1 real DVR/NVR | `ac01_recorder` | adapter log (redacted) | PASS-SIMULATED; real AWAITING-HARDWARE |
| 2 two channels | `ac02_two_channels` | both path counters | PASS-SIMULATED |
| 3 always-on edge PC | `ac03_soak` (2 h local) | heartbeat CSV | PARTIAL; AWAITING-HARDWARE |
| 4 pairing right tenant/site | `ac04_pairing` | audit rows | PASS-LOCAL |
| 5 discovery/manual | `ac05_discovery` | WSD trace | PASS-SIMULATED |
| 6 recorder auth | `ac06_auth` | breaker log, attempt count | PASS-SIMULATED |
| 7 channel enumeration | `ac07_channels` | enumerated JSON | PASS-SIMULATED |
| 8 RTSP acquisition | `ac08_rtsp` | DESCRIBE, byte deltas | PASS-SIMULATED |
| 9 secure forwarding | `ac09_rtsps` | TLS, TCP-only socket proof | PASS-LOCAL |
| 10 cloud ingest | `ac10_ingest` | path ready, byte counters | PASS-LOCAL; cloud AWAITING-CLOUD |
| 11 playback other network | `ac11_remote_play` | getStats JSON | AWAITING-NETWORK; loopback playback PASS-LOCAL as sub-result |
| 12 one AI module | `ac12_ai` | detections, benchmark | PASS-LOCAL (recorded clip) |
| 13 event | `ac13_event` | event row | PASS-LOCAL |
| 14 snapshot | `ac14_snapshot` | hash, CC0 image | PASS-LOCAL |
| 15 clip | `ac15_clip` | ffprobe, duration vs request | PASS-LOCAL |
| 16 dashboard notification | `ac16_notify` | Playwright screenshot | PASS-LOCAL |
| 17 interruption and recovery | `ac17_recovery` | timeline JSON | PASS-SIMULATED |
| 18 tenant isolation | `ac18_isolation` | suite report | PASS-LOCAL |
| 19 revocation | `ac19_revoke` | time-to-kick seconds (target < 5 s) | PASS-LOCAL |
| 20 clear offline status | `ac20_offline` | status timeline, no false online | PASS-LOCAL |

`PROJECT_STATUS.md`: 1 snapshot (date, commit, phase), 2 acceptance table (generated by `scripts/py/status.py` between markers), 3 module table (Module, State, Tests, Limits), 4 awaiting list with owner action, 5 known issues, 6 how to resume, 7 measured numbers.
`docs/phases/phase-N.md` headings exactly: Phase, Implemented, Files, DB, APIs, Tests, Results, Working, Known issues, Hardware/cloud needs, Next.

## 8. Git workflow
- `git init -b main`; first commit `.gitignore`, `.gitattributes`, README only. Then branch `build/poc-phases-0-8`. No push, no remote.
- Commit per WP after its gate, plus one contract commit per phase. Annotated local tag `phase-N-complete` at each gate.
- Conventional messages: `feat(edge): ...`, `fix`, `test`, `docs`, `chore`, `build`, `ci`; body states tests run and results, and any AWAITING label.
- Attribution line at the end of every message: `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Before each commit ORC runs: secret scan, ruff, biome, affected tests, `git diff --cached --stat`, size check (no file > 1 MB except logo and fonts). Never `--no-verify`, amend or force.

## 9. Risk register and descoping

| # | Risk | Trigger | Mitigation |
|---|---|---|---|
| 1 | RAM exhaustion, thrash | free < 400 MB or command 3x budget | heavy lock, profiles, stop Next, embed worker, close apps (ask owner) |
| 2 | Forward 256-packet queue teardown | > 1 teardown/10 min in S6 | sub-stream default, FFmpeg pump fallback behind interface |
| 3 | Hook fails open | any hook body change | byte-exact test, 60 s reconciliation kicks sessions without expiry |
| 4 | Hook stalls the node | p99 > 250 ms | loopback agent, no DB, L4 rate limit |
| 5 | `alwaysAvailableFile` + digest fails | S2 fail | FFmpeg `-stream_loop` publishers (2 channels) |
| 6 | Recorder lockout | credentialed failure | canary, recorder-wide breaker, persisted count, 1 attempt |
| 7 | Basic downgrade or redirect leaks password | canary sees Basic-only/3xx | refuse; document firewall egress rule; low-privilege recorder user |
| 8 | RLS bypass through definer, membership or backfill | meta-test fails | allowlist tests, NO FORCE/FORCE backfill pattern with row assertions |
| 9 | Parallel agents collide | unexpected diff outside owned paths | ownership check script in hand-back, ORC rejects |
| 10 | Contract drift | OpenAPI or TS diff | freeze, drift test, change requests via ORC |
| 11 | Session/context runs out mid-phase | - | commit per WP, WORKPACKAGES.md resume |
| 12 | ONNX Runtime upstream gone | hash mismatch or yank | hash pin, OpenVINO first-class, telemetry off in both |
| 13 | iGPU/CPU too slow | > 200 ms/frame | 2 FPS, zone crop, 1-2 cameras, report measured numbers |
| 14 | Next/TS 7/Biome breakage | S5 fail | TS 6.0.3; pin; static export as last resort |
| 15 | New Next advisory | security post | floor 16.4.5 test, banned features, patch within 48 h |
| 16 | Simulator and adapter share the same wrong assumption | - | different authors, vendor-fact fixtures, compat stays "untested on hardware" |
| 17 | DPAPI under service account unproven | - | LOCAL_MACHINE + entropy + ACL fallback, AWAITING-HARDWARE |
| 18 | Admin-only steps (service install, installer) | - | CI windows job, scripts written, AWAITING-CI |
| 19 | Supply chain (theseus PG, npm worms) | hash mismatch | sha256, attestation, exclude-newer, minimumReleaseAge, frozen locks |
| 20 | Overclaiming | status edit by hand | max_status cap, generated table, review before close |

**Cut order when short (cut last-listed things never):**
1. Load beyond 10 tenants; Grafana dashboards. 2. Linux systemd unit, A/B updater runtime (keep manifest verify). 3. Reports beyond CSV events/uptime. 4. Email notifications (in-app stays). 5. Light theme polish, groups, report scheduling. 6. Uniview/Bosch/Hanwha templates (manual RTSP covers them). 7. FFmpeg pump, only if S6 shows forward stable on sub-streams. 8. Admin usage/config screens (API stays). 9. Second AI backend optimisation (interface stays, measured choice stays).
**Never cut:** RLS and isolation tests, pairing and revocation, TLS ingest, secret handling, correct offline status, audit, live path, real AI module with event, snapshot and clip, status honesty.
**Rules:** a cut feature is absent from nav or shown as "Planned" with no control; its route does not exist; an ADR records it; PROJECT_STATUS says DESCOPED. No placeholder data, random charts, stub success responses or sleep-based fake progress.

**Stop rules:** Gate 4 red after two fix rounds means stop Phase 6/7 parallel work and put all agents on media. Any isolation test red blocks every commit.

## 10. Owner must provide later
| Item | Unblocks |
|---|---|
| Go-ahead for the section 4 downloads | Phase 0 |
| Real DVR/NVR (Hikvision and Dahua family, any ONVIF), dedicated low-privilege user, sub-stream H.264 without B-frames | AC1, 2, 5-8, compat registry |
| Always-on Windows 10/11 PC with admin rights | AC3, service, DPAPI, installer |
| Second network (mobile/other ISP), real uplink | AC11, AC17 real |
| Domain/DNS (app, api, admin, media, ingest), cloud VM, region choice, provider account | AC10 cloud, TLS, deployment |
| Managed S3 bucket (Object Lock for audit), managed or VM PostgreSQL decision | evidence prod |
| OV code-signing certificate (cloud HSM), Inno Setup licence decision, offline update key custodian | signed installer, updates |
| SMTP provider, SMS/WhatsApp provider, sender domain | notifications |
| GitHub private repo and Actions budget | CI, compose validation |
| Payment provider choice, pricing, tax rules | billing beyond internal plans |
| Legal/privacy: DPDP, CERT-In logs, GDPR/DPIA, signage, ToS/DPA, H.264/H.265 patents, COCO-weights and FFmpeg/PyAV licence opinion | commercial launch |
| Retention defaults per country, support-access policy, on-call owner | production policy |
| Pen test and load rehearsal on a Linux host; RAM upgrade to 16 GB for the dev laptop | Phase 8 sign-off, speed |

### Critical Files for Implementation
- D:/AI Vision/scripts/aiv.ps1 (with scripts/lib/Heavy.ps1 and scripts/toolchain.lock.json)
- D:/AI Vision/contracts/src/aivision_contracts/ (common, permissions, edge, media, ai)
- D:/AI Vision/backend/migrations/versions/0001_roles_schemas_functions.py
- D:/AI Vision/media/agent/src/aivision_media_agent/ (hook, reconciliation, clip extraction)
- D:/AI Vision/docs/delivery/WORKPACKAGES.md (resume state; pairs with PROJECT_STATUS.md)
