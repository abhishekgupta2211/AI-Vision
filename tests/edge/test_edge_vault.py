"""DPAPI secret store: round trip, nothing in clear text on disk, bound to this install."""
from __future__ import annotations

import base64
import json
import secrets
import shutil
import threading

import pytest

from aivision_edge.vault import SecretVault, VaultError, dpapi_protect, dpapi_unprotect


def _all_bytes(directory) -> bytes:
    return b"".join(p.read_bytes() for p in directory.rglob("*") if p.is_file())


def _forms(value: str) -> list[bytes]:
    raw = value.encode("utf-8")
    return [raw, value.encode("utf-16-le"), base64.b64encode(raw), base64.urlsafe_b64encode(raw).rstrip(b"="), raw.hex().encode()]


def test_dpapi_round_trip_and_entropy_binding():
    data = secrets.token_bytes(48)
    ent = secrets.token_bytes(32)
    blob = dpapi_protect(data, ent)
    assert blob != data and data not in blob
    assert dpapi_unprotect(blob, ent) == data
    with pytest.raises(VaultError):
        dpapi_unprotect(blob, secrets.token_bytes(32))
    tampered = bytearray(blob)
    tampered[-5] ^= 0xFF
    with pytest.raises(VaultError):
        dpapi_unprotect(bytes(tampered), ent)


def test_vault_round_trip_and_no_clear_text_on_disk(data_dir):
    v = SecretVault(data_dir.vault_file, data_dir.entropy_file)
    device_secret = secrets.token_urlsafe(32)
    rec_pw = "p@ss-" + secrets.token_urlsafe(12)
    v.put("device_secret", device_secret)
    v.put("recorder:abc", {"user": "admin", "password": rec_pw})
    v2 = SecretVault(data_dir.vault_file, data_dir.entropy_file)  # fresh instance reads from disk
    assert v2.get("device_secret") == device_secret
    assert v2.get("recorder:abc") == {"user": "admin", "password": rec_pw}
    assert v2.get("missing", "x") == "x"
    assert sorted(v2.names()) == ["device_secret", "recorder:abc"]
    disk = _all_bytes(data_dir.path)
    for s in (device_secret, rec_pw):
        for form in _forms(s):
            assert form not in disk, "a secret is stored in clear text"
    doc = json.loads(data_dir.vault_file.read_text(encoding="utf-8"))
    assert set(doc["secrets"]) == {"device_secret", "recorder:abc"}
    assert v2.delete("recorder:abc") and v2.get("recorder:abc") is None and not v2.delete("recorder:abc")


def test_copied_vault_without_its_entropy_is_useless(data_dir, tmp_path):
    v = SecretVault(data_dir.vault_file, data_dir.entropy_file)
    v.put("device_secret", secrets.token_urlsafe(32))
    other = tmp_path / "other"
    other.mkdir()
    shutil.copy(data_dir.vault_file, other / "vault.json")  # vault copied, but another install's entropy
    stranger = SecretVault(other / "vault.json", other / "install.key")
    with pytest.raises(VaultError):
        stranger.get("device_secret")


def test_wipe_removes_everything(data_dir):
    v = SecretVault(data_dir.vault_file, data_dir.entropy_file)
    v.put("device_secret", secrets.token_urlsafe(32))
    v.wipe()
    assert not data_dir.vault_file.exists() and not data_dir.entropy_file.exists()
    assert SecretVault(data_dir.vault_file, data_dir.entropy_file).get("device_secret") is None


def test_parallel_writers_in_two_processes_lose_nothing(data_dir):
    """Two vault instances (as the agent and 'recorder add' would hold) start on a fresh directory at the same moment:
    one install.key is created, and no put is lost to a concurrent read-modify-write."""
    a = SecretVault(data_dir.vault_file, data_dir.entropy_file)
    b = SecretVault(data_dir.vault_file, data_dir.entropy_file)
    errors: list[Exception] = []
    go = threading.Barrier(4)

    def work(v, prefix):
        try:
            go.wait()
            for i in range(15):
                v.put(f"{prefix}:{i}", {"user": prefix, "password": f"pw-{prefix}-{i}"})
            v.delete(f"{prefix}:0")
        except Exception as e:  # noqa: BLE001
            errors.append(e)
    ts = [threading.Thread(target=work, args=(v, p)) for v, p in ((a, "a1"), (a, "a2"), (b, "b1"), (b, "b2"))]
    for t in ts:
        t.start()
    for t in ts:
        t.join(60)
    assert not errors, errors
    fresh = SecretVault(data_dir.vault_file, data_dir.entropy_file)
    names = fresh.names()
    assert len(names) == 4 * 14 and not any(n.endswith(":0") for n in names)
    for n in names:
        prefix, i = n.split(":")
        assert fresh.get(n) == {"user": prefix, "password": f"pw-{prefix}-{i}"}
    assert not list(data_dir.path.glob(".*.tmp")) and not list(data_dir.path.glob("*.tmp"))
