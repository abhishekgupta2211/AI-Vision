"""MAO-4 (logging part), edge side: the media pump's FFmpeg log never holds the recorder password or the publish ticket.

FFmpeg prints "Error opening input file rtsp://user:password@recorder/..." whenever the recorder refuses or is not
reachable, and at a more verbose log level it prints the output URL with the publish ticket too. These tests run the
real FfmpegForwarder (real FFmpeg) against a loopback RTSP server that refuses every stream.
"""
from __future__ import annotations

import base64
import io
import logging
import secrets
import time
import urllib.parse

import pytest
from pump_rtsp_fake import fake_rtsp  # noqa: F401  (fixture; also puts edge-connector/src on sys.path)

from aivision_edge import pump
from aivision_edge.adapters.base import SecretUrl
from aivision_edge.forwarder import ForwardSpec

pytestmark = pytest.mark.skipif(not pump.FFMPEG.exists(), reason="bundled FFmpeg not present")


def _ticket() -> str:
    return f"c1.publish.{int(time.time()) + 86400:x}.{secrets.token_urlsafe(32)}"


def _spec(src_port: int, dst_port: int, user: str, password: str, ticket: str) -> ForwardSpec:
    userinfo = f"{urllib.parse.quote(user, safe='')}:{urllib.parse.quote(password, safe='')}"
    plain = f"rtsp://127.0.0.1:{src_port}/Streaming/Channels/102"
    return ForwardSpec(camera_id=secrets.token_hex(16), recorder_id="rec-1", channel_key="2", profile="sub", stream_url=plain,
                       source_url=SecretUrl(plain.replace("rtsp://", f"rtsp://{userinfo}@", 1), plain.replace("rtsp://", "rtsp://<redacted>@", 1)),
                       publish={"url": f"rtsp://127.0.0.1:{dst_port}/s{secrets.token_hex(12)}", "user": "publish", "ticket": ticket})


class _Records(logging.Handler):
    def __init__(self) -> None:
        super().__init__()
        self.records: list[logging.LogRecord] = []

    def emit(self, record):
        self.records.append(record)

    def text(self) -> str:
        return "\n".join(f"{r.getMessage()} {vars(r)}" for r in self.records)


def _run(tmp_path, spec: ForwardSpec, expect: str, timeout: float = 30) -> tuple[str, str]:
    logger = logging.getLogger(f"test.pump.{spec.camera_id[:8]}")
    logger.setLevel(logging.DEBUG)
    logger.propagate = False
    h = _Records()
    logger.addHandler(h)
    fwd = pump.FfmpegForwarder(logger, tmp_path)
    log_file = tmp_path / f"pump-{spec.camera_id[:8]}.log"
    try:
        fwd.start(spec)
        deadline = time.time() + timeout
        while time.time() < deadline and not (log_file.exists() and expect in log_file.read_text(encoding="utf-8", errors="replace")):
            time.sleep(0.2)
    finally:
        fwd.stop_all("test done")
        logger.removeHandler(h)
    return log_file.read_text(encoding="utf-8"), h.text()


def _forms(*values: str) -> set[str]:
    out = set()
    for v in values:
        out |= {v, urllib.parse.quote(v, safe=""), urllib.parse.quote_plus(v)}
    return out


@pytest.mark.parametrize("code", ["404 Not Found", "401 Unauthorized"])
def test_recorder_password_never_reaches_the_pump_log(tmp_path, fake_rtsp, code):
    src, dst = fake_rtsp(code), fake_rtsp("404 Not Found")
    password, ticket = "Rec@rd/er:" + secrets.token_hex(6), _ticket()
    log, events = _run(tmp_path, _spec(src.port, dst.port, "admin", password, ticket), "Error opening input")
    assert src.auth_headers, "FFmpeg never sent the recorder credentials"
    assert "Error opening input" in log and f"rtsp://<redacted>@127.0.0.1:{src.port}/" in log, log
    assert "pump.started" in events
    for secret in _forms(password, ticket, password.split(":")[1]) | {base64.b64encode(f"admin:{password}".encode()).decode()}:
        assert secret not in log
        assert secret not in events


def test_publish_ticket_never_reaches_the_pump_log_even_at_debug_level(tmp_path, fake_rtsp, monkeypatch):
    """At a verbose level FFmpeg echoes every option, the output URL with the publish ticket included."""
    real = pump.pump_args
    monkeypatch.setattr(pump, "pump_args", lambda *a, **k: ["debug" if x == "warning" else x for x in real(*a, **k)])
    src, dst = fake_rtsp("404 Not Found"), fake_rtsp("404 Not Found")
    password, ticket = secrets.token_urlsafe(12), _ticket()
    log, events = _run(tmp_path, _spec(src.port, dst.port, "viewer", password, ticket), "Error opening input")
    assert "matched as output url" in log and f"rtsp://<redacted>@127.0.0.1:{dst.port}/" in log, log[-3000:]
    for secret in _forms(password, ticket) | {ticket.rsplit(".", 1)[1]}:
        assert secret not in log
        assert secret not in events


def test_pump_secrets_cover_every_spelling():
    ticket, raw_pw = _ticket(), "p@ss/w0rd-" + secrets.token_hex(4)
    enc = urllib.parse.quote(raw_pw, safe="")
    found = set(pump.pump_secrets(f"rtsp://ad%40min:{enc}@10.0.0.5:554/ch1", {"user": "publish", "ticket": ticket}))
    assert {enc, raw_pw, ticket} <= found
    assert base64.b64encode(f"ad@min:{raw_pw}".encode()).decode() in found
    assert base64.b64encode(f"publish:{ticket}".encode()).decode() in found


def test_copy_redacted_drops_over_long_lines_and_caps_the_log():
    ticket, pw = _ticket(), "pw-" + secrets.token_hex(4)
    secrets_ = pump.pump_secrets(f"rtsp://u:{pw}@h/p", {"user": "publish", "ticket": ticket})
    src = io.BytesIO(b"a" * (pump.LINE_MAX_BYTES + 10) + ticket.encode() + b"\n"
                     + f"rtsp://u:{pw}@h/p and {ticket} and {pw}\n".encode() + b"tail " + ticket.encode())
    out = io.BytesIO()
    pump.copy_redacted(src, out, secrets_)
    text = out.getvalue().decode()
    assert text == "<over-long line dropped>\nrtsp://<redacted>@h/p and <redacted> and <redacted>\ntail <redacted>\n"
    out2 = io.BytesIO()
    pump.copy_redacted(io.BytesIO(f"ticket {ticket}\n".encode()), out2)  # shape alone is enough
    assert out2.getvalue() == b"ticket c1.publish.<redacted>\n"
    flood = io.BufferedReader(io.BytesIO(b"".join(b"line %d\n" % i for i in range(9000))))
    capped = io.BytesIO()
    pump.copy_redacted(flood, capped, (), max_bytes=2048)
    assert len(capped.getvalue()) <= 2048 + 64 and capped.getvalue().endswith(b"further output dropped>\n")
    assert flood.read() == b""
