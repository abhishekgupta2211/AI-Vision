"""Media pump, security round 2:
- redact_line() catches the 5-part publish ticket c1.publish.<epoch>.<exp>.<mac> without being told it;
- the recorder URL (password included) never reaches FFmpeg's command line: it goes over stdin (MAO-4 c, D-149);
- a long-running pump reconnects with the fresher publish ticket from refresh() before its own ticket expires, so the
  media agent's expiry kick (overridePublisher squatter fix) never hits a legitimate edge.
"""
from __future__ import annotations

import base64
import logging
import secrets
import subprocess
import sys
import time
import urllib.parse
from pathlib import Path

import pytest
from pump_rtsp_fake import fake_rtsp  # noqa: F401  (fixture; also puts edge-connector/src on sys.path)

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "contracts" / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "contracts" / "src"))

from aivision_contracts.tokens import sign_compact  # noqa: E402
from aivision_edge import pump  # noqa: E402
from aivision_edge.adapters.base import SecretUrl  # noqa: E402
from aivision_edge.forwarder import ForwardSpec  # noqa: E402

DEV = "00000000-0000-0000-0000-0000000000a1"
# stands in for FFmpeg in the renewal test: reads the ffconcat script from stdin, then runs until terminated
SLEEPER = "import sys, time; sys.stdin.buffer.read(); time.sleep(120)"


def _pub_ticket(exp: int, epoch: int = 3) -> str:
    return sign_compact(secrets.token_bytes(32), purpose="publish", path="s" + secrets.token_hex(12), exp=exp, device=DEV, epoch=epoch)


def _spec(src_port: int, password: str, publish: dict, camera_id: str | None = None) -> ForwardSpec:
    plain = f"rtsp://127.0.0.1:{src_port}/Streaming/Channels/102"
    secret = plain.replace("rtsp://", f"rtsp://admin:{urllib.parse.quote(password, safe='')}@", 1)
    return ForwardSpec(camera_id=camera_id or secrets.token_hex(16), recorder_id="rec-1", channel_key="2", profile="sub",
                       stream_url=plain, source_url=SecretUrl(secret, plain.replace("rtsp://", "rtsp://<redacted>@", 1)), publish=publish)


class _Records(logging.Handler):
    def __init__(self) -> None:
        super().__init__()
        self.records: list[logging.LogRecord] = []

    def emit(self, record):
        self.records.append(record)

    def events(self) -> list[str]:
        return [getattr(r, "event", None) or r.getMessage() for r in self.records]


def _logger(name: str) -> tuple[logging.Logger, _Records]:
    logger = logging.getLogger(f"test.pump2.{name}")
    logger.setLevel(logging.DEBUG)
    logger.propagate = False
    h = _Records()
    logger.addHandler(h)
    return logger, h


# ---------------------------------------------------------------- redaction of the 5-part publish ticket

def test_redact_line_removes_publish_tickets_without_being_told_them():
    """Before: the pump's pattern matched only c1.<purpose>.<exp>.<mac>, so an older or rotated publish ticket (not in
    the run's own secret list) kept its MAC in the log."""
    exp = int(time.time()) + 86400
    for t in (_pub_ticket(exp, 0), _pub_ticket(exp, 41), sign_compact(secrets.token_bytes(32), purpose="ai", path="sx", exp=exp)):
        mac = t.rsplit(".", 1)[1]
        for line in (f"ticket={t}", f"pub:{t}@127.0.0.1:8554", f"rtsp://pub:{t}@h/p", f"[rtsp @ 0x1] bare {t}",
                     f"'{t}'", f"Impossible to open 'rtsp://pub:{t}@cloud:8554/sabc'"):
            out = pump.redact_line(line)
            assert mac not in out and t not in out, line


# ---------------------------------------------------------------- recorder URL off the command line

@pytest.mark.skipif(not pump.FFMPEG.exists(), reason="bundled FFmpeg not present")
def test_recorder_password_is_not_on_the_ffmpeg_command_line(tmp_path, fake_rtsp, monkeypatch):
    """Before: rtsp://user:password@recorder/... was an FFmpeg argument, readable by other local users of the edge PC."""
    src, dst = fake_rtsp("404 Not Found"), fake_rtsp("404 Not Found")
    rec_pw = "Rec@rd/er'" + secrets.token_hex(6)
    started: list[list[str]] = []
    real_popen = pump.subprocess.Popen

    def recording_popen(args, *a, **k):
        started.append([str(x) for x in args])
        return real_popen(args, *a, **k)

    monkeypatch.setattr(pump.subprocess, "Popen", recording_popen)
    logger, h = _logger("argv")
    fwd = pump.FfmpegForwarder(logger, tmp_path)
    spec = _spec(src.port, rec_pw, {"url": f"rtsp://127.0.0.1:{dst.port}/s{secrets.token_hex(12)}", "user": "pub",
                                      "ticket": _pub_ticket(int(time.time()) + 86400)})
    log_file = tmp_path / f"pump-{spec.camera_id[:8]}.log"
    try:
        fwd.start(spec)
        deadline = time.time() + 30
        while time.time() < deadline and not (log_file.exists() and "Error opening input" in log_file.read_text(encoding="utf-8", errors="replace")):
            time.sleep(0.2)
    finally:
        fwd.stop_all("test done")
        logger.removeHandler(h)
    assert started, "FFmpeg never started"
    argv = " ".join(started[0])
    for form in (rec_pw, urllib.parse.quote(rec_pw, safe=""), urllib.parse.quote_plus(rec_pw)):
        assert form not in argv
    assert f"127.0.0.1:{src.port}" not in argv and "-i pipe:0" in argv
    assert base64.b64encode(f"admin:{rec_pw}".encode()).decode() in " ".join(src.auth_headers)  # FFmpeg got it on stdin
    log = log_file.read_text(encoding="utf-8")
    assert f"rtsp://<redacted>@127.0.0.1:{src.port}/" in log and rec_pw not in log


