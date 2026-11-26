# Archived gap-closure annex: secops

> Superseded where docs/DECISIONS_LOG.md differs.

# SEC annex: security, cloud, residency, SRE (brief B 19-22)
Nothing here is implemented or measured unless marked **[M]** (read from a source on 2026-11-25). RPO/RTO/SLO are proposals. [C] = needs counsel.

## S1 Threat model (STRIDE per trust boundary)
| TB | Spoof | Tamper | Repudiate | Info leak | DoS | Elevate |
|---|---|---|---|---|---|---|
|1 Browser-tenant API|Argon2id, `__Host-` opaque session, TOTP(P8), uniform errors|CSRF triple, If-Match|audit chain|RLS+Site/CameraScope, uniform 404, no-store|S4 limits, 1 MiB body, 15 s statement|`x-permission` test, last-admin guard, step-up ≤10 min|
|2 Admin-platform API|own host/cookie/process/role, TOTP replay block, IP allowlist|CSRF triple|both chains|column grants; no events/evidence/users|allowlist|grant only via definer|
|3 Edge-/edge/v1|private_key_jwt, jti once, 6-digit confirm|epoch+seq, sealed AAD|actor=device|tenant/site from device; foreign ids ignored|12 token/min, 256 KiB, 4429|command allowlist; cannot enable forwarding|
|4 Pump-RTSPS|ticket did+aep+path|TLS; non-`rtspsSession` kicked ≤5 s|session records|128-bit path, regex|HAProxy conn-rate, stale=deny|act/path/node exact|
|5 Browser-WHEP/HLS|view ticket, header only|DTLS-SRTP/TLS|viewer_sessions|2 sessions per vs, exact CORS|60/min|renew re-runs all checks|
|6 Edge-recorder/Setup UI|device_uid bind; local password+Host check|IP-literal policy, canary refuses Basic/3xx|local log|DPAPI+AES-GCM; residual Basic downgrade documented|auth circuit|loopback, virtual account|
|7 Agent/AI-/internal|one secret per node, private bind|lease tid+channel+fence|actor=service|assigned rows only|poll caps|tenant never from body|
|8 AI-MTX RTSP|ai ticket 6 h|private net|agent log|private CIDR|maxReaders 64|read only|
|9 Services-PG|SCRAM, role per process, TLS P9|composite FK|chain|RLS FORCE|pool caps|NOBYPASSRLS, definer allowlist|
|10 Object store|presign/HMAC|sha256+magic|audit evidence.*|`t/<tenant>` prefix assert, private bucket|size caps|runtime key lacks DeleteObjectVersion|
|11 CI/operator-prod|OIDC, signed tags, cosign|digest+hash pins|deploy log|SOPS/age|-|2-person approval; migrator DSN only in migrate job|
|12 Mail/webhook|HMAC `ts.body`|DNS pin, no redirect|deliveries|no images in mail by default|breaker|SSRF blocklist|

## S2 Camera-scope and media enforcement points
`authn.session_resolve` returns `scope_mode, site_ids[], channel_ids[]` (groups expanded live, cap 5,000). `CameraScope(all|site_ids|channel_ids)` is a required positional arg of every repository whose model has `channel_id`.

| EP | Where | Rule |
|---|---|---|
|1|every list/get/count/aggregate|scope predicate; out of scope = 404 or absent, also in totals|
|2|body refs (groups, rules, AI config, exports)|not visible = 422 `invalid_reference`|
|3|viewer session create **and every renew** (≤12 min)|permission + scope + tenant state + entitlement|
|4|scope/role/group-member change|same tx: `ViewerRevocation.revoke(membership,channels lost)`, kick ≤5 s|
|5|SSE|`outbox.channel_id` filter; NULL channel uses site rule|
|6|notifications|scope checked at fan-out **and** at delivery|
|7|evidence/recording access|checked at mint; fs token re-checked at redeem; S3 residual ≤5 min|
|8|CSV/export jobs|run as requester scope; re-checked at download|
|9|support grant|channel list in grant row, checked in definer|

**Ticket IP rule (fixes M4):** the agent pins the first client IP it sees per `vs`; it never compares with the API-side IP (dual-stack and CGNAT would break users). Pin resets on renew. Caddy needs `listener_wrappers{proxy_protocol{allow 127.0.0.1/32} tls}` behind HAProxy, else every client looks local.

## S3 Keys and secrets
Keyring: `AIV_KEYS_DIR/<purpose>/<kid>.pem` + `keyring.json{kid,state:pending|active|retiring,created}`; reloaded ≤30 s. At-rest ciphertext = `v1|kid|nonce|ct`. Delivery: dev `.local/secrets` (ACL); VM: SOPS+age rendered to `/run/secrets` tmpfs 0400; P11: cloud KMS/secret manager or OpenBao (MPL-2.0 [M]). Gauge `aiv_secret_age_days{name}`.

