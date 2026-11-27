"""Spike P0-7 (G0-full, recorded fact only): does a push-only service worker register in the installed Microsoft Edge
when the page is served by Caddy with a certificate from Caddy's local development CA, which is never installed in any
trust store? (docs/phases/PHASE0_SPIKES.md section 3; D-015, D-203.)

Set-up (one PC, loopback only):
  Caddy 2.11.9 ('caddy run', foreground) on 127.0.0.1:8443 and [::1]:8443 (h1, h2; admin 127.0.0.1:2019): site
  https://app.localhost:8443 is a static file_server over .local\\spikes\\P0-7\\run\\site (index.html and a push-only
  sw.js: push and notificationclick listeners only, no fetch listener, no caches). Certificates come from Caddy's local
  CA, which this run creates under .local\\spikes\\P0-7\\run\\xdg-data (XDG_DATA_HOME/XDG_CONFIG_HOME/XDG_CACHE_HOME set
  for the Caddy process only) with local_certs + skip_install_trust; auto_https disable_redirects, default_bind
  127.0.0.1 ::1, persist_config off. Never 'caddy trust' or 'caddy start'.
  Headless Edge through Playwright (channel msedge, sandbox kept, no browser download), one launch per variant:
    main     persistent temporary profile (a regular, non-incognito profile in a fresh folder under the run folder),
             ignore_https_errors=True
    strict   the same with ignore_https_errors=False (a certificate error is expected)
  and, as measurements only (no proof depends on them):
    incognito    Playwright's default throwaway (off-the-record) context, ignore_https_errors=True
    spki-list    persistent profile, ignore_https_errors=False, --ignore-certificate-errors-spki-list=<SHA-256 SPKI of
                 Caddy's local root and intermediate> (a per-process allow-list; no trust store involved)
    ignore-switch  persistent profile, ignore_https_errors=False, --ignore-certificate-errors
  Each variant opens https://app.localhost:8443/ and calls navigator.serviceWorker.register('/sw.js'), records the
  outcome exactly (resolved and activated, or the rejection's name and message), then unregisters. PushManager.subscribe
  is never called (it would contact the browser vendor's push service; web push is PROVIDER-DEPENDENT, D-203).

Proofs (the fact itself is not pass/fail): Caddy serves both files from its own CA, which Windows does not trust; the CA
is in no Windows certificate store before or after; the outcome with ignore_https_errors=True is recorded; the result
with ignore_https_errors=False is a certificate error; Caddy's access log agrees with what the browser reported;
loopback-only listeners; no new firewall rule; clean-up.

Run (PowerShell): Set-Location 'D:\\AI Vision'; $env:PYTHONPATH='D:\\AI Vision\\tests\\spikes'
  & .\\scripts\\aiv.ps1 heavy -Label P0-7 -- 'D:\\AI Vision\\.local\\.venv\\Scripts\\python.exe' -m pytest
    'D:\\AI Vision\\tests\\spikes\\test_p0_7_service_worker.py' -q -p no:cacheprovider -s
then: python tests\\spikes\\test_p0_7_service_worker.py --merge-run .local\\runs\\P0-7-<utc>.json
Writes docs\\evidence\\spikes\\P0-7.json. Runtime files: .local\\spikes\\P0-7 (git-ignored).
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import shutil
import ssl
import sys
import time
from pathlib import Path

import psutil
import pytest

import cloud_edge_helpers as ce
import footprint_helpers as fh
import media_helpers as mh
import whep_client as wc
from evidence import ROOT, Evidence, utc

SPIKE = ROOT / ".local" / "spikes" / "P0-7"
RUN = SPIKE / "run"
SITE = RUN / "site"
ACCESS_LOG = RUN / "caddy-access.log"
XDG = {"XDG_DATA_HOME": str(RUN / "xdg-data"), "XDG_CONFIG_HOME": str(RUN / "xdg-config"), "XDG_CACHE_HOME": str(RUN / "xdg-cache")}
CA_DIR = RUN / "xdg-data" / "caddy" / "pki" / "authorities" / "local"
ROOT_CRT, INTER_CRT = CA_DIR / "root.crt", CA_DIR / "intermediate.crt"
HOST, PORT = "app.localhost", 8443
ORIGIN = f"https://{HOST}:{PORT}"
ADMIN = "127.0.0.1:2019"
PORTS = [8443, 2019]
CADDY_TCP = {"127.0.0.1:8443", "::1:8443", "127.0.0.1:2019"}
EVIDENCE_JSON = ROOT / "docs" / "evidence" / "spikes" / "P0-7.json"
READY_TIMEOUT_MS = 10000
HEAVY_PROOF = "heavy-lock run record: guard passed before the run and the RAM guard did not mark the run PARTIAL"
STATE: dict = {"variants": {}}
HOST_IPS: list[str] = []

EV = Evidence("P0-7", "Does a push-only service worker register in the installed Microsoft Edge (headless, Playwright channel msedge, "
                      "temporary profile) on https://app.localhost:8443 served by Caddy 2.11.9 with a certificate from Caddy's local "
                      "development CA, which is never installed in any trust store: with ignore_https_errors=True, and with "
                      "ignore_https_errors=False?",
              simulated=["web app: a static index.html + sw.js served by Caddy stands in for next start",
                         "headless Edge stands in for a test window"])

INDEX_HTML = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>aiv P0-7</title></head>
<body><p>Technobren AI Vision spike P0-7 test page: push-only service worker under Caddy's local CA (no product code).</p></body></html>
"""

# Push-only service worker (NOT-05 design rules: no fetch listener, no cache; generic notification text).
SW_JS = """// Technobren AI Vision spike P0-7: push-only service worker (no fetch listener, no caches).
self.AIV_SW = { kind: 'push-only', spike: 'P0-7', version: 1 };
self.addEventListener('push', (event) => {
  event.waitUntil(self.registration.showNotification('Technobren AI Vision', { body: 'New event', tag: 'aiv-p0-7' }));
});
self.addEventListener('notificationclick', (event) => {
  event.notification.close();
});
"""

