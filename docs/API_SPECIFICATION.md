# API specification

> **Status: DESIGN.** Generated on 2026-11-26 from the reviewed blueprint v2. Nothing described here is implemented or tested yet; every capability is PLANNED, SIMULATED-ONLY, HARDWARE-DEPENDENT, PROVIDER-DEPENDENT, CLOUD-DEPENDENT, DEFERRED or UNAVAILABLE until its named test passes.
> Phase(s): P1, per phase. Where this document and [DECISIONS_LOG.md](DECISIONS_LOG.md) differ, the decision log wins (D-001).
> Machine-readable copy: contracts/api_catalogue.yaml (single source for the drift test).

## A. API conventions (final). Nothing here is implemented.

### A1. Apps, hosts, auth schemes
| Prefix | App, port, DB role | Host | Auth scheme |
|---|---|---|---|
| `/api/v1` | api, 8000, app_api | `app.<d>` only | `BrowserSession`: cookie `__Host-aiv_sid` (opaque, SHA-256 stored, Secure, HttpOnly, SameSite=Lax, Path=/). Idle 12 h, absolute 14 d. `@public` rows need no session |
| `/edge/v1` | api, 8000, app_api | `api.<d>` only, no CORS, no cookies | `DeviceToken`: Bearer ES256, 600 s, from private_key_jwt. Pairing rows use code or ES256 proof |
| `/internal/v1` | internal, 8001, app_worker | loopback or private bind, never in Caddy (`test_internal_not_routed`) | `Service <id>.<secret>`, one account per node, worker or ops tool; plus lease token where stated |
| `/admin/v1` | platform, 8010, app_platform | `admin.<d>` only | `AdminSession`: cookie `__Host-aiv_adm`, stage=full after TOTP. Idle 15 min, absolute 12 h |
| `/hooks/v1/notify` (P10) | api | `app.<d>` | provider signature over the raw body |

JWT is used only for devices, leases and media tickets. MediaMTX never sees browser sessions.

### A2. Row notation
- `GET,PUT` = two operations on one path. `{a|b}` (with a bar) = literal alternatives, one operation each. `{x_id}` = path parameter. The drift test expands both.
- Request flags: **[I]** Idempotency-Key required, **[M]** If-Match required, **[R]** step-up (re-auth <= 10 min). On a multi-method row, flags apply to the unsafe methods. `-` = no body.
- `permission` is the `x-permission` value. `a | b` = chosen by method, kind or action. `@public`, `@session`, `@device`, `@service`.
- `audit` = `n`, or `y` plus the action key. `core` = true when needed for M1 or for isolation, revocation, TLS, secrets or truthful status (D-004).
- Every row also has T-SEC-05 (tenant matrix), T-SEC-06 (camera-scope matrix) and T-SEC-17 (audit map). The `tests` column lists only the extra family ids.

### A3. Ownership codes (`own`)
| Code | Tenant from | Scope check |
|---|---|---|
| pub | none | reads only public or one-time-token rows |
| self | session user or membership | own rows only |
| T | session membership, `set_config(app.tenant_id)` + RLS | tenant-level; NULL-site rows need scope all |
| S | as T | `AccessScope.site(site_id)` of path row; cameras mode = permission absent (403) |
| C | as T | `AccessScope.camera(channel_id)` of path row or join; lists and totals filtered |
| C+ | as C | body references checked too: not visible = 422 invalid_reference |
| R | as T | requester membership; scope re-resolved at run and at download |
| D | device token sub gives device, tenant, site | row must belong to that device; foreign ids ignored or 404 |
| N | service account = path node | rows assigned to that node; tenant from the assignment row |
| W | lease token (tid, channel, fence) | tenant, site and channel only from the token |
| O | ops account | no tenant data |
| P | app_platform column allowlist; path tenant_id is target data | expected_catalog test |
| G | support grant row (admin, time, camera list) | definer function; both audit chains |

**No tenant_id in any request model** of `/api`, `/edge`, `/internal` (test). `/admin/v1` may name a target tenant in path, query or invoice body. In responses `tenant_id` appears only in session, pairing poll and sealing key.

### A4. Check order
1. 401 no or bad session. 2. 403 csrf_failed. 3. 403 tenant_suspended (blocked, closing, closed; CA exceptions: closure, export, billing, tickets). 4. 403 permission_denied (effective_permissions already reduced by scope mode). 5. 403 mfa_required / reauth_required. 6. **404 not_found**: missing, other tenant or out of scope, byte-identical body. 7. 422. 8. 409 state. 9. 403 tenant_read_only (limited, paused, read_only writes) or 409 entitlement_exceeded. 10. 428 / 412.

Entitlements are never checked on reconnect, heartbeat, renew, event ingest or clip upload (D-058).

### A5. Errors: RFC 9457 `application/problem+json`
`{type,title,status,code,detail,request_id,errors:[{pointer,code}],params{}}`. Codes live in `contracts/errors.py`; T-FE-44 makes the UI map exhaustive. Row `errors` omit the common set: 401 unauthenticated, 403 permission_denied, 404 not_found (when the path has an id), 422 validation_error, 429 rate_limited, 5xx.

| Status | Codes |
|---|---|
| 400 | invalid_json, invalid_cursor, invalid_code (pairing, uniform), bad_nonce, bad_proof, bad_signature |
| 401 | unauthenticated, invalid_credentials, invalid_mfa_code, bad_assertion, clock_skew, device_revoked (last three carry server_time), service_auth_failed, upload_token_invalid |
| 403 | csrf_failed, permission_denied, tenant_suspended, tenant_read_only, reauth_required, mfa_required, totp_required, totp_enroll_required, ip_not_allowed, group_out_of_scope, grant_inactive, export_scope_changed, wrong_node |
| 404 | not_found (also unpublished, disabled provider, reference not shared) |
| 409 resource | entitlement_exceeded, idempotency_conflict, invalid_transition, wrong_state, name_taken, duplicate, overlap, immutable, not_ready, already_used, already_member, last_admin, own_role, scope_incompatible, role_in_use, group_in_use, schedule_in_use, site_in_use, rule_limit, subscription_limit |
| 409 edge, recorder, camera | edge_offline, edge_revoked, already_revoked, update_not_available, not_supported_by_edge, same_edge, wrong_owner, recorder_owned_by_other_edge, no_pending_address, stale_credential_version, auth_circuit_open, rotation_in_progress, edge_policy_denied, forwarding_disabled, camera_removed, stream_not_live, media_capacity |
| 409 AI, media | module_not_available, module_not_active, geometry_invalid, reference_frame_stale, stale_fence, lease_lost, worker_draining, module_mismatch, model_blocked, version_too_old, stale_report, slot_used, evidence_missing, evaluator_missing, lineage_incomplete, hash_unverified, licence_blocked, gate_not_met, rollout_active |
| 409 evidence, events, notify | consent_required, text_outdated, no_recording, count_changed, estimate_changed, export_running, export_limit, export_too_soon, event_closed, not_retryable, channel_unavailable, no_verified_destination |
| 409 billing, lifecycle | change_pending, invoice_overdue, selection_required, already_applied, provider_unavailable, not_payable, notice_not_met, duplicate_reference, currency_mismatch, overpayment, not_halted, purging, not_closing, ticket_closed, same_admin, cooling, not_dead, evidence_required, seq_not_monotonic, unsigned_stable, mfa_already_enrolled, mfa_required_by_policy, caller_without_mfa |
| 410 | token_expired, expired, quote_expired, session_ended |
| 412 / 428 | stale_version / precondition_required |
| 413, 415, 423, 426 | payload_too_large, unsupported_media_type, locked, upgrade_required |
| 422 | validation_error, invalid_reference, terms_outdated, country_blocked, not_delegable, scope_too_large, scope_widened, step_not_skippable, confirm_mismatch, confirm_required, plaintext_rejected, match_failed, invalid_host, not_private, range_too_large, too_many_items, schedule_invalid, reason_required, mandatory_critical, endpoint_host_not_allowed, attestation_required, geometry_self_intersects, geometry_area_small, geometry_gap_small, geometry_line_short, geometry_out_of_range, duplicate_name, rule_type_mismatch, fps_below_module_minimum, zone_in_use, config_version_unknown, model_mismatch, rule_unknown, hash_mismatch, size_mismatch, unsupported_codec, unknown_key, unknown_feature, missing_required_feature, totals_mismatch, secret_in_config, missing_mandatory_step, bad_manifest_signature, capacity_ref_required |
| 429 | rate_limited (Retry-After), too_many_streams |
| 503 | unavailable, signup_unavailable |

### A6. Common mechanics
- **JSON** UTF-8, `extra=forbid`, unknown query parameter = 422, body <= 1 MiB unless stated. Times RFC 3339 `Z`; ranges half-open. Ids UUIDv7; `camera_id` = DB `channel_id`.
- **Paging** `?limit=50 (<=200)&cursor=`, answer `{items,next_cursor}`. Cursor is HMAC-signed and bound to filter hash and membership. Totals capped at 10,001 (`total_capped`).
- **Idempotency** stored 24 h in the same transaction, keyed (tenant, membership, key, route). Other body hash = 409 idempotency_conflict.
- **Concurrency** ETag = row_version (AI layout: config_version). Missing If-Match 428, stale 412.
- **Async** 202 + id; progress by SSE hint or GET poll.
- **Signed URL** 5 min; recording segment 60 s; upload slots single use, bound to key, size, sha256.
- **Headers** `Cache-Control: no-store`, nosniff, `X-Request-Id`, `X-AIV-Build`. Evidence adds `CSP: sandbox`.

### A7. CSRF (both browser apps)
Unsafe methods need `Sec-Fetch-Site: same-origin` or exact Origin, plus `X-AIV-Request: 1`, plus `application/json`. No CORS on the API. Login and register included. Full exemption: only `POST /api/v1/webhooks/billing/{provider}` (P10, D-049). Header-only exemption: `POST /api/v1/client-reports` with `application/reports+json` (origin check stays; no cookie read, no row written). Exempt by prefix: `/edge/v1`, `/internal/v1`, `/hooks/v1` (no cookies). T-SEC-04 asserts this exact list.

### A8. Rate-limit classes (T-SEC-16; sensitive classes marked * use ops.rate_limits, the rest are in-process token buckets)
| Class | Limit | Class | Limit |
|---|---|---|---|
| GEN | 600/min member, burst 100 | PUB | 60/min IP |
| W60, W30, W10 | 60, 30, 10 per min member | LOGIN* | 10/5 min email-HMAC, 30/5 min IP; 15 min lock at 10 |
| REG* | 5/h IP, 3/h email | TOK* | 20/h IP |
| RECOV* | 3/d IP, 2/d email | MFA* | 5/5 min, then 15 min lock |
| REAUTH* | 10/10 min | SENS* | 20/h member |
| DAY* | 5/d tenant | SSE | 10 connects/min session; 5 streams per user |
| VIEW | 120/min member, burst 32 | VREN / VSTAT | 120/min member / 4/min viewer session |
| EVID* / EVB | 120/min member, >500/d alerts CA / 60/min | EXP* | 5/h member, 2 running per tenant; tenant_data 1 running, 1 full per 7 d |
| CMD | 30/min device; discovery 6/h; diagnostics 6/10 min; bandwidth 1/10 min | CRED* | 5/h recorder |
| TKT | create 10/h, reply 30/h member | QUOTE / BILL* | 30/h / 10/h member |
| NTEST* | 3/10 min | PUSH | 10/h member |
| OTP* | 3/h, 10/d | PLAY | 240 segments/min, 30 playlists/min per session |
| EPAIR* | start 10/h IP, 200/h global alarm, burn at 5; prove 20/h IP; poll 1 per 2 s | ETOK* | 12/min device |
| EDEV / ERARE* | 30/min / 6/h device | EWS | 20 msg/s, 256 KiB frame (4429) |
| NODE / NUP | 60/min / 600/min node | WKR / AIEV | 30/min worker / 120/min camera |
| OPS | 60/h | HOOK | 600/min provider + proxy limit, 256 KiB |
| ADM / ADMW* / ADMS* | 300/min / 60/h / 20/h admin | ADMA* | 5/5 min email, IP allowlist |

### A9. OpenAPI and drift
- Each app exports deterministically to `contracts/openapi/{api,platform,internal}.json` (edge rows are tagged inside api). Operation id = `area.verb_noun`.
- Mandatory extensions: `x-permission, x-own, x-rate, x-audit, x-idempotent, x-if-match, x-reauth, x-phase, x-core, x-tests`.
- `contracts/api_catalogue.yaml` is the machine copy of the endpoint list. `test_api_catalogue_drift` fails when an operation, permission, error code, rate class or audit key differs, when an operation exists before its phase, or when two operations share a capability id. T-SCL-53, T-FE-01 and T-SEC-05 read the same file. `packages/api-client` is generated from the JSON; CI diff must be empty.
- WebSocket and SSE models export as JSON Schema with `test_schema_snapshot`; golden transcripts replay (T-EDGE-34).
- Contract freezes per phase (D-009). Breaking change = new version prefix; edge bootstrap rows are frozen forever.

### A10. Paths removed as duplicates (must not exist)
`GET /me`, `/me/preferences`, `/me/live-layouts` · `GET /streams`, `/cameras/{id}/{health|forwarding}` · `/edges/{id}/{discovery|transfer|update}`, `POST /edges/{id}/{diagnostics|logs}` · `/recorders/{id}/retry_auth` · `POST /cameras/{id}/ai-configurations`, `/ai/configurations` list and PATCH, DELETE, PUT zones · `/evidence/*/{hold|release}` · `/audit-logs/export`, `/access-logs/export`, `/events/export`, `POST /reports`, `/data-exports` · `/legal/acceptances` · `/security/csp-report` · `/push-subscriptions*` · `/notification-channels/{id}` CRUD · `/support/tickets*` · `/usage` root · `/subscription/change-request` · `/edge/v1/{control|pair/*|uploads}` · `PUT /internal/v1/ai/events/{id}/snapshots/*` · `/admin/v1/{ai/workers, media/nodes, media-nodes/*/drain, jobs, storage-usage, ai-usage, releases, subscriptions, tenants/*/usage, tenants/*/activate, tenants/*/close, system/deliveries, ai/usage}`.

### A11. Additions from the adversarial review (authoritative)

- **Secret responses (D-226).** Operations whose response carries a one-time secret are marked `x-secret-response`; their idempotent replay never returns the secret again.
- **Operation profiles (D-227).** Every operation has an `x-profile` class (read, write or protect). Restricted service profiles allow read and protect actions; untagged rows default to GET = read and unsafe methods = write.
- **Token typing (D-225).** Device tokens, media tickets and leases carry distinct `typ` and `aud` values; a token of one kind is rejected everywhere else.
- **Edge WebSocket backoff (D-230).** Reconnect backoff depends on the close cause; transport failures are capped at 8 s. Edges running an old protocol version are placed in `update_only` mode, where only update-related messages are accepted.
- **Ingest admission (D-231).** HAProxy limits per IP: 300 new connections per 10 s and 1,000 concurrent.

## B. Wire messages outside plain HTTP (planned, not implemented)

### B1. Edge WebSocket `GET /edge/v1/ws` (subprotocol `edge.v1.json`)
Envelope `{v:1,type,id(uuid7),ts,seq,epoch,corr?,payload}`. Frame <= 256 KiB, 20 msg/s. Hello within 10 s. Every frame carries the current epoch; old epochs are ignored. Receivers ignore unknown fields; unknown type gets non-fatal `error{unsupported_type}`. Socket max age 6 h. Ping 20 s.

| Dir | Type | Payload |
|---|---|---|
| E>C | hello | agent_version, proto_min, proto_max, boot_id, os, hostname, capabilities[], policy_mode, last_command_seq, reported_version, applied_desired_version, clock_offset_ms |
| C>E | welcome | proto, epoch, session_id, server_time, heartbeat_s=15, desired_version, features{} |
| E>C | heartbeat | uptime_s, cpu_pct, rss_mb, disk_free_mb, ws_rtt_ms, mediamtx{running,pid,restarts,version}, net{conn_mode,tls_mode,ifaces[],public_ip?}, streams[StreamStat], recorders[{recorder_id,state,auth_circuit}] |
| C>E | heartbeat_ack | server_time |
| C>E | desired | DeviceDesiredV1, or {version,fetch:true} when > 200 KiB (then GET /edge/v1/desired) |
| E>C | reported | {version,applied_desired_version,channels[],recorders[],errors[]}; on change (500 ms debounce), full every 60 s |
| C>E | command | {command_id,seq,type,args,issued_by,expires_at} |
| E>C | command_ack, command_progress, command_result | {command_id,state,code?,message?,progress?,result?} |
| E>C | ticket_request | items[{stream_id,purpose:forward or ffmpeg}] |
| C>E | ticket_grant | items[{stream_id,ticket,exp,epoch}], denied[{stream_id,code}] |
| E>C | edge_event | kind (recorder_unreachable, recorder_restored, auth_circuit_open, auth_circuit_closed, media_restarted, stream_state_changed, config_error, policy_changed, inspection_accepted), data, occurred_at |
| C>E | reconnect | after_s 0-60, reason (also re-auth) |
| C>E | revoked | notice = RevocationNotice JWS {device_id,jkt,reason,iat}; then close 4403. Wipe only if the JWS verifies |
| both | error | code, message, retryable |

- **StreamStat** {stream_id,state(EdgeChannelState),inbound_bytes,outbound_bytes,in_kbps,out_kbps,rtp_lost,rtp_jitter,reconnects_1h,last_error_code,last_media_age_s,pump,egress{mode,backlog_ms,rtt_ms,retrans}}. Ages only, no edge wall clock.
- **DeviceDesiredV1** {schema,version,device_id,site{id,timezone},settings{heartbeat_s,max_streams,uplink_cap_kbps,log_level},recorders[{recorder_id,enabled,adapter,host,http_port,https,rtsp_port,template?,address_mode,credential_version}],streams[{stream_id,camera_id,recorder_id,channel_key,profile,desired,stop_reason?,restart_nonce,epoch,ingest{node_id,host,port,path,cert_fingerprint?},pump,audio_policy,max_kbps}]}. No secrets, tickets or sealed blobs.
- **Close codes** 4400 protocol, 4401 auth, 4403 revoked, 4408 hello timeout, 4409 superseded, 4413 too big, 4426 upgrade (update-only mode), 4429 slow ({ra}), 1012 drain. A bare 401 or 4403 only stops streams.
- `log_batch` and `log_hint` do not exist.

**Commands** (unique (device,seq); resend unacked after 10 s; edge caches results 7 d; sensitive args scrubbed on ack or expiry)

| Type | Issued by | Args > result | TTL s | Phase |
|---|---|---|---|---|
| discovery.start | POST edges/{id}/commands | {iface_ids?,timeout_s} > devices[] | 60 | P3 |
| recorder.probe, recorder.enumerate | recorders/{id}/{test, enumerate}; POST /recorders | ids > DeviceInfo, channels[] | 60, 90 | P3 |
| recorder.retry_auth | recorders/{id}/retry-auth | {recorder_id} > {next_allowed_at} | 60 | P3 |
| recorder.set_credentials | PUT recorders/{id}/credentials | sealed envelope > {stored,verified} | 300 | P5 |
| recorder.forget, recorder.relocate | DELETE recorder; recorders/{id}/relocate | ids > {} , {action} | 300, 120 | P5 |
| stream.test, stream.reconnect | cameras/{id}/{stream-test, reconnect} | {recorder_id,channel_key,profile} > StreamTestResult, {} | 60, 30 | P4 |
| edge.restart | POST edges/{id}/commands | {} > success only with new boot_id | 120 | P3 |
| edge.diagnostics | same; compat-report uses kind=compat | {kind,recorder_id?} > DiagnosticsReportV1 | 120 | P3 |
| edge.collect_logs | same | {since,level} > {bundle_id} | 120 | P3 |
| identity.rotate_key, edge.update, edge.bandwidth_test | same | {} , {release_id} , {seconds} | 300, 900, 120 | P8 |

### B2. SSE `GET /api/v1/realtime/stream`
Frame `id:<cursor>`, `event:<topic>`, `data:{ids[],site_id,camera_ids[]?,v:1}`. Hints only; the client refetches. Each frame is filtered by required_permission and by channel_id (NULL channel uses the site rule, NULL site needs scope all). Keep-alive 15 s re-resolves the session; max age 30 min. The admin app has no SSE (polls 15 s).

