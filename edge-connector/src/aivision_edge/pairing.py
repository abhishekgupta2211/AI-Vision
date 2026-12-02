"""Pairing ('python -m aivision_edge pair --api URL --code CODE --name NAME').

1. A random 256-bit device secret is created and stored in the DPAPI vault before anything is sent; the cloud only
   ever receives its SHA-256 at pairing start, and the secret itself only over the poll and token calls.
2. /pairing/start claims the pairing code and returns a 6-digit match code, which is printed prominently. The person
   pairing types it in the dashboard; nothing is paired until they do (D-134).
3. /pairing/poll is polled until the pairing is confirmed, rejected or cancelled, or the code expires (15 min).
4. On confirmation the device id and site id are saved and a device token is fetched once to prove the pairing.
   Recorders already held by this install (e.g. after a revocation) keep their credentials, but their cloud ids are
   cleared so the agent registers them again under the new device. On any other outcome the secret is erased.
"""
from __future__ import annotations

import hashlib
import logging
import secrets
import socket
import sys
import time
from datetime import datetime, timezone

from aivision_edge import __version__
from aivision_edge.backoff import REFUSAL, TRANSPORT, Backoff
from aivision_edge.cloud import ApiRefusal, CloudClient, CloudError, TransportError
from aivision_edge.config import DataDir, EdgeState
from aivision_edge.logs import log_event
from aivision_edge.redact import register_secret
from aivision_edge.vault import SecretVault

DEVICE_SECRET = "device_secret"
POLL_S = 2.0
PAIRING_TIMEOUT_S = 15 * 60

EXIT_OK, EXIT_CONFIG, EXIT_NOT_PAIRED, EXIT_CLOUD = 0, 2, 4, 8


def new_device_secret() -> str:
    return secrets.token_urlsafe(32)  # 256 bits of entropy, 43 characters


def secret_sha256(secret: str) -> str:
    return hashlib.sha256(secret.encode("utf-8")).hexdigest()


def banner(match_code: str, out=sys.stdout) -> None:
    line = "=" * 60
    print(f"\n{line}\n  MATCH CODE:   {match_code}\n\n  Type this 6-digit code in the dashboard (Edge devices >\n"
          f"  pending pairing) to confirm this device. Do not share it.\n{line}\n", file=out, flush=True)


def confirm_pairing(st: EdgeState, *, api_base: str, device_id: str, site_id: str, device_name: str | None,
                    hostname: str | None, paired_at: str) -> None:
    """Record a confirmed pairing. Every recorder and channel cloud id in the state belonged to a previous device (a
    revoked or unpaired one) or to nobody: they are cleared so the agent registers the recorders again under the new
    device (the cloud's upsert on site + device_uid moves an existing recorder, with its cameras, to the new device).
    The recorders themselves and their DPAPI credentials are kept."""
    st.api_base, st.device_id, st.site_id = api_base, device_id, site_id
    st.device_name, st.hostname, st.paired_at = device_name, hostname, paired_at
    st.pending_pairing_id = None
    st.revoked_at = None
    for r in st.recorders:
        r.cloud_id = None
        for c in r.channels:
            c.cloud_id = None


