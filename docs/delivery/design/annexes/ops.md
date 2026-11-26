# Archived gap-closure annex: ops

> Superseded where docs/DECISIONS_LOG.md differs.

## EVT annex: cameras, events, notifications, reports

Nothing here is implemented. Numbers marked (cfg) are configurable defaults, not measurements.

### 1. Camera record: source of truth per field
Classes: **U** user, **E** edge-reported, **C** cloud-measured (media agent), **W** AI worker, **D** derived server-side. Every E/C/W value is returned as `{value,source,as_of,stale}`; stale values are greyed, never shown as current.

| Field | Column | Class | Fresh if |
|---|---|---|---|
| camera_id | `camera_channels.id` (UUIDv7; revived by `(tenant_id,recorder_id,channel_key)`) | D | - |
| name / source_name | `name` / `source_name` | U / E | - / last enumeration |
| site, recorder, edge | fk3; edge through `recorders.edge_device_id` | D | - |
| channel_no, channel_key | same | E | - |
| groups | `camera_group_members` | U | - |
| location, floor | `location_label` ≤120, `floor_label` ≤60 (text + facets, no table) | U | - |
| profile (main/sub) | `live_profile` | U | - |
| codec, resolution | `stream_runtime.codec,width,height` (MediaMTX `tracks2.codecProps`), else `streams` probe | C, else E | 20 s node / last probe |
| fps | W decoded over 10 s, else SPS VUI, else recorder config, else null "Unknown" | W, else E | 45 s / probe |
| bitrate | EWMA 30 s of inbound byte deltas (5 s reports) | C | 20 s |
| last frame | `{at,kind}`: `decoded` (W) if AI runs, else `media_bytes` (C). UI: "Last decoded frame" or "Last video data" | W/C | - |
| recorder channel state | vendor status API, separate badge | E | 90 s; HARDWARE-DEPENDENT(P9) |
| last_error | `{code,layer(edge/recorder/media/ai/recording),message,at,cleared_at}` | D | - |
| local NVR recording | constant `recorder_managed_not_reported` | - | - |

MediaMTX 1.21.4 reports width/height/profile but not fps (openapi `PathTrackCodecPropsH264`), so fps is never claimed as cloud-measured without AI.

### 2. Four independent statuses
**stream** = canonical CameraStatus + reason. **online**: live/degraded → `online`; connecting → `connecting`; disabled/suspended/removed/pending → `inactive`; unknown → `unknown`; else `offline`. UI text for offline is "Not receiving video": we cannot prove the camera itself failed.

**ai** (first match):
1. `ai_enabled=false` or no active config → `not_enabled`
2. module or entitlement not allowed → `blocked`
3. effective forwarding off → `blocked(forwarding)`
4. AI schedule, or every rule schedule, inactive → `scheduled_off`
5. stream not online → `waiting_stream`
6. no valid lease: ≤60 s since enable → `starting`, else `error(no_worker)`
7. runtime report >45 s → `unknown`
8. runtime error → `error`
9. last frame >15 s → `waiting_stream`
10. fps < 0.6 × configured → `degraded(capacity)`
11. else `running`

**recording** = `{local, event_clips: on/off, cloud_continuous: not_enabled | scheduled_off | recording | gap | quota_paused | error | unknown}`. Continuous stays `not_enabled` until P10.

The sweeper (5 s) writes `status_transitions(dimension,effective_at)`; `effective_at` = time of last evidence, so uptime does not include detection delay.

### 3. Schedules and per-camera AI
`ScheduleV1 {v:1, weekly:{mon..sun:[["HH:MM","HH:MM"]]}, exceptions:[{date,mode:always|never|custom,spans}]}`: site IANA tz, half-open spans, `24:00` allowed, ≤8 spans/day, ≤366 exceptions. DST gap: start moves to the first valid instant. DST fold: starts at first, ends at second occurrence. One evaluator in `contracts/schedule.py` and one TS port, with shared vectors; used for forwarding, AI, rules, quiet hours, P10 recording.

