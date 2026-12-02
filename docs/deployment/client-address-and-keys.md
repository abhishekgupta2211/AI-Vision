# Deployment notes: client address, front proxy and per-component keys

> **Status: IMPLEMENTED in code, NOT DEPLOYED.** Written 2026-12-02 for the round-2 security fixes (ACI-01, ACI-07,
> ACI-08, MAO-2/AUTHZ-1) and updated the same day for the round-2 verification follow-ups (media agent settings,
> service-token generator, edge replacement order, heartbeat state). The API-side rules are covered by
> `backend/tests/test_security_round2_auth*.py`, `backend/tests/test_security_round2_live*.py` and `tests/repo/`.
> The Caddy template is checked by Caddy 2.11.9 (`caddy adapt --validate`) but has not run on a real host: that needs
> the P9 VM (CLOUD-DEPENDENT).

## 1. The client address

Rate limits (login, registration, pairing), the login lock, audit rows, sessions and the edge `last_ip` all use the
client address. If the address is wrong, these controls fail in one of two ways:

- **Collapse.** Every browser looks like one address, for example 127.0.0.1 behind a proxy. One person's failed logins
  then lock everyone out, and all users share one budget.
- **Spoofing.** The client picks its own address through `X-Forwarded-For`. It gets a fresh budget on every request
  and can write forged addresses into the audit log.

### What the API does (`backend/src/aivision_backend/api/app.py`)

1. It takes the peer from the TCP connection, not from what uvicorn reports.
2. It honours `X-Forwarded-For` only when that peer is listed in `AIV_TRUSTED_PROXIES` (IP addresses or CIDR
   networks, comma-separated). The header is read **from the right**. The client is the first address that is not
   itself a trusted proxy. The left-most entry, which the client wrote, is never trusted. A network that matches
   every address (`0.0.0.0/0`, `::/0`) is refused.
3. For any other peer, it removes `X-Forwarded-*`, `X-Real-IP` and `Forwarded`.
4. Uvicorn's trace logging wraps the connection in a logger; the API looks through that wrapper, so trace logging no
   longer hides the real peer. If the connection is still hidden (another ASGI server, an unknown wrapper) and the
   request carries forwarding headers, the address is treated as **unknown**: always when no proxy is trusted, and in
   production even with `AIV_TRUSTED_PROXIES` set. All such requests then share one rate bucket, and the API logs one
   warning. Behind Caddy every request carries `X-Forwarded-For`, so a hidden connection in production shows up at
   once (one shared bucket, a warning) instead of silently trusting an address uvicorn may have rewritten.
5. **Production refuses to start** with an empty `AIV_TRUSTED_PROXIES`. The one exception is `AIV_DIRECT_CLIENTS=1`,
   which states that clients connect to the API directly with no proxy in between.

### Why Next cannot be the trusted proxy

The Next server's `/api` rewrite sets `X-Forwarded-For` only when the request has none. A browser's own
`X-Forwarded-For` therefore passes straight through to the API (checked in Next 16.4.6: `base-server.js` and
`router-utils/proxy-request.js`). Trusting Next alone would let every browser choose its address.

### Production topology (template: `infrastructure/caddy/Caddyfile.production.template`)

```
internet :443 -> HAProxy (SNI passthrough, PROXY protocol, D-084)
              -> Caddy 127.0.0.1:8443 (TLS; overwrites X-Forwarded-For with {remote_host})
                   app host  /api/*      -> API  127.0.0.1:8000
                   app host  everything else -> Next 127.0.0.1:3100
                   api host  /edge/v1/*  -> API  127.0.0.1:8000
                   never     internal API 127.0.0.1:8001
```

Requirements:

- Every Caddy `reverse_proxy` sets `header_up X-Forwarded-For {remote_host}` and removes `X-Real-IP` and `Forwarded`.
  A repository test enforces this.
- Caddy accepts PROXY protocol only from 127.0.0.1, which is HAProxy.
- API environment: `AIV_TRUSTED_PROXIES=127.0.0.1`. The API, Next and the internal API bind 127.0.0.1 only. Nothing
  else on the host may connect to the API, because every loopback peer is trusted.
