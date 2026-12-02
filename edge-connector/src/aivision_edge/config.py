"""Data directory and persistent state of one connector install.

Location: AIV_EDGE_DATA_DIR, or <repository>\\.local\\edge-<instance> (instance from --instance / AIV_EDGE_INSTANCE,
default 'default'). Files:
  state.json        cloud identity (api, device id, site id), recorder inventory (no secrets) - atomic writes
  vault.json        DPAPI-encrypted secrets (aivision_edge.vault)
  install.key       per-install DPAPI entropy (random, itself DPAPI-protected)
  canary.json       per-recorder credentialed-attempt history (aivision_edge.canary)
  status.json       last agent snapshot for 'status'
  agent.lock        held while 'run' is active (one agent per data dir)
  logs\\edge.jsonl   JSON-lines log (rotated)
"""
from __future__ import annotations

import json
import os
import re
import sys
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path

INSTANCE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
STATE_VERSION = 1


def repo_root() -> Path:
    env = os.environ.get("AIV_ROOT")
    if env and (Path(env) / ".tools").is_dir():
        return Path(env)
    return Path(__file__).resolve().parents[3]


def resolve_data_dir(instance: str | None = None) -> Path:
    env = os.environ.get("AIV_EDGE_DATA_DIR")
    if env:
        return Path(env)
    inst = instance or os.environ.get("AIV_EDGE_INSTANCE") or "default"
    if not INSTANCE_RE.match(inst):
        raise ValueError("the instance name may contain letters, digits, '.', '_' and '-' only")
    return repo_root() / ".local" / f"edge-{inst}"


def atomic_write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{uuid.uuid4().hex[:8]}.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, default=str)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def read_json(path: Path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default
    except (ValueError, OSError) as e:
        raise ConfigError(f"{path.name} is unreadable: {e}") from e


class ConfigError(RuntimeError):
    pass


@dataclass
class ChannelRecord:
    channel_key: str
    name: str
    source_path: str
    profile: str = "sub"
    input_kind: str = "unknown"
    codec: str | None = None
    width: int | None = None
    height: int | None = None
    fps: float | None = None
    b_frames: bool | None = None
    cloud_id: str | None = None


@dataclass
class RecorderRecord:
    local_id: str
    name: str
    adapter: str
    host: str
    port: int
    device_uid: str
    vendor: str | None = None
    model: str | None = None
    firmware: str | None = None
    allow_basic: bool = False
    channels: list[ChannelRecord] = field(default_factory=list)
    cloud_id: str | None = None
    added_at: str | None = None

    @property
    def key(self) -> str:
        """Recorder identity for the canary rule (one recorder = one address and port)."""
        return f"{self.host}:{self.port}"

    @property
    def secret_name(self) -> str:
        return f"recorder:{self.local_id}"

    @classmethod
    def from_dict(cls, d: dict) -> "RecorderRecord":
        d = dict(d)
        chans = [ChannelRecord(**c) for c in d.pop("channels", [])]
        return cls(**d, channels=chans)


@dataclass
class EdgeState:
    api_base: str | None = None
    device_id: str | None = None
    site_id: str | None = None
    device_name: str | None = None
    hostname: str | None = None
    paired_at: str | None = None
    revoked_at: str | None = None
    pending_pairing_id: str | None = None
    recorders: list[RecorderRecord] = field(default_factory=list)

    @property
    def paired(self) -> bool:
        return bool(self.device_id and self.api_base and not self.revoked_at)

    def recorder_by_cloud_id(self, cloud_id: str) -> RecorderRecord | None:
        return next((r for r in self.recorders if r.cloud_id == cloud_id), None)

    def recorder_by_key(self, host: str, port: int) -> RecorderRecord | None:
        return next((r for r in self.recorders if r.host == host and r.port == port), None)


class DataDir:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)

    @property
    def state_file(self) -> Path:
        return self.path / "state.json"

    @property
    def vault_file(self) -> Path:
        return self.path / "vault.json"

    @property
    def entropy_file(self) -> Path:
        return self.path / "install.key"

    @property
    def canary_file(self) -> Path:
        return self.path / "canary.json"

    @property
    def status_file(self) -> Path:
        return self.path / "status.json"

    @property
    def lock_file(self) -> Path:
        return self.path / "agent.lock"

    @property
    def log_file(self) -> Path:
        return self.path / "logs" / "edge.jsonl"

    @property
    def tmp_dir(self) -> Path:
        return self.path / "tmp"

    def ensure(self) -> "DataDir":
        self.path.mkdir(parents=True, exist_ok=True)
        return self

    def load_state(self) -> EdgeState:
        d = read_json(self.state_file, None)
        if not d:
            return EdgeState()
        if d.get("version") != STATE_VERSION:
            raise ConfigError(f"state.json version {d.get('version')} is not supported")
        recs = [RecorderRecord.from_dict(r) for r in d.get("recorders", [])]
        known = {f for f in EdgeState.__dataclass_fields__ if f != "recorders"}
        return EdgeState(**{k: v for k, v in d.items() if k in known}, recorders=recs)

    def save_state(self, st: EdgeState) -> None:
        self.ensure()
        with FileMutex(self.state_file.with_suffix(".lock")):
            atomic_write_json(self.state_file, {"version": STATE_VERSION, **asdict(st)})

    def update_state(self, fn) -> EdgeState:
        """Read-modify-write of state.json under a cross-process lock (the CLI and the agent may both write)."""
        self.ensure()
        with FileMutex(self.state_file.with_suffix(".lock")):
            st = self.load_state()
            fn(st)
            atomic_write_json(self.state_file, {"version": STATE_VERSION, **asdict(st)})
            return st