def test_pump_input_escapes_and_refuses_directive_injection():
    assert pump.pump_input("rtsp://a:b'c@example.test/p") == (b"ffconcat version 1.0\nfile 'rtsp://a:b'\\''c@example.test/p'\n"
                                                             b"option rtsp_transport tcp\n")
    for bad in ("rtsp://h/p\nfile 'file:C:/Windows/win.ini'", "rtsp://h/p\r", "rtsp://h/\0"):
        with pytest.raises(ValueError):
            pump.pump_input(bad)


def test_an_unusable_recorder_url_is_refused_without_killing_the_pump(tmp_path):
    logger, h = _logger("refused")
    fwd = pump.FfmpegForwarder(logger, tmp_path)
    spec = _spec(9, "x", {"url": "rtsp://127.0.0.1:9/sabc", "user": "pub", "ticket": _pub_ticket(int(time.time()) + 60)})
    spec = ForwardSpec(**{**spec.__dict__, "source_url": SecretUrl("rtsp://a:b@example.test/p\nfile 'x'", "rtsp://<redacted>@example.test/p")})
    try:
        fwd.start(spec)
        deadline = time.time() + 10
        while time.time() < deadline and "pump.refused" not in h.events():
            time.sleep(0.1)
        assert "pump.refused" in h.events() and fwd._pumps[spec.camera_id].thread.is_alive()
    finally:
        fwd.stop_all("test done")
        logger.removeHandler(h)


# ---------------------------------------------------------------- renewal before the publish ticket expires

def test_renewal_schedule_uses_the_cloud_exp_and_needs_a_later_ticket():
    now = time.time()
    t24 = _pub_ticket(int(now) + 86400)
    assert pump.publish_exp({"ticket": t24}) == int(now) + 86400                     # from the ticket itself
    assert pump.publish_exp({"ticket": t24, "expires_at": 123}) == 123                # desired state's expires_at wins
    assert pump.publish_exp({"ticket": "garbage"}) is None and pump.publish_exp(None) is None
    assert pump.renew_at({"expires_at": now + 86400}, now) == pytest.approx(now + 86400 - 3600)   # 1 h before exp
    assert pump.renew_at({"expires_at": now + 40}, now) == pytest.approx(now + 30)                 # short ticket: last quarter
    assert pump.renew_at({"ticket": "x"}, now) is None
    run = {"url": "rtsp://c/s", "ticket": "a", "expires_at": 100}
    assert pump.is_fresher(run, {"url": "rtsp://c/s", "ticket": "b", "expires_at": 200})
    assert not pump.is_fresher(run, {"url": "rtsp://c/s", "ticket": "a", "expires_at": 200})      # same ticket
    assert not pump.is_fresher(run, {"url": "rtsp://c/s", "ticket": "b", "expires_at": 100})      # not later
    assert not pump.is_fresher(run, {"url": "rtsp://other/s", "ticket": "b", "expires_at": 200})  # another target
    assert not pump.is_fresher(run, None)


def test_a_long_running_pump_reconnects_with_the_fresher_ticket_before_exp(tmp_path, monkeypatch):
    """Before: refresh() only stored the newest ticket for the next restart; a pump that never failed kept its first
    ticket past exp, and the media agent's expiry kick would cut the stream (and its viewers) once a day."""
    started: list[tuple[float, str]] = []
    real_popen = pump.subprocess.Popen

    def fake_args(*a, **k):  # works with the old (source, publish) and the new (publish) signature
        publish = next(x for x in a if isinstance(x, dict))
        return [sys.executable, "-c", SLEEPER, publish["ticket"]]

    def recording_popen(args, *a, **k):
        started.append((time.time(), args[-1]))
        return real_popen(args, *a, **k)

    monkeypatch.setattr(pump, "pump_args", fake_args)
    monkeypatch.setattr(pump.subprocess, "Popen", recording_popen)
    logger, h = _logger("renew")
    fwd = pump.FfmpegForwarder(logger, tmp_path)
    exp1 = int(time.time()) + 8
    t1, t2 = _pub_ticket(exp1), _pub_ticket(int(time.time()) + 86400)
    url = f"rtsp://127.0.0.1:9/s{secrets.token_hex(12)}"
    spec = _spec(9, "pw", {"url": url, "user": "pub", "ticket": t1, "expires_at": exp1})
    try:
        fwd.start(spec)
        deadline = time.time() + 5
        while time.time() < deadline and not started:
            time.sleep(0.05)
        first_proc = fwd._pumps[spec.camera_id].proc
        fwd.refresh(_spec(9, "pw", {"url": url, "user": "pub", "ticket": t2, "expires_at": int(time.time()) + 86400},
                          camera_id=spec.camera_id))
        deadline = time.time() + 12
        while time.time() < deadline and len(started) < 2:
            time.sleep(0.1)
        time.sleep(1.0)
        assert [t for _, t in started] == [t1, t2], "the pump did not reconnect with the fresher ticket"
        assert started[1][0] < exp1, "renewed only after the old ticket had expired"
        assert first_proc.poll() is not None                                          # the old publisher was stopped first
        assert "pump.renewed" in h.events() and fwd.status()[spec.camera_id]["renewals"] == 1
        assert fwd.status()[spec.camera_id]["restarts"] == 0                          # a renewal is not a failure
    finally:
        fwd.stop_all("test done")
        logger.removeHandler(h)
