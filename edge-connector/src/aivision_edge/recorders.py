"""'recorder add': put a recorder under this connector.

  1. target policy: the host must be a private or loopback IP literal (D-133)
  2. unauthenticated identity check: OPTIONS must be answered by an RTSP server (no credential sent)
  3. canary: exactly one credentialed DESCRIBE; a refusal (or a request that was sent but never answered) is recorded
     and nothing is retried during the hold (5 min, escalating on repeated failures); success clears a sticky refusal
     of the previously stored credential
  4. probe every channel (codec, size, fps, B-frames) on the now-proven credential
  5. store the credential with DPAPI and the inventory (without secrets) in state.json
  6. register the recorder and its channels with the cloud (or leave it for the agent if the cloud is unreachable)
"""
from __future__ import annotations

import logging
import sys
import uuid
from datetime import datetime, timezone

from aivision_edge.adapters import AdapterError, get_adapter
from aivision_edge.adapters.base import RecorderTarget
from aivision_edge.agent import DEVICE_SECRET, merge_cloud_ids, register_inventory
from aivision_edge.canary import CanaryBlocked, CanaryGuard
from aivision_edge.cloud import ApiRefusal, CloudClient, CloudError, DeviceRevoked, DeviceSession
from aivision_edge.config import ChannelRecord, DataDir, RecorderRecord
from aivision_edge.logs import log_event
from aivision_edge.probe import probe_channel
from aivision_edge.redact import register_secret
from aivision_edge.rtsp import (Credentials, RtspAuthFailed, RtspClient, RtspConnectError, RtspError, RtspNoAnswer,
                                RtspStatusError, RtspUnsupportedAuth)
from aivision_edge.target_policy import TargetPolicy, TargetRefused
from aivision_edge.vault import SecretVault

EXIT_OK, EXIT_CONFIG, EXIT_REVOKED, EXIT_AUTH, EXIT_CANARY, EXIT_TARGET, EXIT_CLOUD = 0, 2, 3, 5, 6, 7, 8


def _when(ts: float) -> str:
    return datetime.fromtimestamp(ts).strftime("%H:%M:%S")


