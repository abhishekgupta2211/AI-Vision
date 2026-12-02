"""AI worker, round-2 verification follow-up (2026-12-02): production refuses a weak service token.

The internal API keeps only the SHA-256 of each service token (round 2), so it can no longer check the length and
whitespace rule that round 1 enforced on the plain token. The worker holds the plain token and checks it itself.
Before: worker._service_token({'AIV_ENV': 'production', 'AIV_INTERNAL_TOKEN': 'agent'}) returned 'agent'.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "ai-engine" / "src"))

from aivision_ai import worker as wk  # noqa: E402


@pytest.mark.parametrize("weak", ["agent", "a b", "x" * 31, "x" * 20 + " " + "y" * 20, "x" * 20 + "\n" + "y" * 20])
def test_production_refuses_a_weak_token(weak):
    with pytest.raises(RuntimeError, match="at least 32 characters") as e:
        wk._service_token({"AIV_ENV": "production", "AIV_INTERNAL_TOKEN": weak})
    assert weak not in str(e.value)  # the message never repeats the token


def test_production_accepts_a_strong_token_and_still_needs_one(tmp_path):
    strong = "Kp9_" * 10 + "abc"
    assert wk._service_token({"AIV_ENV": "production", "AIV_INTERNAL_TOKEN": f"  {strong}\n"}) == strong  # trimmed first
    with pytest.raises(RuntimeError, match="production needs AIV_INTERNAL_TOKEN"):
        wk._service_token({"AIV_ENV": "production", "AIV_INTERNAL_TOKEN": "   "}, tmp_path / "missing.json")


def test_development_keeps_short_tokens_working():
    assert wk._service_token({"AIV_INTERNAL_TOKEN": "from-env"}) == "from-env"
    assert wk._service_token({"AIV_ENV": "dev", "AIV_INTERNAL_TOKEN": "dev token"}) == "dev token"
