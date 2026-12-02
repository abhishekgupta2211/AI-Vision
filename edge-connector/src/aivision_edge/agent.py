"""The agent loop ('python -m aivision_edge run').

Main thread (all cloud calls):
  heartbeat every 15 s with the version and the reported recorder status
  desired state every 10 s -> Forwarder start/stop per channel (forwarding_enabled)
  recorder status changes -> POST /recorders/{id}/status (at start-up and on every change)
  inventory sync for recorders or channels that 'recorder add' could not register yet, or that the cloud no longer
  knows under this device (a 404 on status: the cloud id is cleared and the recorder registered again, at most once
  per recorder per 10 minutes; a repeated 404 within that window backs off like any other refusal). A recorder that
  another active edge of the site serves (409 recorder_owned_by_other_edge) is logged once and tried again every
  10 minutes, without retry noise, until that edge is revoked or releases it.
  status.json snapshot for 'status'
Health thread: OPTIONS per recorder every 15 s, credentialed DESCRIBE at most every 60 s (aivision_edge.health).

Failures back off with full jitter (transport cap 8 s, refusal cap 60 s). 'device_revoked' stops the agent at once:
forwarding stops, the device secret is erased locally and the process exits with code 3 - it never loops.
"""
from __future__ import annotations

import logging
import os
import platform
import signal
import threading
import time
from datetime import datetime, timezone

from aivision_edge import __version__
from aivision_edge.backoff import REFUSAL, TRANSPORT, Backoff
from aivision_edge.canary import CanaryGuard
from aivision_edge.cloud import ApiRefusal, CloudClient, CloudError, DeviceRevoked, DeviceSession, TransportError
from aivision_edge.config import AgentLock, DataDir, EdgeState, RecorderRecord, atomic_write_json
from aivision_edge.forwarder import ForwardSpec, LoggingForwarder
from aivision_edge.health import HealthChecker, adapter_for
from aivision_edge.logs import log_event
from aivision_edge.redact import register_secret
from aivision_edge.rtsp import Credentials
from aivision_edge.target_policy import TargetPolicy
from aivision_edge.vault import SecretVault

EXIT_OK, EXIT_ERROR, EXIT_CONFIG, EXIT_REVOKED = 0, 1, 2, 3
HEARTBEAT_S = 15.0
DESIRED_S = 10.0
STATUS_FILE_S = 5.0
REREGISTER_WINDOW_S = 600.0
OWNED_ELSEWHERE_RETRY_S = 600.0
DEVICE_SECRET = "device_secret"


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def load_credentials(vault: SecretVault, rec: RecorderRecord) -> Credentials | None:
    d = vault.get(rec.secret_name)
    if not d:
        return None
    register_secret(d.get("password"))
    return Credentials(d["user"], d["password"])


def recorder_body(rec: RecorderRecord) -> dict:
    return {"device_uid": rec.device_uid, "name": rec.name, "adapter_key": rec.adapter, "vendor": rec.vendor,
            "model": rec.model, "firmware": rec.firmware, "host": rec.host, "port": rec.port}


def channel_bodies(rec: RecorderRecord) -> list[dict]:
    out = []
    for c in rec.channels:
        b = {"channel_key": c.channel_key, "name": c.name, "input_kind": c.input_kind, "profile": c.profile,
             "source_path": c.source_path}
        if c.codec:
            b["codec"] = c.codec
        if c.width and c.height:
            b["width"], b["height"] = c.width, c.height
        if c.fps is not None:
            b["fps"] = round(float(c.fps), 3)
        out.append(b)
    return out


def register_inventory(session: DeviceSession, rec: RecorderRecord) -> None:
    """Register (upsert) one recorder and its channels; fills cloud ids in place."""
    r = session.call(session.client.register_recorder, recorder_body(rec))
    rec.cloud_id = str(r["id"])
    ids = session.call(session.client.register_channels, rec.cloud_id, channel_bodies(rec)).get("ids", [])
    for c, cid in zip(rec.channels, ids):
        c.cloud_id = str(cid)


def clear_cloud_ids(st: EdgeState, local_id: str) -> None:
    """Forget the cloud registration of one recorder (and its channels) so that it is registered again."""
    for r in st.recorders:
        if r.local_id == local_id:
            r.cloud_id = None
            for c in r.channels:
                c.cloud_id = None