| Topic | Permission | Phase |
|---|---|---|
| camera.status, command.updated | camera.read (edge-level commands: edge.read) | P3-P4 |
| edge.status, pairing.updated | edge.read, edge.pair | P3 |
| recorder.status | recorder.read | P3 |
| onboarding.updated | site.read | P3 |
| ai.runtime | ai.read | P6 |
| event.created, event.updated | event.read | P6, P7 |
| evidence.updated | evidence.read | P6 |
| notification.created | self | P7 |
| export.updated | requester | P7 |
| support_ticket.updated, support_grant.updated | requester or read_all, support_grant.manage | P7, P8 |
| entitlement.changed, tenant.state_changed, access.changed | any member (self for access) | P2 |
| recording.status | recording.read | P10 |
| resync, session_ended (control) | - | P2 |

### B3. Webhooks
Inbound only: `POST /api/v1/webhooks/billing/{provider}` (P10), `GET,POST /hooks/v1/notify/{provider_key}` (P10). Outbound generic webhook is DEFERRED(P10) and has no route. `POST /api/v1/push/receipts` is not a webhook (own service worker).

### B4. Media and loopback surfaces (T-SEC-26, T-SEC-27 enumerate)
| Surface | Auth |
|---|---|
| RTSPS publish and its HTTP and WebSocket tunnels; private RTSP 8554 | media ticket through hook |
| WHEP `POST,PATCH,DELETE /whep/...`; HLS `/t/*.{m3u8,mp4,mp,ts}`; else 404 | `Authorization: Bearer {vs}:{ticket}`, exact CORS app and admin |
| Agent `POST /mtx/auth` (loopback, no I/O, p99 <= 250 ms) | reply `{expireAt}` for view, ai, support; `{}` for publish; 401 or 403 |
| MediaMTX API, metrics, playback `/list` `/get` | loopback, agent local secret |
| Agent `/healthz`, `/metrics` | loopback |

### B5. Edge-local Setup API (127.0.0.1 only; Host and Origin gate, 30 min bearer, JSON, secrets write-only; LOC = 60/min)
| Path | Phase |
|---|---|
| POST /api/session (pipe code, 5/min); GET /api/status; GET,POST /api/service(/restart) | P3 |
| POST /api/pair/{start, cancel}; GET /api/pair/state (shows match code) | P3 |
| GET /api/interfaces; POST /api/discover | P3 |
| GET,POST /api/recorders; PATCH,DELETE /api/recorders/{id}; PUT /api/recorders/{id}/credentials; POST /api/recorders/{id}/{test, enumerate, register} | P3 |
| GET /api/recorders/{id}/channels; PUT /api/channels/policy (P5); POST /api/stream-test; GET /api/streams | P3 |
| POST /api/diagnostics; GET /api/logs; POST /api/bandwidth (P8) | P3 |
| GET,PUT /api/network; POST /api/network/test; GET /api/update; POST /api/unpair | P8 (unpair P3) |

Tests T-EDGE-28, T-EDGE-29, T-EDGE-40, T-EDGE-60.

## C. Page to endpoint coverage (paths without prefix; + = endpoint or page added in this merge)

