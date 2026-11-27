"""Object store for evidence (MEDIA-B16-04). Development uses the filesystem; S3-compatible storage comes with cloud
deployment behind the same interface. Keys are chosen by the server under the tenant prefix, writes are exclusive
(never overwrite) and every object is stored with its SHA-256."""
from __future__ import annotations

import hashlib
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path


class FsObjectStore:
    def __init__(self, root: Path) -> None:
        self.root = root

    def _path(self, key: str) -> Path:
        p = (self.root / key).resolve()
        if self.root.resolve() not in p.parents:
            raise ValueError("object key escapes the store")
        return p

    def new_key(self, tenant_id: uuid.UUID, kind: str, ext: str) -> str:
        now = datetime.now(timezone.utc)
        return f"{tenant_id}/{kind}/{now:%Y/%m}/{uuid.uuid4().hex}.{ext}"

    def put(self, tenant_id: uuid.UUID, key: str, data: bytes) -> bytes:
        if not key.startswith(f"{tenant_id}/"):
            raise ValueError("object key outside the tenant prefix")
        p = self._path(key)
        p.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        return hashlib.sha256(data).digest()

    def get(self, tenant_id: uuid.UUID, key: str, expected_sha256: bytes | None = None) -> bytes:
        if not key.startswith(f"{tenant_id}/"):
            raise ValueError("object key outside the tenant prefix")
        data = self._path(key).read_bytes()
        if expected_sha256 is not None and hashlib.sha256(data).digest() != expected_sha256:
            raise ValueError("object integrity check failed")
        return data