- `effective_forwarding = tenant_ok AND recorder.enabled AND forwarding_enabled AND (active override ? override : schedule(now))`. An override (≤24 h) never beats the master switch.
- Tick every 10 s on `forwarding_next_change_at`. Stop transaction: desired rebuild (`stop_reason=schedule`), assignment off, epoch+1, ViewerRevocation, agent kick ≤5 s. This works even if the edge control channel is down, because the publish hook then denies. Status is `disabled(schedule)`: no alarm, excluded from uptime. No early start (a schedule may be a privacy rule), so video may appear up to 15 s late.
- AI runs = camera AI schedule ∧ rule schedule. Camera schedule off releases the lease (saves compute). Rule schedule off only mutes that rule.
- AI parameter order: module default ← tenant default ← site default (`ai_module_defaults`) ← camera sparse override (`ai_configurations.params`). API returns each value with its source and `DELETE …/overrides/{key}`.

### 4. Camera search, groups, bulk
`GET /cameras?q,site_id[],recorder_id[],edge_id[],group_id[],online[],stream_status[],ai_status[],recording_status[],codec,profile,floor,location,forwarding,has_error,sort(name|status|channel_no|last_frame),limit,cursor`. Keyset cursor, HMAC-signed, bound to filter hash and membership.

- `q`: ≤64 chars, ≤4 tokens, `search_text LIKE` (NFKC casefold). **No trigram index**: under RLS `textlike` is not leakproof, so it cannot be an index condition (PG18 `restriction_is_securely_promotable`). The scan is bounded by tenant/site btree; gate: 10k-camera tenant p95 ≤150 ms.
- Status filters use `*_status_cached` (≤10 s lag); row values are derived live.
- Groups are shared and may span sites. A group referenced by any membership scope is an **access group**: changing its members needs `user.manage`, writes audit and calls ViewerRevocation. Members outside the caller's scope are not listed; editing then returns 403 `group_out_of_scope`.
- `POST /cameras/bulk` ≤200 ids: rename pattern, group add/remove, floor/location, forwarding, profile, AI on/off, schedule, reconnect, remove. Per-item savepoint and result; reconnect staggered 2 s per recorder; remove needs typed confirm.

### 5. Event model
Additions to `events`: `ref` (`E-`+10 base32), `recorder_id`, `edge_device_id`, `rule_id`, `rule_name`, `zone_name`, `module_version`, `model_sha256`, `received_at`, `last_seen_at`, `peak_confidence`, `max_tracks`, `suppressed_count`, `parent_event_id`, `primary_snapshot_id`, `primary_clip_id`, `resolution_code`. `event_actions` becomes the append-only history (SELECT/INSERT grants only).

