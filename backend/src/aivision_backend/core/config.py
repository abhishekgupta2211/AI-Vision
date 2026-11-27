"""Settings from environment variables, with local-only fallbacks for development and tests.

Production refuses every development fallback: secrets come only from AIV_* variables or files in AIV_KEYS_DIR.
"""
from __future__ import annotations

import json
import os
import secrets
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
LOCAL_SECRETS = ROOT / ".local" / "secrets"
KEY_PURPOSES = ("device_token", "media_ticket", "internal_service")


@dataclass(frozen=True)
class Settings:
    env: str
    db_api_dsn: str
    public_app_origin: str
    mail_dir: Path
    keys: dict[str, bytes] = field(repr=False)
    internal_service_token: str = field(repr=False, default="")
    media_public_base: str = "/media"                  # WHEP base the browser uses; same origin (proxied to MediaMTX)
    media_ingest_base: str = "rtsp://127.0.0.1:8554"    # where edges publish (RTSPS in production)
    media_read_base: str = "rtsp://127.0.0.1:8554"      # private RTSP the AI worker reads
    object_dir: Path = ROOT / ".local" / "objects"

    @property
    def production(self) -> bool:
        return self.env == "production"


def _dev_keys() -> dict[str, bytes]:
    path = LOCAL_SECRETS / "keys.json"
    if not path.exists():
        LOCAL_SECRETS.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({p: secrets.token_hex(32) for p in KEY_PURPOSES}), encoding="utf-8")
    data = json.loads(path.read_text(encoding="utf-8"))
    changed = False
    for p in KEY_PURPOSES:
        if p not in data:
            data[p] = secrets.token_hex(32)
            changed = True
    if changed:
        path.write_text(json.dumps(data), encoding="utf-8")
    return {p: bytes.fromhex(data[p]) for p in KEY_PURPOSES}


def _keys_from_dir(directory: Path) -> dict[str, bytes]:
    keys = {}
    for p in KEY_PURPOSES:
        f = directory / f"{p}.key"
        if not f.exists():
            raise RuntimeError(f"missing key file {f}")
        keys[p] = bytes.fromhex(f.read_text(encoding="utf-8").strip())
        if len(keys[p]) < 32:
            raise RuntimeError(f"key {p} is shorter than 256 bits")
    return keys


def load_settings(**overrides) -> Settings:
    env = overrides.pop("env", None) or os.environ.get("AIV_ENV", "dev")
    if env not in ("dev", "test", "production"):
        raise RuntimeError(f"AIV_ENV must be dev, test or production, not {env!r}")
    dsn = overrides.pop("db_api_dsn", None) or os.environ.get("AIV_DB_API_DSN", "")
    keys_dir = os.environ.get("AIV_KEYS_DIR")
    if env == "production":
        if not dsn or not keys_dir:
            raise RuntimeError("production needs AIV_DB_API_DSN and AIV_KEYS_DIR; development fallbacks are disabled")
        keys = _keys_from_dir(Path(keys_dir))
    else:
        if not dsn:
            from aivision_backend.db import devdb
            dsn = devdb.dsn("app_api")
        keys = _keys_from_dir(Path(keys_dir)) if keys_dir else _dev_keys()
    origin = overrides.pop("public_app_origin", None) or os.environ.get("AIV_PUBLIC_APP_ORIGIN", "https://app.localhost:8443")
    mail_dir = Path(overrides.pop("mail_dir", None) or os.environ.get("AIV_MAIL_DIR", ROOT / ".local" / "mail"))
    internal = os.environ.get("AIV_INTERNAL_TOKEN") or keys["internal_service"].hex()
    if os.environ.get("AIV_OBJECT_DIR") and "object_dir" not in overrides:
        overrides["object_dir"] = Path(os.environ["AIV_OBJECT_DIR"])
    for env_name, field_name in (("AIV_MEDIA_PUBLIC_BASE", "media_public_base"), ("AIV_MEDIA_INGEST_BASE", "media_ingest_base"),
                                 ("AIV_MEDIA_READ_BASE", "media_read_base")):
        if os.environ.get(env_name) and field_name not in overrides:
            overrides[field_name] = os.environ[env_name].rstrip("/")
    return Settings(env=env, db_api_dsn=dsn, public_app_origin=origin.rstrip("/"), mail_dir=mail_dir, keys=keys,
                    internal_service_token=internal, **overrides)
