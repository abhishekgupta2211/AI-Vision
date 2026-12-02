"""AI worker hardening: where its service token comes from, that no ticket or lease ever reaches its logs (MAO-4), and
that a second worker on the same machine refuses to start (MAO-6: duplicate workers double CPU/RAM and events)."""
from __future__ import annotations

import json
import logging
import os
import secrets
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from ai_rtsp_fake import fake_rtsp  # noqa: F401  (fixture; also puts contracts/ai-engine src on sys.path)

from aivision_ai import worker as wk
from aivision_contracts.tokens import sign_compact

ROOT = Path(__file__).resolve().parents[2]
PY = sys.executable
# The real worker main() with its lock file at argv[1] (a code-level seam: the lock path is not a setting any more), so
# these tests never contend with a development worker holding .local/ai/worker.lock.
WORKER_WITH_LOCK = ("import sys; from pathlib import Path; import aivision_ai.worker as w; "
                    "w.LOCK_FILE = Path(sys.argv.pop(1)); sys.exit(w.main())")


def _ticket() -> str:
    return sign_compact(secrets.token_bytes(32), purpose="ai", path="s" + secrets.token_hex(12), exp=int(time.time()) + 21600)


def _lease() -> str:
    return "eyJhbGciOiJIUzI1NiIsInR5cCI6ImxlYXNlK2p3dCJ9.eyJjYW0iOiIxIn0." + secrets.token_urlsafe(32)


# ---------------------------------------------------------------- service token source

def _keys(tmp_path, **entries) -> Path:
    p = tmp_path / "keys.json"
    p.write_text(json.dumps(entries), encoding="utf-8")
    return p


def test_token_prefers_env_then_per_component_key_then_shared_key(tmp_path):
    own, shared = secrets.token_hex(32), secrets.token_hex(32)
    keys = _keys(tmp_path, svc_ai_worker=own, internal_service=shared, media_ticket=secrets.token_hex(32))
    assert wk._service_token({"AIV_INTERNAL_TOKEN": "from-env"}, keys) == "from-env"
    assert wk._service_token({"AIV_ENV": "dev"}, keys) == own                   # per-component token wins
    legacy = _keys(tmp_path, internal_service=shared, media_ticket=secrets.token_hex(32))
    assert wk._service_token({"AIV_ENV": "dev"}, legacy) == shared              # only while svc_ai_worker is absent


def test_token_refuses_production_without_env_and_a_broken_own_key(tmp_path):
    shared = secrets.token_hex(32)
    with pytest.raises(RuntimeError, match="production needs AIV_INTERNAL_TOKEN"):
        wk._service_token({"AIV_ENV": "production"}, _keys(tmp_path, svc_ai_worker="x" * 64))
    for bad in ("", "   ", None, 123):  # present but unusable: no silent fallback to the shared token
        with pytest.raises(RuntimeError, match="svc_ai_worker") as e:
            wk._service_token({}, _keys(tmp_path, svc_ai_worker=bad, internal_service=shared))
        assert shared not in str(e.value)
    with pytest.raises(RuntimeError):
        wk._service_token({}, _keys(tmp_path, media_ticket=secrets.token_hex(32)))


# ---------------------------------------------------------------- no ticket in any log

