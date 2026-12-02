"""Settings from environment variables, with local-only fallbacks for development and tests.

Production refuses every development fallback: secrets come only from AIV_* variables or files in AIV_KEYS_DIR.

Secrets are separate per purpose (D-225) and each process loads only what it uses (security review AUTHZ-1/ACI-03/
MAO-2; round-2 verification: the internet-facing API used to hold the lease key and every internal bearer token):
- signing keys (KEY_PURPOSES): device tokens, media tickets and AI event leases;
- service tokens (SERVICE_ACCOUNTS): one random bearer value per internal caller (media agent, AI worker), never derived
  from a signing key. The internal API keeps only their SHA-256 and compares in constant time, so the process that
  checks the tokens cannot replay them.

load_settings(component) picks what a process holds (COMPONENTS):

| component  | signing keys              | service tokens         | who                                   |
|------------|---------------------------|------------------------|---------------------------------------|
| "api"      | device_token, media_ticket | none                   | public API (api/app.py)               |
| "internal" | media_ticket, ai_lease    | SHA-256 of each only   | internal API (internal/app.py)        |
| "all"      | all three                 | plain tokens + hashes  | tests and tools; never a server       |

Production key directory per component (AIV_KEYS_DIR; one directory per process, readable only by its service user):
- public API:   device_token.key, media_ticket.key. Start-up refuses ai_lease.key, svc_*.key, svc_*.sha256 or any
                AIV_SVC_* variable, so a shared directory is caught instead of silently handing the API every secret.
- internal API: media_ticket.key, ai_lease.key, svc_media_agent.sha256, svc_ai_worker.sha256 (hex SHA-256 of each token,
                or AIV_SVC_MEDIA_AGENT_TOKEN_SHA256 / AIV_SVC_AI_WORKER_TOKEN_SHA256). Start-up refuses a plain token
                (svc_*.key, AIV_SVC_*_TOKEN) and device_token.key.
- media agent:  media_ticket.key and its own token (AIV_INTERNAL_TOKEN or svc_media_agent.key; media/agent app.py).
- AI worker:    its own token only (AIV_INTERNAL_TOKEN; ai-engine worker.py).
Key files hold hex (keys: at least 32 bytes). Tokens have at least MIN_SERVICE_TOKEN_CHARS characters; the hash file is
made from the token file with: sha256 of the token's UTF-8 bytes, as 64 lower-case hex characters.

Development generates every secret once into .local/secrets/keys.json (svc_media_agent, svc_ai_worker for the tokens),
where each dev process reads only its own entries.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
LOCAL_SECRETS = ROOT / ".local" / "secrets"
KEY_PURPOSES = ("device_token", "media_ticket", "ai_lease")
SERVICE_ACCOUNTS = {"media_agent": "svc_media_agent", "ai_worker": "svc_ai_worker"}  # account -> secret name
SERVICE_TOKEN_ENV = {"media_agent": "AIV_SVC_MEDIA_AGENT_TOKEN", "ai_worker": "AIV_SVC_AI_WORKER_TOKEN"}
SERVICE_HASH_ENV = {acc: f"{name}_SHA256" for acc, name in SERVICE_TOKEN_ENV.items()}
MIN_SERVICE_TOKEN_CHARS = 32
# component -> (signing key purposes, service token form: None, "hash" or "plain")
COMPONENTS: dict[str, tuple[tuple[str, ...], str | None]] = {
    "api": (("device_token", "media_ticket"), None),
    "internal": (("media_ticket", "ai_lease"), "hash"),
    "all": (KEY_PURPOSES, "plain"),
}
_HEX64 = re.compile(r"^[0-9a-f]{64}$")


@dataclass(frozen=True)
class Settings:
    env: str
    db_api_dsn: str
    public_app_origin: str
    mail_dir: Path
    keys: dict[str, bytes] = field(repr=False)
    service_tokens: dict[str, str] = field(repr=False, default_factory=dict)  # account -> bearer token ("all" only)
    media_public_base: str = "/media"                  # WHEP base the browser uses; same origin (proxied to MediaMTX)
    media_ingest_base: str = "rtsp://127.0.0.1:8554"    # where edges publish (RTSPS in production)
    media_read_base: str = "rtsp://127.0.0.1:8554"      # private RTSP the AI worker reads
    object_dir: Path = ROOT / ".local" / "objects"
    service_token_hashes: dict[str, bytes] = field(repr=False, default_factory=dict)  # account -> SHA-256 of its token
    component: str = "all"

    @property
    def production(self) -> bool:
        return self.env == "production"


def token_digest(token: str) -> bytes:
    """What the internal API stores and compares for a service token."""
    return hashlib.sha256(token.encode("utf-8")).digest()


@contextmanager
def _file_lock(path: Path, timeout: float = 15.0):
    """Cross-process lock for the development secrets file: the API, the internal API and tools may start at the same
    moment, and all of them must end up with the same generated values."""
    lock = path.with_name(path.name + ".lock")
    deadline = time.time() + timeout
    while True:
        try:
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            break
        except FileExistsError:
            try:
                if time.time() - lock.stat().st_mtime > 30:  # left behind by a crashed process
                    lock.unlink(missing_ok=True)
                    continue
            except FileNotFoundError:
                continue
            if time.time() > deadline:
                raise RuntimeError(f"could not lock {path}")
            time.sleep(0.05)
    try:
        yield
    finally:
        os.close(fd)
        lock.unlink(missing_ok=True)


def _dev_secrets() -> tuple[dict[str, bytes], dict[str, str]]:
    """Development and test secrets in .local/secrets/keys.json: missing entries are generated once and never changed.
    Every entry is generated whichever process starts first; the caller keeps only what its component uses."""
    path = LOCAL_SECRETS / "keys.json"
    LOCAL_SECRETS.mkdir(parents=True, exist_ok=True)
    names = list(KEY_PURPOSES) + list(SERVICE_ACCOUNTS.values())
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    if any(not data.get(n) for n in names):
        with _file_lock(path):
            data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}  # re-read under the lock
            for n in names:
                if not data.get(n):
                    data[n] = secrets.token_hex(32)
            tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
            tmp.write_text(json.dumps(data), encoding="utf-8")
            for attempt in range(50):  # Windows refuses the replace while a reader holds the file open
                try:
                    os.replace(tmp, path)
                    break
                except PermissionError:
                    if attempt == 49:
                        raise
                    time.sleep(0.05)
    keys = {p: bytes.fromhex(data[p]) for p in KEY_PURPOSES}
    tokens = {acc: (os.environ.get(SERVICE_TOKEN_ENV[acc]) or "").strip() or data[name] for acc, name in SERVICE_ACCOUNTS.items()}
    return keys, tokens


def _keys_from_dir(directory: Path, purposes: tuple[str, ...] = KEY_PURPOSES) -> dict[str, bytes]:
    keys = {}
    for p in purposes:
        f = directory / f"{p}.key"
        if not f.exists():
            raise RuntimeError(f"missing key file {f}")
        keys[p] = bytes.fromhex(f.read_text(encoding="utf-8").strip())
        if len(keys[p]) < 32:
            raise RuntimeError(f"key {p} is shorter than 256 bits")
    return keys


def _plain_token(directory: Path, acc: str) -> str:
    tok = (os.environ.get(SERVICE_TOKEN_ENV[acc]) or "").strip()
    f = directory / f"{SERVICE_ACCOUNTS[acc]}.key"
    if not tok and f.exists():
        tok = f.read_text(encoding="utf-8").strip()
    if not tok:
        raise RuntimeError(f"missing service token for {acc}: set {SERVICE_TOKEN_ENV[acc]} or provide {f}")
    return tok


def _tokens_explicit(directory: Path) -> dict[str, str]:
    """Service tokens from AIV_SVC_*_TOKEN or AIV_KEYS_DIR/<name>.key; nothing is generated, derived or shared."""
    return {acc: _plain_token(directory, acc) for acc in SERVICE_ACCOUNTS}


def _token_hashes_explicit(directory: Path, *, production: bool) -> dict[str, bytes]:
    """SHA-256 of each service token from AIV_SVC_*_TOKEN_SHA256 or AIV_KEYS_DIR/<name>.sha256. Outside production a
    plain token (variable or <name>.key) is hashed here as a convenience; production refuses it (see the module notes)."""
    hashes = {}
    for acc, name in SERVICE_ACCOUNTS.items():
        f = directory / f"{name}.sha256"
        value = (os.environ.get(SERVICE_HASH_ENV[acc]) or "").strip().lower()
        if not value and f.exists():
            value = f.read_text(encoding="utf-8").strip().lower()
        if value:
            if not _HEX64.match(value):
                raise RuntimeError(f"service token hash for {acc} must be 64 hex characters (SHA-256)")
            hashes[acc] = bytes.fromhex(value)
            continue
        if production:
            raise RuntimeError(f"missing service token hash for {acc}: set {SERVICE_HASH_ENV[acc]} or provide {f} "
                               f"(the internal API keeps only the SHA-256 of each token)")
        plain = _plain_token(directory, acc)
        _check_tokens({acc: plain}, {})
        hashes[acc] = token_digest(plain)
    return hashes


def _refuse_foreign_secrets(directory: Path, component: str) -> None:
    """Production: a component's key directory and environment hold only its own secrets (module notes)."""
    if component == "api":
        files = ["ai_lease.key"] + [f"{n}.key" for n in SERVICE_ACCOUNTS.values()] + [f"{n}.sha256" for n in SERVICE_ACCOUNTS.values()]
        names = list(SERVICE_TOKEN_ENV.values()) + list(SERVICE_HASH_ENV.values())
    elif component == "internal":
        files = ["device_token.key"] + [f"{n}.key" for n in SERVICE_ACCOUNTS.values()]
        names = list(SERVICE_TOKEN_ENV.values())
    else:
        return
    found = [f for f in files if (directory / f).exists()] + [n for n in names if (os.environ.get(n) or "").strip()]
    if found:
        raise RuntimeError(f"the {component} process must not hold {', '.join(found)}: give each component its own "
                           f"AIV_KEYS_DIR and environment (core/config.py)")


