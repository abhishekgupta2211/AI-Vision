"""Secret store on Windows DPAPI (CryptProtectData / CryptUnprotectData through ctypes; no dependencies).

- Every secret (device secret, recorder credentials) is encrypted with DPAPI in the current-user scope, with
  per-install entropy, CRYPTPROTECT_UI_FORBIDDEN and a fixed description. Only the same Windows account on the same
  machine, holding this install's entropy, can decrypt it.
- The entropy (32 random bytes) is itself DPAPI-protected in install.key, so copying the data directory to another
  account or machine yields nothing usable.
- vault.json holds only base64 DPAPI blobs; it never contains a secret in clear text. Writes are atomic, and every
  read-modify-write (put, delete, wipe) and the first-run creation of install.key run under a cross-process lock
  (vault.lock), because the agent and the CLI may change the vault at the same time.
- Non-Windows platforms are refused for now (no equivalent store has been approved).
"""
from __future__ import annotations

import base64
import json
import os
import secrets
import sys
import threading
import uuid
from pathlib import Path

from aivision_edge.config import FileMutex, atomic_write_json, read_json

DESCRIPTION = "Technobren AI Vision Edge Connector"
_ENTROPY_SEED = b"aivision-edge/install-entropy/v1"  # binds the entropy blob to its purpose; not a secret


class VaultError(RuntimeError):
    pass


class UnsupportedPlatform(VaultError):
    pass


if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes

    class _BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    _crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _crypt32.CryptProtectData.argtypes = [ctypes.POINTER(_BLOB), wintypes.LPCWSTR, ctypes.POINTER(_BLOB), ctypes.c_void_p,
                                          ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(_BLOB)]
    _crypt32.CryptProtectData.restype = wintypes.BOOL
    _crypt32.CryptUnprotectData.argtypes = [ctypes.POINTER(_BLOB), ctypes.POINTER(wintypes.LPWSTR), ctypes.POINTER(_BLOB),
                                            ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(_BLOB)]
    _crypt32.CryptUnprotectData.restype = wintypes.BOOL
    _kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    _kernel32.LocalFree.restype = ctypes.c_void_p
    _CRYPTPROTECT_UI_FORBIDDEN = 0x1

    def _blob(data: bytes) -> tuple[_BLOB, ctypes.Array]:
        buf = ctypes.create_string_buffer(data, len(data))
        return _BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), buf

    def _take(out: _BLOB) -> bytes:
        try:
            return ctypes.string_at(out.pbData, out.cbData)
        finally:
            if out.pbData:
                ctypes.memset(out.pbData, 0, out.cbData)  # do not leave the clear text in freed memory
                _kernel32.LocalFree(out.pbData)

    def dpapi_protect(data: bytes, entropy: bytes | None = None) -> bytes:
        din, _keep1 = _blob(data)
        ent, _keep2 = _blob(entropy) if entropy else (None, None)
        out = _BLOB()
        if not _crypt32.CryptProtectData(ctypes.byref(din), DESCRIPTION, ctypes.byref(ent) if ent else None, None, None,
                                         _CRYPTPROTECT_UI_FORBIDDEN, ctypes.byref(out)):
            raise VaultError(f"CryptProtectData failed: {ctypes.WinError(ctypes.get_last_error())}")
        return _take(out)

    def dpapi_unprotect(blob: bytes, entropy: bytes | None = None) -> bytes:
        din, _keep1 = _blob(blob)
        ent, _keep2 = _blob(entropy) if entropy else (None, None)
        out = _BLOB()
        desc = wintypes.LPWSTR()
        if not _crypt32.CryptUnprotectData(ctypes.byref(din), ctypes.byref(desc), ctypes.byref(ent) if ent else None, None, None,
                                           _CRYPTPROTECT_UI_FORBIDDEN, ctypes.byref(out)):
            raise VaultError("the secret could not be decrypted (wrong Windows account, other machine, other install, or a damaged file)")
        if desc:
            _kernel32.LocalFree(desc)
        return _take(out)