class FileMutex:
    """Short cross-process critical section on a lock file (msvcrt byte-range lock, released if the process dies)."""

    def __init__(self, lock_path: Path | None, timeout: float = 10.0) -> None:
        self.lock_path = lock_path
        self.timeout = timeout
        self.fh = None
        self._depth = 0

    def __enter__(self):
        if self.lock_path is None or sys.platform != "win32":
            return self
        import msvcrt
        import time
        self.lock_path.parent.mkdir(parents=True, exist_ok=True)
        self.fh = open(self.lock_path, "a+b")
        deadline = time.monotonic() + self.timeout
        while True:
            try:
                self.fh.seek(0)
                msvcrt.locking(self.fh.fileno(), msvcrt.LK_NBLCK, 1)
                return self
            except OSError:
                if time.monotonic() > deadline:
                    self.fh.close()
                    self.fh = None
                    raise TimeoutError(f"{self.lock_path.name} is busy")
                time.sleep(0.05)

    def __exit__(self, *exc):
        if self.fh is None:
            return
        import msvcrt
        try:
            self.fh.seek(0)
            msvcrt.locking(self.fh.fileno(), msvcrt.LK_UNLCK, 1)
        except OSError:
            pass
        finally:
            self.fh.close()
            self.fh = None


class AgentLock:
    """Exclusive, process-lifetime lock on agent.lock (released by Windows if the process dies)."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.fh = None

    def acquire(self) -> bool:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fh = open(self.path, "a+b")
        try:
            if sys.platform == "win32":
                import msvcrt
                fh.seek(0)
                msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
            else:  # pragma: no cover
                import fcntl
                fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            fh.close()
            return False
        fh.seek(0)
        fh.truncate()
        fh.write(str(os.getpid()).encode())
        fh.flush()
        self.fh = fh
        return True

    def release(self) -> None:
        if self.fh is None:
            return
        try:
            if sys.platform == "win32":
                import msvcrt
                self.fh.seek(0)
                msvcrt.locking(self.fh.fileno(), msvcrt.LK_UNLCK, 1)
        except OSError:
            pass
        finally:
            self.fh.close()
            self.fh = None

    def held_by_other(self) -> bool:
        if not self.path.exists():
            return False
        if self.acquire():
            self.release()
            return False
        return True