| Secret | Age | Rotation (overlap) |
|---|---|---|
|media-ticket ES256|90 d|add pending → all nodes ack `jwks_version` → activate → retire after 24 h 10 m. Emergency: drop kid, bump all epochs; edges re-ticket|
|device-token / lease ES256|90 d|same; 30 min / 25 h|
|data key (TOTP, webhook)|180 d|new kid active → `aiv keys rewrap` → drop at 0 rows|
|pairing pepper|180 d|cancel live codes, replace (none)|
|rate HMAC|any|counters reset|
|evidence-URL HMAC|90 d|two keys accepted 1 h|
|PG passwords|90 d|P8: ALTER ROLE + restart (≤30 s). P11: `app_api_a/b` logins INHERIT NOLOGIN `app_api`, no gap|
|service accounts|90 d|`/rotate`, prev hash valid 24 h|
|agent local secret|180 d|drain node, restart pair|
|S3 keys|90 d|create, deploy, readyz probe, disable 24 h, delete; IAM role preferred|
|SMTP/SMS|180 d|provider-dependent|
|webhook HMAC|customer|two signatures 24 h|
|TLS|ACME|renew at 1/3 life left|
|backup age/pgBackRest|1 y|new repo+cipher; old until retention ends; 2 sealed offline copies|
|update Ed25519|offline|two pinned keys|
|edge keys|2 y|re-pair|

## S4 Rate limits and headers
Security kinds use DB `ops.rate_hit`; general API uses an in-process token bucket (no DB write per request).

| Kind | Limit |
|---|---|
|login|10/5 m email, 30/5 m IP|
|TOTP|5/5 m then 15 m lock|
|reauth, reset complete|10/10 m|
|register, forgot|5/h IP, 3/h email|
|pairing start|10/h IP, 200/h global alert|
|device token|12/min device|
|viewer create / renew|60 / 120 per min member|
|evidence access|120/min; >500/day alerts CA|
|export|5/h member, 2 running/tenant|
|commands|30/min device; discovery 6/h|
|API / SSE|600/min member / 5 streams|
|L4 ingest, web|HAProxy 20, 100 conn/10 s per IP|

Headers (app, admin): HSTS 63072000 incl. subdomains (prod), CSP `default-src 'self'; script-src 'self' 'nonce-N' 'strict-dynamic'; connect-src 'self' <media>; img-src 'self' blob: data: <obj>; media-src 'self' blob: <media> <obj>; worker-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'; object-src 'none'; form-action 'self'`, Trusted Types report-only, COOP/CORP same-origin, nosniff, `Referrer-Policy: no-referrer`, Permissions-Policy denies camera/mic/geo, API `no-store`. Evidence: `CSP: sandbox`. Media origin: exact CORS app+admin. `api.`: no CORS, no cookies.

## S5 Audit coverage
Audited: login/logout/reset/MFA/reauth, session revoke, invite, role+scope change, site/company, pairing steps, edge revoke/transfer/command, recorder create/host change/credential version (never value), channel enable, AI config/zone activate, viewer create/revoke, grant lifecycle + each support open, evidence view/download/export/delete, recording play, retention, legal acceptance, privacy profile, subscription, every platform write, key/service rotation, dead-job retry, restore, break-glass. Not audited: heartbeats, renewals, lists. `category` = auth|access|change|security|system. Kept 400 d, tenant chains gapless.

## S6 Cross-tenant and cross-camera strategy
Auto-enumeration over 4 ASGI apps (unknown param/operation = fail) with 5 principals: anon, tenant A, A-site-scoped, A-camera-scoped, device A. Media surface list is a constant `MEDIA_SURFACES`; a test diffs it against MediaMTX enabled protocols and agent routes, so a new path fails CI: RTSPS publish, private RTSP, WHEP POST/PATCH/DELETE, HLS playlist/segment/part, playback `/list` `/get`, control API, metrics, clip upload URL, presigned GET/PUT, fs token, thumb, log bundle, SSE, WS, CSV, export zip, mail links, support open. Each: B's locator under A, expired, revoked, wrong act/path/node/epoch, and byte count to A = 0.

## S7 Cloud
Dev = this PC. **Staging** = separate account/project, synthetic tenants + mock NVR only, production data forbidden, own keys. **Prod** = separate account, 2-person approval.

