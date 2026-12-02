"""AI engine and devstack, security round 2:
- redact() catches every compact ticket form without being told the secret (the 5-part publish ticket was missed);
- the read ticket never reaches FFmpeg's command line: FrameReader hands the URL over on stdin (MAO-4 c, D-149);
- the worker rebuilds a camera's reader with a fresh ticket before the media agent kicks it at the ticket's exp (MAO-4 a);
- AIV_AI_LOCK_FILE no longer moves the single-instance lock, and two 'devstack up' cannot run their checks at once.
"""
from __future__ import annotations

import base64
import importlib.util
import os
import secrets
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from ai_rtsp_fake import fake_rtsp  # noqa: F401  (fixture; also puts contracts/ai-engine src on sys.path)

from aivision_ai import stream
from aivision_ai import worker as wk
from aivision_contracts.tokens import sign_compact

ROOT = Path(__file__).resolve().parents[2]
PY = sys.executable
DEV = "00000000-0000-0000-0000-0000000000a1"
# Runs the real worker main() with its lock at argv[1]: a code-level test seam (patching a module constant), not a
# setting a hand-started worker could use.
WORKER_WITH_LOCK = ("import sys; from pathlib import Path; import aivision_ai.worker as w; "
                    "w.LOCK_FILE = Path(sys.argv.pop(1)); sys.exit(w.main())")


def _key() -> bytes:
    return secrets.token_bytes(32)


def _path() -> str:
    return "s" + secrets.token_hex(12)


# ---------------------------------------------------------------- redaction of every compact ticket form

def test_redact_removes_publish_and_ai_tickets_without_being_told_them():
    """Before: the pattern matched only c1.<purpose>.<exp>.<mac>; the publish ticket c1.publish.<epoch>.<exp>.<mac> kept
    its MAC in 'ticket=...' and 'pub:...' contexts unless the caller passed it as an explicit secret."""
    exp = int(time.time()) + 86400
    tickets = [sign_compact(_key(), purpose="publish", path=_path(), exp=exp, device=DEV, epoch=e) for e in (0, 7, 123456789)]
    tickets.append(sign_compact(_key(), purpose="ai", path=_path(), exp=exp))
    for t in tickets:
        mac = t.rsplit(".", 1)[1]
        for line in (f"ticket={t}", f"pub:{t}@127.0.0.1:8554", f"rtsp://pub:{t}@h/p", f"bare {t} end", f"'{t}'",
                     f'{{"ticket": "{t}"}}', f"Impossible to open 'rtsp://ai:{t}@127.0.0.1:8554/sabc'", f"user=ai password={t}"):
            out = stream.redact(line)
            assert mac not in out and t not in out, line
        assert stream.redact(f"ticket={t}") == f"ticket={t.split('.')[0]}.{t.split('.')[1]}.<redacted>"


# ---------------------------------------------------------------- ticket off the command line (stdin ffconcat)

def test_frame_reader_keeps_the_ticket_off_the_command_line(tmp_path, fake_rtsp):
    """Before: the rtsp://ai:<ticket>@... URL was an FFmpeg argument, readable by any local user (/proc/<pid>/cmdline on
    Linux, process listings on Windows). Now FFmpeg reads it from stdin; the server still receives the ticket."""
    srv = fake_rtsp("404 Not Found")
    ticket = sign_compact(_key(), purpose="ai", path=_path(), exp=int(time.time()) + 3600)
    url = f"rtsp://ai:{ticket}@127.0.0.1:{srv.port}/{_path()}"
    reader = stream.FrameReader(url, log_dir=tmp_path, name="cam-argv")
    try:
        argv = " ".join(map(str, reader.proc.args))
        reader.proc.wait(30)
    finally:
        reader.stop()
    assert ticket not in argv and ticket.rsplit(".", 1)[1] not in argv and f"127.0.0.1:{srv.port}" not in argv
    assert "-i pipe:0" in argv and "-f concat" in argv
    assert base64.b64encode(f"ai:{ticket}".encode()).decode() in " ".join(srv.auth_headers)  # FFmpeg got it via stdin
    log = (tmp_path / "cam-argv.ffmpeg.log").read_text(encoding="utf-8")
    assert "Error opening input" in log and f"rtsp://ai:<redacted>@127.0.0.1:{srv.port}/" in log, log
    assert ticket not in log and ticket.rsplit(".", 1)[1] not in log


def test_a_quote_in_the_url_survives_the_ffconcat_script(tmp_path, fake_rtsp):
    srv = fake_rtsp("404 Not Found")
    pw = "it's-" + secrets.token_hex(6)
    reader = stream.FrameReader(f"rtsp://reader:{pw}@127.0.0.1:{srv.port}/x", log_dir=tmp_path, name="cam-quote")
    try:
        reader.proc.wait(30)
    finally:
        reader.stop()
    assert base64.b64encode(f"reader:{pw}".encode()).decode() in " ".join(srv.auth_headers)
    assert pw not in (tmp_path / "cam-quote.ffmpeg.log").read_text(encoding="utf-8")