- You may route `/api` through Next instead of straight to the API. If you do, list both Caddy's and Next's addresses
  in `AIV_TRUSTED_PROXIES`, and Next must be reachable only from Caddy. This is safe only because Caddy has already
  overwritten the header, and Next keeps it as it is.
- Every uvicorn launcher passes `--no-proxy-headers`. `tests/repo/test_launchers.py` checks every command line in the
  repository.

Check after deployment: from an outside machine, sign in with a forged `X-Forwarded-For: 203.0.113.9`. The audit row
for `auth.login` must show the machine's real address.

Per-address rate limits count an IPv6 client as its **/64** (`security.rate_subject`), because one host or customer
usually holds a whole /64 and could otherwise rotate through its own addresses for fresh budgets. Audit rows and
sessions keep the full address.

### Limits that no single address controls

These two counters are global and fixed-window. They are counted after the per-address and per-email rules, so an
address that is already refused does not use them up:

- `register:all`: 300 registration requests per hour.
- `mail:all`: 600 account mails per hour, across every flow. Today that is registration only; password reset and
  invitations will count here too.

Anyone who uses up `register:all` blocks sign-up for everyone for up to an hour. That is the price of bounding mail
volume. With the /64 grouping one IPv6 host has one per-address budget, so it takes about 15 separate IPv4 addresses
or /64 networks (at 20 per hour each) to use up `register:all`. The API logs a WARNING
`global rate ceiling register:all reached` (at most once a minute per ceiling) when a global ceiling refuses a request:
alert on that line, and on either counter passing 50 % (`platform.rate_limits`). Size both ceilings from the expected
sign-up volume before launch (owner decision).

**Deferred (ACI-08 item e).** About 50 failed logins spread over many addresses still refuse a correct password, for
15 minutes, from an address the account has not used in 30 days. Closing this needs a one-time unlock link mailed to
the account's mailbox. That requires:

- a token table (a new migration);
- `POST /api/v1/auth/unlock`, which marks the address as known for the account;
- its own rate limit;
- the `mail:all` budget.

## 2. Keys and service tokens per component (`backend/src/aivision_backend/core/config.py`)

Each process loads only what it uses, from its own `AIV_KEYS_DIR` that only its service user can read:

| Process | Files in its AIV_KEYS_DIR | Start-up refuses |
|---|---|---|
| Public API (`load_settings("api")`) | `device_token.key`, `media_ticket.key` | `ai_lease.key`, `svc_*.key`, `svc_*.sha256`, any `AIV_SVC_*` variable |
| Internal API (`load_settings("internal")`) | `media_ticket.key`, `ai_lease.key`, `svc_media_agent.sha256`, `svc_ai_worker.sha256` | a plain token (`svc_*.key`, `AIV_SVC_*_TOKEN`), `device_token.key` |
| Media agent | `media_ticket.key`, plus its own token (`AIV_INTERNAL_TOKEN` or `svc_media_agent.key`) | a token shorter than 32 characters or with whitespace; an empty `AIV_AI_READER_IPS` |
| AI worker | its own token in `AIV_INTERNAL_TOKEN` | a missing token, or one shorter than 32 characters or with whitespace |