def add_recorder(dd: DataDir, log: logging.Logger, *, host: str, port: int, user: str, password: str, adapter_key: str,
                 paths: list[str] | None = None, name: str | None = None, allow_basic: bool = False, out=sys.stdout) -> int:
    def say(msg: str) -> None:
        print(msg, file=out, flush=True)

    state = dd.load_state()
    if not state.paired:
        say("This install is not paired (or was revoked). Run 'pair' first.")
        return EXIT_CONFIG
    if not user or not password:
        say("A user name and a password are required.")
        return EXIT_CONFIG
    register_secret(password)
    policy = TargetPolicy()
    try:
        host = policy.check(host)
    except TargetRefused as e:
        log_event(log, "recorder.add.refused", str(e), logging.WARNING, code=e.code)
        say(f"Refused: {e.reason}.")
        return EXIT_TARGET
    if not 1 <= int(port) <= 65535:
        say("The port must be 1-65535.")
        return EXIT_CONFIG
    creds = Credentials(user, password)
    try:
        adapter = get_adapter(adapter_key, RecorderTarget(host, int(port), creds), name=name, paths=paths)
    except AdapterError as e:
        say(str(e))
        return EXIT_CONFIG
    identity, channels = adapter.identity(), adapter.channels()
    key = f"{host}:{int(port)}"
    canary = CanaryGuard(dd.canary_file)
    try:
        canary.check(key)
    except CanaryBlocked as e:
        what = "did not answer a credentialed request" if canary.state(key).last_verdict == "no_answer" else "refused a credential"
        at = f" at {_when(e.last_failure)}" if e.last_failure else ""
        say(f"Not trying: {key} {what}{at}. To protect the recorder from locking the account, the next attempt is "
            f"allowed after {_when(e.retry_at)} (in {e.wait_s} s).")
        return EXIT_CANARY

    # 2. unauthenticated identity check
    try:
        with RtspClient(host, port, policy=policy, credentials=None, timeout=5.0) as c:
            r = c.options()
        server = r.header("server") or "unknown"
        log_event(log, "recorder.add.identity", f"{key} answered RTSP OPTIONS ({r.status}, server {server})", target=key,
                  rtsp_status=r.status, server=server)
    except RtspConnectError as e:
        say(f"The recorder at {key} could not be reached: {e}")
        return EXIT_TARGET
    except RtspError as e:
        say(f"{key} did not answer like an RTSP recorder: {e}")
        return EXIT_TARGET

    # 3. one canary attempt
    try:
        with RtspClient(host, port, policy=policy, credentials=creds, timeout=8.0, allow_basic=allow_basic, canary=canary,
                        canary_key=key) as c:
            d = c.describe(channels[0].source_path)
            used = c.credentialed_requests
    except RtspAuthFailed:
        until = canary.blocked_until(key)
        log_event(log, "recorder.add.auth_failed", f"{key} refused the credential (one attempt made; none will be retried)",
                  logging.WARNING, target=key)
        say(f"Authentication failed: the recorder at {key} refused user '{user}' with that password. One attempt was made "
            f"and none will be retried; to protect the recorder from locking the account, the next attempt is allowed "
            f"after {_when(until) if until else 'five minutes'}.")
        return EXIT_AUTH
    except CanaryBlocked as e:
        say(f"Not trying: another credentialed check of {key} is in progress or failed recently (retry in {e.wait_s} s).")
        return EXIT_CANARY
    except RtspNoAnswer as e:
        until = canary.blocked_until(key)
        log_event(log, "recorder.add.no_answer", f"{key} did not answer the credentialed request (counted as a failed attempt)",
                  logging.WARNING, target=key)
        say(f"The recorder at {key} did not answer the credentialed request ({e}). It is counted as a failed attempt and "
            f"not retried; the next attempt is allowed after {_when(until) if until else 'five minutes'}.")
        return EXIT_TARGET
    except RtspUnsupportedAuth as e:
        say(f"Not sending the password: {e}.")
        return EXIT_AUTH
    except RtspError as e:
        say(f"The recorder at {key} failed during the credential check: {e}")
        return EXIT_TARGET
    log_event(log, "recorder.add.canary_ok", f"{key} accepted the credential", target=key, describe_status=d.status,
              credentialed_requests=used)

    # 4. probe channels
    records: list[ChannelRecord] = []
    for ch in channels:
        try:
            with RtspClient(host, port, policy=policy, credentials=creds, timeout=8.0, allow_basic=allow_basic, canary=canary,
                            canary_key=key) as c:
                info = probe_channel(c, ch.source_path, dd.tmp_dir)
        except RtspStatusError as e:
            say(f"  channel {ch.channel_key} ({ch.source_path}): not available ({e.status}); skipped")
            log_event(log, "recorder.add.channel_unavailable", str(e), logging.WARNING, channel_key=ch.channel_key, status=e.status)
            continue
        except RtspAuthFailed:
            say(f"The recorder refused the credential while probing channel {ch.channel_key}; stopped (no retry).")
            return EXIT_AUTH
        except CanaryBlocked as e:
            say(f"Probing stopped: {e}")
            return EXIT_CANARY
        except (RtspError, RuntimeError, OSError) as e:
            say(f"  channel {ch.channel_key} ({ch.source_path}): probe failed ({e}); registered without stream details")
            log_event(log, "recorder.add.probe_failed", str(e), logging.WARNING, channel_key=ch.channel_key)
            records.append(ChannelRecord(ch.channel_key, ch.name, ch.source_path, ch.profile, ch.input_kind))
            continue
        records.append(ChannelRecord(ch.channel_key, ch.name, ch.source_path, ch.profile, ch.input_kind, codec=info.codec,
                                     width=info.width, height=info.height, fps=info.fps, b_frames=info.b_frames))
        log_event(log, "recorder.add.probed", f"channel {ch.channel_key}: {info.codec} {info.width}x{info.height} "
                  f"{info.fps} fps b_frames={info.b_frames}", channel_key=ch.channel_key, stream=info.as_dict())
        say(f"  channel {ch.channel_key} ({ch.profile}): {info.codec} {info.width}x{info.height} @ {info.fps} fps, "
            f"B-frames: {'yes' if info.b_frames else ('no' if info.b_frames is False else 'unknown')}")
        if info.b_frames:
            say("    warning: this stream uses B-frames; set the recorder to a profile without B-frames for live view")
    if not records:
        say("No channel of this recorder could be read; nothing was added.")
        return EXIT_TARGET

    # 5. store
    existing = state.recorder_by_key(host, int(port))
    rec = RecorderRecord(local_id=existing.local_id if existing else uuid.uuid4().hex[:12], name=identity.name,
                         adapter=adapter_key, host=host, port=int(port), device_uid=identity.device_uid, vendor=identity.vendor,
                         model=identity.model, firmware=identity.firmware, allow_basic=allow_basic, channels=records,
                         cloud_id=existing.cloud_id if existing else None,
                         added_at=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    vault = SecretVault(dd.vault_file, dd.entropy_file)
    vault.put(rec.secret_name, {"user": user, "password": password})
    dd.update_state(lambda st: setattr(st, "recorders", [r for r in st.recorders if r.local_id != rec.local_id] + [rec]))
    log_event(log, "recorder.add.stored", f"recorder {rec.name} stored (credential encrypted with DPAPI)", local_id=rec.local_id,
              channels=len(records))

    # 6. register with the cloud
    secret = vault.get(DEVICE_SECRET)
    if not secret:
        say("The device secret is missing; pair again. The recorder is stored locally.")
        return EXIT_CONFIG
    register_secret(secret)
    session = DeviceSession(CloudClient(state.api_base), state.device_id, lambda: secret)
    try:
        register_inventory(session, rec)
    except DeviceRevoked:
        say("This edge device has been revoked in the dashboard; the recorder was stored locally but not registered.")
        return EXIT_REVOKED
    except ApiRefusal as e:
        if e.code == "recorder_owned_by_other_edge":
            say("Stored locally, but another active edge device of this site serves this recorder. Revoke that edge in the "
                "dashboard (or remove the recorder from it); the agent then registers it here.")
            return EXIT_CONFIG
        say(f"Stored locally, but the cloud refused the registration ({e}). The agent retries it.")
        return EXIT_CLOUD
    except CloudError as e:
        say(f"Stored locally, but the cloud could not be reached ({e}). The agent registers it when the cloud is reachable.")
        return EXIT_CLOUD
    dd.update_state(lambda st: merge_cloud_ids(st, rec))
    log_event(log, "recorder.registered", f"recorder {rec.name} registered with the cloud", recorder_id=rec.cloud_id,
              channels=len(rec.channels))
    say(f"Recorder '{rec.name}' added: cloud id {rec.cloud_id}, {len(rec.channels)} channel(s).")
    return EXIT_OK