else:  # pragma: no cover - refused on other platforms for now
    def dpapi_protect(data: bytes, entropy: bytes | None = None) -> bytes:
        raise UnsupportedPlatform("the secret store needs Windows DPAPI; other platforms are not supported yet")

    def dpapi_unprotect(blob: bytes, entropy: bytes | None = None) -> bytes:
        raise UnsupportedPlatform("the secret store needs Windows DPAPI; other platforms are not supported yet")


def require_windows() -> None:
    if sys.platform != "win32":
        raise UnsupportedPlatform("the Edge Connector runs on Windows only for now (its secret store is Windows DPAPI)")


class SecretVault:
    """Named secrets (str or JSON-able values), DPAPI-encrypted at rest."""

    def __init__(self, vault_file: Path, entropy_file: Path) -> None:
        require_windows()
        self.vault_file = Path(vault_file)
        self.entropy_file = Path(entropy_file)
        self._lock = threading.Lock()
        self._entropy: bytes | None = None

    def _mutex(self) -> FileMutex:
        """Cross-process critical section for the vault and install.key (not re-entrant: never nest it)."""
        return FileMutex(self.vault_file.with_suffix(".lock"))

    # ------------------------------------------------------------------------------------------------ entropy
    def _read_entropy(self) -> bytes:
        blob = base64.b64decode(self.entropy_file.read_bytes())
        return dpapi_unprotect(blob, _ENTROPY_SEED)

    def _install_entropy(self) -> bytes:
        if self._entropy is not None:
            return self._entropy
        if self.entropy_file.exists():
            self._entropy = self._read_entropy()
            return self._entropy
        with self._mutex():
            if self.entropy_file.exists():  # another process created it while we waited for the lock
                self._entropy = self._read_entropy()
                return self._entropy
            ent = secrets.token_bytes(32)
            self.entropy_file.parent.mkdir(parents=True, exist_ok=True)
            data = base64.b64encode(dpapi_protect(ent, _ENTROPY_SEED))
            tmp = self.entropy_file.with_name(f".{self.entropy_file.name}.{uuid.uuid4().hex[:8]}.tmp")
            try:
                with open(tmp, "xb") as f:  # O_EXCL: a unique, freshly created file
                    f.write(data)
                    f.flush()
                    os.fsync(f.fileno())
                os.rename(tmp, self.entropy_file)  # Windows: FileExistsError if it exists - live entropy is never replaced
            except FileExistsError:
                self._entropy = self._read_entropy()
                return self._entropy
            finally:
                tmp.unlink(missing_ok=True)
            self._entropy = ent
        return self._entropy

    # ------------------------------------------------------------------------------------------------ store
    def _load(self) -> dict:
        d = read_json(self.vault_file, None) or {"version": 1, "secrets": {}}
        if d.get("version") != 1 or not isinstance(d.get("secrets"), dict):
            raise VaultError("vault.json has an unknown format")
        return d

    def put(self, name: str, value) -> None:
        raw = json.dumps({"v": value}, separators=(",", ":")).encode("utf-8")
        blob = dpapi_protect(raw, self._install_entropy())  # before the mutex: entropy creation takes it itself
        with self._lock, self._mutex():
            d = self._load()
            d["secrets"][name] = base64.b64encode(blob).decode("ascii")
            atomic_write_json(self.vault_file, d)

    def get(self, name: str, default=None):
        with self._lock:
            enc = self._load()["secrets"].get(name)
        if enc is None:
            return default
        raw = dpapi_unprotect(base64.b64decode(enc), self._install_entropy())
        return json.loads(raw.decode("utf-8"))["v"]

    def delete(self, name: str) -> bool:
        with self._lock, self._mutex():
            d = self._load()
            existed = d["secrets"].pop(name, None) is not None
            if existed:
                atomic_write_json(self.vault_file, d)
            return existed

    def names(self) -> list[str]:
        with self._lock:
            return sorted(self._load()["secrets"])

    def wipe(self) -> None:
        """Remove every secret and the install entropy (nothing left on disk can be decrypted)."""
        with self._lock, self._mutex():
            for p in (self.vault_file, self.entropy_file):
                p.unlink(missing_ok=True)
            self._entropy = None