Egress 2026-11-25 (first paid tier → >10 TB):
| Provider | India | Other | PG18 | Object Lock | GPU India |
|---|---|---|---|---|---|
|AWS [M1]|$0.1093→.085 (Mumbai, Hyderabad)|US/UK/DE .09; UAE .11; Cape Town .154|RDS 18.6 [M2]|yes|yes, unpriced|
|Azure [M3]|$0.11→.075 (internet routing), .12 MGN|UK/US .08; UAE, ZA .12/.181|18.6 [M]|immutable blob, not S3: new adapter|T4 $0.579/h [M]|
|GCP [M4]|Premium .12; Standard .085 (page default region, Mumbai unconfirmed)|Doha/Dammam, no UAE; Johannesburg|18.6 [M]|retention lock; S3 interop untested|not checked|
|DigitalOcean [M5]|BLR1 $0.01/GiB flat|LON1, NYC; no UAE/Africa|18 (minor unstated)|not in API list|none in BLR1|
|OVH [M6]|Mumbai 1 TB/project then per-GB (rate not shown)|EU/UK included; no UAE/Africa|unverified|yes|unverified|
|Hetzner [M7]|no region|EU ~€1/TB, SG ~€7.40/TB (secondary)|none managed|yes (EU)|no|
|E2E [M8]|Delhi, Chennai; rate card has **no** egress line: get in writing|India only|unverified|unverified|L4 ₹49/h; 8c/16 GB ₹6,733/mo|

Illustration (estimate): 0.7 Mbps ×0.45×1.08 = 0.34 GB per viewed camera-hour. 10 tenants ×2 viewers ×4 tiles ×240 h = 6.5 TB: AWS ≈$703, Azure ≈$707, DO ≈$61. 100 tenants 65 TB: $5,750 / $5,165 / $608.
Choice (owner): PoC+first customers **DO BLR1**; **E2E** if Indian-resident contract or Indian GPU; **AWS Mumbai** if WORM/multi-AZ needed (~11× egress). AWS UAE lost an AZ permanently in 2026 [M9]: never sole region. No managed PG lists 18.7 (RLS fix CVE-2026-116311): self-host 18.7 until it does. Stay portable: Compose, S3 API, vanilla PG.

DNS: `app. api. admin. media.<region>. m<n>.media. ingest.<region>.`; CAA, DNSSEC, 300 s TTL. TLS: ACME via Caddy; MediaMTX 1.21.4 hot-reloads cert/key by file watch and keeps the old pair if load fails [M10] (write key then cert, atomic rename). Let's Encrypt default 64 d from 2027-02-10, 45 d from 2028-02-16 [M11]: alert at <25 % life, not 14 d.

Scaling signals: API CPU>60 % or p95>400 ms or >2,000 WS/process (est.); worker queue age>30 s; media egress>60 % NIC or CPU>65 % → add node, drain via state=draining + epoch++; AI unit demand>80 % or frame age p95>2 s; PG conns>70 % → PgBouncer transaction mode (LISTEN + advisory locks stay direct). Media nodes are addressed, never load-balanced.

CI/CD: PR gate → build once, SBOM, trivy, cosign → staging → migrate(expand) → smoke+isolation → approval → restore point → prod migrate → rolling (WS 1012 drain) → 15 min canary. Contract migrations ≥1 release and 7 d later. Never down-migrate; roll back image N-1. GitHub required reviewers on private repos need Enterprise [M12]; fallback: signed tag + manual dispatch by a second person.

## S8 Backup, DR
| Class | PoC PC | VM (P9) | Prod (P11) |
|---|---|---|---|
|A control DB+audit|24 h / 4 h|RPO 5 min / RTO 4 h|1 min / 15 min AZ; 15 min / 24 h region|
|B evidence|none|24 h / 24 h (second bucket)|0 AZ; 24 h/24 h region, opt-in|
|C media buffer ≤1 h|lost|lost / 10 min|lost / 5 min|
|D edge state|re-pair 30 min|same|same|
|E keys|offline escrow 0 / 1 h|same|same|
|F logs|best effort|24 h|1 h|

P9+: pgBackRest ≥2.60.1 (repos made by <2.59.3 may hold weak subkeys; recreate stanza [M13]), cipher aes-256-cbc, `archive_timeout=60`, weekly full + daily diff, 35 d, repo2 same-jurisdiction other provider. Managed PG without BYPASSRLS: `backup_read` SELECT policies to app_backup + `pg_dump --enable-row-security`.
**Restore** (weekly, automated): restore to scratch → checksum → catalog/RLS meta-test → audit chain → **replay erasure_ledger** (from object store, so deleted tenants stay deleted) → sample 50 objects sha256 → write `ops.backup_runs`. Runbooks DR-1 PG loss, DR-2 VM loss, DR-3 bucket deletion, DR-4 key compromise, DR-5 media node, DR-6 region loss, DR-7 bad migration.

## S9 Observability
Health = fresh evidence only; stale = `unknown`, never green. `/healthz` process, `/readyz` deps, admin `/system/health` aggregates `ops.component_heartbeats`. Recorder/camera/stream states stay as canonical.

