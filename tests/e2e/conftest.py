"""Fixtures for the customer web app end-to-end tests.

The stack is real and local: PostgreSQL dev cluster (a throwaway database per run, migrated from empty), the tenant API
(uvicorn) on 127.0.0.1:8000 and the production Next build (`next start`) on 127.0.0.1:3100, opened in Microsoft Edge
(Playwright channel msedge, headless) at http://localhost:3100 so the __Host- session cookie and the CSRF origin check
work as in production. Every process is started with stdin=DEVNULL and output to log files under .local/e2e/web, and
every process and the database are removed at the end.

Run (after `next build`, under the heavy lock):
  scripts\\aiv.ps1 heavy -Label web-e2e -- .local\\.venv\\Scripts\\python.exe -m pytest tests\\e2e\\test_web_e2e.py -q -s
"""
from __future__ import annotations

import asyncio
import concurrent.futures
import email
import email.policy
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import psutil
import pytest

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "frontend" / "apps" / "web"
PY = ROOT / ".local" / ".venv" / "Scripts" / "python.exe"
RUN_ID = time.strftime("%Y%m%dT%H%M%S") + "-" + secrets.token_hex(2)
LOGS = ROOT / ".local" / "e2e" / "web" / RUN_ID
MAIL_DIR = ROOT / ".local" / "mail-web" / RUN_ID
API_PORT, WEB_PORT = 8000, 3100
API = f"http://127.0.0.1:{API_PORT}"
APP_ORIGIN = f"http://localhost:{WEB_PORT}"

for p in (ROOT / "contracts" / "src", ROOT / "backend" / "src"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from aivision_backend.db import devdb  # noqa: E402
from aivision_backend.db.migrate import migrate  # noqa: E402

def run_async(coro):
    """Runs a coroutine to completion in a worker thread: the Playwright sync API keeps an event loop running in the
    main thread, where asyncio.run() is not allowed."""
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, coro).result()


# no proxies for loopback calls, whatever the environment says
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def port_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) != 0


def wait_http(url: str, timeout: float, proc: subprocess.Popen | None = None) -> None:
    deadline = time.time() + timeout
    last = ""
    while time.time() < deadline:
        if proc is not None and proc.poll() is not None:
            raise RuntimeError(f"process exited with {proc.returncode} while waiting for {url}")
        try:
            with _OPENER.open(url, timeout=3) as r:
                if r.status < 500:
                    return
        except urllib.error.HTTPError as e:
            if e.code < 500:
                return
            last = f"HTTP {e.code}"
            if e.code == 500:
                raise RuntimeError(f"{url} answered 500; see the logs in {LOGS}") from None
        except OSError as e:
            last = type(e).__name__
        time.sleep(0.5)
    raise RuntimeError(f"{url} not ready after {timeout} s ({last})")


def stop_tree(proc: subprocess.Popen | None) -> None:
    if proc is None or proc.poll() is not None:
        return
    try:
        parent = psutil.Process(proc.pid)
        procs = parent.children(recursive=True) + [parent]
    except psutil.Error:
        procs = []
    for p in procs:
        try:
            p.terminate()
        except psutil.Error:
            pass
    _, alive = psutil.wait_procs(procs, timeout=8)
    for p in alive:
        try:
            p.kill()
        except psutil.Error:
            pass
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        pass


class EdgeClient:
    """Acts as an edge device against /edge/v1 with urllib (no cookies)."""

    def __init__(self) -> None:
        self.token: str | None = None

    def call(self, method: str, path: str, body: dict | None = None, token: str | None = None) -> tuple[int, object]:
        headers = {"Accept": "application/json"}
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        tok = token if token is not None else self.token
        if tok:
            headers["Authorization"] = f"Bearer {tok}"
        req = urllib.request.Request(f"{API}/edge/v1{path}", data=data, method=method, headers=headers)
        try:
            with _OPENER.open(req, timeout=15) as r:
                raw = r.read()
                return r.status, json.loads(raw) if raw else None
        except urllib.error.HTTPError as e:
            raw = e.read()
            try:
                return e.code, json.loads(raw) if raw else None
            except ValueError:
                return e.code, raw.decode("utf-8", "replace")


