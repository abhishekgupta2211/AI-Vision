"""AI engine test helper: a loopback RTSP server that refuses every stream, the way MediaMTX does when a camera is not
publishing yet (404) or when the auth hook denies a ticket (401). FFmpeg then prints its input URL, credentials
included, which is exactly the MAO-4 leak path.

Not a conftest.py on purpose: backend tests import their own conftest by module name ("from conftest import run"), and
a second conftest.py on sys.path in the same run would shadow it. Tests import the fixture: from ai_rtsp_fake import fake_rtsp
"""
from __future__ import annotations

import socket
import sys
import threading
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT / "contracts" / "src", ROOT / "ai-engine" / "src"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))


class FakeRtsp:
    """DESCRIBE without credentials gets 401 (Basic challenge); with credentials it gets `code`. Every Authorization
    header received is kept, so a test can prove FFmpeg really sent the secret it must not log."""

    def __init__(self, code: str = "404 Not Found") -> None:
        self.code = code
        self.auth_headers: list[str] = []
        self.sock = socket.create_server(("127.0.0.1", 0))
        self.port = self.sock.getsockname()[1]
        threading.Thread(target=self._accept, daemon=True).start()

    def _accept(self) -> None:
        while True:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            threading.Thread(target=self._serve, args=(conn,), daemon=True).start()

    def _serve(self, conn: socket.socket) -> None:
        buf = b""
        try:
            while True:
                data = conn.recv(65536)
                if not data:
                    return
                buf += data
                while b"\r\n\r\n" in buf:
                    head, buf = buf.split(b"\r\n\r\n", 1)
                    lines = head.decode("latin-1").split("\r\n")
                    length = next((int(x.split(":", 1)[1]) for x in lines if x.lower().startswith("content-length:")), 0)
                    buf = buf[length:]
                    cseq = next((x.split(":", 1)[1].strip() for x in lines if x.lower().startswith("cseq:")), "1")
                    auth = next((x.split(":", 1)[1].strip() for x in lines if x.lower().startswith("authorization:")), None)
                    method = lines[0].split(" ", 1)[0]
                    if auth:
                        self.auth_headers.append(auth)
                    if method == "OPTIONS":
                        resp = f"RTSP/1.0 200 OK\r\nCSeq: {cseq}\r\nPublic: DESCRIBE, ANNOUNCE, SETUP, PLAY, RECORD, TEARDOWN\r\n\r\n"
                    elif auth is None:
                        resp = f'RTSP/1.0 401 Unauthorized\r\nCSeq: {cseq}\r\nWWW-Authenticate: Basic realm="mediamtx"\r\n\r\n'
                    else:
                        resp = f"RTSP/1.0 {self.code}\r\nCSeq: {cseq}\r\n\r\n"
                    conn.sendall(resp.encode("latin-1"))
        except OSError:
            return
        finally:
            conn.close()

    def close(self) -> None:
        self.sock.close()


@pytest.fixture
def fake_rtsp():
    servers: list[FakeRtsp] = []

    def make(code: str = "404 Not Found") -> FakeRtsp:
        s = FakeRtsp(code)
        servers.append(s)
        return s

    yield make
    for s in servers:
        s.close()
