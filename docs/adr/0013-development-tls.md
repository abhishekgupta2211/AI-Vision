# ADR 0013: Development TLS

- **Status:** Accepted
- **Date:** 2026-11-26
- **Source:** decision log entries below (the log is authoritative; this ADR records them for the repository history).

## Context and decision

- **D-093 Certificates** (P9): ACME with renewal at 1/3 remaining life and alert below 25 % life. MediaMTX reload by file watch (key, then cert, atomic rename). VM proof pending. *Why:* Certificate lifetimes shrink to 45 d. *Replaces:* Closes secops-C6; from secops-D17; replaces < 14 d alert.

## Consequences

Enforced by the tests named in the decisions and the acceptance matrix. A change needs a superseding decision and a new ADR revision.

## Spike P0-7 fact (2026-11-27, PASS-LOCAL, recorded fact only; docs/evidence/spikes/P0-7.json)

**Setup.** Caddy 2.11.9 runs with `caddy run`, `local_certs`, `skip_install_trust` and `persist_config off`. It binds 127.0.0.1:8443 and [::1]:8443 (h1, h2) and puts its admin API on 127.0.0.1:2019. It serves a static `https://app.localhost:8443/` (an `index.html` and a push-only `sw.js` that has only `push` and `notificationclick` listeners, no fetch listener and no cache). The certificate comes from Caddy's local CA, which this run created under `.local\spikes\P0-7\run\xdg-data`. Caddy logged "root certificate trust store installation disabled". A read-only search of all 47 Windows certificate stores (CurrentUser and LocalMachine) by thumbprint found neither the root nor the intermediate, before or after the run. The browser is the installed Edge 158.0.4370.33, run headless by Playwright 1.65.2 (`channel="msedge"`, sandbox kept), with one launch per variant. The test calls `navigator.serviceWorker.register('/sw.js')`. `PushManager.subscribe()` is never called, because it would contact the vendor push service (D-203).

**Fact.**
- **`ignore_https_errors=True`**, with a persistent temporary profile and also with Playwright's default off-the-record context: the page loads (200, `isSecureContext` true), but **registration is refused**. The error is `SecurityError: Failed to register a ServiceWorker for scope ('https://app.localhost:8443/') with script ('https://app.localhost:8443/sw.js'): An SSL certificate error occurred when fetching the script.` Edge did fetch the script: Caddy logged `GET /sw.js` 200 with `Service-Worker: script`. So the refusal is the browser's certificate rule for service-worker scripts, applied after the fetch. In Chromium, Playwright's option is the per-page CDP `Security.setIgnoreCertificateErrors`, and that does not reach this check.
- **`ignore_https_errors=False`**: navigation fails with `net::ERR_CERT_AUTHORITY_INVALID`. No HTTP request reaches Caddy, so `register()` has no page to run in.
- **Measurements only.** The worker registers and activates (about 20 ms to resolve, under 100 ms to `activated`) when the browser's certificate verifier is told to accept the chain. Either of two per-process switches does this, with no trust-store change:
  - `--ignore-certificate-errors-spki-list=<base64 SHA-256 SPKI of Caddy's local root and intermediate>`;
  - the blanket `--ignore-certificate-errors`.

  In both cases `pushManager.permissionState({userVisibleOnly: true})` is `prompt`.

**Consequences (recorded for P9; the decision log stays authoritative).** The dev CA alone does not give a service worker. It is still never installed in any trust store. A browser test that needs the push-only service worker (NOT-05) has to launch its test Edge with the SPKI allow-list of that run's Caddy CA. That is the narrowest option: one browser process, the CA's keys only. A real user's browser needs a certificate it trusts (D-093 ACME). Web push stays PROVIDER-DEPENDENT(P9) (D-203). Headed Edge was not tested.