def read_registration_link(address: str, timeout: float = 15) -> str:
    """Path and query of the registration link mailed to `address` (newest message wins)."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        for f in sorted(MAIL_DIR.glob("*.eml"), reverse=True):
            msg = email.message_from_bytes(f.read_bytes(), policy=email.policy.default)
            if str(msg["To"]).strip().lower() != address.lower():
                continue
            body = msg.get_body(preferencelist=("plain",))
            text = body.get_content() if body is not None else ""
            found = re.search(r"https?://[^/\s]+(/register/complete\?token=[A-Za-z0-9_\-]+)", text)
            if found:
                return found.group(1)
        time.sleep(0.3)
    raise AssertionError(f"no registration mail for {address} in {MAIL_DIR}")


@pytest.fixture(scope="session")
def stack():
    if not (WEB / ".next" / "BUILD_ID").exists():
        pytest.fail("frontend/apps/web has no production build; run `next build` first (heavy lock)")
    for port in (API_PORT, WEB_PORT):
        if not port_free(port):
            pytest.fail(f"port {port} is already in use; stop the process using it first")
    LOGS.mkdir(parents=True, exist_ok=True)
    MAIL_DIR.mkdir(parents=True, exist_ok=True)

    # the dev cluster is shared: stop it at the end only when this run started it
    started_cluster = not devdb.running()
    devdb.start()
    db_name = f"aiv_e2e_{secrets.token_hex(4)}"
    api_proc = web_proc = None
    api_log = open(LOGS / "api.log", "w", encoding="utf-8")
    web_log = open(LOGS / "web.log", "w", encoding="utf-8")
    try:
        run_async(devdb.create_database(db_name))
        applied = run_async(migrate(devdb.dsn("app_migrator", db_name)))
        env = dict(os.environ)
        env.update({
            "PYTHONPATH": os.pathsep.join([str(ROOT / "contracts" / "src"), str(ROOT / "backend" / "src")]),
            "AIV_ENV": "dev",
            "AIV_DB_API_DSN": devdb.dsn("app_api", db_name),
            "AIV_MAIL_DIR": str(MAIL_DIR),
            "AIV_PUBLIC_APP_ORIGIN": APP_ORIGIN,
            # evidence (event snapshots) of this run stays with its logs, not in the shared .local/objects
            "AIV_OBJECT_DIR": str(LOGS / "objects"),
            "PYTHONUNBUFFERED": "1",
        })
        api_proc = subprocess.Popen(
            [str(PY), "-m", "uvicorn", "--factory", "aivision_backend.api.app:create_app", "--host", "127.0.0.1",
             "--port", str(API_PORT), "--no-proxy-headers"],
            cwd=str(ROOT), stdin=subprocess.DEVNULL, stdout=api_log, stderr=subprocess.STDOUT, env=env)
        # /api/v1/regions reads the database as app_api (GET /readyz is not used: app_api cannot read
        # platform.schema_migrations in this build, so it answers 500)
        wait_http(f"{API}/api/v1/regions", 60, api_proc)

        node = shutil.which("node") or "node"
        web_env = dict(os.environ)
        web_env["NEXT_TELEMETRY_DISABLED"] = "1"
        web_proc = subprocess.Popen(
            [node, str(WEB / "node_modules" / "next" / "dist" / "bin" / "next"), "start", "-H", "127.0.0.1", "-p",
             str(WEB_PORT)],
            cwd=str(WEB), stdin=subprocess.DEVNULL, stdout=web_log, stderr=subprocess.STDOUT, env=web_env)
        wait_http(f"http://127.0.0.1:{WEB_PORT}/login", 60, web_proc)
        # "env" is the tenant API's environment, so companion processes (the internal API) run with the same settings
        yield {"db": db_name, "applied": applied, "logs": LOGS, "mail": MAIL_DIR, "env": env}
    finally:
        stop_tree(web_proc)
        stop_tree(api_proc)
        api_log.close()
        web_log.close()
        try:
            run_async(devdb.drop_database(db_name))
        finally:
            if started_cluster:
                devdb.stop()


@pytest.fixture(scope="session")
def admin_sql(stack):
    """Runs one SQL statement as the cluster superuser in the run's database (test setup and checks only);
    fetch=True returns the rows."""
    import asyncpg

    async def _run(sql: str, *args, fetch: bool = False):
        conn = await asyncpg.connect(host=devdb.HOST, port=devdb.PORT, user="aiv_admin",
                                     password=devdb.load_secrets()["aiv_admin"], database=stack["db"])
        try:
            return [dict(r) for r in await conn.fetch(sql, *args)] if fetch else await conn.execute(sql, *args)
        finally:
            await conn.close()

    return lambda sql, *args, fetch=False: run_async(_run(sql, *args, fetch=fetch))


@pytest.fixture(scope="session")
def browser(stack):
    from playwright.sync_api import sync_playwright

    pw = sync_playwright().start()
    b = pw.chromium.launch(channel="msedge", headless=True)
    try:
        yield b
    finally:
        b.close()
        pw.stop()


@pytest.fixture()
def edge():
    return EdgeClient()


@pytest.fixture(autouse=True)
def no_page_errors():
    """Fails the test (at teardown) when a page raised an uncaught error while it ran; every test starts clean."""
    import web_helpers

    web_helpers.PAGE_ERRORS.clear()
    yield
    errors = list(web_helpers.PAGE_ERRORS)
    web_helpers.PAGE_ERRORS.clear()
    assert errors == [], errors