REGISTER_JS = r"""async ({ readyTimeoutMs }) => {
  const r1 = (x) => Math.round(x * 10) / 10;
  const out = { href: location.href, origin: location.origin, isSecureContext: window.isSecureContext,
    serviceWorkerInNavigator: 'serviceWorker' in navigator, pushManagerInWindow: 'PushManager' in window,
    notificationPermission: ('Notification' in window) ? Notification.permission : null, userAgent: navigator.userAgent };
  if (!out.serviceWorkerInNavigator) { out.outcome = 'navigator.serviceWorker missing'; return out; }
  const t0 = performance.now();
  let reg = null;
  try {
    reg = await navigator.serviceWorker.register('/sw.js');
    out.outcome = 'resolved';
  } catch (e) {
    out.outcome = 'rejected';
    out.error = { name: e && e.name, message: e && e.message, string: String(e) };
  }
  out.register_ms = r1(performance.now() - t0);
  if (!reg) return out;
  const st = (w) => (w ? w.state : null);
  const w0 = reg.installing || reg.waiting || reg.active;
  out.at_resolve = { scope: reg.scope, installing: st(reg.installing), waiting: st(reg.waiting), active: st(reg.active),
    scriptURL: w0 ? w0.scriptURL : null, updateViaCache: reg.updateViaCache };
  const deadline = performance.now() + readyTimeoutMs;
  const ready = await Promise.race([navigator.serviceWorker.ready.then(() => 'ready'),
    new Promise((res) => setTimeout(() => res('timeout'), readyTimeoutMs))]);
  while (ready === 'ready' && !(reg.active && reg.active.state === 'activated') && performance.now() < deadline) {
    await new Promise((res) => setTimeout(res, 50));
  }
  out.ready = ready;
  out.active_state = st(reg.active);
  out.activated_ms = (reg.active && reg.active.state === 'activated') ? r1(performance.now() - t0) : null;
  const r2 = await navigator.serviceWorker.getRegistration('/');
  out.getRegistration = r2 ? { scope: r2.scope, active: st(r2.active), activeScript: r2.active ? r2.active.scriptURL : null } : null;
  out.registrations = (await navigator.serviceWorker.getRegistrations()).length;
  out.controller = navigator.serviceWorker.controller ? navigator.serviceWorker.controller.scriptURL : null;
  out.pushManagerOnRegistration = !!reg.pushManager;
  try { out.pushPermissionState = await reg.pushManager.permissionState({ userVisibleOnly: true }); }
  catch (e) { out.pushPermissionState = 'error ' + e.name + ': ' + e.message; }
  try { out.existingSubscription = (await reg.pushManager.getSubscription()) !== null; }
  catch (e) { out.existingSubscription = 'error ' + e.name + ': ' + e.message; }
  return out;
}"""

UNREGISTER_JS = """async () => { const r = await navigator.serviceWorker.getRegistration('/'); return r ? await r.unregister() : null; }"""


# ---------------------------------------------------------------------------------------------------------------
# helpers


def s(obj) -> str:
    """Evidence-safe text: this PC's own LAN/IPv6 addresses removed."""
    text = obj if isinstance(obj, str) else json.dumps(obj, default=str)
    return wc.redact_host_addresses(text, HOST_IPS)


def sj(obj):
    return json.loads(s(json.dumps(obj, default=str)))


def _der_tlv(b: bytes, i: int) -> tuple[int, int, int]:
    """(tag, content start, end) of the DER TLV at offset i."""
    tag = b[i]
    n = b[i + 1]
    i += 2
    if n & 0x80:
        k = n & 0x7F
        n = int.from_bytes(b[i:i + k], "big")
        i += k
    return tag, i, i + n


def spki_der(cert_der: bytes) -> bytes:
    """The SubjectPublicKeyInfo TLV of an X.509 certificate (minimal DER walk: version?, serial, sigalg, issuer, validity,
    subject, SPKI)."""
    _, c, _ = _der_tlv(cert_der, 0)
    _, i, _ = _der_tlv(cert_der, c)
    tag, _, end = _der_tlv(cert_der, i)
    if tag == 0xA0:
        i = end
    for _ in range(5):
        _, _, i = _der_tlv(cert_der, i)
    _, _, end = _der_tlv(cert_der, i)
    return cert_der[i:end]


def cert_der(path: Path) -> bytes:
    return ssl.PEM_cert_to_DER_cert(path.read_text(encoding="ascii"))


def spki_b64(der: bytes) -> str:
    """Base64 SHA-256 of the SPKI (the format of Chromium's --ignore-certificate-errors-spki-list)."""
    return base64.b64encode(hashlib.sha256(spki_der(der)).digest()).decode()


def openssl_spki_b64(crt: Path, tag: str) -> str | None:
    """Cross-check of spki_b64 with Git's OpenSSL: x509 -pubkey, then pkey -pubin -outform DER (the DER SPKI)."""
    pub, der = RUN / f"{tag}.pub.pem", RUN / f"{tag}.spki.der"
    rc1, _, _ = mh.run_tool(f"openssl-pubkey-{tag}", [ce.OPENSSL_EXE, "x509", "-in", crt.as_posix(), "-pubkey", "-noout", "-out", pub.as_posix()], RUN, 60)
    rc2, _, _ = mh.run_tool(f"openssl-spki-{tag}", [ce.OPENSSL_EXE, "pkey", "-pubin", "-in", pub.as_posix(), "-outform", "DER", "-out", der.as_posix()], RUN, 60)
    if rc1 != 0 or rc2 != 0 or not der.is_file():
        return None
    return base64.b64encode(hashlib.sha256(der.read_bytes()).digest()).decode()


def json_msg(line: str) -> str:
    try:
        return json.loads(line).get("msg") or line
    except ValueError:
        return line


def rel(p: str | None) -> str | None:
    if not p:
        return p
    try:
        return str(Path(p).relative_to(ROOT))
    except ValueError:
        return p


def caddyfile() -> str:
    """Loopback-only Caddy (same global options as footprint_helpers.caddyfile) with one static site and a JSON access log."""
    return (
        "{\n"
        f"\tadmin {ADMIN}\n"
        "\tpersist_config off\n"
        "\tauto_https disable_redirects\n"
        "\tlocal_certs\n"
        "\tskip_install_trust\n"
        "\tdefault_bind 127.0.0.1 ::1\n"
        "\tgrace_period 3s\n"
        "\tservers {\n"
        "\t\tprotocols h1 h2\n"
        "\t}\n"
        "}\n\n"
        f"{HOST}:{PORT} {{\n"
        f"\troot * \"{SITE.as_posix()}\"\n"
        "\theader Cache-Control \"no-store\"\n"
        "\tlog {\n"
        f"\t\toutput file \"{ACCESS_LOG.as_posix()}\"\n"
        "\t\tformat json\n"
        "\t}\n"
        "\tfile_server\n"
        "}\n"
    )