- Every transition needs `If-Match`; same-state repeat = 200 without a history row. Notes ≤2000. Resolve codes: `handled, no_action, duplicate, test, other`. Reopen needs `event.resolve`.
- System events: `camera.offline` (medium), `edge.offline` (high), `recorder.unreachable`, `recorder.auth_failed` (high), `ai.error`, `clip.failed`, `storage.quota_*`, `notify.delivery_failed`. Raised after 120 s, auto-resolved after 60 s stable. An edge outage raises one parent; its cameras become children (`parent_event_id`) without own alerts. Platform-side `unknown` never alarms a customer.
- Dedupe layers: (1) `source_key` UNIQUE; (2) same rule ±5 s; (3) engine merge gap and cooldown; (4) storm guard 60 events/h per camera+rule (cfg): above it increment `suppressed_count` and `last_seen_at` on the latest event, with no evidence or notification, plus one `event_storm` notice.
- Search: keyset `(occurred_at DESC,id DESC)`, default 24 h, max 400 d. `q` = exact `ref` or camera name resolved to ids first. Multi-values use `uuid = ANY` (uuid_eq is leakproof). Totals capped at 10,001. timestamptz binds only.
- Scope: camera-scoped members see only rows with `channel_id` in scope; site-scoped also site-level rows; NULL-site rows need scope `all`. `jobs.outbox.channel_id` is added so SSE hints obey camera scope.
- Retention: `event_days ≥ max(snapshot_days, clip_days)` (CHECK). Batch 500: evidence objects, then rows, then one audit row `events.expired{count,through}`.
- Export: `export_jobs` (csv|jsonl), ≤100k rows / 100 MB / 366 d, 2 running per tenant, 10/day/user (cfg), file kept 72 h. The worker re-resolves the requester's **current** scope at run and at download. CSV: UTF-8 BOM, RFC 4180, UTC and site-local times, cells starting `= + - @ TAB CR` prefixed `'`. Manifest `{filter,row_count,truncated,sha256,generated_by,generated_at}`. Same table serves reports, audit and evidence exports.

### 6. Notification engine
Event transaction → outbox → `notify.evaluate`:
1. Event older than 900 s at receipt (spool replay): in-app only, flagged "Delayed".
2. Match rules (event_types, modules, min_severity, sources, targets site/group/camera, schedule). No enabled rule → computed default: in-app to all in scope; email ≥high to company_admin and site_manager.
3. Cooldown: upsert on `(rule, camera, event_type)` with `WHERE last_fired_at < now()-cooldown`; no row returned = suppressed and counted ("+12 similar" on the next alert).
4. Insert `notification_escalations` UNIQUE(event,rule); run step 0.

**Step run** (claim `next_run_at<=now()`, SKIP LOCKED): resolve recipients (roles and memberships; never free addresses) ∩ active membership ∩ `event.read` ∩ scope covers camera → preferences (most specific of camera, site, member, tenant default wins; tenant-mandatory critical cannot be muted) → quiet hours → caps → delivery rows. `dedupe_key=sha256(event|t{delay_s}r{repeat}|membership|channel|dest)`, so overlapping rules send once. ≤5 steps, each `{delay_s, min_severity, channels[], fallback_channels[], repeat_count, repeat_every_s}`.
**Ack stops:** ack/resolve/false-positive updates the escalation row and queued deliveries of later steps in the same transaction; the sender rechecks event state before every step>0 send. Residual: one in-flight send (≤10 s).
**Quiet hours:** member tz; mode defer | in_app_only | drop; bypass severity default critical. Deferred items whose event is closed are suppressed; >3 collapse into one digest.

Claim commits `sending` + attempt row, the send runs outside the transaction, then finish. Lease 60 s.

| Channel | Tries, backoff (full jitter) | Expires | Delivered proof | Status |
|---|---|---|---|---|
| in-app | same tx | - | row committed; read = read_at | PLANNED(P7) core |
| email file/SMTP | 6, 30 s·2^n cap 1 h | 6 h | none: 250 = `accepted` only | PLANNED(P7); real delivery PROVIDER-DEPENDENT |
| web push | 4, 5 s·2^n, Retry-After | 1 h (critical 4 h) | service-worker receipt token | PLANNED(P7) L1; real push service needs trusted origin |
| SMS, WhatsApp | 3, 15 s·2^n | 15 / 30 min | signed provider callback | PROVIDER-DEPENDENT(P10) |
| email API provider | 6 | 6 h | bounce/complaint callback | PROVIDER-DEPENDENT(P10) |

Crash after send = unknown outcome: email/push retry (stable Message-ID / Topic); SMS/WhatsApp retry only with provider idempotency, else `failed(outcome_unknown)`. Circuit per provider: 10 consecutive, or 50 % of 20 in 60 s, opens 60 s; waiting costs no attempt; next-priority provider is used. Dead → visible log + retry + fallback channel; if every recipient of a high/critical event fails → `notify.delivery_failed` to company admins and a platform metric. Hard bounce, opt-out, 404/410 disable that destination and show a banner.
Caps (cfg): email 30/h and 200/day per member, 2,000/day per tenant; push 60/h per member; SMS/WhatsApp 0 until provider ready and tenant sets a cap. Reserved on `billing.usage_metrics` day row under lock; critical may use +20 %. Entitlements `notify.<ch>.monthly.max`, tenant `cost_cap_minor`.

**SPI** (`infra/notify/{base,registry,inapp,email_file,email_smtp,webpush}.py`)
```python
class NotificationProvider(Protocol):
    key: str; channel: Channel; caps: Caps   # receipts, idempotency, templates_required, max_body, countries
    def config_status(self) -> Literal["ready","pending_credentials","disabled","not_implemented"]
    async def probe(self) -> ProbeResult
    async def send(self, m: Outbound, *, idem: str, timeout: float) -> SendResult
        # accepted|retryable|rate_limited|permanent|endpoint_gone|unknown + id, code, retry_after_s, cost_micros
    def verify_callback(self, headers, raw: bytes) -> list[CallbackEvent]