def _check_tokens(tokens: dict[str, str], keys: dict[str, bytes]) -> None:
    key_hex = {k.hex() for k in keys.values()}
    for acc, tok in tokens.items():
        if len(tok) < MIN_SERVICE_TOKEN_CHARS or any(c.isspace() for c in tok):
            raise RuntimeError(f"service token for {acc} must have at least {MIN_SERVICE_TOKEN_CHARS} characters and no spaces")
        if tok.lower() in key_hex:
            raise RuntimeError(f"service token for {acc} equals a signing key; generate a separate random value")
    if len(set(tokens.values())) != len(tokens):
        raise RuntimeError("every internal service account needs its own token")


def _check_hashes(hashes: dict[str, bytes], keys: dict[str, bytes]) -> None:
    derived = {token_digest(k.hex()) for k in keys.values()}
    for acc, h in hashes.items():
        if h in derived:
            raise RuntimeError(f"service token for {acc} equals a signing key; generate a separate random value")
    if len(set(hashes.values())) != len(hashes):
        raise RuntimeError("every internal service account needs its own token")


def load_settings(component: str = "all", **overrides) -> Settings:
    """component: "api" (public API), "internal" (internal API) or "all" (tests and tools); see the module notes."""
    if component not in COMPONENTS:
        raise RuntimeError(f"unknown component {component!r}")
    purposes, token_form = COMPONENTS[component]
    env = overrides.pop("env", None) or os.environ.get("AIV_ENV", "dev")
    if env not in ("dev", "test", "production"):
        raise RuntimeError(f"AIV_ENV must be dev, test or production, not {env!r}")
    dsn = overrides.pop("db_api_dsn", None) or os.environ.get("AIV_DB_API_DSN", "")
    keys_dir = os.environ.get("AIV_KEYS_DIR")
    production = env == "production"
    tokens: dict[str, str] = {}
    hashes: dict[str, bytes] = {}
    if production and (not dsn or not keys_dir):
        raise RuntimeError("production needs AIV_DB_API_DSN and AIV_KEYS_DIR; development fallbacks are disabled")
    if not dsn:
        from aivision_backend.db import devdb
        dsn = devdb.dsn("app_api")
    if keys_dir:
        directory = Path(keys_dir)
        if production:
            _refuse_foreign_secrets(directory, component)
        keys = _keys_from_dir(directory, purposes)
        if token_form == "plain":
            tokens = _tokens_explicit(directory)
        elif token_form == "hash":
            hashes = _token_hashes_explicit(directory, production=production)
    else:
        all_keys, all_tokens = _dev_secrets()
        _check_tokens(all_tokens, all_keys)
        keys = {p: all_keys[p] for p in purposes}
        if token_form == "plain":
            tokens = all_tokens
        elif token_form == "hash":
            hashes = {acc: token_digest(tok) for acc, tok in all_tokens.items()}
    if tokens:
        _check_tokens(tokens, keys)
        hashes = {acc: token_digest(tok) for acc, tok in tokens.items()}
    _check_hashes(hashes, keys)
    origin = overrides.pop("public_app_origin", None) or os.environ.get("AIV_PUBLIC_APP_ORIGIN", "https://app.localhost:8443")
    mail_dir = Path(overrides.pop("mail_dir", None) or os.environ.get("AIV_MAIL_DIR", ROOT / ".local" / "mail"))
    if os.environ.get("AIV_OBJECT_DIR") and "object_dir" not in overrides:
        overrides["object_dir"] = Path(os.environ["AIV_OBJECT_DIR"])
    for env_name, field_name in (("AIV_MEDIA_PUBLIC_BASE", "media_public_base"), ("AIV_MEDIA_INGEST_BASE", "media_ingest_base"),
                                 ("AIV_MEDIA_READ_BASE", "media_read_base")):
        if os.environ.get(env_name) and field_name not in overrides:
            overrides[field_name] = os.environ[env_name].rstrip("/")
    return Settings(env=env, db_api_dsn=dsn, public_app_origin=origin.rstrip("/"), mail_dir=mail_dir, keys=keys,
                    service_tokens=tokens, service_token_hashes=hashes, component=component, **overrides)