def test_concat_script_escapes_and_refuses_directive_injection():
    s = stream.concat_script("rtsp://a:b'c@example.test:1/p", (("rtsp_transport", "tcp"), ("fflags", "nobuffer")))
    assert s == (b"ffconcat version 1.0\nfile 'rtsp://a:b'\\''c@example.test:1/p'\n"
                 b"option rtsp_transport tcp\noption fflags nobuffer\n")
    for bad in ("rtsp://h/p\nfile 'file:C:/x'", "rtsp://h/p\r", "rtsp://h/\0p"):
        with pytest.raises(ValueError):
            stream.concat_script(bad)
    with pytest.raises(ValueError):
        stream.concat_script("rtsp://h/p", (("rtsp_transport", "tcp\nfile x"),))


# ---------------------------------------------------------------- reader renewal before the ticket expires

class _FakeReader:
    made: list["_FakeReader"] = []

    def __init__(self, url, *, log_dir=None, name="reader", **kw):
        self.url, self.name, self.stopped, self.frames_in = url, name, False, 0
        _FakeReader.made.append(self)

    def alive(self):
        return not self.stopped

    def latest(self):
        return None

    def stop(self):
        self.stopped = True


def _item(cid: str, ticket: str) -> dict:
    return {"camera_id": cid, "path": "sabc", "rtsp_url": "rtsp://127.0.0.1:8554/sabc", "user": "ai", "ticket": ticket,
            "lease": "eyJhbGciOiJIUzI1NiJ9.eyJ4IjoxfQ.c2ln", "module_key": "person_detection", "confidence": 0.5,
            "min_duration_ms": 1000, "cooldown_s": 60, "zone": None, "config_version": 1}


def test_worker_renews_a_reader_before_its_ticket_expires(tmp_path, monkeypatch):
    """Before: a live reader kept the ticket it was opened with for as long as it ran; with expiry kicks in the media
    agent that meant a kick (and a gap of up to a poll interval) every AI_TICKET_TTL_S."""
    monkeypatch.setattr(wk, "FrameReader", _FakeReader)
    _FakeReader.made = []
    key, cid, now = _key(), "7f3c" + secrets.token_hex(14), int(time.time())
    w = wk.Worker("http://127.0.0.1:9", "t" * 64, detector=SimpleNamespace(), log_dir=tmp_path)
    answers: list[dict] = []
    monkeypatch.setattr(w, "_http", lambda method, path, body=None: {"items": [answers.pop(0)]})

    def poll_with(exp: int) -> str:
        t = sign_compact(key, purpose="ai", path="sabc", exp=exp)
        answers.append(_item(cid, t))
        w.poll()
        return t

    t1 = poll_with(now + 3600)
    cam = w.cameras[cid]
    engine = cam.engine
    poll_with(now + 3610)                                        # 1 h left: far from expiry, nothing happens
    assert len(_FakeReader.made) == 1 and t1 in _FakeReader.made[0].url

    _FakeReader.made = []
    w2 = wk.Worker("http://127.0.0.1:9", "t" * 64, detector=SimpleNamespace(), log_dir=tmp_path)
    monkeypatch.setattr(w2, "_http", lambda method, path, body=None: {"items": [answers.pop(0)]})
    w = w2
    t_old = poll_with(now + 300)                                 # opened with a ticket that has 5 min left
    cam = w.cameras[cid]
    engine = cam.engine
    t_new = poll_with(now + 21600)                               # the next poll brings a fresh ticket: reconnect now
    assert [r.url.count(t_old) for r in _FakeReader.made] == [1, 0] and t_new in _FakeReader.made[1].url
    assert _FakeReader.made[0].stopped and not _FakeReader.made[1].stopped
    assert w.cameras[cid] is cam and cam.engine is engine and cam.renewals == 1  # open episodes and cooldowns are kept
    poll_with(now + 21610)                                       # the renewed ticket has hours left: no further renewal
    assert len(_FakeReader.made) == 2


def test_no_renewal_without_a_later_ticket_and_a_dead_reader_is_rebuilt(tmp_path, monkeypatch):
    monkeypatch.setattr(wk, "FrameReader", _FakeReader)
    _FakeReader.made = []
    key, cid, now = _key(), "8e4d" + secrets.token_hex(14), int(time.time())
    w = wk.Worker("http://127.0.0.1:9", "t" * 64, detector=SimpleNamespace(), log_dir=tmp_path)
    ticket = sign_compact(key, purpose="ai", path="sabc", exp=now + 120)
    monkeypatch.setattr(w, "_http", lambda method, path, body=None: {"items": [_item(cid, ticket)]})
    w.poll()
    w.poll()                                                     # same ticket again (internal API answered from cache)
    assert len(_FakeReader.made) == 1
    _FakeReader.made[0].stopped = True                           # kicked or the publisher left
    w.poll()
    assert len(_FakeReader.made) == 2 and not _FakeReader.made[1].stopped