- **Key files** hold hex, at least 32 bytes.
- **Service tokens** are random, at least 32 characters, one per account, and never derived from a key. The internal
  API keeps only their hash and so cannot check their strength: the media agent and the AI worker check their own token
  at start-up in production. Make each token and its hash together with
  `python scripts/py/gen_service_token.py svc_media_agent --token-dir <media agent keys> --hash-dir <internal API keys>`
  (and the same for `svc_ai_worker`; load the worker's `.key` file into its `AIV_INTERNAL_TOKEN`). The script writes
  `<name>.key` (256 random bits, 43 characters) and `<name>.sha256` from one value, never overwrites without `--force`,
  and prints nothing secret.
- **The internal API keeps only the SHA-256** of each token (64 lower-case hex characters of the token's UTF-8 bytes,
  in `<name>.sha256` or `AIV_SVC_*_TOKEN_SHA256`). It compares the hash of the presented token in constant time, so
  the process that checks the tokens cannot replay them.
- **Rotation (current behaviour):** write the new token for the caller and the new hash for the internal API, then
  restart both. Keeping the previous hash valid for 24 hours (D-086) and per-node service accounts (D-150) are not
  built yet.

`load_settings("all")` loads everything. It exists for tests and tools and is never used by a server.

## 3. Request body limits

| App | Default | Larger limit |
|---|---|---|
| Public API | 64 KiB | 256 KiB for `/edge/v1` |
| Internal API | 16 KiB | 6 MiB for `POST /internal/v1/ai/events` |

- A declared `Content-Length` over the limit is answered before any byte is read.
- A streamed body is cut off at the limit.
- Both cases answer 413 `payload_too_large` (problem+json, with `x-request-id` and the security headers).
- The internal API refuses a caller without a known service token before reading the body.
- `EventIn.details` is limited to 16 KiB of JSON, 8 levels of nesting, no NaN or Infinity and no NUL.
- The internal API also refuses a known token on another account's routes (the media agent's token on
  `/internal/v1/ai/`, the AI worker's on `/internal/v1/media/`) with 403 before reading the body.
- An edge heartbeat is never refused for its `reported` state. The state is stored when it is at most 128 KiB of JSON
  that PostgreSQL can hold; otherwise a small marker `{"_dropped": {"reason", "bytes", "limit"}}` is stored instead and
  the API logs a warning (at most every 10 minutes per edge). `last_seen_at` and the version are always updated, so an
  edge with a large inventory or long error texts never shows as offline because of its report.
- A body the JSON parser cannot handle (nesting deeper than its limit, an integer over 4300 digits) is 422
  `validation_failed` problem+json, like any other malformed JSON.

## 4. Media agent settings (`media/agent/src/aivision_media_agent/app.py`, `hook.py`)

| Variable | Production | Meaning |
|---|---|---|
| `AIV_AI_READER_IPS` | **required** | Comma-separated IP addresses or CIDR networks of the AI workers' egress. An AI read ticket is accepted only from these addresses. The RTSP listener that edges publish to faces the internet, so the agent refuses to start in production when this is empty. `*` alone is the explicit allow-all, for a deployment that restricts the listener some other way. A malformed entry stops the start. |
| `AIV_KEYS_DIR` | required | `media_ticket.key` and, unless `AIV_INTERNAL_TOKEN` is set, `svc_media_agent.key`. |
| `AIV_INTERNAL_TOKEN` | optional | The agent's own service token (at least 32 characters, no whitespace). |
| `AIV_INTERNAL_URL`, `AIV_MEDIAMTX_API` | as needed | Internal API (default `http://127.0.0.1:8001`) and MediaMTX control API (default `http://127.0.0.1:9997`). |

The agent admits a view, AI or publish session only when MediaMTX sends a non-empty string session id, because the
per-viewer cap and every kick work on that id. After a MediaMTX upgrade, check that hook calls still carry `id` (the
agent answers 403 `no media session id` otherwise, and logs the denial).

## 5. Replacing an edge device

An edge may adopt a recorder whose edge was revoked only if the edge was **paired after** the revoke (AUTHZ-5: an older
edge at the site, possibly compromised, cannot win the adoption race). So the order is:

1. Revoke the old edge device in the dashboard.
2. Pair the replacement edge (or, if it was paired before the revoke, pair it again).

A replacement paired before the revoke gets 409 `recorder_owned_by_other_edge` with `reason: paired_before_unowned`
and a detail saying to pair it again; its recorder's cameras stay unpublished until then. A refused attempt is audited
as `recorder.takeover_refused` with the same reason (at most 10 rows per edge per hour). A dashboard "reassign
recorder" action that removes this ordering rule is a later feature.

## 6. Publish ticket renewal (edge pump)

The edge pump reconnects with a fresh publish ticket about one hour before its 24-hour ticket expires, so roughly once
a day per forwarding camera. MediaMTX closes every reader of the path when its publisher reconnects: live viewers of
that camera are dropped (the web player needs a retry until it reconnects on its own) and the AI reader is rebuilt at
the worker's next poll (within 10 s). The edge clock must be within one hour of the cloud's.
