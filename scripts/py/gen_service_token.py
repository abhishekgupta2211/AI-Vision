"""Make one internal service token and its SHA-256 hash file together (core/config.py, D-150).

The caller (media agent, AI worker) holds the plain token; the internal API keeps only the hash, so it cannot check the
token's strength itself. This script writes both from one random value, so they always match:

    python scripts/py/gen_service_token.py svc_media_agent --token-dir <media agent AIV_KEYS_DIR> --hash-dir <internal API AIV_KEYS_DIR>
    python scripts/py/gen_service_token.py svc_ai_worker --token-dir <AI worker secrets dir> --hash-dir <internal API AIV_KEYS_DIR>

<token-dir>/<name>.key holds the token (43 URL-safe characters, 256 random bits); <hash-dir>/<name>.sha256 holds the
64 lower-case hex characters of the SHA-256 of its UTF-8 bytes. The AI worker reads its token from AIV_INTERNAL_TOKEN:
load it into the service's environment from the .key file. Existing files are never overwritten (--force replaces both,
which is a rotation: restart the caller and the internal API). Nothing secret is printed.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import secrets
import sys
from pathlib import Path

NAMES = ("svc_media_agent", "svc_ai_worker")  # core/config.py SERVICE_ACCOUNTS
MIN_SERVICE_TOKEN_CHARS = 32                   # core/config.py (tests/repo/test_service_tokens.py keeps them equal)


def new_token() -> str:
    tok = secrets.token_urlsafe(32)
    assert len(tok) >= MIN_SERVICE_TOKEN_CHARS and not any(c.isspace() for c in tok)
    return tok


def digest_hex(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _write_private(path: Path, text: str, force: bool) -> None:
    """Create the file readable by its owner only (POSIX mode 0600; on Windows the directory ACL applies)."""
    flags = os.O_WRONLY | os.O_CREAT | (os.O_TRUNC if force else os.O_EXCL) | getattr(os, "O_BINARY", 0)
    fd = os.open(path, flags, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(text.encode("utf-8"))


def generate(name: str, token_dir: Path, hash_dir: Path, *, force: bool = False) -> tuple[Path, Path]:
    if name not in NAMES:
        raise ValueError(f"unknown service account {name!r}; one of {', '.join(NAMES)}")
    token_file, hash_file = token_dir / f"{name}.key", hash_dir / f"{name}.sha256"
    if not force:
        existing = [str(p) for p in (token_file, hash_file) if p.exists()]
        if existing:
            raise FileExistsError(f"refusing to overwrite {', '.join(existing)} (use --force to rotate)")
    token_dir.mkdir(parents=True, exist_ok=True)
    hash_dir.mkdir(parents=True, exist_ok=True)
    token = new_token()
    _write_private(token_file, token, force)
    _write_private(hash_file, digest_hex(token) + "\n", force)
    return token_file, hash_file


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("name", choices=NAMES)
    ap.add_argument("--token-dir", required=True, type=Path, help="where the caller's <name>.key goes")
    ap.add_argument("--hash-dir", required=True, type=Path, help="the internal API's AIV_KEYS_DIR (<name>.sha256)")
    ap.add_argument("--force", action="store_true", help="replace existing files (rotation)")
    a = ap.parse_args(argv)
    try:
        token_file, hash_file = generate(a.name, a.token_dir, a.hash_dir, force=a.force)
    except (ValueError, FileExistsError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(f"wrote {token_file} (token) and {hash_file} (SHA-256 for the internal API)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
