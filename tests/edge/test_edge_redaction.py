"""Credential redaction in messages and in the JSON-lines log file."""
from __future__ import annotations

import json
import logging
import secrets

from aivision_edge import logs
from aivision_edge.adapters import get_adapter
from aivision_edge.adapters.base import RecorderTarget
from aivision_edge.redact import REDACTED, redact, redact_obj, register_secret, url_without_credentials
from aivision_edge.rtsp import Credentials


def test_url_userinfo_is_removed():
    pw = secrets.token_urlsafe(10)
    url = f"rtsp://admin:{pw}@192.168.1.64:554/Streaming/Channels/101"
    out = redact(f"pulling {url} now")
    assert pw not in out and "admin" not in out and f"rtsp://{REDACTED}@192.168.1.64:554/Streaming/Channels/101" in out
    assert redact(f"rtsps://pub:{pw}@ingest.example:8322/t/x") == f"rtsps://{REDACTED}@ingest.example:8322/t/x"
    assert url_without_credentials(url) == "rtsp://192.168.1.64:554/Streaming/Channels/101"


def test_headers_tokens_and_digest_fields():
    tok = secrets.token_urlsafe(30)
    assert tok not in redact(f"Authorization: Bearer {tok}")
    assert tok not in redact(f"sending bearer {tok} to the cloud")
    d = 'Authorization: Digest username="admin", realm="ipcam", nonce="abc", uri="rtsp://x/", response="0123456789abcdef"'
    out = redact(d)
    assert "0123456789abcdef" not in out and "admin" not in out
    basic = redact("Proxy-Authorization: Basic YWRtaW46c2VjcmV0MTIz")
    assert "YWRtaW46c2VjcmV0MTIz" not in basic
    nonce_only = redact('WWW-Authenticate: Digest realm="ipcam", nonce="7e82db72cbee74fd"')
    assert "7e82db72cbee74fd" not in nonce_only


def test_json_and_key_value_fields():
    s1, s2 = secrets.token_urlsafe(12), secrets.token_urlsafe(12)
    out = redact(json.dumps({"device_secret": s1, "user": "x", "code": "device_revoked"}) + f" password={s2}")
    assert s1 not in out and s2 not in out
    assert "device_revoked" in out  # problem+json error codes stay readable
    obj = redact_obj({"password": s1, "nested": [{"access_token": s2}], "note": f"token={s2}", "status": "online"})
    assert obj["password"] == REDACTED and obj["nested"][0]["access_token"] == REDACTED and s2 not in obj["note"]
    assert obj["status"] == "online"


def test_registered_secrets_are_removed_everywhere_including_percent_encoded():
    pw = "p@ss w/rd:" + secrets.token_hex(4)
    register_secret(pw)
    from urllib.parse import quote
    assert pw not in redact(f"weird text {pw} here") and quote(pw, safe="") not in redact(f"q={quote(pw, safe='')}")


def test_secret_url_never_prints_the_password():
    pw = secrets.token_urlsafe(10)
    a = get_adapter("mock", RecorderTarget("127.0.0.77", 10654, Credentials("viewer", pw)))
    ch = a.channels()[0]
    su = a.source_url(ch)
    assert pw not in str(su) and pw not in repr(su) and pw not in f"{su}"
    assert su.reveal().startswith("rtsp://viewer:") and pw in su.reveal()
    assert a.stream_url(ch) == "rtsp://127.0.0.77:10654/Streaming/Channels/101"
    assert pw not in repr(Credentials("viewer", pw))


def test_json_log_file_contains_no_secret(tmp_path):
    pw, tok, dev = secrets.token_urlsafe(12), secrets.token_urlsafe(30), secrets.token_urlsafe(32)
    register_secret(dev)
    log = logs.setup(tmp_path, console_level=logging.CRITICAL)
    try:
        log.info(f"connecting rtsp://admin:{pw}@10.0.0.9:554/ch1")
        logs.log_event(log, "test.event", "with fields", url=f"rtsp://admin:{pw}@10.0.0.9/x", headers={"Authorization": f"Bearer {tok}"},
                       password=pw, note=f"secret is {dev}", status="online")
        try:
            raise RuntimeError(f"failed with Bearer {tok}")
        except RuntimeError:
            log.exception("boom")
    finally:
        logs.flush()
        for h in list(log.handlers):
            h.close()
            log.removeHandler(h)
    text = (tmp_path / "logs" / "edge.jsonl").read_text(encoding="utf-8")
    lines = [json.loads(x) for x in text.splitlines()]
    assert len(lines) == 3 and lines[1]["event"] == "test.event" and lines[1]["status"] == "online"
    for s in (pw, tok, dev):
        assert s not in text