def pair(dd: DataDir, log: logging.Logger, *, api: str, code: str, name: str, timeout_s: float = PAIRING_TIMEOUT_S,
         poll_s: float = POLL_S, out=sys.stdout) -> int:
    dd.ensure()
    state = dd.load_state()
    if state.paired:
        print(f"This install is already paired as device {state.device_id}. Run 'unpair' first to pair it again.", file=out)
        return EXIT_CONFIG
    try:
        client = CloudClient(api)
    except ValueError as e:
        print(f"Invalid --api: {e}", file=out)
        return EXIT_CONFIG
    register_secret(code)
    vault = SecretVault(dd.vault_file, dd.entropy_file)
    secret = new_device_secret()
    register_secret(secret)
    vault.put(DEVICE_SECRET, secret)  # stored before it is used, so a crash cannot strand a claimed pairing
    hostname = socket.gethostname()[:255]
    backoff = Backoff()

    def give_up(msg: str, rc: int) -> int:
        vault.delete(DEVICE_SECRET)
        state.pending_pairing_id = None
        dd.save_state(state)
        log_event(log, "pairing.failed", msg, logging.WARNING)
        print(msg, file=out, flush=True)
        return rc

    deadline = time.monotonic() + timeout_s
    started = None
    while started is None:
        try:
            started = client.pairing_start(code, name, hostname, __version__, secret_sha256(secret))
        except TransportError as e:
            if time.monotonic() > deadline:
                return give_up(f"The cloud could not be reached: {e}", EXIT_CLOUD)
            d = backoff.next_delay(TRANSPORT)
            print(f"The cloud could not be reached ({e}); retrying in {d:.0f} s", file=out, flush=True)
            time.sleep(d)
        except ApiRefusal as e:
            if e.code in ("pairing_code_invalid", "validation_failed", "already_used", "not_found"):
                return give_up("The pairing code was not accepted (wrong, already used or expired). Create a new code in the "
                               "dashboard and try again.", EXIT_NOT_PAIRED)
            if e.status == 429 or e.status >= 500:
                if time.monotonic() > deadline:
                    return give_up(f"The cloud refused the pairing: {e}", EXIT_CLOUD)
                d = backoff.next_delay(REFUSAL, e.retry_after)
                print(f"The cloud is busy ({e.code or e.status}); retrying in {d:.0f} s", file=out, flush=True)
                time.sleep(d)
                continue
            return give_up(f"The cloud refused the pairing: {e}", EXIT_NOT_PAIRED)
    backoff.reset()
    pairing_id = str(started["pairing_id"])
    state.api_base, state.device_name, state.hostname = client.api_base, name, hostname
    state.pending_pairing_id = pairing_id
    dd.save_state(state)
    log_event(log, "pairing.claimed", "pairing code claimed; waiting for the match code to be confirmed in the dashboard",
              pairing_id=pairing_id)
    banner(str(started["match_code"]), out)
    print("Waiting for confirmation in the dashboard (Ctrl+C to abort) ...", file=out, flush=True)

    try:
        return _wait_for_confirmation(dd, log, client, state, pairing_id, secret, deadline, poll_s, backoff, give_up, out)
    except KeyboardInterrupt:
        return give_up("Pairing aborted; the device secret was erased. Cancel the pending pairing in the dashboard.",
                       EXIT_NOT_PAIRED)


def _wait_for_confirmation(dd, log, client, state, pairing_id, secret, deadline, poll_s, backoff, give_up, out) -> int:
    last = None
    while True:
        if time.monotonic() > deadline:
            return give_up("The pairing was not confirmed in time; the code has expired. Create a new code and try again.",
                           EXIT_NOT_PAIRED)
        try:
            p = client.pairing_poll(pairing_id, secret)
            backoff.reset()
        except TransportError as e:
            d = backoff.next_delay(TRANSPORT)
            print(f"The cloud could not be reached ({e}); retrying in {d:.0f} s", file=out, flush=True)
            time.sleep(d)
            continue
        except ApiRefusal as e:
            if e.status == 404:
                return give_up("The pairing no longer exists (expired or cancelled). Create a new code and try again.",
                               EXIT_NOT_PAIRED)
            d = backoff.next_delay(REFUSAL, e.retry_after)
            time.sleep(d)
            continue
        except CloudError as e:
            d = backoff.next_delay(REFUSAL)
            print(f"Unexpected answer from the cloud ({e}); retrying in {d:.0f} s", file=out, flush=True)
            time.sleep(d)
            continue
        status = p.get("status")
        if status != last:
            log_event(log, "pairing.status", f"pairing status: {status}", pairing_id=pairing_id, status=status)
            last = status
        if status == "confirmed":
            break
        if status in ("rejected", "cancelled", "expired"):
            return give_up(f"The pairing was {status} in the dashboard. Nothing was paired.", EXIT_NOT_PAIRED)
        time.sleep(poll_s)

    device_id, site_id = str(p["device_id"]), str(p["site_id"])
    paired_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    st = dd.update_state(lambda s: confirm_pairing(s, api_base=client.api_base, device_id=device_id, site_id=site_id,
                                                   device_name=state.device_name, hostname=state.hostname,
                                                   paired_at=paired_at))
    state = st
    if state.recorders:
        log_event(log, "pairing.recorders_reset", f"{len(state.recorders)} recorder(s) kept locally; the agent registers "
                  "them again under the new device", recorders=len(state.recorders))
    try:
        client.token(state.device_id, secret)
        verified = True
    except CloudError as e:
        verified = False
        log_event(log, "pairing.token_check_failed", f"paired, but the first token request failed: {e}", logging.WARNING)
    log_event(log, "pairing.confirmed", "edge device paired", device_id=state.device_id, site_id=state.site_id,
              token_verified=verified)
    print(f"Paired. Device {state.device_id} (site {state.site_id}). The device secret is stored with Windows DPAPI.",
          file=out, flush=True)
    return EXIT_OK