def test_ticket_exp_reads_both_compact_forms():
    exp = int(time.time()) + 777
    assert wk.ticket_exp(sign_compact(_key(), purpose="ai", path="p", exp=exp)) == exp
    assert wk.ticket_exp(sign_compact(_key(), purpose="publish", path="p", exp=exp, device=DEV, epoch=5)) == exp
    for junk in (None, "", "c1.ai", "eyJ.a.b", "c1.ai.!!.mac", 42):
        assert wk.ticket_exp(junk) is None


# ---------------------------------------------------------------- single instance: no lock-path setting

def test_the_lock_file_setting_no_longer_moves_the_lock(tmp_path):
    """Before: AIV_AI_LOCK_FILE pointed a hand-started worker at another lock file, so it ran beside devstack's worker
    (duplicate events) while devstack's preflight checked only the default file."""
    lock = tmp_path / "worker.lock"                              # stands for the fixed .local/ai/worker.lock
    held = wk.acquire_single_instance(lock)                      # "devstack's worker" holds it
    assert held is not None
    env = {k: v for k, v in os.environ.items() if not k.startswith("AIV_")}
    env.update({"PYTHONPATH": os.pathsep.join(str(ROOT / x) for x in ("contracts/src", "ai-engine/src")), "AIV_ENV": "dev",
                "AIV_INTERNAL_URL": "http://127.0.0.1:9", "AIV_INTERNAL_TOKEN": secrets.token_hex(32),
                "AIV_AI_LOCK_FILE": str(tmp_path / "elsewhere.lock"), "AIV_AI_LOG_DIR": str(tmp_path / "ai")})
    try:
        try:
            r = subprocess.run([PY, "-c", WORKER_WITH_LOCK, str(lock), "--threads", "1"], capture_output=True, env=env,
                               cwd=str(tmp_path), timeout=60)
        except subprocess.TimeoutExpired:
            pytest.fail("a second worker started beside the first (it followed AIV_AI_LOCK_FILE)")
    finally:
        held.close()
    assert r.returncode == wk.EXIT_ALREADY_RUNNING, r.stdout + r.stderr
    assert b"another AI worker is already running" in r.stdout + r.stderr
    assert not (tmp_path / "elsewhere.lock").exists()
    assert "AIV_AI_LOCK_FILE" not in Path(wk.__file__).read_text(encoding="utf-8")


# ---------------------------------------------------------------- devstack: one 'up' at a time

def _load_devstack():
    spec = importlib.util.spec_from_file_location("devstack_round2", ROOT / "scripts" / "py" / "devstack.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _hold(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    f = open(path, "a+b")
    if os.name == "nt":
        import msvcrt
        f.seek(0)
        msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl
        fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    return f


def test_up_refuses_while_another_up_is_between_its_checks_and_its_starts(tmp_path, monkeypatch, capsys):
    """Before: two 'up' commands at the same moment could both pass preflight() and then both start components."""
    ds = _load_devstack()
    monkeypatch.setattr(ds, "STACK", tmp_path / "stack")
    monkeypatch.setattr(ds, "PIDS", tmp_path / "stack" / "pids.json")
    monkeypatch.setattr(ds, "AI_WORKER_LOCK", tmp_path / "ai" / "worker.lock")
    monkeypatch.setattr(ds, "PORTS", {})
    monkeypatch.setattr(ds.psutil, "virtual_memory", lambda: SimpleNamespace(available=1e6))  # stops a passing 'up' at the RAM guard
    monkeypatch.setattr(ds, "start", lambda *a, **k: pytest.fail("start() must never run in this test"))
    calls: list[list[str]] = []
    real_preflight = ds.preflight
    monkeypatch.setattr(ds, "preflight", lambda names: calls.append(names) or real_preflight(names))
    args = SimpleNamespace(no_ai=True, no_web=True, mock=False)
    other = _hold(tmp_path / "stack" / "devstack.lock")          # another 'up' is in progress
    try:
        assert ds.up(args) == ds.EXIT_REFUSED
        assert "another 'devstack up' is running" in capsys.readouterr().out
        assert calls == []                                       # refused before any check could race
    finally:
        other.close()
    assert ds.up(args) == 76 and len(calls) == 1                 # free again: passes the lock, stops at the RAM guard
    lock = ds.acquire_up_lock()                                  # and the lock was released when 'up' returned
    assert lock is not None
    lock.close()
    assert _load_devstack().AI_WORKER_LOCK == wk.LOCK_FILE        # devstack checks the worker's own, fixed lock file