class _FakeInternal:
    """Minimal internal API: hands out one AI assignment per poll (fresh ticket each time, as the real one does)."""

    def __init__(self, rtsp_port: int, token: str) -> None:
        self.token, self.rtsp_port = token, rtsp_port
        self.tickets: list[str] = []
        self.leases: list[str] = []
        self.auth: list[str] = []
        self.camera_id = "7f3c" + secrets.token_hex(14)
        outer = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                outer.auth.append(self.headers.get("Authorization", ""))
                if self.path != "/internal/v1/ai/assignments" or self.headers.get("Authorization") != f"Service {outer.token}":
                    self.send_response(401)
                    self.end_headers()
                    return
                t, lease = _ticket(), _lease()
                outer.tickets.append(t)
                outer.leases.append(lease)
                item = {"camera_id": outer.camera_id, "path": "sabc", "rtsp_url": f"rtsp://127.0.0.1:{outer.rtsp_port}/sabc",
                        "user": "ai", "ticket": t, "lease": lease, "module_key": "person_detection", "confidence": 0.5,
                        "min_duration_ms": 1000, "cooldown_s": 60, "zone": None, "config_version": 1}
                body = json.dumps({"items": [item], "lease_ttl_s": 3600}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()


@pytest.fixture
def capture_ai_log():
    """The worker's logger with the worker's own formatter on a capturing handler (setup_logging is not called here, so
    pytest's root handlers are left alone)."""
    lines: list[str] = []

    class H(logging.Handler):
        def emit(self, record):
            lines.append(self.format(record))

    h = H()
    h.setFormatter(wk.RedactingFormatter(wk.LOG_FORMAT))
    logger = logging.getLogger("aivision.ai")
    logger.addHandler(h)
    yield lines
    logger.removeHandler(h)


def test_worker_logs_never_contain_tickets_or_leases(tmp_path, fake_rtsp, capture_ai_log):
    srv = fake_rtsp("401 Unauthorized")  # hook denial
    token = secrets.token_hex(32)
    api = _FakeInternal(srv.port, token)
    w = wk.Worker(api.url, token, detector=object(), log_dir=tmp_path)
    try:
        w.poll()
        cam = w.cameras[api.camera_id]
        cam.reader.proc.wait(30)
        w.poll()  # reader is dead: the camera is rebuilt with the next ticket and the same log name
        w.cameras[api.camera_id].reader.proc.wait(30)
        # whatever a later change might log, the formatter strips it: the raw item, a URL in an exception, the bare
        # values even in a format no pattern knows (they were registered when the assignment arrived)
        log = logging.getLogger("aivision.ai")
        log.warning("assignment %s", cam.item)
        try:
            raise RuntimeError(f"cannot open rtsp://ai:{api.tickets[-1]}@127.0.0.1:{srv.port}/sabc")
        except RuntimeError:
            log.exception("reader failed")
        log.warning("raw values %s %s", api.tickets[0], api.leases[0])
    finally:
        w.stop()
        api.close()
    assert api.auth and all(a == f"Service {token}" for a in api.auth)
    files = {p.name: p.read_text(encoding="utf-8") for p in tmp_path.iterdir() if p.is_file()}
    ff = files[f"cam-{api.camera_id[:8]}.ffmpeg.log"]
    assert "Error opening input" in ff and "rtsp://ai:<redacted>@" in ff
    text = "\n".join(capture_ai_log) + "\n".join(files.values())
    assert "reader failed" in text and "Traceback" in text and "rtsp://ai:<redacted>@" in text
    for secret in api.tickets + api.leases:
        assert secret not in text
        assert secret.rsplit(".", 1)[1] not in text


def test_known_secret_registry_redacts_unshaped_values_and_is_bounded():
    reg = wk._KnownSecrets(limit=8)
    opaque = "opaque-" + secrets.token_hex(16)  # no URL, not ticket- or token-shaped
    reg.add(opaque)
    assert wk.redact(f"value {opaque} end", reg.snapshot()) == "value <redacted> end"
    for _ in range(20):
        reg.add("v-" + secrets.token_hex(8))
    assert len(reg.snapshot()) <= 8


# ---------------------------------------------------------------- the real process: logging setup and single instance

def _env(api_url: str, token: str, tmp_path: Path) -> dict:
    e = {k: v for k, v in os.environ.items() if k not in ("AIV_INTERNAL_TOKEN", "AIV_AI_LOG_DIR")}
    e.update({"PYTHONPATH": os.pathsep.join(str(ROOT / x) for x in ("contracts/src", "ai-engine/src")), "AIV_ENV": "dev",
              "AIV_INTERNAL_URL": api_url, "AIV_INTERNAL_TOKEN": token,
              "AIV_AI_LOG_DIR": str(tmp_path / "ai"), "PYTHONUNBUFFERED": "1"})
    return e


def _kill_tree(p: subprocess.Popen) -> None:
    import psutil
    try:
        procs = psutil.Process(p.pid).children(recursive=True) + [psutil.Process(p.pid)]
    except psutil.NoSuchProcess:
        return
    for q in procs:
        try:
            q.kill()
        except psutil.NoSuchProcess:
            pass
    psutil.wait_procs(procs, timeout=10)


def test_worker_process_redacts_its_output_and_refuses_a_second_instance(tmp_path, fake_rtsp):
    srv = fake_rtsp("404 Not Found")  # camera not publishing yet
    token = secrets.token_hex(32)
    api = _FakeInternal(srv.port, token)
    env = _env(api.url, token, tmp_path)
    out1 = open(tmp_path / "w1.out", "wb")
    lock = str(tmp_path / "worker.lock")
    first = subprocess.Popen([PY, "-c", WORKER_WITH_LOCK, lock, "--poll", "1", "--threads", "1"], stdout=out1, stderr=subprocess.STDOUT,
                             stdin=subprocess.DEVNULL, env=env, cwd=str(tmp_path))
    # every poll rebuilds the dead reader, which reopens (truncates) the same log: keep each snapshot that was seen
    snapshots: list[str] = []
    try:
        ff_log = tmp_path / "ai" / f"cam-{api.camera_id[:8]}.ffmpeg.log"
        deadline = time.time() + 90
        while time.time() < deadline and not any("Error opening input" in s for s in snapshots):
            assert first.poll() is None, (tmp_path / "w1.out").read_text(errors="replace")
            if ff_log.exists():
                snapshots.append(ff_log.read_text(encoding="utf-8", errors="replace"))
            time.sleep(0.25)
        assert any("Error opening input" in s and "rtsp://ai:<redacted>@" in s for s in snapshots), snapshots[-3:]
        second = subprocess.run([PY, "-c", WORKER_WITH_LOCK, lock], capture_output=True, env=env, cwd=str(tmp_path), timeout=60)
        assert second.returncode == wk.EXIT_ALREADY_RUNNING, second.stdout + second.stderr
        assert b"another AI worker is already running" in second.stdout + second.stderr
        deadline = time.time() + 30
        while len(api.tickets) < 2 and time.time() < deadline:
            time.sleep(0.2)
        assert first.poll() is None
    finally:
        _kill_tree(first)
        out1.close()
        api.close()
    assert len(api.tickets) >= 2  # it kept polling and rebuilding the reader with fresh tickets
    text = (tmp_path / "w1.out").read_text(encoding="utf-8", errors="replace")
    assert "AI worker started" in text
    text += "".join(snapshots)
    for p in (tmp_path / "ai").iterdir():
        text += p.read_text(encoding="utf-8", errors="replace")
    for secret in api.tickets + api.leases + [token]:
        assert secret not in text


def test_single_instance_lock_is_exclusive_and_released_on_close(tmp_path):
    lock = tmp_path / "w.lock"
    first = wk.acquire_single_instance(lock)
    assert first is not None
    try:
        assert wk.acquire_single_instance(lock) is None
    finally:
        first.close()
    again = wk.acquire_single_instance(lock)
    assert again is not None
    again.close()