```
Secrets: files named by `secret_ref` (`env:AIV_*_FILE`, `sm:` in P11); DB and admin API never accept a secret. Missing file → `pending_credentials`: channel listed "Pending: provider not configured", no toggle, API 409 `channel_unavailable`. No stub returns success; `FakeProvider` is test-only and production start refuses it. SMTP uses stdlib `smtplib` in a 4-thread pool, TLS verified, no AUTH without TLS.

**Web push is implementable without any third-party account.** RFC 8030/8291/8292 with a self-generated P-256 VAPID key. WebKit states no Apple Developer membership is needed and servers must allow `*.push.apple.com` (webkit.org/blog/13878); iOS needs 16.4+ and a Home Screen app. Encryption (~150 lines, `cryptography` + PyJWT) is in-house because pywebpush 2.5.0 is MPL-2.0 and pulls aiohttp+requests; `http-ece` (MIT) is a dev-only cross-check. Subscription endpoints are user-supplied URLs: https:443, host allowlist (`fcm.googleapis.com, updates.push.services.mozilla.com, *.notify.windows.com, *.push.apple.com`), global IP resolved and pinned, no redirects. Payload ≤2.5 KB, E2E-encrypted, no image; `push_privacy=minimal` hides names. `sw.js` is push-only (no fetch handler). Logout deletes that browser's subscription; membership removal deletes all.
Test plan: RFC 8291 App. A vector → fake push service (decrypts, checks JWT aud and exp ≤24 h, returns 201/404/410/413/429/5xx) → msedge CDP `ServiceWorker.deliverPushMessage` (experimental) → owner-run real push on a trusted origin. Dev CA is untrusted, so worker registration may fail; spike P0-7 tries the SPKI flag, else this e2e is AWAITING-NETWORK and claims stop at L1.

External rules for P10: WhatsApp allows only approved templates outside a 24-hour window, charges on delivery, statuses sent/delivered/read/failed, callback HMAC `X-Hub-Signature-256` (Meta docs). India SMS needs DLT entity, header and template ids; US 10DLC needs brand and campaign registration (vendor docs).

### 7. Reports
`GET /reports/{events_summary|camera_uptime|ai_activity|usage}` (≤92 d interactive, ≤366 d export), day buckets in site tz.
- `uptime = online_s/(eligible_s-unknown_s)`; `coverage = (eligible_s-unknown_s)/eligible_s`. eligible excludes disabled, scheduled off, pending, removed. Downtime is split by reason. Below 90 % coverage shows "Insufficient data".
- AI activity: running hours, frames, events by severity, suppressed, reviewed false-positive rate = fp/(fp+resolved) with the sample size.
- Source: `camera_daily_stats` (nightly, recomputes last 2 days, ≤2 s drift test against raw transitions).

### 8. Frontend
`/cameras` (CameraFilterBar, CameraTable/CameraCardGrid, BulkActionBar), `/cameras/[id]` (CameraFactSheet with SourceBadge, StatusTimeline, ScheduleEditor, AiOverrideForm), `/cameras/groups`, `/settings/schedules`, `/events` (EventFilterBar, EventTable, URL state), `/events/[id]` (EvidencePane, EventHistoryTimeline, AckResolveDialog), `/exports`, `/notifications`, `/settings/notifications?tab=rules,mine,devices,channels,log` (RuleBuilder with "who would be notified" preview, EscalationStepEditor, QuietHoursEditor, PushDeviceCard, ChannelAvailabilityCard, DeliveryLogTable), `/reports/[key]`. Admin: `/notification-providers` (status, circuit, dead counts; never message content). Each view: skeleton, empty with next action, error with request id, stale, forbidden. Alerts: polite live region, coalesced ≥3, optional sound off by default.

### 9. Build order
**Core (M1):** events+history (0012) and ingest in P6; CameraStatus and camera list/detail in P5; default-rule in-app notification, SSE, ack/resolve in P7 first. **Completion:** schedules, groups, bulk, rules, escalation, email, push, exports, reports.

### Critical Files for Implementation
- D:\AI Vision\contracts\src\aivision_contracts\schedule.py
- D:\AI Vision\backend\src\aivision_backend\domain\status.py
- D:\AI Vision\backend\src\aivision_backend\modules\events\service.py
- D:\AI Vision\backend\src\aivision_backend\modules\notifications\engine.py
- D:\AI Vision\backend\src\aivision_backend\infra\notify\base.py
