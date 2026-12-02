"""MAO-4 (logging part): the AI read ticket in the RTSP URL never reaches the FFmpeg log.

FFmpeg prints "Error opening input file rtsp://ai:<ticket>@host/path." on every open failure, even at -loglevel error.
These tests run the real FrameReader (real FFmpeg) against a loopback RTSP server that refuses the stream and assert
that the log holds the error line but not the ticket in any spelling.
"""
from __future__ import annotations

import base64
import io
import secrets
import time
import urllib.parse

import pytest
from ai_rtsp_fake import fake_rtsp  # noqa: F401  (fixture; also puts contracts/ai-engine src on sys.path)

from aivision_ai import stream
from aivision_ai.stream import FrameReader, copy_redacted, redact, url_secrets
from aivision_contracts.tokens import sign_compact


def _ticket() -> str:
    return sign_compact(secrets.token_bytes(32), purpose="ai", path="s" + secrets.token_hex(12), exp=int(time.time()) + 21600)


def _run_reader(tmp_path, url: str, name: str) -> str:
    reader = FrameReader(url, log_dir=tmp_path, name=name)
    try:
        reader.proc.wait(30)  # the server refuses the stream, so FFmpeg exits on its own
    finally:
        reader.stop()
    assert reader.latest() is None
    return (tmp_path / f"{name}.ffmpeg.log").read_text(encoding="utf-8")


@pytest.mark.parametrize("code", ["404 Not Found", "401 Unauthorized"])
def test_ffmpeg_open_failure_log_has_no_ticket(tmp_path, fake_rtsp, code):
    """404: camera not publishing yet; 401: hook denial during a stale sync (both routine)."""
    srv = fake_rtsp(code)
    ticket = _ticket()
    url = f"rtsp://ai:{ticket}@127.0.0.1:{srv.port}/s{secrets.token_hex(12)}"
    log = _run_reader(tmp_path, url, "cam-test")
    # FFmpeg really got the ticket and really printed the failing URL, so the log line existed to be leaked
    assert base64.b64encode(f"ai:{ticket}".encode()).decode() in " ".join(srv.auth_headers)
    assert "Error opening input" in log, log
    assert f"rtsp://ai:<redacted>@127.0.0.1:{srv.port}/" in log, log
    assert ticket not in log
    assert ticket.rsplit(".", 1)[1] not in log  # not even the signature part


def test_password_with_reserved_characters_is_redacted_in_every_spelling(tmp_path, fake_rtsp):
    srv = fake_rtsp("404 Not Found")
    raw_pw = "p@ss/w0rd:" + secrets.token_hex(6)
    encoded = urllib.parse.quote(raw_pw, safe="")
    log = _run_reader(tmp_path, f"rtsp://reader:{encoded}@127.0.0.1:{srv.port}/x", "cam-pw")
    assert "Error opening input" in log, log
    for form in (raw_pw, encoded, raw_pw.split(":")[1]):
        assert form not in log


def test_log_file_is_rewritten_by_the_next_reader_not_left_with_old_tickets(tmp_path, fake_rtsp):
    srv = fake_rtsp("404 Not Found")
    tickets = [_ticket(), _ticket()]
    for t in tickets:  # the worker rebuilds a Camera (same log name) with a fresh ticket while the reader is dead
        _run_reader(tmp_path, f"rtsp://ai:{t}@127.0.0.1:{srv.port}/p", "cam-same")
    text = (tmp_path / "cam-same.ffmpeg.log").read_text(encoding="utf-8")
    assert "Error opening input" in text and all(t not in text for t in tickets)


def test_copy_redacted_lines_long_lines_and_size_cap():
    ticket = _ticket()
    lease = "eyJhbGciOiJIUzI1NiIsInR5cCI6ImxlYXNlK2p3dCJ9.eyJjYW0iOiJ4In0.c2lnbmF0dXJlc2lnbmF0dXJl"
    src = io.BytesIO(
        f"Error opening input file rtsp://ai:{ticket}@127.0.0.1:8554/p.\n".encode()
        + f"bare ticket {ticket} and lease {lease}\r\n".encode()
        + b"Authorization: Basic " + base64.b64encode(f"ai:{ticket}".encode()) + b"\n"
        + b"x" * (stream.LINE_MAX_BYTES + 100) + ticket.encode() + b"y" * 50 + b"\n"
        + b"last line without newline " + ticket.encode())
    out = io.BytesIO()
    copy_redacted(src, out, url_secrets(f"rtsp://ai:{ticket}@h/p"))
    text = out.getvalue().decode()
    assert ticket not in text and lease not in text and ticket.rsplit(".", 1)[1] not in text
    assert "rtsp://ai:<redacted>@127.0.0.1:8554/p." in text
    assert "bare ticket <redacted> and lease <redacted>" in text
    assert "Authorization: <redacted>" in text
    assert "<over-long line dropped>" in text and "xxxx" not in text
    assert text.endswith("last line without newline <redacted>\n")
    # without the known secrets, the ticket and token shapes are still caught
    out2 = io.BytesIO()
    copy_redacted(io.BytesIO(f"bare ticket {ticket} and lease {lease}\n".encode()), out2)
    assert out2.getvalue().decode() == "bare ticket c1.ai.<redacted> and lease <redacted>\n"

    flood = io.BufferedReader(io.BytesIO(b"".join(f"line {i} rtsp://ai:{ticket}@h/p\n".encode() for i in range(5000))))
    capped = io.BytesIO()
    copy_redacted(flood, capped, (), max_bytes=4096)
    data = capped.getvalue()
    assert len(data) <= 4096 + 64 and data.endswith(b"<log size limit reached; further output dropped>\n")
    assert ticket.encode() not in data
    assert flood.read() == b""  # everything was still read (FFmpeg never blocks on a full pipe)


def test_redact_keeps_ordinary_text():
    line = "[in#0 @ 000001] method DESCRIBE failed: 404 (Not Found) http://127.0.0.1:8001/internal/v1/ai/assignments"
    assert redact(line) == line
    assert redact("rtsp://token-only-user@h:1/p") == "rtsp://<redacted>@h:1/p"
    assert redact("rtsp://ai:abc@def@h/p") == "rtsp://ai:<redacted>@h/p"  # raw '@' inside the password
