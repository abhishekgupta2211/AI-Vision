"""Service-token rules stay the same everywhere a plain token exists, and the generator writes a matching pair
(round-2 verification: the internal API keeps only token hashes, so the media agent, the AI worker and the generator
enforce the length and whitespace rule of backend core/config.py themselves)."""
from __future__ import annotations

import ast
import hashlib
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
HOLDERS = ("backend/src/aivision_backend/core/config.py", "media/agent/src/aivision_media_agent/app.py",
           "ai-engine/src/aivision_ai/worker.py", "scripts/py/gen_service_token.py")


def _constant(rel: str, name: str):
    tree = ast.parse((ROOT / rel).read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in node.targets):
            return ast.literal_eval(node.value)
    raise AssertionError(f"{rel} defines no {name}")


def test_every_token_holder_uses_the_same_minimum_length():
    values = {rel: _constant(rel, "MIN_SERVICE_TOKEN_CHARS") for rel in HOLDERS}
    assert set(values.values()) == {32}, values


def _generator():
    spec = importlib.util.spec_from_file_location("gen_service_token", ROOT / "scripts" / "py" / "gen_service_token.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_generator_writes_a_token_and_its_matching_hash(tmp_path, capsys):
    gen = _generator()
    agent_dir, internal_dir = tmp_path / "agent", tmp_path / "internal"
    assert gen.main(["svc_media_agent", "--token-dir", str(agent_dir), "--hash-dir", str(internal_dir)]) == 0
    token = (agent_dir / "svc_media_agent.key").read_text(encoding="utf-8")
    digest = (internal_dir / "svc_media_agent.sha256").read_text(encoding="utf-8").strip()
    assert len(token) >= 32 and not any(c.isspace() for c in token)
    assert digest == hashlib.sha256(token.encode("utf-8")).hexdigest() and len(digest) == 64
    assert token not in capsys.readouterr().out                         # nothing secret is printed
    # never overwrites without --force; --force rotates both files together
    assert gen.main(["svc_media_agent", "--token-dir", str(agent_dir), "--hash-dir", str(internal_dir)]) == 2
    assert (agent_dir / "svc_media_agent.key").read_text(encoding="utf-8") == token
    assert gen.main(["svc_media_agent", "--token-dir", str(agent_dir), "--hash-dir", str(internal_dir), "--force"]) == 0
    rotated = (agent_dir / "svc_media_agent.key").read_text(encoding="utf-8")
    assert rotated != token
    assert (internal_dir / "svc_media_agent.sha256").read_text(encoding="utf-8").strip() == hashlib.sha256(rotated.encode()).hexdigest()
    with pytest.raises(SystemExit):
        gen.main(["svc_unknown", "--token-dir", str(agent_dir), "--hash-dir", str(internal_dir)])


def test_the_internal_api_accepts_what_the_generator_writes(tmp_path):
    """The hash file is in the format core/config.py reads (64 lower-case hex characters of SHA-256)."""
    import re
    gen = _generator()
    token_file, hash_file = gen.generate("svc_ai_worker", tmp_path / "w", tmp_path / "i")
    assert re.fullmatch(r"[0-9a-f]{64}", hash_file.read_text(encoding="utf-8").strip())
    assert token_file.name == "svc_ai_worker.key" and hash_file.name == "svc_ai_worker.sha256"
