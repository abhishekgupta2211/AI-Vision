# Customer web app (`aivision-web`)

Next 16 App Router, React 19, TypeScript 7, Tailwind 4. No other UI or data libraries. All data comes from the tenant
API; nothing is mocked.

## Pages

| Route | Purpose |
|---|---|
| `/register`, `/register/check-email`, `/register/complete?token=` | company registration, mailed link, name and password |
| `/login?next=` | sign in; `next` must normalise to a path of this site (`safeNext` in `lib/api.ts`) |
| `/dashboard` | counts of sites, edges online / paired, cameras, forwarding cameras |
| `/sites`, `/sites/[id]` | list, create, edit, delete (password re-check, `site_not_empty`), site edges and cameras |
| `/edges`, `/edges/pair?site=` or `?pairing=` | edge list (online / offline / revoked), rename, revoke; pairing flow |
| `/cameras`, `/cameras/[id]` | camera table, forwarding switch, rename; details and live view (WHEP) |

## Same-origin proxy

The browser only talks to this origin.

- `/api/*` is rewritten (`next.config.mjs`) to the tenant API (`AIV_API_ORIGIN`, default `http://127.0.0.1:8000`), so
  the `__Host-aiv_sid` cookie and the `X-AIV-Request: 1` CSRF header work unchanged. It is read when the config loads,
  so set it before `next build` when you use `next start`.
- `/media/<path>/whep` (POST, the offer) and `/media/<path>/whep/<session>` (PATCH, DELETE) are route handlers
  (`app/media`, `lib/media-proxy.ts`) that forward to MediaMTX (`AIV_MEDIA_ORIGIN`, read by the running server, default
  `http://127.0.0.1:8889`); the API returns `whep_url` values under `/media`. Only the Authorization, Content-Type and
  If-Match headers are forwarded (never the session cookie), nothing else MediaMTX serves (such as its HTML player
  pages) is reachable here, and the answers carry nosniff, no framing, no referrer and no-store.

## Run locally

API (dev cluster running, see `backend/`):

```
PYTHONPATH="D:/AI Vision/contracts/src;D:/AI Vision/backend/src" AIV_ENV=dev AIV_PUBLIC_APP_ORIGIN=http://localhost:3100 \
  AIV_MAIL_DIR="D:/AI Vision/.local/mail-web" "D:/AI Vision/.local/.venv/Scripts/python.exe" \
  -m uvicorn --factory aivision_backend.api.app:create_app --host 127.0.0.1 --port 8000 --no-proxy-headers
```

Web app, opened at http://localhost:3100 (not 127.0.0.1, because the API checks the Origin):

```
node node_modules/next/dist/bin/next dev -H 127.0.0.1 -p 3100
```

## Checks

```
node node_modules/next/dist/bin/next typegen && node_modules/.bin/tsc.cmd --noEmit
node_modules/.bin/biome.cmd check app lib components
scripts\aiv.ps1 heavy -Label web-build -- node "D:/AI Vision/frontend/apps/web/node_modules/next/dist/bin/next" build "D:/AI Vision/frontend/apps/web"
scripts\aiv.ps1 heavy -Label web-e2e -- .local\.venv\Scripts\python.exe -m pytest tests\e2e -q -s
```

Set `AIV_NEXT_CPUS=2` to cap build workers on this PC. The end-to-end tests (`tests/e2e`) start their own API on a
throwaway database, `next start` on port 3100 and, for live view, MediaMTX and FFmpeg with the synthetic clip.
`tests/e2e/test_web_units.py` checks `safeNext`, `whepResourceUrl` and `lib/clock.ts` with Node alone (no stack).

Expiry times from the API (pairing codes, viewer sessions) are compared with server time (`lib/clock.ts`, from the
API's `Date` header), never with the browser clock, which may be minutes off.