def cert_store_search(thumbprints: list[str], tag: str) -> dict:
    """Read-only search of every certificate store under Cert:\\CurrentUser and Cert:\\LocalMachine for the given SHA-1
    thumbprints and for any certificate whose subject names 'Caddy Local Authority'. Changes nothing."""
    tl = ",".join(f"'{t}'" for t in thumbprints)
    ps = ("$t=@(" + tl + "); "
          "$all=@(Get-ChildItem -Path Cert:\\ -Recurse -ErrorAction SilentlyContinue | "
          "Where-Object { $_ -is [System.Security.Cryptography.X509Certificates.X509Certificate2] }); "
          "$stores=@(Get-ChildItem -Path Cert:\\CurrentUser, Cert:\\LocalMachine -ErrorAction SilentlyContinue).Count; "
          "$hits=@($all | Where-Object { $t -contains $_.Thumbprint } | ForEach-Object { ($_.PSParentPath -replace '^.*::','') + '|' + $_.Thumbprint }); "
          "$caddy=@($all | Where-Object { $_.Subject -like '*Caddy Local Authority*' } | "
          "ForEach-Object { ($_.PSParentPath -replace '^.*::','') + '|' + $_.Thumbprint + '|' + $_.Subject }); "
          "[pscustomobject]@{certificates_seen=$all.Count; stores=$stores; thumbprint_hits=$hits; caddy_subject_hits=$caddy} | ConvertTo-Json -Compress")
    t = time.monotonic()
    rc, so, se = mh.run_tool(f"cert-store-{tag}", ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", ps], RUN, 180)
    try:
        d = json.loads(so.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return {"error": f"rc={rc} {se.strip()[-300:]}"}
    for k in ("thumbprint_hits", "caddy_subject_hits"):
        v = d.get(k)
        d[k] = [] if v is None else ([v] if isinstance(v, str) else list(v))
    d["elapsed_s"] = round(time.monotonic() - t, 1)
    return d


def stack_pids() -> dict[int, str]:
    out = {p.pid: p.name for p in list(mh._PROCS) if p.alive()}
    out.update(wc.browser_tree())
    out[os.getpid()] = "spike-python"
    return out


def edge_net(summary: dict) -> dict:
    """Edge's sockets from a NetSampler summary, without remote internet addresses (counts and ports only)."""
    edge = lambda lab: wc.is_edge_label(lab) or lab.startswith("playwright")  # noqa: E731
    rem = {}
    for lab, addrs in summary.get("tcp_remote", {}).items():
        if not edge(lab):
            continue
        lb = [a for a in addrs if wc.is_loopback(a.rsplit(":", 1)[0])]
        nl = [a for a in addrs if not wc.is_loopback(a.rsplit(":", 1)[0])]
        rem[lab] = {"loopback": sorted(lb), "non_loopback_count": len(nl), "non_loopback_ports": sorted({a.rsplit(":", 1)[1] for a in nl})}
    return {"udp_sockets": [f"{x['process']} {wc.redact_address(x['laddr'].rsplit(':', 1)[0])}:{x['laddr'].rsplit(':', 1)[1]}"
                            for x in summary["udp_sockets"] if edge(x["process"])],
            "tcp_listeners": [f"{x['process']} {x['laddr']}" for x in summary["tcp_listeners"] if edge(x["process"])],
            "tcp_remote": rem}


def access_log() -> list[dict]:
    out = []
    for ln in ACCESS_LOG.read_text(encoding="utf-8", errors="replace").splitlines() if ACCESS_LOG.is_file() else []:
        try:
            j = json.loads(ln)
        except ValueError:
            continue
        rq = j.get("request") or {}
        hd = {k.lower(): v for k, v in (rq.get("headers") or {}).items()}
        out.append({"ts": j.get("ts"), "method": rq.get("method"), "uri": rq.get("uri"), "status": j.get("status"), "proto": rq.get("proto"),
                    "remote_ip": rq.get("remote_ip"), "service_worker_header": (hd.get("service-worker") or [None])[0],
                    "sec_fetch_dest": (hd.get("sec-fetch-dest") or [None])[0], "content_type": ((j.get("resp_headers") or {}).get("Content-Type") or [None])[0],
                    "tls_server_name": (rq.get("tls") or {}).get("server_name")})
    return out


def log_in_window(entries: list[dict], t0: float, t1: float) -> list[dict]:
    return [{k: v for k, v in e.items() if k != "ts"} for e in entries if e.get("ts") is not None and t0 - 0.5 <= e["ts"] <= t1 + 0.5]


def _same_process(pid: int, ct: float) -> bool:
    try:
        return abs(psutil.Process(pid).create_time() - ct) < 0.01
    except psutil.Error:
        return False


def _rmtree(p: Path, attempts: int = 10) -> bool:
    for _ in range(attempts):
        if not p.exists():
            return True
        shutil.rmtree(p, ignore_errors=True)
        if not p.exists():
            return True
        time.sleep(0.5)
    return not p.exists()


# ---------------------------------------------------------------------------------------------------------------
# one Edge launch


def run_variant(name: str, *, persistent: bool, ignore: bool, args: list[str] | None = None) -> dict:
    """Launch headless Edge for one variant, open ORIGIN/, call register('/sw.js') if the page loads, record everything,
    unregister, close, kill any survivor of the session's process tree and remove the temporary profile."""
    from playwright.sync_api import Error as PwError
    from playwright.sync_api import sync_playwright
    args = list(args or [])
    rec: dict = {"variant": name, "context": "persistent temporary profile (regular, non-incognito)" if persistent
                 else "Playwright default context (off-the-record) in Playwright's temporary profile",
                 "ignore_https_errors": ignore, "switches_requested": args, "utc_start": utc()}
    profile = RUN / f"profile-{name}" if persistent else None
    if profile is not None:
        _rmtree(profile)
    seen: dict[int, tuple[str, float]] = {}
    sw_events: list[dict] = []
    console: list[str] = []
    pw = browser = ctx = None
    t_wall0, t0 = time.time(), time.monotonic()

    def track() -> None:
        for pid, lab in wc.browser_tree().items():
            if pid not in seen:
                try:
                    seen[pid] = (lab, psutil.Process(pid).create_time())
                except psutil.Error:
                    pass
    try:
        pw = sync_playwright().start()
        common = {"channel": "msedge", "headless": True, "args": args, "chromium_sandbox": True, "timeout": 60000}
        if persistent:
            ctx = pw.chromium.launch_persistent_context(str(profile), ignore_https_errors=ignore, **common)
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
        else:
            browser = pw.chromium.launch(**common)
            ctx = browser.new_context(ignore_https_errors=ignore)
            page = ctx.new_page()
        rec["launch_s"] = round(time.monotonic() - t0, 3)
        ctx.on("serviceworker", lambda w: sw_events.append({"t_s": round(time.monotonic() - t0, 3), "url": w.url}))
        page.on("console", lambda m: console.append(f"{m.type}: {m.text}"[:300]) if len(console) < 50 else None)
        page.on("pageerror", lambda e: console.append(f"pageerror: {e}"[:300]) if len(console) < 50 else None)
        track()
        cmd: list[str] = []
        for pid, (lab, _) in seen.items():
            if lab == "msedge:browser":
                try:
                    cmd = psutil.Process(pid).cmdline()
                except psutil.Error:
                    pass
        rec["switches_on_cmdline"] = [a for a in cmd if a in args]
        rec["sandbox_kept"] = bool(cmd) and "--no-sandbox" not in cmd
        rec["headless"] = any(a.startswith("--headless") for a in cmd)
        pw_profile = next((a.split("=", 1)[1].strip('"') for a in cmd if a.startswith("--user-data-dir=")), None)
        rec["user_data_dir"] = rel(pw_profile)
        try:
            cdp = ctx.new_cdp_session(page)
            v = cdp.send("Browser.getVersion")
            cdp.detach()
            rec["browser_version"] = {"product": v.get("product"), "userAgent": v.get("userAgent")}
        except Exception as e:  # noqa: BLE001 - informational
            rec["browser_version"] = {"error": f"{type(e).__name__}: {str(e)[:200]}"}
        nav: dict = {}
        tn = time.monotonic()
        try:
            resp = page.goto(ORIGIN + "/", wait_until="load", timeout=20000)
            nav = {"ok": True, "status": resp.status if resp else None, "url": page.url, "s": round(time.monotonic() - tn, 3)}
            try:
                sec = resp.security_details() if resp else None
                nav["security_details"] = {k: sec.get(k) for k in ("protocol", "subjectName", "issuer", "validFrom", "validTo")} if sec else None
            except Exception as e:  # noqa: BLE001 - informational
                nav["security_details"] = f"{type(e).__name__}: {str(e)[:120]}"
        except PwError as e:
            lines = str(e).splitlines()
            nav = {"ok": False, "error": lines[0] if lines else str(e), "call_log": [ln.strip() for ln in lines[1:8]],
                   "page_url_after": page.url, "s": round(time.monotonic() - tn, 3)}
            m = re.search(r"net::(ERR_[A-Z_]+)", str(e))
            nav["net_error"] = m.group(1) if m else None
        rec["navigation"] = nav
        track()
        if nav.get("ok"):
            rec["register"] = page.evaluate(REGISTER_JS, {"readyTimeoutMs": READY_TIMEOUT_MS})
            if rec["register"].get("outcome") == "resolved":
                end = time.monotonic() + 5
                workers = []
                while time.monotonic() < end:
                    workers = [w for w in ctx.service_workers if w.url.endswith("/sw.js")]
                    if workers:
                        break
                    time.sleep(0.1)
                rec["playwright_service_workers"] = [w.url for w in ctx.service_workers]
                if workers:
                    try:
                        rec["worker_eval"] = workers[0].evaluate(
                            "() => ({ AIV_SW: self.AIV_SW || null, scope: self.registration.scope, hasPushManager: !!self.registration.pushManager, "
                            "isSecureContext: self.isSecureContext })")
                    except Exception as e:  # noqa: BLE001 - recorded
                        rec["worker_eval"] = {"error": f"{type(e).__name__}: {str(e)[:200]}"}
                try:
                    rec["unregister"] = page.evaluate(UNREGISTER_JS)
                except Exception as e:  # noqa: BLE001 - recorded
                    rec["unregister"] = f"{type(e).__name__}: {str(e)[:200]}"
        else:
            rec["register"] = {"outcome": "not called", "reason": "no document from " + ORIGIN + " loaded, so register() has no page to run in"}
        rec["serviceworker_events"] = sw_events
        rec["console"] = console
        track()
    except Exception as e:  # noqa: BLE001 - recorded; the proof decides
        rec["harness_error"] = f"{type(e).__name__}: {str(e)[:600]}"
    finally:
        close: dict = {"errors": []}
        for nm, fn in (("context", lambda: ctx and ctx.close()), ("browser", lambda: browser and browser.close()),
                       ("driver", lambda: pw and pw.stop())):
            try:
                fn()
            except Exception as e:  # noqa: BLE001 - recorded
                close["errors"].append(f"{nm}: {type(e).__name__}: {str(e)[:200]}")
        end = time.monotonic() + 15
        alive: list[int] = []
        while time.monotonic() < end:
            alive = [pid for pid, (_, ct) in seen.items() if _same_process(pid, ct)]
            if not alive:
                break
            time.sleep(0.25)
        killed = []
        for pid in alive:
            try:
                psutil.Process(pid).kill()
                killed.append(f"{seen[pid][0]} pid={pid}")
            except psutil.Error:
                pass
        close["processes_tracked"] = len(seen)
        close["labels_tracked"] = sorted({lab for lab, _ in seen.values()})
        close["left_after_close_killed"] = killed
        if profile is not None:
            close["profile_removed"] = _rmtree(profile)
        elif rec.get("user_data_dir"):
            p = Path(rec["user_data_dir"])
            p = p if p.is_absolute() else ROOT / p
            time.sleep(0.5)
            close["playwright_temp_profile_removed"] = not p.exists()
        rec["close"] = close
        rec["utc_end"] = utc()
        rec["wall_s"] = round(time.monotonic() - t0, 3)
        rec["_t"] = (t_wall0, time.time())
    return rec


def outcome_line(rec: dict) -> str:
    nav, reg = rec.get("navigation") or {}, rec.get("register") or {}
    if rec.get("harness_error"):
        return f"harness error: {rec['harness_error'][:200]}"
    if not nav.get("ok"):
        return f"page did not load ({nav.get('error')}); register() not called"
    if reg.get("outcome") == "resolved":
        return (f"register() resolved in {reg.get('register_ms')} ms; worker {reg.get('active_state')} "
                f"(scope {(reg.get('at_resolve') or {}).get('scope')}); pushManager.permissionState {reg.get('pushPermissionState')!r}")
    if reg.get("outcome") == "rejected":
        e = reg.get("error") or {}
        return f"register() rejected after {reg.get('register_ms')} ms with {e.get('name')}: {(e.get('message') or '').rstrip('.')}"
    return f"register() outcome: {reg.get('outcome')}"


# ---------------------------------------------------------------------------------------------------------------
# fixture


@pytest.fixture(scope="session", autouse=True)
def stack():
    if RUN.exists():
        _rmtree(RUN)
    SITE.mkdir(parents=True)
    (SITE / "index.html").write_bytes(INDEX_HTML.encode("utf-8"))
    (SITE / "sw.js").write_bytes(SW_JS.encode("utf-8"))
    HOST_IPS[:] = wc.host_addresses()
    m = EV.doc["measurements"]
    m["ports_busy_before_start"] = mh.listeners_on_ports(PORTS)
    rc, so, _ = mh.run_tool("caddy-version", [fh.CADDY_EXE, "version"], RUN, 30)
    EV.doc["env"]["tools"] = {"caddy": so.strip().split(" ")[0] if so.strip() else None, "edge_installed": wc.edge_file_version(),
                              "playwright": wc.playwright_version()}
    EV.doc["env"]["ram_total_mb"] = round(psutil.virtual_memory().total / 1048576)
    m["site"] = {"index.html_sha256": hashlib.sha256(INDEX_HTML.encode()).hexdigest(), "sw.js": SW_JS.splitlines(),
                 "sw_listeners": sorted(set(re.findall(r"addEventListener\('(\w+)'", SW_JS)))}
    STATE["fw_before"] = wc.firewall_rule_counts(RUN)
    sampler = wc.NetSampler(stack_pids, 0.25).start()
    STATE["sampler"] = sampler
    try:
        yield
    finally:
        stop_caddy()
        mh.stop_all()
        sampler.stop()
        m.setdefault("cleanup", cleanup_report())
        write_evidence()


def stop_caddy() -> dict:
    rep: dict = {}
    caddy = STATE.get("caddy")
    if caddy is not None and caddy.alive():
        rep["admin_stop_status"] = fh.http_post(f"http://{ADMIN}/stop")
        rep["exit_code"] = caddy.wait(15)
    rep["terminated"] = mh.stop_all()
    STATE.setdefault("caddy_stop", rep)
    return rep


def cleanup_report() -> dict:
    time.sleep(1.0)
    root = str(ROOT).lower()
    left = []
    for p in psutil.process_iter(["name", "pid", "exe"]):
        try:
            n = (p.info["name"] or "").lower()
            if n == "caddy.exe" and root in (p.info["exe"] or "").lower():
                left.append(f"caddy.exe pid={p.info['pid']}")
            elif n == "msedge.exe" and any(str(RUN).lower() in a.lower() or wc.PROFILE_PREFIX in a for a in p.cmdline()):
                left.append(f"msedge.exe pid={p.info['pid']}")
        except psutil.Error:
            pass
    ports = mh.listeners_on_ports(PORTS)
    tree = wc.browser_tree()
    profiles = sorted(p.name for p in RUN.glob("profile-*")) if RUN.exists() else []
    return {"processes_left": left, "listeners_left": ports, "browser_tree_left": tree, "persistent_profiles_left": profiles,
            "playwright_temp_profiles_left": sorted(p.name for p in (ROOT / ".local" / "tmp").glob(wc.PROFILE_PREFIX + "*")),
            "clean": not left and not ports and not tree and not profiles}


def write_evidence() -> None:
    vs = STATE["variants"]
    main, strict = vs.get("main") or {}, vs.get("strict") or {}
    extra = {k: outcome_line(v) for k, v in vs.items() if k not in ("main", "strict")}
    EV.doc["adr"] = "docs/adr/0013-development-tls.md"
    EV.doc["notes"] = (
        "Caddy 2.11.9 ran with 'caddy run' (never start/trust) and XDG_DATA_HOME/XDG_CONFIG_HOME/XDG_CACHE_HOME under "
        ".local\\spikes\\P0-7\\run (set for the Caddy process only), local_certs, skip_install_trust, persist_config off, auto_https "
        "disable_redirects, default_bind 127.0.0.1 ::1, protocols h1 h2, admin 127.0.0.1:2019; the site is a static file_server "
        "(index.html and sw.js), not next start: registration depends on the origin, the certificate and the script response, "
        "not on the app behind Caddy. The local CA (root + intermediate) was created by this run and is throwaway. Edge was "
        "driven headless by Playwright (channel msedge, sandbox kept, no browser download); headed Edge was not tested (it "
        "shows an interstitial instead of failing navigation). app.localhost resolves to loopback inside Edge itself (no hosts "
        "file change). register() is called from page.evaluate in the page's main world, which is equivalent to a page script. "
        "PushManager.subscribe() was deliberately not called: it needs the browser vendor's push service on the internet "
        "(D-203, PROVIDER-DEPENDENT P9); permissionState() and getSubscription() are local calls. Each SW registration was "
        "unregistered and every temporary profile removed. Supplementary variants (measurements.variants: incognito, "
        "spki-list, ignore-switch) are measurements only. Edge's own UDP sockets and outbound connections are in "
        "measurements.edge_sockets (remote internet addresses reduced to counts and ports); this PC's LAN/IPv6 addresses "
        "are redacted.")
    EV.doc["notes"] += (
        " Playwright 1.65.2 implements ignore_https_errors for Chromium by sending the CDP command "
        "Security.setIgnoreCertificateErrors {ignore: true} to each page session (read from the installed driver bundle, "
        "playwright/driver/package/lib/coreBundle.js); the two supplementary switches act in the browser's certificate "
        "verifier instead.")
    failed = [p["name"] for p in EV.doc["proofs"] if not p["pass"]]
    main_log = (EV.doc["measurements"].get("access_log") or {}).get("by_variant", {}).get("main") or []
    fetched = any(e.get("uri") == "/sw.js" and e.get("status") == 200 and e.get("service_worker_header") == "script" for e in main_log)
    why = ""
    if (main.get("register") or {}).get("outcome") == "rejected" and fetched:
        why = (" (Edge did fetch the script: Caddy logged GET /sw.js 200 with 'Service-Worker: script', so the rejection is the "
               "browser's certificate rule for service-worker scripts, applied after the fetch, not a failed request)")
    if EV.doc["proofs"] and not failed:
        verdict = (f"Recorded fact (headless Edge {wc.edge_file_version()}, Caddy local CA not trusted by Windows): with "
                   f"ignore_https_errors=True the page loads but {outcome_line(main)}{why}. With ignore_https_errors=False, "
                   f"{outcome_line(strict)}. Supplementary measurements: " + "; ".join(f"{k}: {v}" for k, v in extra.items()) + ".")
    else:
        verdict = "Fact not recorded cleanly; failed proofs: " + "; ".join(failed)
    m = EV.doc["measurements"]
    m["variants"] = {k: {kk: vv for kk, vv in v.items() if kk != "_t"} for k, v in vs.items()}
    doc = sj(EV.doc)
    EV.doc.clear()
    EV.doc.update(doc)
    path = EV.write("PASS-LOCAL", verdict)
    print(f"evidence -> {path}")


# ---------------------------------------------------------------------------------------------------------------
# tests


def test_caddy_serves_page_and_sw_from_untrusted_local_ca():
    m = EV.doc["measurements"]
    cdir = RUN / "caddy"
    cdir.mkdir(parents=True, exist_ok=True)
    cf = cdir / "Caddyfile"
    cf.write_bytes(caddyfile().encode("utf-8"))
    t = time.monotonic()
    caddy = mh.Proc("caddy", [fh.CADDY_EXE, "run", "--config", cf, "--adapter", "caddyfile"], RUN, cwd=cdir, env=XDG)
    STATE["caddy"] = caddy
    if not mh.wait_tcp("127.0.0.1", PORT, 60, proc=caddy):
        raise RuntimeError(f"caddy did not listen: {caddy.stderr_text()[-1500:]}")
    end = time.monotonic() + 40
    verified: dict = {}
    while time.monotonic() < end:
        if ROOT_CRT.exists():
            verified = fh.tls_probe_sni("127.0.0.1", PORT, HOST, ROOT_CRT, True)
            if verified.get("ok"):
                break
        time.sleep(0.5)
    m["caddy_ready_s"] = round(time.monotonic() - t, 2)
    socks = mh.process_sockets(caddy.pid)
    win = fh.tls_probe_sni("127.0.0.1", PORT, HOST, None, True)
    v6 = fh.tls_probe_sni("::1", PORT, HOST, ROOT_CRT, True) if ROOT_CRT.exists() else {"ok": False, "error": "no root"}
    ctx = fh.tls_context(ROOT_CRT if verified.get("ok") else None)
    idx = fh.https_get(HOST, "/", ctx)
    sw = fh.https_get(HOST, "/sw.js", ctx)
    sw_ct = (sw.get("headers") or {}).get("content-type", "")
    ders = {"root": cert_der(ROOT_CRT), "intermediate": cert_der(INTER_CRT)} if ROOT_CRT.exists() and INTER_CRT.exists() else {}
    ca = {k: {"sha1_thumbprint": hashlib.sha1(d).hexdigest().upper(), "sha256": hashlib.sha256(d).hexdigest(), "spki_sha256_b64": spki_b64(d)}
          for k, d in ders.items()}
    for k, crt in (("root", ROOT_CRT), ("intermediate", INTER_CRT)):
        if k in ca:
            ca[k]["spki_sha256_b64_openssl"] = openssl_spki_b64(crt, k)
    STATE["ca"] = ca
    trust_log = [ln for ln in caddy.stderr_text().splitlines() if "trust" in ln.lower()]
    m["caddy"] = {"listeners": socks, "caddyfile": cf.read_text(encoding="utf-8").splitlines(), "xdg": {k: str(Path(v).relative_to(ROOT)) for k, v in XDG.items()},
                  "ca_files": {k: str(p.relative_to(ROOT)) for k, p in (("root", ROOT_CRT), ("intermediate", INTER_CRT)) if p.exists()},
                  "ca": ca, "trust_log_lines": [json_msg(x) for x in trust_log][:5],
                  "tls_verified_with_caddy_root": verified, "tls_ipv6_verified_with_caddy_root": v6, "tls_against_windows_store": win,
                  "get_index": {k: v for k, v in idx.items() if k not in ("body", "headers")} | {"content_type": (idx.get("headers") or {}).get("content-type")},
                  "get_sw": {k: v for k, v in sw.items() if k not in ("body", "headers")} | {"content_type": sw_ct,
                                                                                             "cache_control": (sw.get("headers") or {}).get("cache-control")}}
    spki_ok = all(c.get("spki_sha256_b64") == c.get("spki_sha256_b64_openssl") for c in ca.values()) and len(ca) == 2
    ok = (verified.get("ok") and v6.get("ok") and win.get("ok") is False and "CERTIFICATE_VERIFY_FAILED" in (win.get("error") or "")
          and idx.get("status") == 200 and sw.get("status") == 200 and sw.get("body") == SW_JS.encode("utf-8")
          and re.match(r"^(text|application)/(x-)?javascript", sw_ct or "") is not None
          and set(socks["tcp_listen"]) == CADDY_TCP and socks["udp"] == [] and spki_ok
          and any("installation disabled" in x for x in trust_log))
    assert EV.proof("Caddy serves https://app.localhost:8443/ (200 text/html) and the push-only /sw.js (200, JavaScript MIME, exact bytes) "
                    "on 127.0.0.1 and ::1 with a chain that verifies against Caddy's local root file and fails against the Windows "
                    "store (CERTIFICATE_VERIFY_FAILED); Caddy logged that trust-store installation is disabled; its sockets are TCP "
                    "127.0.0.1:8443, [::1]:8443, 127.0.0.1:2019 only, no UDP; SPKI hashes of root and intermediate agree with OpenSSL",
                    bool(ok), s({"verified": {k: verified.get(k) for k in ("ok", "tls_version", "issuer", "san", "not_after", "alpn")},
                                 "ipv6_verified": v6.get("ok"), "windows_store": win.get("error"), "index": idx.get("status"),
                                 "sw": [sw.get("status"), sw_ct], "listeners": socks, "trust_log": m["caddy"]["trust_log_lines"],
                                 "spki_match_openssl": spki_ok}))


def test_ca_absent_from_windows_stores_before():
    ca = STATE.get("ca") or {}
    STATE["store_before"] = cert_store_search([c["sha1_thumbprint"] for c in ca.values()], "before") if ca else {"error": "no CA"}


def test_register_with_ignore_https_errors():
    rec = run_variant("main", persistent=True, ignore=True)
    STATE["variants"]["main"] = rec
    nav, reg = rec.get("navigation") or {}, rec.get("register") or {}
    recorded = (not rec.get("harness_error") and nav.get("ok") and nav.get("status") == 200
                and (reg.get("outcome") == "resolved" and reg.get("ready") in ("ready", "timeout")
                     or reg.get("outcome") == "rejected" and bool((reg.get("error") or {}).get("message")))
                and not rec["close"]["left_after_close_killed"] and rec["close"].get("profile_removed"))
    assert EV.proof("fact recorded with ignore_https_errors=True (persistent temporary profile): the page loads (200) and the outcome of "
                    "navigator.serviceWorker.register('/sw.js') is recorded exactly (resolved and activation state, or the rejection's "
                    "name and message); Edge closed cleanly and the profile was removed", bool(recorded),
                    s({"outcome": outcome_line(rec), "navigation": {k: nav.get(k) for k in ("status", "security_details")},
                       "register": {k: reg.get(k) for k in ("outcome", "error", "register_ms", "ready", "active_state", "activated_ms",
                                                            "isSecureContext", "pushPermissionState", "registrations", "controller")},
                       "worker_eval": rec.get("worker_eval"), "browser": (rec.get("browser_version") or {}).get("product")}))


def test_register_without_ignore_https_errors():
    rec = run_variant("strict", persistent=True, ignore=False)
    STATE["variants"]["strict"] = rec
    nav, reg = rec.get("navigation") or {}, rec.get("register") or {}
    cert_err = (nav.get("net_error") or "").startswith("ERR_CERT_")
    recorded = (not rec.get("harness_error") and cert_err and not nav.get("ok")
                and not rec["close"]["left_after_close_killed"] and rec["close"].get("profile_removed"))
    assert EV.proof("fact recorded with ignore_https_errors=False: the result is a certificate error (navigation fails with net::ERR_CERT_*, "
                    "so no document from the origin loads and register() has no page to run in); Edge closed cleanly and the profile "
                    "was removed",
                    bool(recorded), s({"outcome": outcome_line(rec), "navigation": nav, "register": reg.get("outcome")}))


def test_supplementary_variants_measurement():
    """Measurements only: the same call in Playwright's default off-the-record context, and with two per-process
    certificate switches that need no trust store (an SPKI allow-list of Caddy's CA keys, and --ignore-certificate-errors)."""
    ca = STATE.get("ca") or {}
    STATE["variants"]["incognito"] = run_variant("incognito", persistent=False, ignore=True)
    if ca:
        spki = ",".join(ca[k]["spki_sha256_b64"] for k in ("root", "intermediate"))
        STATE["variants"]["spki-list"] = run_variant("spki-list", persistent=True, ignore=False,
                                                     args=[f"--ignore-certificate-errors-spki-list={spki}"])
    STATE["variants"]["ignore-switch"] = run_variant("ignore-switch", persistent=True, ignore=False, args=["--ignore-certificate-errors"])
    EV.doc["measurements"]["supplementary_outcomes"] = {k: outcome_line(v) for k, v in STATE["variants"].items() if k not in ("main", "strict")}


def test_ca_absent_from_windows_stores_after():
    ca = STATE.get("ca") or {}
    before = STATE.get("store_before") or {}
    after = cert_store_search([c["sha1_thumbprint"] for c in ca.values()], "after") if ca else {"error": "no CA"}
    EV.doc["measurements"]["cert_stores"] = {"before": before, "after": after}
    ok = (bool(ca) and not before.get("error") and not after.get("error") and before.get("thumbprint_hits") == [] and after.get("thumbprint_hits") == []
          and (before.get("certificates_seen") or 0) > 0 and (after.get("certificates_seen") or 0) > 0 and (before.get("stores") or 0) > 0)
    assert EV.proof("Caddy's local root and intermediate (created by this run, skip_install_trust) are in no Windows certificate store: a "
                    "read-only search of every store under Cert:\\CurrentUser and Cert:\\LocalMachine by SHA-1 thumbprint finds nothing, "
                    "before and after the browser runs", bool(ok),
                    json.dumps({"thumbprints": {k: c["sha1_thumbprint"] for k, c in ca.items()},
                                "before": {k: before.get(k) for k in ("certificates_seen", "stores", "thumbprint_hits", "caddy_subject_hits", "error")},
                                "after": {k: after.get(k) for k in ("certificates_seen", "stores", "thumbprint_hits", "caddy_subject_hits", "error")}}))


def test_access_log_agrees_with_browser():
    entries = access_log()
    per = {}
    for k, v in STATE["variants"].items():
        t0, t1 = v.get("_t", (0, 0))
        per[k] = log_in_window(entries, t0, t1)
    EV.doc["measurements"]["access_log"] = {"entries": len(entries), "by_variant": per}

    def has(lst, uri, sw=None):
        return any(e["uri"] == uri and e["status"] == 200 and (sw is None or e["service_worker_header"] == sw) for e in lst)
    main, strict = STATE["variants"].get("main") or {}, STATE["variants"].get("strict") or {}
    reg = (main.get("register") or {}).get("outcome")
    ok_main = has(per.get("main", []), "/") and (has(per.get("main", []), "/sw.js", "script") if reg == "resolved" else True)
    ok_strict = per.get("strict") == [] if not (strict.get("navigation") or {}).get("ok") else has(per.get("strict", []), "/")
    assert EV.proof("Caddy's JSON access log agrees with the browser: in the main variant's window GET / was answered 200 (and, when "
                    "register() resolved, GET /sw.js 200 with 'Service-Worker: script'); in the strict variant's window no HTTP "
                    "request reached Caddy (the TLS handshake was refused before any request)", bool(ok_main and ok_strict),
                    s({"main": per.get("main"), "main_register": reg, "strict": per.get("strict")}))


def test_loopback_only():
    stop_caddy()
    sampler = STATE["sampler"]
    sampler.stop()
    snap = sampler.summary()
    caddy_tcp = sorted({x["laddr"] for x in snap["tcp_listeners"] if x["process"] == "caddy"})
    caddy_udp = sorted({x["laddr"] for x in snap["udp_sockets"] if x["process"] == "caddy"})
    py_bound = [x for x in snap["udp_sockets"] + snap["tcp_listeners"] if x["process"] == "spike-python"]
    edge_listen = [x for x in snap["tcp_listeners"] if wc.is_edge_label(x["process"]) or x["process"].startswith("playwright")]
    EV.doc["measurements"]["listeners_full_run"] = {"samples": snap["samples"], "errors": snap["errors"], "span_s": snap["span_s"],
                                                    "interval_s": snap["interval_s"], "processes_seen": snap["processes_seen"],
                                                    "caddy_tcp_listeners": caddy_tcp, "caddy_udp": caddy_udp}
    EV.doc["measurements"]["edge_sockets"] = sj(edge_net(snap))
    ok = (snap["errors"] == 0 and snap["samples"] > 20 and set(caddy_tcp) == CADDY_TCP and caddy_udp == [] and py_bound == []
          and edge_listen == [] and any(wc.is_edge_label(x) for x in snap["processes_seen"]))
    assert EV.proof("loopback only (psutil every 0.25 s over the whole run): Caddy's only sockets are TCP listeners 127.0.0.1:8443, "
                    "[::1]:8443 and 127.0.0.1:2019 (no UDP, no HTTP/3, no port-80 redirect server); the spike Python binds nothing; "
                    "Edge and the Playwright driver open no TCP listener (Edge's own UDP sockets are in measurements.edge_sockets)",
                    bool(ok), s({"caddy_tcp": caddy_tcp, "caddy_udp": caddy_udp, "python_bound": py_bound, "edge_tcp_listeners": edge_listen,
                                 "samples": snap["samples"]}))


def test_no_new_firewall_rule():
    before = STATE.get("fw_before") or {}
    after = wc.firewall_rule_counts(RUN)
    EV.doc["measurements"]["firewall_rules"] = {"before": before, "after": after}
    ok = (not before.get("error") and not after.get("error") and before.get("aiv") == after.get("aiv") == 2
          and before.get("aiv_programs") == after.get("aiv_programs") and before.get("msedge") == after.get("msedge")
          and before.get("total") == after.get("total"))
    assert EV.proof("no new Windows Firewall rule: rules for D:\\AI Vision programs stay at the 2 mediamtx.exe blocks from P0-3a (none for "
                    "caddy.exe), msedge.exe rules and the total rule count are unchanged (read-only query before and after)", bool(ok),
                    json.dumps({"before": before, "after": after}))


def test_cleanup():
    rep = cleanup_report()
    EV.doc["measurements"]["cleanup"] = rep
    EV.doc["measurements"]["caddy_stop"] = STATE.get("caddy_stop")
    closes = {k: v.get("close") for k, v in STATE["variants"].items()}
    ok = rep["clean"] and all(not (c or {}).get("left_after_close_killed") for c in closes.values()) and not rep["playwright_temp_profiles_left"]
    assert EV.proof("clean-up: Caddy stopped through its admin API, every Edge session closed with no survivor, every temporary profile "
                    "removed, and no listener left on 8443 or 2019", bool(ok),
                    s({"report": rep, "caddy_stop": STATE.get("caddy_stop"),
                       "edge_closes": {k: {kk: (c or {}).get(kk) for kk in ("errors", "left_after_close_killed", "profile_removed",
                                                                           "playwright_temp_profile_removed")} for k, c in closes.items()}}))


# ---------------------------------------------------------------------------------------------------------------
# heavy-lock record merge (run after the heavy run; light)


def merge_run(record: Path, evidence: Path = EVIDENCE_JSON) -> dict:
    rec = json.loads(record.read_text(encoding="utf-8-sig"))
    ev = json.loads(evidence.read_text(encoding="utf-8"))
    sys.path.insert(0, str(ROOT / "tests" / "acceptance"))
    from max_status import cap
    res = {"runs": [str(record.relative_to(ROOT)).replace("\\", "/")], "heavy_status": rec.get("status"), "heavy_exit_code": rec.get("exit_code"),
           "duration_s": rec.get("duration_s"), "lock_wait_s": rec.get("lock_wait_s"), "peak_tree_private_mb": rec.get("peak_tree_private_mb"),
           "peak_tree_working_set_mb": rec.get("peak_tree_working_set_mb"), "min_available_mb": rec.get("min_available_mb"),
           "max_commit_pct": rec.get("max_commit_pct"), "guard_before_available_mb": (rec.get("guard_before") or {}).get("AvailableMB"),
           "guard_before_commit_pct": (rec.get("guard_before") or {}).get("CommitPct"), "samples": len(rec.get("samples") or []),
           "note": ("Heavy.ps1 samples the pytest process tree (venv launcher, pytest and its children: Caddy, the Playwright driver and "
                    "headless Edge) and system available memory / commit every 2 s; min_available_mb is system-wide.")}
    ok = rec.get("status") != "PARTIAL" and bool((rec.get("guard_before") or {}).get("Ok"))
    detail = json.dumps({k: res[k] for k in ("heavy_status", "heavy_exit_code", "min_available_mb", "peak_tree_private_mb", "max_commit_pct")})
    ev["proofs"] = [p for p in ev["proofs"] if p["name"] != HEAVY_PROOF] + [{"name": HEAVY_PROOF, "pass": ok, "detail": detail}]
    ev["resource"] = res
    all_pass = all(p["pass"] for p in ev["proofs"])
    old = ev["status"]
    ev["status"] = cap("PASS-LOCAL" if all_pass else "FAIL", level=ev["level"], simulated=ev["simulated"])
    if old != ev["status"]:
        ev["verdict"] = f"Heavy-lock record check {'passed' if ok else 'FAILED'} ({detail}); status {old} -> {ev['status']}. " + ev["verdict"]
    evidence.write_text(json.dumps(ev, indent=2) + "\n", encoding="utf-8")
    return {"status": ev["status"], "heavy_proof": ok, **res}


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--merge-run":
        print(json.dumps(merge_run(Path(sys.argv[2]).resolve()), indent=1))
    else:
        print("usage: test_p0_7_service_worker.py --merge-run <.local/runs/P0-7-<utc>.json>")