### C1. Customer app
| Route | Phase | Endpoints |
|---|---|---|
| /login (+ MFA step P8) | 2c | public/config, auth/login, auth/mfa/verify, auth/session |
| /register, /verify-email | 2c | public/config, regions, legal/documents, auth/register, /resend, /complete |
| /forgot-password, /reset-password, /accept-invite | 2 | auth/password/{forgot,reset}, auth/invitations/{lookup,accept} |
| + /account-recovery(/cancel), + /email-change/{confirm,revert}, + /verify-billing-email | 8, 8, 7 | auth/account-recovery(/cancel), me/email-change/*, billing-account/verify+ |
| /select-tenant, /blocked | 2 | auth/session, auth/switch-tenant, company/closure, exports, support-tickets |
| /overview | 5 | overview, events (P7), usage/summary |
| /onboarding | 3c | onboarding/state, PATCH onboarding, step APIs below |
| /live, /live/[id] | 4c | cameras, cameras/{id}, viewer-sessions (create, renew, delete, stats), snapshots (P6), cameras/{id}/ai/revisions/{v} |
| /cameras | 5c | cameras, cameras/facets, cameras/bulk, PATCH cameras/{id}, camera-groups |
| /cameras/[id] tabs overview, stream, schedule, events, diagnostics, recording (Planned until P10) | 5c | cameras/{id}, status-history, stream-quality, schedules, forwarding-override, stream-test, reconnect, camera commands+, events |
| /cameras/[id]/ai | 6c | cameras/{id}/ai, ai-layout, ai/modules/{key}, snapshots, evidence/{kind}/{id}(/access), geometry-confirm, revisions, restore, ai-effective, ai-rules, configurations/{activate,pause}, consents |
| /camera-groups | 5 | camera-groups, members |
| /sites(/[id]) tabs + privacy P8 | 2c | sites, privacy-profile |
| /edge(/[id]) tabs status, recorders, commands, diagnostics, logs, version | 3c | edges, commands, diagnostics, logs, logs access, revoke, recorders |
| /edge/pair | 3c | edge-installer, edge-pairing-codes, edge-pairings, confirm, reject, cancel |
| /recorders(/new, /[id]) | 3c, 5 | recorders, test, enumerate, retry-auth, relocate, address/confirm, reassign, credentials, sealing-key, channels, channels/register, compat-report, discovery via edges/{id}/commands |
| /compatibility | 5 | compatibility |
| /ai | 6c | ai/modules, activate, deactivate, ai/status, ai/module-defaults, ai/quality (P7), consents |
| /events(/[id]) | 7c | events, summary, {id}, actions, false-positive, bulk-acknowledge, history, escalations, evidence access, revisions/{v}, exports |
| /evidence | 7 | evidence, access-batch, access, verify (P8), DELETE, exports |
| + /exports | 7 | exports (list, detail, access, delete) |
| /recordings | 10 | recording/status, timeline, days, search, playback-sessions, clips, exports, DELETE recordings |
| /reports(/[key]) | 7 | reports/{key}, exports |
| /notifications, /n/[id] | 7c, 7 | notifications, notifications/{id}+, read |
| /settings/profile | 2 | PATCH me, auth/sessions, password/change, me/memberships+, mfa/* (P8), me/email-change (P8) |
| /settings/notifications | 7 | me/notification-preferences, notification-channels(/test), push/*, notification-deliveries(/retry), contact-points (P10) |
| /settings/alert-rules | 7 | notification-rules(/preview), notification-settings |
| + /settings/schedules | 5 | schedules |
| /settings/company tabs profile, consents (P6), security (P8) | 2 | company, companies, consents(/withdraw), legal/documents, security/policy |
| /settings/retention | 7 | retention-policies |
| /settings/recording | 10 | recording/status, recording/estimate, cameras/{id}/recording |
| /settings/support-access | 8 | support-grants (all) |
| /settings/data | 8 | exports, company/closure, compliance/summary |
| /users, /roles | 2 (custom 8) | users, scope, effective-access, invitations, roles |
| /billing tabs plan, usage, invoices, payments | 2, 5, 7 | subscription, plans, entitlements, changes(/preview), billing-account, invoices, payments, checkout (P10), usage/summary, metrics, alert-settings |
| /audit tabs audit, access log (P8) | 2 | audit-logs, verify, access-logs, exports |
| /support(/new, /[id]) | 7 | support-tickets, messages, status |
| every page | - | auth/session, realtime/stream, reauth, logout, client-reports (P8) |

### C2. Admin app
| Route | Phase | Endpoints |
|---|---|---|
| /login, /totp(/enroll), /me/security | 2c | auth/* incl. password/change+, totp/recovery-codes |
| /overview | 5 | overview, system/health (P8) |
| /tenants(/[id]) | 2c | tenants, suspend, reactivate, closure, purge-hold, residency, subscription, service-stop, overrides, usage?tenant_id, edge-health?tenant_id, support-tickets?tenant_id, audit-logs?tenant_id |
| /plans(/[key]) | 2 | plans, versions, publish, retire |
| /subscriptions (+ dunning tab), /invoices | 5, 7 | subscription-changes, dunning/*, invoices, payments |
| /usage (tabs storage, AI, + costs) | 5, 8 | usage, cost-rates, costs |
| /edge-health, + /edge-releases | 3, 8 | edge-health, edge-releases, uploads+ |
| /media (+ capacity tab) | 4, 8 | media-nodes, capacity |
| /ai | 6 | ai-modules, ai-module-versions, ai-model-versions+, ai-evaluations, ai-rollouts, ai-workers |
| /compatibility | 5 | compatibility, test-runs, uploads+ |
| /system (tabs health, errors, jobs, backups, keys, correlation) | 8 | system/*, backups, keys, diagnostics/correlation |
| + /notification-providers | 7 | notification-providers, probe |
| /config (tabs settings, retention caps, jurisdictions, legal texts) | 2, 7, 8 | settings, retention-caps, compliance/jurisdictions, legal-documents+ |
| /support(/[id]), /grants/[id]/view | 7, 8 | support-tickets, refs/open, support-grants, streams, renew, evidence, open |
| + /recoveries | 8 | recoveries |
| /data-requests | 8 | data-requests+ |
| /audit, /admins, /service-accounts | 2, 2, 4 | audit-logs, verify, admins, service-accounts |

Result: no route in C1 or C2 is left without an endpoint. T-FE-01 checks the same mapping by operation id.

## D. Operation catalogue (341 operations, 106 core)

### admin-ai (12)

Design: [AI_MODULE_REGISTRY.md](AI_MODULE_REGISTRY.md).

| Operation | Permission | Own | Request | Response | Errors | Rate | Audit | Phase | Core | Tests | Summary |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `GET,POST /admin/v1/ai-evaluations` | admin.ai_module.manage | P | [I] AiEvaluationV1 | {items} \| 201 {id} | duplicate | ADMW | y ai.evaluation_added | P6 | ● | T-AI-36, T-AI-37 | List; register benchmark or accuracy result |
| `GET /admin/v1/ai-model-versions` | admin.ai_module.manage | P | ?model_key&status | {items[{id,model_key,version,sha256,hash_origin,licence,status}]} |  | ADM | n | P6 | ● | T-AI-05 | List with lineage and hash origin (added) |
| `POST /admin/v1/ai-model-versions/{model_version_id}/{approve\|block}` | admin.ai_module.manage | P | [R] {review_note} | ModelVersionOut | lineage_incomplete, hash_unverified, licence_blocked, reauth_required | ADMW | y ai.model_approved / blocked | P6 | ● | T-AI-05 | Approve or block weights |
| `POST /admin/v1/ai-module-versions/{module_version_id}/release` | admin.ai_module.manage | P | [R] {accuracy_evaluation_id,latency_evaluation_id} | {status:released} | evidence_missing, evaluator_missing, reauth_required | ADMW | y ai.version_released | P6 | ● | T-AI-03 | Release with evaluation ids; `aiv ai release` (WP 6.5b) calls the same service |
| `GET /admin/v1/ai-modules` | admin.ai_module.manage | P | - | {items[]} |  | ADM | n | P6 | ● | T-AI-03 | Modules, versions, evidence |
| `PATCH /admin/v1/ai-modules/{module_key}` | admin.ai_module.manage | P | [M,R] {availability:planned\|unavailable\|available,unavailable_reason?,current_version_id?} | ModuleOut{affected_configs} | evidence_missing, stale_version, reauth_required | ADMW | y ai.module_availability | P6 | ● | T-AI-03 | Set availability, reason, current version |
| `GET /admin/v1/ai-rollouts` | admin.ai_module.manage | P | - | {items[RolloutOut]} |  | ADM | n | P6 |  |  | List rollouts (P6: one seeded full row per capability) |
| `POST /admin/v1/ai-rollouts` | admin.ai_module.manage | P | [I,R] {capability,to_model_version_id,selector,gates} | 201 RolloutOut | rollout_active, reauth_required | ADMS | y ai.rollout_created | P10 |  | T-AI-40 | DEFERRED(P10): create shadow or canary rollout |
| `POST /admin/v1/ai-rollouts/{rollout_id}/advance` | admin.ai_module.manage (full: owner) | P | [R] {percent?} | RolloutOut | gate_not_met, invalid_transition, reauth_required | ADMS | y ai.rollout_advanced | P10 |  | T-AI-40 | DEFERRED(P10): advance shadow or canary (full: owner) |
| `POST /admin/v1/ai-rollouts/{rollout_id}/rollback` | admin.ai_module.manage | P | [R] {reason} | RolloutOut | invalid_transition, reauth_required | ADMS | y ai.rollout_rolled_back | P6 |  |  | Roll back to the previous model version; workers pick it up on next renew |
| `GET /admin/v1/ai-workers` | admin.ai_worker.read | P | - | {items[{id,host,device,state,capacity_units,used_units,models_ready,last_seen_at}]} |  | ADM | n | P6 |  | T-AI-31 | Worker health and capacity |
| `PATCH /admin/v1/ai-workers/{worker_id}` | admin.ai_module.manage | P | [R] {state:active\|draining,reason} | WorkerOut | invalid_transition, reauth_required | ADMS | y ai.worker_drain | P6 |  | T-AI-31 | Drain or activate |

### admin-auth (10)

Design: [SUPER_ADMIN_DESIGN.md](SUPER_ADMIN_DESIGN.md).

| Operation | Permission | Own | Request | Response | Errors | Rate | Audit | Phase | Core | Tests | Summary |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `POST /admin/v1/auth/activate` | @public | P | {token,password} | {stage:enroll,next:totp_enroll} (admin session set) | token_expired, already_used, invalid_credentials, ip_not_allowed | ADMA | y platform.admin_activated | P2 | ● | T-SEC-54, T-FE-27 | Consume single-use 24 h activate or totp_reset token; activate sets the password; session stage=enroll |
| `POST /admin/v1/auth/login` | @public | P | {email,password} | {stage:mfa,next:totp} | invalid_credentials, locked, ip_not_allowed | ADMA | y platform.login | P2 | ● | T-FE-27, T-SEC-54 | Password stage |
| `POST /admin/v1/auth/password/change` | stage=full | P | [R] {current,new} | 204 | invalid_credentials, reauth_required | ADMA | y platform.password_changed | P2 |  | T-FE-37 | Change own password (added) |
| `GET /admin/v1/auth/session` | admin session | P | - | {admin,permissions[],stage,reauth_valid_until,idle_expires_at,absolute_expires_at,server_time,build} | totp_required, totp_enroll_required | ADM | n | P2 | ● | T-FE-37 | Admin app bootstrap |
| `GET /admin/v1/auth/sessions` | stage=full | P | - | {items[]} |  | ADM | n | P2 |  | T-FE-37 | Own admin sessions |
| `DELETE /admin/v1/auth/sessions/{session_id}` | stage=full | P | - | 204 |  | ADM | y platform.session_revoked | P2 |  | T-FE-37 | Revoke own admin session |
| `POST /admin/v1/auth/totp` | stage=mfa | P | {code?\|recovery_code?} | session view | invalid_mfa_code, locked | MFA | y platform.totp_verified | P2 | ● | T-FE-27 | Second factor; stage=full |
| `POST /admin/v1/auth/totp/recovery-codes` | stage=full | P | [R] {} | {recovery_codes[10]}; x-secret-response | reauth_required | MFA | y platform.codes_rotated | P2 | ● | T-FE-27, T-SEC-57 | Regenerate own recovery codes |
| `POST /admin/v1/auth/totp/{enroll\|confirm}` | stage=enroll | P | {} \| {code} | {otpauth_uri} \| {recovery_codes[10]}; x-secret-response | mfa_already_enrolled, invalid_mfa_code | MFA | y platform.totp_enrolled | P2 | ● | T-FE-27, T-SEC-54, T-SEC-57 | TOTP enrolment only from an activate or totp_reset token session; confirm sets stage=full |
| `POST /admin/v1/auth/{reauth\|logout}` | stage=full | P | {totp} \| - | {reauth_until} \| 204 | invalid_mfa_code | MFA | y platform.reauth / logout | P2 | ● | T-SEC-01 | Step-up (TOTP) or logout |

### admin-billing (17)

Design: [SUBSCRIPTION_AND_USAGE_DESIGN.md](SUBSCRIPTION_AND_USAGE_DESIGN.md).

| Operation | Permission | Own | Request | Response | Errors | Rate | Audit | Phase | Core | Tests | Summary |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `POST /admin/v1/dunning/breaker/release` | admin.subscription.manage | P | [R] {run_id,reason} | {state} | not_halted, reauth_required | ADMS | y billing.breaker_released | P7 |  | T-SAAS-17 | Release halted run |
| `GET /admin/v1/dunning/worklist` | admin.subscription.manage | P | ?list&cursor | {items[],breaker{state,run_id,affected}} |  | ADM | n | P7 |  | T-SAAS-17 | Overdue, over-limit, stop-scheduled; breaker state |
| `GET,POST /admin/v1/invoices` | admin.invoice.manage | P | [I] {tenant_id,lines[],tax_lines[]} | {items} \| 201 InvoiceOut | totals_mismatch | ADMW | y billing.invoice_drafted (both) | P7 |  | T-SAAS-21 | List; create draft |
| `GET /admin/v1/invoices/{invoice_id}` | admin.invoice.manage | P | - | InvoiceOut{payments[]} |  | ADM | n | P7 |  | T-SAAS-22 | Invoice detail |
| `POST /admin/v1/invoices/{invoice_id}/payments` | admin.payment.record | P | [I,R] {method,external_ref,amount_minor,currency,received_at,note} | 201 PaymentOut | duplicate_reference, currency_mismatch, overpayment, reauth_required | ADMW | y billing.payment_recorded (both) | P7 |  | T-SAAS-20, T-SAAS-22 | Record received payment; moves no money |
| `POST /admin/v1/invoices/{invoice_id}/{issue\|void\|credit-note}` | admin.invoice.manage | P | [R] {reason?,lines?} | InvoiceOut | invalid_transition, totals_mismatch, reauth_required | ADMW | y billing.invoice_issued / voided / credited (both) | P7 |  | T-SAAS-21 | Issue (gapless number), void, credit |
| `GET,POST /admin/v1/plans` | admin.plan.manage | P | {key,name,illustrative?} | {items} \| 201 PlanOut | duplicate | ADMW | y plan.created | P2 |  | T-SAAS-13 | List; create plan |
| `PATCH /admin/v1/plans/{plan_key}` | admin.plan.manage | P | [M] {name?,visible?} | PlanOut | stale_version | ADMW | y plan.updated | P2 |  | T-SAAS-13 | Rename or hide |
| `GET,POST /admin/v1/plans/{plan_key}/versions` | admin.plan.manage | P | {entitlements[],prices[]?,trial_days} | {items} \| 201 PlanVersionOut | unknown_feature | ADMW | y plan.version_created | P2 |  | T-SAAS-13 | List; create draft version (prices P5) |
| `PATCH /admin/v1/plans/{plan_key}/versions/{version_id}` | admin.plan.manage | P | [M] {entitlements?,prices?,trial_days?} | PlanVersionOut | immutable, stale_version | ADMW | y plan.version_updated | P2 |  | T-SAAS-13 | Edit draft |
| `POST /admin/v1/plans/{plan_key}/versions/{version_id}/{publish\|retire}` | admin.plan.manage (publish: owner) | P | [R] {} | PlanVersionOut | missing_required_feature, invalid_transition, reauth_required | ADMS | y plan.published / retired | P2 |  | T-SAAS-13 | Publish (owner) or retire |
| `GET /admin/v1/subscription-changes` | admin.subscription.manage | P | ?status&cursor | {items[ChangeOut]} |  | ADM | n | P5 |  | T-SAAS-15 | Approval queue |
| `POST /admin/v1/subscription-changes/{change_id}/decide` | admin.subscription.manage | P | [R] {decision,reason} | ChangeOut | invalid_transition, reauth_required | ADMW | y subscription.change_decided (both) | P5 |  | T-SAAS-15 | Approve or reject |
| `GET,POST /admin/v1/tenants/{tenant_id}/entitlement-overrides` | admin.subscription.manage | P | {feature_key,value,reason,expires_at?} | {items} \| 201 OverrideOut | unknown_feature | ADMW | y entitlement.override_set (both) | P2 |  | T-SAAS-12 | List; add override |
| `DELETE /admin/v1/tenants/{tenant_id}/entitlement-overrides/{feature_key}` | admin.subscription.manage | P | - | 204 |  | ADMW | y entitlement.override_removed (both) | P2 |  | T-SAAS-12 | Remove override |
| `GET,PATCH /admin/v1/tenants/{tenant_id}/subscription` | admin.tenant.read \| admin.subscription.manage | P | [M,R] {action,params,reason} | SubscriptionOut | invalid_transition, stale_version, reauth_required | ADMW | y subscription.admin_* (both) | P2 |  | T-SAAS-06 | View; activate, extend trial, pause dunning, set terms |
| `POST,DELETE /admin/v1/tenants/{tenant_id}/subscription/service-stop` | admin.subscription.manage | P | [R] {service_stop_at,reason} | SubscriptionOut | notice_not_met, invalid_transition, reauth_required | ADMS | y subscription.stop_scheduled / cancelled (both) | P7 |  | T-SAAS-17 | Schedule >= 14 d or cancel |

### admin-compat (3)

Design: [RECORDER_COMPATIBILITY.md](RECORDER_COMPATIBILITY.md).

| Operation | Permission | Own | Request | Response | Errors | Rate | Audit | Phase | Core | Tests | Summary |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `GET,POST /admin/v1/compatibility` | admin.compat.manage | P | [I] registry fields | {items} \| 201 | duplicate | ADMW | y compat.created | P5 |  | T-EDGE-47 | List; create entry |
| `GET,PATCH /admin/v1/compatibility/{compat_id}` | admin.compat.manage | P | [M] fields, review_status | CompatOut | evidence_required, stale_version | ADMW | y compat.changed | P5 |  | T-EDGE-47, T-EDGE-48 | Detail; edit or publish |
| `GET,POST /admin/v1/compatibility/{compat_id}/test-runs` | admin.compat.manage | P | [I] {procedure,level,firmware,agent_version,steps[],upload_id?} | {items} \| 201 {run_id,outcome,suggested_status} | missing_mandatory_step | ADMW | y compat.test_run_added | P5 |  | T-EDGE-47, T-EDGE-48 | Append-only evidence runs |

### admin-fleet (6)

Design: [SUPER_ADMIN_DESIGN.md](SUPER_ADMIN_DESIGN.md).

| Operation | Permission | Own | Request | Response | Errors | Rate | Audit | Phase | Core | Tests | Summary |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `GET /admin/v1/capacity` | admin.capacity.read | P | ?region&window=24h\|7d | {regions[{nodes[{fill_pct,failover}],fill_pct,no_capacity_streams,ai{},db{}}],model_version} |  | ADM | n | P8 |  | T-SCL-57 | Fill vs 5 budgets, estimate or measured; failover fill above 70 % (max 90 %) flagged |
| `GET /admin/v1/edge-health` | admin.edge_health.read | P | ?status&version&tenant_id&cursor | {items[{tenant_ref,edge_id,status,agent_version,proto,os,last_seen,rtt}],counts} |  | ADM | n | P3 |  | T-EDGE-63, T-SAAS-29 | Fleet status; no host, IP or camera |
| `GET,POST /admin/v1/edge-releases` | admin.release.manage | P | [I,R] {kind:binary\|trust_bundle,os,arch,version,seq,channel,upload_id,manifest,signature,rollout} | {items} \| 201 {release_id,signed} | seq_not_monotonic, unsigned_stable, bad_manifest_signature, reauth_required | ADMW | y release.created | P8 |  | T-EDGE-31, T-EDGE-56, T-EDGE-64 | List; create draft |
| `POST /admin/v1/edge-releases/{release_id}/{publish\|pause\|withdraw}` | admin.release.manage | P | [R] {reason?,rollout?} | ReleaseOut | invalid_transition, reauth_required | ADMS | y release.published / paused / withdrawn | P8 |  | T-EDGE-31 | Release state |
| `GET /admin/v1/media-nodes` | admin.media.read | P | ?region | {items[{id,region,az,state,load,capacity,last_report_at,versions}]} |  | ADM | n | P4 |  | T-MEDIA-20 | Node health and load; no video |
| `PATCH /admin/v1/media-nodes/{node_id}` | admin.media.manage | P | [M,R] {state?:active\|draining,max_publishers?,max_readers?,max_ingress_kbps?,max_egress_kbps?,max_disk_gb?,capacity_source?,capacity_ref?,reason} | NodeOut | capacity_ref_required, invalid_transition, stale_version, reauth_required | ADMS | y media.node_updated (before, after) | P8 |  | T-MEDIA-20, T-SCL-57, T-SEC-36 | Drain, activate, budgets |

### admin-support (15)

Design: [SUPER_ADMIN_DESIGN.md](SUPER_ADMIN_DESIGN.md).

| Operation | Permission | Own | Request | Response | Errors | Rate | Audit | Phase | Core | Tests | Summary |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `GET /admin/v1/data-requests` | admin.tenant.close | P | ?kind&state&cursor | {items[{kind:closure\|purge,tenant_ref,state,requested_at,due_at,progress,certificate_hash?}]} |  | ADM | n | P8 |  | T-SAAS-37, T-SAAS-38 | Read view of closures and purges (tenant closure columns + tenant_purges; no definer) |
| `GET,POST /admin/v1/recoveries` | admin.recovery.handle | P | [R] {request_id,tenant_id,note} | {items} \| 201 RecoveryOut | invalid_transition, reauth_required | ADMS | y recovery.opened (both) | P8 |  | T-SAAS-40 | List cases; bind case to tenant |
| `POST /admin/v1/recoveries/{recovery_id}/{verify\|approve\|reject\|issue}` | admin.recovery.handle \| admin.recovery.approve | P | [R] {note} | RecoveryOut | same_admin, cooling, invalid_transition, reauth_required | ADMS | y recovery.* (both) | P8 |  | T-SAAS-40 | Two admins; issue invitation after 72 h |
| `GET,POST /admin/v1/support-grants` | admin.grant.request | G | [I] {ticket_id,scope_live,scope_evidence,camera_ids[1..16],evidence_from?,evidence_to?,minutes 15..240,reason} | {items} \| 201 GrantOut(requested) | ticket_closed, invalid_reference | ADMS | y support.grant_requested (both) | P8 |  | T-SAAS-32 | List own; request (tenant from ticket; camera_ids only from camera refs shared on the ticket) |
| `GET /admin/v1/support-grants/{grant_id}` | admin.grant.use | G | - | GrantOut |  | ADM | n | P8 |  | T-SAAS-32 | Grant detail with granted cameras |
| `GET /admin/v1/support-grants/{grant_id}/evidence` | admin.grant.use | G | ?cursor | {items[]} | grant_inactive | ADM | n | P8 |  | T-SAAS-32 | Evidence metadata in window |
| `POST /admin/v1/support-grants/{grant_id}/evidence/{evidence_kind}/{evidence_id}/open` | admin.grant.use | G | [R] {} | {url,expires_at(5 min),disposition:inline} | grant_inactive, reauth_required | ADMW | y support.evidence_opened (both) | P8 |  | T-SAAS-32 | Inline open only |
| `POST /admin/v1/support-grants/{grant_id}/streams` | admin.grant.use | G | [R] {camera_id} | 201 {viewer_session_id,ticket,whep_url,hls_url,expires_at,gop_ms} | grant_inactive, stream_not_live, too_many_streams, reauth_required | ADMS | y support.stream_opened (both) | P8 |  | T-SAAS-32, T-SEC-28 | Open live view; max 2; no active grant = 403 grant_inactive, zero bytes |
| `DELETE /admin/v1/support-grants/{grant_id}/streams/{viewer_session_id}` | admin.grant.use | G | - | 204 |  | ADM | y support.stream_closed (both) | P8 |  | T-SAAS-33 | Close view |
| `POST /admin/v1/support-grants/{grant_id}/streams/{viewer_session_id}/renew` | admin.grant.use | G | {} | {ticket,expires_at,gop_ms} | grant_inactive, session_ended | ADM | n | P8 |  | T-SAAS-33 | Renew ticket, capped at grant end |
| `POST /admin/v1/support-grants/{grant_id}/withdraw` | admin.grant.request | G | {reason?} | GrantOut(withdrawn) | invalid_transition | ADMS | y support.grant_withdrawn (both) | P8 |  | T-SAAS-32 | Admin withdraws own pending request |
| `GET /admin/v1/support-tickets` | admin.ticket.read | P | ?status&priority&assignee&tenant_id&cursor | {items[TicketOut]} |  | ADM | n | P7 |  | T-SAAS-30 | Queue |
| `GET,PATCH /admin/v1/support-tickets/{ticket_id}` | admin.ticket.read \| admin.ticket.reply | P | [M] {status?,assigned_admin_id?,priority?} | {ticket,messages[],refs[],grants[]} | invalid_transition, stale_version | ADM | y support.ticket_updated (both) | P7 |  | T-SAAS-30, T-SAAS-31 | Thread; status, assignee, priority |
| `POST /admin/v1/support-tickets/{ticket_id}/messages` | admin.ticket.reply | P | [I] {body,visibility} | 201 MessageOut | ticket_closed | ADM | y support.ticket_message (both) | P7 |  | T-SAAS-31 | Reply public or internal |
| `POST /admin/v1/support-tickets/{ticket_id}/refs/{ref_id}/open` | admin.ticket.reply | P | [R] {} | {content_url,expires_at} | not_found, reauth_required | ADMS | y support.ref_opened (both) | P8 |  | T-SAAS-31 | Open a customer-shared bundle or diagnostic |

### admin-system (27)

Design: [OBSERVABILITY_AND_DISASTER_RECOVERY.md](OBSERVABILITY_AND_DISASTER_RECOVERY.md).

| Operation | Permission | Own | Request | Response | Errors | Rate | Audit | Phase | Core | Tests | Summary |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `GET,POST /admin/v1/admins` | admin.admins.manage | P | [I,R] {email,display_name,role,country} | {items} \| 201 {admin_id}; x-secret-response | duplicate, reauth_required | ADMS | y platform.admin_created | P2 | ● | T-FE-37, T-SEC-54, T-SEC-57 | List; create platform admin; activation link by mail (D-224) |
| `PATCH,DELETE /admin/v1/admins/{admin_id}` | admin.admins.manage | P | [M,R] {role?,country?,status?,reset_totp?} | AdminOut + media_ack \| 202 {state:pending_approval} (reset_totp with >= 2 active owners) \| 200 {media_ack} | last_admin, stale_version, reauth_required | ADMS | y platform.admin_changed | P2 | ● | T-FE-37, T-SAAS-33, T-SEC-54 | Role, country (owner), disable, reset TOTP, remove; ends grants in use. reset_totp revokes sessions and grants, issues totp_reset token, notifies all owners |
| `POST /admin/v1/admins/{admin_id}/reset-approve` | admin.admins.manage (owner, not the requester) | P | [R] {} | AdminOut | same_admin, invalid_transition, reauth_required | ADMS | y platform.admin_totp_reset_approved | P2 | ● | T-SEC-54 | A second owner approves a pending reset_totp; issues the totp_reset token |
| `GET /admin/v1/audit-logs` | admin.audit.read | P | ?from&to&admin&action&tenant_id&cursor | {items,next_cursor} | range_too_large | ADM | n | P2 |  | T-SEC-17 | Platform chain |
| `GET /admin/v1/audit-logs/verify` | admin.audit.read | P | ?chain&from_seq&to_seq | {ok,checked,first_bad_seq?} |  | ADMW | n | P2 |  | T-SEC-17 | Verify platform or tenant chain (result only) |
| `GET /admin/v1/backups` | admin.system.read | P | ?kind&cursor | {items[{kind,status,finished_at,bytes,checks}],newest_ok_age_s} |  | ADM | n | P8 |  | T-SEC-24 | Backup and restore-test history |
| `GET /admin/v1/compliance/jurisdictions` | admin.tenant.read | P | - | {items[{country,subdivision,status,review,blocked_modules,breach_clocks}]} |  | ADM | n | P8 |  | T-SEC-47 | Jurisdiction file with review status |
| `GET /admin/v1/diagnostics/correlation/{request_id}` | admin.audit.read | P | - | {steps[{at,source,kind,status,tenant_ref,error_class}]} |  | ADM | y diagnostics.read | P8 |  | T-SEC-52 | Metadata trail of one id |
| `GET /admin/v1/keys` | admin.service_account.manage | P | - | {items[{purpose,kid,state,age_days,nodes_acked,nodes_total}]} |  | ADM | n | P8 |  | T-SEC-21 | Key metadata; never private material |
| `GET,POST /admin/v1/legal-documents` | admin.settings.manage | P | [I] {kind,locale,version,body,status:draft} | {items} \| 201 | duplicate | ADMW | y legal.document_created | P8 |  | T-SEC-46 | List; add draft text (added; P2 seeds by CLI) |
| `POST /admin/v1/legal-documents/{document_id}/publish` | admin.settings.manage | P | [R] {} | DocumentOut{sha256} | invalid_transition, reauth_required | ADMS | y legal.document_published | P8 |  | T-SEC-46 | Publish; older acceptances become outdated (added) |
| `GET /admin/v1/notification-providers` | admin.notify_provider.manage | P | - | {items[{key,channel,config_status,circuit,queued,dead_24h,failed_24h}]} |  | ADM | n | P7 |  | T-EVT-33, T-EVT-48 | Registry, status, circuit, dead counts |
| `GET,PATCH /admin/v1/notification-providers/{provider_key}` | admin.notify_provider.manage | P | [M,R] {enabled,priority,rate_per_s,config} | ProviderOut | secret_in_config, stale_version, reauth_required | ADMW | y notify.provider_changed | P7 |  | T-EVT-33 | Enable, priority, caps; no secrets |
| `POST /admin/v1/notification-providers/{provider_key}/probe` | admin.notify_provider.manage | P | {} | {ok,code,latency_ms} | channel_unavailable | ADMS | y notify.provider_probed | P7 |  | T-EVT-29 | Connectivity check |
| `GET,PUT /admin/v1/retention-caps` | admin.settings.manage | P | [M,R] {country,data_class,min_days,max_days,source_note,reviewed_by,reviewed_at} | {items} | stale_version, reauth_required | ADMW | y retention_cap.changed | P7 |  | T-MEDIA-32 | Country caps with review evidence |
| `GET /admin/v1/service-accounts` | admin.service_account.manage | P | - | {items} |  | ADM | n | P4 |  | T-SEC-23 | List service accounts (CLI does the same from P1) |
| `POST /admin/v1/service-accounts` | admin.service_account.manage | P | [I,R] {kind:media_agent\|ai_worker\|ops,label,region (required for media_agent, ai_worker),az?} | 201 {id,secret_once}; x-secret-response | reauth_required | ADMS | y service.created | P8 |  | T-SEC-23, T-SEC-57 | Create over HTTP; core path is CLI `aiv service-account create --kind --region` |
| `PATCH /admin/v1/service-accounts/{service_account_id}` | admin.service_account.manage | P | [M,R] {status,reason} | ServiceAccountOut + media_ack | stale_version, reauth_required | ADMS | y service.disabled / enabled | P4 |  | T-SEC-23 | Disable or enable; denylist worker, node; HTTP is full, CLI is the core path |
| `POST /admin/v1/service-accounts/{service_account_id}/rotate` | admin.service_account.manage | P | [R] {emergency,reason} | {secret_once,prev_valid_until}; x-secret-response | reauth_required | ADMS | y service.rotated | P8 |  | T-SEC-23, T-SEC-57 | New secret once; old valid 24 h (emergency 0) |
| `GET /admin/v1/settings` | admin.settings.manage | P | - | {items[{key,value,default,schema,consumer}]} |  | ADM | n | P2 |  | T-SAAS-42 | Typed registry with consumer |
| `PUT /admin/v1/settings/{setting_key}` | admin.settings.manage | P | [M,R] {value} | SettingOut | unknown_key, stale_version, reauth_required | ADMW | y settings.changed (old, new) | P2 |  | T-SAAS-42 | Set value |
| `GET /admin/v1/system/errors` | admin.system.read | P | ?kind&since&cursor | {items[{fingerprint,app,class,count,first_at,last_at}]} |  | ADM | n | P8 |  | T-SAAS-41 | Error groups |
| `GET /admin/v1/system/health` | admin.system.read | P | - | {overall,components[{component,instance,region,status,age_s,detail}],slo[]} |  | ADM | n | P8 |  | T-SEC-48 | Component health; stale = unknown |
| `GET /admin/v1/system/jobs` | admin.system.read | P | ?state&kind&cursor | {items[{id,kind,tenant_ref,attempts,error_class,dead_at,correlation_id}]} |  | ADM | n | P8 |  | T-SEC-51 | Dead-letter list via jobs.admin_list definer (no payload column) |
| `POST /admin/v1/system/jobs/{job_id}/{retry\|discard}` | admin.job.retry | P | {reason} | 202 | not_dead | ADMW | y job.retried / discarded | P8 |  | T-SEC-51 | Requeue or discard dead job via jobs.admin_retry / jobs.admin_discard |
| `POST /admin/v1/uploads` | admin.compat.manage \| admin.release.manage by kind | P | {kind:compat_evidence\|release_artifact,size,sha256,content_type} | 201 {upload_id,url,headers,expires_at} | payload_too_large | ADMW | y platform.upload_created | P5 |  | T-MEDIA-47, T-EDGE-47 | Create upload slot (added) |
| `PUT /admin/v1/uploads/{token}` | one-time token + admin session | P | binary | 201 | upload_token_invalid, slot_used, hash_mismatch, payload_too_large | ADMW | n | P5 |  | T-MEDIA-47 | fs provider target (S3 presigned otherwise) (added) |

### admin-tenants (7)

Design: [CUSTOMER_LIFECYCLE.md](CUSTOMER_LIFECYCLE.md).

| Operation | Permission | Own | Request | Response | Errors | Rate | Audit | Phase | Core | Tests | Summary |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `GET /admin/v1/overview` | admin.tenant.read | P | - | {as_of,tenants{},sites,edges{},recorders,cameras{},media_nodes[],ai_workers{},jobs{},deliveries{},errors_24h} |  | ADM | n | P5 |  | T-SAAS-28, T-SAAS-29 | Platform counts without customer content |
| `GET /admin/v1/tenants` | admin.tenant.read | P | ?status&profile&country&q&cursor | {items[{id,ref,name,country,status,profile,plan}]} |  | ADM | n | P2 | ● | T-SAAS-29 | List within visibility boundary |
| `GET /admin/v1/tenants/{tenant_id}` | admin.tenant.read | P | - | {ref,name,companies[],plan,profile,counts{sites,edges,recorders,cameras,users}} |  | ADM | y platform.tenant_viewed | P2 | ● | T-SAAS-29 | Detail, counts only |
| `POST /admin/v1/tenants/{tenant_id}/closure` | admin.tenant.close | P | [R] {reason,confirm_ref,mode:immediate\|at_period_end} | TenantOut | purging, confirm_mismatch, reauth_required | ADMS | y tenant.closure_requested (both) | P8 |  | T-SAAS-37 | Contract-end closure by platform (closure_requested_by_kind=platform); no purge hold |
| `POST /admin/v1/tenants/{tenant_id}/reactivate` | admin.tenant.suspend | P | [R] {note} | TenantOut | invalid_transition, reauth_required | ADMS | y tenant.reactivated (both) | P2 | ● | T-SAAS-08 | Clear suspend_mode (platform_owner only); restore profile, epoch+1, rebuild desired; closing or purging status is kept |
| `PUT /admin/v1/tenants/{tenant_id}/residency` | admin.tenant.residency | P | [M,R] {residency_mode,subdivision?,reason} | TenantOut | immutable, stale_version, reauth_required | ADMS | y tenant.residency_changed (both) | P2 |  | T-SEC-42 | residency_mode and subdivision only |
| `POST /admin/v1/tenants/{tenant_id}/suspend` | admin.tenant.suspend | P | [R] {mode,reason_code,note,confirm_ref} | TenantOut + media_ack | notice_not_met, confirm_mismatch, invalid_transition, reauth_required | ADMS | y tenant.suspended (both) | P2 | ● | T-SAAS-08, T-SAAS-09, T-SAAS-37 | read_only or blocked; legal_order on a closing tenant cancels the closure in the same transaction |

### admin-usage (3)

Design: [SUBSCRIPTION_AND_USAGE_DESIGN.md](SUBSCRIPTION_AND_USAGE_DESIGN.md).

| Operation | Permission | Own | Request | Response | Errors | Rate | Audit | Phase | Core | Tests | Summary |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `GET,POST /admin/v1/cost-rates` | admin.cost.read \| admin.cost.manage | P | [R] {resource_key,rate_micros,currency,effective_from,basis,note} | {items} \| 201 | overlap, reauth_required | ADMW | y cost.rate_changed | P8 |  | T-SAAS-43 | Dated rates |
| `GET /admin/v1/costs` | admin.cost.read | P | ?from&to&tenant_id? | {items[{tenant_ref,resource,qty,amount_micros\|null,basis}]} | range_too_large | ADM | n | P8 |  | T-SAAS-43 | Direct cost per tenant; null = no rate |
| `GET /admin/v1/usage` | admin.usage.read | P | ?meter&from&to&group=tenant\|site\|channel&tenant_id?&top<=200 | {as_of,items[{tenant_ref,dim_id,qty,peak,share}]} | range_too_large | ADM | n | P5 |  | T-SAAS-28, T-MEDIA-41, T-AI-42 | Top-N and drill-down, all meters (storage, AI, media) |

### ai (16)

Design: [AI_PROCESSING_DESIGN.md](AI_PROCESSING_DESIGN.md).

| Operation | Permission | Own | Request | Response | Errors | Rate | Audit | Phase | Core | Tests | Summary |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `PATCH /api/v1/ai-rules/{rule_id}` | ai.manage | C | [M] {enabled?,severity?,name?} | {rule,config_version} | module_not_available, stale_version | W60 | y ai.rule_updated | P6 |  | T-AI-18 | Quick toggle; bumps config_version |
| `POST /api/v1/ai/configurations/{ai_config_id}/{activate\|pause}` | ai.manage | C | {} \| {reason?} | {status,media_ack?} | entitlement_exceeded, geometry_invalid, module_not_available, edge_policy_denied | W30 | y ai.config_activated / paused | P6 | ● | T-AI-06, T-AI-16, T-EDGE-40 | Start (reserves ai.cameras.max) or pause [x-profile: pause protect] |
| `GET,PUT /api/v1/ai/module-defaults/{module_key}` | ai.read \| ai.manage | S | [M] ?site_id; {params} | {params,affected_cameras} | module_not_available, stale_version | W60 | y ai.defaults_changed | P6 |  | T-EVT-15 | Tenant or site defaults (tenant row needs scope all) |
| `GET /api/v1/ai/modules` | ai.read | T | - | {items[{key,name,status,reason,planned_phase,version,limitations[],benchmark_status,ui_capabilities}]} |  | GEN | n | P6 | ● | T-AI-01, T-AI-02, T-FE-18 | 12 modules with tenant status |
| `GET /api/v1/ai/modules/{module_key}` | ai.read | T | - | {requirements,config_schemas?,operating_points,model,evaluations[]} |  | GEN | n | P6 | ● | T-AI-01, T-AI-02 | Detail, schemas (available only), evidence |
| `POST /api/v1/ai/modules/{module_key}/{activate\|deactivate}` | ai.manage + scope all | T | {document_id,version,attestation{..}} \| {reason} | {key,status,activated_at?,consent_id?,paused_configurations?,media_ack?} | module_not_available, module_not_active, entitlement_exceeded, attestation_required, text_outdated | W10 | y ai.module_activated / deactivated | P6 | ● | T-AI-06, T-AI-07 | Tenant-wide activate (attestation) or deactivate [x-profile: deactivate protect] |
| `GET /api/v1/ai/quality` | ai.read | C | ?site_id&camera_id&window=7d\|30d | {items[{rule_id,events,false_positives,by_reason,suggestion\|null}],min_n:3} |  | W30 | n | P7 |  | T-AI-39 | False-positive ratios and suggestions from the tenant's own event_actions (never auto-applied; not platform.ai_quality_daily) |
| `GET /api/v1/ai/status` | ai.read | C | ?site_id&state&cursor | {items[{camera_id,ai_status,reason,fps_requested,fps_actual,applied_config_version,last_report_at}]} |  | GEN | n | P6 | ● | T-AI-29, T-EVT-05 | AI status per visible camera |
| `GET /api/v1/cameras/{camera_id}/ai` | ai.read | C | - | {config_version,applied_config_version,configurations[],zones[],rules[],scene_ref,geometry_state,limits} + ETag |  | GEN | n | P6 | ● | T-AI-08, T-AI-17 | Full layout, versions, suitability, runtime |
| `GET /api/v1/cameras/{camera_id}/ai-effective/{module_key}` | ai.read | C | - | {params{k:{value,source:module\|tenant\|site\|camera}}} |  | GEN | n | P6 |  | T-EVT-15 | Effective value with source |
| `DELETE /api/v1/cameras/{camera_id}/ai-effective/{module_key}/overrides/{param_key}` | ai.manage | C | [M] - | {config_version} | stale_version | W60 | y ai.override_removed | P6 |  | T-EVT-15 | Remove camera override; new revision |
| `PUT /api/v1/cameras/{camera_id}/ai-layout` | ai.manage | C+ | [M] {reference_snapshot_id,configurations[],zones[{zone_id\|ref,kind,name,color_token,points}],rules[{type,zone_ref,params,..}]} | {config_version,configurations[],zones[],rules[]} + ETag | module_not_available, entitlement_exceeded, reference_frame_stale, consent_required, stale_version, geometry_*, rule_type_mismatch, fps_below_module_minimum, zone_in_use, duplicate_name, invalid_reference | W30 | y ai.layout_updated {from,to,sha256} | P6 | ● | T-AI-09, T-AI-10, T-FE-19, T-FE-20 | Atomic replace of configurations, zones, rules |
| `POST /api/v1/cameras/{camera_id}/ai/geometry-confirm` | ai.manage | C+ | [M] {snapshot_id} | {geometry_state:ok,config_version} | reference_frame_stale, invalid_reference, stale_version | W10 | y ai.geometry_confirmed | P6 |  | T-AI-15, T-FE-22 | Accept zones on changed stream |
| `GET /api/v1/cameras/{camera_id}/ai/revisions` | ai.read | C | ?cursor | {items[{version,created_at,created_by,sha256}]} |  | GEN | n | P6 |  | T-AI-20 | Revision list |
| `GET /api/v1/cameras/{camera_id}/ai/revisions/{version}` | ai.read \| event.read | C | - | {version,bundle} |  | GEN | n | P6 | ● | T-AI-19 | Immutable bundle; event.read gets zones and rules only |
| `POST /api/v1/cameras/{camera_id}/ai/revisions/{version}/restore` | ai.manage | C | [M] {} | {config_version} | module_not_available, stale_version, geometry_invalid | W10 | y ai.layout_restored | P6 |  | T-AI-20 | Re-apply as new version |

### audit (3)

Design: [SECURITY_DESIGN.md](SECURITY_DESIGN.md).

| Operation | Permission | Own | Request | Response | Errors | Rate | Audit | Phase | Core | Tests | Summary |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `GET /api/v1/access-logs` | audit.read | T | ?from&to&actor&camera_id&site_id&kind&cursor | {items[{at,actor,action,target,camera_id,ip,support_grant_id}],next_cursor} | range_too_large | GEN | n | P8 |  | T-SEC-18 | Who viewed live, recordings, evidence |
| `GET /api/v1/audit-logs` | audit.read | T | ?from&to&actor&action&category&cursor | {items[{seq,at,actor,action,target,outcome,correlation_id}],next_cursor} | range_too_large | GEN | n | P2 |  | T-SEC-17 | Tenant audit chain |
| `GET /api/v1/audit-logs/verify` | audit.read | T | ?from_seq&to_seq | {ok,checked,first_bad_seq?} |  | W10 | n | P2 |  | T-SEC-17 | Verify own chain |

### auth (20)

Design: [CUSTOMER_LIFECYCLE.md](CUSTOMER_LIFECYCLE.md).

| Operation | Permission | Own | Request | Response | Errors | Rate | Audit | Phase | Core | Tests | Summary |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `POST /api/v1/auth/account-recovery` | @public | pub | {claimed_email,company_name,new_email,message} | 202 uniform |  | RECOV | y auth.recovery_requested | P8 |  | T-SAAS-40 | Open recovery case |
| `POST /api/v1/auth/account-recovery/cancel` | @public | pub | {token} | 204 | token_expired | TOK | y auth.recovery_cancelled (both chains) | P8 |  | T-SAAS-40 | Existing admin cancels by mailed token |
| `POST /api/v1/auth/invitations/{lookup\|accept}` | @public | pub | {token} \| {token,display_name?,password?} | {tenant_name,role,email_masked} \| {session set} | token_expired, already_used, entitlement_exceeded, invalid_credentials, scope_incompatible | TOK | y user.invite_accepted | P2 |  | T-FE-08, T-SAAS-10 | Read or accept invitation |
| `POST /api/v1/auth/login` | @public | self | {email,password} | {stage:full\|mfa,next:select_tenant\|app} | invalid_credentials, locked | LOGIN | y auth.login (failure: platform chain) | P2 | ● | T-FE-08, T-SEC-16 | Password login; new session |
| `POST /api/v1/auth/logout` | @session | self | - | 204 |  | GEN | y auth.logout | P2 | ● | T-SEC-03 | End session; kick own viewers [x-profile protect] |
| `POST /api/v1/auth/mfa/recovery-codes` | @session | self | [R] {} | {recovery_codes[10]}; x-secret-response | reauth_required | MFA | y auth.mfa_codes_rotated | P8 |  | T-SEC-02, T-SEC-57 | Regenerate recovery codes (added) [x-profile protect] |
| `DELETE /api/v1/auth/mfa/totp` | @session | self | [R] {code} | 204 | mfa_required_by_policy, invalid_mfa_code, reauth_required | MFA | y auth.mfa_disabled | P8 |  | T-SEC-02 | Disable own TOTP [x-profile protect] |
| `POST /api/v1/auth/mfa/totp/{enroll\|confirm}` | @session | self | [R] {} \| {code} | {otpauth_uri,secret_b32} \| {recovery_codes[10]}; x-secret-response | mfa_already_enrolled, invalid_mfa_code, reauth_required | MFA | y auth.mfa_enabled | P8 |  | T-SEC-02, T-SEC-57 | Enrol TOTP; recovery codes shown once [x-profile protect] |
| `POST /api/v1/auth/mfa/verify` | @session stage=mfa | self | {code?\|recovery_code?} | session view, token rotated | invalid_mfa_code, locked | MFA | y auth.mfa_verified | P8 |  | T-SEC-02 | Second login step [x-profile protect] |
| `POST /api/v1/auth/password/change` | @session | self | {current,new} | 204 | invalid_credentials | REAUTH | y auth.password_changed | P2 |  | T-FE-08 | Change password; revokes other sessions [x-profile protect] |
| `POST /api/v1/auth/password/{forgot\|reset}` | @public | pub | {email} \| {token,password} | 202 uniform \| 204 | token_expired | REG | y auth.password_reset | P2 |  | T-FE-08 | Reset mail; reset revokes all sessions |
| `POST /api/v1/auth/reauth` | @session | self | {password} when not enrolled \| {totp\|recovery_code} when enrolled | {reauth_until} | invalid_credentials, invalid_mfa_code, locked | REAUTH | y auth.reauth | P2 | ● | T-SEC-01 | Step-up; sets reauth_at for 10 min |
| `POST /api/v1/auth/register` | @public | pub | {email,company_name,country,subdivision?,home_region,timezone,contact_phone?,accepted_documents[{id,sha256}]} | 202 {status:check_email} uniform (existing user: account-exists mail) | country_blocked, region_unavailable, document_changed, signup_unavailable | REG | y auth.register (platform chain) | P2 | ● | T-SAAS-04, T-SEC-53 | Start signup; stores request only, no password or name (D-223) |
| `POST /api/v1/auth/register/complete` | @public | pub | {token,password,display_name} | {session set,next:/onboarding} | token_expired, already_used, signup_unavailable | TOK | y tenant.created | P2 | ● | T-SAAS-05, T-SEC-42, T-SEC-53 | Verify mail; set password and name; create tenant, company, CA, trial atomically; consume other open requests; cross_border consent when region country <> country |
| `POST /api/v1/auth/register/resend` | @public | pub | {email} | 202 uniform |  | REG | y auth.register_resend (platform) | P2 |  | T-SAAS-04 | Resend verification mail |
| `GET /api/v1/auth/session` | @session | self | - | {user,memberships,active,scope,effective_permissions,tenant_state,features,banners,server_time} |  | GEN | n | P2 | ● | T-FE-02, T-FE-33 | App bootstrap; only source of permissions |
| `GET /api/v1/auth/sessions` | @session | self | - | {items[{id,created_at,last_seen_at,ip,ua,current}]} |  | GEN | n | P2 |  | T-SEC-03 | List own sessions |
| `POST /api/v1/auth/sessions/revoke-others` | @session | self | - | {revoked,media_ack} |  | W10 | y auth.session_revoked | P2 |  | T-SEC-03 | Revoke all other own sessions [x-profile protect] |
| `DELETE /api/v1/auth/sessions/{session_id}` | @session | self | - | 200 {media_ack} |  | W60 | y auth.session_revoked | P2 | ● | T-SEC-03 | Revoke one own session [x-profile protect] |
| `POST /api/v1/auth/switch-tenant` | @session | self | {membership_id} | session view | mfa_required | W60 | y auth.tenant_selected | P2 | ● | T-SEC-03 | Switch active membership; rotates token |

### billing (12)

Design: [SUBSCRIPTION_AND_USAGE_DESIGN.md](SUBSCRIPTION_AND_USAGE_DESIGN.md).

| Operation | Permission | Own | Request | Response | Errors | Rate | Audit | Phase | Core | Tests | Summary |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `GET,PUT /api/v1/billing-account` | subscription.read \| subscription.manage | T | [M,R] {legal_name,billing_email,address,country,tax_ids[]} | BillingAccountOut{billing_email_verified} | stale_version, reauth_required | SENS | y billing.account_updated | P5 |  | T-SAAS-22 | Invoice recipient; new mail must be verified |
| `POST /api/v1/billing-account/verify` | @public | pub | {token} | 204 | token_expired | TOK | y billing.email_verified | P7 |  | T-SAAS-22 | Verify billing mail by token (added) |
| `GET /api/v1/entitlements` | subscription.read | T | - | {items[{key,kind,limit,used,source,policy}]} |  | GEN | n | P2 |  | T-SAAS-12 | Effective limits and use |
| `GET /api/v1/invoices` | invoice.read | T | ?status&from&to&cursor | {items[InvoiceOut]} |  | GEN | n | P7 |  | T-SAAS-22 | Issued invoices |
| `GET /api/v1/invoices/{invoice_id}` | invoice.read | T | - | {number,status,lines,totals,payments} |  | GEN | y billing.invoice_viewed | P7 |  | T-SAAS-22 | Invoice with lines; print view in UI |
| `POST /api/v1/invoices/{invoice_id}/checkout` | subscription.manage | T | [I,R] {} | 201 {url,expires_at}; x-secret-response | provider_unavailable, not_payable, reauth_required | BILL | y billing.checkout_created | P10 |  | T-SAAS-24 | Hosted checkout session |
| `GET /api/v1/payments` | invoice.read | T | ?cursor | {items[{invoice_number,amount_minor,currency,method,status,received_at}]} |  | GEN | n | P7 |  | T-SAAS-22 | Payment history |
| `GET /api/v1/plans` | subscription.read | T | ?currency | {items[{plan,version,entitlements,prices[]}]} |  | GEN | n | P2 |  | T-SAAS-13 | Published plans; null price = contact sales |
| `GET /api/v1/subscription` | subscription.read | T | - | {status,profile,plan,interval,currency,period,trial_ends_at,next_step,pending_change} |  | GEN | n | P2 |  | T-SAAS-06 | State, period, dunning dates, pending change |
| `GET,POST /api/v1/subscription/changes` | subscription.read \| subscription.manage | T | [I,R] {quote_id,keep?{feature:[ids]}} | {items} \| 201 ChangeOut(pending_approval\|scheduled\|applied) | quote_expired, selection_required, invoice_overdue, change_pending, reauth_required | BILL | y subscription.change_requested | P5 |  | T-SAAS-15, T-SAAS-16, T-SAAS-46 | History; confirm a quote via billing.confirm_change definer |
| `POST /api/v1/subscription/changes/preview` | subscription.manage | T | {kind:upgrade\|downgrade\|interval\|quantity\|cancel\|resume,plan_version_id?,interval?,items?} | {quote_id,lines[],total_minor,currency,effective_at,expires_at,overages[]} | invoice_overdue, change_pending, invalid_kind, plan_not_available | QUOTE | n | P5 |  | T-SAAS-14, T-SAAS-46 | Quote via billing.quote_change definer: proration, over-limit impact |
| `GET,DELETE /api/v1/subscription/changes/{change_id}` | subscription.read \| subscription.manage | T | - | ChangeOut \| 204 | already_applied | GEN | y subscription.change_cancelled | P5 |  | T-SAAS-15 | Detail; withdraw pending or scheduled via billing.cancel_change definer |

### cameras (12)

Design: [RECORDER_COMPATIBILITY.md](RECORDER_COMPATIBILITY.md).

| Operation | Permission | Own | Request | Response | Errors | Rate | Audit | Phase | Core | Tests | Summary |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `GET /api/v1/cameras` | camera.read | C | ?q,site_id[],recorder_id[],edge_id[],group_id[],online[],stream_status[],ai_status[],codec,floor,sort,cursor | {items[CameraV1],next_cursor,total_capped} | invalid_cursor | GEN | n | P4 | ● | T-EVT-10, T-EVT-11 | List, search, filter (basic P4, all filters P5) |
| `POST /api/v1/cameras/bulk` | camera.manage (ai: ai.manage, reconnect: camera.reconnect) | C+ | [I] {action,camera_ids[],params,confirm?} | {results[{camera_id,ok,code?,command_id?}]} | too_many_items, confirm_required | W10 | y camera.bulk + one per camera | P5 |  | T-EVT-12 | Bulk action <= 200, per-item result [x-profile: off actions protect] |
| `GET /api/v1/cameras/facets` | camera.read | C | same filters | {online{},floors[],locations[],groups[]} |  | W60 | n | P5 |  | T-EVT-10 | Filter counts |
| `DELETE /api/v1/cameras/{camera_id}` | camera.manage | C | [M] - | 200 {media_ack} | stale_version | W30 | y camera.removed | P5 | ● | T-EVT-09, T-EVT-01, T-SEC-07 | Remove: clears membership_cameras, group members, rule targets; pauses AI configs; MediaRevocation; never revived (new id on re-enumeration) |
| `GET /api/v1/cameras/{camera_id}` | camera.read | C | - | CameraV1 + ETag |  | GEN | n | P4 | ● | T-EVT-02, T-EVT-04 | Detail; each value {value,source,as_of,stale}; streams[] per profile |
| `PATCH /api/v1/cameras/{camera_id}` | camera.manage (ai_enabled: ai.manage) | C | [M] {name?,floor?,location?,forwarding_enabled?,uplink_override? (P5 full, audited),live_profile?,ai_enabled?,sort_order?} | CameraV1 (+ media_ack when forwarding or AI turned off) | entitlement_exceeded, edge_policy_denied, camera_removed, uplink_insufficient (P5 full), codec_unsupported, stale_version | W60 | y camera.updated {fields}; uplink_override audited | P4 | ● | T-EVT-09, T-EDGE-40, T-MEDIA-51 | Name, labels, forwarding, profile, ai_enabled (one edit path) [x-profile: forwarding or AI off protect] |
| `GET /api/v1/cameras/{camera_id}/commands/{command_id}` | camera.read | C | - | {type,state,result?,code?} |  | GEN | n | P4 | ● | T-SEC-06 | Result of a camera command without edge.read (added) |
| `POST /api/v1/cameras/{camera_id}/forwarding-override` | camera.manage | C | {mode:force_on\|force_off\|clear,until?} | CameraV1.forwarding (+ media_ack on force_off) | forwarding_disabled | W30 | y camera.override | P5 |  | T-EVT-14 | Force on or off <= 24 h, or clear [x-profile: force_off protect] |
| `PUT /api/v1/cameras/{camera_id}/schedules` | camera.manage | C+ | [M] {forwarding_schedule_id\|null,ai_schedule_id\|null} | {forwarding{effective,next_change_at},ai{}} | invalid_reference, stale_version | W60 | y camera.schedule_changed | P5 |  | T-EVT-13, T-EVT-14 | Assign forwarding and AI schedules; a site-bound schedule of another site = 422 invalid_reference |
| `GET /api/v1/cameras/{camera_id}/status-history` | camera.read | C | ?dimension&from&to(<=31 d)&cursor | {items[{dimension,from,to,reason,effective_at}]} | range_too_large | W60 | n | P5 |  | T-EVT-03 | Transitions per dimension |
| `GET /api/v1/cameras/{camera_id}/stream-quality` | camera.read | C | ?from&to(<=14 d) | {current{quality,reason,kbps,fps,fps_source,gop_ms,transport},points[]} | range_too_large | GEN | n | P5 |  | T-MEDIA-10 | 5-min quality series and current grade |
| `POST /api/v1/cameras/{camera_id}/{stream-test\|reconnect}` | recorder.manage \| camera.reconnect | C | [I] {profile?} | 202 {command_id}; status via SSE command.updated | edge_offline, auth_circuit_open, forwarding_disabled | CMD | y camera.command_issued | P4 | ● | T-MEDIA-05, T-FE-11 | Recorder-to-edge test, or reconnect |

### company (8)

Design: [MULTI_TENANT_ARCHITECTURE.md](MULTI_TENANT_ARCHITECTURE.md).

| Operation | Permission | Own | Request | Response | Errors | Rate | Audit | Phase | Core | Tests | Summary |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `GET /api/v1/companies` | company.read | T | - | {items[{id,legal_name,is_default,site_count\|null}]} |  | GEN | n | P2 |  | T-SAAS-03 | List companies (v1: one) |
| `POST /api/v1/companies` | company.update | T | [I] {legal_name,...} | 201 CompanyOut | entitlement_exceeded | W10 | y company.created | P10 |  | T-SAAS-03 | Add company |
| `GET,PATCH /api/v1/company` | company.read \| company.update | T | [M] {legal_name,trade_name,address,contact_email,contact_phone,industry} | CompanyOut + ETag | stale_version, tenant_read_only | GEN | y company.updated (field names) | P2 |  | T-SAAS-02 | Default company profile; region read-only |
| `GET,POST,DELETE /api/v1/company/closure` | tenant.close | T | [R] {mode:immediate\|at_period_end,reason,confirm_ref} | {status,closing_at,purge_after} | confirm_mismatch, purging, not_closing, wrong_state, reauth_required | DAY | y tenant.closure_requested/cancelled (both) | P8 |  | T-SAAS-37, T-SAAS-08, T-FE-34 | Closure status, request, cancel in cooling-off. POST 409 wrong_state while suspend_reason is security_abuse or legal_order; DELETE only for tenant-initiated closure, returns to status_before_closing [x-profile protect] |
| `GET /api/v1/compliance/summary` | company.read | T | - | {home_region,residency_mode,review_status,subprocessors[],sites_missing_profile,retention[]} |  | GEN | n | P8 |  | T-SEC-44, T-SEC-47 | Region, residency, subprocessors, missing items; no verdict |
| `GET,POST /api/v1/consents` | company.read \| company.update | T | {kind,subject_key?,site_id?,document_id,version,accepted:true}; subject_key = module key or grant id | 201 {consent_id} | text_outdated, invalid_reference | W30 | y consent.accepted | P6 | ● | T-MEDIA-42, T-SEC-46 | List and accept consent texts (legal kinds P2) |
| `POST /api/v1/consents/{consent_id}/withdraw` | company.update | T | [R] {purge_existing} | {affected_cameras,media_ack} | invalid_transition, reauth_required | SENS | y consent.withdrawn | P6 | ● | T-MEDIA-42 | Withdraw; stops dependent evidence <= 60 s; ai_use withdrawal calls MediaRevocation [x-profile protect] |
| `GET,PUT /api/v1/security/policy` | company.read \| company.update | T | [M,R] {require_mfa,session_idle_max_s 900..43200} | policy | caller_without_mfa, stale_version, reauth_required | GEN | y security.policy_changed | P8 |  | T-SEC-02 | Tenant security policy |

### edge-api (17)

Design: [EDGE_CONNECTOR_DESIGN.md](EDGE_CONNECTOR_DESIGN.md).

| Operation | Permission | Own | Request | Response | Errors | Rate | Audit | Phase | Core | Tests | Summary |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `POST /edge/v1/bandwidth-sink` | @device | D | octet-stream <=12.5 MB, X-AIV-Test-Id | {bytes,recv_ms} | payload_too_large | CMD | n | P8 |  | T-EDGE-20 | Discarding upload sink, <= 25 MB per test |
| `GET /edge/v1/desired` | @device | D | If-None-Match | DeviceDesiredV1 (signed; media destFingerprint, change announced >= 10 min before cert swap) \| 304 |  | EDEV | n | P3 | ● | T-EDGE-59, T-EDGE-14 | Desired state when > 200 KiB |
| `POST /edge/v1/device/deregister` | @device | D | {reason:uninstalled\|unpaired,wiped} | 204 |  | ERARE | y edge.retired (actor device) | P8 |  | T-EDGE-36 | Local unpair or uninstall (frozen) |
| `GET /edge/v1/jwks` | @device | D | If-None-Match | {jws,rev_cert,keys[]} \| 304 |  | ERARE | n | P8 |  | T-EDGE-24, T-SEC-21, T-SEC-56 | Issuer keys as JWS by the revocation key; its 120 d cert is signed by a pinned offline update key (added, frozen) |
| `POST /edge/v1/keys/rotate` | @device (old key) | D | {new_sign_jwk,new_enc_jwk,nonce,proof_old,proof_new} | {kid_sign,kid_enc,old_valid_until} | bad_proof, rotation_in_progress | ERARE | y edge.key_rotated | P8 |  | T-EDGE-22 | Rotate sign and enc keys (frozen) |
| `PUT /edge/v1/log-bundles/{command_id}` | @device | D | gzip <=5 MB | 201 {bundle_id} | slot_used, payload_too_large | ERARE | y edge.logs_uploaded | P3 |  | T-EDGE-37 | Upload redacted logs for a command |
| `GET /edge/v1/net/probe` | @public | pub | ?n={16hex} | {n,server_time,observed_ip,min_edge_version,proto{min,max},jws} | bad_nonce | PUB | n | P3 |  | T-EDGE-16, T-EDGE-17 | Reachability, captive portal, clock (frozen) |
| `POST /edge/v1/oauth/token` | private_key_jwt | D | client_credentials + assertion(exp<=60 s, jti once, scope?=update) | {access_token,expires_in:600,server_time} | device_revoked, bad_assertion, clock_skew | ETOK | y device.token_failed (failures only) | P3 | ● | T-EDGE-17, T-EDGE-24, T-SEC-15, T-EDGE-64 | Device token (frozen); scope=update claim inside the signed assertion for update_only mode |
| `POST /edge/v1/pairing/poll` | ES256 proof | D | {pairing_id,ts,signature} | {state,device_id?,tenant_id?,site_id?,tenant_name?,site_name?,issuer?,issuer_jwks?} | wrong_state, expired | EPAIR | n | P3 | ● | T-EDGE-21 | Wait for confirmation (frozen) |
| `POST /edge/v1/pairing/prove` | ES256 proof | D | {pairing_id,signature} | {state:awaiting_confirmation} | bad_signature, wrong_state, expired | EPAIR | y edge.pairing_proved | P3 | ● | T-EDGE-21 | Proof of possession (frozen) |
| `POST /edge/v1/pairing/start` | pairing code | D | {code,sign_jwk,enc_jwk,client_nonce,host{hostname,os,agent_version,proto_min,proto_max,policy_mode}} | 201 {pairing_id,challenge,match_code,expires_at} | invalid_code, expired, upgrade_required | EPAIR | y edge.pairing_claimed | P3 | ● | T-EDGE-21, T-SEC-11 | Claim code, register public keys (frozen); only policy_mode=delegated accepted until WP 5.6 |
| `POST /edge/v1/recorders` | @device | D | {device_uid,identity_evidence,host,http_port,rtsp_port,https,adapter,adapter_version,info,template?} | 201/200 {recorder_id,compat} | recorder_owned_by_other_edge, entitlement_exceeded, not_private | EDEV | y recorder.registered (actor device) | P3 | ● | T-EDGE-42, T-EDGE-60 | Register or refresh by device_uid, no secrets |
| `POST /edge/v1/recorders/{recorder_id}/address` | @device | D | {old_host,new_host,evidence,strength,serial_verified} | {action:adopted\|pending_confirmation\|rejected} | wrong_owner, not_private | ERARE | y recorder.address_changed | P5 |  | T-EDGE-05, T-EDGE-06, T-EDGE-07 | Report moved recorder |
| `POST /edge/v1/recorders/{recorder_id}/channels` | @device | D | {channels[<=256]{channel_key,number?,name,online?,profiles{main,sub},policy{allow_forwarding,allow_ai}}} | {channels[{channel_key,camera_id?,registered}]} | wrong_owner, too_many_items | EDEV | y recorder.channels_updated / camera.edge_policy_changed | P3 | ● | T-EDGE-40, T-EDGE-45 | Inventory (policy mirror P5) |
| `POST /edge/v1/recorders/{recorder_id}/register` | @device | D | {channels[{channel_key,profile,name}]} | 201 {cameras[{channel_key,camera_id,streams[]}]} | entitlement_exceeded, wrong_owner | EDEV | y camera.registered (actor device) | P3 | ● | T-EDGE-60 | Create cameras, forwarding off |
| `GET /edge/v1/updates/manifest` | @device (scope=update allowed) | D | ?os&arch&channel | {manifest,signature,key_id,download_url} \| 204 |  | ERARE | n | P8 |  | T-EDGE-31, T-EDGE-35, T-EDGE-64 | Signed manifest; works below min proto and in update_only mode (frozen) |
| `GET /edge/v1/ws` | @device | D | Bearer header; subprotocol | 101; see WS table | close 4400,4401,4403,4408,4409,4413,4426,4429,1012 | EWS | y edge.connected / superseded / revoked | P3 | ● | T-EDGE-34, T-EDGE-59 | Control WebSocket edge.v1.json |

### edges (16)

Design: [EDGE_CONNECTOR_DESIGN.md](EDGE_CONNECTOR_DESIGN.md).

| Operation | Permission | Own | Request | Response | Errors | Rate | Audit | Phase | Core | Tests | Summary |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `GET /api/v1/edge-installer` | edge.pair | T | ?os&arch | {version,channel,url,size,sha256,signed,publisher?} | not_found | GEN | y edge.installer_viewed | P8 |  | T-EDGE-56 | Download metadata from catalog.edge_releases; P3 shows CapabilityNotice instead |
| `GET /api/v1/edge-pairings` | edge.pair | S | ?site_id&status | {items[{id,site_id,status,expires_at}]} |  | GEN | n | P3 | ● | T-FE-11 | Open and recent pairings |
| `GET /api/v1/edge-pairings/{pairing_id}` | edge.pair | S | - | {status,hostname,ip,fingerprint,policy_mode,attempts_left,edge_id?} |  | GEN | n | P3 | ● | T-FE-11 | Claim detail for confirmation |
| `POST /api/v1/edge-pairings/{pairing_id}/confirm` | edge.pair (replacement: + edge.revoke + recorder.manage) | S | {match_code} (replacement: [R]) | {edge_id,moved_recorders} \| replacement: {edge_id,replacement_state:pending_verification} | wrong_state, expired, match_failed, entitlement_exceeded, reauth_required | W10 | y edge.paired / edge.replaced | P3 | ● | T-EDGE-21, T-EDGE-23 | Confirm with 6-digit code; P8 replacement moves recorders as pending_verification, old edge revoked after >= 1 verified recorder |
| `POST /api/v1/edge-pairings/{pairing_id}/{reject\|cancel}` | edge.pair | S | - | {status} | wrong_state | W30 | y edge.pairing_rejected / cancelled | P3 | ● | T-EDGE-21 | Reject or cancel |
| `GET /api/v1/edges` | edge.read | S | ?site_id&status&cursor | {items[{id,site_id,name,status,last_seen_at,version,streams,as_of}]} |  | GEN | n | P3 | ● | T-EDGE-63 | List with derived status |
| `GET,PATCH /api/v1/edges/{edge_id}` | edge.read \| edge.manage | S | [M] {name?,update_policy?,update_window?} | {status,net,capacity,version,key{age_d},recorders[],policy_mode} + ETag | stale_version | GEN | y edge.updated | P3 | ● | T-EDGE-63 | Detail; rename (update policy P8) |
| `GET,POST /api/v1/edges/{edge_id}/commands` | edge.read \| by type: recorder.manage, edge.restart, edge.diagnose, edge.logs, edge.manage | S | [I] {type,params} | {items} \| 202 {command_id,expires_at} | edge_offline, edge_revoked, not_supported_by_edge, update_not_available | CMD | y edge.command_issued {type} | P3 | ● | T-EDGE-18, T-EDGE-20, T-EDGE-22, T-EDGE-32 | Only entry for edge-level commands (see command table) |
| `GET /api/v1/edges/{edge_id}/commands/{command_id}` | edge.read | S | - | {type,state,progress,result?,code?} |  | GEN | n | P3 | ● | T-FE-11 | Command state and result |
| `GET /api/v1/edges/{edge_id}/diagnostics` | edge.read | S | ?kind&cursor | {items[{id,kind,at,primary_code,codes[]}]} |  | GEN | n | P3 |  | T-EDGE-18 | List reports (full, network, recorder, compat, bandwidth) |
| `GET /api/v1/edges/{edge_id}/diagnostics/{diagnostic_id}` | edge.read | S | - | DiagnosticsReportV1{checks[],message,fix,owner} |  | GEN | n | P3 |  | T-EDGE-18, T-EDGE-49 | One report; compat report is redacted |
| `GET /api/v1/edges/{edge_id}/logs` | edge.logs | S | ?cursor | {items[{bundle_id,command_id,size,sha256,at}]} |  | GEN | n | P3 |  | T-EDGE-37 | Uploaded log bundles |
| `POST /api/v1/edges/{edge_id}/logs/{bundle_id}/access` | edge.logs | S | {} | {url,expires_at} | not_ready | EVID | y edge.logs_downloaded | P3 |  | T-EDGE-37 | Signed URL for a bundle |
| `POST /api/v1/edges/{edge_id}/revoke` | edge.revoke | S | [R] {reason} | {status:revoked,media_kick_target_s:5,media_ack} | already_revoked, reauth_required | W10 | y edge.revoked | P3 | ● | T-EDGE-24, T-SEC-15 | Revoke, kick media, send signed notice [x-profile protect] |
| `GET /api/v1/edges/{edge_id}/sealing-key` | recorder.credentials | S | ?recorder_id | {kid,jwk,fingerprint,tenant_id,site_id,device_id,next_version} | edge_revoked | GEN | n | P5 |  | T-EDGE-27, T-FE-12 | Public key to seal credentials |
| `POST /api/v1/sites/{site_id}/edge-pairing-codes` | edge.pair (P8 replacement: + edge.revoke + recorder.manage) | S | [I] {} (P8: [I,R] {replaces_edge_id,confirm_edge_name}) | 201 {pairing_id,code (once),expires_at}; x-secret-response | entitlement_exceeded, invalid_reference, confirm_mismatch (P8), reauth_required (P8) | SENS | y edge.pairing_code_created | P3 | ● | T-EDGE-21, T-EDGE-23, T-SEC-57 | Create code; replacement only from P8 (D-229) |

### events (9)

Design: [EVENT_AND_NOTIFICATION_DESIGN.md](EVENT_AND_NOTIFICATION_DESIGN.md).

| Operation | Permission | Own | Request | Response | Errors | Rate | Audit | Phase | Core | Tests | Summary |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `GET /api/v1/events` | event.read | C | ?from,to(<=400 d),site_id[],camera_id[],module[],event_type[],rule_id[],severity[],status[],source,ongoing,q,cursor | {items[EventV1],next_cursor,total_capped} | invalid_cursor, range_too_large | GEN | n | P7 | ● | T-EVT-22, T-EVT-23 | Search |
| `POST /api/v1/events/bulk-acknowledge` | event.ack | C+ | [I] {event_ids[]} | {results[{event_id,ok,code?}]} | too_many_items | W10 | y event.bulk_acknowledged (ids) | P7 |  | T-EVT-19 | Ack <= 200 |
| `GET /api/v1/events/summary` | event.read | C | same filters, bucket=hour\|day | {by_severity,by_status,series} | range_too_large | W60 | n | P7 |  | T-EVT-22 | Counts and series |
| `GET /api/v1/events/{event_id}` | event.read | C | - | EventV1 + ETag |  | GEN | n | P6 | ● | T-EVT-17, T-EVT-18 | Detail; evidence refs only with evidence.read |
| `GET /api/v1/events/{event_id}/escalations` | notification.manage | C | - | {items[{rule_name,state,next_run_at,steps[]}]} |  | GEN | n | P7 |  | T-EVT-40 | Escalation state |
| `POST /api/v1/events/{event_id}/false-positive` | event.resolve | C | [M] {reason_code,note?} | EventV1 | reason_required, invalid_transition, stale_version | W60 | y event.false_positive | P7 |  | T-AI-39 | Mark with reason |
| `GET /api/v1/events/{event_id}/history` | event.read | C | ?cursor | {items[EventActionV1]} |  | GEN | n | P7 |  | T-EVT-21 | Append-only history |
| `POST /api/v1/events/{event_id}/{acknowledge\|resolve}` | event.ack \| event.resolve | C | [M] {note?,resolution_code?} | EventV1 | invalid_transition, stale_version | W60 | y event.acknowledged / resolved | P7 |  | T-EVT-19, T-EVT-20 | Ack; resolve with code |
| `POST /api/v1/events/{event_id}/{reopen\|severity\|comments}` | event.resolve \| event.ack (comments) | C | [M] {note?,severity?} | EventV1 | invalid_transition, stale_version | W60 | y event.reopened / severity_changed / commented (no text) | P7 |  | T-EVT-19 | Reopen, change severity, comment |

### evidence (9)

Design: [EVIDENCE_STORAGE_DESIGN.md](EVIDENCE_STORAGE_DESIGN.md).

| Operation | Permission | Own | Request | Response | Errors | Rate | Audit | Phase | Core | Tests | Summary |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `POST /api/v1/cameras/{camera_id}/snapshots` | evidence.capture (zone_reference: ai.manage) | C | [I] {purpose:manual\|zone_reference} | 202 {snapshot_id} | stream_not_live, consent_required | W30 | y evidence.captured | P6 | ● | T-MEDIA-43 | Manual or zone-reference frame |
| `GET /api/v1/evidence` | evidence.read | C | ?kind,site_id[],camera_id[],from,to,status,cursor | {items[{kind,id,camera_id,at,status,size,integrity,event_id?}]} | range_too_large | GEN | n | P7 |  | T-FE-28 | Gallery list |
| `POST /api/v1/evidence/access-batch` | evidence.read | C | {ids[<=100]} | {items[{id,url}],expires_at} | too_many_items | EVB | y evidence.thumbs_viewed (count) | P7 |  | T-MEDIA-44 | Thumbnail URLs <= 100 |
| `GET /api/v1/evidence/content/{token}` | @session + token | C | Range? | 200/206 bytes, nosniff, CSP sandbox | not_found | GEN | n (minted at access) | P6 | ● | T-MEDIA-44, T-SEC-19 | fs provider only; same session; Range |
| `DELETE /api/v1/evidence/{evidence_kind}/{evidence_id}` | evidence.delete | C | [R] {reason} | 202 | invalid_transition, reauth_required | W60 | y evidence.deleted | P7 |  | T-MEDIA-46 | Delete object, keep tombstone |
| `GET /api/v1/evidence/{evidence_kind}/{evidence_id}` | evidence.read (own zone_reference: ai.manage) | C | - | {status,fail_reason?,captured_at,sha256,integrity,variants[]} |  | GEN | n | P6 | ● | T-MEDIA-43, T-EVT-18 | Metadata and status (kind snapshot\|clip) |
| `POST /api/v1/evidence/{evidence_kind}/{evidence_id}/access` | evidence.read inline \| evidence.download attachment | C | {disposition:inline\|attachment,variant?} | {url,expires_at(5 min),sha256,integrity} | not_ready | EVID | y evidence.viewed / downloaded | P6 | ● | T-MEDIA-44, T-SEC-19 | Signed preview or download URL |
| `POST /api/v1/evidence/{evidence_kind}/{evidence_id}/verify` | evidence.read | C | {} | 202 | not_ready | SENS | y evidence.verified | P8 |  | T-MEDIA-45 | Re-hash object |
| `GET,PUT /api/v1/retention-policies` | retention.manage | T | [M,R] {site_id?,snapshot_days,clip_days,event_days} | {configured,effective,limited_by,shorten_preview{objects,bytes,effective_at}} | stale_version, invalid_reference, reauth_required | W30 | y retention.changed | P7 |  | T-MEDIA-32, T-EVT-28 | Tenant and site retention with effective value and limiter |

### exports (3)

Design: [EVIDENCE_STORAGE_DESIGN.md](EVIDENCE_STORAGE_DESIGN.md).

| Operation | Permission | Own | Request | Response | Errors | Rate | Audit | Phase | Core | Tests | Summary |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `GET,POST /api/v1/exports` | by kind: event.export, report.export, audit.read, evidence.download, recording.export, tenant.export | R | [I,R] {kind,format,params} | {items} \| 202 {export_id,state,estimate_bytes?} | export_running, export_limit, export_too_soon, entitlement_exceeded, range_too_large, invalid_reference, reauth_required | EXP | y export.requested {kind,filter_hash} | P7 |  | T-EVT-24, T-SAAS-35, T-MEDIA-40 | List own (CA all); create any export kind; built by the backend worker (D-068) [x-profile protect: CA may export in blocked and closing] |
| `GET,DELETE /api/v1/exports/{export_id}` | requester or company_admin | R | - | {state,progress,row_count,truncated,sha256,parts,expires_at} \| 204 | invalid_transition | GEN | y export.deleted | P7 |  | T-EVT-24 | Status; cancel or delete file |
| `POST /api/v1/exports/{export_id}/access` | as kind | R | [R for tenant_data] {part?} | {url,expires_at(5 min),sha256,manifest_jws} | not_ready, expired, export_scope_changed, reauth_required | W30 | y export.downloaded | P7 |  | T-EVT-25, T-SAAS-36, T-SEC-20 | Signed URL; scope rechecked [x-profile protect] |

### groups (3)

Design: [MULTI_TENANT_ARCHITECTURE.md](MULTI_TENANT_ARCHITECTURE.md).

| Operation | Permission | Own | Request | Response | Errors | Rate | Audit | Phase | Core | Tests | Summary |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `GET,POST /api/v1/camera-groups` | camera.read \| group.manage (access group: user.manage) | C+ | [I; R when is_access_group] {name,color,is_access_group?,camera_ids[]} | {items[{id,name,member_count_visible,is_access_group}]} \| 201 | name_taken, invalid_reference, reauth_required | W30 | y group.created | P5 |  | T-EVT-07 | List (in-scope members only); create |
| `PATCH,DELETE /api/v1/camera-groups/{group_id}` | group.manage (access group: user.manage) | C | [M; R for access groups] {name?,color?} | 200 \| 204 (access group delete: 200 {media_ack}) | group_out_of_scope, group_in_use, stale_version, reauth_required | W30 | y group.updated / deleted | P5 |  | T-EVT-07, T-EVT-08 | Rename or delete |
| `PUT /api/v1/camera-groups/{group_id}/members` | group.manage (access group: user.manage) | C+ | [M; R for access groups] {camera_ids[<=1000]} | {member_count} (+ media_ack for access groups) | group_out_of_scope, invalid_reference, scope_too_large, stale_version, reauth_required | W30 | y group.members_changed (diff) | P5 |  | T-EVT-08, T-SEC-07 | Replace members; access group revokes viewers |

### internal-ai (12)

Design: [AI_PROCESSING_DESIGN.md](AI_PROCESSING_DESIGN.md).

| Operation | Permission | Own | Request | Response | Errors | Rate | Audit | Phase | Core | Tests | Summary |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `POST /internal/v1/ai/events` | @service + lease (ai) | W | EventSubmitV2{lease_token,source_key,rule_id,type,module,model_version_id,severity,times,confidence,tracks[],zone_id,frame,stream_epoch,config_version} | 201 {event_id} \| 200 {duplicate} | stale_fence, config_version_unknown, model_mismatch, rule_unknown, module_not_available | AIEV | n | P6 | ● | T-AI-19, T-AI-25, T-AI-33, T-AI-45, T-EVT-17 | Submit event; fence rule D-186 (advanced fence: triggered_at <= lx+5 s); snapshots via /internal/v1/evidence/slots |
| `PATCH /internal/v1/ai/events/{event_id}` | @service + lease (ai) | W | {lease_token,ended_at?,end_reason?,peak_confidence,max_tracks,occurrence_count} | 200 | stale_fence | AIEV | n | P6 | ● | T-AI-31, T-AI-32 | Update, keep-alive or close |
| `POST /internal/v1/ai/frames/claim` | @service ai_worker | W | {max} | {jobs[{snapshot_id,purpose,stream{},lease_token}]} | worker_draining | WKR | n | P6 | ● | T-MEDIA-43, T-SEC-43 | Claim manual and reference frames; lease only; tenant home_region = worker region |
| `POST /internal/v1/ai/frames/{snapshot_id}/{complete\|fail}` | @service + lease (ai or frame) | W | {lease_token,variants[{variant,size,sha256,w,h}],stream_signature} \| {lease_token,reason} | 200 {status} | lease_lost, size_mismatch, hash_mismatch | WKR | y evidence.snapshot_ready (sha256) | P6 | ● | T-MEDIA-43, T-EVT-18, T-SEC-58 | Finish any snapshot (event, manual, reference); magic check, store checksum = declared sha256 |
| `POST /internal/v1/ai/leases/claim` | @service ai_worker | W | {free_units,models_ready[]} | {leases[{lease_token,fence,expires_at,stream{rtsp_url,ticket,codec},bundle,resume[]}]} | worker_draining | WKR | n | P6 | ● | T-AI-30, T-AI-31, T-SEC-43, T-SEC-56 | Fair, sticky claim with resume; tenant home_region = worker region; same az first, other az after 30 s unclaimed |
| `POST /internal/v1/ai/leases/release` | @service + lease (ai) | W | {items[{lease_token}]} | {items[{ok}]} | stale_fence (per item) | WKR | n | P6 | ● | T-AI-31 | Release leases |
| `POST /internal/v1/ai/leases/renew` | @service + lease (ai) | W | {items[{lease_token,config_version,applied_config_version}]} | {items[{ok,lease_token?,bundle?,ticket?,revoke_reason?}]} | stale_fence (per item) | WKR | n | P6 | ● | T-AI-17, T-AI-31 | Batch renew; new bundle or ticket when due |
| `GET /internal/v1/ai/models/manifest` | @service ai_worker | O | If-None-Match | {models[{id,model_key,version,sha256,size,io_contract,role}]} \| 304 |  | WKR | n | P6 | ● | T-AI-04 | Approved model versions needed |
| `GET /internal/v1/ai/models/{model_version_id}/artifact` | @service ai_worker | O | - | {url,expires_at,sha256,size} | model_blocked | WKR | n | P6 | ● | T-AI-04 | Short-lived artifact URL |
| `POST /internal/v1/ai/runtime` | @service + lease (ai) | W | {worker{used_units,fps_scale,report_seq,camera_set_hash},cameras[{lease_token,seq,state,fps_actual,frame_age_ms,device_class,counters{running_s,frames,infer_ms,cpu_ms,gpu_ms}}]} | 204 | stale_fence | WKR | n | P6 | ● | T-AI-29, T-AI-42, T-SAAS-28 | Per-camera truth and cumulative meters, 15 s; runtime row written on change or 60 s |
| `POST /internal/v1/ai/shadow-reports` | @service ai_worker | O | {rollout_id,window,frames,tp,fp,fn,p95_primary_ms,p95_candidate_ms,errors} | 204 |  | WKR | n | P10 |  | T-AI-40 | DEFERRED(P10): shadow agreement statistics |
| `POST /internal/v1/ai/workers/register` | @service ai_worker | W | {engine_version,host,backend,device,precision,capacity_units,models_ready[],modules[{key,version,evaluator}]} | {worker_id,lease_ttl_s:30,renew_s:10,manifest_etag} | module_mismatch, upgrade_required | WKR | y ai.worker_registered (platform) | P6 | ● | T-AI-01, T-AI-31, T-SEC-43 | Register worker, devices, models; region and az come from the service account |

### internal-evidence (1)

Design: [EVIDENCE_STORAGE_DESIGN.md](EVIDENCE_STORAGE_DESIGN.md).

| Operation | Permission | Own | Request | Response | Errors | Rate | Audit | Phase | Core | Tests | Summary |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `POST /internal/v1/evidence/slots` | @service + lease (D-225: purpose = route, sub = account) | W | {lease_token,purpose:ai\|frame\|clip,variant,size,sha256} | 201 {slot_id,put_url,headers{x-amz-checksum-sha256,content-length,if-none-match:*}} | lease_lost, stale_fence, slot_used, consent_required, payload_too_large | NUP | n | P6 | ● | T-SEC-58, T-MEDIA-47, T-SEC-56 | One single-use PUT per object after capture (D-155); final random key |

### internal-media (8)

Design: [MEDIA_STREAMING_DESIGN.md](MEDIA_STREAMING_DESIGN.md).

| Operation | Permission | Own | Request | Response | Errors | Rate | Audit | Phase | Core | Tests | Summary |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `PUT /internal/v1/evidence/uploads/{token}` | one-time token | N | binary, size and sha256 bound | 201 | upload_token_invalid, slot_used, payload_too_large, hash_mismatch | NUP | n | P6 | ● | T-MEDIA-47 | fs provider target for evidence slots: exclusive create plus hash on write (S3 uses checksum-bound conditional PUT) |
| `POST /internal/v1/media/clips/claim` | @service media_agent | N | {max} | {jobs[{clip_id,source,path?,segments?,start,end,trigger_at,lease_token}]} |  | NODE | n | P7 |  | T-MEDIA-24, T-MEDIA-26 | Claim own-node buffer clips (recording source P10); lease only, upload via /internal/v1/evidence/slots |
| `POST /internal/v1/media/clips/{clip_id}/{complete\|fail}` | @service + lease (clip) | N | {lease_token,status,actual_start,duration_ms,size,sha256,gaps[],codec} \| {lease_token,reason} | 200 \| 204 | lease_lost, size_mismatch, hash_mismatch | NODE | y evidence.clip_ready / clip_failed | P7 |  | T-MEDIA-24, T-MEDIA-25, T-SEC-58 | Finish or fail with lease; store checksum must equal declared sha256 |
| `POST /internal/v1/media/nodes/register` | @service media_agent | N | {agent_version,mediamtx_version,endpoints,cert_sha256,capacity,instance_id} | {node_id,sync_version,jwks} | version_too_old | NODE | y media.node_registered (platform) | P4 | ● | T-MEDIA-20, T-SEC-43 | Agent registration; region and az come from the service account (body value ignored) |
| `POST /internal/v1/media/nodes/{node_id}/status` | @service media_agent | N | {at,node{},paths[{path,state,bytes_in,bytes_out,kbps_60s,codec,probe?{gop_ms,has_b_frames,fps},readers,transport,lost,jitter,rec?}],sessions[]} <=1 MiB | {sync_version} | wrong_node, stale_report, payload_too_large | NODE | n | P4 | ● | T-MEDIA-10, T-SCL-64, T-MEDIA-51, T-MEDIA-52 | 5 s report; written on change or 60 s |
| `GET /internal/v1/media/nodes/{node_id}/sync` | @service media_agent | N | ?version&wait=20 | {version,jwks,assignments[{path,sid,tid,did,aep,enabled,audio_policy,srt_enabled,est_kbps,rec{}}],revocations[]} | wrong_node | NODE | n | P4 | ● | T-MEDIA-12, T-SCL-35 | Full snapshot long poll |
| `POST /internal/v1/media/recordings/complete` | @service media_agent | N | {items<=32[{segment_id,size,sha256,frag_index_b64}]} | {items[{segment_id,ok,error?}]} |  | NUP | n (daily aggregate) | P10 |  | T-MEDIA-29, T-MEDIA-48 | Batch completion, HEAD check, meters |
| `POST /internal/v1/media/recordings/upload-slots` | @service media_agent | N | {items<=32[{path,run_id,seq,start_ns,duration_ms,size,sha256,init_len,codec,w,h,torn}]} | {items[{segment_id,url,headers}\|{skip:reason}]} |  | NUP | n | P10 |  | T-MEDIA-29 | Idempotent segment PUT slots |

### internal-ops (1)

Design: [OBSERVABILITY_AND_DISASTER_RECOVERY.md](OBSERVABILITY_AND_DISASTER_RECOVERY.md).

| Operation | Permission | Own | Request | Response | Errors | Rate | Audit | Phase | Core | Tests | Summary |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `POST /internal/v1/ops/backup-runs` | @service ops | O | {kind,status,started_at,finished_at,bytes,sha256,location_hash,key_ref,checks,error?} | 201 {id} |  | OPS | y system.backup_reported | P8 |  | T-SEC-24 | Backup tool reports a run |

### live (4)

Design: [MEDIA_STREAMING_DESIGN.md](MEDIA_STREAMING_DESIGN.md).

| Operation | Permission | Own | Request | Response | Errors | Rate | Audit | Phase | Core | Tests | Summary |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `POST /api/v1/cameras/{camera_id}/viewer-sessions` | live.view | C | {prefer?:whep\|hls} | 201 {viewer_session_id,ticket,expires_at,whep_url,hls_url,ice_servers[],codec,gop_ms,status} | stream_not_live, entitlement_exceeded, media_capacity, codec_unsupported | VIEW | y live.view_started | P4 | ● | T-MEDIA-06, T-MEDIA-14, T-SEC-13, T-MEDIA-51 | Open live view (also after client IP change) |
| `DELETE /api/v1/viewer-sessions/{viewer_session_id}` | live.view (owner) | C | - | 204 |  | GEN | y live.view_ended | P4 | ● | T-MEDIA-08 | End and kick readers |
| `POST /api/v1/viewer-sessions/{viewer_session_id}/renew` | live.view (owner) | C | {} | {ticket,expires_at,gop_ms} | session_ended | VREN | n | P4 | ● | T-MEDIA-08, T-SEC-08, T-MEDIA-16 | New ticket; permission, scope, profile rechecked; extends idle |
| `POST /api/v1/viewer-sessions/{viewer_session_id}/stats` | live.view (owner) | C | {transport,window_s:30,fps,kbps,w,h,decoded,dropped,freeze_count,freeze_ms,stalls,ladder_steps,lost,jitter_ms,rtt_ms?} | 204 |  | VSTAT | n | P4 |  | T-FE-17, T-MEDIA-11 | QoE sample every 30 s; aggregates kept |

### me (4)

Design: [MULTI_TENANT_ARCHITECTURE.md](MULTI_TENANT_ARCHITECTURE.md).

| Operation | Permission | Own | Request | Response | Errors | Rate | Audit | Phase | Core | Tests | Summary |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `PATCH /api/v1/me` | @session | self | {display_name?,locale?} | {id,display_name,locale} |  | W60 | y user.profile_updated | P2 |  | T-FE-08 | Own profile |
| `POST /api/v1/me/email-change` | @session | self | [R] {new_email} | 202 | reauth_required | DAY | y user.email_change_started | P8 |  | T-SAAS-44 | Start email change |
| `POST /api/v1/me/email-change/{confirm\|revert}` | @public | pub | {token} | 204; revert revokes all sessions | token_expired | TOK | y user.email_changed / reverted | P8 |  | T-SAAS-44 | Confirm on new mail or revert <= 72 h |
| `DELETE /api/v1/me/memberships/{membership_id}` | @session | self | [R] - | 204 | last_admin, reauth_required | W10 | y user.left | P2 |  | T-SAAS-10 | Leave company (added) [x-profile protect] |

### notifications (19)

Design: [EVENT_AND_NOTIFICATION_DESIGN.md](EVENT_AND_NOTIFICATION_DESIGN.md).

| Operation | Permission | Own | Request | Response | Errors | Rate | Audit | Phase | Core | Tests | Summary |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `GET,POST /api/v1/me/contact-points` | @session | self | {kind,e164,consent_version} | {items} \| 201 {id} | channel_unavailable | OTP | y contact.added | P10 |  | T-EVT-43 | Phone with consent; OTP |
| `DELETE /api/v1/me/contact-points/{contact_point_id}` | @session | self | - | 204 |  | W10 | y contact.removed | P10 |  | T-EVT-43 | Remove phone |
| `POST /api/v1/me/contact-points/{contact_point_id}/verify` | @session | self | {code} | 204 | invalid_mfa_code, expired | OTP | y contact.verified | P10 |  | T-EVT-43 | Verify OTP |
| `GET,PUT,DELETE /api/v1/me/notification-preferences` | notification.read | C | ?site_id\|camera_id; {channels,quiet,timezone,muted_until} | {stored,effective} | mandatory_critical, channel_unavailable | W60 | y notify.prefs_changed | P7 |  | T-EVT-38, T-FE-25 | Own preferences, per site or camera |
| `GET /api/v1/notification-channels` | notification.read | T | - | {items[{channel,availability,reason,selectable}]} |  | GEN | n | P7 |  | T-EVT-33 | Availability incl. not_configured |
| `POST /api/v1/notification-channels/{channel}/test` | notification.read | self | {} (P9 web_push: {subscription_id?}) | 202 {delivery_id} | channel_unavailable, no_verified_destination | NTEST | y notify.test | P7 |  | T-EVT-32, T-EVT-33 | Test to self only; web_push test is PROVIDER-DEPENDENT(P9) |
| `GET /api/v1/notification-deliveries` | notification.manage \| notification.read (self) | C | ?event_id,channel,state[],from,to,cursor | {items[DeliveryV1{attempts[]}]} | range_too_large | W60 | n | P7 |  | T-EVT-44 | Delivery log, masked; own rows without manage |
| `POST /api/v1/notification-deliveries/{delivery_id}/retry` | notification.manage | C | {} | 202 | not_retryable, event_closed | W10 | y notify.retry | P7 |  | T-EVT-44 | Retry failed or dead |
| `GET,POST /api/v1/notification-rules` | notification.manage | C+ | [I] NotificationRuleV1{targets,steps,recipients} | {items} \| 201 NotificationRuleV1 | rule_limit, channel_unavailable, invalid_reference, rule_out_of_scope | W30 | y notify.rule_created | P7 |  | T-EVT-39, T-SEC-06 | List; create full rule document; all_targets or multi-site targets need scope all; targets outside scope hidden |
| `POST /api/v1/notification-rules/preview` | notification.manage | C+ | {rule\|rule_id,sample{camera_id,event_type,severity,at}} | {matched,recipients[{membership_id,channel,decision,reason}]} | invalid_reference, rule_out_of_scope | W30 | n | P7 |  | T-EVT-39 | Dry run: who and why |
| `GET,PUT,DELETE /api/v1/notification-rules/{rule_id}` | notification.manage | C+ | [M] NotificationRuleV1 | NotificationRuleV1 \| 204 | channel_unavailable, invalid_reference, rule_out_of_scope, stale_version | W30 | y notify.rule_updated / deleted | P7 |  | T-EVT-39, T-SEC-06 | Read, replace, delete |
| `GET,PUT /api/v1/notification-settings` | notification.manage | S | [M] ?site_id; body | NotificationSettingsV1 | channel_unavailable, stale_version | W30 | y notify.settings_changed | P7 |  | T-EVT-38 | Tenant (scope all) or site settings and caps |
| `GET /api/v1/notifications` | notification.read | self | ?unread&severity&cursor | {items,unread_count} |  | GEN | n | P7 | ● | T-EVT-30, T-EVT-31 | Own inbox |
| `POST /api/v1/notifications/read` | notification.read | self | {ids[]\|before} | 204 |  | W60 | n | P7 | ● | T-EVT-30 | Mark read |
| `GET /api/v1/notifications/{notification_id}` | notification.read | self | - | NotificationV1{event_id?,camera_id?,href} |  | GEN | n | P7 |  | T-FE-24, T-FE-26 | One item for the /n/[id] landing used by e-mail links (added) |
| `GET /api/v1/push/config` | notification.read | T | - | {vapid_public_key\|null,kid,available} |  | GEN | n | P9 |  | T-EVT-34 | PROVIDER-DEPENDENT(P9): VAPID key and availability |
| `POST /api/v1/push/receipts` | @public | pub | {token,kind:displayed\|clicked} | 204 always |  | PUB | n | P9 |  | T-EVT-36 | PROVIDER-DEPENDENT(P9): service worker receipt (sends X-AIV-Request) |
| `GET,POST /api/v1/push/subscriptions` | notification.read | self | {endpoint,keys{p256dh,auth},ua_label,kid} | {items[{id,ua_label,status,last_ok_at}]} \| 201 {id} | subscription_limit, endpoint_host_not_allowed, channel_unavailable | PUSH | y push.subscribed | P9 |  | T-EVT-35, T-FE-26 | PROVIDER-DEPENDENT(P9): own push devices |
| `DELETE /api/v1/push/subscriptions/{subscription_id}` | notification.read | self | - | 204 |  | PUSH | y push.unsubscribed | P9 |  | T-EVT-35 | PROVIDER-DEPENDENT(P9): remove device |

### onboarding (3)

Design: [CUSTOMER_LIFECYCLE.md](CUSTOMER_LIFECYCLE.md).

| Operation | Permission | Own | Request | Response | Errors | Rate | Audit | Phase | Core | Tests | Summary |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `PATCH /api/v1/onboarding` | edge.pair | S | {dismissed?,skip?[],unskip?[],site_id?} | as GET /onboarding/state | invalid_reference, step_not_skippable | W30 | y onboarding.updated | P3 | ● | T-FE-09 | Store dismissed, skipped, active site |
| `GET /api/v1/onboarding/state` | site.read | S | ?site_id | {as_of,site_id,current,steps[{key,status,block_code,checked_at,ref,counts}],dismissed_at} |  | GEN | n | P2 | ● | T-SAAS-07, T-FE-09 | Steps computed from data |
| `GET /api/v1/overview` | camera.read | C | ?site_id | {as_of,sites,edges\|null,recorders\|null,cameras{by_status},ai,events,storage\|null,usage\|null} |  | GEN | n | P5 |  | T-FE-04, T-SEC-06 | Derived counts; null = outside scope |

### public (4)

Design: [CUSTOMER_LIFECYCLE.md](CUSTOMER_LIFECYCLE.md).

| Operation | Permission | Own | Request | Response | Errors | Rate | Audit | Phase | Core | Tests | Summary |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `POST /api/v1/client-reports` | @public | pub | {kind:error\|vital\|csp,app,build,route_template,code?,message<=300,metric?} <=8 KiB | 202 | payload_too_large, unsupported_media_type | PUB | n | P8 |  | T-FE-42, T-SEC-29 | Browser errors, vitals and CSP reports (one sink); header-only CSRF exemption: application/reports+json, never reads the session, insert-only |
| `GET /api/v1/legal/documents` | @public | pub | ?locale&kind | {items[{id,kind,version,sha256,url}]} |  | PUB | n | P2 | ● | T-SEC-46 | Published legal and consent texts |
| `GET /api/v1/public/config` | @public | pub | - | {signup_enabled,email_verification,banner,locales[],terms_version,privacy_version,support_email,build} | unavailable | PUB | n | P2 | ● | T-FE-08 | Pre-login app configuration |
| `GET /api/v1/regions` | @public | pub | ?country=ISO2 | {default,items[{key,display_name}],signup_status:allowed\|review\|blocked} |  | PUB | n | P2 | ● | T-SEC-42 | Signup regions and country status |

### realtime (1)

Design: [EVENT_AND_NOTIFICATION_DESIGN.md](EVENT_AND_NOTIFICATION_DESIGN.md).

| Operation | Permission | Own | Request | Response | Errors | Rate | Audit | Phase | Core | Tests | Summary |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `GET /api/v1/realtime/stream` | @session | C | Last-Event-ID? | text/event-stream | too_many_streams | SSE | n | P2 | ● | T-FE-05, T-FE-43, T-EVT-31 | SSE invalidation hints, filtered per frame |

### recorders (13)

Design: [RECORDER_COMPATIBILITY.md](RECORDER_COMPATIBILITY.md).

| Operation | Permission | Own | Request | Response | Errors | Rate | Audit | Phase | Core | Tests | Summary |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `GET /api/v1/compatibility` | recorder.read | T | ?manufacturer&model&cursor | {items[{manufacturer,model,firmware,tested_status,validation_level,tested_at,limitations[]}]} |  | GEN | n | P5 |  | T-EDGE-47 | Published registry |
| `GET /api/v1/recorders` | recorder.read | S | ?site_id&edge_id&state&cursor | {items[RecorderOut{reported_state,credential_status,compat}]} |  | GEN | n | P3 | ● | T-EDGE-60 | List |
| `POST /api/v1/recorders` | recorder.manage | S | [I] {edge_id,name,host(IPv4),http_port?,rtsp_port?,https?,adapter?,template?,address_mode?} | 201 {recorder_id,probe_command_id} | entitlement_exceeded, invalid_host, invalid_reference, edge_offline | W30 | y recorder.created | P5 |  | T-EDGE-02, T-EDGE-60 | Add manually; edge probes |
| `GET /api/v1/recorders/{recorder_id}` | recorder.read | S | - | RecorderOut + ETag |  | GEN | n | P3 | ● | T-EDGE-63 | Detail with compat match |
| `PATCH,DELETE /api/v1/recorders/{recorder_id}` | recorder.manage | S | [M] {name?,host?,ports?,adapter?,template?,address_mode?,session_budget?,enabled?} | RecorderOut{credential_status} \| 204 | stale_version, invalid_host | W30 | y recorder.updated / removed | P5 |  | T-EDGE-06 | Edit (host change re-identifies) or remove |
| `POST /api/v1/recorders/{recorder_id}/address/confirm` | recorder.manage | S | {accept} | {host} | no_pending_address | W30 | y recorder.address_confirmed | P5 |  | T-EDGE-05 | Accept or reject pending address |
| `GET /api/v1/recorders/{recorder_id}/channels` | recorder.read | S | - | {items[{channel_key,number,name,profiles,support,registered,camera_id?,policy}]} |  | GEN | n | P3 | ● | T-EDGE-45 | Enumerated channels and policy mirror |
| `POST /api/v1/recorders/{recorder_id}/channels/register` | camera.manage | S | [I] {channels[{channel_key,profile,name}]} | 201 {cameras[{channel_key,camera_id}]} | entitlement_exceeded, invalid_reference | W30 | y camera.registered | P3 | ● | T-EDGE-60 | Create cameras, forwarding off |
| `POST /api/v1/recorders/{recorder_id}/compat-report` | recorder.manage | S | [I] {} | 202 {command_id}; result in edge diagnostics kind=compat | edge_offline | CMD | y recorder.compat_report | P5 |  | T-EDGE-49 | Build redacted unsupported-model report |
| `PUT /api/v1/recorders/{recorder_id}/credentials` | recorder.credentials | S | [R] {v:1,kid,epk,iv,ct,version} | 202 {version,status:pending_delivery,command_id} | stale_credential_version, plaintext_rejected, edge_offline, reauth_required | CRED | y recorder.credentials_set (no values) | P5 |  | T-EDGE-27, T-SEC-12 | Relay sealed candidate credential |
| `POST /api/v1/recorders/{recorder_id}/reassign` | recorder.manage + edge.manage | S | [R] {edge_id} | 202 {credential_status:superseded,streams_epoch_bumped} | same_edge, edge_revoked, invalid_reference, reauth_required | SENS | y recorder.reassigned {from,to} | P5 |  | T-EDGE-41 | Move to other edge of same site |
| `POST /api/v1/recorders/{recorder_id}/relocate` | recorder.manage | S | [I] {} | 202 {command_id} | edge_offline | CMD | y recorder.relocate_requested | P5 |  | T-EDGE-05 | Search for moved recorder |
| `POST /api/v1/recorders/{recorder_id}/{test\|enumerate\|retry-auth}` | recorder.manage | S | [I] {} | 202 {command_id} | edge_offline, auth_circuit_open | CMD | y recorder.command_issued | P3 | ● | T-EDGE-43, T-EDGE-45 | Probe, list channels, reset auth circuit under cap |

### recording (12)

Design: [RECORDING_ARCHITECTURE.md](RECORDING_ARCHITECTURE.md).

| Operation | Permission | Own | Request | Response | Errors | Rate | Audit | Phase | Core | Tests | Summary |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `POST /api/v1/cameras/{camera_id}/playback-sessions` | recording.play | C | {start,end} | 201 {id,playlist_url,expires_at(4 h),spans} | no_recording, entitlement_exceeded, range_too_large | W60 | y recording.playback_started | P10 |  | T-MEDIA-37, T-MEDIA-38 | Open window <= 2 h |
| `GET,PUT /api/v1/cameras/{camera_id}/recording` | recording.read \| recording.manage | C | [M] {enabled,schedule_id,retention_days?,over_quota_policy,consent_id?,ack_estimate_gb?} | {config,status,reason,effective_retention_days,limited_by,estimate} + ETag | entitlement_exceeded, consent_required, forwarding_disabled, estimate_changed, unsupported_codec, stale_version | W30 | y recording.config_changed | P10 |  | T-MEDIA-27, T-MEDIA-28 | Config, status, retention, estimate |
| `DELETE /api/v1/cameras/{camera_id}/recordings` | recording.delete | C | [R] {from,to,confirm_count} | 202 {segments,bytes} | count_changed, reauth_required | SENS | y recording.range_deleted | P10 |  | T-MEDIA-36 | Delete range (async) |
| `POST /api/v1/cameras/{camera_id}/recordings/clips` | evidence.capture + recording.play | C | [I] {start,duration_s,title?} | 202 {clip_id} | no_recording | SENS | y evidence.clip_requested | P10 |  | T-MEDIA-26 | Save clip <= 300 s |
| `GET /api/v1/cameras/{camera_id}/recordings/days` | recording.read | C | ?month=YYYY-MM | {days[{day,recorded_s,expected_s,gaps}]} |  | GEN | n | P10 |  | T-MEDIA-35 | Calendar coverage |
| `GET /api/v1/cameras/{camera_id}/recordings/timeline` | recording.read | C | ?from&to(<=24 h)&max_segments<=2000 | {as_of,tz,retention_from,clock_source,spans[],gaps[{reason}],events[],truncated} | range_too_large | W60 | n | P10 |  | T-MEDIA-37, T-FE-29 | Spans, gaps, event markers |
| `DELETE /api/v1/playback-sessions/{playback_id}` | recording.play (creator) | C | - | 204 |  | GEN | n | P10 |  | T-MEDIA-38 | End playback |
| `GET /api/v1/playback-sessions/{playback_id}/index.m3u8` | recording.play (creator) | C | - | application/vnd.apple.mpegurl | session_ended | PLAY | n | P10 |  | T-MEDIA-37 | VOD playlist, relative URIs |
| `GET /api/v1/playback-sessions/{playback_id}/seg/{segment_id}.mp4` | recording.play (creator) | C | Range? | 302 \| 206 | session_ended | PLAY | n (bytes metered) | P10 |  | T-MEDIA-38, T-MEDIA-48 | Recheck, then 302 to 60 s URL (fs: Range) |
| `POST /api/v1/recording/estimate` | recording.read | C+ | {items[{camera_id?,kbps?,hours_per_day,retention_days}]} | {items[],total_gb,quota_gb,used_gb,fits} | invalid_reference | W60 | n | P10 |  | T-MEDIA-33 | Storage estimate |
| `GET /api/v1/recording/status` | recording.read | C | ?site_id&status&cursor | {items[{camera_id,status,reason,last_segment_end,backlog_s,coverage_24h_pct}]} |  | GEN | n | P10 |  | T-MEDIA-35 | Recording health list |
| `GET /api/v1/recordings/search` | recording.read + event.read | C | ?from&to&camera_id[]&module&severity&has_recording&cursor | {items[{event,has_recording,playback{camera_id,at}}]} | range_too_large | W60 | n | P10 |  | T-MEDIA-39 | Events with recording coverage |

### reports (1)

Design: [EVENT_AND_NOTIFICATION_DESIGN.md](EVENT_AND_NOTIFICATION_DESIGN.md).

| Operation | Permission | Own | Request | Response | Errors | Rate | Audit | Phase | Core | Tests | Summary |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `GET /api/v1/reports/{report_key}` | report.read (usage: usage.read) | C | ?from&to(<=92 d)&site_id[]&camera_id[]&bucket | {definition,rows,coverage,generated_at} | range_too_large | W30 | n | P7 |  | T-EVT-46, T-EVT-47 | events_summary, camera_uptime, ai_activity, usage |

### schedules (2)

Design: [RECORDER_COMPATIBILITY.md](RECORDER_COMPATIBILITY.md).

| Operation | Permission | Own | Request | Response | Errors | Rate | Audit | Phase | Core | Tests | Summary |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `GET,POST /api/v1/schedules` | camera.read \| camera.manage | S | [I] {name,site_id?,spec} | {items[{id,spec,next_changes[3],used_by}]} \| 201 | schedule_invalid, invalid_reference, schedule_out_of_scope | W60 | y schedule.created | P5 |  | T-EVT-13, T-SEC-06 | List; create ScheduleV1; site_id NULL needs scope all; used_by outside scope is null |
| `GET,PUT,DELETE /api/v1/schedules/{schedule_id}` | camera.read \| camera.manage | S | [M] {name,spec} | ScheduleOut \| 204 | schedule_invalid, schedule_in_use, schedule_out_of_scope, invalid_reference, stale_version | W60 | y schedule.updated / deleted | P5 |  | T-EVT-13, T-SEC-06 | Read, replace, delete; writes need every reference in scope (D-228) |

### sites (3)

Design: [MULTI_TENANT_ARCHITECTURE.md](MULTI_TENANT_ARCHITECTURE.md).

| Operation | Permission | Own | Request | Response | Errors | Rate | Audit | Phase | Core | Tests | Summary |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `GET,POST /api/v1/sites` | site.read \| site.create | S | [I] {name,code,address,timezone,company_id?,country?,subdivision?} | {items} \| 201 SiteOut | entitlement_exceeded, invalid_reference, name_taken | GEN | y site.created | P2 | ● | T-SAAS-12, T-FE-10 | List; create in default company (country prefilled from tenant) |
| `GET,PATCH,DELETE /api/v1/sites/{site_id}` | site.read \| site.update \| site.delete | S | [M; R on DELETE] {name?,address?,timezone?,contacts?,country?,subdivision?} | SiteOut + ETag \| 204 | stale_version, site_in_use, reauth_required | GEN | y site.updated / site.deleted | P2 | ● | T-FE-10 | Detail, edit, delete when empty |
| `GET,PUT /api/v1/sites/{site_id}/privacy-profile` | site.read \| site.update | S | [M] {purposes[],lawful_basis,notice_posted_on?,dpia_ref?,worker_area,public_area} | profile + warnings[] | stale_version | GEN | y privacy.profile_changed | P8 |  | T-SEC-45 | Site privacy profile |

### support (9)

Design: [CUSTOMER_LIFECYCLE.md](CUSTOMER_LIFECYCLE.md).

| Operation | Permission | Own | Request | Response | Errors | Rate | Audit | Phase | Core | Tests | Summary |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `GET,POST /api/v1/support-grants` | support_grant.manage | C+ | [I,R] {ticket_id,scope_live,scope_evidence,camera_ids[1..16],evidence_from?,evidence_to?,minutes} | {items} \| 201 GrantOut(approved,starts_at,expires_at) | ticket_closed, invalid_reference, consent_required, reauth_required | SENS | y support.grant_created (both) | P8 |  | T-SAAS-32, T-SEC-28 | List; CA creates an approved grant (no offered state); cross_border derived server-side, 409 consent_required opens the consent prompt |
| `GET /api/v1/support-grants/{grant_id}` | support_grant.manage | T | - | GrantOut |  | GEN | n | P8 |  | T-SAAS-32 | Grant detail |
| `GET /api/v1/support-grants/{grant_id}/access-log` | support_grant.manage | T | - | {items[{at,admin_ref,kind,camera_id,started_at,ended_at}]} |  | GEN | n | P8 |  | T-SAAS-32 | Every support open |
| `POST /api/v1/support-grants/{grant_id}/approve` | support_grant.manage | C+ | [R] {camera_ids[],minutes,scope_live,scope_evidence} | GrantOut(approved,starts_at,expires_at) | expired, scope_widened, consent_required, reauth_required | SENS | y support.grant_approved (both) | P8 |  | T-SAAS-32, T-SEC-28 | Approve an admin request; narrowing only; cross_border derived server-side |
| `POST /api/v1/support-grants/{grant_id}/{deny\|revoke}` | support_grant.manage | T | {reason?} | GrantOut (+ media_ack on revoke) | invalid_transition | W60 | y support.grant_denied / revoked (both) | P8 |  | T-SAAS-33 | Deny or revoke; kick <= 5 s [x-profile protect] |
| `GET,POST /api/v1/support-tickets` | support_ticket.create \| support_ticket.read_all | C+ | [I] {category,priority,subject,body,site_id?,refs?[{kind,id}]} | {items} \| 201 {ticket_id,ref,status} | invalid_reference | TKT | y support.ticket_created | P7 |  | T-SAAS-30, T-FE-35 | List own (all with read_all); create |
| `GET /api/v1/support-tickets/{ticket_id}` | support_ticket.create (own) \| read_all | T | - | {ticket,messages[],grants[]} |  | GEN | n | P7 |  | T-SAAS-31 | Ticket with public messages |
| `POST /api/v1/support-tickets/{ticket_id}/messages` | support_ticket.create | C+ | [I] {body,refs?[{kind,id}]} | 201 MessageOut | ticket_closed, invalid_reference | TKT | y support.ticket_message, support.ref_shared | P7 |  | T-SAAS-31 | Reply; refs share objects with support |
| `POST /api/v1/support-tickets/{ticket_id}/status` | support_ticket.create | T | {action:resolve\|close\|reopen} | TicketOut | invalid_transition | GEN | y support.ticket_status | P7 |  | T-SAAS-30 | Resolve, close, reopen <= 14 d |

### system (1)

Design: [OBSERVABILITY_AND_DISASTER_RECOVERY.md](OBSERVABILITY_AND_DISASTER_RECOVERY.md).

| Operation | Permission | Own | Request | Response | Errors | Rate | Audit | Phase | Core | Tests | Summary |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `GET /{healthz\|readyz\|metrics}` | loopback or private bind | O | - | 200 \| 503 {checks}; text metrics without tenant labels | unavailable | none | n | P1 | ● | T-SEC-37, T-SEC-48 | Every app: process, dependencies, Prometheus; never routed by Caddy |

### usage (3)

Design: [SUBSCRIPTION_AND_USAGE_DESIGN.md](SUBSCRIPTION_AND_USAGE_DESIGN.md).

| Operation | Permission | Own | Request | Response | Errors | Rate | Audit | Phase | Core | Tests | Summary |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `GET,PUT /api/v1/usage/alert-settings` | usage.read \| subscription.manage | T | [M] {thresholds[1..5],membership_ids[]} | same | invalid_reference, stale_version | GEN | y usage.alerts_updated | P5 |  | T-SAAS-26 | Thresholds and recipients |
| `GET /api/v1/usage/metrics` | usage.read | T | ?meter&from&to(<=400 d)&group=tenant\|site\|camera | {items[{day,dim_id,qty,peak,unit}]} | range_too_large | W60 | n | P5 |  | T-SAAS-27, T-SAAS-28 | Daily series (CSV through /exports) |
| `GET /api/v1/usage/summary` | usage.read | T | - | {as_of,period,meters[{key,unit,value\|null,limit,percent,policy}]} |  | GEN | n | P5 |  | T-SAAS-27 | Period use vs limits |

### users (10)

Design: [MULTI_TENANT_ARCHITECTURE.md](MULTI_TENANT_ARCHITECTURE.md).

| Operation | Permission | Own | Request | Response | Errors | Rate | Audit | Phase | Core | Tests | Summary |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `GET,POST /api/v1/invitations` | user.read \| user.manage | T | [I,R] {email,role_key\|custom_role_id,scope} | {items} \| 201 {invitation_id,expires_at} | entitlement_exceeded, already_member, scope_incompatible, invalid_reference, reauth_required | SENS | y user.invited | P2 |  | T-SAAS-10, T-FE-31 | List; invite with role and scope; a company_admin invite notifies all other company admins |
| `DELETE /api/v1/invitations/{invitation_id}` | user.manage | T | - | 204 | invalid_transition | W60 | y user.invite_revoked | P2 |  | T-SAAS-10 | Revoke invitation |
| `POST /api/v1/invitations/{invitation_id}/resend` | user.manage | T | [R] - | 202 | invalid_transition, reauth_required | SENS | y user.invite_resent | P2 |  | T-SAAS-10 | Resend (max 3/day) |
| `GET /api/v1/roles` | role.read | T | - | {builtin[],custom[],delegable[]} |  | GEN | n | P2 |  | T-SAAS-11 | Built-in and custom roles, delegable set |
| `POST /api/v1/roles` | role.manage | T | [I,R] {name,description,permissions[]} | 201 RoleOut | entitlement_exceeded, not_delegable, name_taken, reauth_required | W30 | y role.created | P8 |  | T-SAAS-11 | Create custom role |
| `PATCH,DELETE /api/v1/roles/{role_id}` | role.manage | T | [M,R] {name?,description?,permissions?} | RoleOut + media_ack \| 204 | not_delegable, role_in_use, scope_incompatible, stale_version, reauth_required | W30 | y role.updated / deleted | P8 |  | T-SAAS-11 | Edit or delete; rotates member sessions |
| `GET /api/v1/users` | user.read | T | ?status&role&cursor | {items[{membership_id,name,email,role,scope{mode,counts},status,last_seen_at}]} |  | GEN | n | P2 |  | T-SAAS-02 | Members with role and scope summary |
| `GET,PATCH,DELETE /api/v1/users/{membership_id}` | user.read \| user.manage | T | [M,R] {role_key?\|custom_role_id?,status?} | MemberOut + media_ack \| 200 {media_ack} | last_admin, own_role, scope_incompatible, stale_version, reauth_required | W60 | y user.role_changed / disabled / removed | P2 | ● | T-SAAS-10, T-SEC-07 | Detail, role or status change, remove; kicks viewers [x-profile: disable and DELETE protect] |
| `GET /api/v1/users/{membership_id}/effective-access` | user.read | T | - | {permissions[],mode,sites[],cameras[]} |  | GEN | n | P5 |  | T-SAAS-10 | Resolved permissions and cameras |
| `GET,PUT /api/v1/users/{membership_id}/scope` | user.read \| user.manage | T | [M,R] {mode:all\|sites\|cameras,site_ids[],camera_ids[],group_ids[]} | {mode,sites,cameras,groups,resolved_camera_count,media_ack} | scope_too_large, scope_incompatible, invalid_reference, stale_version, reauth_required | W60 | y user.scope_changed (ids added, removed) | P2 | ● | T-SAAS-10, T-SEC-07 | Read or replace scope (cameras mode enabled P5) [x-profile: narrowing protect] |

### webhooks (2)

Design: [SUBSCRIPTION_AND_USAGE_DESIGN.md](SUBSCRIPTION_AND_USAGE_DESIGN.md).

| Operation | Permission | Own | Request | Response | Errors | Rate | Audit | Phase | Core | Tests | Summary |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `POST /api/v1/webhooks/billing/{provider}` | @public (signature) | pub | raw <=256 KiB, 5 min tolerance | 200 after inbox commit | bad_signature, not_found | HOOK | y billing.event_applied | P10 |  | T-SAAS-24 | Verify raw body, inbox, re-fetch before apply |
| `GET,POST /hooks/v1/notify/{provider_key}` | @public (signature) | pub | raw <=256 KiB | 200 | bad_signature, not_found | HOOK | y security.bad_callback (bad signature only) | P10 |  | T-EVT-43 | Provider challenge and delivery callbacks |

## E. Coverage gaps fixed during consolidation

- Page /n/[id] (push landing) had no read endpoint: added GET /api/v1/notifications/{notification_id}.
- Page /settings/profile LeaveCompany had no endpoint: added DELETE /api/v1/me/memberships/{membership_id} with last_admin guard and step-up.
- Tenant MFA had no way to regenerate recovery codes: added POST /api/v1/auth/mfa/recovery-codes; admin equivalent is a variant of /admin/v1/auth/totp/recovery-codes.
- Admin /me/security had no password change: added POST /admin/v1/auth/password/change.
- billing_email had to be verified before any mail (D-052) but no endpoint existed: added POST /api/v1/billing-account/verify and page /verify-billing-email.
- Mailed-link pages were missing: /account-recovery, /account-recovery/cancel, /email-change/confirm, /email-change/revert.
- A cameras-mode member with camera.reconnect could not read the command result because edge.read is hidden: added GET /api/v1/cameras/{camera_id}/commands/{command_id}.
- /edge/pair (P3 core) shows installer sha256 but GET /edge-installer was P8: moved to P3 core with a config-driven pilot entry; P8 reads catalog.edge_releases.
- Compat test runs and edge releases referenced an upload id without an upload API: added POST /admin/v1/uploads and PUT /admin/v1/uploads/{token} (fs provider).
- platform.legal_documents had no publish path: added GET,POST /admin/v1/legal-documents and /publish (P8; P2 seeds by CLI).
- Admin /ai ModelVersions tab had approve but no list: added GET /admin/v1/ai-model-versions, and a block action.
- Issuer key rotation (90 d) would make the RevocationNotice key pinned at pairing stale: added frozen GET /edge/v1/jwks, returned as JWS chained from a pinned key (P8).
- Export claim by the media agent had no failure path: added exports/{export_id}/fail.
- /admin/v1/data-requests was named in D-218 without a schema: shape defined as read-only view of exports, closures and purges.
- Pages added so existing APIs are reachable: customer /exports and /settings/schedules; admin /edge-releases, /notification-providers, /recoveries; tabs for consents, security policy, privacy profile, access log, capacity, dunning, costs, backups, keys, correlation, retention caps, jurisdictions.
- Event consent (P6 core) had no page before /settings/data (P8): ConsentDialog on /cameras/[id]/ai and /ai, plus consents tab in /settings/company.
- GET /admin/v1/support-grants/{grant_id}, GET /admin/v1/invoices/{invoice_id}, GET /api/v1/support-grants/{grant_id} and GET /api/v1/users/{membership_id} added where pages showed a detail view over a list-only API.
- Edge-local Setup API listed only 5 of its paths; pairing, discovery, recorder, credential, channel, stream-test, log and unpair paths are now listed in B5.
- GET /admin/v1/service-accounts list, create and disable were only 'CRUD' in the baseline; now explicit (P4) because media agents and AI workers need accounts before P8 rotation.
- recording.status SSE topic added for P10 pages.

## F. Gap rows for brief section 24 (7)

#### API-B24.01: Per-endpoint spec: method, schemas, auth, authz, ownership, errors, limits, audit, tests

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P1 core tool; frozen per phase (● core gate of this phase)
- **Capability status:** PLANNED(P1)
- **Gap:** API list lacked rate limit, audit, ownership, core flag and test columns; billing and admin areas thin.
- **Solution:** contracts/api_catalogue.yaml is the only source: method, path, request, response, x-permission, own, rl, audit key, x-core, x-reauth, x-profile, x-secret-response, tests; OpenAPI per app generated; drift test against DDL.
- **Where (components, DB, API, UI):** contracts, codegen; no table; openapi/{tenant,platform}.json, all 4 prefixes; docs/API_SPECIFICATION.md
- **Acceptance tests:** T-FE-01, test_api_catalogue_drift, T-SEC-17
- **External dependencies and risk:** None; catalogue drift caught by drift and WP-path tests

#### API-B24.02: Authentication, authorization and tenant ownership per API surface

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P1-P2 core (● core gate of this phase)
- **Capability status:** PLANNED(P2)
- **Gap:** Auth schemes existed; no ownership codes, check order or ban on tenant_id in bodies.
- **Solution:** Prefixes /api, /edge, /internal, /admin each own app, DB role, host and scheme; ownership codes (T, S, C, C+, R, D, N, W, P, G); check order ends in byte-identical 404 for foreign or out-of-scope ids; no tenant_id in requests.
- **Where (components, DB, API, UI):** apps api, internal, platform; RLS context; all routes; api-client
- **Acceptance tests:** T-SEC-05, T-SEC-06, ISO-02, ISO-03, ISO-04, ISO-05
- **External dependencies and risk:** None; a missed scope check is an existence oracle (RK-04)

#### API-B24.03: Validation, error codes, idempotency, concurrency and paging

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P1 core; P2 idempotency (● core gate of this phase)
- **Capability status:** PLANNED(P1)
- **Gap:** Codes existed without enum, UI map, secret-safe idempotency or cursor binding.
- **Solution:** RFC 9457 with codes from contracts/errors.py, extra fields forbidden; Idempotency-Key stored 24 h, x-secret-response keeps only status and id (409 already_used); If-Match row_version (412, 428); HMAC cursor bound to filter.
- **Where (components, DB, API, UI):** contracts/errors.py, http layer; app.idempotency_keys, platform.idempotency_keys; all routes; mapApiError
- **Acceptance tests:** T-FE-44, T-SEC-57
- **External dependencies and risk:** None; new code without UI mapping fails the build

#### API-B24.04: Customer onboarding, tenancy and user APIs

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P2 core; P3 onboarding page; invitations full (● core gate of this phase)
- **Capability status:** PLANNED(P2)
- **Gap:** Register took a password; no region, legal documents, onboarding state or scope APIs.
- **Solution:** POST /auth/register (no password) and /register/complete; GET /regions, /legal/documents; GET /onboarding/state computed from data with block codes; /sites, /users/{id}/scope, /invitations [R], /consents; uniform 202 responses.
- **Where (components, DB, API, UI):** modules identity, tenancy, onboarding; registration_requests, tenants, sites, memberships; /api/v1/auth/*, /onboarding/*, /sites, /users; /register
- **Acceptance tests:** T-SAAS-04, T-SAAS-05, T-SAAS-07, T-SEC-53
- **External dependencies and risk:** SMTP for real mail; account pre-hijacking (password only at completion)

#### API-B24.05: Edge pairing, recorder, camera and streaming APIs

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P3-P4 core; P5 completion (● core gate of this phase)
- **Capability status:** PLANNED(P3)
- **Gap:** Pairing and live existed; command, relocation, scope-filtered camera and media-node APIs missing.
- **Solution:** Pairing codes and confirm (secret once), /edge/v1/pairing/{start,prove,poll}, oauth/token, ws, desired; /recorders and /cameras (DELETE core) with AccessScope; viewer-sessions create/renew/delete; internal media sync and status.
- **Where (components, DB, API, UI):** modules edge, gateway, recorders, cameras, live; app.edge_*, recorders, camera_channels, viewer_sessions; /api/v1, /edge/v1, /internal/v1/media/*
- **Acceptance tests:** T-EDGE-21, T-EDGE-63, T-MEDIA-06, T-MEDIA-14, T-EVT-09
- **External dependencies and risk:** Real recorders for L2; edge protocol N and N-1 compatibility (golden transcripts)

#### API-B24.06: AI, events, evidence and notification APIs incl. internal worker APIs

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P6 core; P7 core list and inbox; P7 completion (● core gate of this phase)
- **Capability status:** PLANNED(P6)
- **Gap:** Single config API; no layout save, lease fencing, evidence slots or export kinds.
- **Solution:** /ai/modules, PUT /cameras/{id}/ai-layout (If-Match, atomic, revision); internal ai leases claim, renew, release, events (fence rule), runtime, frames; /internal/v1/evidence/slots; /events, /evidence/*, /exports, /notifications.
- **Where (components, DB, API, UI):** modules ai, events, evidence, notifications, exports; app.ai_*, events, snapshots, export_jobs; /api/v1, /internal/v1/ai/*; /ai, /events
- **Acceptance tests:** T-AI-01, T-AI-09, T-AI-31, T-EVT-17, T-MEDIA-44
- **External dependencies and risk:** None; stale-fence events after a partition are rejected (T-AI-45)

#### API-B24.07: Subscription, usage and Super Admin APIs

- **Status in first plan:** PARTIALLY COVERED
- **Phase:** P2 core (admin auth, tenants, suspend); P5-P8 (● core gate of this phase)
- **Capability status:** PLANNED(P2)
- **Gap:** Plans and tenants only; changes, invoices, usage, costs, capacity, system and admin activation missing.
- **Solution:** /subscription, /plans, /entitlements, /subscription/changes(/preview), /invoices, /payments, /usage/*; /admin/v1 tenants, plans, subscription-changes, invoices, usage, costs, media-nodes, capacity, system/*, admin activation.
- **Where (components, DB, API, UI):** modules billing, usage; platform app; billing.*, platform.*; /api/v1 billing routes, /admin/v1/*; /billing, admin app
- **Acceptance tests:** T-SAAS-13, T-SAAS-15, T-SAAS-29, T-SEC-54, T-FE-37
- **External dependencies and risk:** Payment provider (P10); admin reading private columns (column allowlist)

## Decisions referenced in this document

Full text from the decision log, which is authoritative.

- **D-001 Precedence** (P0): Order: owner brief B, lead rulings L1-L17, this log, area annexes, critic section 6, earlier designs, research, original plan. Where an annex, table, endpoint list or test text differs from this log, this log wins; use the alias list. *Why:* One source of truth for the merge. *Replaces:* All area decision lists as separate authorities.
- **D-004 Gates** (P0): Every phase has Gn-core and Gn-full. Core/full membership of operations, pages, migrations, test rows and WPs comes only from contracts/api_catalogue.yaml (x-core) and docs/delivery/gates.yaml; phase lists, matrix and WP columns are generated, and a repo test fails on mismatch. M1-SIM = G0-core..G7-core + row M1-SIM. G8-core is a safety regression before close-out. The brief section 28 milestone is claimed only by M1-REAL (G9-core). No completion package starts while a core package is ready. Isolation, revocation, TLS, secret handling, step-up re-auth and truthful status are always core. *Why:* Live video first without dropping phases (L5). *Replaces:* Closes scale-C5; from scale-D8; replaces single gate per phase and 'M1 = all core gates'.
- **D-009 Contracts package** (P1): aivision_contracts is the only home of ids, enums, errors, permissions, entitlement keys, timings, envelopes, tickets, schedule and geometry with shared vectors. Freeze at P1; DDL and OpenAPI freeze per phase. *Why:* Two incompatible wire protocols existed (critic B3, M23). *Replaces:* Any wire model in other packages.
- **D-049 CSRF exemptions** (P8, P10): Two exemptions only: billing webhooks (P10, full: /api/v1/webhooks/billing/*, signature over raw body, unique event id inbox, re-fetch before applying) and /api/v1/client-reports (header-only, never reads the session, insert-only); asserted by test (T-SEC-04). *Why:* Duplicates and unordered delivery are normal. *Replaces:* Closes saas-C10; from saas-D14.
- **D-052 Billing contact mail** (P7): Mail to non-members is allowed only to a verified billing_email and only for billing documents. *Why:* Keeps M6 intent. *Replaces:* Closes saas-C7; from saas-D25; narrow exception to M6.
- **D-058 Entitlement enforcement** (P2): Checked on create, enable, invite, accept, confirm and export only; never on reconnect, heartbeat, ticket renewal, event ingest or clip upload. Over limit: keep running, block new, 409 entitlement_exceeded. *Why:* Billing must not break running video. *Replaces:* none (kept).
- **D-068 Export execution** (P7 (recording_range P10)): All export kinds (csv, jsonl, evidence_bundle, tenant_data; recording_range in P10) run in the backend worker: streaming stdlib zipfile from ObjectStore, every object re-hashed; manifest built from DB rows and audited hashes and signed by the worker with the manifest key purpose (ES256 JWS). The media agent has no export role. fmp4.py is pure Python, shared via contracts. No PyAV in backend. *Why:* One export path; manifest built from DB rows. *Replaces:* Closes media-C9; from media-D17, secops-D8; replaces Ed25519 signature and agent-built bundles.
- **D-155 Evidence integrity** (P6-P8): Evidence slots are issued after capture: POST /internal/v1/evidence/slots {lease_token,purpose,variant,size,sha256} returns one PUT with x-amz-checksum-sha256, exact Content-Length and If-None-Match:* at the final key; complete requires the store checksum = declared sha256 (integrity ok at write); fs provider does exclusive create plus hash. Export re-hashes every object; 1 % daily re-hash; mismatch alerts. Providers without conditional PUT + checksum fail the ObjectStore contract suite. No legal-admissibility claim. *Why:* Brief B 16. *Replaces:* from secops-D8; replaces self-declared integrity and reusable presigned PUT.
- **D-186 Events from old config** (P6): Accepted if the config revision exists and triggered_at <= superseded_at + 30 s, else 422. Lease-token rule: event accepted if token.fence = current fence and now < token exp (24 h); if the fence advanced, triggered_at <= lx + 5 s. Event detail draws zones of that revision. *Why:* In-flight events must not be lost or misdrawn. *Replaces:* Closes ai-C6; extends H2.
- **D-218 Admin path map** (P2-P8): /admin/v1/{subscription-changes,invoices,ai-workers,media-nodes,system/{health,errors,jobs},support-tickets,usage,data-requests,edge-releases,notification-providers,capacity}. data-requests is a read view of closures and purges (P8). *Why:* One admin map. *Replaces:* /admin/v1/jobs, /ai/workers, /storage-usage, /subscriptions.
- **D-223 Registration** (P2): POST /auth/register takes no password or display name. Password and display name are set at /register/complete after mailbox proof. Completion consumes all other open requests for that e-mail. Existing users get an account-exists mail behind a uniform 202. home_region, subdivision and accepted_documents[{id,sha256}] are captured at register; a cross_border consent is written at completion when the region country differs from the tenant country. *Why:* Prevents account pre-hijacking; captures residency at signup. *Replaces:* Closes SEC-R06, CF-10; password at register.
- **D-224 Platform admin activation** (P2): Platform admins activate only through platform.admin_tokens (activate, totp_reset, password_reset; 24 h; single use). No admin sets another admin's password. TOTP enrolment needs stage=enroll from such a token. reset_totp revokes sessions and grants in use, notifies all owners, and needs a second owner when >= 2 active owners exist. First owner via `aiv admin bootstrap` (one-time link on console). *Why:* No password-only enrolment path. *Replaces:* Closes SEC-R07; login next:enroll.
- **D-225 Token typing and key purposes** (P3-P8): Every JWT/JWS has typ and aud: device dt+jwt aud edge; lease lease+jwt aud internal with purpose ai|frame|clip, sub=service_account_id, fence or job id; media mt+jwt aud media; manifest; probe; RevocationNotice rev+jws. Verifiers require typ, aud, purpose = route and sub = authenticated account. Keyring purposes device_token, lease, media_ticket, manifest, probe, revocation; each process loads only the purposes it signs. The revocation key certificate (120 d validity, 90 d rotation) is signed by one of the 2 pinned offline Ed25519 update keys; online keys cannot extend the chain. *Why:* Blocks cross-type replay; online keys cannot extend wipe authority. *Replaces:* Closes SEC-R13; folds the RevocationNotice key overlap.
- **D-226 Secret responses and idempotency** (P2): Operations marked x-secret-response (pairing code, service-account secret, TOTP secret, recovery codes, activation links) store only status and resource_id in the idempotency store; a replay returns 409 already_used with the id. Tenant store PK(tenant_id,principal_id,operation_id,key); platform.idempotency_keys PK(admin_user_id,operation_id,key). *Why:* The idempotency store must not keep one-time secrets. *Replaces:* Closes SEC-R21.
- **D-227 Profile classes** (P2): Every operation carries x-profile create|edit|operate|protect|read. protect (disable or remove user, narrow scope, revoke session, edge or grant, deny grant, withdraw consent, forwarding or AI off, password, MFA, logout) is allowed in every profile except closed, and only for company admins in blocked and closing. limited denies create. Company admins may export in blocked and closing. TEN-04 is generated from x-profile. *Why:* Protective actions must work in restricted profiles. *Replaces:* Closes SEC-R16; owner export-release endpoint rejected.
- **D-228 Shared tenant objects** (P5): Writing or deleting a schedule or notification rule requires every current reference and target to be in the caller's AccessScope (403 schedule_out_of_scope / rule_out_of_scope). site_id NULL, all_targets or multi-site targets need scope all. used_by and targets outside scope are hidden (null). A site-bound schedule may be referenced only by objects of that site (422 invalid_reference). *Why:* Site-scoped managers must not edit tenant-wide objects. *Replaces:* Closes SEC-R10.
- **D-229 Edge replacement** (P8): P8 only. Code creation and confirm with replaces_edge_id need edge.pair + edge.revoke + recorder.manage, [R] and the typed old edge name. Recorders move as pending_verification; the old device is revoked (signed notice) only after the new edge verifies credentials on >= 1 recorder; company admins notified. Before P8: revoke, new pairing, reassign. *Why:* Replacement must not bypass revoke, recorder.manage and step-up. *Replaces:* Closes SEC-R09; replaces_edge_id in the P5 API.
- **D-230 Reconnect backoff by cause** (P4): Destination transport failure: full jitter, base 1 s, cap 8 s, plus an immediate staggered 0-3 s retry on NotifyIpInterfaceChange, WS welcome or a successful 2 s TCP probe to ingest:443. Admission denial (401, ticket_denied): cap 60 s. WS: cap 10 s for the first 10 min of loss, then 60 s; 1012/4429 use the server delay. *Why:* A single 60 s cap cannot meet the 30 s recovery gate. *Replaces:* Closes review MED-10; single 1-60 s backoff.
- **D-231 Ingest admission limits** (P4, P9): HAProxy per-IP 300 connections/10 s and 1,000 concurrent (config, sized max edges per site x 32 x 2) plus a global accept rate. Hook failure bucket key (ip,path) counts only malformed, unknown-kid or bad-signature tokens; signature-valid denials return 401 without counting; private reader CIDRs exempt; an LRU-verified ticket is never short-circuited. *Why:* Per-IP limits were smaller than one permitted edge. *Replaces:* Closes review MED-08.
