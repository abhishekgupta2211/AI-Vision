"""Unit tests for passwords, tokens and codes (no database)."""
from __future__ import annotations

import time

import pytest

from aivision_backend.core import security as s


def test_password_hash_roundtrip_and_salt():
    h1, h2 = s.hash_password("a long enough secret 1"), s.hash_password("a long enough secret 1")
    assert h1 != h2 and h1.startswith("scrypt$32768$8$1$")
    assert s.verify_password("a long enough secret 1", h1)
    assert not s.verify_password("a long enough secret 2", h1)
    assert not s.verify_password("x", "garbage") and not s.verify_password("x", "md5$1$2$3$4$5")


@pytest.mark.parametrize("pw,ok", [("short", False), ("aaaaaaaaaaaaaaaa", False), ("correct horse battery", True),
                                   ("x" * 257, False)])
def test_password_policy(pw, ok):
    assert (s.password_problem(pw) is None) == ok


def test_password_may_not_contain_email_name():
    assert s.password_problem("rajesh-strong-pass-1", "rajesh@example.com") is not None


@pytest.mark.parametrize("email,norm", [(" User@Example.COM ", "user@example.com"), ("bad", None), ("a@b", None), ("x@y.co", "x@y.co")])
def test_email_normalization(email, norm):
    assert s.normalize_email(email) == norm


def test_signed_tokens_are_typed_audience_bound_and_expire():
    key = b"k" * 32
    t = s.sign({"sub": "1", "aud": "edge", "exp": time.time() + 60}, key, typ="dt+jwt")
    assert s.verify(t, key, typ="dt+jwt", aud="edge")["sub"] == "1"
    for kwargs in ({"typ": "mt+jwt", "aud": "edge"}, {"typ": "dt+jwt", "aud": "media"}):
        with pytest.raises(s.TokenError):
            s.verify(t, key, **kwargs)
    with pytest.raises(s.TokenError):
        s.verify(t, b"x" * 32, typ="dt+jwt", aud="edge")
    with pytest.raises(s.TokenError):
        s.verify(t, key, typ="dt+jwt", aud="edge", now=time.time() + 3600)
    h, p, sig = t.split(".")
    with pytest.raises(s.TokenError):
        s.verify(f"{h}.{p}x.{sig}", key, typ="dt+jwt", aud="edge")
    with pytest.raises(s.TokenError):
        s.verify("not-a-token", key, typ="dt+jwt", aud="edge")


def test_pairing_code_format_and_normalization():
    code = s.new_pairing_code()
    assert len(code) == 9 and code[4] == "-"
    assert s.normalize_pairing_code(code.lower()) == code.replace("-", "")
    assert s.normalize_pairing_code("abcd-efol") == "ABCDEF01"
    assert len(s.new_match_code()) == 6