def merge_cloud_ids(st: EdgeState, rec: RecorderRecord) -> None:
    """Copy the cloud ids of `rec` into the matching record of a freshly loaded state (by local id and channel key)."""
    for r in st.recorders:
        if r.local_id == rec.local_id:
            r.cloud_id = rec.cloud_id
            ids = {c.channel_key: c.cloud_id for c in rec.channels}
            for c in r.channels:
                c.cloud_id = ids.get(c.channel_key, c.cloud_id)


class Agent:
    def __init__(self, dd: DataDir, logger: logging.Logger, *, heartbeat_s: float = HEARTBEAT_S, desired_s: float = DESIRED_S,
                 forwarder=None) -> None:
        self.dd = dd
        self.log = logger
        self.heartbeat_s = heartbeat_s
        self.desired_s = desired_s
        self.forwarder = forwarder or LoggingForwarder(logger)
        self.stop_event = threading.Event()
        self.backoff = Backoff()
        self.policy = TargetPolicy()
        self.canary = CanaryGuard(dd.canary_file)
        self.started = time.monotonic()
        self.started_iso = now_iso()
        self.state: EdgeState | None = None
        self.vault: SecretVault | None = None
        self.session: DeviceSession | None = None
        self.checkers: dict[str, HealthChecker] = {}
        self._checkers_lock = threading.Lock()
        self.reported: dict[str, tuple] = {}
        self.cloud = {"last_ok_at": None, "last_error": None, "heartbeats": 0, "desired_polls": 0}
        self._state_mtime = 0.0
        self._warned: set[str] = set()
        self._creds: dict[str, Credentials | None] = {}
        self._reregistered: dict[str, float] = {}  # local id -> monotonic time of the last re-registration after a 404
        self._owned_elsewhere: dict[str, float] = {}  # local id -> monotonic time to try registering it again
        self.inventory_due = False

    # -------------------------------------------------------------------------------------------- setup
    def _load_state(self) -> None:
        self.state = self.dd.load_state()
        self._creds.clear()  # 'recorder add' may have replaced a credential (rotation): read the vault again
        try:
            self._state_mtime = self.dd.state_file.stat().st_mtime
        except OSError:
            self._state_mtime = 0.0
        with self._checkers_lock:
            keep = {}
            for rec in self.state.recorders:
                old = self.checkers.get(rec.local_id)
                if old is not None and [c.channel_key for c in old.recorder.channels] == [c.channel_key for c in rec.channels]:
                    old.recorder = rec
                    keep[rec.local_id] = old
                else:
                    keep[rec.local_id] = HealthChecker(rec, self._cred_fn(rec), policy=self.policy, canary=self.canary)
            self.checkers = keep

    def _cred_fn(self, rec: RecorderRecord):
        def fn() -> Credentials | None:
            if rec.local_id not in self._creds:
                self._creds[rec.local_id] = load_credentials(self.vault, rec)
            return self._creds[rec.local_id]
        return fn

    def _maybe_reload_state(self) -> None:
        try:
            m = self.dd.state_file.stat().st_mtime
        except OSError:
            return
        if m != self._state_mtime:
            self._load_state()
            log_event(self.log, "agent.state_reloaded", "state.json changed; inventory reloaded",
                      recorders=len(self.state.recorders))

    # -------------------------------------------------------------------------------------------- cloud helper
    def _cloud(self, what: str, fn, *args, on_not_found=None):
        """Run one authenticated cloud call. Returns (True, result) or (False, retry_delay_s). DeviceRevoked propagates.
        on_not_found(e) -> bool: called for a 404; True means it was handled (retry at once, no backoff)."""
        try:
            r = self.session.call(fn, *args)
        except DeviceRevoked:
            raise
        except TransportError as e:
            return False, self._failed(what, TRANSPORT, e)
        except ApiRefusal as e:
            if e.status == 404 and on_not_found is not None and on_not_found(e):
                return False, 0.0
            return False, self._failed(what, REFUSAL, e, e.retry_after)
        except CloudError as e:
            return False, self._failed(what, REFUSAL, e)
        self.backoff.reset()
        self.cloud["last_ok_at"] = now_iso()
        self.cloud["last_error"] = None
        return True, r

    def _failed(self, what: str, kind: str, e: Exception, retry_after: float | None = None) -> float:
        delay = self.backoff.next_delay(kind, retry_after)
        self.cloud["last_error"] = f"{what}: {e}"
        log_event(self.log, "cloud.retry", f"{what} failed ({e}); retrying in {delay:.1f} s", logging.WARNING,
                  call=what, kind=kind, delay_s=round(delay, 2))
        return delay

    # -------------------------------------------------------------------------------------------- work items
    def reported_state(self) -> dict:
        recs = {}
        with self._checkers_lock:
            for rec in self.state.recorders:
                ch = self.checkers.get(rec.local_id)
                if rec.cloud_id and ch is not None:
                    recs[rec.cloud_id] = ch.state.snapshot()
        return {"agent": {"version": __version__, "pid": os.getpid(), "started_at": self.started_iso,
                          "uptime_s": int(time.monotonic() - self.started), "os": platform.platform(terse=True)},
                "recorders": recs,
                "forwarding": {cid: {"state": "requested", "channel_key": s.channel_key, "recorder_id": s.recorder_id}
                               for cid, s in self.forwarder.active().items()}}

    def heartbeat(self) -> tuple[bool, object]:
        ok, r = self._cloud("heartbeat", self.session.client.heartbeat, __version__, self.reported_state())
        if ok:
            self.cloud["heartbeats"] += 1
            log_event(self.log, "cloud.heartbeat", "heartbeat sent", logging.DEBUG, n=self.cloud["heartbeats"])
        return ok, r

    def sync_inventory(self) -> float | None:
        """Register recorders/channels without cloud ids. Returns a retry delay on failure, else None."""
        self.inventory_due = False
        pending = [r for r in self.state.recorders if not r.cloud_id or any(not c.cloud_id for c in r.channels)]
        for rec in pending:
            parked = self._owned_elsewhere.get(rec.local_id)
            if parked is not None and time.monotonic() < parked:
                continue
            try:
                register_inventory(self.session, rec)
            except DeviceRevoked:
                raise
            except TransportError as e:
                return self._failed("register recorder", TRANSPORT, e)
            except (ApiRefusal, CloudError) as e:
                if isinstance(e, ApiRefusal) and e.code == "recorder_owned_by_other_edge":
                    if parked is None:
                        if e.reason == "paired_before_unowned":
                            text = (f"recorder {rec.name} lost its previous edge after this edge was paired, so this edge may not "
                                    "adopt it; pair this PC again (revoke the old edge first, then pair the replacement)")
                        else:
                            text = (f"recorder {rec.name} is served by another active edge device of this site; it is not "
                                    "registered here until that edge is revoked or releases it")
                        log_event(self.log, "recorder.owned_elsewhere",
                                  f"{text} (checked again every {int(OWNED_ELSEWHERE_RETRY_S // 60)} min)", logging.WARNING,
                                  local_id=rec.local_id, reason=e.reason or "owned_by_other_edge")
                    self._owned_elsewhere[rec.local_id] = time.monotonic() + OWNED_ELSEWHERE_RETRY_S
                    continue
                return self._failed("register recorder", REFUSAL, e, getattr(e, "retry_after", None))
            self._owned_elsewhere.pop(rec.local_id, None)
            self.dd.update_state(lambda st, r=rec: merge_cloud_ids(st, r))
            self._load_state()
            log_event(self.log, "recorder.registered", f"recorder {rec.name} registered with the cloud",
                      recorder_id=rec.cloud_id, channels=len(rec.channels))
        return None

    def poll_desired(self) -> tuple[bool, object]:
        ok, d = self._cloud("desired", self.session.client.desired)
        if ok:
            self.cloud["desired_polls"] += 1
            self.reconcile(d or {})
        return ok, d

    def reconcile(self, desired: dict) -> None:
        wanted: dict[str, ForwardSpec] = {}
        for rd in desired.get("recorders") or []:
            rid = str(rd.get("id"))
            rec = self.state.recorder_by_cloud_id(rid)
            if rec is None:
                if rid not in self._warned:
                    self._warned.add(rid)
                    log_event(self.log, "desired.unknown_recorder", f"desired state names recorder {rid}, which this install "
                              "does not hold credentials for; it is ignored", logging.WARNING, recorder_id=rid)
                continue
            creds = self._cred_fn(rec)()
            adapter = adapter_for(rec, creds)
            by_key = {c.channel_key: c for c in adapter.channels()}
            for ch in rd.get("channels") or []:
                if not ch.get("forwarding_enabled"):
                    continue
                spec_ch = by_key.get(ch.get("channel_key"))
                if spec_ch is None:
                    continue
                wanted[str(ch["id"])] = ForwardSpec(camera_id=str(ch["id"]), recorder_id=rid, channel_key=spec_ch.channel_key,
                                                    profile=ch.get("profile") or spec_ch.profile,
                                                    stream_url=adapter.stream_url(spec_ch), source_url=adapter.source_url(spec_ch),
                                                    publish=ch.get("publish"))
        active = self.forwarder.active()
        for cid in set(active) - set(wanted):
            self.forwarder.stop(cid, "forwarding disabled in desired state")
        for cid, spec in wanted.items():
            cur = active.get(cid)
            if cur is not None and cur.fingerprint() == spec.fingerprint():
                refresh = getattr(self.forwarder, "refresh", None)
                if refresh is not None:  # hand over the newest publish ticket; used at the pump's next (re)start
                    refresh(spec)
                continue
            if cur is not None:
                self.forwarder.stop(cid, "forwarding target changed")
            self.forwarder.start(spec)

    def _forget_registration(self, rec: RecorderRecord, e: Exception) -> bool:
        """The cloud answered 404 for this recorder id: it does not (or no longer) belong to this device, e.g. after a
        re-pairing with a state written by an older version. Clear the cloud ids so sync_inventory registers it again.
        Returns False (not handled) when the same recorder was already re-registered within REREGISTER_WINDOW_S, so a
        cloud that keeps answering 404 gets the normal refusal backoff instead of a registration loop."""
        now = time.monotonic()
        last = self._reregistered.get(rec.local_id)
        if last is not None and now - last < REREGISTER_WINDOW_S:
            return False
        self._reregistered[rec.local_id] = now
        old = rec.cloud_id
        log_event(self.log, "recorder.unregistered", f"the cloud does not know recorder {rec.name} as {old} for this device "
                  f"({e}); registering it again", logging.WARNING, recorder_id=old, local_id=rec.local_id)
        self.dd.update_state(lambda st: clear_cloud_ids(st, rec.local_id))
        self.reported.pop(old, None)
        self._load_state()
        self.inventory_due = True
        return True

    def report_status_changes(self) -> float | None:
        with self._checkers_lock:
            items = [(rec, self.checkers.get(rec.local_id)) for rec in self.state.recorders]
        for rec, ch in items:
            if not rec.cloud_id or ch is None or ch.checks == 0:
                continue
            st = ch.state
            if self.reported.get(rec.cloud_id) == st.key():
                continue
            ok, r = self._cloud("recorder status", self.session.client.recorder_status, rec.cloud_id, st.status, dict(st.channels),
                                on_not_found=lambda e, rec=rec: self._forget_registration(rec, e))
            if not ok:
                return r
            prev = self.reported.get(rec.cloud_id)
            self.reported[rec.cloud_id] = st.key()
            log_event(self.log, "recorder.status", f"recorder {rec.name}: {st.status} {dict(st.channels)}",
                      recorder_id=rec.cloud_id, status=st.status, channels=dict(st.channels),
                      previous=prev[0] if prev else None, error=st.error)
        return None

    def write_status(self) -> None:
        with self._checkers_lock:
            recs = {rec.local_id: {"name": rec.name, "cloud_id": rec.cloud_id, "host": rec.host, "port": rec.port,
                                   **(self.checkers[rec.local_id].state.snapshot() if rec.local_id in self.checkers else {})}
                    for rec in self.state.recorders}
        try:
            atomic_write_json(self.dd.status_file, {
                "pid": os.getpid(), "version": __version__, "started_at": self.started_iso, "updated_at": now_iso(),
                "device_id": self.state.device_id, "cloud": dict(self.cloud), "recorders": recs,
                "forwarding": sorted(self.forwarder.active())})
        except OSError as e:
            log_event(self.log, "agent.status_write_failed", str(e), logging.WARNING)

    # -------------------------------------------------------------------------------------------- health thread
    def _health_loop(self) -> None:
        while not self.stop_event.is_set():
            with self._checkers_lock:
                checkers = list(self.checkers.values())
            for ch in checkers:
                if self.stop_event.is_set():
                    break
                if ch.due():
                    prev = ch.state.key()
                    try:
                        st = ch.check()
                    except Exception as e:  # noqa: BLE001 - a check must never kill the thread
                        log_event(self.log, "health.error", f"health check failed: {type(e).__name__}: {e}", logging.ERROR,
                                  recorder=ch.recorder.local_id)
                        continue
                    if st.key() != prev:
                        level = logging.WARNING if st.status == "auth_failed" else logging.DEBUG
                        log_event(self.log, "health.changed", f"health of {ch.recorder.name}: {st.status}", level,
                                  recorder=ch.recorder.local_id, status=st.status, channels=dict(st.channels), error=st.error)
            self.stop_event.wait(0.5)

    # -------------------------------------------------------------------------------------------- revocation
    def _revoked(self, e: DeviceRevoked) -> int:
        log_event(self.log, "agent.revoked", "the cloud reports this edge device as revoked; stopping", logging.ERROR,
                  device_id=self.state.device_id)
        self.forwarder.stop_all("device revoked")
        try:
            self.vault.delete(DEVICE_SECRET)
        except Exception as ex:  # noqa: BLE001
            log_event(self.log, "agent.secret_wipe_failed", str(ex), logging.ERROR)
        revoked_at = now_iso()
        self.state.revoked_at = revoked_at
        self.dd.update_state(lambda st: setattr(st, "revoked_at", revoked_at))
        return EXIT_REVOKED

    # -------------------------------------------------------------------------------------------- main loop
    def run(self) -> int:
        lock = AgentLock(self.dd.lock_file)
        if not lock.acquire():
            self.log.error("another agent is already running for this data directory")
            return EXIT_CONFIG
        health = None
        try:
            self.vault = SecretVault(self.dd.vault_file, self.dd.entropy_file)
            self.state = self.dd.load_state()
            if not self.state.paired:
                self.log.error("this install is not paired (or was revoked); run 'pair' first")
                return EXIT_CONFIG
            secret = self.vault.get(DEVICE_SECRET)
            if not secret:
                self.log.error("the device secret is missing from the vault; pair again")
                return EXIT_CONFIG
            register_secret(secret)
            self.session = DeviceSession(CloudClient(self.state.api_base), self.state.device_id, lambda: secret)
            self._load_state()
            self._install_signals()
            log_event(self.log, "agent.started", f"agent {__version__} started for device {self.state.device_id}",
                      device_id=self.state.device_id, recorders=len(self.state.recorders), pid=os.getpid())
            health = threading.Thread(target=self._health_loop, name="health", daemon=True)
            health.start()
            return self._loop()
        except DeviceRevoked as e:
            return self._revoked(e)
        finally:
            self.stop_event.set()
            if health is not None:
                health.join(10)
            self.forwarder.stop_all("agent stopping")
            if self.state is not None and self.state.device_id:
                self.write_status()
            log_event(self.log, "agent.stopped", "agent stopped")
            lock.release()

    def _loop(self) -> int:
        now = time.monotonic()
        next_hb = next_desired = next_inv = next_report = next_status = now
        try:
            while not self.stop_event.is_set():
                now = time.monotonic()
                self._maybe_reload_state()
                if now >= next_inv or self.inventory_due:
                    d = self.sync_inventory()
                    next_inv = now + (d if d is not None else 30.0)
                if now >= next_hb:
                    ok, r = self.heartbeat()
                    next_hb = now + (self.heartbeat_s if ok else r)
                if now >= next_desired:
                    ok, r = self.poll_desired()
                    next_desired = now + (self.desired_s if ok else r)
                if now >= next_report:
                    d = self.report_status_changes()
                    next_report = now + (d if d is not None else 1.0)
                if now >= next_status:
                    self.write_status()
                    next_status = now + STATUS_FILE_S
                wake = min(next_hb, next_desired, next_inv, next_report, next_status)
                self.stop_event.wait(max(0.05, min(1.0, wake - time.monotonic())))
        except DeviceRevoked as e:
            return self._revoked(e)
        except KeyboardInterrupt:
            log_event(self.log, "agent.interrupted", "interrupted; stopping")
        return EXIT_OK

    def _install_signals(self) -> None:
        def stop(signum, frame):
            log_event(self.log, "agent.signal", f"signal {signum}; stopping")
            self.stop_event.set()
        for name in ("SIGTERM", "SIGBREAK"):
            sig = getattr(signal, name, None)
            if sig is not None:
                try:
                    signal.signal(sig, stop)
                except (ValueError, OSError):
                    pass