| SLI | Target (proposal) |
|---|---|
|API availability / p95|99.5 % PoC, 99.9 % prod / 400 ms|
|edge loss shown|≤65 s|
|first frame p95|≤4 s loopback, ≤6 s remote|
|stream continuity (excl. customer causes)|≥99 %|
|trigger→event p95; in-app p95; mail handoff|10 s; 30 s; 120 s|
|snapshot ready ≤60 s|≥99 %|
|revoke→kick p99|5 s|

Alerts: ApiErrorBurn(14×/1h), HookSlow p99>250 ms, AgentStateStale>60 s, IngestFlap, EdgeOfflineSpike>20 %, AiLag, DeadJobs>0, OutboxLag>30 s, NotifyFail>5 %, ObjectStoreErrors, DiskFull>80 %, CertLife<25 %, BackupAge>26 h, RestoreTestAge>8 d, AuditVerifyFail (page), RlsContextMissing>0 (page), SecretAge, EvidenceBulkAccess, ClockOffset>2 s.

Breakers (fail→open→half-open): SMTP/SMS 5 in 60 s→60 s→1; webhook per endpoint 10→5 min→1, dead after 24 h; object store 5 in 30 s→15 s; agent→internal fail-closed 120/900 s; recorder auth: 1 credentialed try; edge WS full jitter 1–60 s.
Jobs: 5 tries full jitter 5 s–10 min (notify 6, purge 10) → `dead`; admin retry/discard audited; AI spool poison after 422.
Correlation: API mints `request_id`(uuidv7); propagated to jobs, outbox, commands (`corr`), deliveries, audit, tickets (`jti`); W3C traceparent trusted only on private nets; OTel off by default here (RAM). Stack P11: Prometheus+Alertmanager, OTel Collector, VictoriaLogs, Jaeger (all Apache-2.0); Loki/Tempo/Grafana are AGPL-3.0 [M]: Grafana unmodified, internal only.

## S10 Residency and compliance
Cell = PG+API+workers+media+AI+buckets+keys in one region; `app.<cell>.`; no cross-cell user DB. v1 has one cell; multi-region is **not claimed**. Tenant binds `home_region` (immutable after first site); media, AI, evidence, backups stay there. Transfers allowed only: viewer playback by tenant users, approved support (cross-border ack), customer webhooks, listed subprocessors. Customer = controller, we = processor for video [C]; customer owns data; export + deletion; backups expire ≤35 d.

| Regime | Design hook | Source |
|---|---|---|
|EU GDPR|Art 28 DPA, DPIA ref, retention note >72 h, transfers [C]|EDPB 3/2019|
|EU AI Act|(EU) 2026/1744 in force 27 Jul 2026; Annex III 2 Dec 2027; module `regulatory_class` [C]|whitecase.com, eeas.europa.eu|
|UK|DUAA all in force 19 Jun 2026; complaints route [C]|ico.org.uk|
|India DPDP|Rules 13 Nov 2025; main duties ~13 May 2027; 72 h; logs ≥1 y; no localisation found [C]|khaitanco.com, india-briefing.com|
|CERT-In|6 h report, 180 d logs in India, NTP [C: FAQ 35 vs 36]|linklaters.com, nishithdesai.com|
|India CCTV ER|1 Apr 2026 camera sale rule; software scope unresolved [C]|stqc.gov.in|
|Illinois BIPA|no face geometry in v1; biometric modules blocked US-IL/TX/WA [C]|sidley.com|
|CPRA, TX, CO|service-provider terms; regs from 1 Jan 2026 [C]|cppa.ca.gov|
|UAE|PDPL exec. regs missing mid-2026; SIRA storage abroad unresolved: signup `blocked` until [C]|morganlewis.com, dlp.dubai.gov.ae|
|Uganda|PDPO yearly registration, s.19 transfer, s.23 breach [C]|dlapiper.com, ulii.org|
|KSA, Kenya, ZA, CA, AU|not researched: `blocked`|-|

`contracts/jurisdictions.yaml` holds `{country, subdivision, status: allowed|review|blocked, review{by,date}, retention_hint_d, breach_clocks, blocked_modules}`; absent review = `review`, shown as "not legally reviewed".

Sources: M1 pricing.us-east-1.amazonaws.com (2026-11-19); M2 docs.aws RDS calendar; M3 prices.azure.com; M4 cloud.google.com/network-tiers/pricing; M5 docs.digitalocean.com; M6 ovhcloud.com/en-in; M7 docs.hetzner.com, egresscost.com; M8 e2enetworks.com/pricing.md (2026-11-24); M9 infoq.com 2026-09; M10 mediamtx v1.21.4 certloader.go; M11 letsencrypt.org 2026-10-07; M12 docs.github.com; M13 pgbackrest.org/news
